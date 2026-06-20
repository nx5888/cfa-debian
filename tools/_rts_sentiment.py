#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
_rts_sentiment.py — LLM新闻情感分析器
======================================
全API化，零本地模型。复用_qapi_config模型链+_open_accel缓存代理。
三层容错：超时→熔断→默认0.50。
"""
import json, hashlib, time, logging, re
from typing import List, Optional

logger = logging.getLogger("cfa.rts.sentiment")

class LLMSentimentAnalyzer:
    def __init__(self):
        from _rts_config import SENTIMENT, FAULT_TOLERANCE
        self.cfg = SENTIMENT
        self.fault = FAULT_TOLERANCE
        self.cache = {}
        self._fail_count = 0
        self._circuit_open = False
        self._circuit_opened_at = 0.0
        self._source_stats = {"eastmoney": 0, "llm": 0, "cache": 0, "fallback": 0}
        self._last_source = "未启用"

    def analyze(self, stock_code: str, news_texts: List[str], date: str = "", source: str = "") -> float:
        src = source or ("eastmoney" if news_texts else "无数据")
        self._last_source = src
        self._source_stats[src] = self._source_stats.get(src, 0) + 1
        if not news_texts:
            return self.cfg.get("news_default", self.fault.get("fallback_return_value", 0.50))

        content_hash = hashlib.md5("|".join(news_texts).encode()).hexdigest()[:8]
        cache_key = f"{stock_code}_{date}_{content_hash}"
        if cache_key in self.cache:
            entry = self.cache[cache_key]
            if time.time() - entry["ts"] < self.cfg["cache_ttl"]:
                return entry["score"]

        if self._check_circuit():
            return self._fallback("circuit_open", stock_code)

        for attempt in range(self.fault["retry_max"]):
            try:
                score = self._call_api(news_texts)
                if score is not None:
                    self._fail_count = 0
                    self.cache[cache_key] = {"score": score, "ts": time.time()}
                    self._log("ok", stock_code, score)
                    return score
            except Exception as e:
                logger.warning(f"sentiment attempt {attempt+1}: {e}")
                time.sleep(self.fault["retry_delay"])
        self._fail_count += 1
        return self._fallback("api_failure", stock_code)

    def _call_api(self, news_texts: List[str]) -> Optional[float]:
        news_joined = "\n".join(t[:200] for t in news_texts[:5])
        prompt = (
            "分析以下股票新闻的情感倾向。仅返回JSON，不要任何文字、解释或markdown标记。\n"
            '{"score": 0.0-1.0, "label": "positive/neutral/negative"}\n\n'
            '新闻："公司发布利好消息，业绩大幅增长" → {"score": 0.85, "label": "positive"}\n'
            '新闻："市场平稳，无明显波动" → {"score": 0.50, "label": "neutral"}\n'
            '新闻："公司面临监管处罚，股价下跌" → {"score": 0.15, "label": "negative"}\n\n'
            f"新闻：\n{news_joined}"
        )
        import requests
        for url in [self.cfg["api_url"], self.cfg.get("fallback_url", self.cfg["api_url"])]:
            try:
                resp = requests.post(url, headers={"Content-Type": "application/json"}, json={"model": self.cfg["model"], "messages": [{"role": "user", "content": prompt}], "max_tokens": 80}, timeout=self.cfg["timeout"])
                if resp.status_code != 200: continue
                content = resp.json()["choices"][0]["message"]["content"]
                # Strip markdown code fences
                content = re.sub(r'```(?:json)?\s*', '', content)
                content = content.replace('```', '')
                json_match = re.search(r'\{.*?\}', content, re.DOTALL)
                if json_match:
                    result = json.loads(json_match.group())
                    return max(0.0, min(1.0, float(result.get("score", self.fault["fallback_return_value"]))))
            except Exception: continue
        return None

    def _check_circuit(self) -> bool:
        if self._circuit_open:
            if time.time() - self._circuit_opened_at > self.fault["circuit_breaker_cooldown"]:
                self._circuit_open = False
                self._fail_count = 0
                return False
            return True
        if self._fail_count >= self.fault["circuit_breaker_threshold"]:
            self._circuit_open = True
            self._circuit_opened_at = time.time()
            return True
        return False

    def _fallback(self, reason: str, stock_code: str) -> float:
        val = self.fault["fallback_return_value"]
        self._log(reason, stock_code, val)
        return val

    def _log(self, op: str, stock: str, score: float):
        try:
            from _write_intent import write_intent
            write_intent(f"rts_sentiment_{op}", "rts_engine", {"stock": stock, "score": score})
        except Exception: pass

    def get_stats(self) -> dict:
        return {"cache_size": len(self.cache), "fail_count": self._fail_count, 
                "circuit_open": self._circuit_open, "last_source": self._last_source,
                "sources": self._source_stats}
