#!/usr/bin/env python3
# encoding: utf-8
"""
HistoryPatternMatcher — 历史模式匹配引擎 (P3 Step 2)
======================================================
查询ChromaDB知识库，寻找类似历史信号，计算加权胜率。

与主权验证的衔接:
- 查询延迟纳入50ms隔离监控范围
- 通过 _chroma_concurrent 读写锁保证并发安全
- 集合名: cfa_signals（独立于 cfa_memory/documents）

用法:
  from _pattern_matcher import HistoryPatternMatcher
  matcher = HistoryPatternMatcher()
  result = matcher.match(rts_signal)
  # {"score": 0.78, "matches": 15, "win_rate": 0.73, "avg_pnl": 2.5, "latency_ms": 3.2}
"""
from __future__ import annotations

import os
import sys
import time
import math
import logging
import threading
from typing import Optional, Dict, Any, List

# ═══ CFA 依赖自举 ═══
_mydir = os.path.dirname(os.path.abspath(__file__))
_boot = os.path.join(_mydir, '..', 'deps_tools', '_bootstrap.py')
if os.path.exists(_boot):
    exec(open(_boot, encoding='utf-8').read())
# ══════════════════════════════════════════════════════════════════════

logger = logging.getLogger(__name__)

# ============================================================
# 配置
# ============================================================

COLLECTION_NAME = "cfa_signals"
MAX_QUERY_RESULTS = 20
MIN_MATCHES_FOR_SCORE = 3  # 至少N个匹配才给出可信评分
QUERY_LATENCY_WARN_MS = 30  # 查询延迟预警阈值(ms)

# record_outcome 速率限制 (主权合规: 反馈写入受令牌桶管辖)
RECORD_OUTCOME_MAX_PER_MIN = 60  # 每分钟最多60条反馈

# ============================================================
# P4.2 调参配置（可热更新，见 reload_tuning_config()）
# ============================================================
TUNING_CONFIG = {
    # 时间衰减: 信号越老权重越低
    "time_decay_enabled": True,        # 是否启用时间衰减
    "time_decay_halflife_days": 7.0,   # 半衰期7天（7天前的信号权重减半）
    "time_decay_min_weight": 0.1,      # 最小时间权重（防止古老信号完全消失）
    
    # 评分公式: score = win_rate × count_factor × (1 + pnl_bonus)
    "pnl_bonus_enabled": True,         # 是否将盈亏比纳入评分
    "pnl_bonus_weight": 0.2,           # 盈亏比对评分的贡献权重
    "pnl_cap": 5.0,                    # 盈亏比上限（防止极端值干扰）
    
    # 权重融合: similarity × time_decay
    "similarity_power": 1.0,           # 相似度指数（>1更强调高相似度）
}


def reload_tuning_config(overrides: dict = None):
    """热更新调参配置（P4.5 策略热更新的一部分）
    
    Args:
        overrides: 要覆盖的配置项，None则恢复默认
    """
    global TUNING_CONFIG
    if overrides is None:
        # 恢复默认值
        TUNING_CONFIG = {
            "time_decay_enabled": True,
            "time_decay_halflife_days": 7.0,
            "time_decay_min_weight": 0.1,
            "pnl_bonus_enabled": True,
            "pnl_bonus_weight": 0.2,
            "pnl_cap": 5.0,
            "similarity_power": 1.0,
        }
    else:
        TUNING_CONFIG.update(overrides)
    return dict(TUNING_CONFIG)

# 指标→数值映射（用于构建向量）
INDICATOR_ENCODING = {
    # 方向类指标
    "ma_cross":    {"golden": 1.0, "death": -1.0, "neutral": 0.0},
    "macd":        {"bullish": 1.0, "bearish": -1.0, "neutral": 0.0},
    "kdj":         {"golden": 1.0, "death": -1.0, "overbought": 0.5, "oversold": -0.5},
    "rsi":         {"overbought": 0.8, "oversold": -0.8, "neutral": 0.0,
                    "bullish_div": 0.6, "bearish_div": -0.6},
    "boll":        {"upper_break": 0.7, "lower_break": -0.7, "squeeze": 0.0},
    "volume":      {"surge": 1.0, "shrink": -0.5, "normal": 0.0},
    "trend":       {"up": 1.0, "down": -1.0, "sideways": 0.0},
    "resonance":   {"strong": 1.0, "weak": 0.5, "none": 0.0},
}

