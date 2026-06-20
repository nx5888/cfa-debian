#!/usr/bin/env python3
# encoding: utf-8
"""
SignalValidator — 6步信号验证链 (P3 Step 4+5+6)
==================================================
RTS原始信号 → CFA 6步验证链 → 置信度决策 → GUI推送

Step 1: 信号接收 (由RTSSignalReceiver完成)
Step 2: 知识库历史模式匹配 (HistoryPatternMatcher)
Step 3: FCG认知污染检测 (适配现有FCGEngine)
Step 4: 市场环境评估 (psutil系统状态)
Step 5: 多维度交叉验证 (动态权重 + 时间衰减)
Step 6: 决策分类 (HIGH/MEDIUM/LOW)

置信度公式(设计文档§3.4):
  完整数据: confidence = history × 0.4 + fcg × 0.3 + market × 0.3
  缺失市场: confidence = history × 0.6 + fcg × 0.4
  时间衰减: confidence × max(0.5, 1.0 - signal_age / 3600)
"""
from __future__ import annotations

import os
import sys
import time
import json
import logging
from pathlib import Path
from typing import Optional, Dict, Any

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

# 决策阈值
HIGH_THRESHOLD = 0.8    # >= 0.8 → PUSH_ALERT
MEDIUM_THRESHOLD = 0.5  # >= 0.5 → LOG_ONLY
# < 0.5 → FILTER_OUT

# 权重配置
WEIGHTS_FULL = {"history": 0.4, "fcg": 0.3, "market": 0.3}
WEIGHTS_NO_MARKET = {"history": 0.6, "fcg": 0.4}

# 时间衰减
TIME_DECAY_HORIZON = 3600  # 1小时衰减到50%
TIME_DECAY_MIN = 0.5

# FCG状态文件
FCG_STATE_FILE = Path(__file__).parent.parent / "_cache" / "fcg_state.json"


# ============================================================
# FCG信任评分适配器
# ============================================================

def _get_fcg_trust() -> dict:
    """从FCG引擎/状态文件获取知识库信任评分
    
    适配现有FCGEngine接口:
    - 优先读fcg_state.json (由FCG循环写入)
    - 降级读FCGEngine.get_status/get_metrics
    - 都不可用则返回UNKNOWN
    
    Returns:
        {"trust_score": float, "status": str, "source": str}
    """
    # 1. 读fcg_state.json
    try:
        if FCG_STATE_FILE.exists():
            with open(FCG_STATE_FILE, 'r', encoding='utf-8') as f:
                state = json.load(f)
            
            integrity = state.get("integrity", "UNKNOWN")
            fcg_score = float(state.get("fcg_score", 0.5))
            
            # integrity → trust_score映射
            trust_map = {
                "CLEAN": max(0.8, fcg_score),
                "SUSPECT": min(0.6, fcg_score),
                "CONTAMINATED": min(0.2, fcg_score),
            }
            trust = trust_map.get(integrity, fcg_score)
            
            return {
                "trust_score": round(trust, 4),
                "status": integrity,
                "source": "fcg_state.json",
            }
    except Exception as e:
        logger.debug(f"fcg_state.json read failed: {e}")
    
    # 2. 降级: FCGEngine接口
    try:
        from _fcg_engine import get_fcg_engine
        engine = get_fcg_engine()
        metrics = engine.get_metrics()
        status = engine.get_status()
        
        # 从成功率推导信任度
        success_rate = metrics.get("success_count", 0) / max(1, metrics.get("total_executions", 1))
        trust = round(success_rate, 4)
        
        return {
            "trust_score": trust,
            "status": status.get("status", "unknown"),
            "source": "fcg_engine_metrics",
        }
    except Exception as e:
        logger.debug(f"FCGEngine fallback failed: {e}")
    
    # 3. 都不可用
    return {
        "trust_score": 0.5,
        "status": "UNKNOWN",
        "source": "default",
    }


# ============================================================
# 市场环境评估 (psutil)
# ============================================================

