#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
_vector_stats.py — 向量库缓存命中率追踪
========================================
轻量级计数器：记录每次向量检索的命中/未命中，计算 keyspace_hits / total_queries
"""

import json, time, threading
from pathlib import Path

STATS_FILE = Path(__file__).resolve().parent.parent / "_cache" / "vector_stats.json"
_LOCK = threading.Lock()

def _load():
    try:
        if STATS_FILE.exists():
            return json.loads(STATS_FILE.read_text(encoding="utf-8"))
    except:
        pass
    return {"total": 0, "hits": 0, "misses": 0, "last_reset": time.time()}

def _save(data):
    STATS_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATS_FILE.write_text(json.dumps(data), encoding="utf-8")

def record_hit():
    """记录一次命中（检索到有效结果）"""
    with _LOCK:
        d = _load()
        d["total"] += 1
        d["hits"] += 1
        _save(d)

def record_miss():
    """记录一次未命中（无结果或低分）"""
    with _LOCK:
        d = _load()
        d["total"] += 1
        d["misses"] += 1
        _save(d)

def get_stats() -> dict:
    """获取缓存命中率统计"""
    d = _load()
    total = d.get("total", 0)
    hits = d.get("hits", 0)
    rate = round(hits / total * 100, 1) if total > 0 else 0
    return {
        "total_queries": total,
        "cache_hits": hits,
        "cache_misses": d.get("misses", 0),
        "hit_rate": rate,
        "last_reset": d.get("last_reset", 0)
    }
