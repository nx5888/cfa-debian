#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
_rts_source.py — 多源数据采集器
===============================
全HTTP化，零GPU。内置反爬+降级+缓存。复用CFA已有_qapi_config。
"""
import os, json, hashlib, time, logging, threading
from typing import List, Dict, Optional
import requests
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeout

# P2-1: Shared thread pool for HTTP requests with hard timeout
_HTTP_EXECUTOR = ThreadPoolExecutor(max_workers=2, thread_name_prefix="rts_http")

logger = logging.getLogger("cfa.rts.source")

class AntiCrawlSession:
    def __init__(self):
        """HTTP会话封装：UA伪装 + 连接复用 + 令牌桶 + 指数退避"""
        from _rts_config import ANTI_CRAWL
        self.cfg = ANTI_CRAWL
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": self.cfg["user_agent"],
            "Accept": self.cfg["accept"],
            "Accept-Language": self.cfg["accept_language"],
            "Referer": self.cfg["referer"],
        })
        self._tokens = self.cfg["rate_limit_per_sec"]
        self._last_refill = time.time()
        self._lock = threading.Lock()
        self._fail_counts: Dict[str, int] = {}
        self._source_circuit_breakers: Dict[str, float] = {}  # source_name -> deadline_ts
        self._cb_lock = threading.Lock()
        _raw = os.environ.get("RTS_CB_COOLDOWN", "300")
        try:
            self._cb_cooldown = max(30, min(3600, int(_raw)))
        except (ValueError, TypeError):
            self._cb_cooldown = 300
            import logging as _lg
            _lg.warning(f"RTS_CB_COOLDOWN 值无效 '{_raw}'，使用默认 300s")
        # 熔断指标计数器（进程内，不依赖 Prometheus）
        self._cb_trips = {}      # source -> int（累计熔断触发次数）
        self._cb_blocks = {}     # source -> int（累计被拦截请求数）
        self._cb_last_trip = {}  # source -> float（上次熔断触发时间，monotonic）
        self.cache: Dict[str, dict] = {}
        # 东方财富API域名列表（TLS阻断时自动切换）
        self._eastmoney_domains = [
            "push2.eastmoney.com",
            "push.eastmoney.com",
            "push2ex.eastmoney.com",
            "quote.eastmoney.com",
        ]
        self._domain_index = 0
        self._domain_stats: Dict[str, dict] = {}  # domain -> {ok, fail, last_ts}

    def _consume_token(self):
        with self._lock:
            now = time.time()
            elapsed = now - self._last_refill
            self._tokens = min(self.cfg["rate_limit_per_sec"],
                               self._tokens + elapsed * self.cfg["rate_limit_per_sec"])
            self._last_refill = now
            if self._tokens < 1.0:
                wait = (1.0 - self._tokens) / self.cfg["rate_limit_per_sec"]
                time.sleep(wait)
                self._tokens = 0.0
            else:
                self._tokens -= 1.0

    def _is_source_dead(self, name: str) -> bool:
        """检查数据源是否在熔断冷却期内（单调时钟，防 NTP 跳变）"""
        with self._cb_lock:
            deadline = self._source_circuit_breakers.get(name)
            if deadline is None:
                return False
            if time.monotonic() >= deadline:
                del self._source_circuit_breakers[name]
                return False
            return True

    def _mark_source_dead(self, name: str, cooldown: int = None):
        """标记数据源为 dead，冷却期后自动复活（单调时钟）
        
        Args:
            name: 数据源名称
            cooldown: 冷却秒数（默认由 RTS_CB_COOLDOWN 环境变量决定，默认 300）
        """
        if cooldown is None:
            cooldown = self._cb_cooldown
        with self._cb_lock:
            self._source_circuit_breakers[name] = time.monotonic() + cooldown
            self._fail_counts[name] = self._fail_counts.get(name, 0) + 1
            self._cb_trips[name] = self._cb_trips.get(name, 0) + 1
            self._cb_last_trip[name] = time.monotonic()
            import logging as _lg
            _lg.warning(f"[{name}] 熔断触发，冷却 {cooldown}s")

    def reset_source_breaker(self, name: str):
        """手动复位指定数据源的熔断器（带审计日志）"""
        import logging as _lg
        _lg.warning(f"手动复位熔断器: source={name}")
        with self._cb_lock:
            self._source_circuit_breakers.pop(name, None)
            self._fail_counts[name] = 0
            self._cb_trips.pop(name, None)
            self._cb_blocks.pop(name, None)

    def get_breaker_status(self) -> dict:
        """熔断器状态快照（供监控 API 使用）"""
        _now = time.monotonic()
        result = {}
        with self._cb_lock:
            all_sources = set(list(self._source_circuit_breakers.keys()) + 
                             list(self._cb_trips.keys()) + 
                             list(self._cb_blocks.keys()) +
                             list(self._fail_counts.keys()))
            for src in sorted(all_sources):
                deadline = self._source_circuit_breakers.get(src)
                if deadline and _now < deadline:
                    state = "open"
                    remaining = int(deadline - _now)
                else:
                    state = "closed"
                    remaining = 0
                result[src] = {
                    "state": state,
                    "remaining_s": remaining,
                    "trips": self._cb_trips.get(src, 0),
                    "blocked": self._cb_blocks.get(src, 0),
                    "fail_count": self._fail_counts.get(src, 0),
                    "last_trip_ago_s": int(_now - self._cb_last_trip[src]) if src in self._cb_last_trip else None,
                }
        return result

    def get(self, url: str, source_name: str = "http", params: dict = None) -> dict:
        """HTTP GET with circuit breaker (dead source → fast skip)"""
        if self._is_source_dead(source_name):
            # 熔断事件日志（状态变更时打，非周期性采样）
            _now = time.monotonic()
            with self._cb_lock:
                self._cb_blocks[source_name] = self._cb_blocks.get(source_name, 0) + 1
                _block_count = self._cb_blocks[source_name]
            # 首次和每 1000 次拦截打日志
            if _block_count == 1 or _block_count % 1000 == 0:
                _remain = max(0, int(self._source_circuit_breakers.get(source_name, 0) - _now))
                logger.warning(f"[{source_name}] 熔断中，已拦截 {_block_count} 次请求（剩余约 {_remain}s）")
            return {"status": "unavailable", "data": {}, "circuit_breaker_active": True, "source": source_name}
        self._consume_token()
        future = _HTTP_EXECUTOR.submit(self._get_raw, url, source_name, params)
        try:
            result = future.result(timeout=30.0)
            # 成功后清除熔断（隐式复活）
            if result.get("status") != "unavailable":
                with self._cb_lock:
                    self._source_circuit_breakers.pop(source_name, None)
            return result
        except FuturesTimeout:
            logger.warning(f"[{source_name}] HARD TIMEOUT 30s — abandoning request")
            future.cancel()
            self._mark_source_dead(source_name)
            return {"status": "unavailable", "data": {}, "source": source_name}

    def _get_raw(self, url: str, source_name: str, params: dict = None) -> dict:
        """Raw HTTP request logic (extracted for ThreadPoolExecutor timeout)"""
        domains_tried = 0
        while domains_tried <= len(self._eastmoney_domains):
            current_domain = self._eastmoney_domains[self._domain_index % len(self._eastmoney_domains)]
            actual_url = url
            if "eastmoney.com" in url and "push2.eastmoney.com" in url:
                actual_url = url.replace("push2.eastmoney.com", current_domain)
            
            backoff = self.cfg["backoff_base"]
            for attempt in range(self.cfg["backoff_attempts"]):
                try:
                    # P2-1: Use (connect, read) tuple timeout — connect=5s, read=10s
                    resp = self.session.get(actual_url, params=params, timeout=(5, 10))
                    if resp.status_code == 200:
                        self._fail_counts[source_name] = 0
                        self._domain_stats.setdefault(current_domain, {"ok": 0, "fail": 0, "last_ok": 0})
                        self._domain_stats[current_domain]["ok"] += 1
                        self._domain_stats[current_domain]["last_ok"] = time.time()
                        return resp.json() if "application/json" in resp.headers.get("content-type", "") else {"text": resp.text}
                    if resp.status_code in (429, 503):
                        logger.warning(f"[{current_domain}] {resp.status_code}, backoff {backoff}s (attempt {attempt+1})")
                        time.sleep(backoff)
                        backoff = min(backoff * 2, self.cfg["backoff_max"])
                        continue
                    logger.warning(f"[{current_domain}] HTTP {resp.status_code}")
                except (requests.ConnectionError, requests.Timeout) as e:
                    logger.warning(f"[{current_domain}] TLS/connection error: {e}, backoff {backoff}s")
                    self._domain_stats.setdefault(current_domain, {"ok": 0, "fail": 0, "last_ok": 0})
                    self._domain_stats[current_domain]["fail"] += 1
                    time.sleep(backoff)
                    backoff = min(backoff * 2, self.cfg["backoff_max"])
                    continue
                except requests.RequestException as e:
                    logger.warning(f"[{current_domain}] request error: {e}")
                    time.sleep(backoff)
                    backoff = min(backoff * 2, self.cfg["backoff_max"])
                    continue
            
            self._domain_index = (self._domain_index + 1) % len(self._eastmoney_domains)
            domains_tried += 1
            if "eastmoney.com" not in url:
                break
        
        self._mark_source_dead(source_name)
        logger.warning(f"[{source_name}] 熔断: 所有域名不可达，暂停重试 300s")
        return {"status": "unavailable", "data": {}, "source": source_name}

    def get_cached(self, key: str, ttl: int = 300) -> Optional[dict]:
        if key in self.cache:
            entry = self.cache[key]
            if time.time() - entry["ts"] < ttl:
                return entry["data"]
        return None

    def set_cache(self, key: str, data: dict):
        self.cache[key] = {"data": data, "ts": time.time()}
        if len(self.cache) > 1000:
            oldest = min(self.cache.items(), key=lambda x: x[1]["ts"])
            del self.cache[oldest[0]]

    def source_health(self, name: str) -> str:
        fails = self._fail_counts.get(name, 0)
        if fails == 0: return "healthy"
        if fails < 3:  return "degraded"
        return "unavailable"


_global_session = None

def get_session() -> AntiCrawlSession:
    global _global_session
    if _global_session is None:
        _global_session = AntiCrawlSession()
    return _global_session


# ═══════════════════════════════════════════════════════════════
# 东方财富数据接口
# ═══════════════════════════════════════════════════════════════

def fetch_quote_eastmoney(symbols: List[str]) -> List[dict]:
    """东方财富实时行情（备源）"""
    session = get_session()
    results = []
    for symbol in symbols:
        secid = f"0.{symbol}" if symbol.startswith("6") else f"1.{symbol}"
        cache_key = f"quote_{symbol}"
        cached = session.get_cached(cache_key, ttl=10)
        if cached:
            results.append(cached)
            continue
        try:
            url = "https://push2.eastmoney.com/api/qt/stock/get"
            params = {"secid": secid, "fields": "f43,f44,f45,f46,f47,f48,f50,f51,f52,f55,f57,f58,f60,f116,f117,f162,f167,f168,f169,f170,f171", "invt": "2", "fltt": "1"}
            data = session.get(url, "eastmoney_quote", params)
            record = {"symbol": symbol, "price": data.get("data", {}).get("f43", 0) / 100 if data.get("data", {}).get("f43") else 0, "change_pct": data.get("data", {}).get("f170", 0) / 100 if data.get("data", {}).get("f170") else 0, "volume": data.get("data", {}).get("f47", 0), "ts": time.time()}
            session.set_cache(cache_key, record)
            results.append(record)
        except Exception as e:
            logger.warning(f"fetch_quote_eastmoney {symbol}: {e}")
    return results


def fetch_news_eastmoney(symbol: str, days: int = 3) -> List[dict]:
    """东方财富个股新闻（主源）"""
    session = get_session()
    cache_key = f"news_{symbol}_{days}"
    cached = session.get_cached(cache_key, ttl=1800)
    if cached:
        return cached
    try:
        url = "https://search-api-web.eastmoney.com/search/jsonp"
        secid = f"0.{symbol}" if symbol.startswith("6") else f"1.{symbol}"
        params = {"cb": "jQuery", "param": json.dumps({"uid": "", "keyword": symbol, "type": ["cmsArticleWebOld"], "client": "web", "clientType": "web", "clientVersion": "curr", "param": {"cmsArticleWebOld": {"searchScope": "default", "sort": "default", "pageIndex": 1, "pageSize": 10, "preTag": "<em>", "postTag": "</em>"}}})}
        resp = session.get(url, "eastmoney_news", params)
        text = resp.get("text", "")
        if text:
            text = text.replace("jQuery(", "").rstrip(");")
            try:
                data = json.loads(text)
            except:
                data = resp
        else:
            data = resp
        news_list = []
        # Handle different response shapes
        articles = []
        if isinstance(data, list):
            articles = data
        elif isinstance(data, dict):
            try:
                articles = data.get("result", {}).get("cmsArticleWebOld", {}).get("data", {}).get("reSearch", {}).get("allDatas", [])
            except:
                articles = data.get("Data", data.get("data", []))
        if not isinstance(articles, list):
            articles = []
        for a in articles[:10]:
            if not isinstance(a, dict):
                continue
            title = a.get("Title", a.get("title", ""))
            if not title:
                continue
            title_hash = hashlib.md5(a.get("title", "").encode()).hexdigest()[:8]
            news_list.append({"symbol": symbol, "title": a.get("title", ""), "date": a.get("date", ""), "content_hash": title_hash, "source": "eastmoney"})
        session.set_cache(cache_key, news_list)
        return news_list
    except Exception as e:
        logger.warning(f"fetch_news_eastmoney {symbol}: {e}")
        return []


def fetch_news_llm(symbol: str) -> List[dict]:
    """DeepSeek/GLM API问新闻（备源）"""
    session = get_session()
    cache_key = f"llm_news_{symbol}"
    cached = session.get_cached(cache_key, ttl=3600)
    if cached:
        return cached
    try:
        from _rts_config import SENTIMENT
        prompt = f"请列出股票{symbol}最近3天的重要新闻标题，每条一行。仅返回新闻标题，不要任何解释。若无新闻返回空。"
        resp = requests.post(SENTIMENT["api_url"], headers={"Content-Type": "application/json"}, json={"model": SENTIMENT["model"], "messages": [{"role": "user", "content": prompt}], "max_tokens": 200}, timeout=SENTIMENT["timeout"])
        if resp.status_code != 200:
            for fallback_url in [SENTIMENT["fallback_url"]]:
                resp = requests.post(fallback_url, headers={"Content-Type": "application/json"}, json={"model": SENTIMENT["model"], "messages": [{"role": "user", "content": prompt}], "max_tokens": 200}, timeout=SENTIMENT["timeout"])
                if resp.status_code == 200:
                    break
        if resp.status_code != 200:
            return []
        text = resp.json()["choices"][0]["message"]["content"]
        titles = [t.strip("- ").strip() for t in text.split("\n") if t.strip() and not t.strip().startswith("抱歉") and not t.strip().startswith("无法") and len(t.strip()) > 5]
        news = []
        for title in titles[:10]:
            content_hash = hashlib.md5(title.encode()).hexdigest()[:8]
            news.append({"symbol": symbol, "title": title, "date": "", "content_hash": content_hash, "source": "llm_api"})
        session.set_cache(cache_key, news)
        return news
    except Exception as e:
        logger.warning(f"fetch_news_llm {symbol}: {e}")
        return []


def fetch_moneyflow_eastmoney(symbol: str) -> Optional[dict]:
    """东方财富资金流向"""
    session = get_session()
    cache_key = f"moneyflow_{symbol}"
    cached = session.get_cached(cache_key, ttl=300)
    if cached:
        return cached
    try:
        secid = f"0.{symbol}" if symbol.startswith("6") else f"1.{symbol}"
        url = "https://push2.eastmoney.com/api/qt/stock/get"
        params = {"secid": secid, "fields": "f62,f64,f66,f69,f70,f72,f74,f78,f184,f66,f72,f78,f184", "invt": "2", "fltt": "1"}
        data = session.get(url, "eastmoney_moneyflow", params).get("data", {})
        record = {"symbol": symbol, "main_inflow": data.get("f62", 0), "main_outflow": data.get("f64", 0), "super_large_inflow": data.get("f66", 0), "super_large_outflow": data.get("f69", 0), "ts": time.time()}
        session.set_cache(cache_key, record)
        return record
    except Exception as e:
        logger.warning(f"fetch_moneyflow {symbol}: {e}")
        return None


def get_source_health() -> dict:
    session = get_session()
    return {"eastmoney_quote": session.source_health("eastmoney_quote"), "eastmoney_news": session.source_health("eastmoney_news"), "pytdx": "healthy"}


# ═══════════════════════════════════════════════════════════════
# v2.3: 新增数据源接口（大盘趋势 + 基本面）
# ═══════════════════════════════════════════════════════════════

def fetch_market_data_eastmoney() -> Optional[dict]:
    """东方财富大盘指数数据（上证+深证+创业板）
    
    Returns:
        dict with sh_change, sz_change, cy_change, volume_change
        or None on failure
    """
    session = get_session()
    cache_key = "market_data"
    cached = session.get_cached(cache_key, ttl=30)
    if cached:
        return cached
    try:
        # 上证指数 000001.SH -> secid=1.000001
        # 深证成指 399001.SZ -> secid=0.399001
        indices = [
            ("1.000001", "sh"),   # 上证
            ("0.399001", "sz"),   # 深证成指
            ("0.399006", "cy"),   # 创业板指
        ]
        result = {"sh_change": 0.0, "sz_change": 0.0, "cy_change": 0.0,
                  "volume_change": 0.0, "timestamp": time.time()}
        for secid, key in indices:
            url = "https://push2.eastmoney.com/api/qt/stock/get"
            params = {"secid": secid, "fields": "f43,f44,f45,f46,f47,f48,f50,f51,f52,f55,f57,f58,f60,f116,f117,f162,f167,f168,f169,f170,f171",
                      "invt": "2", "fltt": "1"}
            data = session.get(url, "eastmoney_market", params).get("data", {})
            if data:
                pct = data.get("f170", 0)
                if pct is not None:
                    result[f"{key}_change"] = pct / 100.0 if abs(pct) > 10 else pct
        session.set_cache(cache_key, result)
        return result
    except Exception as e:
        logger.warning(f"fetch_market_data_eastmoney: {e}")
        return None


def fetch_fundamental_eastmoney(symbol: str) -> Optional[dict]:
    """东方财富基本面数据（PE/PB/ROE）
    
    Returns:
        dict with pe_ratio, pb_ratio, roe, timestamp
        or None on failure
    """
    session = get_session()
    cache_key = f"fundamental_{symbol}"
    cached = session.get_cached(cache_key, ttl=3600)
    if cached:
        return cached
    try:
        secid = f"0.{symbol}" if symbol.startswith("6") else f"1.{symbol}"
        url = "https://push2.eastmoney.com/api/qt/stock/get"
        params = {"secid": secid,
                  "fields": "f43,f44,f45,f46,f47,f48,f49,f50,f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61,f62,f63,f64,f65,f66,f67,f68,f69,f70,f71,f72,f73,f74,f75,f76,f77,f78,f79,f80,f81,f84,f85,f86,f87,f88,f100,f108,f115,f121,f122,f123,f124,f125,f126,f127,f128,f129,f130,f131,f132,f133,f134,f135,f136,f137,f138,f139,f140,f141,f142,f143,f144,f145",
                  "invt": "2", "fltt": "1"}
        data = session.get(url, "eastmoney_fundamental", params).get("data", {})
        if not data:
            raise ValueError("empty response")
        # EastMoney fields: f9=PE, f12=PB, f37=ROE
        pe = data.get("f9", 0)
        pb = data.get("f12", 0)
        roe = data.get("f37", 0)
        # Normalize: some fields are returned as percentage * 100
        if isinstance(pe, (int, float)) and pe > 10000:
            pe = pe / 100.0
        if isinstance(pb, (int, float)) and pb > 10000:
            pb = pb / 100.0
        if isinstance(roe, (int, float)) and roe > 1000:
            roe = roe / 100.0
        result = {
            "pe_ratio": pe if pe and pe > 0 else 0,
            "pb_ratio": pb if pb and pb > 0 else 0,
            "roe": roe if roe else 0,
            "timestamp": time.time(),
        }
        session.set_cache(cache_key, result)
        return result
    except Exception as e:
        logger.warning(f"fetch_fundamental_eastmoney {symbol}: {e}")
        return None



def fetch_sentiment_eastmoney() -> Optional[dict]:
    """市场情绪指数（基于东方财富大盘数据计算）.
    
    通过涨跌比/成交量等指标综合计算情绪值。
    Returns: {sentiment_score (0-1), timestamp}
    """
    session = get_session()
    try:
        # 获取大盘涨跌数据
        url = "https://push2.eastmoney.com/api/qt/stock/get"
        sh_params = {"secid": "1.000001", "fields": "f43,f44,f45,f169,f170,f100"}
        data = session.get(url, "eastmoney_sentiment", sh_params).get("data", {})
        if not data:
            return None
        change_pct = data.get("f170", 0)  # 涨跌幅
        if change_pct and abs(change_pct) > 10:
            change_pct = change_pct / 100.0
        # 情绪计算: 涨跌幅映射到0-1
        if change_pct > 2:
            score = 0.8  # 高涨
        elif change_pct > 0.5:
            score = 0.6  # 偏涨
        elif change_pct > -0.5:
            score = 0.5  # 中性
        elif change_pct > -2:
            score = 0.4  # 偏跌
        else:
            score = 0.2  # 低迷
        return {"sentiment_score": score, "timestamp": time.time()}
    except Exception as e:
        logger.warning(f"fetch_sentiment_eastmoney: {e}")
        return None


def fetch_northbound_eastmoney() -> Optional[dict]:
    """北向资金（沪股通+深股通）.
    
    Returns: {net_flow (亿元), trend, timestamp}
    """
    session = get_session()
    try:
        url = "https://push2.eastmoney.com/api/qt/kamt.kamtreport/get"
        params = {"fields1": "f1,f3,f5,f7,f9,f11",
                  "fields2": "f2,f4,f6,f8,f10,f12"}
        data = session.get(url, "eastmoney_northbound", params).get("data", {})
        if not data:
            return None
        sh_flow = data.get("f6", 0) or 0  # 沪股通净流入
        sz_flow = data.get("f10", 0) or 0  # 深股通净流入
        total = (sh_flow + sz_flow) / 1e8  # 转换为亿元
        
        if total > 50:
            trend = "strong_inflow"
        elif total > 10:
            trend = "inflow"
        elif total > -10:
            trend = "neutral"
        elif total > -50:
            trend = "outflow"
        else:
            trend = "strong_outflow"
        return {"net_flow": round(total, 2), "trend": trend, "timestamp": time.time()}
    except Exception as e:
        logger.warning(f"fetch_northbound_eastmoney: {e}")
        return None


def fetch_sector_eastmoney() -> Optional[dict]:
    """板块轮动（东方财富行业板块涨跌排名）.
    
    Returns: {sector_trend, target_sector, timestamp}
    """
    session = get_session()
    try:
        url = "https://push2.eastmoney.com/api/qt/clist/get"
        params = {"pn": "1", "pz": "5", "po": "1",
                  "np": "1", "fltt": "2",
                  "invt": "2", "fid": "f3",
                  "fs": "m:90+t:2",  # 行业板块
                  "fields": "f2,f3,f4,f12,f14"}
        data = session.get(url, "eastmoney_sector", params)
        items = data.get("data", {}).get("diff", [])
        if not items:
            return None
        top_sector = items[0].get("f14", "") if items else ""
        # 计算整体趋势
        top_changes = [abs(item.get("f3", 0) or 0) for item in items[:3]]
        avg_change = sum(top_changes) / len(top_changes) if top_changes else 0
        if avg_change > 3:
            trend = "strong"
        elif avg_change > 1:
            trend = "active"
        else:
            trend = "neutral"
        return {"sector_trend": trend, "target_sector": top_sector, "timestamp": time.time()}
    except Exception as e:
        logger.warning(f"fetch_sector_eastmoney: {e}")
        return None

# === Audit Fix: 非交易日检测 ===
def is_trading_time() -> bool:
    import datetime
    now = datetime.datetime.now()
    return not (now.weekday() >= 5 or now.hour < 9 or now.hour >= 15)

def is_weekend() -> bool:
    import datetime
    return datetime.datetime.now().weekday() >= 5