# 向量维度固定（所有编码指标 + direction + raw_confidence + timeframe）
VECTOR_DIM = len(INDICATOR_ENCODING) + 3  # +direction, +confidence, +timeframe


def _encode_indicator(name: str, value: Any) -> float:
    """将指标值编码为数值"""
    if name in INDICATOR_ENCODING:
        mapping = INDICATOR_ENCODING[name]
        if isinstance(value, str):
            return mapping.get(value.lower(), 0.0)
        if isinstance(value, (int, float)):
            return float(value)  # 数值型直接使用
    # 未知指标：尝试数值化
    try:
        v = float(value)
        return max(-1.0, min(1.0, v))  # clamp到[-1,1]
    except (TypeError, ValueError):
        return 0.0


def _encode_direction(direction: str) -> float:
    """方向编码: BUY=1, SELL=-1, RESONANCE=0.5"""
    d = direction.upper() if isinstance(direction, str) else ""
    if d == "BUY":
        return 1.0
    elif d == "SELL":
        return -1.0
    elif d == "RESONANCE":
        return 0.5
    return 0.0


def _encode_timeframe(tf: str) -> float:
    """时间框架编码: 1m=0.1, 5m=0.2, 15m=0.3, 1h=0.5, 4h=0.7, 1d=1.0"""
    mapping = {"1m": 0.1, "5m": 0.2, "15m": 0.3, "30m": 0.4,
               "1h": 0.5, "2h": 0.6, "4h": 0.7, "1d": 1.0, "1w": 1.2}
    return mapping.get(tf.lower() if isinstance(tf, str) else "", 0.5)


# ============================================================
# HistoryPatternMatcher
# ============================================================

