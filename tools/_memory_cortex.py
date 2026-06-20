#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
_memory_cortex.py — CFA 记忆皮层（三层记忆系统）

Phase 1A deliverable. Depends on _cognitive_interfaces.py.

三层架构:
  WM  (Working Memory):  deque in memory, max 50 entries, session-only
  STM (Short-Term):       SQLite (WAL mode) + MemoryTagManager
  LTM (Long-Term):        JSON files in knowledge_base/memory_cortex_ltm/

检索算法:
  score = 0.4 * keyword_sim + 0.3 * importance + 0.3 * recency

  注意: Phase 1A 使用 TF-IDF-like 关键词匹配作为 embedding 占位。
        Phase 2 可替换为真实向量嵌入。

遗忘策略:
  触发: score < 0.2 且 STM 条目 > 1000
  执行: 后台异步压缩低评分条目摘要后写入 LTM
  LLM 预算: 1000 tokens/次, 频率上限 1次/5分钟

Integration:
  - MemoryTagManager for verification tags
  - _cognitive_capsule for LTM storage (optional, fallback to file)
"""

import asyncio
import json
import logging
import math
import os
import sqlite3
import time
import uuid
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from threading import Lock
from typing import (
    Any, Callable, Deque, Dict, List, Optional, 
    Set, Tuple, Union
)

# 使用绝对导入确保与 tools/ 目录无关
import sys
_BASE_DIR = Path(__file__).resolve().parent
if str(_BASE_DIR) not in sys.path:
    sys.path.insert(0, str(_BASE_DIR))

from _cognitive_interfaces import (
    CognitiveModule, CognitivePhase, CognitiveResult, CognitiveDataPayload,
    MemoryEntry, MemoryLayer, MemoryQuery, ModuleMetrics, ModuleState,
    MetricSample, COGNITIVE_API_VERSION, DEFAULT_CONFIG,
    generate_memory_id, current_timestamp,
    error_message, ERR_MEM_WM_OVERFLOW, ERR_MEM_STM_WRITE,
    ERR_MEM_LTM_RETRIEVAL, ERR_MEM_EMBEDDING, ERR_MEM_FORGET_COMPRESS,
    ERR_MEM_RETRIEVAL_PARTIAL
)

# P3: 语义嵌入引擎替代关键词匹配
from _embeddings import get_embedding_engine

logger = logging.getLogger(__name__)

# ============================================================
# 常量
# ============================================================

PROJECT_ROOT = _BASE_DIR.parent  # _memory_/
CACHE_DIR = PROJECT_ROOT / "_cache"
KB_DIR = PROJECT_ROOT / "knowledge_base"
LTM_DIR = KB_DIR / "memory_cortex_ltm"
STM_DB_PATH = CACHE_DIR / "memory_cortex_stm.db"

DEFAULT_WM_MAX = 50
DEFAULT_STM_MAX = 1000
DEFAULT_FORGET_THRESHOLD = 0.2
DEFAULT_FORGET_INTERVAL_S = 300  # 5分钟
DEFAULT_LLM_BUDGET_TOKENS = 1000

# 检索权重（总和应为 1.0）
WEIGHT_SIM = 0.4
WEIGHT_IMPORTANCE = 0.3
WEIGHT_RECENCY = 0.3

# 时间衰减半衰期（秒）
RECENCY_HALF_LIFE = 86400.0  # 24 小时


# ============================================================
# 记忆皮层实现
# ============================================================

class MemoryCortex:
    """三层记忆皮层。

    线程安全: 写操作使用 asyncio.Lock 序列化。
    读操作不需要锁（WM 使用 deque 线程安全，STM/LTM 单连接串行）。
    """

    def __init__(self, config: Optional[dict] = None):
        self._config = config or {}
        self._initialized = False
        self._shutdown_flag = False

        # 配置值
        self._wm_max = self._config.get("wm_max_size", DEFAULT_WM_MAX)
        self._stm_max = self._config.get("stm_max_size", DEFAULT_STM_MAX)
        self._forget_threshold = self._config.get(
            "forget_score_threshold", DEFAULT_FORGET_THRESHOLD
        )
        self._forget_interval = self._config.get(
            "forget_interval_s", DEFAULT_FORGET_INTERVAL_S
        )
        self._llm_budget = self._config.get(
            "forget_llm_budget_tokens", DEFAULT_LLM_BUDGET_TOKENS
        )

        # WM: 工作记忆（内存 deque）
        self._wm: Deque[MemoryEntry] = deque(maxlen=self._wm_max)

        # STM: SQLite 连接
        self._stm_conn: Optional[sqlite3.Connection] = None
        self._stm_lock = asyncio.Lock()

        # LTM: 文件存储目录
        self._ltm_dir = LTM_DIR

        # 遗忘任务控制
        self._forget_task: Optional[asyncio.Task] = None
        self._last_forget_time: float = 0.0

        # 指标统计
        self._metrics = ModuleMetrics(module_state=ModuleState.UNINITIALIZED)
        self._wm_count = 0
        self._stm_count = 0
        self._ltm_count = 0
        self._total_errors = 0
        self._total_requests = 0
        self._latencies: List[float] = []

        # MemoryTagManager 可选集成（延迟导入）
        self._tag_mgr = None

    # ----------------------------------------------------------
    # 生命周期
    # ----------------------------------------------------------

    async def initialize(self) -> None:
        """初始化记忆皮层：创建目录、连接池、加载 LTM 索引。"""
        if self._initialized:
            return

        try:
            # 1. 确保目录存在
            CACHE_DIR.mkdir(parents=True, exist_ok=True)
            LTM_DIR.mkdir(parents=True, exist_ok=True)

            # 2. 初始化 STM (SQLite)
            self._init_stm()

            # 3. 导入 MemoryTagManager（可选依赖）
            try:
                from _memory_tags import MemoryTagManager
                self._tag_mgr = MemoryTagManager()
                logger.info("记忆标签管理器已集成")
            except ImportError:
                logger.info("记忆标签管理器未安装，跳过")

            # 4. 初始化 LTM 索引（扫描已有文件）
            self._init_ltm_index()

            # 5. 启动后台遗忘任务
            self._start_forget_task()

            self._initialized = True
            self._metrics.module_state = ModuleState.READY
            logger.info(
                f"记忆皮层初始化完成: WM={self._wm_max} STM={self._stm_max} "
                f"LTM={self._ltm_count}条"
            )

        except Exception as e:
            self._metrics.module_state = ModuleState.FAILED
            logger.error(f"记忆皮层初始化失败: {e}", exc_info=True)
            raise RuntimeError(f"MemoryCortex initialize failed: {e}")

    async def shutdown(self, reason: str = "") -> None:
        """关闭记忆皮层：取消遗忘任务、关闭 SQLite、写关闭标记。"""
        if self._shutdown_flag:
            return
        self._shutdown_flag = True

        logger.info(f"记忆皮层关闭中: {reason}")

        # 取消遗忘任务
        if self._forget_task and not self._forget_task.done():
            self._forget_task.cancel()
            try:
                await self._forget_task
            except asyncio.CancelledError:
                pass

        # 关闭 SQLite
        if self._stm_conn:
            try:
                self._stm_conn.commit()
                self._stm_conn.close()
            except Exception as e:
                logger.warning(f"STM 关闭异常: {e}")
            self._stm_conn = None

        self._metrics.module_state = ModuleState.SHUTDOWN
        logger.info("记忆皮层已关闭")

    async def on_config_reload(self, new_config: dict) -> bool:
        """热更新配置。只更新非关键运行时参数。"""
        try:
            self._forget_threshold = new_config.get(
                "forget_score_threshold", self._forget_threshold
            )
            self._forget_interval = new_config.get(
                "forget_interval_s", self._forget_interval
            )
            logger.info(f"记忆皮层配置更新: threshold={self._forget_threshold}, "
                        f"interval={self._forget_interval}s")
            return True
        except Exception as e:
            logger.error(f"配置更新失败: {e}")
            return False

    # ----------------------------------------------------------
    # 内部初始化
    # ----------------------------------------------------------

    def _init_stm(self) -> None:
        """初始化 SQLite 连接与表结构。"""
        db_path = str(STM_DB_PATH)
        self._stm_conn = sqlite3.connect(db_path, check_same_thread=False)
        self._stm_conn.execute("PRAGMA journal_mode=WAL")
        self._stm_conn.execute("PRAGMA synchronous=NORMAL")
        self._stm_conn.execute("""
            CREATE TABLE IF NOT EXISTS memory_short_term (
                memory_id TEXT PRIMARY KEY,
                content TEXT NOT NULL,
                content_type TEXT DEFAULT 'text',
                importance REAL DEFAULT 0.0,
                timestamp REAL NOT NULL,
                access_count INTEGER DEFAULT 0,
                embedding TEXT,
                tags TEXT DEFAULT '[]',
                source TEXT DEFAULT '',
                metadata TEXT DEFAULT '{}',
                created_at REAL DEFAULT (julianday('now'))
            )
        """)
        self._stm_conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_stm_importance 
            ON memory_short_term(importance DESC)
        """)
        self._stm_conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_stm_timestamp 
            ON memory_short_term(timestamp DESC)
        """)
        self._stm_conn.commit()

        # 统计现有条目数
        cursor = self._stm_conn.execute("SELECT COUNT(*) FROM memory_short_term")
        self._stm_count = cursor.fetchone()[0]
        logger.info(f"STM 初始化完成: {self._stm_count}条已存在, db={db_path}")

    def _init_ltm_index(self) -> None:
        """扫描 LTM 目录，统计现有文件数。"""
        if LTM_DIR.exists():
            try:
                self._ltm_count = len(list(LTM_DIR.glob("*.json")))
            except Exception:
                self._ltm_count = 0

    # ----------------------------------------------------------
    # 写入操作
    # ----------------------------------------------------------

    async def write(self, content: str, content_type: str = "text",
                    importance: float = 0.5, tags: Optional[List[str]] = None,
                    source: str = "", metadata: Optional[dict] = None) -> MemoryEntry:
        """写入一条记忆。

        新记忆首先进入 WM。当 WM 满时，最旧的记忆自动降级到 STM。
        高重要性记忆 (importance > 0.7) 直接写入 STM 和 LTM。

        Args:
            content: 记忆内容
            content_type: 内容类型（text/decision/event/summary）
            importance: 重要性评分 (0.0~1.0)
            tags: 标签列表
            source: 来源描述
            metadata: 附加元数据

        Returns:
            MemoryEntry: 写入的记忆条目
        """
        self._total_requests += 1
        start = time.perf_counter()

        entry = MemoryEntry(
            memory_id=generate_memory_id(),
            content=content,
            content_type=content_type,
            layer=MemoryLayer.WORKING,
            importance=min(max(importance, 0.0), 1.0),  # 钳制到 [0,1]
            timestamp=current_timestamp(),
            access_count=0,
            tags=tags or [],
            source=source,
            metadata=metadata or {}
        )

        try:
            # 写入 WM
            self._wm.append(entry)
            self._wm_count = len(self._wm)

            # 如果 WM 满（刚达到 maxlen），降级最旧的到 STM
            if len(self._wm) == self._wm.maxlen:
                oldest = self._wm[0]  # deque 左侧最旧
                await self._promote_to_stm(oldest)

            # 高重要性记忆直接写入 STM 和 LTM
            if entry.importance > 0.7:
                await self._promote_to_stm(entry)
                await self._promote_to_ltm(entry)

            # 添加验证标签
            if self._tag_mgr:
                try:
                    self._tag_mgr.add_tag(
                        entry.memory_id,
                        status="pending",
                        source=source or "memory_cortex"
                    )
                except Exception as e:
                    logger.debug(f"标签写入失败: {e}")

            elapsed = (time.perf_counter() - start) * 1000
            self._latencies.append(elapsed)

            # P3: 更新嵌入引擎语料（异步、不阻塞）
            try:
                engine = get_embedding_engine()
                engine.update_corpus([content])
            except Exception:
                pass

            logger.debug(f"记忆写入完成: {entry.memory_id} "
                        f"[{content_type}] importance={importance:.2f} "
                        f"({elapsed:.1f}ms)")

        except Exception as e:
            self._total_errors += 1
            logger.error(f"记忆写入失败: {e}", exc_info=True)

        return entry

    async def _promote_to_stm(self, entry: MemoryEntry) -> None:
        """将记忆条目写入 STM (SQLite)。"""
        if not self._stm_conn:
            return

        async with self._stm_lock:
            try:
                entry.layer = MemoryLayer.SHORT_TERM
                self._stm_conn.execute(
                    """INSERT OR REPLACE INTO memory_short_term
                       (memory_id, content, content_type, importance, timestamp,
                        access_count, embedding, tags, source, metadata)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        entry.memory_id,
                        entry.content,
                        entry.content_type,
                        entry.importance,
                        entry.timestamp,
                        entry.access_count,
                        json.dumps(entry.embedding) if entry.embedding else None,
                        json.dumps(entry.tags),
                        entry.source,
                        json.dumps(entry.metadata)
                    )
                )
                self._stm_conn.commit()
                self._stm_count += 1
            except Exception as e:
                raise RuntimeError(f"STM promote failed: {e}") from e

    async def _promote_to_ltm(self, entry: MemoryEntry) -> None:
        """将记忆条目写入 LTM (JSON 文件)。

        文件路径: knowledge_base/memory_cortex_ltm/{memory_id}.json
        自动创建目录（安全设计：不依赖 initialize() 提前创建）。
        """
        try:
            LTM_DIR.mkdir(parents=True, exist_ok=True)
            entry.layer = MemoryLayer.LONG_TERM
            file_path = LTM_DIR / f"{entry.memory_id}.json"
            with open(file_path, "w", encoding="utf-8") as f:
                json.dump(entry.to_dict(), f, ensure_ascii=False, indent=2)
            self._ltm_count += 1
        except Exception as e:
            raise RuntimeError(f"LTM promote failed: {e}") from e


    async def search(self, query: MemoryQuery) -> List[MemoryEntry]:
        """根据查询检索记忆。

        检索层次: WM → STM → LTM（按层顺序）
        混合排序: score = 0.4 * sim + 0.3 * importance + 0.3 * recency
        每层检索超时: STM 80ms, LTM 100ms
        总超时: 200ms（硬性 SLA）

        Args:
            query: 检索查询参数

        Returns:
            List[MemoryEntry]: 排序后的记忆列表（按 score 降序）
        """
        self._total_requests += 1
        start = time.perf_counter()

        results: List[Tuple[float, MemoryEntry]] = []  # (score, entry)

        try:
            # 1. 全文检索（带超时保护）
            stm_results, ltm_results = await asyncio.gather(
                self._search_stm_with_timeout(query),
                self._search_ltm_with_timeout(query),
                return_exceptions=True
            )

            # 处理 STM 结果
            if isinstance(stm_results, Exception):
                logger.warning(f"STM 检索异常: {stm_results}")
                self._total_errors += 1
            else:
                results.extend(stm_results)

            # 处理 LTM 结果
            if isinstance(ltm_results, Exception):
                logger.warning(f"LTM 检索异常: {ltm_results}")
                self._total_errors += 1
            else:
                results.extend(ltm_results)

            # 2. WM 检索（内存查询，快速）
            for entry in self._wm:
                score = self._compute_score(query, entry)
                if score > 0:
                    results.append((score, entry))

            # 3. 按 score 降序排列
            results.sort(key=lambda x: x[0], reverse=True)
            top_k = results[:query.top_k]

            # 更新访问计数
            for _, entry in top_k:
                entry.access_count += 1

            # 4. 记录延迟
            elapsed = (time.perf_counter() - start) * 1000
            self._latencies.append(elapsed)
            logger.debug(f"检索完成: {len(top_k)}/{len(results)} 条, "
                        f"耗时 {elapsed:.1f}ms")

            return [entry for _, entry in top_k]

        except Exception as e:
            self._total_errors += 1
            logger.error(f"检索异常: {e}", exc_info=True)
            return []

    async def _search_stm_with_timeout(
        self, query: MemoryQuery
    ) -> List[Tuple[float, MemoryEntry]]:
        """STM 检索带超时保护（80ms）。超时返回部分结果。"""
        timeout_ms = self._config.get("stm_retrieval_timeout_ms", 80)
        try:
            return await asyncio.wait_for(
                self._search_stm(query),
                timeout=timeout_ms / 1000.0
            )
        except asyncio.TimeoutError:
            logger.warning(f"STM 检索超时 ({timeout_ms}ms)")
            return []

    async def _search_ltm_with_timeout(
        self, query: MemoryQuery
    ) -> List[Tuple[float, MemoryEntry]]:
        """LTM 检索带超时保护（100ms）。超时降级为空结果。"""
        timeout_ms = self._config.get("ltm_retrieval_timeout_ms", 100)
        try:
            return await asyncio.wait_for(
                self._search_ltm(query),
                timeout=timeout_ms / 1000.0
            )
        except asyncio.TimeoutError:
            logger.warning(f"LTM 检索超时 ({timeout_ms}ms)，降级为空")
            return []

    async def _search_stm(
        self, query: MemoryQuery
    ) -> List[Tuple[float, MemoryEntry]]:
        """STM 检索：SQLite 全文 + 内存评分。"""
        if not self._stm_conn:
            return []

        try:
            cursor = self._stm_conn.execute(
                """SELECT memory_id, content, content_type, importance,
                          timestamp, access_count, embedding, tags, source, metadata
                   FROM memory_short_term
                   WHERE importance >= ?
                   ORDER BY importance DESC, timestamp DESC
                   LIMIT ?""",
                (query.min_importance, query.top_k * 3)  # 多取一些给排序留余地
            )

            results = []
            for row in cursor.fetchall():
                entry = MemoryEntry(
                    memory_id=row[0],
                    content=row[1],
                    content_type=row[2],
                    layer=MemoryLayer.SHORT_TERM,
                    importance=row[3],
                    timestamp=row[4],
                    access_count=row[5],
                    embedding=json.loads(row[6]) if row[6] else None,
                    tags=json.loads(row[7]) if row[7] else [],
                    source=row[8] or "",
                    metadata=json.loads(row[9]) if row[9] else {}
                )

                # 应用过滤器
                if not self._passes_filters(entry, query):
                    continue

                score = self._compute_score(query, entry)
                if score > 0:
                    results.append((score, entry))

            results.sort(key=lambda x: x[0], reverse=True)
            return results[:query.top_k]

        except Exception as e:
            logger.error(f"STM SQL 查询异常: {e}")
            return []

    async def _search_ltm(
        self, query: MemoryQuery
    ) -> List[Tuple[float, MemoryEntry]]:
        """LTM 检索：扫描文件 + 评分排序。

        NOTE: Phase 1A 使用文件扫描（适用于 LTM 条目 < 10000）。
              Phase 2 应替换为索引或向量数据库。
        """
        if not LTM_DIR.exists():
            return []

        try:
            files = list(LTM_DIR.glob("*.json"))
            # 对大量文件做采样优化（最多扫描 500 个）
            if len(files) > 500:
                import random
                files = random.sample(files, 500)

            results = []
            for file_path in files:
                try:
                    with open(file_path, "r", encoding="utf-8") as f:
                        data = json.load(f)
                    entry = MemoryEntry.from_dict(data)
                    entry.layer = MemoryLayer.LONG_TERM

                    if not self._passes_filters(entry, query):
                        continue

                    score = self._compute_score(query, entry)
                    if score > 0:
                        results.append((score, entry))

                except (json.JSONDecodeError, IOError) as e:
                    logger.debug(f"LTM 文件跳过: {file_path.name} — {e}")
                    continue

            results.sort(key=lambda x: x[0], reverse=True)
            return results[:query.top_k]

        except Exception as e:
            logger.error(f"LTM 扫描异常: {e}")
            return []

    # ----------------------------------------------------------
    # 核心算法
    # ----------------------------------------------------------

    def _compute_score(self, query: MemoryQuery, entry: MemoryEntry) -> float:
        """计算记忆条目与查询的匹配得分。

        score = 0.4 * semantic_sim + 0.3 * importance + 0.3 * recency

        P3 upgrade: 使用 _embeddings 引擎计算语义相似度替代关键词匹配。
        当嵌入引擎不可用时降级到 Jaccard 关键词重叠。

        Args:
            query: 查询参数
            entry: 记忆条目

        Returns:
            float: 得分 (0.0~1.0)
        """
        # 1. 语义相似度（P3: 嵌入引擎）
        try:
            engine = get_embedding_engine()
            sim = engine.similarity(query.query_text, entry.content)
        except Exception:
            # 降级到关键词匹配
            sim = self._keyword_fallback(query.query_text, entry.content)

        # 2. 重要性
        imp = entry.importance

        # 3. 时效性（指数衰减）
        age = current_timestamp() - entry.timestamp
        recency = math.exp(-age / RECENCY_HALF_LIFE) if age > 0 else 1.0

        # 加权求和
        score = WEIGHT_SIM * sim + WEIGHT_IMPORTANCE * imp + WEIGHT_RECENCY * recency
        return min(max(score, 0.0), 1.0)

    def _keyword_fallback(self, query: str, content: str) -> float:
        """关键词相似度降级方案（Jaccard + 短语匹配）

        当嵌入引擎不可用时使用。
        """
        if not query or not content:
            return 0.0

        query_lower = query.lower()
        content_lower = content.lower()

        import re
        query_words = set(re.findall(r'\w+', query_lower))
        content_words = set(re.findall(r'\w+', content_lower))

        if not query_words or not content_words:
            return 0.0

        intersection = query_words & content_words
        union = query_words | content_words
        jaccard = len(intersection) / len(union) if union else 0.0

        phrase_bonus = 0.2 if query_lower in content_lower else 0.0

        return min(jaccard + phrase_bonus, 1.0)

    def _passes_filters(self, entry: MemoryEntry, query: MemoryQuery) -> bool:
        """检查记忆条目是否通过所有过滤器。"""
        # 内容类型过滤
        if query.content_type_filter and entry.content_type != query.content_type_filter:
            return False

        # 标签过滤
        if query.tags_filter:
            entry_tags = set(t.lower() for t in entry.tags)
            query_tags = set(t.lower() for t in query.tags_filter)
            if not query_tags.intersection(entry_tags):
                return False

        return True

    # ----------------------------------------------------------
    # 遗忘与压缩
    # ----------------------------------------------------------

    def _start_forget_task(self) -> None:
        """启动后台遗忘循环任务。"""
        loop = asyncio.get_event_loop()
        self._forget_task = loop.create_task(self._forget_loop())

    async def _forget_loop(self) -> None:
        """遗忘循环：定期检查并压缩低评分记忆。"""
        while not self._shutdown_flag:
            try:
                await asyncio.sleep(self._forget_interval)
                if self._shutdown_flag:
                    break
                await self._run_forget_cycle()
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"遗忘循环异常: {e}")

    async def _run_forget_cycle(self) -> None:
        """执行一次遗忘周期。

        触发条件: STM 条目超过最大值的 80% 或距离上次遗忘超过间隔。
        """
        now = current_timestamp()
        time_since_last = now - self._last_forget_time

        if self._stm_count < self._stm_max * 0.8:
            if time_since_last < self._forget_interval:
                return  # 条目数不足且未到时间

        if time_since_last < self._forget_interval * 0.5:
            return  # 最小间隔保护

        logger.info(f"遗忘周期开始: STM={self._stm_count}, "
                    f"LTM={self._ltm_count}")

        try:
            async with self._stm_lock:
                await self._compress_low_score_entries()
            self._last_forget_time = now
            logger.info("遗忘周期完成")
        except Exception as e:
            logger.error(f"遗忘周期失败: {e}")

    async def _compress_low_score_entries(self) -> None:
        """压缩低评分 STM 条目：提取摘要后写入 LTM，从 STM 删除。"""
        if not self._stm_conn:
            return

        cursor = self._stm_conn.execute(
            """SELECT memory_id, content, content_type, importance, timestamp,
                      access_count, tags, source, metadata
               FROM memory_short_term
               WHERE importance < ?
               ORDER BY importance ASC
               LIMIT 50""",  # 每次最多压缩 50 条
            (self._forget_threshold,)
        )

        entries = cursor.fetchall()
        if not entries:
            return

        compressed_count = 0
        for row in entries:
            try:
                # 构造压缩后的摘要
                content = row[1]
                summary = content[:200] + "..." if len(content) > 200 else content

                # 写入 LTM 作为压缩条目
                ltm_entry = MemoryEntry(
                    memory_id=f"forget_{row[0]}",
                    content=summary,
                    content_type="summary",
                    layer=MemoryLayer.LONG_TERM,
                    importance=max(row[3], 0.1),  # 保留最低重要性
                    timestamp=row[4],
                    tags=json.loads(row[6]) if row[6] else [],
                    source=f"forget_compress:{row[7]}" if row[7] else "forget_compress",
                    metadata={"original_id": row[0], "compressed": True}
                )

                # 写入 LTM 文件
                file_path = LTM_DIR / f"{ltm_entry.memory_id}.json"
                with open(file_path, "w", encoding="utf-8") as f:
                    json.dump(ltm_entry.to_dict(), f, ensure_ascii=False, indent=2)
                self._ltm_count += 1

                # 从 STM 删除
                self._stm_conn.execute(
                    "DELETE FROM memory_short_term WHERE memory_id = ?",
                    (row[0],)
                )
                compressed_count += 1

            except Exception as e:
                logger.warning(f"压缩条目失败 ({row[0]}): {e}")
                continue

        if compressed_count > 0:
            self._stm_conn.commit()
            self._stm_count -= compressed_count
            logger.info(f"遗忘压缩: {compressed_count} 条已从 STM 移至 LTM")

    # ----------------------------------------------------------
    # 指标与健康检查
    # ----------------------------------------------------------

    def get_metrics(self) -> ModuleMetrics:
        """返回当前指标快照。"""
        # 计算 P99 延迟
        if self._latencies:
            sorted_lat = sorted(self._latencies)
            p99_idx = max(0, int(len(sorted_lat) * 0.99) - 1)
            p99 = sorted_lat[p99_idx]
            # 保留最近 1000 个采样
            if len(self._latencies) > 1000:
                self._latencies = self._latencies[-1000:]
        else:
            p99 = 0.0

        err_rate = self._total_errors / max(self._total_requests, 1)

        return ModuleMetrics(
            latency_p99_ms=p99,
            error_rate_1m=err_rate,
            queue_depth=len(self._wm),
            module_state=self._metrics.module_state,
            custom_stats={
                "wm_usage_ratio": len(self._wm) / max(self._wm_max, 1),
                "stm_count": self._stm_count,
                "ltm_count": self._ltm_count,
                "stm_usage_ratio": self._stm_count / max(self._stm_max, 1)
            }
        )

    def health(self) -> bool:
        """返回记忆皮层是否健康可用。"""
        return (
            self._initialized
            and not self._shutdown_flag
            and self._stm_conn is not None
            and self._metrics.module_state == ModuleState.READY
        )

    def module_id(self) -> str:
        return "memory_cortex"


