#!/usr/bin/env python3
"""
_strategy_selector.py — Phase 3: 策略选择器

10种预定义策略，基于系统状态和决策链输出选择最优策略。
集成到 CognitiveCoordinator (CognitivePhase.STRATEGY)。

Design:
- Strategy enum: 10 predefined operational strategies
- Fast simulation: lightweight heuristic scoring (no LLM)
- Guard mode: first 200 calls log-only
- Implements CognitiveModule protocol
- Consumes DecisionChain output → produces tactical guidance
"""

import enum
import json
import logging
import os
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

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
GUARD_LOG_DIR = CACHE_DIR / "strategy_guard_log"
GUARD_MODE_CALLS = 200
"""守护模式阈值：前200次仅记录不执行策略模拟。"""

SIMULATION_TIME_MS = 100
"""每策略快速模拟耗时预算（毫秒）。"""

TOP_N_STRATEGIES = 3
"""进入快速模拟的策略数量。"""

# ============================================================
# 枚举
# ============================================================

class StrategyID(enum.IntEnum):
    """10种预定义策略。"""
    AUTO = 1               # 自适应（基于系统负载自动调整）
    EXEMPT = 2             # 无限制（所有操作放行）
    DROP_WITH_SUMMARY = 3  # 丢弃+摘要（丢弃低优先项但保留摘要）
    CONSERVATIVE = 4       # 保守优先（稳定第一）
    AGGRESSIVE = 5         # 激进优先（吞吐第一）
    BALANCED = 6           # 均衡模式（稳定/吞吐权重相等）
    SAFE_MODE = 7          # 安全模式（仅最小操作）
    RECOVERY = 8           # 恢复模式（从检查点恢复）
    BATCH_PROCESS = 9      # 批处理模式（积攒后批量执行）
    OPPORTUNISTIC = 10     # 机会主义（低负载时多做事）

STRATEGY_NAMES: Dict[StrategyID, str] = {
    StrategyID.AUTO: "自适应",
    StrategyID.EXEMPT: "无限制",
    StrategyID.DROP_WITH_SUMMARY: "丢弃+摘要",
    StrategyID.CONSERVATIVE: "保守优先",
    StrategyID.AGGRESSIVE: "激进优先",
    StrategyID.BALANCED: "均衡模式",
    StrategyID.SAFE_MODE: "安全模式",
    StrategyID.RECOVERY: "恢复模式",
    StrategyID.BATCH_PROCESS: "批处理",
    StrategyID.OPPORTUNISTIC: "机会主义",
}

# 策略特征向量（用于快速模拟打分）
# 格式: [CPU_affinity, MEM_affinity, throughput_priority, safety_level, batch_size]
# CPU_affinity: 0=低CPU, 1=中CPU, 2=高CPU
# MEM_affinity: 0=低内存, 1=中内存, 2=高内存
# throughput_priority: 0=延迟优先, 1=均衡, 2=吞吐优先
# safety_level: 0=高风险, 1=中风险, 2=低风险(保守)
# batch_size: 0=单条, 1=小批量, 2=大批量
STRATEGY_PROFILES: Dict[StrategyID, List[float]] = {
    StrategyID.AUTO: [1.0, 1.0, 1.0, 1.0, 1.0],
    StrategyID.EXEMPT: [2.0, 2.0, 2.0, 0.0, 0.0],
    StrategyID.DROP_WITH_SUMMARY: [0.0, 0.0, 1.0, 1.0, 1.0],
    StrategyID.CONSERVATIVE: [0.0, 0.0, 0.0, 2.0, 0.0],
    StrategyID.AGGRESSIVE: [2.0, 2.0, 2.0, 0.0, 2.0],
    StrategyID.BALANCED: [1.0, 1.0, 1.0, 1.0, 1.0],
    StrategyID.SAFE_MODE: [0.0, 0.0, 0.0, 2.0, 0.0],
    StrategyID.RECOVERY: [0.0, 2.0, 0.0, 2.0, 0.0],
    StrategyID.BATCH_PROCESS: [1.0, 1.0, 2.0, 1.0, 2.0],
    StrategyID.OPPORTUNISTIC: [2.0, 1.0, 2.0, 1.0, 1.0],
}

# ============================================================
# 数据类
# ============================================================