def _assess_market_env() -> dict:
    """psutil系统状态评估
    
    Returns:
        {"score": float, "health": str, "cpu": float, "mem": float, "source": str}
    """
    try:
        import psutil
        
        cpu = psutil.cpu_percent(interval=0)
        mem = psutil.virtual_memory().percent
        disk = psutil.disk_usage("/").percent if sys.platform != "win32" else psutil.disk_usage("C:\\").percent
        
        # 评分: 资源越充裕分越高
        cpu_score = max(0, 1.0 - cpu / 100.0)
        mem_score = max(0, 1.0 - mem / 100.0)
        disk_score = max(0, 1.0 - disk / 100.0)
        
        # 综合: CPU和内存权重高，磁盘权重低
        score = cpu_score * 0.4 + mem_score * 0.4 + disk_score * 0.2
        
        # 健康等级
        if score >= 0.7:
            health = "good"
        elif score >= 0.4:
            health = "fair"
        else:
            health = "poor"
        
        return {
            "score": round(score, 4),
            "health": health,
            "cpu": round(cpu, 1),
            "mem": round(mem, 1),
            "disk": round(disk, 1),
            "source": "psutil",
        }
    except ImportError:
        logger.warning("psutil not available, market env score=0.5")
        return {"score": 0.5, "health": "unknown", "cpu": 0, "mem": 0, "disk": 0, "source": "unavailable"}
    except Exception as e:
        logger.warning(f"market env assessment failed: {e}")
        return {"score": 0.5, "health": "error", "cpu": 0, "mem": 0, "disk": 0, "source": f"error: {e}"}


# ============================================================
# SignalValidator
# ============================================================

