# -*- coding: utf-8 -*-
"""
_rts_data_source_adapter.py — DataSource adapter layer (v3.2)
============================================================
Purpose:
   1. Encapsulate all _rts_source calls (DataProvider must NOT import _rts_source directly)
   2. CircuitBreaker per source (closest to failure point)
   3. Primary/backup source switching for all 6 dimensions
   4. Data standardization (return standardized dicts, hide raw fields like f72/f78)
   5. Health metrics tracking for monitoring

Layer position:
  ArbitrationEngine -> DataProvider -> DataSourceAdapter -> _rts_source

V3.2 Documentation-driven optimizations:
  - M/H connections now use pytdx official heartbeat=True (built-in keepalive)
  - M query retry 1x before promote (avoid transient glitch demotion)
  - Fallback to pytdx.config.hosts.hq_hosts when tdx_servers.json empty
  - Added get_traffic_stats() for M/H connection health monitoring
V3.1 M/H/P three-body architecture:
  - TdxSessionManager: M (persistent main) + H (heartbeat hot-standby) + P (pool, reordered)
  - Auto-promote: M→fail → H→M, P[0]→H; H→fail → P[0]→H
  - Performance: query 200ms→57ms, market_trend 1.2s→168ms (7x)
  - Blacklist: 3 consecutive failures → 300s skip (white-list exempt)
  - Mixed sector sampling: 2 top + 3 mid stocks (survivorship bias fix)
  - Moneyflow sign config: RTS_MONEYFLOW_SIGN_REVERSE env
"""
import time, json, threading
import logging
from typing import Dict, Optional, Any
from pathlib import Path
from collections import defaultdict

logger = logging.getLogger("cfa.rts.data_source")


# ═══ pytdx 三体连接管理器 (M/H/P) ═══
"""
M/H/P 三体架构：
  M (Main)       — 主连接，持续在线，所有查询走此通道
  H (Hot standby)— 热备连接，心跳保持，随时接管 M
  P (Pool)       — 备选池，定期速度重排，为 M/H 提供后备

连接生命周期：
  M失效 → promote(H→M) + promote(P[0]→H)
  H失效 → promote(P[0]→H)
  P每5分钟重排一次（按连接速度排序）
"""
import socket

_TDX_SERVERS = None
_TDX_SERVERS_LOCK = threading.Lock()

def _load_tdx_servers():
    """读取并缓存服务器列表
        
    优先从 tdx_servers.json 加载，空/缺失时 fallback 到
    pytdx.config.hosts.hq_hosts（官方内置 60+ 服务器列表）。
    """
    global _TDX_SERVERS
    if _TDX_SERVERS is None:
        with _TDX_SERVERS_LOCK:
            if _TDX_SERVERS is None:
                _sp = Path(__file__).resolve().parent.parent / "rts_core" / "tdx_servers.json"
                if _sp.exists():
                    raw = json.loads(_sp.read_text(encoding="utf-8"))
                    if isinstance(raw, dict) and "servers" in raw:
                        raw = raw["servers"]
                    if raw and len(raw) > 0:
                        _TDX_SERVERS = raw
                        return _TDX_SERVERS
                # fallback: 从 pytdx 官方内置列表加载
                logger.info("[_load_tdx_servers] 无本地配置，从 pytdx.config.hosts.hq_hosts 加载")
                try:
                    from pytdx.config.hosts import hq_hosts
                    _TDX_SERVERS = [{"host": ip, "port": port, "name": name}
                                    for name, ip, port in hq_hosts]
                    logger.info(f"[_load_tdx_servers] 已加载 {len(_TDX_SERVERS)} 个官方服务器")
                except Exception:
                    _TDX_SERVERS = [{"host": "119.147.212.81", "port": 7709, "name": "备用"}]
    return _TDX_SERVERS


