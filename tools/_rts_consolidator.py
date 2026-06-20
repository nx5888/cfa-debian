#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
_rts_consolidator.py — 信号合路器 (SignalConsolidator)
======================================================
合并实盘轨(live+frozen)和回测轨(backtest)信号。
实盘信号经仲裁后可推送，回测信号仅用于绩效累积。
"""
import time, logging, threading, heapq
from typing import List, Optional
from collections import deque

logger = logging.getLogger("cfa.rts.consolidator")


class SignalConsolidator:
    """信号合路器
    
    双 FIFO 缓冲: live 和 backtest 各自独立排队。
    消费时优先返回 live 信号，确保实盘延迟最低。
    """
    
    def __init__(self, live_maxlen: int = 1000, backtest_maxlen: int = 5000):
        self._live_lock = threading.Lock()
        self._backtest_lock = threading.Lock()
        self._live: deque = deque(maxlen=live_maxlen)
        self._backtest: deque = deque(maxlen=backtest_maxlen)
        self._live_consumed = 0
        self._backtest_consumed = 0
    
    def push_live(self, signal: dict):
        """推入实盘信号"""
        signal["_consolidated_at"] = time.time()
        signal["_signal_type"] = "live"
        with self._live_lock:
            self._live.append(signal)
    
    def push_backtest(self, signal: dict):
        """推入回测信号"""
        signal["_consolidated_at"] = time.time()
        signal["_signal_type"] = "backtest"
        with self._backtest_lock:
            self._backtest.append(signal)
    
    def consume(self, max_count: int = 20, signal_type: Optional[str] = None) -> List[dict]:
        """消费信号
        
        Args:
            max_count: 单次最大消费数
            signal_type: 指定类型消费, None=优先live后backtest
        Returns:
            信号列表
        """
        result = []
        
        if signal_type == "live" or signal_type is None:
            with self._live_lock:
                count = min(max_count, len(self._live))
                for _ in range(count):
                    result.append(self._live.popleft())
                self._live_consumed += count
        
        remaining = max_count - len(result)
        if remaining > 0 and (signal_type == "backtest" or signal_type is None):
            with self._backtest_lock:
                count = min(remaining, len(self._backtest))
                for _ in range(count):
                    result.append(self._backtest.popleft())
                self._backtest_consumed += count
        
        return result
    
    def live_pending(self) -> int:
        with self._live_lock:
            return len(self._live)
    
    def backtest_pending(self) -> int:
        with self._backtest_lock:
            return len(self._backtest)
    
    def stats(self) -> dict:
        return {
            "live_pending": self.live_pending(),
            "backtest_pending": self.backtest_pending(),
            "live_consumed": self._live_consumed,
            "backtest_consumed": self._backtest_consumed,
        }


_consolidator = None

def get_consolidator() -> SignalConsolidator:
    global _consolidator
    if _consolidator is None:
        _consolidator = SignalConsolidator()
    return _consolidator