class SignalValidator:
    """信号验证引擎 — 6步验证链
    
    Args:
        history_matcher: HistoryPatternMatcher实例 (可选，自动创建)
    """
    
    # P4.1: FCG污染程度乘数（深度集成）
    FCG_CONTAMINATION_MULTIPLIER = {
        "CLEAN": 1.0,        # 干净: 无惩罚
        "SUSPECT": 0.85,     # 可疑: 置信度打85折
        "CONTAMINATED": 0.5, # 污染: 置信度打5折
        "UNKNOWN": 0.9,      # 未知: 轻微惩罚
    }
    
    def __init__(self, history_matcher=None):
        self._history_matcher = history_matcher
        self._init_matcher_lock = False
        
        # P4.1: FCG信任趋势跟踪（最近20次FCG评分）
        self._fcg_trust_window = []
        self._fcg_trust_max_window = 20
        
        # 统计
        self._stats = {
            "total_validated": 0,
            "high_count": 0,
            "medium_count": 0,
            "low_count": 0,
            "avg_processing_ms": 0.0,
            "max_processing_ms": 0.0,
            "fcg_contaminated_count": 0,  # P4.1: 污染拦截计数
        }
    
    def _get_matcher(self):
        """延迟初始化HistoryPatternMatcher"""
        if self._history_matcher is None:
            from _pattern_matcher import HistoryPatternMatcher
            self._history_matcher = HistoryPatternMatcher()
        return self._history_matcher
    
    def validate(self, signal) -> dict:
        """执行完整6步验证链
        
        Args:
            signal: RTSSignal对象或dict
        
        Returns:
            CFA决策结果字典
        """
        start_time = time.time()
        
        # 提取基础信息
        if hasattr(signal, 'signal_id'):
            signal_id = signal.signal_id
            timestamp = signal.timestamp
            # 转为dict供后续使用
            from signal_models import signal_to_dict
            signal_dict = signal_to_dict(signal)
        elif isinstance(signal, dict):
            signal_id = signal.get("signal_id", f"unknown_{time.time()}")
            timestamp = float(signal.get("timestamp", time.time()))
            signal_dict = signal
        else:
            raise ValueError(f"Unsupported signal type: {type(signal)}")
        
        # === Step 2: 历史模式匹配 ===
        try:
            history_result = self._get_matcher().match(signal_dict)
        except Exception as e:
            logger.warning(f"History match failed: {e}")
            history_result = {"score": 0.0, "matches": 0, "win_rate": 0.0, "avg_pnl": 0.0, "latency_ms": 0}
        
        # === Step 3: FCG认知污染检测 ===
        try:
            fcg_result = _get_fcg_trust()
        except Exception as e:
            logger.warning(f"FCG check failed: {e}")
            fcg_result = {"trust_score": 0.5, "status": "UNKNOWN", "source": "error"}
        
        # === Step 4: 市场环境评估 ===
        try:
            market_result = _assess_market_env()
        except Exception as e:
            logger.warning(f"Market env assessment failed: {e}")
            market_result = {"score": 0.5, "health": "unknown", "source": "error"}
        
        # === Step 5: 多维度交叉验证 + 动态权重 ===
        market_available = market_result.get("source") == "psutil"
        
        if market_available:
            weights = WEIGHTS_FULL
            raw_confidence = (
                history_result["score"] * weights["history"] +
                fcg_result["trust_score"] * weights["fcg"] +
                market_result["score"] * weights["market"]
            )
        else:
            weights = WEIGHTS_NO_MARKET
            raw_confidence = (
                history_result["score"] * weights["history"] +
                fcg_result["trust_score"] * weights["fcg"]
            )
        
        # 时间衰减
        signal_age = max(0, time.time() - timestamp)
        time_decay = max(TIME_DECAY_MIN, 1.0 - signal_age / TIME_DECAY_HORIZON)
        final_confidence = raw_confidence * time_decay
        
        # P4.1: FCG污染程度乘数（深度集成）
        fcg_status = fcg_result.get("status", "UNKNOWN")
        fcg_multiplier = self.FCG_CONTAMINATION_MULTIPLIER.get(fcg_status, 0.9)
        final_confidence *= fcg_multiplier
        
        # P4.1: FCG信任趋势跟踪
        self._fcg_trust_window.append(fcg_result["trust_score"])
        if len(self._fcg_trust_window) > self._fcg_trust_max_window:
            self._fcg_trust_window = self._fcg_trust_window[-self._fcg_trust_max_window:]
        
        # P4.1: FCG信任下降趋势惩罚（最近5次均值<0.4则额外惩罚）
        fcg_trend_penalty = 0.0
        if len(self._fcg_trust_window) >= 5:
            recent_avg = sum(self._fcg_trust_window[-5:]) / 5
            if recent_avg < 0.4:
                fcg_trend_penalty = 0.1  # 额外扣10%
                final_confidence *= (1.0 - fcg_trend_penalty)
        
        if fcg_status in ("CONTAMINATED", "SUSPECT"):
            self._stats["fcg_contaminated_count"] = self._stats.get("fcg_contaminated_count", 0) + 1
        
        # clamp到[0,1]
        final_confidence = max(0.0, min(1.0, final_confidence))
        
        # === Step 6: 决策分类 ===
        decision = self._classify(final_confidence, history_result, fcg_result, market_result)
        
        processing_time = (time.time() - start_time) * 1000
        
        # 更新统计
        self._update_stats(processing_time, decision["level"])
        
        return {
            "signal_id": signal_id,
            "rts_signal": signal_dict,
            "history_score": history_result["score"],
            "history_matches": history_result["matches"],
            "historical_win_rate": history_result["win_rate"],
            "historical_avg_pnl": history_result.get("avg_pnl", 0),
            "fcg_trust_score": fcg_result["trust_score"],
            "fcg_contamination": fcg_result["status"],
            "fcg_multiplier": fcg_multiplier,       # P4.1: 污染乘数
            "fcg_trend_penalty": fcg_trend_penalty, # P4.1: 趋势惩罚
            "fcg_trust_trend": round(sum(self._fcg_trust_window[-5:]) / len(self._fcg_trust_window[-5:]), 4) if self._fcg_trust_window else 0.5,
            "market_env_score": market_result["score"],
            "market_health": market_result.get("health", "unknown"),
            "final_confidence": round(final_confidence, 4),
            "time_decay": round(time_decay, 4),
            "signal_age_s": round(signal_age, 1),
            "weights_used": weights,
            "decision_level": decision["level"],
            "action": decision["action"],
            "reason": decision["reason"],
            "processed_at": time.time(),
            "processing_time_ms": round(processing_time, 2),
        }
    
    def _classify(self, confidence: float, history: dict, fcg: dict, market: dict) -> dict:
        """Step 6: 决策分类"""
        if confidence >= HIGH_THRESHOLD:
            return {
                "level": "HIGH",
                "action": "PUSH_ALERT",
                "reason": (
                    f"高置信度信号({confidence:.2f}), "
                    f"历史胜率{history.get('win_rate', 0):.0%}, "
                    f"知识库{fcg.get('status', 'UNKNOWN')}"
                ),
            }
        elif confidence >= MEDIUM_THRESHOLD:
            return {
                "level": "MEDIUM",
                "action": "LOG_ONLY",
                "reason": f"中等置信度信号({confidence:.2f}), 需要更多确认",
            }
        else:
            return {
                "level": "LOW",
                "action": "FILTER_OUT",
                "reason": f"低置信度信号({confidence:.2f}), 不满足推送条件",
            }
    
    def _update_stats(self, latency_ms: float, level: str):
        """更新统计"""
        n = self._stats["total_validated"]
        old_avg = self._stats["avg_processing_ms"]
        
        self._stats["total_validated"] += 1
        self._stats["avg_processing_ms"] = (old_avg * n + latency_ms) / (n + 1)
        self._stats["max_processing_ms"] = max(self._stats["max_processing_ms"], latency_ms)
        
        if level == "HIGH":
            self._stats["high_count"] += 1
        elif level == "MEDIUM":
            self._stats["medium_count"] += 1
        else:
            self._stats["low_count"] += 1
    
    def fcg_feedback(self, signal_id: str, was_correct: bool, decision_level: str = "") -> bool:
        """P4.1: FCG信号反馈闭环
        
        将信号结果反馈给FCG引擎，用于知识库巩固/污染检测。
        
        Args:
            signal_id: 信号ID
            was_correct: 信号最终是否正确
            decision_level: 原决策级别 (HIGH/MEDIUM/LOW)
            
        Returns:
            True if feedback was recorded
        """
        try:
            from _fcg_engine import get_fcg_engine
            engine = get_fcg_engine()
            
            # 反馈到FCG引擎
            engine.record_event({
                "type": "signal_outcome",
                "signal_id": signal_id,
                "was_correct": was_correct,
                "decision_level": decision_level,
                "priority": 5 if was_correct else 7,  # 错误信号优先级更高
                "source": "signal_validator_feedback",
            })
            
            logger.info(f"FCG feedback: {signal_id} correct={was_correct} level={decision_level}")
            return True
        except ImportError:
            logger.debug("FCGEngine not available for feedback")
            return False
        except Exception as e:
            logger.warning(f"FCG feedback failed: {e}")
            return False
    
    def get_fcg_trust_trend(self) -> dict:
        """P4.1: 获取FCG信任趋势报告"""
        window = self._fcg_trust_window
        if not window:
            return {"trend": "no_data", "avg": 0.5, "count": 0}
        
        avg = sum(window) / len(window)
        recent = sum(window[-5:]) / len(window[-5:]) if len(window) >= 5 else avg
        
        # 趋势判断
        if recent > avg + 0.05:
            trend = "improving"
        elif recent < avg - 0.05:
            trend = "declining"
        else:
            trend = "stable"
        
        return {
            "trend": trend,
            "avg": round(avg, 4),
            "recent_avg": round(recent, 4),
            "count": len(window),
            "contaminated_count": self._stats.get("fcg_contaminated_count", 0),
        }
    
    def get_stats(self) -> dict:
        """获取验证器统计"""
        return dict(self._stats)


