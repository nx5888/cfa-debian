#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
_rts_bridge.py — RTS→CFA信号桥接
=================================
双通道接收(ZMQ SUB + HTTP Poll)→去重→生命周期标记→入队列。
复用CFA已有rts_signal_receiver.py和signal_models.py。
"""
import time, logging, heapq
from typing import List, Optional
from collections import OrderedDict

logger = logging.getLogger("cfa.rts.bridge")

class LRUDedupCache:
    def __init__(self, max_size: int = 2000):
        self.cache = OrderedDict()
        self.max_size = max_size

    def add(self, key: str):
        if key in self.cache:
            self.cache.move_to_end(key)
        else:
            self.cache[key] = time.time()
            if len(self.cache) > self.max_size:
                self.cache.popitem(last=False)

    def contains(self, key: str) -> bool:
        return key in self.cache

    def prune_old(self, max_age: float = 300):
        now = time.time()
        expired = [k for k, v in self.cache.items() if now - v > max_age]
        for k in expired:
            del self.cache[k]


class RTSBridge:
    def __init__(self):
        from _rts_config import RTS_SOURCE
        self.cfg = RTS_SOURCE
        self.receiver = None
        self.dedup = LRUDedupCache(max_size=2000)
        self.signal_queue: List[dict] = []
        self._last_polled: List[dict] = []  # cached for raw signal display
        self._last_poll = 0.0
        self._stats = {"received": 0, "deduped": 0, "queued": 0, "flow_controlled": 0}

    def _init_receiver(self):
        if self.receiver is not None:
            return
        try:
            from rts_signal_receiver import RTSSignalReceiver
            self.receiver = RTSSignalReceiver()
            logger.info("RTSSignalReceiver initialized")
        except Exception as e:
            logger.warning(f"RTSSignalReceiver unavailable: {e}")

    def poll(self) -> List[dict]:
        self._init_receiver()
        signals = []

        if self.receiver is None:
            return signals
        
        try:
            if hasattr(self.receiver, 'poll_all'):
                raw = self.receiver.poll_all()
            elif hasattr(self.receiver, 'poll'):
                raw = self.receiver.poll()
            else:
                return signals
            
            for r in raw:
                # Handle both dict (from HTTP poll) and object (from ZMQ)
                _g = lambda k,d: r.get(k, d) if isinstance(r, dict) else getattr(r, k, d)
                sig = {"symbol": _g("symbol", ""),
                       "timestamp": _g("timestamp", time.time()),
                       "date": _g("date", ""),
                       "indicator": _g("indicator", ""),
                       "stars": _g("stars", 0),
                       "level": _g("level", ""),
                       "direction": _g("direction", "BUY"),
                       "memo": _g("memo", ""),
                       "period": _g("period", ""),
                       "price": _g("price", 0.0),
                       "signal_id": _g("signal_id", ""),
                       "stage": "RECEIVED",
                       "received_at": time.time(),
                       "generated_at": time.time()}
                # ── 长周期信号补K线收盘时间 ──
                # 对日/周/月线纯日期信号，补全 bar_close_dt（K线收盘时间）用于识别信号时机
                # date/timestamp 字段保持原值不变，不影响去重
                sig["bar_close_dt"] = _g("date", "")
                if sig.get("period") in ("1d", "1w", "1M"):
                    try:
                        import datetime as _dt_tz
                        _d = _g("date", "")
                        if len(_d) == 10 and _d[4] == "-":  # 纯日期 YYYY-MM-DD
                            _dt_obj = _dt_tz.datetime.strptime(_d, "%Y-%m-%d")
                            sig["bar_close_dt"] = _dt_obj.replace(hour=15, minute=0, second=0).isoformat()
                    except (ValueError, OSError):
                        pass
                # ── 实时/回测分类（按周期类型分策略）──
                import datetime as _dt
                _period = sig.get("period", "")
                _now = _dt.datetime.now()
                if _period in ("1m", "5m", "15m", "30m", "60m"):
                    # 分钟级信号：有精确K线收盘时间，用 bar_close_dt，2h窗口
                    if sig.get("bar_close_dt"):
                        try:
                            _close = _dt.datetime.fromisoformat(sig["bar_close_dt"])
                            _delta = (_now - _close).total_seconds()
                            sig["live_status"] = "实时" if -300 <= _delta < 7200 else "回测"
                        except (ValueError, OSError):
                            sig["live_status"] = "回测"
                    else:
                        sig["live_status"] = "回测"
                else:
                    # 日/周/月线：直接用 date 判新鲜度，不看 generated_at（它是桥接层接收时间，不是信号生成时间）
                    _date_str = sig.get("date", "")
                    if _period == "1d" and len(_date_str) == 10:
                        try:
                            _signal_date = _dt.datetime.strptime(_date_str, "%Y-%m-%d").date()
                            _days_old = (_now.date() - _signal_date).days
                            # 当天/昨天→实时；周五信号周一→实时(跨3天)；其他→回测
                            _date_ok = _days_old <= 1 or (_days_old <= 3 and _now.date().weekday() == 0)
                        except:
                            _date_ok = False
                    elif _period == "1M" and len(_date_str) == 10:
                        # 月线：当前月或上个月→实时
                        try:
                            _signal_date = _dt.datetime.strptime(_date_str, "%Y-%m-%d").date()
                            _months_old = (_now.year - _signal_date.year) * 12 + _now.month - _signal_date.month
                            _date_ok = _months_old <= 1
                        except:
                            _date_ok = False
                    elif _period == "1w" and len(_date_str) == 10:
                        # 周线：当前周或上周→实时
                        try:
                            _signal_date = _dt.datetime.strptime(_date_str, "%Y-%m-%d").date()
                            _days_old = (_now.date() - _signal_date).days
                            _date_ok = _days_old <= 7
                        except:
                            _date_ok = False
                    else:
                        _date_ok = False
                    sig["live_status"] = "实时" if _date_ok else "回测"
                key = f"{sig['symbol']}_{sig['timestamp']}_{sig['indicator']}"
                if self.dedup.contains(key):
                    self._stats["deduped"] += 1
                    continue
                self.dedup.add(key)
                self._stats["received"] += 1
                signals.append(sig)
        except Exception as e:
            logger.warning(f"ZMQ poll error: {e}")

        self.dedup.prune_old(max_age=300)
        # 队列背压: 超过500条时在入口处丢弃LOW信号
        if len(self.signal_queue) > 500:
            # 只保留stars>=2或level>=L2的信号
            kept = [s for s in signals if s.get("stars", 0) >= 2 or s.get("level", "") in ("L2", "L3")]
            self._stats["flow_controlled"] += len(signals) - len(kept)
            signals = kept
        self.signal_queue.extend(signals)
        self._last_polled = signals[:]  # cache for raw signal display
        self._stats["queued"] += len(signals)
        self._last_poll = time.time()
        return signals

    def get_queue(self, max_count: int = 20) -> List[dict]:
        """Pop signals from queue, highest priority (stars+level) first"""
        count = min(len(self.signal_queue), max_count)
        level_map = {"L3": 3, "L2": 2, "L1": 1, "": 0}
        indexed = [(idx, s) for idx, s in enumerate(self.signal_queue[:count])]
        indexed.sort(key=lambda x: (-x[1].get("stars", 0), -level_map.get(x[1].get("level", ""), 0), x[0]))
        batch = [s for _, s in indexed]
        self.signal_queue = self.signal_queue[count:]
        return batch
        self.signal_queue = self.signal_queue[count:]
        return batch

    def queue_size(self) -> int:
        return len(self.signal_queue)

    def peek_last(self, max_count: int = 10) -> List[dict]:
        """Return latest polled signals without popping (for raw signal display)"""
        return self._last_polled[-max_count:] if self._last_polled else []

    def stats(self) -> dict:
        return {**self._stats, "queue_size": self.queue_size(), "last_poll_ago": round(time.time() - self._last_poll, 1)}


# === V6 Signal State Machine ===
from enum import Enum
class SignalState(Enum):
    NEW = "new"
    PROCESSING = "processing"
    COMPLETED = "completed"
    SUSPENDED = "suspended"
    EXPIRED = "expired"

class SignalLifecycle:
    VALID = {
        SignalState.NEW: [SignalState.PROCESSING, SignalState.SUSPENDED],
        SignalState.PROCESSING: [SignalState.COMPLETED, SignalState.EXPIRED],
        SignalState.SUSPENDED: [SignalState.PROCESSING, SignalState.EXPIRED],
    }
    @staticmethod
    def is_trading_time():
        import datetime
        now = datetime.datetime.now()
        return not (now.weekday() >= 5 or now.hour < 9 or now.hour >= 15)
    @staticmethod
    def should_suspend():
        return not SignalLifecycle.is_trading_time()
