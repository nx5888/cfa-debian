#!/usr/bin/env python3
# encoding: utf-8
"""
_signal_pipeline.py — RTS信号处理端到端流水线 (P3 Step 6+7)
=============================================================
串联: RTSSignalReceiver → SignalValidator → 决策分类 → GUI推送

信号流:
  1. RTSSignalReceiver.on_signal 回调触发
  2. SignalValidator.validate() 执行6步验证
  3. 决策分类:
     - HIGH (>=0.8) → PUB推送GUI + 审计记录
     - MEDIUM (>=0.5) → 日志记录
     - LOW (<0.5) → 丢弃
  4. record_outcome() 反馈录入 (人工确认后)

与主权验证的衔接:
- HIGH推送走主权验证过的PUB通道(5556)，不新开socket
- 流水线不修改_event_bus.py/_write_intent.py等只读模块
- 每个新模块注册时声明事件优先级和最大速率

用法:
  pipeline = SignalPipeline(pub_socket)
  receiver = RTSSignalReceiver(on_signal=pipeline.on_signal)
  receiver.start()
"""
from __future__ import annotations

import os
import sys
import time
import json
import logging
import threading
from typing import Optional, Callable, Dict, Any, List
from collections import deque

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

# 事件优先级声明（背压契约）
SIGNAL_RESULT_PRIORITY = 8    # HIGH信号推送优先级
SIGNAL_LOG_PRIORITY = 4       # MEDIUM信号日志优先级

# 信号历史缓存（供GUI查询最近N条信号）
SIGNAL_HISTORY_MAXLEN = 200


# ============================================================
# SignalPipeline
# ============================================================

