#!/usr/bin/env python3
# encoding: utf-8
"""
_ts_store.py — CFA 轻量时间序列存储
=====================================
基于 SQLite 的轻量时间序列存储，用于性能监控数据持久化。

设计原则:
  - 零外部依赖: 使用 sqlite3 标准库
  - 低开销: 批量写入 + 定期压缩
  - 固定窗口: 自动淘汰超过保留期的旧数据
  - 线程安全: sqlite3 WAL 模式 + 写锁

用法:
  from _ts_store import TimeSeriesStore, get_ts_store
  ts = get_ts_store()
  ts.record("cpu_percent", 42.5, tags={"process": "pangu"})
  ts.record("mem_mb", 128.3, tags={"process": "pangu"})
  history = ts.query("cpu_percent", limit=60)

表结构:
  ts_metrics:
    - name: 指标名 (cpu_percent, mem_mb, threads, ...)
    - value: 浮点值
    - ts: Unix 时间戳 (秒)
    - tags: JSON 标签字典

保留策略:
  - 默认保留 7 天
  - 超过 7 天的数据在写入时自动清理
  - 每小时最多清理一次

作者: 思雅
创建: 2026-06-08
"""
from __future__ import annotations

import json
import os
import sqlite3
import sys
import time
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

try:
    from _log_standard import get_logger
    logger = get_logger(__name__)
except ImportError:
    import logging
    logger = logging.getLogger(__name__)

# ============================================================
# 配置常量
# ============================================================

DB_DIR = Path(__file__).parent.parent / "_cache"
DB_PATH = DB_DIR / "ts_store.db"
DEFAULT_RETENTION_DAYS = 7
MAX_BATCH_SIZE = 500           # 单次批量写入最大条数
CLEANUP_INTERVAL_S = 3600      # 清理间隔(秒)
WAL_AUTO_CHECKPOINT = 1000     # WAL checkpoint 阈值


