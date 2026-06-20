#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
TDX 连接池 — 分批探测 + 连接池化 + 健康检查（只标记不销毁）

架构：
  TdxConnectionPool
    ├─ _pool: list[PooledConnection]         ← 所有连接（含DEAD）
    ├─ _available: queue.Queue               ← 可用连接队列（线程安全）
    ├─ _lock: threading.Lock                  ← 保护 _pool 增删
    ├─ probe()                                ← 分批探测补充连接
    ├─ acquire() → PooledConnection           ← 取连接
    ├─ release(conn)                          ← 还连接（含僵尸检测）
    ├─ discard(conn)                          ← 销毁连接
    └─ health_check()                         ← 只标记DEAD，不销毁

千问审核核心原则：
  - 健康检查只标记 DEAD，不调用 disconnect()
  - 销毁由 acquire()/release() 发现 DEAD 时触发
  - 归还前必须做僵尸连接检测
  - 分批探测必须混洗（shuffle）
  - GBK 解码加 errors='ignore'

连接状态机：
  INIT → ALIVE → DEAD → CLOSED
"""

import json
import logging
import os
import random
import socket
import threading
import time
from collections import defaultdict
from datetime import datetime, timedelta
from enum import Enum
from queue import Queue, Empty as QueueEmpty
from typing import Optional

# ── 日志 ──
log = logging.getLogger("tdx_pool")


# ═══════════════════════════════════════════════════════════════
# 连接状态枚举
# ═══════════════════════════════════════════════════════════════

class ConnStatus(Enum):
    INIT = "init"       # 刚创建
    ALIVE = "alive"     # 正常使用中
    DEAD = "dead"       # 健康检查标记死亡，待销毁
    CLOSED = "closed"   # 已物理关闭，待从 _pool 移除


# ═══════════════════════════════════════════════════════════════
# PooledConnection — 连接包装器
# ═══════════════════════════════════════════════════════════════

class PooledConnection:
    """包装 TdxHq_API 连接，附加状态和元数据"""

    __slots__ = (
        "api", "host", "port", "status", "created_at",
        "last_used", "latency_ms", "fail_count", "name",
        "_lock", "_closed",
    )

    def __init__(self, api, host: str, port: int, latency_ms: float = 0, name: str = ""):
        self.api = api
        self.host = host
        self.port = port
        self.status = ConnStatus.ALIVE
        self.created_at = time.time()
        self.last_used = time.time()
        self.latency_ms = latency_ms
        self.fail_count = 0
        self.name = name
        self._lock = threading.Lock()
        self._closed = False

    @property
    def addr(self) -> str:
        return f"{self.host}:{self.port}"

    @property
    def age_seconds(self) -> float:
        return time.time() - self.created_at

    @property
    def idle_seconds(self) -> float:
        return time.time() - self.last_used

    def mark_alive(self):
        """标记为存活"""
        with self._lock:
            self.status = ConnStatus.ALIVE
            self.last_used = time.time()

    def mark_dead(self):
        """标记为死亡（由健康检查线程调用）"""
        with self._lock:
            if self.status == ConnStatus.ALIVE:
                self.status = ConnStatus.DEAD

    def is_zombie(self) -> bool:
        """僵尸检测：检查底层 socket 是否还活着"""
        try:
            if self.api is None:
                return True
            # 快速探活：get_security_count 如果连接已死会抛异常
            count = self.api.get_security_count(0)
            return count is None
        except Exception:
            return True

    def close(self):
        """物理关闭连接"""
        with self._lock:
            if self._closed:
                return
            self._closed = True
            self.status = ConnStatus.CLOSED
        try:
            if self.api:
                self.api.disconnect()
        except Exception:
            pass
        self.api = None

    def __repr__(self) -> str:
        return f"<PooledConn {self.addr} {self.status.value} age={self.age_seconds:.0f}s>"


# ═══════════════════════════════════════════════════════════════
# TdxConnectionPool — 连接池主类
# ═══════════════════════════════════════════════════════════════

class TdxConnectionPool:
    """
    TDX 连接池

    用法:
        pool = TdxConnectionPool()
        conn = pool.acquire(timeout=5.0)
        try:
            bars = conn.api.get_security_bars(...)
        finally:
            pool.release(conn)
    """

    # ── 池参数 ──
    TARGET_POOL_SIZE = 4          # 目标池大小
    MIN_POOL_SIZE = 2             # 最小池大小（低于此值触发补充）
    PROBE_BATCH_SIZE = 5          # 每批并发探测数
    PROBE_TIMEOUT = 3.0           # 单批探测超时（秒）
    ACQUIRE_TIMEOUT = 5.0         # acquire 等待超时（秒）
    ZOMBIE_CHECK_INTERVAL = 300   # 定期全量僵尸检测间隔（秒）
    BLACKLIST_THRESHOLD = 3       # 连续拒绝次数触发黑名单
    BLACKLIST_TTL = 3600          # 黑名单有效期（秒）
    MAX_RETRY_PROBE = 3           # 全量失败后重试探测次数
    RETRY_PROBE_SLEEP = 30        # 重试探测间隔（秒）

    def __init__(self, server_list: list = None, server_file: str = None,
                 servers: list = None, max_size: int = None, health_interval: float = None):
        """
        Args:
            server_list: [(host, port), ...] 服务器列表
            server_file: JSON 文件路径，包含服务器列表（可选）
            servers: server_list 的别名（兼容 data_server.py 调用）
            max_size: 最大连接数（兼容 data_server.py 调用）
            health_interval: 健康检查间隔秒数（兼容 data_server.py 调用）
        """
        # 兼容两种参数名
        if servers is not None:
            server_list = servers
        if max_size is not None:
            self.TARGET_POOL_SIZE = max_size
            self.MIN_POOL_SIZE = max(2, max_size // 2)
        self._health_interval = health_interval or 10.0
        self._pool: list[PooledConnection] = []
        self._available: Queue = Queue()
        self._lock = threading.Lock()
        self._servers: list[tuple[str, int]] = []
        self._server_meta: dict = {}  # {(host,port): {"name":str, "builtin":bool}}

        # 黑名单: {(host,port): (连续失败次数, 最后失败时间)}
        self._blacklist: dict[tuple[str, int], tuple[int, float]] = {}

        # 探测状态
        self._probe_in_progress = False
        self._probe_lock = threading.Lock()
        self._last_probe_time = 0.0
        self._probe_retry_count = 0

        # 统计
        self._stats = {
            "acquire_ok": 0,
            "acquire_timeout": 0,
            "acquire_dead": 0,
            "release_zombie": 0,
            "discard_count": 0,
            "probe_rounds": 0,
        }

        # 加载服务器列表
        self._load_servers(server_list, server_file)

        # 健康检查线程
        self._health_check_running = False
        self._health_check_thread: Optional[threading.Thread] = None

        # 补充检查定时器
        self._last_refill_check = 0.0

    # ──────────────────────────────────────────────────────────
    # 属性
    # ──────────────────────────────────────────────────────────

    @property
    def alive_count(self) -> int:
        """存活连接数"""
        with self._lock:
            return sum(1 for c in self._pool if c.status == ConnStatus.ALIVE)

    @property
    def dead_count(self) -> int:
        """死亡连接数"""
        with self._lock:
            return sum(1 for c in self._pool if c.status == ConnStatus.DEAD)

    @property
    def total_count(self) -> int:
        with self._lock:
            return len(self._pool)

    @property
    def available_count(self) -> int:
        return self._available.qsize()

    @property
    def healthy(self) -> bool:
        """是否有可用连接"""
        return self.alive_count > 0

    @property
    def healthy_count(self) -> int:
        return self.alive_count

    @property
    def max_size(self) -> int:
        """最大连接数（兼容 data_server.py 属性访问）"""
        return self.TARGET_POOL_SIZE

    @property
    def stats(self) -> dict:
        return dict(self._stats)

    # ──────────────────────────────────────────────────────────
    # 服务器列表管理
    # ──────────────────────────────────────────────────────────

    def _load_servers(self, server_list: list = None, server_file: str = None):
        """加载服务器列表"""
        if server_list:
            self._servers = list(server_list)
            return

        if server_file and os.path.exists(server_file):
            try:
                with open(server_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                saved = data.get("servers", [])
                self._servers = [(s["host"], s["port"]) for s in saved]
                for s in saved:
                    key = (s["host"], s["port"])
                    self._server_meta[key] = {
                        "name": s.get("name", ""),
                        "builtin": s.get("builtin", False),
                    }
                log.info("Loaded %d servers from %s", len(self._servers), server_file)
                return
            except Exception as e:
                log.warning("Failed to load server file %s: %s", server_file, e)

        # 回退：从 KNOWN_STOCK_IPS 加载
        try:
            from known_stock_ips import _KNOWN_STOCK_IPS
            self._servers = [(item["ip"], item["port"]) for item in _KNOWN_STOCK_IPS]
            for item in _KNOWN_STOCK_IPS:
                key = (item["ip"], item["port"])
                self._server_meta[key] = {
                    "name": item.get("name", ""),
                    "builtin": True,
                }
            log.info("Loaded %d servers from known_stock_ips", len(self._servers))
        except ImportError:
            log.warning("known_stock_ips not available, using default servers")
            self._servers = [("60.191.117.167", 7709)]

    def add_server(self, host: str, port: int, name: str = "", builtin: bool = False):
        """添加服务器到列表"""
        key = (host, port)
        if key not in self._servers:
            self._servers.append(key)
            self._server_meta[key] = {"name": name, "builtin": builtin}

    def remove_server(self, host: str, port: int):
        """从列表移除服务器"""
        key = (host, port)
        if key in self._servers:
            self._servers.remove(key)
        self._server_meta.pop(key, None)

    # ──────────────────────────────────────────────────────────
    # 黑名单管理
    # ──────────────────────────────────────────────────────────

    def _is_blacklisted(self, host: str, port: int) -> bool:
        """检查是否在黑名单中（含 TTL 过期判断）"""
        key = (host, port)
        if key not in self._blacklist:
            return False
        fail_count, last_fail = self._blacklist[key]
        if time.time() - last_fail > self.BLACKLIST_TTL:
            del self._blacklist[key]
            return False
        return True

    def _record_failure(self, host: str, port: int, is_refused: bool):
        """记录连接失败，黑名单阈值判断"""
        key = (host, port)
        fail_count, _ = self._blacklist.get(key, (0, 0.0))
        fail_count += 1
        self._blacklist[key] = (fail_count, time.time())

        if is_refused and fail_count >= self.BLACKLIST_THRESHOLD:
            log.warning("⛔ %s:%d added to blacklist (%d consecutive refusals)",
                        host, port, fail_count)

    def _clear_blacklist(self, host: str, port: int):
        """连接成功后清除黑名单"""
        self._blacklist.pop((host, port), None)

    # ──────────────────────────────────────────────────────────
    # 探测（分批）
    # ──────────────────────────────────────────────────────────

    def probe(self, return_early: bool = False) -> int:
        """
        分批探测服务器，补充连接池。

        Args:
            return_early: True 时获取至少 1 个连接后立即返回（用于快速预热）

        返回新增的有效连接数。
        """
        with self._probe_lock:
            if self._probe_in_progress:
                log.debug("Probe already in progress, skip")
                return 0
            self._probe_in_progress = True

        try:
            return self._do_probe(return_early)
        finally:
            self._probe_in_progress = False

    def _do_probe(self, return_early: bool = False) -> int:
        """实际探测逻辑
        
        Args:
            return_early: True 时只要有 >=1 个新连接就提前返回
        """
        # 排除黑名单和已存在的连接
        existing = set()
        with self._lock:
            for c in self._pool:
                if c.status in (ConnStatus.ALIVE, ConnStatus.INIT):
                    existing.add((c.host, c.port))

        candidates = []
        for host, port in self._servers:
            if (host, port) in existing:
                continue
            if self._is_blacklisted(host, port):
                continue
            candidates.append((host, port))

        if not candidates:
            log.debug("No candidates for probe (all existing or blacklisted)")
            return 0

        # 混洗，避免固定顺序导致单点过载
        random.shuffle(candidates)
        log.info("Probe: %d candidates (shuffled), pool has %d/%d alive",
                 len(candidates), self.alive_count, self.TARGET_POOL_SIZE)

        from pytdx.hq import TdxHq_API

        new_connections: list[PooledConnection] = []
        total_batches = (len(candidates) + self.PROBE_BATCH_SIZE - 1) // self.PROBE_BATCH_SIZE

        for batch_idx in range(total_batches):
            batch = candidates[batch_idx * self.PROBE_BATCH_SIZE:
                               (batch_idx + 1) * self.PROBE_BATCH_SIZE]

            # 如果池已经满了，提前结束
            if self.alive_count >= self.TARGET_POOL_SIZE:
                log.info("Pool already full (%d/%d), stopping probe",
                         self.alive_count, self.TARGET_POOL_SIZE)
                break

            results = self._probe_batch(batch)

            # 按延迟排序，取最快的
            results.sort(key=lambda x: x[2])  # 按延迟升序
            for host, port, latency, api, name in results:
                if self.alive_count >= self.TARGET_POOL_SIZE:
                    # 多出来的连接必须释放
                    try:
                        api.disconnect()
                    except Exception:
                        pass
                    continue
                pc = PooledConnection(api, host, port, latency, name)
                with self._lock:
                    self._pool.append(pc)
                self._available.put(pc)
                new_connections.append(pc)
                log.info("✅ Probe OK: %s:%d (%.0fms) [%s]", host, port, latency, name)

            # return_early: 只要有 >=1 个新连接就提前返回（快速预热）
            if return_early and new_connections:
                log.info("Probe return_early: %d connection(s) found, stopping", len(new_connections))
                break

            # 批次间短暂暂停
            if batch_idx < total_batches - 1:
                time.sleep(0.2)

        self._stats["probe_rounds"] += 1
        self._last_probe_time = time.time()
        self._probe_retry_count = 0

        if not new_connections:
            self._probe_retry_count += 1
            if self._probe_retry_count >= self.MAX_RETRY_PROBE:
                log.warning("All %d probe rounds failed, sleeping %ds before retry",
                            self.MAX_RETRY_PROBE, self.RETRY_PROBE_SLEEP)
                time.sleep(self.RETRY_PROBE_SLEEP)
                self._probe_retry_count = 0

        return len(new_connections)

    def _probe_batch(self, batch: list) -> list:
        """
        并发探测一批服务器。
        返回: [(host, port, latency_ms, api, name), ...] 成功的列表
        """
        if not batch:
            return []

        from pytdx.hq import TdxHq_API
        import concurrent.futures

        def try_one(host, port):
            """尝试连接一个服务器"""
            start = time.time()
            try:
                api = TdxHq_API(heartbeat=True, auto_retry=True)
                ok = api.connect(host, port, time_out=self.PROBE_TIMEOUT)
                if not ok:
                    try:
                        api.disconnect()
                    except Exception:
                        pass
                    return (host, port, None, None, "connect returned False")

                # 验证：获取证券数量
                count = api.get_security_count(0)
                if count is None or not (1000 <= count <= 50000):
                    try:
                        api.disconnect()
                    except Exception:
                        pass
                    return (host, port, None, None, f"suspicious count={count}")

                latency = (time.time() - start) * 1000  # ms
                name = self._server_meta.get((host, port), {}).get("name", "")
                return (host, port, latency, api, name)

            except ConnectionRefusedError:
                # 防火墙拦截，加入黑名单
                try:
                    api.disconnect()
                except Exception:
                    pass
                self._record_failure(host, port, is_refused=True)
                return (host, port, None, None, "ConnectionRefusedError")

            except (socket.timeout, TimeoutError, OSError) as e:
                # 临时网络问题，尝试清理 api
                try:
                    api.disconnect()
                except Exception:
                    pass
                return (host, port, None, None, str(e)[:60])

            except Exception as e:
                # 其他异常，尝试清理 api
                try:
                    api.disconnect()
                except Exception:
                    pass
                return (host, port, None, None, str(e)[:60])

        results = []
        with concurrent.futures.ThreadPoolExecutor(
            max_workers=min(self.PROBE_BATCH_SIZE, len(batch))
        ) as pool:
            fut_map = {pool.submit(try_one, h, p): (h, p) for h, p in batch}

            try:
                for fut in concurrent.futures.as_completed(fut_map, timeout=self.PROBE_TIMEOUT + 1):
                    host, port, latency, api, msg = fut.result()
                    if api is not None:
                        results.append((host, port, latency, api, msg))
                    elif "ConnectionRefusedError" in str(msg):
                        log.debug("  ⛔ %s:%d refused (blacklisted)", host, port)
            except concurrent.futures.TimeoutError:
                log.debug("Probe batch timeout after %ds", self.PROBE_TIMEOUT + 1)

        # ── 关键修复：清理所有未进入 results 的孤儿连接 ──
        # 场景 1: as_completed 超时后，仍有 future 已完成（成功但慢）
        # 场景 2: with pool 退出时 shutdown(wait=True) 等待期间完成的任务
        # 所有未进入 results 但返回了有效 api 的 future 都需要清理
        for fut, (h, p) in list(fut_map.items()):
            if not fut.done():
                continue
            try:
                _, _, _, api, _ = fut.result(timeout=0)
                if api is not None:
                    # 检查是否已进入 results
                    already_in = any(r[3] is api for r in results)
                    if not already_in:
                        log.debug("  🗑️ Cleanup orphan: %s:%d", h, p)
                        try:
                            api.disconnect()
                        except Exception:
                            pass
            except Exception:
                pass

        return results

    # ──────────────────────────────────────────────────────────
    # acquire / release
    # ──────────────────────────────────────────────────────────

    def acquire(self, timeout: float = None) -> Optional[PooledConnection]:
        """
        从连接池获取一个连接。

        修复 v8.25:
          - 添加 _probe_in_progress 检查，避免重复触发
          - 等待 probe 完成（最多 2 秒）
          - 防止高并发时频繁 trigger probe

        1. 从 available_queue 取
        2. 检查状态（DEAD 则销毁并重试）
        3. 僵尸检测
        4. 超时则触发同步 probe

        Args:
            timeout: 等待超时（秒），默认 self.ACQUIRE_TIMEOUT

        Returns:
            PooledConnection 或 None（超时/无可用连接）
        """
        if timeout is None:
            timeout = self.ACQUIRE_TIMEOUT

        deadline = time.time() + timeout
        probe_triggered = False  # 标记是否已触发过 probe

        while time.time() < deadline:
            try:
                conn = self._available.get(timeout=max(0.1, deadline - time.time()))
            except QueueEmpty:
                # 队列空 → 触发补充探测
                if not probe_triggered:
                    # 首次触发：记录标记
                    log.info("acquire: queue empty, triggering probe")
                    self._trigger_refill()
                    probe_triggered = True
                
                # 等待 probe 完成（最多 2 秒）
                probe_wait_start = time.time()
                while self._probe_in_progress and (time.time() - probe_wait_start) < 2.0:
                    time.sleep(0.1)
                
                # 再等一次
                try:
                    conn = self._available.get(timeout=max(0.5, deadline - time.time()))
                except QueueEmpty:
                    self._stats["acquire_timeout"] += 1
                    log.warning("acquire: timeout after %.1fs (alive=%d, pool=%d, probe_in_progress=%s)",
                                timeout, self.alive_count, self.total_count, self._probe_in_progress)
                    return None

            # ── 检查连接状态 ──
            with conn._lock:
                if conn.status == ConnStatus.DEAD:
                    # DEAD → 销毁，重试
                    self._stats["acquire_dead"] += 1
                    log.debug("acquire: conn %s is DEAD, discarding and retry", conn.addr)
                    self._discard_internal(conn)
                    continue
                if conn.status == ConnStatus.CLOSED:
                    # CLOSED → 跳过，重试
                    continue
                # 标记为 ALIVE（可能由健康检查恢复）
                conn.status = ConnStatus.ALIVE

            # ── 僵尸检测 ──
            if conn.is_zombie():
                self._stats["acquire_dead"] += 1
                log.warning("acquire: conn %s is zombie, discarding", conn.addr)
                self._discard_internal(conn)
                continue

            conn.mark_alive()
            self._stats["acquire_ok"] += 1
            return conn

        self._stats["acquire_timeout"] += 1
        return None

    def release(self, conn: PooledConnection):
        """
        归还连接。

        归还前做僵尸检测：
          - 活着 → 放回 available_queue
          - 死了 → discard + 触发补充探测
        """
        if conn is None:
            return

        # 僵尸检测
        if conn.is_zombie():
            self._stats["release_zombie"] += 1
            log.warning("release: conn %s is zombie, discarding", conn.addr)
            self._discard_internal(conn)
            # 触发补充
            self._trigger_refill()
            return

        conn.mark_alive()
        self._available.put(conn)

        # 如果池中有效连接很少，触发补充
        if self.alive_count < self.MIN_POOL_SIZE:
            self._trigger_refill()

    def discard(self, conn: PooledConnection):
        """
        外部调用：标记连接为不可用并物理销毁。
        调用方通常是业务代码捕获到连接异常后调用。
        """
        if conn is None:
            return
        self._discard_internal(conn)
        self._trigger_refill()

    def _discard_internal(self, conn: PooledConnection):
        """内部销毁（从池移除 + 物理关闭）"""
        with self._lock:
            if conn in self._pool:
                self._pool.remove(conn)
        conn.close()
        self._stats["discard_count"] += 1

    # ──────────────────────────────────────────────────────────
    # 补充探测触发
    # ──────────────────────────────────────────────────────────

    def _trigger_refill(self):
        """触发补充探测（异步线程，防重复）"""
        if self._probe_in_progress:
            return
        t = threading.Thread(target=self.probe, daemon=True, name="pool-refill")
        t.start()

    def ensure_min_connections(self):
        """确保池中有最小连接数（同步调用）"""
        if self.alive_count >= self.MIN_POOL_SIZE:
            return
        self.probe()

    # ──────────────────────────────────────────────────────────
    # 健康检查
    # ──────────────────────────────────────────────────────────

    def health_check(self):
        """
        遍历所有连接，执行健康检查。

        核心原则（千问强调）：
          ⚠️ 只标记 DEAD，不调用 disconnect()
          ⚠️ 销毁由 acquire()/release() 发现 DEAD 时触发
        """
        checked = 0
        marked_dead = 0

        with self._lock:
            conns = list(self._pool)

        for conn in conns:
            if conn.status != ConnStatus.ALIVE:
                continue
            checked += 1
            try:
                count = conn.api.get_security_count(0)
                if count is None or not (1000 <= count <= 50000):
                    log.warning("[Health] %s suspicious count=%s, marking DEAD",
                                conn.addr, count)
                    conn.mark_dead()
                    marked_dead += 1
                else:
                    # 成功，刷新最后使用时间
                    conn.last_used = time.time()
            except Exception as e:
                log.debug("[Health] %s check failed: %s, marking DEAD", conn.addr, e)
                conn.mark_dead()
                marked_dead += 1

        if marked_dead > 0:
            log.info("[Health] Checked %d, marked %d DEAD (alive=%d/%d)",
                     checked, marked_dead, self.alive_count, self.total_count)

        # 如果有效连接太少，触发补充探测
        if self.alive_count < self.MIN_POOL_SIZE:
            self._trigger_refill()

    def start_health_check(self, interval=None):
        """
        启动健康检查后台线程（幂等）

        Args:
            interval: 检查间隔（秒）。默认使用 __init__ 的 health_interval 或 10s。
                      TDX 45s 红线，建议 <=30s。
        """
        if interval is None:
            interval = self._health_interval
        if self._health_check_running:
            return
        self._health_check_running = True

        def _loop():
            # 首次延迟，给初始化留时间
            time.sleep(15)
            while self._health_check_running:
                try:
                    self.health_check()
                except Exception as e:
                    log.error("[Health] Error: %s", e, exc_info=True)
                time.sleep(interval)

        self._health_check_thread = threading.Thread(
            target=_loop, daemon=True, name="tdx-pool-health"
        )
        self._health_check_thread.start()
        log.info("[Health] Health check started (interval=%ds)", interval)

    def stop_health_check(self):
        """停止健康检查线程"""
        self._health_check_running = False

    # ──────────────────────────────────────────────────────────
    # 全量僵尸检测（定期清理）
    # ──────────────────────────────────────────────────────────

    def scan_and_purge_zombies(self):
        """
        扫描所有连接，清理僵尸。
        返回清理数量。
        """
        purged = 0
        with self._lock:
            for conn in list(self._pool):
                if conn.status == ConnStatus.ALIVE and conn.is_zombie():
                    log.warning("Zombie scan: %s is zombie, purging", conn.addr)
                    conn.mark_dead()
                    # acquire 时会处理销毁

        return purged

    # ──────────────────────────────────────────────────────────
    # 优雅关闭
    # ──────────────────────────────────────────────────────────

    def shutdown(self):
        """关闭所有连接，停止健康检查"""
        log.info("Shutting down connection pool...")
        self.stop_health_check()

        with self._lock:
            conns = list(self._pool)
            self._pool.clear()

        # 清空队列
        while True:
            try:
                self._available.get_nowait()
            except QueueEmpty:
                break

        for conn in conns:
            conn.close()

        log.info("Pool shutdown: closed %d connections", len(conns))

    # ──────────────────────────────────────────────────────────
    # 状态报告
    # ──────────────────────────────────────────────────────────

    def get_status_report(self) -> dict:
        """获取完整状态报告"""
        alive = []
        dead = []
        with self._lock:
            for c in self._pool:
                entry = {
                    "addr": c.addr,
                    "status": c.status.value,
                    "age_sec": round(c.age_seconds, 1),
                    "idle_sec": round(c.idle_seconds, 1),
                    "latency_ms": round(c.latency_ms, 1),
                    "fail_count": c.fail_count,
                    "name": c.name,
                }
                if c.status == ConnStatus.ALIVE:
                    alive.append(entry)
                else:
                    dead.append(entry)

        return {
            "alive": alive,
            "dead": dead,
            "available_queue": self._available.qsize(),
            "blacklist": {f"{h}:{p}": {"fail": f, "age_sec": round(time.time() - t, 1)}
                          for (h, p), (f, t) in self._blacklist.items()},
            "stats": dict(self._stats),
            "healthy": self.healthy,
            "healthy_count": self.healthy_count,
        }

    def print_status(self):
        """打印状态到日志"""
        report = self.get_status_report()
        log.info("=" * 50)
        log.info("TDX Connection Pool Status")
        log.info("=" * 50)
        log.info("Alive: %d/%d | Avail queue: %d | Blacklist: %d",
                 len(report["alive"]), self.total_count,
                 report["available_queue"], len(report["blacklist"]))
        log.info("Stats: acquire_ok=%d timeout=%d dead=%d | release_zombie=%d | discard=%d | probe=%d",
                 report["stats"]["acquire_ok"], report["stats"]["acquire_timeout"],
                 report["stats"]["acquire_dead"], report["stats"]["release_zombie"],
                 report["stats"]["discard_count"], report["stats"]["probe_rounds"])
        for c in report["alive"]:
            log.info("  ✅ %-20s latency=%.0fms age=%.0fs idle=%.0fs [%s]",
                     c["addr"], c["latency_ms"], c["age_sec"], c["idle_sec"], c["name"])
        for c in report["dead"]:
            log.info("  ❌ %-20s age=%.0fs [%s]", c["addr"], c["age_sec"], c["name"])
        if report["blacklist"]:
            for addr, info in report["blacklist"].items():
                log.info("  ⛔ %s (fail=%d, age=%.0fs)", addr, info["fail"], info["age_sec"])