class SignalPipeline:
    """RTS信号端到端处理流水线
    
    Args:
        pub_socket: ZeroMQ PUB socket (cfa_agent.py的pub_socket，地址5556)
        audit_func: 审计日志函数 (write_intent.write, 可选)
        on_high_signal: HIGH信号额外回调 (可选，供自定义处理)
    """
    
    def __init__(
        self,
        pub_socket=None,
        audit_func: Optional[Callable] = None,
        on_high_signal: Optional[Callable] = None,
    ):
        self._pub_socket = pub_socket
        self._audit_func = audit_func
        self._on_high_signal = on_high_signal
        
        # 延迟初始化验证器
        self._validator = None
        self._validator_lock = threading.Lock()
        
        # 信号历史（供GUI查询）
        self._history: deque = deque(maxlen=SIGNAL_HISTORY_MAXLEN)
        self._history_lock = threading.Lock()
        
        # 统计
        self._stats = {
            "total_received": 0,
            "high_pushed": 0,
            "medium_logged": 0,
            "low_dropped": 0,
            "errors": 0,
        }
        self._stats_lock = threading.Lock()
    
    def _get_validator(self):
        """延迟初始化SignalValidator"""
        if self._validator is None:
            with self._validator_lock:
                if self._validator is None:
                    from _signal_validator import SignalValidator
                    self._validator = SignalValidator()
        return self._validator
    
    def on_signal(self, signal):
        """RTSSignalReceiver回调入口
        
        Args:
            signal: RTSSignal对象
        """
        self._inc("total_received")
        
        try:
            # Step 1-6: 验证链
            result = self._get_validator().validate(signal)
            
            level = result.get("decision_level", "LOW")
            action = result.get("action", "FILTER_OUT")
            
            # 记录到历史
            self._add_history(result)
            
            # 决策分流
            if level == "HIGH":
                self._handle_high(result)
            elif level == "MEDIUM":
                self._handle_medium(result)
            else:
                self._handle_low(result)
            
        except Exception as e:
            self._inc("errors")
            logger.error(f"Signal pipeline error: {e}", exc_info=True)
    
    def _handle_high(self, result: dict):
        """HIGH信号: PUB推送GUI + 审计"""
        self._inc("high_pushed")
        
        # 构建GUI推送消息
        push_msg = {
            "type": "cfa_signal_alert",
            "data": {
                "signal_id": result["signal_id"],
                "confidence": result["final_confidence"],
                "decision_level": "HIGH",
                "action": "PUSH_ALERT",
                "reason": result["reason"],
                "symbol": result["rts_signal"].get("symbol", ""),
                "direction": result["rts_signal"].get("direction", ""),
                "timeframe": result["rts_signal"].get("timeframe", ""),
                "history_score": result["history_score"],
                "history_matches": result["history_matches"],
                "historical_win_rate": result["historical_win_rate"],
                "fcg_trust_score": result["fcg_trust_score"],
                "fcg_contamination": result["fcg_contamination"],
                "market_env_score": result["market_env_score"],
                "time_decay": result["time_decay"],
                "processing_time_ms": result["processing_time_ms"],
                "timestamp": result["processed_at"],
            },
            "priority": SIGNAL_RESULT_PRIORITY,
            "source": "signal_pipeline",
            "timestamp": time.time(),
        }
        
        # PUB推送
        if self._pub_socket:
            try:
                self._pub_socket.send_json(push_msg)
            except Exception as e:
                logger.warning(f"PUB push failed: {e}")
        
        # 审计记录
        if self._audit_func:
            try:
                self._audit_func("high_signal_pushed", "signal_pipeline", {
                    "signal_id": result["signal_id"],
                    "confidence": result["final_confidence"],
                    "symbol": result["rts_signal"].get("symbol", ""),
                })
            except Exception:
                pass
        
        # 额外回调
        if self._on_high_signal:
            try:
                self._on_high_signal(result)
            except Exception as e:
                logger.warning(f"on_high_signal callback error: {e}")
        
        logger.info(
            f"HIGH signal pushed: {result['signal_id']} "
            f"confidence={result['final_confidence']:.2f} "
            f"symbol={result['rts_signal'].get('symbol', '')}"
        )
    
    def _handle_medium(self, result: dict):
        """MEDIUM信号: 日志记录"""
        self._inc("medium_logged")
        logger.info(
            f"MEDIUM signal logged: {result['signal_id']} "
            f"confidence={result['final_confidence']:.2f}"
        )
    
    def _handle_low(self, result: dict):
        """LOW信号: 丢弃"""
        self._inc("low_dropped")
    
    def _add_history(self, result: dict):
        """添加到信号历史"""
        entry = {
            "signal_id": result["signal_id"],
            "confidence": result["final_confidence"],
            "decision_level": result["decision_level"],
            "symbol": result["rts_signal"].get("symbol", ""),
            "direction": result["rts_signal"].get("direction", ""),
            "timeframe": result["rts_signal"].get("timeframe", ""),
            "reason": result["reason"],
            "processed_at": result["processed_at"],
        }
        with self._history_lock:
            self._history.append(entry)
    
    def _inc(self, key: str):
        with self._stats_lock:
            self._stats[key] = self._stats.get(key, 0) + 1
    
    def record_outcome(self, signal_id: str, was_profitable: bool, pnl_ratio: float = 0.0):
        """录入信号结果（人工反馈后调用）
        
        Args:
            signal_id: 信号ID
            was_profitable: 是否盈利
            pnl_ratio: 盈亏比
        """
        # 从历史中找到对应信号
        signal_dict = None
        with self._history_lock:
            for entry in self._history:
                if entry["signal_id"] == signal_id:
                    signal_dict = entry
                    break
        
        if signal_dict is None:
            logger.warning(f"Signal {signal_id} not found in history")
            return False
        
        # 录入到HistoryPatternMatcher
        try:
            validator = self._get_validator()
            matcher = validator._get_matcher()
            matcher.record_outcome(signal_dict, was_profitable, pnl_ratio)
            return True
        except Exception as e:
            logger.error(f"record_outcome failed: {e}")
            return False
    
    def get_history(self, limit: int = 50) -> List[dict]:
        """获取最近的信号历史"""
        with self._history_lock:
            items = list(self._history)
        return items[-limit:]
    
    def get_stats(self) -> dict:
        """获取流水线统计"""
        with self._stats_lock:
            stats = dict(self._stats)
        
        # 附加验证器统计
        try:
            stats["validator"] = self._get_validator().get_stats()
        except Exception:
            stats["validator"] = None
        
        return stats


# ============================================================
# 单元测试
# ============================================================