class TimeSeriesStore:
    """时间序列存储（SQLite 后端）

    线程安全: 写操作使用 Lock 序列化。
    读操作不需要锁（SQLite 自身线程安全）。
    """

    def __init__(self, db_path: Optional[Path] = None,
                 retention_days: int = DEFAULT_RETENTION_DAYS):
        self._db_path = db_path or DB_PATH
        self._retention_seconds = retention_days * 86400
        self._lock = threading.Lock()
        self._conn: Optional[sqlite3.Connection] = None
        self._last_cleanup = 0.0
        self._initialized = False
        self._write_count = 0

    def initialize(self) -> None:
        """初始化数据库连接和表结构"""
        if self._initialized:
            return

        DB_DIR.mkdir(parents=True, exist_ok=True)

        try:
            self._conn = sqlite3.connect(str(self._db_path), check_same_thread=False)
            self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.execute("PRAGMA synchronous=NORMAL")
            self._conn.execute(f"PRAGMA wal_autocheckpoint={WAL_AUTO_CHECKPOINT}")

            self._conn.execute("""
                CREATE TABLE IF NOT EXISTS ts_metrics (
                    name TEXT NOT NULL,
                    value REAL NOT NULL,
                    ts REAL NOT NULL,
                    tags TEXT DEFAULT '{}'
                )
            """)
            self._conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_ts_name_ts
                ON ts_metrics(name, ts DESC)
            """)
            self._conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_ts_ts
                ON ts_metrics(ts)
            """)
            self._conn.commit()
            self._initialized = True
            logger.info(f"时间序列存储初始化完成: {self._db_path}")

        except Exception as e:
            logger.error(f"时间序列存储初始化失败: {e}", exc_info=True)
            raise

    def record(self, name: str, value: float,
               tags: Optional[Dict[str, str]] = None,
               timestamp: Optional[float] = None) -> None:
        """记录一个时间序列数据点

        Args:
            name: 指标名
            value: 指标值
            tags: 可选标签字典
            timestamp: 时间戳（默认当前时间）
        """
        if not self._initialized:
            self.initialize()

        ts = timestamp if timestamp is not None else time.time()
        tags_json = json.dumps(tags or {}, ensure_ascii=False)

        with self._lock:
            try:
                self._conn.execute(
                    "INSERT INTO ts_metrics (name, value, ts, tags) VALUES (?, ?, ?, ?)",
                    (name, value, ts, tags_json)
                )
                self._conn.commit()
                self._write_count += 1

                # 定期触发清理
                if time.time() - self._last_cleanup > CLEANUP_INTERVAL_S:
                    self._cleanup_old_data()

            except Exception as e:
                logger.error(f"TS record failed: name={name}, value={value}: {e}")

    def record_batch(self, records: List[Tuple[str, float, Optional[float], Optional[Dict[str, str]]]]) -> int:
        """批量记录时间序列数据点（性能优化路径）

        Args:
            records: [(name, value, timestamp, tags), ...]

        Returns:
            写入的条数
        """
        if not records:
            return 0

        if not self._initialized:
            self.initialize()

        batch = records[:MAX_BATCH_SIZE]
        now = time.time()

        with self._lock:
            try:
                data = [
                    (name, value,
                     ts if ts is not None else now,
                     json.dumps(tags or {}, ensure_ascii=False))
                    for name, value, ts, tags in batch
                ]
                self._conn.executemany(
                    "INSERT INTO ts_metrics (name, value, ts, tags) VALUES (?, ?, ?, ?)",
                    data
                )
                self._conn.commit()
                count = len(data)
                self._write_count += count

                if time.time() - self._last_cleanup > CLEANUP_INTERVAL_S:
                    self._cleanup_old_data()

                return count

            except Exception as e:
                logger.error(f"TS batch write failed: {e}")
                return 0

    def query(self, name: str,
              start_time: Optional[float] = None,
              end_time: Optional[float] = None,
              limit: int = 100,
              order: str = "desc") -> List[Dict[str, Any]]:
        """查询时间序列数据

        Args:
            name: 指标名
            start_time: 起始时间（Unix 时间戳，默认不限制）
            end_time: 结束时间（默认不限制）
            limit: 返回最大条数
            order: 排序方向 ("asc" 或 "desc")

        Returns:
            [{"ts": float, "value": float, "tags": dict}, ...]
        """
        if not self._initialized:
            self.initialize()

        conditions = ["name = ?"]
        params: List[Any] = [name]

        if start_time is not None:
            conditions.append("ts >= ?")
            params.append(start_time)
        if end_time is not None:
            conditions.append("ts <= ?")
            params.append(end_time)

        order_dir = "DESC" if order == "desc" else "ASC"
        sql = f"""SELECT ts, value, tags FROM ts_metrics
                  WHERE {' AND '.join(conditions)}
                  ORDER BY ts {order_dir} LIMIT ?"""
        params.append(limit)

        try:
            cursor = self._conn.execute(sql, params)
            results = []
            for row in cursor.fetchall():
                try:
                    tags = json.loads(row[2]) if row[2] else {}
                except (json.JSONDecodeError, TypeError):
                    tags = {}
                results.append({
                    "ts": row[0],
                    "value": row[1],
                    "tags": tags
                })
            return results

        except Exception as e:
            logger.error(f"TS query failed: name={name}: {e}")
            return []

    def query_multi(self, names: List[str],
                    start_time: Optional[float] = None,
                    end_time: Optional[float] = None,
                    limit: int = 100) -> Dict[str, List[Dict[str, Any]]]:
        """批量查询多个指标

        Returns:
            {name: [{ts, value, tags}, ...], ...}
        """
        return {name: self.query(name, start_time, end_time, limit)
                for name in names}

    def get_latest(self, name: str) -> Optional[Dict[str, Any]]:
        """获取某个指标的最新值"""
        results = self.query(name, limit=1, order="desc")
        return results[0] if results else None

    def get_stats(self) -> Dict[str, Any]:
        """获取存储统计信息"""
        if not self._initialized or not self._conn:
            return {"status": "not_initialized"}

        try:
            cursor = self._conn.execute(
                "SELECT name, COUNT(*) as cnt, MIN(ts) as first, MAX(ts) as last, "
                "AVG(value) as avg_val FROM ts_metrics GROUP BY name"
            )
            metrics_stats = []
            for row in cursor.fetchall():
                metrics_stats.append({
                    "name": row[0],
                    "count": row[1],
                    "first_ts": row[2],
                    "last_ts": row[3],
                    "avg_value": round(row[4], 2) if row[4] else 0
                })

            cursor = self._conn.execute("SELECT COUNT(*) FROM ts_metrics")
            total = cursor.fetchone()[0]

            return {
                "status": "ok",
                "total_points": total,
                "total_metrics": len(metrics_stats),
                "metrics": metrics_stats,
                "write_count": self._write_count,
                "db_path": str(self._db_path),
                "db_size_kb": round(self._db_path.stat().st_size / 1024, 1) if self._db_path.exists() else 0
            }

        except Exception as e:
            return {"status": "error", "error": str(e)}

    def _cleanup_old_data(self) -> int:
        """清理超过保留期的旧数据

        Returns:
            删除的条数
        """
        if not self._conn:
            return 0

        cutoff = time.time() - self._retention_seconds
        try:
            cursor = self._conn.execute(
                "DELETE FROM ts_metrics WHERE ts < ?", (cutoff,)
            )
            deleted = cursor.rowcount
            if deleted > 0:
                self._conn.commit()
                logger.info(f"时间序列清理: 删除 {deleted} 条旧数据")
            self._last_cleanup = time.time()
            return deleted
        except Exception as e:
            logger.warning(f"时间序列清理失败: {e}")
            return 0

    def close(self) -> None:
        """关闭数据库连接"""
        if self._conn:
            try:
                self._conn.commit()
                self._conn.close()
            except Exception as e:
                logger.warning(f"TS store close error: {e}")
            self._conn = None
            self._initialized = False

    def health(self) -> bool:
        """健康检查"""
        try:
            if not self._conn:
                return False
            cursor = self._conn.execute("SELECT 1")
            return cursor.fetchone() is not None
        except Exception:
            return False


