#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
_rts_quality.py — 数据质量监控
===============================
纯CPU。数据源健康+裁决质量+管道延迟三维监控。
"""
import time, logging
from typing import Dict, List
from collections import deque

logger = logging.getLogger("cfa.rts.quality")

class QualityMonitor:
    def __init__(self):
        from _rts_config import PANGU
        self.cfg = PANGU
        self._source_stats: Dict[str, deque] = {}
        self._arbitration_results = deque(maxlen=50)
        self._pipeline_latency = {"source": deque(maxlen=50), "bridge": deque(maxlen=50), "arbitration": deque(maxlen=50), "push": deque(maxlen=50)}
        self._queue_overflow_count = 0

    def check_queue_pressure(self, queue_size: int) -> dict:
        result = {"queue_size": queue_size, "overflow": False, "action": "none"}
        if queue_size > 50:
            result["overflow"] = True
            result["action"] = "drop_low_priority"
            result["reason"] = "queue depth > 50 (4-core CPU protection)"
            self._queue_overflow_count += 1
        return result

    @property
    def queue_overflow_count(self) -> int:
        return self._queue_overflow_count

    def record_source(self, source_name: str, ok: bool, latency_ms: float = 0):
        if source_name not in self._source_stats:
            self._source_stats[source_name] = deque(maxlen=20)
        self._source_stats[source_name].append((time.time(), ok, latency_ms))

    def record_arbitration(self, score: float, level: str):
        self._arbitration_results.append({"ts": time.time(), "score": score, "level": level})

    def record_latency(self, stage: str, latency_ms: float):
        if stage in self._pipeline_latency:
            self._pipeline_latency[stage].append(latency_ms)

    def check_source_health(self) -> dict:
        result = {}
        for name, records in self._source_stats.items():
            if not records:
                result[name] = {"status": "unknown", "success_rate": 0, "avg_latency_ms": 0, "last_ok_seconds_ago": -1}
                continue
            recent = list(records)[-10:]
            ok_count = sum(1 for r in recent if r[1])
            success_rate = ok_count / len(recent)
            avg_lat = sum(r[2] for r in recent if r[1]) / max(ok_count, 1)
            last_ok = max((r[0] for r in recent if r[1]), default=0)
            seconds_ago = time.time() - last_ok if last_ok > 0 else -1
            status = "healthy" if success_rate >= 0.8 else ("degraded" if success_rate >= 0.5 else "unavailable")
            result[name] = {"status": status, "success_rate": round(success_rate, 2), "avg_latency_ms": round(avg_lat, 0), "last_ok_seconds_ago": round(seconds_ago, 0)}
        return result

    def check_arbitration_quality(self) -> dict:
        if not self._arbitration_results:
            return {"failure_rate": 0, "high_ratio": 0, "avg_score": 0, "status": "no_data"}
        recent = list(self._arbitration_results)[-20:]
        high_count = sum(1 for r in recent if r["level"] == "HIGH")
        scores = [r["score"] for r in recent if r["score"] > 0]
        avg_score = sum(scores) / max(len(scores), 1)
        failure_rate = high_count / len(recent) if recent else 0
        status = "warning" if failure_rate > self.cfg["quality_warning_threshold"] else "normal"
        return {"failure_rate": round(failure_rate, 2), "high_ratio": round(high_count / max(len(recent), 1), 2), "avg_score": round(avg_score, 3), "status": status, "samples": len(recent)}

    def check_pipeline_latency(self) -> dict:
        result = {}
        for stage, records in self._pipeline_latency.items():
            if not records:
                result[stage] = {"avg_ms": 0, "max_ms": 0, "p95_ms": 0, "samples": 0}
                continue
            recent = list(records)[-20:]
            sorted_lat = sorted(recent)
            p95_idx = int(len(sorted_lat) * 0.95)
            result[stage] = {"avg_ms": round(sum(recent) / len(recent), 1), "max_ms": round(max(recent), 1), "p95_ms": round(sorted_lat[p95_idx], 1) if p95_idx < len(sorted_lat) else round(sorted_lat[-1], 1), "samples": len(recent)}
        return result

    def full_report(self) -> dict:
        return {"source_health": self.check_source_health(), "arbitration_quality": self.check_arbitration_quality(), "pipeline_latency": self.check_pipeline_latency(), "ts": time.time()}


_quality_monitor = None

def get_quality_monitor() -> QualityMonitor:
    global _quality_monitor
    if _quality_monitor is None:
        _quality_monitor = QualityMonitor()
    return _quality_monitor
