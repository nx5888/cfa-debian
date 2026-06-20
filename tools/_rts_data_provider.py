# -*- coding: utf-8 -*-
"""
_rts_data_provider.py — Data aggregation layer (v2.3)
=====================================================
Purpose:
  1. Cache management (TTL+LRU+data freshness check)
  2. Dimension orchestration (6 dimensions)
  3. Quality monitoring
  4. Global timeout control

Layer position:
  ArbitrationEngine -> DataProvider -> DataSourceAdapter -> _rts_source

V2.3 fixes:
  - B-01: Does NOT import _rts_source directly — uses DataSourceAdapter only
  - B-03: Cache lives here (DataProvider) — DataSourceAdapter has no cache
  - B-05: Cache read includes data timestamp freshness check
  - O-01: fetch_all_dimensions() with global timeout=10s
  - D-05: Fallback via DataSourceAdapter's primary/backup mechanism
"""
import time
import logging
from typing import Dict, Optional, Callable

logger = logging.getLogger("cfa.rts.data_provider")


class DataProvider:
    """Data aggregation layer.
    
    Single cache owner. All data fetched through DataSourceAdapter.
    No direct import of _rts_source.
    """
    def __init__(self):
        from _rts_data_source_adapter import DataSourceAdapter
        self.source = DataSourceAdapter()
        # Cache (TTL + LRU + data freshness)
        self.cache: Dict[str, dict] = {}
        self.cache_ttl = 300  # 5 minutes default
        self.max_cache_size = 1000
        # Quality metrics
        self.quality_metrics: Dict[str, dict] = {}

    # ── cache (B-03: single cache owner) ───────────────────

    def _get_cached(self, key: str, ttl: int = None) -> Optional[dict]:
        """Cache read with data freshness check (B-05).
        
        Two-layer expiry check:
          1. Cache entry age < TTL
          2. Data internal timestamp < 2x TTL (guard against stale data)
        """
        entry = self.cache.get(key)
        if entry is None:
            return None
        max_age = ttl or self.cache_ttl
        age = time.time() - entry.get("ts", 0)
        if age > max_age:
            del self.cache[key]
            return None
        # B-05: check data timestamp freshness
        data = entry.get("data", {})
        if isinstance(data, dict):
            data_ts = data.get("timestamp")
            if data_ts is not None:
                data_age = time.time() - data_ts
                if data_age > max_age * 2:
                    logger.debug(f"Cache stale (data {data_age:.0f}s > {max_age*2}s): {key}")
                    del self.cache[key]
                    return None
        return data

    def _set_cache(self, key: str, data: dict):
        """Cache write with LRU eviction."""
        self.cache[key] = {"data": data, "ts": time.time()}
        if len(self.cache) > self.max_cache_size:
            oldest = min(self.cache.keys(), key=lambda k: self.cache[k]["ts"])
            del self.cache[oldest]

    def _record_quality(self, name: str, ok: bool, latency: float):
        if name not in self.quality_metrics:
            self.quality_metrics[name] = {"total": 0, "ok": 0, "latency_sum": 0.0}
        m = self.quality_metrics[name]
        m["total"] += 1
        if ok:
            m["ok"] += 1
        m["latency_sum"] += latency

    # ── 6 dimension fetch methods ─────────────────────────

    def fetch_market_trend(self) -> dict:
        """Market trend (with cache)."""
        cached = self._get_cached("market_trend")
        if cached:
            return cached
        start = time.time()
        try:
            raw = self.source.fetch_market_trend()
            if raw is None:
                raise ValueError("source returned None")
            result = {
                "market_status": raw["market_status"],
                "confidence": raw.get("confidence", 0.5),
                "timestamp": raw.get("timestamp", time.time()),
            }
            self._set_cache("market_trend", result)
            self._record_quality("market_trend", True, time.time() - start)
            return result
        except Exception as e:
            self._record_quality("market_trend", False, time.time() - start)
            logger.warning(f"fetch_market_trend fail: {e}")
            return {"market_status": "unknown", "confidence": 0.3}

    def fetch_fundamental(self, symbol: str) -> dict:
        """Fundamental data (with cache)."""
        cache_key = f"fundamental_{symbol}"
        cached = self._get_cached(cache_key)
        if cached:
            return cached
        start = time.time()
        try:
            raw = self.source.fetch_fundamental(symbol)
            if raw is None:
                raise ValueError("source returned None")
            pe = raw.get("pe_ratio", 0)
            roe = raw.get("roe", 0)
            risk_flags = []
            if pe > 100:
                risk_flags.append("overvalued")
            if roe < 5:
                risk_flags.append("low_profitability")
            result = {
                "pe_ratio": pe,
                "roe": roe,
                "risk_flags": risk_flags,
                "fallback": False,
                "timestamp": raw.get("timestamp", time.time()),
            }
            self._set_cache(cache_key, result)
            self._record_quality(f"fundamental_{symbol}", True, time.time() - start)
            return result
        except Exception as e:
            self._record_quality(f"fundamental_{symbol}", False, time.time() - start)
            return {"pe_ratio": 0, "roe": 0, "risk_flags": [], "fallback": True}

    def fetch_moneyflow_detailed(self, symbol: str) -> dict:
        """Money flow (B-04: based on standardized contract, no raw fields)."""
        cache_key = f"moneyflow_{symbol}"
        cached = self._get_cached(cache_key)
        if cached:
            return cached
        start = time.time()
        try:
            raw = self.source.fetch_moneyflow(symbol)
            if raw is None:
                raise ValueError("source returned None")
            result = {
                "inflow_ratio": raw.get("inflow_ratio", 0.5),
                "super_large_net": raw.get("super_large_net", 0),
                "fallback": False,
                "timestamp": raw.get("timestamp", time.time()),
            }
            self._set_cache(cache_key, result)
            self._record_quality(f"moneyflow_{symbol}", True, time.time() - start)
            return result
        except Exception as e:
            self._record_quality(f"moneyflow_{symbol}", False, time.time() - start)
            return {"inflow_ratio": 0.5, "super_large_net": 0, "fallback": True}

    def fetch_sentiment_daily(self, symbol: str) -> dict:
        """Sentiment (Phase 2 stub)."""
        cache_key = f"sentiment_{symbol}"
        cached = self._get_cached(cache_key)
        if cached:
            return cached
        raw = self.source.fetch_sentiment()
        result = {
            "sentiment_score": raw.get("sentiment_score", 0.5) if raw else 0.5,
            "fallback": True,
            "timestamp": time.time(),
        }
        self._set_cache(cache_key, result)
        return result

    def fetch_northbound_flow(self) -> dict:
        """Northbound (Phase 2 stub)."""
        cached = self._get_cached("northbound_flow")
        if cached:
            return cached
        raw = self.source.fetch_northbound()
        result = {
            "net_flow": raw.get("net_flow", 0) if raw else 0,
            "trend": raw.get("trend", "neutral") if raw else "neutral",
            "fallback": True,
            "timestamp": time.time(),
        }
        self._set_cache("northbound_flow", result)
        return result

    def fetch_sector_rotation(self) -> dict:
        """Sector rotation (Phase 2 stub)."""
        cached = self._get_cached("sector_rotation")
        if cached:
            return cached
        raw = self.source.fetch_sector_rotation()
        result = {
            "sector_trend": raw.get("sector_trend", "neutral") if raw else "neutral",
            "fallback": True,
            "timestamp": time.time(),
        }
        self._set_cache("sector_rotation", result)
        return result

    # ── global timeout (O-01) ─────────────────────────────

    def fetch_all_dimensions(self, symbol: str,
                             timeout: float = 10.0) -> dict:
        """Fetch all 6 dimensions with global timeout control.
        
        Args:
            symbol: Stock symbol
            timeout: Max total seconds (default 10.0)
        
        Returns:
            dict with dimension name -> dimension data
        """
        deadline = time.time() + timeout
        result = {}
        fetchers = [
            ("market", lambda: self.fetch_market_trend()),
            ("fundamental", lambda: self.fetch_fundamental(symbol)),
            ("moneyflow", lambda: self.fetch_moneyflow_detailed(symbol)),
            ("sentiment", lambda: self.fetch_sentiment_daily(symbol)),
            ("northbound", self.fetch_northbound_flow),
            ("sector", self.fetch_sector_rotation),
        ]
        for name, fetcher in fetchers:
            if time.time() >= deadline:
                logger.warning(f"fetch_all_dimensions timeout at {name}")
                result[name] = self._default_for(name)
                continue
            result[name] = fetcher()
        return result

    @staticmethod
    def _default_for(dim: str) -> dict:
        defaults = {
            "market": {"market_status": "unknown", "confidence": 0.3},
            "fundamental": {"pe_ratio": 0, "roe": 0, "risk_flags": [], "fallback": True},
            "moneyflow": {"inflow_ratio": 0.5, "fallback": True},
            "sentiment": {"sentiment_score": 0.5, "fallback": True},
            "northbound": {"net_flow": 0, "trend": "neutral", "fallback": True},
            "sector": {"sector_trend": "neutral", "fallback": True},
        }
        return defaults.get(dim, {})

    # ── quality report ────────────────────────────────────

    def get_quality_report(self) -> dict:
        """Full quality report including own metrics and source health."""
        report = {}
        for name, m in self.quality_metrics.items():
            t = m.get("total", 0)
            if t > 0:
                report[name] = {
                    "success_rate": round(m.get("ok", 0) / t, 3),
                    "avg_latency": round(m.get("latency_sum", 0) / t, 3),
                    "total": t,
                }
        report["cache_size"] = len(self.cache)
        report["source_health"] = self.source.get_health_report()
        report["circuit_breakers"] = self.source.get_breaker_status()
        return report
