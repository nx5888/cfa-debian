#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
_rts_frozen_store.py — 固化信号存储 (FrozenSignalStore)
=====================================================
收盘确认的 K 线信号在此永久固化，永不重算。
存储格式: JSON 文件，按 {symbol}_{period}.json 分片。
路径: _memory_/rts_core/_frozen_signals/
"""
import json, time, logging, os, threading
from pathlib import Path
from typing import List, Optional

logger = logging.getLogger("cfa.rts.frozen")

BASE = Path(__file__).resolve().parent.parent
FROZEN_DIR = BASE / "rts_core" / "_frozen_signants"
FROZEN_DIR.mkdir(parents=True, exist_ok=True)


class FrozenSignalStore:
    """固化信号存储
    
    已确认 bar 的信号写入后永久只读，后续 detect_signals 跳过该 bar。
    """
    
    def __init__(self):
        self._lock = threading.Lock()
        self._cache: dict = {}  # {symbol_period: {bar_date: [signals]}}
    
    def _key(self, symbol: str, period: str) -> str:
        s = symbol.replace("sh", "").replace("sz", "")
        return f"{s}_{period}"
    
    def _path(self, key: str) -> Path:
        return FROZEN_DIR / f"{key}.json"
    
    def freeze(self, symbol: str, period: str, bar_date: str, signals: list) -> bool:
        """永久固化某根 bar 的信号"""
        key = self._key(symbol, period)
        with self._lock:
            if key not in self._cache:
                self._load(key)
            if key not in self._cache:
                self._cache[key] = {}
            if bar_date in self._cache.get(key, {}):
                return False  # 已固化，防重复写入
            entry = {
                "signals": signals,
                "frozen_at": time.time(),
            }
            self._cache.setdefault(key, {})[bar_date] = entry
            self._persist(key)
            return True
    
    def is_frozen(self, symbol: str, period: str, bar_date: str) -> bool:
        key = self._key(symbol, period)
        with self._lock:
            if key not in self._cache:
                self._load(key)
            return bar_date in self._cache.get(key, {})
    
    def get_frozen(self, symbol: str, period: str, bar_date: str) -> list:
        key = self._key(symbol, period)
        with self._lock:
            if key not in self._cache:
                self._load(key)
            entry = self._cache.get(key, {}).get(bar_date)
            return entry["signals"] if entry else []
    
    def get_frozen_range(self, symbol: str, period: str, start_date: str, end_date: str) -> list:
        """获取某段时间范围内的所有固化信号"""
        result = []
        key = self._key(symbol, period)
        with self._lock:
            if key not in self._cache:
                self._load(key)
            store = self._cache.get(key, {})
            for bar_date, entry in store.items():
                if start_date <= bar_date <= end_date:
                    result.extend(entry["signals"])
        return result
    
    def _load(self, key: str):
        fp = self._path(key)
        if fp.exists():
            try:
                self._cache[key] = json.loads(fp.read_text(encoding="utf-8"))
            except Exception as e:
                logger.warning(f"FrozenStore load failed {key}: {e}")
    
    def _persist(self, key: str):
        fp = self._path(key)
        data = self._cache.get(key, {})
        try:
            fp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception as e:
            logger.warning(f"FrozenStore persist failed {key}: {e}")
    
    def clear(self):
        """清空缓存和磁盘文件（测试/迁移用）"""
        with self._lock:
            self._cache.clear()
            import shutil
            if FROZEN_DIR.exists():
                shutil.rmtree(FROZEN_DIR)
                FROZEN_DIR.mkdir()


_frozen_store = None

def get_frozen_store() -> FrozenSignalStore:
    global _frozen_store
    if _frozen_store is None:
        _frozen_store = FrozenSignalStore()
    return _frozen_store