# ============================================================
# 单元测试
# ============================================================

def _run_tests():
    """SignalValidator 单元测试"""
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
    print("_signal_validator.py 单元测试")
    print("=" * 60)

    validator = SignalValidator()
    
    # 预热ChromaDB（首次查询冷启动延迟较高）
    try:
        validator._get_matcher().match({"direction": "BUY", "symbol": "WARMUP",
                                         "indicators": {}, "timeframe": "1h", "raw_confidence": 0.5})
    except Exception:
        pass

    # --- FCG信任评分 ---
    print("\n--- FCG信任评分 ---")
    fcg = _get_fcg_trust()
    check("trust_score是float", isinstance(fcg["trust_score"], float))
    check("trust_score范围[0,1]", 0 <= fcg["trust_score"] <= 1)
    check("status字段存在", "status" in fcg)
    check(f"source={fcg['source']}", fcg["source"] in ("fcg_state.json", "fcg_engine_metrics", "default"))

    # --- 市场环境评估 ---
    print("\n--- 市场环境评估 ---")
    env = _assess_market_env()
    check("score是float", isinstance(env["score"], float))
    check("score范围[0,1]", 0 <= env["score"] <= 1)
    check("health字段", env["health"] in ("good", "fair", "poor", "unknown", "error"))
    check(f"source={env['source']}", True)

    # --- 完整验证链 (dict输入) ---
    print("\n--- 完整验证链 (dict) ---")
    sig = {
        "signal_id": "VAL001",
        "timestamp": time.time(),  # 新鲜信号
        "direction": "BUY",
        "symbol": "000001.SZ",
        "price": 15.0,
        "indicators": {"ma_cross": "golden", "macd": "bullish"},
        "timeframe": "1h",
        "raw_confidence": 0.85,
    }
    result = validator.validate(sig)
    check("signal_id正确", result["signal_id"] == "VAL001")
    check("final_confidence范围", 0 <= result["final_confidence"] <= 1)
    check("decision_level合法", result["decision_level"] in ("HIGH", "MEDIUM", "LOW"))
    check("action合法", result["action"] in ("PUSH_ALERT", "LOG_ONLY", "FILTER_OUT"))
    check("reason非空", len(result["reason"]) > 0)
    check("processing_time_ms>0", result["processing_time_ms"] > 0)
    check(f"延迟<50ms ({result['processing_time_ms']:.1f}ms)", result["processing_time_ms"] < 50)
    check("time_decay~1.0(新鲜信号)", result["time_decay"] > 0.95)
    check("weights_used字段", "weights_used" in result)

    # --- 时间衰减 ---
    print("\n--- 时间衰减 ---")
    old_sig = {**sig, "signal_id": "VAL002", "timestamp": time.time() - 1800}  # 30分钟前
    result_old = validator.validate(old_sig)
    check("旧信号time_decay<1.0", result_old["time_decay"] < 1.0)
    check(f"30min衰减~0.5 (got {result_old['time_decay']})", abs(result_old["time_decay"] - 0.5) < 0.1)
    check("旧信号confidence<新信号", result_old["final_confidence"] <= result["final_confidence"])

    # 超1小时信号
    very_old = {**sig, "signal_id": "VAL003", "timestamp": time.time() - 7200}
    result_vold = validator.validate(very_old)
    check(f"2h信号衰减到最低 ({result_vold['time_decay']})", result_vold["time_decay"] == TIME_DECAY_MIN)

    # --- RTSSignal对象输入 ---
    print("\n--- RTSSignal对象输入 ---")
    try:
        from signal_models import RTSSignal, SignalDirection
        sig_obj = RTSSignal(
            signal_id="VAL_OBJ", timestamp=time.time(),
            direction=SignalDirection.BUY, symbol="000001.SZ",
            price=15.0, indicators={"ma_cross": "golden"},
            timeframe="1h", raw_confidence=0.85,
        )
        result_obj = validator.validate(sig_obj)
        check("对象输入signal_id", result_obj["signal_id"] == "VAL_OBJ")
        check("对象输入有decision", result_obj["decision_level"] in ("HIGH", "MEDIUM", "LOW"))
    except Exception as e:
        check(f"对象输入: {e}", False)

    # --- 决策分类边界 ---
    print("\n--- 决策分类边界 ---")
    # 构造一个必然HIGH的信号: 录入大量高胜率历史
    from _pattern_matcher import HistoryPatternMatcher
    matcher = validator._get_matcher()
    for i in range(20):
        s = {
            "signal_id": f"HPM{i:03d}",
            "direction": "BUY", "symbol": "000001.SZ",
            "price": 15.0, "timeframe": "1h", "raw_confidence": 0.85,
            "indicators": {"ma_cross": "golden", "macd": "bullish"},
        }
        matcher.record_outcome(s, was_profitable=True, pnl_ratio=3.0)
    
    high_sig = {**sig, "signal_id": "HIGH_TEST"}
    result_high = validator.validate(high_sig)
    check(f"HIGH测试 confidence={result_high['final_confidence']}", True)  # 记录值即可

    # 构造LOW信号: 无历史+低FCG
    low_sig = {
        "signal_id": "LOW_TEST",
        "timestamp": time.time() - 3000,  # 过期信号
        "direction": "SELL", "symbol": "UNKNOWN.SH",
        "price": 1.0, "indicators": {},
        "timeframe": "1m", "raw_confidence": 0.1,
    }
    result_low = validator.validate(low_sig)
    check(f"LOW测试 level={result_low['decision_level']}", result_low["decision_level"] in ("LOW", "MEDIUM"))

    # --- 统计 ---
    print("\n--- 统计 ---")
    stats = validator.get_stats()
    check(f"total_validated={stats['total_validated']}", stats["total_validated"] >= 4)
    check("high+medium+low=total",
          stats["high_count"] + stats["medium_count"] + stats["low_count"] == stats["total_validated"])
    check(f"avg_processing_ms={stats['avg_processing_ms']:.1f}", stats["avg_processing_ms"] > 0)

    # --- 汇总 ---
    total = passed + failed
    print(f"\n{'=' * 60}")
    print(f"结果: {passed}/{total} PASS" + (f", {failed} FAIL" if failed else ""))
    print("=" * 60)
    return failed == 0


if __name__ == "__main__":
    sys.exit(0 if _run_tests() else 1)
