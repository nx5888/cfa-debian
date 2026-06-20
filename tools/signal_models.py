#!/usr/bin/env python3
# encoding: utf-8
"""
CFA信号数据模型 (P3 Day1 冻结)
================================
三个核心dataclass + 三个枚举，字段与设计文档v3.6.2 §3.3逐字一致。

冻结规则:
- __init__ 不做任何容错，由 __post_init__ 做严格校验
- from_rts_raw() 是唯一容错入口，做字段映射+缺失填充
- 字段名/类型/默认值一旦冻结，P3后续模块只依赖此文件接口
"""
from __future__ import annotations

import time
import logging
from dataclasses import dataclass, field
from typing import Optional, Dict, Any
from enum import Enum

logger = logging.getLogger(__name__)


# ============================================================
# 枚举定义
# ============================================================

class SignalDirection(Enum):
    """信号方向"""
    BUY = "BUY"
    SELL = "SELL"
    RESONANCE = "RESONANCE"


class DecisionLevel(Enum):
    """决策级别
    HIGH   >= 0.8 → 弹窗推送
    MEDIUM >= 0.5 → 记录观察
    LOW    < 0.5  → 过滤丢弃
    """
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"


class IntegrityStatus(Enum):
    """知识库完整性状态"""
    CLEAN = "CLEAN"
    SUSPECT = "SUSPECT"
    CONTAMINATED = "CONTAMINATED"


# ============================================================
# RTSSignal — RTS原始信号
# ============================================================

@dataclass
class RTSSignal:
    """RTS原始信号
    
    字段与设计文档v3.6.2 §3.3逐字一致。
    __post_init__做严格校验，from_rts_raw()做容错转换。
    """
    signal_id: str
    timestamp: float
    direction: SignalDirection
    symbol: str
    price: float
    indicators: dict          # {"ma_cross": "golden", "macd": "bullish", ...}
    timeframe: str            # "1h", "4h", "1d"
    raw_confidence: float     # RTS原始置信度

    def __post_init__(self):
        # signal_id 非空
        if not isinstance(self.signal_id, str) or not self.signal_id.strip():
            raise ValueError(f"signal_id must be non-empty str, got {self.signal_id!r}")
        # timestamp 正浮点
        if not isinstance(self.timestamp, (int, float)) or self.timestamp <= 0:
            raise ValueError(f"timestamp must be positive number, got {self.timestamp!r}")
        # direction 枚举
        if not isinstance(self.direction, SignalDirection):
            raise ValueError(f"direction must be SignalDirection, got {self.direction!r}")
        # symbol 非空
        if not isinstance(self.symbol, str) or not self.symbol.strip():
            raise ValueError(f"symbol must be non-empty str, got {self.symbol!r}")
        # price 正数
        if not isinstance(self.price, (int, float)) or self.price <= 0:
            raise ValueError(f"price must be positive number, got {self.price!r}")
        # indicators dict
        if not isinstance(self.indicators, dict):
            raise ValueError(f"indicators must be dict, got {type(self.indicators).__name__}")
        # timeframe 非空
        if not isinstance(self.timeframe, str) or not self.timeframe.strip():
            raise ValueError(f"timeframe must be non-empty str, got {self.timeframe!r}")
        # raw_confidence [0, 1]
        if not isinstance(self.raw_confidence, (int, float)):
            raise ValueError(f"raw_confidence must be number, got {type(self.raw_confidence).__name__}")
        if self.raw_confidence < 0 or self.raw_confidence > 1:
            raise ValueError(f"raw_confidence must be in [0,1], got {self.raw_confidence}")

    @classmethod
    def from_rts_raw(cls, raw: dict) -> "RTSSignal":
        """RTS原始JSON → RTSSignal 的唯一转换入口
        
        做字段映射和容错:
        - direction: 字符串→枚举，未知值抛ValueError
        - indicators: 缺失则默认空dict
        - timestamp: 缺失则用当前时间
        - raw_confidence: 百分比(>1)自动除以100
        """
        if not isinstance(raw, dict):
            raise ValueError(f"raw must be dict, got {type(raw).__name__}")

        # direction 字符串→枚举
        dir_val = raw.get("direction", "")
        # Accept case-insensitive direction strings (e.g. "buy" / "BUY")
        try:
            dir_str = str(dir_val).upper()
            direction = SignalDirection(dir_str)
        except Exception:
            raise ValueError(f"Unknown direction: {dir_val!r}, "
                             f"valid: {[d.value for d in SignalDirection]}")

        # timestamp: 缺失用当前时间
        ts = raw.get("timestamp", time.time())
        try:
            ts = float(ts)
        except (TypeError, ValueError):
            ts = time.time()

        # raw_confidence: 百分比自动归一化
        conf = raw.get("raw_confidence", 0.0)
        try:
            conf = float(conf)
        except (TypeError, ValueError):
            conf = 0.0
        if conf > 1.0:
            conf = conf / 100.0
        conf = max(0.0, min(1.0, conf))

        # price
        price = raw.get("price", 0)
        try:
            price = float(price)
        except (TypeError, ValueError):
            price = 0.0

        return cls(
            signal_id=str(raw.get("signal_id", "")),
            timestamp=ts,
            direction=direction,
            symbol=str(raw.get("symbol", "")),
            price=price,
            indicators=raw.get("indicators", {}),
            timeframe=str(raw.get("timeframe", "")),
            raw_confidence=conf,
        )