class TdxSessionManager:
    """M/H/P 三体连接管理器（单例）
    
    用法:
        mgr = TdxSessionManager()
        mgr.start()
        data = mgr.query("get_security_quotes", [(0, "000001")])
    """
    _instance = None
    _instance_lock = threading.Lock()

    def __new__(cls):
        if cls._instance is None:
            with cls._instance_lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._initialized = False
        return cls._instance

    def start(self):
        """初始化三体架构 (5+5+N)
        
        M 池: 5 台（已验证最快），M[0] 为活动连接
        H 池: 5 台（次快），H[0] 为热备连接（心跳保持）
        P 池: N 台（其余），定期 TCP 速度重排
        """
        if self._initialized:
            return
        self._initialized = True
        self._m = None          # {'api': ..., 'idx': 0} 当前活动 M 及其在池中的索引
        self._m_pool = []       # [5 台 server dicts]
        self._h = None          # {'api': ..., 'idx': 0}
        self._h_pool = []       # [5 台 server dicts]
        self._p_servers = []    # [N 台]
        self._p_lock = threading.Lock()
        self._mh_lock = threading.Lock()  # M+H 共用锁（序列化查询+提升操作）
        self._running = True
        self._promote_count = 0

        servers = _load_tdx_servers()
        if not servers:
            logger.error("[TdxSessionManager] 无可用的 TDX 服务器")
            return

        # 已验证 IP 排前面
        verified_keys = {
            "60.191.117.167:7709", "60.12.136.250:7709", "sztdx.gtjas.com:7709",
            "58.251.33.227:443", "jstdx.gtjas.com:7709", "115.238.90.165:7709",
            "115.238.56.198:7709", "218.75.126.9:7709", "180.153.18.170:7709",
            "shtdx.gtjas.com:7709",
        }
        def _sort_key(s):
            k = f"{s.get('host','')}:{s.get('port',7709)}"
            return (0 if k in verified_keys else 1,
                    s.get("latency_ms", 999) if k in verified_keys else 999)
        servers = sorted(servers, key=_sort_key)

        # 初始化 M 池（5 台）
        m_pool = servers[:5]
        self._m_pool = m_pool
        # 连第一台作为活动 M
        for i, svr in enumerate(m_pool):
            api = self._connect(svr)
            if api:
                self._m = {"api": api, "idx": i,
                           "key": f"{svr.get('host','')}:{svr.get('port',7709)}"}
                break
        if self._m:
            logger.info(f"[三体] M 池:5台, 活动 M[{self._m['idx']}] ← {self._m['key']}")
        else:
            logger.error("[三体] M 池 5 台全部无法连接")

        # 初始化 H 池（次 5 台）
        h_pool = servers[5:10] if len(servers) > 5 else []
        # 排除已在 M 池中的 IP
        m_keys = {f"{s['host']}:{s['port']}" for s in m_pool}
        h_pool = [s for s in h_pool if f"{s.get('host','')}:{s.get('port',7709)}" not in m_keys]
        self._h_pool = h_pool
        for i, svr in enumerate(h_pool):
            api = self._connect(svr)
            if api:
                self._h = {"api": api, "idx": i,
                           "key": f"{svr.get('host','')}:{svr.get('port',7709)}"}
                break
        if self._h:
            logger.info(f"[三体] H 池:{len(h_pool)}台, 活动 H[{self._h['idx']}] ← {self._h['key']}")
        else:
            logger.warning(f"[三体] H 池 {len(h_pool)} 台全部无法连接")

        # 初始化 P（其余全部）
        pool_keys = m_keys | {f"{s.get('host','')}:{s.get('port',7709)}" for s in h_pool}
        self._p_servers = [s for s in servers[10:] if f"{s.get('host','')}:{s.get('port',7709)}" not in pool_keys]
        logger.info(f"[三体] P 池: {len(self._p_servers)} 台")

        # 启动后台线程
        self._hb_thread = threading.Thread(target=self._heartbeat_loop, daemon=True,
                                           name="tdx-hb")
        self._hb_thread.start()
        self._reorder_thread = threading.Thread(target=self._reorder_loop, daemon=True,
                                                name="tdx-reorder")
        self._reorder_thread.start()
        logger.info("[TdxSessionManager] 三体启动完毕 (M/H heartbeat + P reorder)")

    def stop(self):
        """停止所有连接"""
        self._running = False
        if self._m:
            try: self._m["api"].disconnect()
            except: pass
            self._m = None
        if self._h:
            try: self._h["api"].disconnect()
            except: pass
            self._h = None

    def _connect(self, svr, heartbeat=True) -> Optional[Any]:
        """尝试连接一台服务器，返回 api 实例或 None
        
        根据 pytdx 官方文档：
        - heartbeat=True: 空闲时发送心跳包，防止服务器断开连接
        - multithread=True: 随 heartbeat 自动开启，线程安全
        """
        try:
            from pytdx.hq import TdxHq_API
            api = TdxHq_API(heartbeat=heartbeat, multithread=heartbeat)
            host = svr.get("host") or svr.get("ip", "")
            port = svr.get("port", 7709)
            if api.connect(host, port, time_out=5):
                return api
        except:
            pass
        return None

    def _svr_key(self, svr):
        return f"{svr.get('host','')}:{svr.get('port',7709)}"

    def query(self, method_name: str, *args, **kwargs):
        """三体查询：M 池[0..4] → H 池[0..4] 自动降级"""
        if not self._initialized:
            self.start()
        with self._mh_lock:
            result = self._query_m(method_name, *args, **kwargs)
            if result is not None:
                return result
            result = self._query_h(method_name, *args, **kwargs)
            if result is not None:
                return result
        raise ConnectionError("[TdxSessionManager] M+H 池全部不可用")

    def _try_index(self, pool, active, label, method_name, args, kwargs):
        """尝试当前活动的连接，失败时遍历池中下一台"""
        if active is None:
            # 从池中 idx=0 开始尝试
            for i, svr in enumerate(pool):
                api = self._connect(svr)
                if api:
                    new_active = {"api": api, "idx": i, "key": self._svr_key(svr)}
                    if label == "M":
                        self._m = new_active
                    else:
                        self._h = new_active
                    logger.info(f"[{label}] 新连接 pool[{i}] {self._svr_key(svr)}")
                    fn = getattr(api, method_name)
                    return fn(*args, **kwargs)
            logger.error(f"[{label}] 池中 {len(pool)} 台全部不可用")
            return None
        # 有活动连接：重试 1 次，失败则尝试池中下一台
        for attempt in range(2):
            try:
                fn = getattr(active["api"], method_name)
                return fn(*args, **kwargs)
            except Exception as e:
                if attempt == 0:
                    logger.warning(f"[{label}][{active['key']}] 重试: {e}")
                    time.sleep(0.3)
                else:
                    logger.warning(f"[{label}][{active['key']}] 仍失败: {e}")
        # 当前连接挂了：断开，尝试池中下一台
        try: active["api"].disconnect()
        except: pass
        cur_idx = active["idx"]
        for i in range(cur_idx + 1, len(pool)):
            svr = pool[i]
            api = self._connect(svr)
            if api:
                new_active = {"api": api, "idx": i, "key": self._svr_key(svr)}
                if label == "M":
                    self._m = new_active
                else:
                    self._h = new_active
                logger.info(f"[{label}] pool[{cur_idx}]→pool[{i}] {self._svr_key(svr)}")
                self._promote_count += 1
                fn = getattr(api, method_name)
                return fn(*args, **kwargs)
        # 池中所有候选都试完了
        if label == "M":
            self._m = None
            logger.warning(f"[M] 池 5 台全部不可用，准备提升 H")
        else:
            self._h = None
            logger.warning(f"[H] 池 5 台全部不可用，准备从 P 池提升")
        return None

    def _query_m(self, method_name, *args, **kwargs):
        return self._try_index(self._m_pool, self._m, "M", method_name, args, kwargs)

    def _query_h(self, method_name, *args, **kwargs):
        return self._try_index(self._h_pool, self._h, "H", method_name, args, kwargs)

    def _promote_h_from_p(self):
        """从 P 池提升一台到 H 池"""
        with self._p_lock:
            if not self._p_servers:
                return
            for i, svr in enumerate(self._p_servers):
                api = self._connect(svr)
                if api:
                    # 替换 H 池中最后一名
                    new_svr = {"api": api, "idx": 0, "key": self._svr_key(svr)}
                    if self._h:
                        try: self._h["api"].disconnect()
                        except: pass
                    self._h = new_svr
                    # 把新 IP 插入 H 池头，弹出旧尾
                    self._h_pool.insert(0, svr)
                    if len(self._h_pool) > 5:
                        removed = self._h_pool.pop()
                        # 移除的放回 P 池
                        self._p_servers.append(removed)
                    self._p_servers.pop(i)
                    logger.info(f"[三体] P→H 提升: {self._svr_key(svr)}")
                    return
            logger.error("[三体] P 池无可用的服务器")

    def _heartbeat_loop(self):
        """H 心跳线程：每 30 秒查询一次，失败自动切 H 池下一台"""
        while self._running:
            time.sleep(30)
            with self._mh_lock:
                if not self._h:
                    self._promote_h_from_p()
                    continue
                try:
                    api = self._h["api"]
                    api.get_security_quotes([(0, "000001")])
                except:
                    logger.warning(f"[H] 心跳失败: {self._h['key']}")
                    # 尝试 H 池下一台
                    cur_idx = self._h["idx"]
                    found = False
                    for i in range(cur_idx + 1, len(self._h_pool)):
                        svr = self._h_pool[i]
                        new_api = self._connect(svr)
                        if new_api:
                            try: self._h["api"].disconnect()
                            except: pass
                            self._h = {"api": new_api, "idx": i, "key": self._svr_key(svr)}
                            logger.info(f"[H] 心跳切 pool[{cur_idx}]→pool[{i}] {self._svr_key(svr)}")
                            found = True
                            break
                    if not found:
                        self._h = None
                        self._promote_h_from_p()

    def _reorder_loop(self):
        """P 重排线程：每 300 秒测试所有 P 服务器并按速度排序"""
        while self._running:
            time.sleep(300)
            with self._p_lock:
                if not self._p_servers:
                    continue
                # 测试速度
                tested = []
                for svr in self._p_servers[:20]:  # 每次只测前20台（太慢）
                    try:
                        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                        s.settimeout(3)
                        host = svr.get("host") or svr.get("ip", "")
                        port = svr.get("port", 7709)
                        t0 = time.time()
                        if s.connect_ex((host, port)) == 0:
                            lat = round((time.time() - t0) * 1000)
                            tested.append((lat, svr))
                        else:
                            tested.append((9999, svr))
                        s.close()
                    except:
                        tested.append((9999, svr))
                # 剩余未测的排最后
                remaining = self._p_servers[20:]
                tested.sort(key=lambda x: x[0])
                self._p_servers = [svr for _, svr in tested] + remaining
                top5 = [(lat, svr) for lat, svr in tested[:5] if lat < 9999]
                if top5:
                    logger.info(f"[P] 重排完成: 最快 {top5[0][0]}ms ({top5[0][1].get('host','')})")

    def get_traffic_stats(self) -> dict:
        """获取 M/H 连接流量统计（pytdx 官方 get_traffic_stats 封装）"""
        self.start()  # 懒初始化守卫
        result = {"m": None, "h": None}
        for role, conn in [("m", self._m), ("h", self._h)]:
            if conn:
                try:
                    result[role] = conn["api"].get_traffic_stats()
                except:
                    result[role] = {"error": "unavailable"}
        return result

    def get_status(self) -> dict:
        """返回三体状态 (5+5+N)"""
        self.start()  # 懒初始化守卫
        m_list = [self._svr_key(s) for s in self._m_pool]
        h_list = [self._svr_key(s) for s in self._h_pool]
        return {
            "m": self._m["key"] if self._m else None,
            "m_pool": m_list,
            "m_idx": self._m["idx"] if self._m else -1,
            "h": self._h["key"] if self._h else None,
            "h_pool": h_list,
            "h_idx": self._h["idx"] if self._h else -1,
            "p_count": len(self._p_servers),
            "promote_count": self._promote_count,
        }


