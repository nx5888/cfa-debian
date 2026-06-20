#!/usr/bin/env python3
"""
_task_planner.py — Phase 3: DAG任务规划器

将决策链输出 + 策略选择结果分解为可执行的DAG任务树。
支持 AND/OR 节点、Tarjan循环检测、持久化快照。

Design:
- DAG任务树，节点有 AND/OR 逻辑
- Tarjan算法检测循环依赖
- 持久化到 buffer/task_progress.json + 自动快照每5分钟
- 支持暂停/恢复/取消
- Implements CognitiveModule protocol
"""

import asyncio
import enum
import json
import logging
import os
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from _cognitive_interfaces import (
    CognitivePhase,
    CognitiveDataPayload,
    CognitiveResult,
    ModuleMetrics,
    ModuleState,
)

logger = logging.getLogger(__name__)

# ============================================================
# 常量
# ============================================================

CACHE_DIR = Path(__file__).resolve().parent.parent / "_cache"
PROGRESS_FILE = CACHE_DIR / "task_progress.json"
AUTO_SNAPSHOT_INTERVAL_S = 300  # 5分钟自动快照

MAX_CONCURRENT_TASKS = 5
"""最大并发执行任务数。"""

# ============================================================
# 枚举
# ============================================================

class TaskStatus(enum.IntEnum):
    """任务节点状态。"""
    PENDING = 1       # 等待依赖
    READY = 2         # 依赖就绪，等待执行
    RUNNING = 3       # 执行中
    COMPLETED = 4     # 完成
    FAILED = 5        # 失败
    CANCELLED = 6     # 取消
    SUSPENDED = 7     # 暂停

class NodeType(enum.IntEnum):
    """节点逻辑类型。"""
    AND = 1   # 所有子任务完成才完成
    OR = 2    # 任一子任务完成即完成
    LEAF = 3  # 原子任务（无子任务）

TASK_STATUS_NAMES: Dict[TaskStatus, str] = {
    TaskStatus.PENDING: "等待",
    TaskStatus.READY: "就绪",
    TaskStatus.RUNNING: "执行中",
    TaskStatus.COMPLETED: "完成",
    TaskStatus.FAILED: "失败",
    TaskStatus.CANCELLED: "取消",
    TaskStatus.SUSPENDED: "暂停",
}

NODE_TYPE_NAMES: Dict[NodeType, str] = {
    NodeType.AND: "AND(全部)",
    NodeType.OR: "OR(任一)",
    NodeType.LEAF: "原子任务",
}

# ============================================================
# 数据类
# ============================================================

@dataclass
class TaskNode:
    """DAG 任务树节点。"""
    task_id: str = ""
    name: str = ""
    description: str = ""
    node_type: NodeType = NodeType.LEAF
    status: TaskStatus = TaskStatus.PENDING
    parent_id: Optional[str] = None
    dependency_ids: List[str] = field(default_factory=list)
    """当前节点的依赖（本节点需要等待它们完成）。"""
    children_ids: List[str] = field(default_factory=list)
    """子节点 ID（非 LEAF 节点使用）。"""
    metadata: Dict[str, Any] = field(default_factory=dict)
    """自定义元数据（优先级、预计耗时、资源需求等）。"""
    result: Optional[Dict[str, Any]] = None
    """执行结果。"""
    error: str = ""
    created_at: float = 0.0
    started_at: float = 0.0
    completed_at: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "task_id": self.task_id,
            "name": self.name,
            "description": self.description,
            "node_type": self.node_type.value,
            "status": self.status.value,
            "parent_id": self.parent_id,
            "dependency_ids": self.dependency_ids,
            "children_ids": self.children_ids,
            "metadata": self.metadata,
            "result": self.result,
            "error": self.error,
            "created_at": self.created_at,
            "started_at": self.started_at,
            "completed_at": self.completed_at,
        }

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "TaskNode":
        return cls(
            task_id=d.get("task_id", ""),
            name=d.get("name", ""),
            description=d.get("description", ""),
            node_type=NodeType(d.get("node_type", 3)),
            status=TaskStatus(d.get("status", 1)),
            parent_id=d.get("parent_id"),
            dependency_ids=d.get("dependency_ids", []),
            children_ids=d.get("children_ids", []),
            metadata=d.get("metadata", {}),
            result=d.get("result"),
            error=d.get("error", ""),
            created_at=d.get("created_at", 0.0),
            started_at=d.get("started_at", 0.0),
            completed_at=d.get("completed_at", 0.0),
        )