class HistoryPatternMatcher:
    """历史模式匹配引擎
    
    查询ChromaDB中的cfa_signals集合，寻找类似历史信号，
    计算加权胜率和综合评分。
    
    Args:
        chroma_client: ChromaConcurrentClient实例 (默认自动获取)
        collection_name: 集合名 (默认 cfa_signals)
        write_intent_log: WriteIntentLog实例 (主权合规: 反馈审计, 可选)
    """
    
    def __init__(self, chroma_client=None, collection_name: str = COLLECTION_NAME,
                 write_intent_log=None):
        self._chroma_client = chroma_client
        self._collection_name = collection_name
        self._collection = None
        self._init_lock = threading.Lock()
        self._write_intent_log = write_intent_log  # 主权合规: 审计日志
        
        # record_outcome 速率限制器 (主权合规: 令牌桶管辖)
        self._outcome_tokens = RECORD_OUTCOME_MAX_PER_MIN
        self._outcome_tokens_max = RECORD_OUTCOME_MAX_PER_MIN
        self._outcome_last_refill = time.time()
        self._outcome_lock = threading.Lock()
        self._outcome_dropped = 0
        
        # 统计
        self._stats = {
            "total_queries": 0,
            "total_matches": 0,
            "avg_latency_ms": 0.0,
            "max_latency_ms": 0.0,
            "empty_results": 0,
            "outcomes_recorded": 0,
            "outcomes_rate_limited": 0,
        }
        self._stats_lock = threading.Lock()
    
    def _get_chroma(self):
        """延迟获取ChromaConcurrentClient"""
        if self._chroma_client is None:
            from _chroma_concurrent import get_chroma_client
            self._chroma_client = get_chroma_client()
        return self._chroma_client
    
    def _get_collection(self, create_if_missing: bool = True):
        """获取或创建cfa_signals集合"""
        if self._collection is not None:
            return self._collection
        
        with self._init_lock:
            if self._collection is not None:
                return self._collection
            
            chroma = self._get_chroma()
            client = chroma.get_client()
            
            try:
                self._collection = client.get_or_create_collection(name=self._collection_name)
            except Exception:
                if create_if_missing:
                    self._collection = client.get_or_create_collection(
                        self._collection_name,
                        metadata={"hnsw:space": "cosine"}
                    )
                    logger.info(f"Created collection: {self._collection_name}")
                else:
                    self._collection = None
        
        return self._collection
    
    def build_vector(self, signal) -> List[float]:
        """从RTSSignal构建查询向量
        
        Args:
            signal: RTSSignal对象或dict
        
        Returns:
            浮点数列表 (VECTOR_DIM维)
        """
        if hasattr(signal, 'indicators'):
            # RTSSignal对象
            indicators = signal.indicators
            direction = signal.direction.value if hasattr(signal.direction, 'value') else str(signal.direction)
            confidence = signal.raw_confidence
            timeframe = signal.timeframe
        elif isinstance(signal, dict):
            indicators = signal.get("indicators", {})
            direction = signal.get("direction", "")
            confidence = float(signal.get("raw_confidence", 0))
            timeframe = signal.get("timeframe", "")
        else:
            raise ValueError(f"Unsupported signal type: {type(signal)}")
        
        # 编码指标
        vec = []
        for name in INDICATOR_ENCODING:
            val = indicators.get(name, 0.0) if isinstance(indicators, dict) else 0.0
            vec.append(_encode_indicator(name, val))
        
        # 编码方向、置信度、时间框架
        vec.append(_encode_direction(direction))
        vec.append(float(confidence))
        vec.append(_encode_timeframe(timeframe))
        
        return vec
    
    def match(self, signal) -> dict:
        """查询知识库，寻找类似历史信号
        
        Args:
            signal: RTSSignal对象或dict
        
        Returns:
            {
                "score": 0.78,        # 综合评分 (0-1)
                "matches": 15,        # 匹配的历史信号数
                "win_rate": 0.73,     # 加权胜率
                "avg_pnl": 2.5,       # 加权平均盈亏比
                "latency_ms": 3.2     # 查询耗时(ms)
            }
        """
        start = time.time()
        
        # 构建查询向量
        query_vector = self.build_vector(signal)
        
        # 提取过滤条件
        if hasattr(signal, 'symbol'):
            symbol = signal.symbol
            timeframe = signal.timeframe
        elif isinstance(signal, dict):
            symbol = signal.get("symbol", "")
            timeframe = signal.get("timeframe", "")
        else:
            symbol, timeframe = "", ""
        
        # 查询ChromaDB
        collection = self._get_collection(create_if_missing=True)
        if collection is None:
            latency = (time.time() - start) * 1000
            return self._empty_result(latency, "no_collection")
        
        try:
            chroma = self._get_chroma()
            where_filter = None
            conditions = []
            if symbol:
                conditions.append({"symbol": symbol})
            if timeframe:
                conditions.append({"timeframe": timeframe})
            
            if len(conditions) == 1:
                where_filter = conditions[0]
            elif len(conditions) > 1:
                where_filter = {"$and": conditions}
            
            # 使用读锁查询
            with chroma.read_lock():
                results = collection.query(
                    query_embeddings=[query_vector],
                    n_results=MAX_QUERY_RESULTS,
                    where=where_filter,
                    include=["metadatas", "distances"]
                )
        except Exception as e:
            latency = (time.time() - start) * 1000
            logger.warning(f"ChromaDB query failed: {e}")
            return self._empty_result(latency, f"query_error: {e}")
        
        latency = (time.time() - start) * 1000
        
        # 解析结果
        if not results or not results.get('metadatas') or not results['metadatas'][0]:
            return self._empty_result(latency, "no_matches")
        
        metadatas = results['metadatas'][0]
        distances = results['distances'][0] if results.get('distances') else [0.0] * len(metadatas)
        
        # 计算加权胜率（P4.2: 含时间衰减 + 相似度指数）
        now = time.time()
        halflife_sec = TUNING_CONFIG["time_decay_halflife_days"] * 86400
        decay_enabled = TUNING_CONFIG["time_decay_enabled"]
        decay_min = TUNING_CONFIG["time_decay_min_weight"]
        sim_power = TUNING_CONFIG["similarity_power"]
        
        total_weight = 0.0
        weighted_wins = 0.0
        weighted_pnl = 0.0
        match_count = len(metadatas)
        
        for i, meta in enumerate(metadatas):
            # ChromaDB cosine distance → similarity (1 - distance)
            similarity = max(0.0, 1.0 - distances[i])
            if sim_power != 1.0:
                similarity = similarity ** sim_power
            
            # P4.2: 时间衰减权重
            if decay_enabled:
                recorded_at = float(meta.get("recorded_at", now))
                age_seconds = max(0.0, now - recorded_at)
                time_weight = max(decay_min, 0.5 ** (age_seconds / halflife_sec))
            else:
                time_weight = 1.0
            
            weight = similarity * time_weight
            
            was_profitable = float(meta.get("was_profitable", 0))
            pnl_ratio = float(meta.get("pnl_ratio", 0))
            
            total_weight += weight
            weighted_wins += weight * was_profitable
            weighted_pnl += weight * pnl_ratio
        
        win_rate = weighted_wins / total_weight if total_weight > 0 else 0.0
        avg_pnl = weighted_pnl / total_weight if total_weight > 0 else 0.0
        
        # P4.2: 综合评分 = win_rate × count_factor × (1 + pnl_bonus)
        count_factor = min(1.0, match_count / MIN_MATCHES_FOR_SCORE)
        
        pnl_bonus = 0.0
        if TUNING_CONFIG["pnl_bonus_enabled"] and avg_pnl > 0:
            capped_pnl = min(avg_pnl, TUNING_CONFIG["pnl_cap"])
            pnl_bonus = (capped_pnl / TUNING_CONFIG["pnl_cap"]) * TUNING_CONFIG["pnl_bonus_weight"]
        
        score = win_rate * count_factor * (1.0 + pnl_bonus)
        score = min(1.0, score)  # 上限1.0
        
        result = {
            "score": round(score, 4),
            "matches": match_count,
            "win_rate": round(win_rate, 4),
            "avg_pnl": round(avg_pnl, 4),
            "latency_ms": round(latency, 2),
            "time_decay_applied": decay_enabled,
        }
        
        # 更新统计
        self._update_stats(latency, match_count)
        
        if latency > QUERY_LATENCY_WARN_MS:
            logger.warning(f"Pattern match slow: {latency:.1f}ms > {QUERY_LATENCY_WARN_MS}ms")
        
        return result
    
    def _try_acquire_outcome_token(self) -> bool:
        """速率限制: 令牌桶检查 (主权合规)"""
        with self._outcome_lock:
            now = time.time()
            elapsed = now - self._outcome_last_refill
            # 补充令牌
            self._outcome_tokens = min(
                self._outcome_tokens_max,
                self._outcome_tokens + elapsed * (self._outcome_tokens_max / 60.0)
            )
            self._outcome_last_refill = now
            
            if self._outcome_tokens >= 1:
                self._outcome_tokens -= 1
                return True
            return False
    
    def record_outcome(self, signal, was_profitable: bool, pnl_ratio: float = 0.0):
        """录入信号结果（用于未来历史匹配）
        
        Args:
            signal: RTSSignal对象或dict
            was_profitable: 是否盈利
            pnl_ratio: 盈亏比 (如 2.5 表示赚2.5倍)
        """
        # 主权合规: 速率限制
        if not self._try_acquire_outcome_token():
            self._outcome_dropped += 1
            with self._stats_lock:
                self._stats["outcomes_rate_limited"] = self._stats.get("outcomes_rate_limited", 0) + 1
            logger.warning(f"record_outcome rate limited (dropped={self._outcome_dropped})")
            return False
        
        collection = self._get_collection(create_if_missing=True)
        if collection is None:
            logger.warning("Cannot record: no collection")
            return False
        
        vector = self.build_vector(signal)
        
        # 提取元数据
        if hasattr(signal, 'signal_id'):
            sig_id = signal.signal_id
            symbol = signal.symbol
            timeframe = signal.timeframe
            direction = signal.direction.value if hasattr(signal.direction, 'value') else str(signal.direction)
            confidence = signal.raw_confidence
        elif isinstance(signal, dict):
            sig_id = signal.get("signal_id", f"sig_{time.time()}")
            symbol = signal.get("symbol", "")
            timeframe = signal.get("timeframe", "")
            direction = signal.get("direction", "")
            confidence = float(signal.get("raw_confidence", 0))
        else:
            return False
        
        metadata = {
            "symbol": symbol,
            "timeframe": timeframe,
            "direction": direction,
            "raw_confidence": confidence,
            "was_profitable": 1 if was_profitable else 0,
            "pnl_ratio": pnl_ratio,
            "recorded_at": time.time(),
        }
        
        try:
            chroma = self._get_chroma()
            with chroma.write_lock():
                collection.upsert(
                    ids=[sig_id],
                    embeddings=[vector],
                    metadatas=[metadata],
                )
            
            # 主权合规: write_intent审计日志
            if self._write_intent_log:
                try:
                    self._write_intent_log.write(
                        operation="record_outcome",
                        actor="pattern_matcher",
                        data={
                            "signal_id": sig_id,
                            "symbol": symbol,
                            "was_profitable": was_profitable,
                            "pnl_ratio": pnl_ratio,
                        }
                    )
                except Exception as e:
                    logger.warning(f"write_intent audit failed: {e}")
            
            with self._stats_lock:
                self._stats["outcomes_recorded"] = self._stats.get("outcomes_recorded", 0) + 1
            
            return True
        except Exception as e:
            logger.error(f"Failed to record outcome: {e}")
            return False
    
    def get_collection_count(self) -> int:
        """获取集合中的信号数量"""
        collection = self._get_collection(create_if_missing=False)
        if collection is None:
            return 0
        try:
            return collection.count()
        except Exception:
            return 0
    
    def get_stats(self) -> dict:
        """获取匹配器统计"""
        with self._stats_lock:
            stats = dict(self._stats)
        stats["collection_count"] = self.get_collection_count()
        stats["vector_dim"] = VECTOR_DIM
        return stats
    
    def _empty_result(self, latency_ms: float, reason: str = "") -> dict:
        """空结果"""
        self._update_stats(latency_ms, 0, empty=True)
        return {
            "score": 0.0,
            "matches": 0,
            "win_rate": 0.0,
            "avg_pnl": 0.0,
            "latency_ms": round(latency_ms, 2),
            "reason": reason,
        }
    
    def _update_stats(self, latency_ms: float, matches: int, empty: bool = False):
        """更新统计"""
        with self._stats_lock:
            n = self._stats["total_queries"]
            old_avg = self._stats["avg_latency_ms"]
            
            self._stats["total_queries"] += 1
            self._stats["total_matches"] += matches
            self._stats["avg_latency_ms"] = (old_avg * n + latency_ms) / (n + 1)
            self._stats["max_latency_ms"] = max(self._stats["max_latency_ms"], latency_ms)
            if empty:
                self._stats["empty_results"] += 1