@dataclass
class StrategyEvaluation:
    """单个策略的评估结果。"""
    strategy_id: StrategyID
    score: float = 0.0
    rationale: str = ""
    simulated_impact: Dict[str, float] = field(default_factory=dict)
    """模拟影响: {'throughput_delta': 0.0, 'stability_impact': 0.0, 'latency_impact': 0.0}"""

@dataclass
class StrategyResult:
    """策略选择结果。"""
    selected: StrategyID
    session_id: str = ""
    evaluations: List[StrategyEvaluation] = field(default_factory=list)
    confidence: float = 0.0
    guard_mode: bool = False
    total_elapsed_ms: float = 0.0

# ============================================================
# 策略选择器
# ============================================================

class StrategySelector:
    """策略选择器引擎。

    10种预定义策略，基于系统状态向量和决策链输出进行快速模拟选择。

    Non-CognitiveModule 版本（供 CognitiveModule 适配器调用）。
    """

    def __init__(self, config: Optional[dict] = None):
        self._config = config or {}
        self._guard_dir = Path(str(GUARD_LOG_DIR))
        self._guard_mode = self._config.get("guard_mode", True)
        self._call_count = 0
        self._total_selections = 0
        self._latencies: List[float] = []
        self._last_metrics = ModuleMetrics(module_state=ModuleState.UNINITIALIZED)
        self._initialized = False
        self._shutdown_flag = False

    # ----------------------------------------------------------
    # 生命周期
    # ----------------------------------------------------------

    async def initialize(self) -> None:
        """初始化策略选择器。"""
        self._guard_dir.mkdir(parents=True, exist_ok=True)
        self._initialized = True
        self._last_metrics.module_state = ModuleState.READY
        logger.info(f"策略选择器初始化完成 (guard_mode={self._guard_mode})")

    async def shutdown(self, reason: str = "") -> None:
        """关闭策略选择器。"""
        self._shutdown_flag = True
        self._last_metrics.module_state = ModuleState.SHUTDOWN
        logger.info(f"策略选择器关闭: {reason}")

    # ----------------------------------------------------------
    # 主入口
    # ----------------------------------------------------------

    async def select_strategy(
        self,
        system_state: Dict[str, Any],
        decision_output: Optional[Dict[str, Any]] = None,
    ) -> StrategyResult:
        """执行策略选择。

        Args:
            system_state: 当前系统状态（CPU/内存/队列深度等）
            decision_output: 决策链输出（可选）

        Returns:
            StrategyResult: 策略选择结果
        """
        start = time.perf_counter()
        session_id = f"str_{uuid.uuid4().hex[:12]}"
        self._call_count += 1
        self._total_selections += 1

        # 守护模式
        if self._guard_mode and self._call_count <= GUARD_MODE_CALLS:
            return await self._run_guard_mode(session_id, system_state, decision_output)

        # 1. 从系统状态提取特征向量
        state_vector = self._extract_state_vector(system_state)

        # 2. 生成候选策略列表
        candidates = self._rank_candidates(state_vector, decision_output)

        # 3. Top-N 策略快速模拟
        evaluations: List[StrategyEvaluation] = []
        for sid in candidates[:TOP_N_STRATEGIES]:
            ev = self._fast_simulate(sid, state_vector, system_state)
            evaluations.append(ev)

        # 4. 选择最优策略
        evaluations.sort(key=lambda e: e.score, reverse=True)
        selected = evaluations[0] if evaluations else StrategyEvaluation(
            strategy_id=StrategyID.AUTO, score=0.5,
            rationale="默认兜底: 自适应策略"
        )

        # 5. 构造结果
        elapsed_ms = (time.perf_counter() - start) * 1000
        self._latencies.append(elapsed_ms)

        return StrategyResult(
            selected=selected.strategy_id,
            session_id=session_id,
            evaluations=evaluations,
            confidence=min(selected.score, 1.0),
            guard_mode=False,
            total_elapsed_ms=elapsed_ms,
        )

    # ----------------------------------------------------------
    # 步骤
    # ----------------------------------------------------------

    def _extract_state_vector(self, state: Dict[str, Any]) -> List[float]:
        """从系统状态提取5维特征向量。

        返回: [cpu_load, mem_load, queue_depth, error_rate, throughput]
        每维归一化到 0.0-2.0
        """
        cpu = min(state.get("cpu_percent", 50.0) / 50.0, 2.0)
        mem = min(state.get("memory_percent", 50.0) / 50.0, 2.0)
        queue = min(state.get("queue_depth", 0) / 25.0, 2.0)
        err = min(state.get("error_rate_1m", 0.0) * 20, 2.0)
        # throughput: 使用接收速率，归一化
        raw_tp = state.get("throughput", 50.0)
        tp = min(raw_tp / 50.0, 2.0) if raw_tp > 0 else 0.5
        return [cpu, mem, queue, err, tp]

    def _rank_candidates(
        self, state_vector: List[float],
        decision_output: Optional[Dict[str, Any]]
    ) -> List[StrategyID]:
        """基于状态向量和决策输出，对全部10策略排序。

        使用余弦相似度 + 决策影响加权。
        返回按预估得分降序排列的策略ID列表。
        """
        scores: List[Tuple[float, StrategyID]] = []

        for sid, profile in STRATEGY_PROFILES.items():
            # 余弦相似度
            dot = sum(a * b for a, b in zip(profile, state_vector))
            norm_p = sum(p * p for p in profile) ** 0.5 or 1.0
            norm_s = sum(s * s for s in state_vector) ** 0.5 or 1.0
            similarity = dot / (norm_p * norm_s)

            # 决策影响加权
            decision_bonus = 0.0
            if decision_output:
                decision_conf = decision_output.get("confidence", 0.5)
                # 决策选择保守 → 增加SAFE/CONSERVATIVE权重
                if decision_conf < 0.4 and sid in (
                    StrategyID.SAFE_MODE, StrategyID.CONSERVATIVE
                ):
                    decision_bonus = 0.15
                # 决策高置信度 → 增加AGGRESSIVE权重
                elif decision_conf > 0.7 and sid in (
                    StrategyID.AGGRESSIVE, StrategyID.OPPORTUNISTIC
                ):
                    decision_bonus = 0.15

            score = similarity * 0.7 + decision_bonus
            scores.append((score, sid))

        scores.sort(key=lambda x: x[0], reverse=True)
        return [sid for _, sid in scores]

    def _fast_simulate(
        self, sid: StrategyID, state_vector: List[float],
        system_state: Dict[str, Any]
    ) -> StrategyEvaluation:
        """对单个策略执行快速模拟评估（~100ms启发式打分）。"""
        profile = STRATEGY_PROFILES.get(sid, STRATEGY_PROFILES[StrategyID.AUTO])
        cpu, mem, queue, err, tp = state_vector

        # 计算匹配度
        match = 1.0 - sum(abs(p - s) for p, s in zip(profile, state_vector)) / 10.0
        match = max(0.0, min(1.0, match))

        # 模拟影响
        throughput_delta = (profile[2] - 1.0) * 0.3  # throughput priority
        stability_impact = (profile[3] - 1.0) * -0.2  # safety: 高=负影响(-0.2 to +0.2)
        latency_impact = (1.0 - profile[0]) * 0.1  # CPU affinity inverse

        # 系统负载修正
        if cpu > 1.5 and profile[0] < 0.5:
            match *= 0.7  # 高CPU时低CPU策略更优
        if err > 1.0 and profile[3] < 1.0:
            match *= 0.6  # 高错误率时安全策略更优

        # 决策链影响修正
        decision_conf = system_state.get("decision_confidence", 0.5)
        if sid == StrategyID.AUTO:
            match = match * 0.5 + 0.5  # AUTO 总是有基础分
        if sid == StrategyID.CONSERVATIVE and decision_conf < 0.4:
            match += 0.1  # 低置信度时保守优先

        score = match

        rationale_map = {
            StrategyID.AUTO: "自适应均衡",
            StrategyID.EXEMPT: "低负载无限制",
            StrategyID.DROP_WITH_SUMMARY: "高负载丢弃+摘要",
            StrategyID.CONSERVATIVE: "稳定优先",
            StrategyID.AGGRESSIVE: "吞吐优先",
            StrategyID.BALANCED: "均衡负载",
            StrategyID.SAFE_MODE: "安全保守",
            StrategyID.RECOVERY: "错误恢复",
            StrategyID.BATCH_PROCESS: "批量处理",
            StrategyID.OPPORTUNISTIC: "低负载机会主义",
        }

        return StrategyEvaluation(
            strategy_id=sid,
            score=round(score, 3),
            rationale=rationale_map.get(sid, "未知"),
            simulated_impact={
                "throughput_delta": round(throughput_delta, 3),
                "stability_impact": round(stability_impact, 3),
                "latency_impact": round(latency_impact, 3),
            },
        )

    async def _run_guard_mode(
        self, session_id: str, system_state: Dict[str, Any],
        decision_output: Optional[Dict[str, Any]]
    ) -> StrategyResult:
        """守护模式：记录日志但不执行策略选择。"""
        log_entry = {
            "session_id": session_id,
            "call": self._call_count,
            "cpu": system_state.get("cpu_percent"),
            "mem": system_state.get("memory_percent"),
            "queue": system_state.get("queue_depth"),
            "timestamp": time.time(),
            "guard_mode": True,
        }
        log_file = self._guard_dir / f"guard_{self._call_count:04d}_{session_id}.json"
        try:
            with open(log_file, "w", encoding="utf-8") as f:
                json.dump(log_entry, f, ensure_ascii=False, indent=2)
        except Exception as e:
            logger.warning(f"守护日志写入失败: {e}")

        remaining = GUARD_MODE_CALLS - self._call_count
        if remaining > 0 and remaining % 50 == 0:
            logger.info(f"守护模式(策略): 剩余 {remaining} 次调用")

        return StrategyResult(
            selected=StrategyID.AUTO,
            session_id=session_id,
            guard_mode=True,
        )

    # ----------------------------------------------------------
    # 工具
    # ----------------------------------------------------------

    def get_metrics(self) -> ModuleMetrics:
        """获取当前指标。"""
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
                "total_selections": self._total_selections,
                "guard_calls_remaining": max(0, GUARD_MODE_CALLS - self._call_count),
            }
        )