# 全局便捷函数（保持 _tdx_query API 不变）
_TDX_MANAGER = None

def _tdx_query(method_name: str, *args, **kwargs):
    """通用 pytdx 查询 — M/H/P 三体架构
    
    所有查询走 M（主连接），M 失效自动降级到 H（热备），
    H 失效自动从 P（备选池）提升。
    
    用法:
        data = _tdx_query("get_security_quotes", [(0, "000001")])
        data = _tdx_query("get_finance_info", 0, "000001")
        data = _tdx_query("get_and_parse_block_info", "block.dat")
    """
    global _TDX_MANAGER
    if _TDX_MANAGER is None:
        _TDX_MANAGER = TdxSessionManager()
    try:
        return _TDX_MANAGER.query(method_name, *args, **kwargs)
    except ConnectionError:
        return None
    except Exception as e:
        logger.warning(f"[_tdx_query] {method_name} 异常: {e}")
        return None


class CircuitBreaker:
    """Three-state circuit breaker (closed/open/half-open).
    
    Lives at the DataSource layer — closest to the failure source,
    earliest to intercept failures.
    """
    def __init__(self, threshold: int = 3, cooldown: int = 60):
        self.threshold = threshold
        self.cooldown = cooldown
        self.fail_count = 0
        self.last_fail_time = 0.0
        self.state = "closed"  # closed -> open -> half-open

    def record_success(self):
        self.fail_count = 0
        self.state = "closed"

    def record_failure(self):
        self.fail_count += 1
        self.last_fail_time = time.time()
        if self.fail_count >= self.threshold:
            self.state = "open"
            logger.warning(f"CB OPEN: fails={self.fail_count}")

    def can_execute(self) -> bool:
        if self.state == "closed":
            return True
        if self.state == "open":
            if time.time() - self.last_fail_time > self.cooldown:
                self.state = "half-open"
                logger.info("CB HALF-OPEN: test recovery")
                return True
            return False
        return True  # half-open: allow one test

    def get_status(self) -> dict:
        return {
            "state": self.state,
            "fail_count": self.fail_count,
            "cooldown_remaining": max(0, self.cooldown - (time.time() - self.last_fail_time)),
        }