@dataclass
class PlanSnapshot:
    """任务规划快照（持久化使用）。"""
    plan_id: str = ""
    root_task_id: str = ""
    nodes: Dict[str, TaskNode] = field(default_factory=dict)
    status: str = "active"  # active, paused, completed, cancelled
    created_at: float = 0.0
    updated_at: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "plan_id": self.plan_id,
            "root_task_id": self.root_task_id,
            "nodes": {tid: n.to_dict() for tid, n in self.nodes.items()},
            "status": self.status,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "PlanSnapshot":
        return cls(
            plan_id=d.get("plan_id", ""),
            root_task_id=d.get("root_task_id", ""),
            nodes={tid: TaskNode.from_dict(n) for tid, n in d.get("nodes", {}).items()},
            status=d.get("status", "active"),
            created_at=d.get("created_at", 0.0),
            updated_at=d.get("updated_at", 0.0),
        )


# ============================================================
# Tarjan 强连通分量检测
# ============================================================

def detect_cycle(nodes: Dict[str, TaskNode]) -> List[List[str]]:
    """Tarjan算法检测DAG中的循环依赖。

    返回所有强连通分量（SCC）的列表，每个SCC包含节点ID列表。
    如果存在 size>1 的SCC，表示有循环依赖。
    
    Args:
        nodes: 节点ID -> TaskNode 字典
    
    Returns:
        所有强连通分量的列表
    """
    index_counter = [0]
    index_map: Dict[str, int] = {}
    lowlink: Dict[str, int] = {}
    on_stack: Set[str] = set()
    stack: List[str] = []
    sccs: List[List[str]] = []

    def strongconnect(node_id: str) -> None:
        index_map[node_id] = index_counter[0]
        lowlink[node_id] = index_counter[0]
        index_counter[0] += 1
        stack.append(node_id)
        on_stack.add(node_id)

        node = nodes.get(node_id)
        if node:
            for dep_id in node.dependency_ids:
                if dep_id not in index_map:
                    strongconnect(dep_id)
                    lowlink[node_id] = min(lowlink[node_id], lowlink.get(dep_id, 0))
                elif dep_id in on_stack:
                    lowlink[node_id] = min(lowlink[node_id], index_map.get(dep_id, 0))

        if lowlink.get(node_id) == index_map.get(node_id):
            scc: List[str] = []
            while True:
                w = stack.pop()
                on_stack.discard(w)
                scc.append(w)
                if w == node_id:
                    break
            if len(scc) > 1:
                sccs.append(scc)

    for nid in nodes:
        if nid not in index_map:
            strongconnect(nid)

    return sccs


# ============================================================
# 任务规划器
# ============================================================

