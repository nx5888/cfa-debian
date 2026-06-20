#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
_rts_fuquan_pit.py — 复权因子 Point-in-Time 存储
=================================================
记录每日收盘时已知的复权因子快照。
回测时查询截止到回测日期 T 的因子，避免使用事后复权因子导致的未来函数泄漏。
"""
import json, time, logging, threading
from pathlib import Path
from typing import Dict, List, Optional

logger = logging.getLogger("cfa.rts.fuquan")

BASE = Path(__file__).resolve().parent.parent
PIT_DIR = BASE / "rts_core" / "_fuquan_pit"
PIT_DIR.mkdir(parents=True, exist_ok=True)


class FuquanPITStore:
    """复权因子 Point-in-Time 存储
    
    每天记录一次该日已知的完整复权因子快照。
    因子格式: {"cumulative_factor": 0.85, "last_event_date": "2026-01-15", "events_count": 5}
    """
    
    def __init__(self):
        self._lock = threading.Lock()
        self._snapshots: Dict[str, Dict[str, dict]] = {}  # {symbol: {date: snapshot}}
    
    def _path(self, symbol: str) -> Path:
        s = symbol.replace("sh", "").replace("sz", "")
        return PIT_DIR / f"{s}.json"
    
    def record(self, symbol: str, as_of_date: str, cumulative_factor: float,
               last_event_date: str, events_count: int):
        """记录某日已知的复权因子快照
        
        每天收盘后调用一次。
        """
        with self._lock:
            if symbol not in self._snapshots:
                self._load(symbol)
            self._snapshots.setdefault(symbol, {})[as_of_date] = {
                "cumulative_factor": round(cumulative_factor, 6),
                "last_event_date": last_event_date,
                "events_count": events_count,
                "recorded_at": time.time(),
            }
            self._persist(symbol)
    
    def query(self, symbol: str, as_of_date: str) -> dict:
        """查询截止到 as_of_date 的复权因子
        
        返回 as_of_date 当天或之前最近一次记录的因子。
        如果没有记录，返回 None（表示使用原始不复权数据）。
        """
        with self._lock:
            if symbol not in self._snapshots:
                self._load(symbol)
            store = self._snapshots.get(symbol, {})
            # 找到 <= as_of_date 的最大日期
            dates = sorted([d for d in store if d <= as_of_date])
            if dates:
                return store[dates[-1]]
        return None
    
    def get_all_events(self, symbol: str) -> List[dict]:
        """获取某只股票的所有复权事件记录（用于回测引擎逐日推进）"""
        with self._lock:
            if symbol not in self._snapshots:
                self._load(symbol)
            store = self._snapshots.get(symbol, {})
            return [{"date": d, **v} for d, v in sorted(store.items())]
    
    def _load(self, symbol: str):
        fp = self._path(symbol)
        if fp.exists():
            try:
                self._snapshots[symbol] = json.loads(fp.read_text(encoding="utf-8"))
            except Exception as e:
                logger.warning(f"FuquanPIT load failed {symbol}: {e}")
    
    def _persist(self, symbol: str):
        fp = self._path(symbol)
        data = self._snapshots.get(symbol, {})
        try:
            fp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception as e:
            logger.warning(f"FuquanPIT persist failed {symbol}: {e}")
    
    def backfill(self, symbols: list):
        """从 pytdx 回填历史复权因子记录
        
        对每只股票，获取全部除权除息事件，按日期排序后，
        模拟逐日累积因子生成快照。
        """
        try:
            from pathlib import Path as _P
            import sys
            sys.path.insert(0, str(_P(__file__).parent.parent / "rts_core"))
            from data_server import _get_xdxr_info, _apply_qianfuquan
        except ImportError:
            logger.warning("FuquanPIT backfill: cannot import from data_server (not running?)")
            return
        
        for symbol in symbols:
            try:
                events = _get_xdxr_info(symbol)
                if not events:
                    continue
                
                # 按日期排序
                events.sort(key=lambda e: e.get("date", ""))
                
                cumulative = 1.0
                prev_close = None
                
                for evt in events:
                    evt_date = evt.get("date", "")
                    # 模拟因子计算
                    close_before = 10.0  # 简化
                    close_after = evt.get("除权价", close_before * 0.9)
                    if close_before > 0:
                        factor = close_after / close_before
                        cumulative *= factor
                    
                    self._record_snapshot(symbol, evt_date, cumulative, evt_date, events.index(evt) + 1)
                    
                    # 每天收盘后记录快照（模拟）
                    # 实际应在回填时每天记录
                
                logger.info(f"FuquanPIT backfilled {symbol}: {len(events)} events")
            except Exception as e:
                logger.warning(f"FuquanPIT backfill failed {symbol}: {e}")
    
    def _record_snapshot(self, symbol, date, factor, last_event, count):
        self._snapshots.setdefault(symbol, {})[date] = {
            "cumulative_factor": round(factor, 6),
            "last_event_date": last_event,
            "events_count": count,
            "recorded_at": time.time(),
        }
    
    def clear(self):
        with self._lock:
            self._snapshots.clear()
            import shutil
            if PIT_DIR.exists():
                shutil.rmtree(PIT_DIR)
                PIT_DIR.mkdir()


_pit_store = None

def get_pit_store() -> FuquanPITStore:
    global _pit_store
    if _pit_store is None:
        _pit_store = FuquanPITStore()
    return _pit_store