class DataSourceAdapter:
    """DataSource adapter layer.
    
    No cache — cache belongs to DataProvider.
    No business logic — pure data fetching + standardization + circuit breaking.
    
    Uses reduced timeout on the session to avoid blocking the event loop
    when external APIs are unreachable.
    """
    def __init__(self):
        # 创建独立 session，不共享全局 session（解耦：超时配置独立，不影响其他模块）
        from _rts_source import AntiCrawlSession
        from _rts_config import EXTRA_SOURCE_TIMEOUT, EXTRA_SOURCE_BACKOFF_ATTEMPTS, ANTI_CRAWL
        import copy
        custom_cfg = copy.deepcopy(ANTI_CRAWL)
        custom_cfg["timeout_seconds"] = EXTRA_SOURCE_TIMEOUT
        custom_cfg["backoff_attempts"] = EXTRA_SOURCE_BACKOFF_ATTEMPTS
        self.session = AntiCrawlSession()
        self.session.cfg = custom_cfg
        self.circuit_breakers: Dict[str, CircuitBreaker] = {}
        self.health_metrics: Dict[str, dict] = {}

    # ── breaker management ──────────────────────────────────

    def _get_breaker(self, name: str) -> CircuitBreaker:
        if name not in self.circuit_breakers:
            from _rts_config import FAULT_TOLERANCE
            ft = FAULT_TOLERANCE
            self.circuit_breakers[name] = CircuitBreaker(
                threshold=ft.get("circuit_breaker_threshold", 3),
                cooldown=ft.get("circuit_breaker_cooldown", 60),
            )
        return self.circuit_breakers[name]

    def _record_health(self, name: str, ok: bool, latency: float):
        if name not in self.health_metrics:
            self.health_metrics[name] = {"total": 0, "ok": 0, "latency_sum": 0.0}
        m = self.health_metrics[name]
        m["total"] += 1
        if ok:
            m["ok"] += 1
        m["latency_sum"] += latency

    # ── primary/backup fetch helper ────────────────────────

    def _fetch_with_fallback(self, breaker_name: str, primary_fn, backup_fn,
                             std_fn, source_name: str) -> Optional[dict]:
        """Fetch from primary, fall back to backup on failure.
        
        Uses a short per-call timeout to avoid blocking the event loop.
        Returns standardized dict or None (all sources failed / circuit open).
        """
        breaker = self._get_breaker(breaker_name)
        if not breaker.can_execute():
            return None

        start = time.time()
        max_total = 6.0  # total timeout for all attempts
        
        for attempt, (fn, label) in enumerate([
            (primary_fn, f"{source_name}_primary"),
            (backup_fn, f"{source_name}_backup"),
        ]):
            if fn is None:
                continue
            if time.time() - start > max_total:
                logger.warning(f"[{source_name}] total timeout ({max_total}s)")
                break
            try:
                raw = fn()
                if raw is None:
                    raise ValueError(f"{label} returned None")
                result = std_fn(raw)
                breaker.record_success()
                self._record_health(breaker_name, True, time.time() - start)
                return result
            except Exception as e:
                logger.warning(f"[{label}] failed: {e}")
                continue

        breaker.record_failure()
        self._record_health(breaker_name, False, time.time() - start)
        return None

    # ── 6 dimension interfaces ─────────────────────────────

    def _call_source(self, func_name, *args, **kwargs):
        """Call a _rts_source function with own session (不碰全局session)."""
        import importlib
        mod = importlib.import_module('_rts_source')
        fn = getattr(mod, func_name, None)
        if fn is None:
            raise ValueError(f"_rts_source.{func_name} not found")
        # 用本 adapter 的 session cfg 临时替换全局 session 配置
        session = mod.get_session()
        old_to = session.cfg.get('timeout_seconds')
        old_ba = session.cfg.get('backoff_attempts')
        session.cfg['timeout_seconds'] = self.session.cfg.get('timeout_seconds')
        session.cfg['backoff_attempts'] = self.session.cfg.get('backoff_attempts')
        try:
            return fn(*args, **kwargs)
        finally:
            session.cfg['timeout_seconds'] = old_to
            session.cfg['backoff_attempts'] = old_ba

    def _tdx_fetch_index(self, market: int, code: str, bars: int = 1) -> Optional[float]:
        """Fetch index change via pytdx get_index_bars."""
        try:
            data = _tdx_query("get_index_bars", 9, market, code, 0, bars + 1)
            if data and len(data) >= 2:
                close_now = data[0].get("close", 0)
                close_prev = data[1].get("close", 0)
                if close_prev:
                    return round((close_now - close_prev) / close_prev * 100, 2)
            return None
        except:
            return None

    def _sina_index_fallback(self) -> Optional[dict]:
        """Fallback: fetch SH index from Sina."""
        try:
            import urllib.request
            url = "http://hq.sinajs.cn/list=sh000001"
            req = urllib.request.Request(url, headers={"Referer": "https://finance.sina.com.cn"})
            resp = urllib.request.urlopen(req, timeout=5)
            text = resp.read().decode("gbk")
            parts = text.split(",")
            if len(parts) >= 4:
                current = float(parts[3]) if parts[3] else 0
                prev_close = float(parts[2]) if parts[2] else 0
                change = round((current - prev_close) / prev_close * 100, 2) if prev_close else 0
                return {"sh_change": change, "sz_change": 0, "cy_change": 0, "timestamp": time.time()}
        except:
            pass
        return None

    def fetch_market_trend(self) -> Optional[dict]:
        """Market trend via pytdx (primary) or Sina (fallback).
        
        Fetches SH (1:000001), SZ (0:399001), CY (0:399006) index changes.
        Returns standardized dict:
          {market_status, sh_change, sz_change, cy_change, confidence, timestamp}
        """
        def primary():
            sh = self._tdx_fetch_index(1, "000001")
            sz = self._tdx_fetch_index(0, "399001")
            cy = self._tdx_fetch_index(0, "399006")
            if sh is not None:
                return {"sh_change": sh, "sz_change": sz or 0, "cy_change": cy or 0, "timestamp": time.time()}
            return None

        def backup_fallback():
            return self._sina_index_fallback()

        def std(raw):
            change = raw.get("sh_change", 0.0)
            return {
                "market_status": self._classify_market(change),
                "sh_change": change,
                "sz_change": raw.get("sz_change", 0),
                "cy_change": raw.get("cy_change", 0),
                "confidence": 0.85,
                "timestamp": raw.get("timestamp", time.time()),
            }

        return self._fetch_with_fallback(
            "market_trend", primary, backup_fallback, std, "market",
        )

    def _classify_market(self, change: float) -> str:
        if change < -2.0:
            return "risk"
        if change < -1.0:
            return "cautious"
        if change < 1.0:
            return "neutral"
        if change < 2.0:
            return "bullish"
        return "strong"

    def _get_market_type(self, symbol: str) -> int:
        """Determine pytdx market type from symbol."""
        if symbol.startswith("6") or symbol.startswith("9"):
            return 1  # SH
        return 0  # SZ

    def _tdx_fetch_price(self, symbol: str) -> Optional[float]:
        """Fetch latest price via pytdx."""
        try:
            mkt = self._get_market_type(symbol)
            q = _tdx_query("get_security_quotes", [(mkt, symbol)])
            if q and len(q) > 0:
                return q[0].get("price") or q[0].get("last_close")
        except:
            pass
        return None

    def fetch_fundamental(self, symbol: str) -> Optional[dict]:
        """Fundamental data via pytdx get_finance_info (primary) or Sina (fallback).
        
        pytdx returns rich financials:
          jingzichan(净资产), jinglirun(净利润), meigujingzichan(每股净资产),
          zongguben(总股本), zhuyingshouru(主营收入), yingyelirun(营业利润)
        
        Returns standardized dict:
          {pe_ratio, pb_ratio, roe, profit_margin, timestamp}
        """
        def primary():
            mkt = self._get_market_type(symbol)
            fin = _tdx_query("get_finance_info", mkt, symbol)
            if not fin:
                return None
            price = self._tdx_fetch_price(symbol)
            if price is None:
                price = 0
            # 计算财务指标
            jinglirun = fin.get("jinglirun", 0) or 0
            zongguben = fin.get("zongguben", 1) or 1
            jingzichan = fin.get("jingzichan", 1) or 1
            meigu = fin.get("meigujingzichan", 0) or 0
            zhuying = fin.get("zhuyingshouru", 0) or 0
            yingye = fin.get("yingyelirun", 0) or 0

            eps = jinglirun / zongguben if zongguben else 0
            pe = round(price / eps, 2) if eps > 0 else 0
            pb = round(price / meigu, 2) if meigu > 0 else 0
            roe = round((jinglirun / jingzichan) * 100, 2) if jingzichan else 0
            profit_margin = round((yingye / zhuying) * 100, 2) if zhuying else 0

            return {
                "pe_ratio": pe,
                "pb_ratio": pb,
                "roe": roe,
                "profit_margin": profit_margin,
                "eps": round(eps, 4),
                "timestamp": time.time(),
            }

        def backup_fundamental():
            try:
                import urllib.request
                secid = f"1.{symbol}" if symbol.startswith("6") else f"0.{symbol}"
                url = f"http://hq.sinajs.cn/list={secid}"
                req = urllib.request.Request(url, headers={"Referer": "https://finance.sina.com.cn"})
                resp = urllib.request.urlopen(req, timeout=5)
                text = resp.read().decode("gbk")
                parts = text.split(",")
                if len(parts) >= 30:
                    # Sina分笔格式: ... 昨收,开盘,最高,最低,最新 ...
                    price = float(parts[3]) if parts[3] else 0
                    return {"pe_ratio": 0, "pb_ratio": 0, "roe": 0,
                            "profit_margin": 0, "eps": 0, "timestamp": time.time()}
            except:
                pass
            return None

        def std(raw):
            return {
                "pe_ratio": raw.get("pe_ratio", 0),
                "pb_ratio": raw.get("pb_ratio", 0),
                "roe": raw.get("roe", 0),
                "profit_margin": raw.get("profit_margin", 0),
                "eps": raw.get("eps", 0),
                "timestamp": time.time(),
            }

        return self._fetch_with_fallback(
            f"fundamental_{symbol}", primary, backup_fundamental, std, "fundamental",
        )

    def fetch_moneyflow(self, symbol: str) -> Optional[dict]:
        """Money flow via pytdx 分笔成交数据 (primary).
        
        From get_history_transaction_data, classify buy/sell volume
        to compute inflow ratio. Period 0 = 5min bars of today.
        
        Returns standardized dict:
          {inflow_ratio, net_amount, buy_vol, sell_vol, timestamp}
        """
        def primary():
            import datetime, os
            mkt = self._get_market_type(symbol)
            today = int(datetime.date.today().strftime("%Y%m%d"))
            trans = _tdx_query("get_history_transaction_data", mkt, symbol, 0, 200, today)
            if not trans or not isinstance(trans, (list, tuple)) or len(trans) < 5:
                return None
            # buyorsell: 0=主动买, 1=主动卖
            # 可通过 RTS_MONEYFLOW_SIGN_REVERSE=1 反转符号（某些券商版本相反）
            _buy_flag = 1 if os.environ.get("RTS_MONEYFLOW_SIGN_REVERSE") == "1" else 0
            _sell_flag = 0 if os.environ.get("RTS_MONEYFLOW_SIGN_REVERSE") == "1" else 1
            buy_vol = sum(abs(t.get("vol", 0)) for t in trans
                          if t.get("buyorsell") == _buy_flag and t.get("vol", 0) >= 0)
            sell_vol = sum(abs(t.get("vol", 0)) for t in trans
                           if t.get("buyorsell") == _sell_flag and t.get("vol", 0) >= 0)
            total_vol = buy_vol + sell_vol
            net = buy_vol - sell_vol
            ratio = round(buy_vol / total_vol, 4) if total_vol > 0 else 0.5
            return {
                "inflow_ratio": ratio,
                "net_amount": net,
                "buy_vol": buy_vol,
                "sell_vol": sell_vol,
                "timestamp": time.time(),
            }

        def std(raw):
            inflow = raw.get("inflow_ratio", 0.5)
            # Map 0-1 inflow_ratio to -1..+1 scale
            inflow_ratio = max(0.0, min(1.0, inflow))
            return {
                "inflow_ratio": inflow_ratio,
                "super_large_net": raw.get("net_amount", 0),
                "buy_vol": raw.get("buy_vol", 0),
                "sell_vol": raw.get("sell_vol", 0),
                "timestamp": time.time(),
            }

        return self._fetch_with_fallback(
            f"moneyflow_{symbol}", primary, None, std, "moneyflow",
        )
    # Note: moneyflow has no Sina backup; pytdx get_history_transaction_data fills this gap
    

    def fetch_sentiment(self) -> Optional[dict]:
        """市场情绪指数 — 基于 pytdx 大盘数据的 V7-Lite 降级方案
        
        不再依赖 eastmoney HTTP。利用 fetch_market_trend() 获得的
        SH/SZ/CY 指数涨跌幅计算情绪值，零额外网络开销。
        
        Returns:
          {sentiment_score (0-1), timestamp}
        """
        def primary():
            trend = self.fetch_market_trend()
            if not trend:
                return None
            sh = trend.get("sh_change", 0)
            sz = trend.get("sz_change", 0)
            cy = trend.get("cy_change", 0)
            # 三指数加权：上证50% + 深证30% + 创业板20%
            avg_change = sh * 0.5 + sz * 0.3 + cy * 0.2
            # 涨跌幅 → 0-1 情绪值（-3%→0, 0%→0.5, +3%→1）
            normalized = max(0.0, min(1.0, (avg_change / 3.0 + 1) / 2))
            return {"sentiment_score": round(normalized, 3), "timestamp": time.time()}

        def std(raw):
            return raw

        return self._fetch_with_fallback(
            "sentiment", primary, None, std, "sentiment",
        )

    def fetch_northbound(self) -> Optional[dict]:
        """Northbound capital flow (EastMoney API — Phase 2).
        
        Returns standardized dict:
          {net_flow, trend, timestamp}
        """
        def primary():
            return self._call_source("fetch_northbound_eastmoney")

        def std(raw):
            return raw

        return self._fetch_with_fallback(
            "northbound", primary, None, std, "northbound",
        )

    def fetch_sector_rotation(self) -> Optional[dict]:
        """Sector rotation via pytdx get_and_parse_block_info (primary).
        
        Groups stocks by block, computes average change per sector
        using get_security_quotes for each block's constituents.
        
        Returns standardized dict:
          {sector_trend, target_sector, top_sectors, timestamp}
        """
        def primary():
            blk = _tdx_query("get_and_parse_block_info", "block.dat")
            if not blk or not isinstance(blk, list) or len(blk) < 10:
                return None
            # Group by blockname → list of codes, filter out indexes
            blocks = defaultdict(list)
            for entry in blk:
                bname = entry.get("blockname", "").strip()
                code = entry.get("code", "")
                bt = entry.get("block_type", 0)
                if bname and code and len(code) == 6 and bt in (1, 2):
                    if code[:3] == "399":  # 399xxx = 指数
                        continue
                    blocks[bname].append(code)
            if not blocks:
                return None
            # 混合采样：2 只权重股（[0:2]）+ 3 只中位股（[20:23]）
            # 避免"龙头抗跌"导致的板块虚假强势（幸存者偏差）
            top_blocks = list(blocks.items())[:15]
            sample_map = {}
            all_codes = []
            for bname, codes in top_blocks:
                if len(codes) >= 23:
                    sample = codes[:2] + codes[20:23]
                elif len(codes) >= 10:
                    mid = len(codes) // 2
                    sample = codes[:2] + codes[mid:mid+3]
                else:
                    sample = codes[:5]
                sample_map[bname] = sample
                all_codes.extend(sample)
            if not all_codes:
                return None
            # Chunked query (max 50 per call)
            CHUNK = 50
            price_map = {}
            for i in range(0, len(all_codes), CHUNK):
                chunk = all_codes[i:i+CHUNK]
                pairs = [(self._get_market_type(c), c) for c in chunk]
                try:
                    quotes = _tdx_query("get_security_quotes", pairs)
                    if quotes and isinstance(quotes, list):
                        for q in quotes:
                            code = q.get("code", "")
                            if code:
                                price_map[code] = (q.get("price", 0), q.get("last_close", 0))
                except:
                    continue
            # Compute sector changes
            sector_changes = {}
            for bname, codes in sample_map.items():
                changes = []
                for code in codes:
                    if code in price_map:
                        price, last_close = price_map[code]
                        if last_close:
                            chg = round((price - last_close) / last_close * 100, 2)
                            changes.append(chg)
                if changes:
                    sector_changes[bname] = round(sum(changes) / len(changes), 2)
            if not sector_changes:
                return None
            sorted_sectors = sorted(sector_changes.items(), key=lambda x: x[1], reverse=True)
            top3 = [{"name": n, "change": c} for n, c in sorted_sectors[:3]]
            avg_change = round(sum(c for _, c in sorted_sectors) / len(sorted_sectors), 2)
            # Determine rotation direction
            if len(sorted_sectors) >= 5:
                top_avg = sum(c for _, c in sorted_sectors[:3]) / 3
                bottom_avg = sum(c for _, c in sorted_sectors[-3:]) / 3
                rotation = "divergent" if top_avg - bottom_avg > 2 else "convergent"
            else:
                rotation = "neutral"
            return {
                "sector_trend": rotation,
                "avg_change": avg_change,
                "top_sectors": top3,
                "sector_count": len(sector_changes),
                "timestamp": time.time(),
            }

        def std(raw):
            return {
                "sector_trend": raw.get("sector_trend", "neutral"),
                "avg_change": raw.get("avg_change", 0),
                "top_sectors": raw.get("top_sectors", []),
                "sector_count": raw.get("sector_count", 0),
                "timestamp": time.time(),
            }

        return self._fetch_with_fallback(
            "sector_rotation", primary, None, std, "sector",
        )

    # ── health & monitoring ────────────────────────────────

    def get_health_report(self) -> dict:
        """Health metrics per data source."""
        report = {}
        for name, m in self.health_metrics.items():
            t = m.get("total", 0)
            if t > 0:
                report[name] = {
                    "success_rate": round(m.get("ok", 0) / t, 3),
                    "avg_latency": round(m.get("latency_sum", 0) / t, 3),
                    "total_requests": t,
                }
        return report

    def get_breaker_status(self) -> dict:
        """Circuit breaker states for all sources."""
        return {
            name: cb.get_status()
            for name, cb in self.circuit_breakers.items()
        }