# ============================================================
# 单元测试
# ============================================================

def _run_tests():
    """HistoryPatternMatcher 单元测试"""
    passed = 0
    failed = 0

    def check(name, condition, detail=""):
        nonlocal passed, failed
        if condition:
            passed += 1
            print(f"  [PASS] {name}")
        else:
            failed += 1
            print(f"  [FAIL] {name} — {detail}")

    print("=" * 60)
    print("_pattern_matcher.py 单元测试")
    print("=" * 60)

    # --- 向量编码 ---
    print("\n--- 向量编码 ---")
    matcher = HistoryPatternMatcher()
    
    sig_dict = {
        "signal_id": "TEST001",
        "direction": "BUY",
        "symbol": "000001.SZ",
        "price": 15.0,
        "indicators": {"ma_cross": "golden", "macd": "bullish", "rsi": "neutral"},
        "timeframe": "1h",
        "raw_confidence": 0.85,
    }
    vec = matcher.build_vector(sig_dict)
    check(f"向量维度={VECTOR_DIM}", len(vec) == VECTOR_DIM)
    check("方向编码 BUY=1.0", vec[-3] == 1.0)
    check("置信度编码 0.85", abs(vec[-2] - 0.85) < 0.01)
    check("时间框架编码 1h=0.5", abs(vec[-1] - 0.5) < 0.01)
    
    # ma_cross=golden → 1.0
    check("ma_cross golden=1.0", abs(vec[0] - 1.0) < 0.01)
    # macd=bullish → 1.0
    check("macd bullish=1.0", abs(vec[1] - 1.0) < 0.01)
    
    # SELL方向
    sig_sell = {**sig_dict, "direction": "SELL"}
    vec_sell = matcher.build_vector(sig_sell)
    check("SELL方向=-1.0", vec_sell[-3] == -1.0)
    
    # 未知指标数值化
    sig_extra = {**sig_dict, "indicators": {"custom_score": 0.7}}
    vec_extra = matcher.build_vector(sig_extra)
    check("未知指标数值化", True)  # 不抛异常即可

    # --- RTSSignal对象输入 ---
    print("\n--- RTSSignal对象输入 ---")
    try:
        from signal_models import RTSSignal, SignalDirection
        sig_obj = RTSSignal(
            signal_id="OBJ001", timestamp=1700000000.0,
            direction=SignalDirection.BUY, symbol="000001.SZ",
            price=15.0, indicators={"ma_cross": "golden"},
            timeframe="1h", raw_confidence=0.85,
        )
        vec_obj = matcher.build_vector(sig_obj)
        check("RTSSignal向量维度", len(vec_obj) == VECTOR_DIM)
    except Exception as e:
        check(f"RTSSignal输入: {e}", False)

    # --- ChromaDB匹配（空集合） ---
    print("\n--- ChromaDB匹配 (空集合) ---")
    # 清空集合以确保测试可重复
    try:
        chroma = matcher._get_chroma()
        client = chroma.get_client()
        try:
            client.delete_collection(COLLECTION_NAME)
        except Exception:
            pass
        matcher._collection = None  # 强制重新获取
    except Exception:
        pass
    
    result = matcher.match(sig_dict)
    check("空集合返回score=0", result["score"] == 0.0)
    check("空集合matches=0", result["matches"] == 0)
    check("延迟有记录", result["latency_ms"] >= 0)
    check("reason字段", "reason" in result)

    # --- 录入+匹配 ---
    print("\n--- 录入+匹配 ---")
    # 录入10条历史信号
    for i in range(10):
        s = {
            "signal_id": f"HIST{i:03d}",
            "direction": "BUY",
            "symbol": "000001.SZ",
            "price": 14.0 + i * 0.5,
            "indicators": {"ma_cross": "golden", "macd": "bullish", "rsi": "neutral"},
            "timeframe": "1h",
            "raw_confidence": 0.7 + i * 0.02,
        }
        profitable = i < 7  # 7胜3负
        pnl = 2.0 if profitable else -1.0
        matcher.record_outcome(s, was_profitable=profitable, pnl_ratio=pnl)
    
    count = matcher.get_collection_count()
    check(f"集合有记录 (count={count})", count >= 10)
    
    # 查询匹配
    result2 = matcher.match(sig_dict)
    check(f"匹配到信号 (matches={result2['matches']})", result2["matches"] > 0)
    if result2["matches"] > 0:
        check(f"胜率>0 (win_rate={result2['win_rate']})", result2["win_rate"] > 0)
        check(f"评分>0 (score={result2['score']})", result2["score"] > 0)
        check(f"延迟<50ms ({result2['latency_ms']}ms)", result2["latency_ms"] < 50)
    
    # --- 统计 ---
    print("\n--- 统计 ---")
    stats = matcher.get_stats()
    check("total_queries>=2", stats["total_queries"] >= 2)
    check("avg_latency_ms有值", stats["avg_latency_ms"] >= 0)
    check("vector_dim正确", stats["vector_dim"] == VECTOR_DIM)
    check(f"collection_count={stats['collection_count']}", stats["collection_count"] >= 10)

    # --- 汇总 ---
    total = passed + failed
    print(f"\n{'=' * 60}")
    print(f"结果: {passed}/{total} PASS" + (f", {failed} FAIL" if failed else ""))
    print("=" * 60)
    return failed == 0


if __name__ == "__main__":
    sys.exit(0 if _run_tests() else 1)