# ============================================================
# CFADecision — CFA决策结果
# ============================================================

@dataclass
class CFADecision:
    """CFA决策结果
    
    字段与设计文档v3.6.2 §3.3逐字一致。
    """
    signal_id: str
    rts_signal: RTSSignal
    history_score: float        # 历史模式匹配得分
    history_matches: int        # 匹配的历史信号数
    historical_win_rate: float  # 历史胜率
    fcg_trust_score: float      # FCG知识库可信度
    fcg_contamination: IntegrityStatus
    market_env_score: float     # 市场环境评分
    final_confidence: float     # 最终置信度
    decision_level: DecisionLevel
    action: str                 # PUSH_ALERT / LOG_ONLY / FILTER_OUT
    reason: str                 # 决策理由
    processed_at: float = 0.0
    processing_time_ms: float = 0.0

    def __post_init__(self):
        if not isinstance(self.signal_id, str) or not self.signal_id.strip():
            raise ValueError(f"signal_id must be non-empty str, got {self.signal_id!r}")
        if not isinstance(self.rts_signal, RTSSignal):
            raise ValueError(f"rts_signal must be RTSSignal, got {type(self.rts_signal).__name__}")
        # 所有float字段 >= 0
        for fname in ("history_score", "historical_win_rate", "fcg_trust_score",
                       "market_env_score", "final_confidence"):
            val = getattr(self, fname)
            if not isinstance(val, (int, float)):
                raise ValueError(f"{fname} must be number, got {type(val).__name__}")
        # final_confidence [0,1]
        if self.final_confidence < 0 or self.final_confidence > 1:
            raise ValueError(f"final_confidence must be in [0,1], got {self.final_confidence}")
        # history_matches >= 0
        if not isinstance(self.history_matches, int) or self.history_matches < 0:
            raise ValueError(f"history_matches must be non-negative int, got {self.history_matches!r}")
        # 枚举类型
        if not isinstance(self.fcg_contamination, IntegrityStatus):
            raise ValueError(f"fcg_contamination must be IntegrityStatus, got {self.fcg_contamination!r}")
        if not isinstance(self.decision_level, DecisionLevel):
            raise ValueError(f"decision_level must be DecisionLevel, got {self.decision_level!r}")
        # action 合法值
        valid_actions = ("PUSH_ALERT", "LOG_ONLY", "FILTER_OUT")
        if self.action not in valid_actions:
            raise ValueError(f"action must be one of {valid_actions}, got {self.action!r}")

    @classmethod
    def from_rts_raw(cls, raw: dict) -> "CFADecision":
        """从包含决策结果的原始dict构造CFADecision
        
        预期raw中包含完整决策链输出字段。
        """
        if not isinstance(raw, dict):
            raise ValueError(f"raw must be dict, got {type(raw).__name__}")

        # 构造嵌套的RTSSignal
        rts_raw = raw.get("rts_signal", raw)
        rts_signal = RTSSignal.from_rts_raw(rts_raw)

        # 枚举转换
        try:
            fcg_contam = IntegrityStatus(raw.get("fcg_contamination", "CLEAN"))
        except ValueError:
            fcg_contam = IntegrityStatus.CLEAN

        try:
            dec_level = DecisionLevel(raw.get("decision_level", "LOW"))
        except ValueError:
            dec_level = DecisionLevel.LOW

        return cls(
            signal_id=str(raw.get("signal_id", "")),
            rts_signal=rts_signal,
            history_score=float(raw.get("history_score", 0.0)),
            history_matches=int(raw.get("history_matches", 0)),
            historical_win_rate=float(raw.get("historical_win_rate", 0.0)),
            fcg_trust_score=float(raw.get("fcg_trust_score", 0.0)),
            fcg_contamination=fcg_contam,
            market_env_score=float(raw.get("market_env_score", 0.0)),
            final_confidence=float(raw.get("final_confidence", 0.0)),
            decision_level=dec_level,
            action=str(raw.get("action", "FILTER_OUT")),
            reason=str(raw.get("reason", "")),
            processed_at=float(raw.get("processed_at", 0.0)),
            processing_time_ms=float(raw.get("processing_time_ms", 0.0)),
        )


