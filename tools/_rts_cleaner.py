#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
_rts_cleaner.py — 数据清洗管线
===============================
纯CPU。去重+异常检测+格式标准化。失败不阻断管线，返回原始数据。
"""
import hashlib, logging
from typing import List, Dict
from datetime import datetime

logger = logging.getLogger("cfa.rts.cleaner")

class DataCleaner:
    def clean_signals(self, signals: List[dict]) -> List[dict]:
        cleaned = []
        seen = set()
        for s in signals:
            try:
                symbol = s.get("symbol", "")
                ts = s.get("timestamp", 0)
                indicator = s.get("indicator", "")
                key = f"{symbol}_{ts}_{indicator}"
                if key in seen:
                    continue
                seen.add(key)
                stars = s.get("stars", 0)
                if not (1 <= stars <= 3):
                    logger.debug(f"signal {key}: invalid stars={stars}, skip")
                    continue
                direction = s.get("direction", "")
                if direction.upper() not in ("BUY", "SELL", "RESONANCE"):
                    logger.debug(f"signal {key}: invalid direction={direction}, skip")
                    continue
                cleaned.append(s)
            except Exception as e:
                logger.warning(f"clean_signal error: {e}, keeping raw")
                cleaned.append(s)
        return cleaned

    def clean_news(self, news: List[dict]) -> List[dict]:
        cleaned = []
        seen_hash = set()
        for n in news:
            try:
                title = n.get("title", "")
                if not title or len(title.strip()) < 3:
                    continue
                content_hash = n.get("content_hash") or hashlib.md5(title.encode()).hexdigest()[:8]
                if content_hash in seen_hash:
                    continue
                seen_hash.add(content_hash)
                date_str = n.get("date", "")
                if date_str:
                    try:
                        datetime.fromisoformat(date_str[:10])
                    except (ValueError, TypeError):
                        n["date"] = datetime.now().strftime("%Y-%m-%d")
                n["content_hash"] = content_hash
                cleaned.append(n)
            except Exception as e:
                logger.warning(f"clean_news error: {e}, keeping raw")
                cleaned.append(n)
        return cleaned

    def clean_quotes(self, quotes: List[dict]) -> List[dict]:
        cleaned = []
        seen = set()
        for q in quotes:
            try:
                symbol = q.get("symbol", "")
                key = f"{symbol}_{q.get('ts', 0)}"
                if key in seen:
                    continue
                seen.add(key)
                price = float(q.get("price", 0))
                if price <= 0:
                    continue
                change_pct = float(q.get("change_pct", 0))
                if abs(change_pct) > 0.11:
                    q["anomaly_flag"] = True
                else:
                    q["anomaly_flag"] = False
                cleaned.append(q)
            except Exception as e:
                logger.warning(f"clean_quote error: {e}, keeping raw")
                cleaned.append(q)
        return cleaned