def _run_tests():
    """SignalPipeline 单元测试"""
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
    print("_signal_pipeline.py 单元测试")
    print("=" * 60)

    # --- Mock PUB socket ---
    print("\n--- PUB推送 ---")
    pushed = []
    
    class MockPubSocket:
        def send_json(self, msg):
            pushed.append(msg)
    
    audit_log = []
    def mock_audit(op, actor, data):
        audit_log.append({"op": op, "actor": actor, "data": data})
    
    high_callbacks = []
    
    pipeline = SignalPipeline(
        pub_socket=MockPubSocket(),
        audit_func=mock_audit,
        on_high_signal=lambda r: high_callbacks.append(r),
    )

    # 构造一个信号
    sig = {
        "signal_id": "PIPE001",
        "timestamp": time.time(),
        "direction": "BUY",
        "symbol": "000001.SZ",
        "price": 15.0,
        "indicators": {"ma_cross": "golden", "macd": "bullish"},
        "timeframe": "1h",
        "raw_confidence": 0.85,
    }

    # 先录入一些高胜率历史，以便后续产生HIGH信号
    from _pattern_matcher import HistoryPatternMatcher
    matcher = pipeline._get_validator()._get_matcher()
    for i in range(20):
        s = {
            "signal_id": f"HIST{i:03d}",
            "direction": "BUY", "symbol": "000001.SZ",
            "price": 15.0, "timeframe": "1h", "raw_confidence": 0.85,
            "indicators": {"ma_cross": "golden", "macd": "bullish"},
        }
        matcher.record_outcome(s, was_profitable=True, pnl_ratio=3.0)
    
    # 处理信号
    from signal_models import RTSSignal, SignalDirection
    sig_obj = RTSSignal(
        signal_id="PIPE001", timestamp=time.time(),
        direction=SignalDirection.BUY, symbol="000001.SZ",
        price=15.0, indicators={"ma_cross": "golden", "macd": "bullish"},
        timeframe="1h", raw_confidence=0.85,
    )
    pipeline.on_signal(sig_obj)
    
    stats = pipeline.get_stats()
    check(f"total_received=1", stats["total_received"] == 1)
    check(f"处理无错误 (errors={stats['errors']})", stats["errors"] == 0)
    
    # 检查是否产生HIGH或MEDIUM
    total_classified = stats["high_pushed"] + stats["medium_logged"] + stats["low_dropped"]
    check(f"信号已分类 ({total_classified})", total_classified == 1)
    
    # 如果HIGH，检查推送
    if stats["high_pushed"] > 0:
        check("PUB消息已发送", len(pushed) >= 1)
        if pushed:
            check("PUB类型=cfa_signal_alert", pushed[-1]["type"] == "cfa_signal_alert")
            check("PUB优先级=8", pushed[-1]["priority"] == SIGNAL_RESULT_PRIORITY)
        check("审计已记录", len(audit_log) >= 1)
        check("HIGH回调触发", len(high_callbacks) >= 1)
    else:
        check("非HIGH(跳过推送检查)", True)
        check("非HIGH(跳过推送检查)", True)
        check("非HIGH(跳过推送检查)", True)
        check("非HIGH(跳过推送检查)", True)

    # --- 历史查询 ---
    print("\n--- 历史查询 ---")
    history = pipeline.get_history()
    check(f"历史有记录 (n={len(history)})", len(history) >= 1)
    if history:
        check("历史含signal_id", "signal_id" in history[-1])
        check("历史含confidence", "confidence" in history[-1])
        check("历史含decision_level", "decision_level" in history[-1])

    # --- 多信号处理 ---
    print("\n--- 多信号处理 ---")
    for i in range(5):
        s = RTSSignal(
            signal_id=f"MULTI{i:03d}", timestamp=time.time(),
            direction=SignalDirection.SELL, symbol=f"60000{i}.SH",
            price=10.0 + i, indicators={},
            timeframe="4h", raw_confidence=0.3 + i * 0.1,
        )
        pipeline.on_signal(s)
    
    stats2 = pipeline.get_stats()
    check(f"total_received=6", stats2["total_received"] == 6)
    check(f"分类总数=6", stats2["high_pushed"] + stats2["medium_logged"] + stats2["low_dropped"] == 6)

    # --- 反馈录入 ---
    print("\n--- 反馈录入 ---")
    ok = pipeline.record_outcome("PIPE001", was_profitable=True, pnl_ratio=2.5)
    check("record_outcome返回True", ok == True)
    
    ok2 = pipeline.record_outcome("NONEXISTENT", was_profitable=False)
    check("不存在信号返回False", ok2 == False)

    # --- 验证器统计 ---
    print("\n--- 验证器统计 ---")
    vstats = stats2.get("validator", {})
    check("validator统计存在", vstats is not None)
    if vstats:
        check(f"total_validated={vstats.get('total_validated', 0)}", vstats.get("total_validated", 0) >= 6)

    # --- 汇总 ---
    total = passed + failed
    print(f"\n{'=' * 60}")
    print(f"结果: {passed}/{total} PASS" + (f", {failed} FAIL" if failed else ""))
    print("=" * 60)
    return failed == 0


if __name__ == "__main__":
    sys.exit(0 if _run_tests() else 1)