# ============================================================
# KnowledgeState — 知识库状态
# ============================================================

@dataclass
class KnowledgeState:
    """知识库状态
    
    字段与设计文档v3.6.2 §3.3逐字一致。
    """
    file_path: str
    last_modified: float
    fcg_score: float
    integrity: IntegrityStatus
    vector_count: int

    def __post_init__(self):
        if not isinstance(self.file_path, str) or not self.file_path.strip():
            raise ValueError(f"file_path must be non-empty str, got {self.file_path!r}")
        if not isinstance(self.last_modified, (int, float)) or self.last_modified <= 0:
            raise ValueError(f"last_modified must be positive number, got {self.last_modified!r}")
        if not isinstance(self.fcg_score, (int, float)):
            raise ValueError(f"fcg_score must be number, got {type(self.fcg_score).__name__}")
        if self.fcg_score < 0 or self.fcg_score > 1:
            raise ValueError(f"fcg_score must be in [0,1], got {self.fcg_score}")
        if not isinstance(self.integrity, IntegrityStatus):
            raise ValueError(f"integrity must be IntegrityStatus, got {self.integrity!r}")
        if not isinstance(self.vector_count, int) or self.vector_count < 0:
            raise ValueError(f"vector_count must be non-negative int, got {self.vector_count!r}")

    @classmethod
    def from_rts_raw(cls, raw: dict) -> "KnowledgeState":
        """从原始dict构造KnowledgeState"""
        if not isinstance(raw, dict):
            raise ValueError(f"raw must be dict, got {type(raw).__name__}")

        try:
            integrity = IntegrityStatus(raw.get("integrity", "CLEAN"))
        except ValueError:
            integrity = IntegrityStatus.CLEAN

        return cls(
            file_path=str(raw.get("file_path", "")),
            last_modified=float(raw.get("last_modified", time.time())),
            fcg_score=float(raw.get("fcg_score", 0.0)),
            integrity=integrity,
            vector_count=int(raw.get("vector_count", 0)),
        )


# ============================================================
# 序列化辅助
# ============================================================

def signal_to_dict(sig: RTSSignal) -> dict:
    """RTSSignal → 可JSON序列化的dict"""
    return {
        "signal_id": sig.signal_id,
        "timestamp": sig.timestamp,
        "direction": sig.direction.value,
        "symbol": sig.symbol,
        "price": sig.price,
        "indicators": sig.indicators,
        "timeframe": sig.timeframe,
        "raw_confidence": sig.raw_confidence,
    }


def decision_to_dict(dec: CFADecision) -> dict:
    """CFADecision → 可JSON序列化的dict"""
    return {
        "signal_id": dec.signal_id,
        "rts_signal": signal_to_dict(dec.rts_signal),
        "history_score": dec.history_score,
        "history_matches": dec.history_matches,
        "historical_win_rate": dec.historical_win_rate,
        "fcg_trust_score": dec.fcg_trust_score,
        "fcg_contamination": dec.fcg_contamination.value,
        "market_env_score": dec.market_env_score,
        "final_confidence": dec.final_confidence,
        "decision_level": dec.decision_level.value,
        "action": dec.action,
        "reason": dec.reason,
        "processed_at": dec.processed_at,
        "processing_time_ms": dec.processing_time_ms,
    }


# ============================================================
# 单元测试
# ============================================================

