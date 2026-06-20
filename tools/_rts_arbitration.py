#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
_rts_arbitration.py — L4 signal arbitration engine (v2.3)
==========================================================
10-dimension fused arbitration:
  - 4 legacy dimensions: fusion + FCG semantics + LLM news + history
  - 6 new dimensions (v2.3): market trend + fundamental + moneyflow
    + sentiment + northbound + sector rotation
Output: HIGH/MEDIUM/LOW/BLOCKED + signal lifecycle tracking

V2.3 changes:
  - D-01: 6 new dimension scores integrated
  - D-04: Time decay by signal period
  - B-06: arbitrate_dry_run() — pure computation, no logging/ChromaDB/stats
  - O-05: Market risk multiplier (0.3x) instead of simple subtraction
  - O-02: Level distribution monitoring + quality alert
"""
import time, math, logging
from typing import List, Dict, Optional
from datetime import datetime

logger = logging.getLogger("cfa.rts.arbitration")


class ArbitrationEngine:
    def __init__(self):
        # Load FCG keywords from config
        try:
            from pathlib import Path
            import json as _fj
            _fp = Path(__file__).parent.parent / "config" / "fcg_keywords.json"
            if _fp.exists():
                _fcg_data = _fj.loads(_fp.read_text(encoding="utf-8"))
                self._fcg_keywords = _fcg_data.get("fcg_keywords", {})
                self._fcg_defaults = _fcg_data.get("fcg_defaults", {})
            else:
                self._fcg_keywords = {}
                self._fcg_defaults = {}
        except:
            self._fcg_keywords = {}
            self._fcg_defaults = {}
        from _rts_config import ARBITRATION, FAULT_TOLERANCE
        self.cfg = ARBITRATION
        self.fault = FAULT_TOLERANCE
        self._sentiment_analyzer = None
        self._chroma_ready = False
        self._history_cache: Dict[str, dict] = {}
        self._history_cache_ttl = 180
        self._name_cache: Dict[str, str] = {}
        self._init_chroma()
        self._init_name_cache()
        # Legacy stats
        self._stats = {"total": 0, "high": 0, "medium": 0, "low": 0,
                       "blocked": 0, "errors": 0}
        # O-02: level distribution tracking
        self._level_ts: List[tuple] = []  # [(timestamp, level), ...]
        # DataProvider (v2.3 new)
        self._init_data_provider()

    def _init_chroma(self):
        try:
            import threading
            result = []
            error = []
            def _init():
                try:
                    from _chroma_concurrent import get_chroma_client
                    c = get_chroma_client().get_or_create_collection("rts_memory")
                    result.append(c)
                except Exception as e:
                    error.append(e)
            t = threading.Thread(target=_init, daemon=True)
            t.start()
            t.join(timeout=5.0)
            if t.is_alive():
                logger.warning("ChromaDB init timeout (5s), disabled")
                self._chroma_ready = False
                return
            if error:
                raise error[0]
            self.chroma = result[0]
            self._chroma_ready = True
        except Exception as e:
            logger.warning(f"ChromaDB unavailable: {e}")
            self._chroma_ready = False

    def _init_name_cache(self):
        try:
            import json, os
            fp = os.path.join(os.path.dirname(os.path.dirname(
                os.path.abspath(__file__))), "rts_core", "search_cache.json")
            if os.path.exists(fp):
                with open(fp, "r", encoding="utf-8") as f:
                    cache = json.load(f)
                stock_list = cache.get("cache", [])
                if isinstance(stock_list, list):
                    for item in stock_list:
                        if len(item) >= 2 and item[1]:
                            self._name_cache[item[0].replace("sh", "").replace("sz", "")] = item[1]
        except Exception:
            pass

    def _init_data_provider(self):
        """Initialize DataProvider (v2.3). Graceful fallback if unavailable."""
        try:
            from _rts_data_provider import DataProvider
            self.data_provider = DataProvider()
            logger.info("DataProvider ready")
        except Exception as e:
            logger.warning(f"DataProvider init failed: {e}")
            self.data_provider = None

    def _lookup_name(self, symbol: str) -> str:
        return self._name_cache.get(symbol.replace("sh", "").replace("sz", ""), symbol)

    def _get_sentiment(self):
        if self._sentiment_analyzer is None:
            try:
                from _rts_sentiment import LLMSentimentAnalyzer
                self._sentiment_analyzer = LLMSentimentAnalyzer()
            except Exception as e:
                logger.warning(f"Sentiment analyzer init failed: {e}")
        return self._sentiment_analyzer

    # ── main arbitrate ────────────────────────────────────

    def arbitrate(self, signal: dict, mode: str = "live") -> dict:
        """10-dimension signal arbitration.
        
        Two-layer gate: signal_type assertion + market risk soft-block.
        Total execution timeout: 15 seconds (returns MEDIUM fallback).
        """
        _start = time.time()
        _ARB_TIMEOUT = 15.0
        
        def _check_timeout():
            if time.time() - _start > _ARB_TIMEOUT:
                raise TimeoutError(f"arbitration timeout ({_ARB_TIMEOUT}s)")
        
        self._stats["total"] += 1
        result = {
            "signal": signal, "stage": "ARBITRATED",
            "arbitrated_at": time.time(),
            "arbitrated_dt": datetime.now().isoformat(),
        }

        # Gate 1: signal_type assertion
        signal_type = signal.get("signal_type", "live")
        if signal_type != mode and not (mode == "live" and signal_type == "frozen") \
                and not (mode == "backtest" and signal_type in ("warmup",)):
            logger.warning(f"Gate blocked: signal_type={signal_type} != mode={mode}")
            self._record_level("BLOCKED")
            self._stats["blocked"] += 1
            return {"signal": signal, "decision_level": "BLOCKED",
                    "final_score": 0, "action": "NONE",
                    "error": f"signal_type mismatch: {signal_type} != {mode}"}

        try:
            _check_timeout()  # P2-2: 15s total timeout
            
            # ── legacy 4 dimensions ──
            fusion = self._compute_fusion(signal)
            fcg = self._compute_fcg(signal)
            news = self._compute_news(signal)
            history = self._compute_history(signal)

            _check_timeout()  # P2-2: 15s total timeout
            
            # ── new 6 dimensions (v2.3, D-01) ──
            market = self._fetch_dimension("market_trend",
                                           lambda: self.data_provider.fetch_market_trend(),
                                           {"market_status": "unknown", "confidence": 0.3})
            fundamental = self._fetch_dimension("fundamental",
                lambda: self.data_provider.fetch_fundamental(signal.get("symbol", "")),
                {"pe_ratio": 0, "roe": 0, "risk_flags": [], "fallback": True})
            moneyflow = self._fetch_dimension("moneyflow",
                lambda: self.data_provider.fetch_moneyflow_detailed(signal.get("symbol", "")),
                {"inflow_ratio": 0.5, "fallback": True})
            sentiment = self._fetch_dimension("sentiment",
                lambda: self.data_provider.fetch_sentiment_daily(signal.get("symbol", "")),
                {"sentiment_score": 0.5, "fallback": True})
            northbound = self._fetch_dimension("northbound",
                self.data_provider.fetch_northbound_flow,
                {"trend": "neutral", "fallback": True})
            sector = self._fetch_dimension("sector",
                self.data_provider.fetch_sector_rotation,
                {"sector_trend": "neutral", "fallback": True})

            # ── scoring ──
            market_score = self._score_market(market)
            fundamental_score = self._score_fundamental(fundamental)
            sentiment_score = sentiment.get("sentiment_score", 0.5)
            moneyflow_score = moneyflow.get("inflow_ratio", 0.5)
            northbound_score = self._score_northbound(northbound)
            sector_score = self._score_sector(sector)

            # D-04: time decay by signal period
            period = signal.get("period", "1d")
            decay_hours = self._get_decay_hours(period)
            age_hours = (time.time() - signal.get("timestamp", time.time())) / 3600
            time_decay = math.exp(-max(age_hours, 0) / decay_hours)

            # 10-dimension formula
            w = self.cfg  # weights
            raw_score = (
                fusion * w.get("fusion_weight", 0.20) +
                fcg["score"] * w.get("fcg_weight", 0.10) +
                market_score * w.get("market_weight", 0.15) +
                fundamental_score * w.get("fundamental_weight", 0.10) +
                moneyflow_score * w.get("moneyflow_weight", 0.10) +
                sentiment_score * w.get("sentiment_weight", 0.10) +
                northbound_score * w.get("northbound_weight", 0.05) +
                sector_score * w.get("sector_weight", 0.05) +
                news * w.get("news_weight", 0.05) +
                history * w.get("history_weight", 0.10)
            ) * time_decay

            # O-05: market risk multiplier (not simple subtraction)
            if market.get("market_status") == "risk":
                raw_score *= 0.3

            # 共振加分：短周期信号被同方向长周期信号确认时提升
            _resonance = signal.get("_resonance_boost", 0)
            if _resonance > 0:
                raw_score = raw_score + _resonance

            final_score = max(0.0, min(1.0, raw_score))
            level = self._classify_level(final_score)
            self._stats[level.lower()] += 1
            self._record_level(level)

            result.update({
                "final_score": round(final_score, 4),
                "decision_level": level,
                "action": self.cfg["decision_levels"].get(level, {}).get("action", "LOG_ONLY"),
                "components": {
                    "fusion_score": round(fusion, 3),
                    "fcg_score": round(fcg["score"], 3),
                    "market_score": round(market_score, 3),
                    "fundamental_score": round(fundamental_score, 3),
                    "sentiment_score": round(sentiment_score, 3),
                    "moneyflow_score": round(moneyflow_score, 3),
                    "northbound_score": round(northbound_score, 3),
                    "sector_score": round(sector_score, 3),
                    "news_sentiment": round(news, 3),
                    "history_win_rate": round(history, 3),
                    "time_decay": round(time_decay, 3),
                    "resonance_boost": round(_resonance, 3),
                },
                "market_status": market.get("market_status", "unknown"),
            })
            self._log_decision(signal, result)
            self._archive_to_chroma(signal, result)

        except Exception as e:
            logger.error(f"arbitration error: {e}", exc_info=True)
            self._stats["errors"] += 1
            self._record_level("ERROR")
            result.update({"final_score": 0.50, "decision_level": "MEDIUM",
                           "action": "LOG_ONLY", "error": str(e)})

        return result

    # ── B-06: dry run (no side effects) ───────────────────

    def arbitrate_dry_run(self, signal: dict) -> float:
        """Pure computation mode. No logging, no ChromaDB, no stats mutation.
        
        Returns: final_score (float 0.0-1.0) or 0.50 on error.
        """
        try:
            if self.data_provider is None:
                return 0.50

            market = self.data_provider.fetch_market_trend()
            fundamental = self.data_provider.fetch_fundamental(
                signal.get("symbol", ""))
            moneyflow = self.data_provider.fetch_moneyflow_detailed(
                signal.get("symbol", ""))
            sentiment = self.data_provider.fetch_sentiment_daily(
                signal.get("symbol", ""))
            northbound = self.data_provider.fetch_northbound_flow()
            sector = self.data_provider.fetch_sector_rotation()

            fusion = self._compute_fusion(signal)
            fcg = self._compute_fcg(signal)
            news = self._compute_news(signal)
            history = self._compute_history(signal)

            market_score = self._score_market(market)
            fundamental_score = self._score_fundamental(fundamental)
            sentiment_score = sentiment.get("sentiment_score", 0.5)
            moneyflow_score = moneyflow.get("inflow_ratio", 0.5)
            northbound_score = self._score_northbound(northbound)
            sector_score = self._score_sector(sector)

            period = signal.get("period", "1d")
            decay_hours = self._get_decay_hours(period)
            age_hours = (time.time() - signal.get("timestamp", time.time())) / 3600
            time_decay = math.exp(-max(age_hours, 0) / decay_hours)

            w = self.cfg
            raw = (
                fusion * w.get("fusion_weight", 0.20) +
                fcg["score"] * w.get("fcg_weight", 0.10) +
                market_score * w.get("market_weight", 0.15) +
                fundamental_score * w.get("fundamental_weight", 0.10) +
                moneyflow_score * w.get("moneyflow_weight", 0.10) +
                sentiment_score * w.get("sentiment_weight", 0.10) +
                northbound_score * w.get("northbound_weight", 0.05) +
                sector_score * w.get("sector_weight", 0.05) +
                news * w.get("news_weight", 0.05) +
                history * w.get("history_weight", 0.10)
            ) * time_decay

            if market.get("market_status") == "risk":
                raw *= 0.3

            return max(0.0, min(1.0, raw))
        except Exception:
            return 0.50

    # ── helpers ───────────────────────────────────────────

    def _fetch_dimension(self, name: str, fetcher, default: dict) -> dict:
        """Safe dimension fetch with fallback."""
        if self.data_provider is None:
            return default
        try:
            result = fetcher()
            return result if result is not None else default
        except Exception:
            return default

    def _get_decay_hours(self, period: str) -> float:
        """D-04: time decay by signal period."""
        decay_map = {"5m": 1.0, "15m": 2.0, "30m": 3.0,
                     "60m": 4.0, "1h": 4.0, "4h": 8.0,
                     "1d": 12.0, "1w": 48.0}
        return decay_map.get(period, self.cfg.get("time_decay_hours", 4.0))

    def _classify_level(self, score: float) -> str:
        if score >= self.cfg.get("high_threshold", 0.80):
            return "HIGH"
        if score >= self.cfg.get("medium_threshold", 0.50):
            return "MEDIUM"
        return "LOW"

    def _score_market(self, d: dict) -> float:
        """O-05: market multiplier on risk."""
        base = {"strong": 1.0, "bullish": 0.8, "neutral": 0.5,
                "cautious": 0.3, "risk": 0.0, "unknown": 0.5}
        return base.get(d.get("market_status", "unknown"), 0.5) * d.get("confidence", 0.5)

    def _score_fundamental(self, d: dict) -> float:
        if d.get("fallback"):
            return 0.5
        score = 0.5
        if "overvalued" in d.get("risk_flags", []):
            score -= 0.2
        if "low_profitability" in d.get("risk_flags", []):
            score -= 0.15
        if d.get("roe", 0) > 15:
            score += 0.1
        return max(0.0, min(1.0, score))

    def _score_northbound(self, d: dict) -> float:
        return {"positive": 1.0, "neutral": 0.5, "negative": 0.0}.get(
            d.get("trend", "neutral"), 0.5)

    def _score_sector(self, d: dict) -> float:
        return {"up": 1.0, "neutral": 0.5, "down": 0.0}.get(
            d.get("sector_trend", "neutral"), 0.5)

    # ── legacy computation methods (unchanged) ────────────

    def _compute_fusion(self, signal: dict) -> float:
        stars = signal.get("stars", 0)
        price = signal.get("price", 0.0)
        level_map = {"L1": 0.3, "L2": 0.6, "L3": 0.9}
        level_score = level_map.get(signal.get("level", ""), 0.5)
        star_weight = min(stars / 3.0, 1.0)
        return (star_weight * 0.4 + level_score * 0.4 + 0.2) if price > 0 \
            else (star_weight * 0.5 + level_score * 0.5)

    def _compute_fcg(self, signal: dict) -> dict:
        try:
            memo = signal.get("memo", "")
            if not memo:
                return {"score": 0.5, "trust": self.cfg["fcg_trust_default"]}
            key_signals = self._fcg_keywords if self._fcg_keywords else {
                "突破": 0.15, "金叉": 0.15, "放量": 0.12,
                "主力": 0.12, "涨停": 0.10, "利好": 0.10,
                "强势": 0.08, "买入": 0.08, "拉升": 0.08,
                "龙头": 0.08, "死叉": -0.10, "破位": -0.10,
                "跌停": -0.10, "利空": -0.10, "减持": -0.10,
            }
            score = 0.50
            matched = 0
            for kw, delta in key_signals.items():
                if kw in memo:
                    score += delta
                    matched += 1
            score = max(0.0, min(1.0, score))
            trust = self.cfg.get("fcg_trust_default", 0.30) + (min(matched, 5) * 0.02)
            return {"score": round(score, 3), "trust": round(min(trust, 0.50), 3)}
        except Exception:
            return {"score": 0.50, "trust": self.cfg["fcg_trust_default"]}

    def _compute_news(self, signal: dict) -> float:
        """News sentiment (legacy, kept for backward compatibility).
        
        Falls back to default quickly if external APIs are unreachable.
        Uses short timeout to avoid blocking the arbitration flow.
        """
        try:
            symbol = signal.get("symbol", "")
            if not symbol:
                return self.cfg.get("news_default", 0.5)
            try:
                from _rts_source import fetch_news_eastmoney
                import threading
                news_result = []
                def _fetch():
                    try:
                        news_result.append(fetch_news_eastmoney(symbol))
                    except Exception:
                        news_result.append([])
                t = threading.Thread(target=_fetch, daemon=True)
                t.start()
                t.join(timeout=3.0)
                news = news_result[0] if news_result else []
            except Exception:
                news = []
            if not news:
                return self.cfg.get("news_default", 0.5)
            analyzer = self._get_sentiment()
            if analyzer is None:
                return self.cfg.get("news_default", 0.5)
            texts = [n.get("title", "") for n in news if n.get("title")]
            return analyzer.analyze(symbol, texts)
        except Exception:
            return self.cfg.get("news_default", 0.5)

    def _compute_history(self, signal: dict) -> float:
        if not self._chroma_ready:
            return 0.50
        try:
            symbol = signal.get("symbol", "")
            direction = signal.get("direction", "BUY")
            cache_key = f"{symbol}_{direction}"
            if cache_key in self._history_cache:
                entry = self._history_cache[cache_key]
                if time.time() - entry["ts"] < self._history_cache_ttl:
                    return entry["score"]
            # ChromaDB query with timeout
            import threading
            result = [None]
            def _q():
                try:
                    result[0] = self.chroma.query(
                        query_texts=[f"{symbol} {direction} signal"],
                        n_results=min(self.cfg["max_history_lookback"], 50))
                except Exception:
                    pass
            t = threading.Thread(target=_q, daemon=True)
            t.start()
            t.join(timeout=3.0)
            if t.is_alive() or result[0] is None:
                return 0.50
            results = result[0]
            metadatas = results.get("metadatas", [[]])[0]
            wins = sum(1 for m in metadatas if m and m.get("result") == "win")
            total = len(metadatas)
            score = wins / total if total > 0 else 0.50
            self._history_cache[cache_key] = {"score": score, "ts": time.time()}
            return score
        except Exception:
            return 0.50

    # ── logging & persistence ─────────────────────────────

    def _log_decision(self, signal: dict, result: dict):
        try:
            from _write_intent import write_intent
            name = self._lookup_name(signal.get("symbol", ""))
            write_intent("rts_arbitration", "rts_engine", {
                "symbol": signal.get("symbol", ""),
                "name": name,
                "direction": signal.get("direction", ""),
                "final_score": result.get("final_score", 0),
                "level": result.get("decision_level", "LOW"),
                "price": signal.get("price", 0),
                "indicator": signal.get("indicator", ""),
                "memo": signal.get("memo", ""),
                "period": signal.get("period", ""),
                "stars": signal.get("stars", 0),
                "signal_ts": signal.get("timestamp", 0),
                "signal_date": signal.get("date", ""),
                "bar_close_dt": signal.get("bar_close_dt", ""),
                "generated_at": signal.get("generated_at", 0),
                "arbitrated_at": result.get("arbitrated_at", time.time()),
                "components": result.get("components", {}),
                "market_status": result.get("market_status", ""),
            })
        except Exception:
            pass

    def _archive_to_chroma(self, signal: dict, result: dict):
        """B: RTS 双缓冲——先写本地日志，后台批量刷入 ChromaDB"""
        try:
            from _rts_buffer import append_arbitration
            append_arbitration(signal, result)
        except Exception as e:
            logger.warning(f"RTS 缓冲写入失败: {e}")

    def process_feedback(self, signal_id: str, result_value: str,
                         note: str = "") -> dict:
        if not self._chroma_ready:
            return {"ok": False, "error": "ChromaDB unavailable"}
        try:
            results = self.chroma.query(query_texts=[signal_id], n_results=1)
            ids = results.get("ids", [[]])[0]
            if not ids:
                return {"ok": False, "error": "signal not found"}
            meta = results.get("metadatas", [[{}]])[0][0] or {}
            meta["result"] = result_value
            meta["feedback_note"] = note
            meta["feedback_at"] = datetime.now().isoformat()
            meta["stage"] = "FEEDBACK_RECEIVED"
            self.chroma.update(ids=ids, metadatas=[meta])
            return {"ok": True, "signal_id": signal_id, "result": result_value}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    # ── O-02: level distribution & quality alert ──────────

    def _record_level(self, level: str):
        """Record signal level for distribution monitoring."""
        now = time.time()
        self._level_ts.append((now, level))
        # Keep only last 24h
        self._level_ts = [(t, l) for t, l in self._level_ts if t > now - 86400]

    def _get_level_distribution(self, window_hours: int = 1) -> dict:
        """Get level distribution for the last N hours."""
        cutoff = time.time() - window_hours * 3600
        recent = [l for t, l in self._level_ts if t > cutoff]
        total = len(recent)
        if total == 0:
            return {"total": 0}
        dist = {"total": total}
        for level in ("HIGH", "MEDIUM", "LOW", "BLOCKED", "ERROR"):
            cnt = recent.count(level)
            if cnt > 0:
                dist[level] = {"count": cnt, "ratio": round(cnt / total, 3)}
        return dist

    def stats(self) -> dict:
        """Extended stats with level distribution and quality alert."""
        s = dict(self._stats)
        s["level_distribution"] = {
            "1h": self._get_level_distribution(1),
            "4h": self._get_level_distribution(4),
            "24h": self._get_level_distribution(24),
        }
        # O-02: quality alert on blocked/error ratio
        dist_1h = s["level_distribution"]["1h"]
        total = dist_1h.get("total", 0)
        if total > 0:
            blocked = dist_1h.get("BLOCKED", {}).get("count", 0)
            errors = dist_1h.get("ERROR", {}).get("count", 0)
            blocked_ratio = blocked / total
            error_ratio = errors / total
            if blocked_ratio > 0.3 or error_ratio > 0.1:
                logger.warning(
                    f"QUALITY ALERT: "
                    f"blocked={blocked_ratio:.0%}, errors={error_ratio:.0%}"
                )
                s["quality_alert"] = {
                    "triggered": True,
                    "blocked_ratio": round(blocked_ratio, 3),
                    "error_ratio": round(error_ratio, 3),
                }
        return s