# ============================================================
# CognitiveModule 适配器
# ============================================================

class CognitiveStrategySelector:
    """CognitiveModule 协议适配器，包装 StrategySelector。"""

    def __init__(self, config: Optional[dict] = None):
        self._selector = StrategySelector(config or {})

    # CognitiveModule 协议

    def module_id(self) -> str:
        return "strategy_selector"

    def phase(self) -> CognitivePhase:
        return CognitivePhase.STRATEGY

    async def initialize(self, config: dict) -> None:
        await self._selector.initialize()

    async def shutdown(self, reason: str = "") -> None:
        await self._selector.shutdown(reason)

    async def on_config_reload(self, new_config: dict) -> bool:
        self._selector._config = new_config
        return True

    async def process(self, payload: Dict[str, Any]) -> CognitiveResult:
        """处理策略选择请求。

        Args:
            payload: 包含 system_state 和可选的 decision_output
        """
        try:
            system_state = payload.get("system_state", {})
            decision_output = payload.get("decision_output")

            result = await self._selector.select_strategy(system_state, decision_output)

            data = CognitiveDataPayload(
                phase=CognitivePhase.STRATEGY,
                content={
                    "selected_strategy": result.selected,
                    "strategy_name": STRATEGY_NAMES.get(result.selected, ""),
                    "confidence": result.confidence,
                    "evaluations": [
                        {"id": e.strategy_id, "score": e.score, "rationale": e.rationale}
                        for e in result.evaluations
                    ],
                    "simulated_impacts": [
                        e.simulated_impact for e in result.evaluations
                    ] if result.evaluations else [],
                }
            )
            return CognitiveResult(
                phase=CognitivePhase.STRATEGY,
                success=True,
                confidence=result.confidence,
                data=data,
            )
        except Exception as e:
            logger.error(f"策略选择失败: {e}")
            return CognitiveResult(
                phase=CognitivePhase.STRATEGY,
                success=False,
                confidence=0.0,
                error_code=3004,  # ERR_STRAT_EXECUTION_ERROR
                error_msg=str(e),
            )

    def health(self) -> bool:
        """返回模块健康状态。"""
        return (
            self._selector._initialized
            and not self._selector._shutdown_flag
        )

    def get_metrics(self) -> ModuleMetrics:
        return self._selector.get_metrics()