class TaskPlanner:
    """DAG 任务规划器引擎。

    将决策+策略输出分解为可执行的DAG任务树。
    Non-CognitiveModule 版本（供 CognitiveModule 适配器调用）。
    """

    def __init__(self, config: Optional[dict] = None):
        self._config = config or {}
        self._plan: Optional[PlanSnapshot] = None
        self._auto_snapshot_task: Optional[asyncio.Task] = None
        self._executor_lock = asyncio.Lock()
        self._total_plans = 0
        self._total_tasks_created = 0
        self._latencies: List[float] = []
        self._last_metrics = ModuleMetrics(module_state=ModuleState.UNINITIALIZED)
        self._initialized = False
        self._shutdown_flag = False

    # ----------------------------------------------------------
    # 生命周期
    # ----------------------------------------------------------

    async def initialize(self) -> None:
        """初始化任务规划器。"""
        self._initialized = True
        self._last_metrics.module_state = ModuleState.READY

        # 尝试恢复上次快照
        if PROGRESS_FILE.exists():
            try:
                with open(PROGRESS_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
                self._plan = PlanSnapshot.from_dict(data)
                logger.info(f"恢复任务规划快照: {self._plan.plan_id} "
                           f"({len(self._plan.nodes)} 节点, status={self._plan.status})")
            except Exception as e:
                logger.warning(f"快照恢复失败: {e}")

        # 启动自动快照协程
        self._auto_snapshot_task = asyncio.create_task(self._auto_snapshot_loop())

        logger.info("任务规划器初始化完成")

    async def shutdown(self, reason: str = "") -> None:
        """关闭任务规划器，保存快照。"""
        self._shutdown_flag = True

        # 取消自动快照
        if self._auto_snapshot_task:
            self._auto_snapshot_task.cancel()
            try:
                await self._auto_snapshot_task
            except asyncio.CancelledError:
                pass

        # 保存最终快照
        await self._persist_snapshot()

        self._last_metrics.module_state = ModuleState.SHUTDOWN
        logger.info(f"任务规划器关闭: {reason}")

    # ----------------------------------------------------------
    # 主入口
    # ----------------------------------------------------------

    async def create_plan(
        self,
        decision_output: Dict[str, Any],
        strategy_output: Optional[Dict[str, Any]] = None,
    ) -> PlanSnapshot:
        """从决策+策略输出创建任务计划。

        Args:
            decision_output: 决策链输出（含选定的方案和行动步骤）
            strategy_output: 策略选择器输出（可选，影响任务参数）

        Returns:
            PlanSnapshot: 创建的规划快照
        """
        start = time.perf_counter()
        plan_id = f"plan_{uuid.uuid4().hex[:12]}"

        # 从决策输出构建任务节点
        nodes: Dict[str, TaskNode] = {}
        root_id = f"root_{plan_id}"

        # 根节点（AND类型，需所有子任务完成）
        root = TaskNode(
            task_id=root_id,
            name="认知增强主计划",
            description=f"基于决策 '{decision_output.get('selected', '未知')}' 的任务计划",
            node_type=NodeType.AND,
            status=TaskStatus.PENDING,
            created_at=time.time(),
            metadata={"source": "decision_chain", "plan_id": plan_id},
        )
        nodes[root_id] = root

        # 从行动步骤创建子任务
        plan_steps = decision_output.get("plan", [])
        if not plan_steps:
            # 如果没有行动步骤，创建一组默认任务
            plan_steps = [
                {"name": "分析当前状态", "order": 1, "estimated_time": "5分钟"},
                {"name": "执行决策方案", "order": 2, "estimated_time": "10分钟"},
                {"name": "验证执行结果", "order": 3, "estimated_time": "5分钟"},
            ]

        prev_task_id = None
        for step in plan_steps:
            step_name = step.get("name", f"步骤{step.get('order', '?')}")
            task_id = f"task_{uuid.uuid4().hex[:8]}"

            deps = []
            if prev_task_id:
                deps.append(prev_task_id)

            # 如果策略输出指定了批处理，则加并行节点
            if strategy_output:
                strategy_id = strategy_output.get("selected_strategy", 0)
                if strategy_id == 9:  # BATCH_PROCESS
                    # 批处理模式：增加合并节点
                    pass

            task = TaskNode(
                task_id=task_id,
                name=step_name,
                description=step.get("description", ""),
                node_type=NodeType.LEAF,
                status=TaskStatus.PENDING,
                parent_id=root_id,
                dependency_ids=deps,
                created_at=time.time(),
                metadata={
                    "order": step.get("order", 0),
                    "estimated_time": step.get("estimated_time", ""),
                    "prerequisites": step.get("prerequisites", []),
                },
            )
            nodes[task_id] = task
            root.children_ids.append(task_id)
            prev_task_id = task_id

        self._plan = PlanSnapshot(
            plan_id=plan_id,
            root_task_id=root_id,
            nodes=nodes,
            created_at=time.time(),
            updated_at=time.time(),
        )

        self._total_plans += 1
        self._total_tasks_created += len(nodes)

        # 循环检测
        cycles = detect_cycle(nodes)
        if cycles:
            logger.warning(f"检测到循环依赖: {cycles}")
            # 返回但标记警告

        elapsed_ms = (time.perf_counter() - start) * 1000
        self._latencies.append(elapsed_ms)

        logger.info(f"任务计划创建完成: {plan_id} ({len(nodes)} 节点, {elapsed_ms:.0f}ms)")

        # 立即保存快照
        await self._persist_snapshot()

        return self._plan

    async def execute_plan(self) -> Dict[str, Any]:
        """顺序执行DAG任务树（LEAF节点按依赖顺序执行）。

        由于本模块是规划而非执行引擎，此处使用模拟执行。
        实际执行由 CFA 主循环调度。
        """
        if not self._plan:
            return {"error": "无活动计划", "success": False}

        results: Dict[str, Any] = {}
        self._plan.status = "active"
        self._plan.updated_at = time.time()

        # 拓扑排序（简单BFS）
        sorted_nodes = self._topological_sort()

        for node_id in sorted_nodes:
            node = self._plan.nodes.get(node_id)
            if not node or node.node_type != NodeType.LEAF:
                continue
            if node.status in (TaskStatus.COMPLETED, TaskStatus.CANCELLED, TaskStatus.FAILED):
                continue
            if self._shutdown_flag:
                break

            # 检查依赖是否全部完成
            if not self._dependencies_met(node):
                continue

            # 模拟执行
            node.status = TaskStatus.RUNNING
            node.started_at = time.time()
            await asyncio.sleep(0)  # yield control, 模拟执行

            # 简单模拟：标记完成
            node.status = TaskStatus.COMPLETED
            node.completed_at = time.time()
            node.result = {
                "status": "simulated_ok",
                "duration_ms": (node.completed_at - node.started_at) * 1000,
            }
            results[node_id] = node.result

        self._plan.updated_at = time.time()
        await self._persist_snapshot()

        return {
            "success": True,
            "executed": len(results),
            "results": results,
        }

    # ----------------------------------------------------------
    # 控制操作
    # ----------------------------------------------------------

    async def pause_plan(self) -> bool:
        """暂停当前计划。"""
        if not self._plan:
            return False
        self._plan.status = "paused"
        self._plan.updated_at = time.time()
        for node in self._plan.nodes.values():
            if node.status == TaskStatus.RUNNING:
                node.status = TaskStatus.SUSPENDED
        await self._persist_snapshot()
        logger.info(f"计划已暂停: {self._plan.plan_id}")
        return True

    async def resume_plan(self) -> bool:
        """恢复暂停的计划。"""
        if not self._plan or self._plan.status != "paused":
            return False
        self._plan.status = "active"
        self._plan.updated_at = time.time()
        for node in self._plan.nodes.values():
            if node.status == TaskStatus.SUSPENDED:
                node.status = TaskStatus.READY
        await self._persist_snapshot()
        logger.info(f"计划已恢复: {self._plan.plan_id}")
        return True

    async def cancel_plan(self) -> bool:
        """取消当前计划。"""
        if not self._plan:
            return False
        self._plan.status = "cancelled"
        self._plan.updated_at = time.time()
        for node in self._plan.nodes.values():
            if node.status in (TaskStatus.PENDING, TaskStatus.READY, TaskStatus.RUNNING):
                node.status = TaskStatus.CANCELLED
        await self._persist_snapshot()
        logger.info(f"计划已取消: {self._plan.plan_id}")
        return True

    # ----------------------------------------------------------
    # 查询
    # ----------------------------------------------------------

    def get_plan_status(self) -> Dict[str, Any]:
        """获取当前计划状态摘要。"""
        if not self._plan:
            return {"status": "no_plan"}

        status_counts: Dict[str, int] = {}
        for node in self._plan.nodes.values():
            name = TASK_STATUS_NAMES.get(node.status, "未知")
            status_counts[name] = status_counts.get(name, 0) + 1

        cycles = detect_cycle(self._plan.nodes)

        return {
            "plan_id": self._plan.plan_id,
            "status": self._plan.status,
            "total_nodes": len(self._plan.nodes),
            "status_counts": status_counts,
            "cycle_detected": len(cycles) > 0,
            "cycle_count": len(cycles),
        }

    def get_task(self, task_id: str) -> Optional[TaskNode]:
        """查询指定任务节点。"""
        if not self._plan:
            return None
        return self._plan.nodes.get(task_id)

    # ----------------------------------------------------------
    # 内部
    # ----------------------------------------------------------

    def _topological_sort(self) -> List[str]:
        """BFS拓扑排序。"""
        if not self._plan:
            return []

        in_degree: Dict[str, int] = {}
        for nid, node in self._plan.nodes.items():
            if nid not in in_degree:
                in_degree[nid] = 0
            for dep_id in node.dependency_ids:
                in_degree[nid] = in_degree.get(nid, 0) + 1

        queue = [nid for nid, deg in in_degree.items() if deg == 0]
        sorted_list = []

        while queue:
            nid = queue.pop(0)
            sorted_list.append(nid)
            node = self._plan.nodes.get(nid)
            if node:
                for child_id in node.children_ids:
                    if child_id in in_degree:
                        in_degree[child_id] -= 1
                        if in_degree[child_id] == 0:
                            queue.append(child_id)

        return sorted_list

    def _dependencies_met(self, node: TaskNode) -> bool:
        """检查节点的所有依赖是否已完成。"""
        for dep_id in node.dependency_ids:
            dep = self._plan.nodes.get(dep_id) if self._plan else None
            if dep and dep.status != TaskStatus.COMPLETED:
                return False
        return True

    async def _persist_snapshot(self) -> None:
        """持久化当前快照到文件。"""
        if not self._plan:
            return
        try:
            PROGRESS_FILE.parent.mkdir(parents=True, exist_ok=True)
            with open(PROGRESS_FILE, "w", encoding="utf-8") as f:
                json.dump(self._plan.to_dict(), f, ensure_ascii=False, indent=2)
        except Exception as e:
            logger.warning(f"快照持久化失败: {e}")

    async def _auto_snapshot_loop(self) -> None:
        """自动快照协程（每5分钟）。"""
        while not self._shutdown_flag:
            try:
                await asyncio.sleep(AUTO_SNAPSHOT_INTERVAL_S)
                if self._plan and self._plan.status == "active":
                    await self._persist_snapshot()
                    logger.debug(f"自动快照保存: {self._plan.plan_id}")
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.warning(f"自动快照异常: {e}")

    # ----------------------------------------------------------
    # 指标
    # ----------------------------------------------------------

    def get_metrics(self) -> ModuleMetrics:
        p99 = 0.0
        if self._latencies:
            sorted_lat = sorted(self._latencies)
            p99 = sorted_lat[int(len(sorted_lat) * 0.99)]
            if len(self._latencies) > 100:
                self._latencies = self._latencies[-100:]

        return ModuleMetrics(
            latency_p99_ms=p99,
            error_rate_1m=0.0,
            queue_depth=0,
            module_state=self._last_metrics.module_state,
            custom_stats={
                "total_plans": self._total_plans,
                "total_tasks_created": self._total_tasks_created,
                "plan_active": 1 if self._plan and self._plan.status == "active" else 0,
            }
        )


# ============================================================
# CognitiveModule 适配器
# ============================================================

class CognitiveTaskPlanner:
    """CognitiveModule 协议适配器，包装 TaskPlanner。"""

    def __init__(self, config: Optional[dict] = None):
        self._planner = TaskPlanner(config or {})

    # CognitiveModule 协议

    def module_id(self) -> str:
        return "task_planner"

    async def initialize(self, config: dict) -> None:
        await self._planner.initialize()

    async def shutdown(self, reason: str = "") -> None:
        await self._planner.shutdown(reason)

    async def on_config_reload(self, new_config: dict) -> bool:
        self._planner._config = new_config
        return True

    async def process(self, payload: Dict[str, Any]) -> CognitiveResult:
        """处理任务规划请求。

        Args:
            payload: 包含 decision_output 和可选的 strategy_output
        """
        try:
            decision_output = payload.get("decision_output", {})
            strategy_output = payload.get("strategy_output")

            plan = await self._planner.create_plan(decision_output, strategy_output)
            status_summary = self._planner.get_plan_status()

            data = CognitiveDataPayload(
                phase=CognitivePhase.PLAN,
                content={
                    "plan_id": plan.plan_id,
                    "total_nodes": len(plan.nodes),
                    "status": plan.status,
                    "status_summary": status_summary.get("status_counts", {}),
                    "cycle_detected": status_summary.get("cycle_detected", False),
                }
            )
            return CognitiveResult(
                phase=CognitivePhase.PLAN,
                success=True,
                confidence=0.8 if not status_summary.get("cycle_detected") else 0.4,
                data=data,
            )
        except Exception as e:
            logger.error(f"任务规划失败: {e}")
            return CognitiveResult(
                phase=CognitivePhase.PLAN,
                success=False,
                confidence=0.0,
                error_code=4004,  # ERR_PLAN_EXECUTION_ERROR
                error_msg=str(e),
            )

    def health(self) -> bool:
        """返回模块健康状态。"""
        return (
            self._planner._initialized
            and not self._planner._shutdown_flag
        )

    def get_metrics(self) -> ModuleMetrics:
        return self._planner.get_metrics()
