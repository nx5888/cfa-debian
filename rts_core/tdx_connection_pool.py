#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
TDX 连接池 — 分批探测 + 连接池化 + 健康检查 + 自动切换

代替旧的 _try_connect_parallel() / _get_tdx() / _reset_tdx() / _datasource_health_thread()

核心设计原则（千问审核确认）：
  1. 健康检查线程只标记 DEAD，不调用 disconnect()
  2. 销毁动作由 acquire() / release() 发现 DEAD 时触发
  3. 分批探测需混洗(shuffle)，避免固定顺序单点故障
  4. GBK 解码加 errors='ignore'（在调用方处理）
  5. 分页不跨页持有连接（每页独立 acquire/release）

Step 1: 独立文件，不影响现有逻辑
"""

import json
import logging
import os
import queue
import random
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed, TimeoutError
from dataclasses import dataclass, field
from enum import Enum, auto
from pathlib import Path
from typing import Optional

# ── pytdx import（惰性加载，避免在导入时触发） ──
_pytdx_imported = False
TdxHq_API = None


def _import_pytdx():
    """惰性导入 pytdx"""
    global TdxHq_API, _pytdx_imported
    if not _pytdx_imported:
        from pytdx.hq import TdxHq_API as _API
        TdxHq_API = _API
        _pytdx_imported = True


# ── 连接状态 ──
class ConnStatus(Enum):
    INIT = auto()    # 刚创建，尚未验证
    ALIVE = auto()   # 正常使用中
    DEAD = auto()    # 健康检查发现异常，等待业务线程销毁
    CLOSED = auto()  # 已物理关闭


# ── 内置知名服务器（作为备用，最终从 tdx_servers.json 加载） ──
_KNOWN_STOCK_IPS = [
    {"ip": "60.191.117.167", "port": 7709, "name": "浙江网信证券"},
    {"ip": "218.75.126.179", "port": 7709, "name": "浙江联通"},
    {"ip": "115.238.56.42",  "port": 7709, "name": "浙江电信"},
    {"ip": "218.108.47.76",  "port": 7709, "name": "浙江华数"},
    {"ip": "120.24.0.77",    "port": 7709, "name": "阿里云"},
    {"ip": "47.102.157.200", "port": 7709, "name": "腾讯云"},
    {"ip": "115.29.175.183", "port": 7709, "name": "深圳"},
    {"ip": "106.15.72.103",  "port": 7709, "name": "北京"},
    {"ip": "180.153.18.170", "port": 7709, "name": "上海"},
    {"ip": "119.147.212.147", "port": 7709, "name": "广东"},
    {"ip": "39.108.82.233",   "port": 7709, "name": "成都"},
    {"ip": "60.12.34.142",    "port": 7709, "name": "杭州"},
    {"ip": "112.74.15.104",   "port": 7709, "name": "广州"},
    {"ip": "14.29.120.80",    "port": 7709, "name": "东莞"},
    {"ip": "61.237.231.99",   "port": 7709, "name": "重庆"},
]


@dataclass
class PooledConnection:
    """池化连接对象"""
    api: object = None           # TdxHq_API 实例（惰性初始化后设置）
    host: str = ""
    port: int = 7709
    status: ConnStatus = ConnStatus.INIT
    latency: float = 0.0        # 探测时的延迟（毫秒）
    created_at: float = 0.0     # 创建时间戳
    last_used: float = 0.0      # 最后使用时间戳
    heartbeat_ok: int = 0       # 成功心跳计数
    heartbeat_fail: int = 0     # 失败心跳计数
    name: str = ""              # 服务器名称


class TdxConnectionPool:
    """
    TDX 连接池

    负责：
    - 管理 N 个 TdxHq_API 连接（池大小 3~5）
    - 分批探测（每次最多 5 个并发，3s 超时，混洗顺序）
    - acquire() / release() 取还连接
    - 健康检查（只标记 DEAD，不销毁）
    - 自动补充（有效连接 < 3 时触发补充探测）
    - 防火墙 IP 黑名单（连续 3 次拒绝加入黑名单）
    """

    def __init__(
        self,
        min_pool: int = 3,
        max_pool: int = 5,
        acquire_timeout: float = 5.0,
        probe_batch: int = 5,
        probe_timeout: float = 3.0,
        server_file: Optional[str] = None,
        log_name: str = "rts.tdx.pool",
    ):
        _import_pytdx()

        self._min_pool = min_pool
        self._max_pool = max_pool
        self._acquire_timeout = acquire_timeout
        self._probe_batch = probe_batch
        self._probe_timeout = probe_timeout
        self._server_file = server_file or os.path.join(
            os.path.dirname(os.path.abspath(__file__)), "tdx_servers.json"
        )

        self._log = logging.getLogger(log_name)

        # 连接池数据
        self._pool: list[PooledConnection] = []       # 所有连接（含 DEAD）
        self._available: queue.Queue = queue.Queue()  # 可用连接队列
        self._lock = threading.Lock()                  # 保护 _pool

        # 黑名单
        self._blacklist: set[tuple[str, int]] = set()
        self._blacklist_lock = threading.Lock()

        # 防重复探测
        self._probing = False
        self._probe_lock = threading.Lock()

        # 服务器列表
        self._servers: list[tuple[str, int]] = []
        self._meta: dict[tuple[str, int], dict] = {}
        self._load_servers()

        # 初始探测（同步）
        if not self._servers:
            self._log.warning("No servers loaded, using built-in defaults")
            self._servers = [(s["ip"], s["port"]) for s in _KNOWN_STOCK_IPS]
            for s in _KNOWN_STOCK_IPS:
                self._meta[(s["ip"], s["port"])] = {"name": s["name"], "builtin": True}

        self._log.info("Initial probe starting (%d servers)...", len(self._servers))
        self.probe()
        self._log.info(
            "Pool initialized: %d/%d healthy",
            self._healthy_count(), self._max_pool,
        )

        # 启动健康检查线程
        self._start_health_check()

    # ── 公共 API ──────────────────────────────────────────────────

    def acquire(self, timeout: Optional[float] = None) -> Optional[PooledConnection]:
        """
        从连接池获取一个可用连接。

        参数:
            timeout: 等待超时（秒），默认 self._acquire_timeout
        返回:
            PooledConnection 或 None（超时/全部死亡）
        """
        if timeout is None:
            timeout = self._acquire_timeout

        deadline = time.time() + timeout
        while time.time() < deadline:
            # 从队列取（每次最多等 1 秒，以便检查超时）
            try:
                remaining = deadline - time.time()
                if remaining <= 0:
                    break
                    conn = self._available.get(timeout=min(1.0, remaining))
            except queue.Empty:
                # 队列空：触发补充探测
                if self._healthy_count() < self._min_pool:
                    self._trigger_probe()
                continue

            # === 取到连接，检查状态 ===
            if conn.status == ConnStatus.ALIVE:
                # 归还前僵尸检测
                if not self._is_conn_alive(conn):
                    self._log.warning(
                        "[acquire] %s:%d zombie, discarding", conn.host, conn.port
                    )
                    self.discard(conn)
                    continue
                conn.last_used = time.time()
                return conn

            elif conn.status == ConnStatus.DEAD:
                # 业务线程发现 DEAD，负责销毁
                self.discard(conn)
                continue

            else:
                # CLOSED/INIT → 跳过
                continue

        # ── 最终超时：同步 probe 一次 ──
        if self._healthy_count() < self._min_pool:
            self._log.info("[acquire] timeout, triggering sync probe")
            self.probe()
            try:
                conn = self._available.get(timeout=1.0)
                if conn.status == ConnStatus.ALIVE and self._is_conn_alive(conn):
                    conn.last_used = time.time()
                    return conn
                self.discard(conn)
            except queue.Empty:
                pass

        self._log.warning("[acquire] timeout after %.1fs, no connection available", timeout)
        return None

    def release(self, conn: Optional[PooledConnection]):
        """
        归还连接到连接池。

        归还前做僵尸检测，如果连接已死则 discard。
        如果池中健康连接不足，触发异步补充探测。
        """
        if conn is None:
            return

        if conn.status == ConnStatus.ALIVE:
            if self._is_conn_alive(conn):
                conn.last_used = time.time()
                self._available.put(conn)
            else:
                self._log.warning(
                    "[release] %s:%d zombie, discarding", conn.host, conn.port
                )
                self.discard(conn)
        elif conn.status == ConnStatus.DEAD:
            self.discard(conn)

        # 池空时触发补充
        if self._healthy_count() < self._min_pool:
            self._trigger_probe()

    def discard(self, conn: Optional[PooledConnection]):
        """
        物理关闭连接并从池中移除。

        只在业务线程（acquire/release）中调用，健康检查线程不调用。
        """
        if conn is None:
            return
        conn.status = ConnStatus.CLOSED
        with self._lock:
            if conn in self._pool:
                self._pool.remove(conn)
        try:
            conn.api.disconnect()
        except Exception:
            pass
        self._log.info("[discard] %s:%d closed", conn.host, conn.port)

    def probe(self):
        """同步补充探测（线程安全，防重入）"""
        if not self._probe_lock.acquire(blocking=False):
            self._log.debug("[probe] already in progress, skip")
            return
        try:
            self._do_probe()
        finally:
            self._probe_lock.release()

    def health_check(self):
        """
        遍历探活，只标记 DEAD 不销毁。

        核心原则：健康检查线程只负责发现问题，不负责解决问题。
        销毁由 acquire()/release() 在发现 DEAD 时触发。
        """
        with self._lock:
            pool_snapshot = list(self._pool)

        for conn in pool_snapshot:
            if conn.status != ConnStatus.ALIVE:
                continue
            try:
                conn.api.client.settimeout(5)
                count = conn.api.get_security_count(0)
                if count is None or not (1000 <= count <= 50000):
                    old_status = conn.status
                    conn.status = ConnStatus.DEAD
                    if old_status != ConnStatus.DEAD:
                        self._log.warning(
                            "[health] %s:%d -> DEAD (count=%s)", conn.host, conn.port, count
                        )
                else:
                    conn.heartbeat_ok += 1
            except Exception as e:
                old_status = conn.status
                conn.status = ConnStatus.DEAD
                if old_status != ConnStatus.DEAD:
                    self._log.warning(
                        "[health] %s:%d -> DEAD (%s)", conn.host, conn.port, e
                    )
            finally:
                try:
                    conn.api.client.settimeout(None)
                except Exception:
                    pass

    def disconnect_all(self):
        """关闭所有连接（应用退出时调用）"""
        self._log.info("Disconnecting all connections...")
        with self._lock:
            for conn in self._pool:
                try:
                    conn.api.disconnect()
                except Exception:
                    pass
            self._pool.clear()
        while True:
            try:
                self._available.get_nowait()
            except queue.Empty:
                break
        self._log.info("All connections closed")

    @property
    def healthy_count(self) -> int:
        """当前健康连接数（线程安全）"""
        return self._healthy_count()

    @property
    def pool_size(self) -> int:
        """当前池大小"""
        with self._lock:
            return len(self._pool)

    # ── 内部方法 ──────────────────────────────────────────────────

    def _healthy_count(self) -> int:
        with self._lock:
            return sum(1 for c in self._pool if c.status == ConnStatus.ALIVE)

    def _do_probe(self):
        """实际探测逻辑"""
        need = self._max_pool - self._healthy_count()
        if need <= 0:
            return

        candidates = self._get_candidates()
        if not candidates:
            self._log.warning("[probe] no candidates available")
            return

        # 混洗
        random.shuffle(candidates)
        self._log.info(
            "[probe] need %d, candidates %d (batch=%d)",
            need, len(candidates), self._probe_batch,
        )

        successful: list[PooledConnection] = []

        for batch_start in range(0, len(candidates), self._probe_batch):
            batch = candidates[batch_start:batch_start + self._probe_batch]
            self._log.info(
                "[probe] batch %d/%d (%d servers)",
                batch_start // self._probe_batch + 1,
                (len(candidates) + self._probe_batch - 1) // self._probe_batch,
                len(batch),
            )

            batch_results = self._probe_batch(batch)
            for conn in batch_results:
                if conn is not None:
                    successful.append(conn)
                    if len(successful) >= need:
                        break

            if len(successful) >= need:
                break

        if not successful:
            self._log.warning("[probe] all batches failed, sleeping 30s before retry")
            return

        # 按延迟排序，取最快的
        successful.sort(key=lambda c: c.latency)
        keep = successful[:min(need, len(successful))]

        with self._lock:
            for conn in keep:
                conn.status = ConnStatus.ALIVE
                self._pool.append(conn)
                self._available.put(conn)
                name = conn.name or ""
                self._log.info(
                    "[probe] +1 %s:%d (%.1fms) [%s]", conn.host, conn.port, conn.latency, name
                )

        # 未选中的连接必须显式关闭（防孤儿）
        for conn in successful:
            if conn not in keep:
                try:
                    conn.api.disconnect()
                except Exception:
                    pass

        self._log.info(
            "[probe] done: pool %d/%d, healthy %d",
            len(self._pool), self._max_pool, self._healthy_count(),
        )

    def _probe_batch(self, batch: list[tuple[str, int]]) -> list:
        """并发探测一批服务器，返回成功的连接列表"""

        def try_one(h: str, p: int) -> Optional[PooledConnection]:
            # 黑名单检查
            with self._blacklist_lock:
                if (h, p) in self._blacklist:
                    return None

            start = time.time()
            try:
                api = TdxHq_API(heartbeat=True, auto_retry=True)
                result = api.connect(h, p, time_out=self._probe_timeout)
                if not result:
                    try:
                        api.disconnect()
                    except Exception:
                        pass
                    return None

                count = api.get_security_count(0)
                if count is None or not (1000 <= count <= 50000):
                    try:
                        api.disconnect()
                    except Exception:
                        pass
                    return None

                latency = (time.time() - start) * 1000  # ms
                meta = self._meta.get((h, p), {})
                conn = PooledConnection(
                    api=api,
                    host=h,
                    port=p,
                    status=ConnStatus.INIT,
                    latency=latency,
                    created_at=time.time(),
                    last_used=time.time(),
                    name=meta.get("name", ""),
                )
                return conn

            except ConnectionRefusedError:
                # 防火墙拦截，加入黑名单
                with self._blacklist_lock:
                    self._blacklist.add((h, p))
                self._log.warning("[probe] blacklist %s:%d (ConnectionRefused)", h, p)
                return None
            except TimeoutError:
                return None
            except Exception:
                return None

        with ThreadPoolExecutor(max_workers=min(len(batch), self._probe_batch)) as pool:
            futures = {pool.submit(try_one, h, p): (h, p) for h, p in batch}
            results: list = []

            try:
                for future in as_completed(futures, timeout=self._probe_timeout + 2):
                    try:
                        conn = future.result()
                        if conn is not None:
                            results.append(conn)
                    except Exception:
                        pass
            except TimeoutError:
                for f in futures:
                    f.cancel()

        return results

    def _is_conn_alive(self, conn: PooledConnection) -> bool:
        """僵尸连接检测"""
        if conn.api is None:
            return False
        try:
            conn.api.client.settimeout(3)
            count = conn.api.get_security_count(0)
            return count is not None and 1000 <= count <= 50000
        except Exception:
            return False
        finally:
            try:
                conn.api.client.settimeout(None)
            except Exception:
                pass

    def _get_candidates(self) -> list[tuple[str, int]]:
        """获取候选服务器列表（排除黑名单和已在池中的）"""
        with self._lock:
            existing = {(c.host, c.port) for c in self._pool}

        candidates = []
        for h, p in self._servers:
            if (h, p) in existing:
                continue
            with self._blacklist_lock:
                if (h, p) in self._blacklist:
                    continue
            candidates.append((h, p))

        return candidates

    def _load_servers(self):
        """从 tdx_servers.json 加载服务器列表"""
        self._servers = []
        self._meta = {}

        if not os.path.exists(self._server_file):
            self._log.info("Server file %s not found, using built-in defaults", self._server_file)
            self._servers = [(s["ip"], s["port"]) for s in _KNOWN_STOCK_IPS]
            for s in _KNOWN_STOCK_IPS:
                self._meta[(s["ip"], s["port"])] = {"name": s["name"], "builtin": True}
            return

        try:
            with open(self._server_file, "r", encoding="utf-8") as f:
                data = json.load(f)

            saved_servers = data.get("servers", [])
            if saved_servers:
                for s in saved_servers:
                    key = (s["host"], s["port"])
                    self._servers.append(key)
                    self._meta[key] = {
                        "name": s.get("name", ""),
                        "builtin": s.get("builtin", False),
                    }

            # 补充内置 IP（确保不丢失）
            existing = set(self._servers)
            for s in _KNOWN_STOCK_IPS:
                key = (s["ip"], s["port"])
                if key not in existing:
                    self._servers.append(key)
                    self._meta[key] = {"name": s["name"], "builtin": True}

            self._log.info(
                "Loaded %d servers from %s (builtin: %d)",
                len(self._servers), self._server_file,
                sum(1 for m in self._meta.values() if m.get("builtin")),
            )
        except Exception as e:
            self._log.warning("Failed to load servers: %s, using built-in defaults", e)
            self._servers = [(s["ip"], s["port"]) for s in _KNOWN_STOCK_IPS]
            for s in _KNOWN_STOCK_IPS:
                self._meta[(s["ip"], s["port"])] = {"name": s["name"], "builtin": True}

        # 去重
        seen = set()
        unique = []
        for s in self._servers:
            if s not in seen:
                seen.add(s)
                unique.append(s)
        self._servers = unique

    def _trigger_probe(self):
        """异步触发补充探测"""
        t = threading.Thread(target=self.probe, daemon=True, name="pool-probe-trigger")
        t.start()

    def _start_health_check(self):
        """启动健康检查后台线程"""

        def _loop():
            # 首次给 15s 启动缓冲
            time.sleep(15)
            while True:
                time.sleep(10)
                try:
                    self.health_check()
                except Exception:
                    self._log.exception("[health] check error")

        t = threading.Thread(target=_loop, daemon=True, name="pool-health-checker")
        t.start()
        self._log.info("Health checker started (interval=10s)")


# ═══════════════════════════════════════════════════════════════
# 独立测试
# ═══════════════════════════════════════════════════════════════
if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
    )

    print("=" * 60)
    print("  TDX Connection Pool — 独立测试")
    print("=" * 60)

    pool = TdxConnectionPool(
        min_pool=2,
        max_pool=3,
        probe_batch=5,
        probe_timeout=3.0,
    )

    print(f"\nPool started: {pool.healthy_count} healthy / {pool.pool_size} total")
    print(f"Servers: {len(pool._servers)}")

    # 测试 acquire/release
    print("\n--- Testing acquire/release ---")
    conn = pool.acquire(timeout=10.0)
    if conn:
        print(f"  ✅ Acquired: {conn.host}:{conn.port} ({conn.latency:.1f}ms)")
        try:
            count = conn.api.get_security_count(0)
            print(f"     get_security_count(0) = {count}")
        except Exception as e:
            print(f"     Error: {e}")
        pool.release(conn)
        print(f"  ✅ Released")
    else:
        print(f"  ❌ Failed to acquire connection")

    # 测试健康检查
    print("\n--- Health check ---")
    pool.health_check()
    print(f"  Healthy: {pool.healthy_count}")

    # 获取多个连接
    print("\n--- Multi acquire ---")
    conns = []
    for i in range(pool._max_pool):
        c = pool.acquire(timeout=5.0)
        if c:
            conns.append(c)
            print(f"  [{i}] {c.host}:{c.port} ({c.latency:.1f}ms)")
        else:
            print(f"  [{i}] None")

    for c in conns:
        pool.release(c)
    print(f"  All released")

    # 清理
    print("\n--- Disconnect all ---")
    pool.disconnect_all()
    print("  Done")

    print("\n✅ Test complete")