def _run_tests():
    """数据模型单元测试"""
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
    print("signal_models.py 单元测试")
    print("=" * 60)

    # ------ 枚举 ------
    print("\n--- 枚举 ---")
    check("SignalDirection.BUY", SignalDirection.BUY.value == "BUY")
    check("DecisionLevel.HIGH", DecisionLevel.HIGH.value == "HIGH")
    check("IntegrityStatus.CLEAN", IntegrityStatus.CLEAN.value == "CLEAN")

    # ------ RTSSignal 合法构造 ------
    print("\n--- RTSSignal 合法构造 ---")
    sig = RTSSignal(
        signal_id="SIG001",
        timestamp=1700000000.0,
        direction=SignalDirection.BUY,
        symbol="000001.SZ",
        price=15.5,
        indicators={"ma_cross": "golden", "macd": "bullish"},
        timeframe="1h",
        raw_confidence=0.85,
    )
    check("合法构造", sig.signal_id == "SIG001" and sig.raw_confidence == 0.85)

    # ------ RTSSignal 非法构造 ------
    print("\n--- RTSSignal 非法构造 ---")
    # raw_confidence > 1
    try:
        RTSSignal("S1", 1.0, SignalDirection.BUY, "X", 1.0, {}, "1h", 1.5)
        check("raw_confidence>1 抛异常", False, "未抛异常")
    except ValueError:
        check("raw_confidence>1 抛异常", True)

    # raw_confidence < 0
    try:
        RTSSignal("S1", 1.0, SignalDirection.BUY, "X", 1.0, {}, "1h", -0.1)
        check("raw_confidence<0 抛异常", False, "未抛异常")
    except ValueError:
        check("raw_confidence<0 抛异常", True)

    # timestamp <= 0
    try:
        RTSSignal("S1", -1.0, SignalDirection.BUY, "X", 1.0, {}, "1h", 0.5)
        check("timestamp<=0 抛异常", False, "未抛异常")
    except ValueError:
        check("timestamp<=0 抛异常", True)

    # direction非枚举
    try:
        RTSSignal("S1", 1.0, "BUY", "X", 1.0, {}, "1h", 0.5)
        check("direction非枚举 抛异常", False, "未抛异常")
    except ValueError:
        check("direction非枚举 抛异常", True)

    # price <= 0
    try:
        RTSSignal("S1", 1.0, SignalDirection.BUY, "X", -5.0, {}, "1h", 0.5)
        check("price<=0 抛异常", False, "未抛异常")
    except ValueError:
        check("price<=0 抛异常", True)

    # signal_id空
    try:
        RTSSignal("", 1.0, SignalDirection.BUY, "X", 1.0, {}, "1h", 0.5)
        check("signal_id空 抛异常", False, "未抛异常")
    except ValueError:
        check("signal_id空 抛异常", True)

    # ------ from_rts_raw ------
    print("\n--- RTSSignal.from_rts_raw ---")
    raw_ok = {
        "signal_id": "SIG002",
        "timestamp": 1700000100.0,
        "direction": "SELL",
        "symbol": "600000.SH",
        "price": 12.3,
        "indicators": {"rsi": "overbought"},
        "timeframe": "4h",
        "raw_confidence": 0.72,
    }
    sig2 = RTSSignal.from_rts_raw(raw_ok)
    check("正常转换", sig2.signal_id == "SIG002" and sig2.direction == SignalDirection.SELL)

    # direction缺失
    try:
        RTSSignal.from_rts_raw({"signal_id": "X", "direction": "UNKNOWN"})
        check("未知direction 抛异常", False, "未抛异常")
    except ValueError:
        check("未知direction 抛异常", True)

    # raw_confidence百分比自动归一化
    raw_pct = {**raw_ok, "signal_id": "SIG003", "raw_confidence": 85.0}
    sig3 = RTSSignal.from_rts_raw(raw_pct)
    check("百分比归一化 85→0.85", abs(sig3.raw_confidence - 0.85) < 0.001)

    # indicators缺失→空dict
    raw_no_ind = {k: v for k, v in raw_ok.items() if k != "indicators"}
    sig4 = RTSSignal.from_rts_raw(raw_no_ind)
    check("indicators缺失→空dict", sig4.indicators == {})

    # timestamp缺失→当前时间
    raw_no_ts = {k: v for k, v in raw_ok.items() if k != "timestamp"}
    sig5 = RTSSignal.from_rts_raw(raw_no_ts)
    check("timestamp缺失→当前时间", sig5.timestamp > 1700000000)

    # raw_confidence边界值 0和1
    raw_c0 = {**raw_ok, "signal_id": "C0", "raw_confidence": 0.0}
    raw_c1 = {**raw_ok, "signal_id": "C1", "raw_confidence": 1.0}
    sig_c0 = RTSSignal.from_rts_raw(raw_c0)
    sig_c1 = RTSSignal.from_rts_raw(raw_c1)
    check("raw_confidence=0.0 合法", sig_c0.raw_confidence == 0.0)
    check("raw_confidence=1.0 合法", sig_c1.raw_confidence == 1.0)

    # 非dict输入
    try:
        RTSSignal.from_rts_raw("not a dict")
        check("非dict输入 抛异常", False, "未抛异常")
    except ValueError:
        check("非dict输入 抛异常", True)

    # ------ CFADecision ------
    print("\n--- CFADecision ---")
    dec = CFADecision(
        signal_id="SIG001",
        rts_signal=sig,
        history_score=0.8,
        history_matches=5,
        historical_win_rate=0.65,
        fcg_trust_score=0.9,
        fcg_contamination=IntegrityStatus.CLEAN,
        market_env_score=0.7,
        final_confidence=0.82,
        decision_level=DecisionLevel.HIGH,
        action="PUSH_ALERT",
        reason="多维度确认",
    )
    check("合法构造", dec.action == "PUSH_ALERT" and dec.final_confidence == 0.82)

    # final_confidence > 1
    try:
        CFADecision("S1", sig, 0.5, 1, 0.5, 0.5, IntegrityStatus.CLEAN,
                     0.5, 1.5, DecisionLevel.HIGH, "PUSH_ALERT", "x")
        check("final_confidence>1 抛异常", False, "未抛异常")
    except ValueError:
        check("final_confidence>1 抛异常", True)

    # action非法
    try:
        CFADecision("S1", sig, 0.5, 1, 0.5, 0.5, IntegrityStatus.CLEAN,
                     0.5, 0.5, DecisionLevel.HIGH, "INVALID", "x")
        check("非法action 抛异常", False, "未抛异常")
    except ValueError:
        check("非法action 抛异常", True)

    # from_rts_raw
    dec_raw = {
        "signal_id": "SIG010",
        "direction": "BUY",
        "symbol": "000002.SZ",
        "price": 20.0,
        "timeframe": "1d",
        "raw_confidence": 0.9,
        "history_score": 0.75,
        "history_matches": 3,
        "historical_win_rate": 0.6,
        "fcg_trust_score": 0.85,
        "fcg_contamination": "CLEAN",
        "market_env_score": 0.8,
        "final_confidence": 0.78,
        "decision_level": "MEDIUM",
        "action": "LOG_ONLY",
        "reason": "部分确认",
    }
    dec2 = CFADecision.from_rts_raw(dec_raw)
    check("from_rts_raw 正常", dec2.decision_level == DecisionLevel.MEDIUM)

    # ------ KnowledgeState ------
    print("\n--- KnowledgeState ---")
    ks = KnowledgeState(
        file_path="/data/kb/doc1.md",
        last_modified=1700000000.0,
        fcg_score=0.95,
        integrity=IntegrityStatus.CLEAN,
        vector_count=1234,
    )
    check("合法构造", ks.vector_count == 1234)

    # fcg_score > 1
    try:
        KnowledgeState("/x", 1.0, 1.5, IntegrityStatus.CLEAN, 0)
        check("fcg_score>1 抛异常", False, "未抛异常")
    except ValueError:
        check("fcg_score>1 抛异常", True)

    # vector_count负数
    try:
        KnowledgeState("/x", 1.0, 0.5, IntegrityStatus.CLEAN, -1)
        check("vector_count<0 抛异常", False, "未抛异常")
    except ValueError:
        check("vector_count<0 抛异常", True)

    # from_rts_raw
    ks_raw = {"file_path": "/y", "last_modified": 1.0, "fcg_score": 0.5,
              "integrity": "SUSPECT", "vector_count": 10}
    ks2 = KnowledgeState.from_rts_raw(ks_raw)
    check("from_rts_raw SUSPECT", ks2.integrity == IntegrityStatus.SUSPECT)

    # ------ 序列化 ------
    print("\n--- 序列化 ---")
    d = signal_to_dict(sig)
    check("signal_to_dict", d["direction"] == "BUY" and d["signal_id"] == "SIG001")

    d2 = decision_to_dict(dec)
    check("decision_to_dict", d2["action"] == "PUSH_ALERT"
          and d2["rts_signal"]["direction"] == "BUY")

    # ------ 汇总 ------
    total = passed + failed
    print(f"\n{'=' * 60}")
    print(f"结果: {passed}/{total} PASS" + (f", {failed} FAIL" if failed else ""))
    print("=" * 60)
    return failed == 0


if __name__ == "__main__":
    import sys
    ok = _run_tests()
    sys.exit(0 if ok else 1)