# ============================================================
# CognitiveModule 适配器
# ============================================================

class CognitiveMemoryCortex(CognitiveModule):
    """CognitiveModule 协议的 MemoryCortex 适配器。

    将 MemoryCortex 包装为 CognitiveModule 接口，
    以便 CognitiveCoordinator 统一调度。
    """
    api_version: str = COGNITIVE_API_VERSION

    def __init__(self, config: Optional[dict] = None):
        self._cortex = MemoryCortex(config)
        self._config = config or {}

    async def initialize(self, config: dict) -> None:
        self._config.update(config)
        await self._cortex.initialize()

    async def shutdown(self, reason: str = "") -> None:
        await self._cortex.shutdown(reason)

    async def on_config_reload(self, new_config: dict) -> bool:
        return await self._cortex.on_config_reload(new_config)

    async def process(self, state: dict) -> CognitiveResult:
        """处理认知状态中的记忆读写请求。

        期望 state 结构:
        {
            "memory_write": {"content": "...", "importance": 0.5, ...},
            "memory_query": {"query_text": "...", "top_k": 10, ...}
        }

        如果 state 中包含 memory_write，执行写入。
        如果 state 中包含 memory_query，执行检索。
        如果都包含，先写后查。
        """
        try:
            results = {}

            # 写入
            write_req = state.get("memory_write")
            if write_req:
                entry = await self._cortex.write(
                    content=write_req.get("content", ""),
                    content_type=write_req.get("content_type", "text"),
                    importance=write_req.get("importance", 0.5),
                    tags=write_req.get("tags"),
                    source=write_req.get("source", "cognitive_cycle"),
                    metadata=write_req.get("metadata")
                )
                results["written_id"] = entry.memory_id

            # 检索
            query_req = state.get("memory_query")
            if query_req:
                query = MemoryQuery(
                    query_text=query_req.get("query_text", ""),
                    top_k=query_req.get("top_k", 10),
                    min_importance=query_req.get("min_importance", 0.0),
                    tags_filter=query_req.get("tags_filter", [])
                )
                entries = await self._cortex.search(query)
                results["found_count"] = len(entries)
                results["entries"] = [e.to_dict() for e in entries]

            return CognitiveResult.ok(
                CognitivePhase.MEMORY,
                content=results,
                confidence=0.9 if results else 0.5
            )

        except Exception as e:
            logger.error(f"MemoryCortex process 异常: {e}", exc_info=True)
            return CognitiveResult.error(
                CognitivePhase.MEMORY,
                ERR_MEM_STM_WRITE,
                str(e)
            )

    def module_id(self) -> str:
        return "memory_cortex"

    def health(self) -> bool:
        return self._cortex.health()

    def get_metrics(self) -> ModuleMetrics:
        return self._cortex.get_metrics()


# ============================================================
# 便捷函数
# ============================================================

async def create_memory_cortex(config_path: Optional[str] = None) -> CognitiveMemoryCortex:
    """创建并初始化记忆皮层实例。

    Args:
        config_path: 可选的配置文件路径。如果为 None，使用默认配置。

    Returns:
        CognitiveMemoryCortex: 已初始化的实例
    """
    config = {}
    if config_path:
        from _cognitive_interfaces import load_cognitive_config
        config = load_cognitive_config(config_path)
        config = config.get("memory_cortex", {})

    cortex = CognitiveMemoryCortex(config)
    await cortex.initialize(config)
    return cortex