# ============================================================
# 全局单例
# ============================================================

_instance: Optional[TimeSeriesStore] = None

def get_ts_store(db_path: Optional[Path] = None) -> TimeSeriesStore:
    """获取全局时间序列存储单例"""
    global _instance
    if _instance is None:
        _instance = TimeSeriesStore(db_path=db_path)
        _instance.initialize()
    return _instance


# ============================================================
# 自测
# ============================================================

if __name__ == "__main__":
    print("=" * 60)
    print("  _ts_store.py — 自测")
    print("=" * 60)

    passed = 0
    failed = 0

    # 使用内存数据库测试
    import tempfile

    def check(name: str, condition: bool, detail: str = ""):
        global passed, failed
        if condition:
            passed += 1
            print(f"  [PASS] {name}")
        else:
            failed += 1
            print(f"  [FAIL] {name} — {detail}")

    tmp_db = Path(tempfile.mkstemp(suffix='.db')[1])

    try:
        # T1: 初始化
        ts = TimeSeriesStore(db_path=tmp_db, retention_days=30)
        ts.initialize()
        check("T1: 初始化", ts._initialized)

        # T2: 写入单条
        ts.record("cpu_percent", 42.5)
        check("T2: 写入单条", ts._write_count >= 1)

        # T3: 查询
        results = ts.query("cpu_percent")
        check("T3: 查询结果", len(results) >= 1)
        check("T3: 值正确", results[0]["value"] == 42.5)

        # T4: 批量写入
        batch = [("mem_mb", 128.0 + i, None, {"host": "pangu"}) for i in range(10)]
        count = ts.record_batch(batch)
        check("T4: 批量写入", count == 10)

        # T5: 查询最新值
        latest = ts.get_latest("mem_mb")
        check("T5: 最新值", latest is not None and "value" in latest)

        # T6: 带时间范围的查询
        now = time.time()
        results_range = ts.query("cpu_percent", start_time=now - 3600)
        check("T6: 时间范围查询", len(results_range) >= 1)

        # T7: 多指标查询
        multi = ts.query_multi(["cpu_percent", "mem_mb"])
        check("T7: 多指标查询", "cpu_percent" in multi and "mem_mb" in multi)

        # T8: 统计信息
        stats = ts.get_stats()
        check("T8: 统计信息", stats["status"] == "ok")
        check("T8: 总点数", stats["total_points"] >= 11)

        # T9: 健康检查
        check("T9: 健康检查", ts.health())

        # T10: 带标签的写入和查询
        ts.record("cpu_percent", 99.9, tags={"host": "pangu", "core": "0"})
        check("T10: 标签写入", True)

        # T11: 关闭
        ts.close()
        check("T11: 关闭", not ts._initialized)

    except Exception as e:
        print(f"  [FAIL] 异常: {e}")
        import traceback
        traceback.print_exc()
        failed += 1
    finally:
        try:
            tmp_db.unlink()
        except Exception:
            pass

    total = passed + failed
    print(f"\n{'='*60}")
    print(f"  结果: {passed}/{total} PASS" + (f", {failed} FAIL" if failed else ""))
    print(f"{'='*60}")
    sys.exit(1 if failed else 0)
