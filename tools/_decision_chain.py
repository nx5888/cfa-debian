#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
_decision_chain.py — CFA 决策推理链（6步链 + 3次回溯保护）

Phase 2 deliverable. Depends on _cognitive_interfaces.py, _qwen_harness.py.

架构:
  Step 1: Problem   → 明确当前待决策问题
  Step 2: Context   → 从 Memory Cortex 拉取相关情境
  Step 3: Options   → LLM 生成 3-5 个候选方案（含置信度）
  Step 4: Evaluation→ 每方案多维度评分
  Step 5: Decision  → 选择最优方案
  Step 6: Action    → 生成可执行行动计划 + 写入胶囊

回溯保护:
  - 最大 3 次回溯
  - 回溯时上一步输出标记 is_hypothesis=True
  - 每次回溯 confidence_cap -= 0.1
  - 全局 wall-clock timeout: 10s

守护模式:
  - 前 200 次调用只记录不执行
  - 期间输出写入 _cache/decision_guard_log/

集成:
  - CognitiveModule Protocol (CognitivePhase.DECISION)
  - MemoryCortex search() 用于 Step 2
  - _qwen_harness._call_qwen() 用于 Step 3/4/5
"""

import asyncio
import json
import logging
import os
import time
import uuid
from dataclasses import dataclass, field
from enum import IntEnum, auto
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import sys
_BASE_DIR = Path(__file__).resolve().parent
if str(_BASE_DIR) not in sys.path:
    sys.path.insert(0, str(_BASE_DIR))

from _cognitive_interfaces import (
    CognitiveModule, CognitivePhase, CognitiveResult,
    CognitiveDataPayload, ModuleMetrics, ModuleState,
    COGNITIVE_API_VERSION, error_message,
    ERR_DEC_TIMEOUT, ERR_DEC_BACKTRACK_LIMIT,
    ERR_DEC_LOW_CONFIDENCE, ERR_DEC_LLM_PARSE,
    ERR_DEC_WALL_CLOCK
)

logger = logging.getLogger(__name__)

# ============================================================
# 常量
# ============================================================

MAX_BACKTRACKS = 3
"""最大回溯次数。"""

BACKTRACK_CONFIDENCE_DECAY = 0.1
"""每次回溯的置信度上限衰减。"""

WALL_CLOCK_TIMEOUT_S = 10.0
"""全局 wall-clock 超时（秒）。"""

CONFIDENCE_THRESHOLD = 0.5
"""回溯触发置信度阈值。低于此值触发回溯。"""

GUARD_MODE_CALLS = 200
"""守护模式调用次数。前 200 次只记录不执行。"""

GUARD_LOG_DIR = _BASE_DIR.parent / "_cache" / "decision_guard_log"
"""守护模式日志目录。"""

OPTIONS_COUNT_MIN = 3
"""最小生成方案数。"""

OPTIONS_COUNT_MAX = 5
"""最大生成方案数。"""


# ============================================================
# 枚举
# ============================================================

class DecisionStep(IntEnum):
    """决策推理步骤枚举。"""
    PROBLEM = 1
    CONTEXT = 2
    OPTIONS = 3
    EVALUATION = 4
    DECISION = 5
    ACTION = 6


STEP_NAMES = {
    DecisionStep.PROBLEM: "问题定义",
    DecisionStep.CONTEXT: "情境收集",
    DecisionStep.OPTIONS: "方案生成",
    DecisionStep.EVALUATION: "方案评估",
    DecisionStep.DECISION: "决策选择",
    DecisionStep.ACTION: "行动计划",
}

# Phase 对应的 cognitive phase 映射
STEP_TO_PHASE = {
    DecisionStep.PROBLEM: CognitivePhase.DECISION,
    DecisionStep.CONTEXT: CognitivePhase.MEMORY,
    DecisionStep.OPTIONS: CognitivePhase.DECISION,
    DecisionStep.EVALUATION: CognitivePhase.DECISION,
    DecisionStep.DECISION: CognitivePhase.DECISION,
    DecisionStep.ACTION: CognitivePhase.STRATEGY,
}


# ============================================================
# 数据类
# ============================================================

@dataclass
class StepResult:
    """单步推理结果。"""
    step: DecisionStep
    output: Dict[str, Any] = field(default_factory=dict)
    confidence: float = 0.0
    is_hypothesis: bool = False
    elapsed_ms: float = 0.0
    llm_calls: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "step": self.step.value,
            "step_name": STEP_NAMES.get(self.step, f"Step_{self.step.value}"),
            "output": self.output,
            "confidence": self.confidence,
            "is_hypothesis": self.is_hypothesis,
            "elapsed_ms": round(self.elapsed_ms, 1),
            "llm_calls": self.llm_calls,
        }


@dataclass
class ChainResult:
    """完整推理链结果。"""
    session_id: str = ""
    steps: List[StepResult] = field(default_factory=list)
    final_decision: Optional[Dict[str, Any]] = None
    backtrack_count: int = 0
    total_elapsed_ms: float = 0.0
    total_llm_calls: int = 0
    guard_mode: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "session_id": self.session_id,
            "steps": [s.to_dict() for s in self.steps],
            "final_decision": self.final_decision,
            "backtrack_count": self.backtrack_count,
            "total_elapsed_ms": round(self.total_elapsed_ms, 1),
            "total_llm_calls": self.total_llm_calls,
            "guard_mode": self.guard_mode,
        }


# ============================================================
# 决策链实现
# ============================================================

class DecisionChain:
    """决策推理链引擎。

    非 CognitiveModule 接口版本（供 CognitiveModule 适配器调用）。
    """

    def __init__(self, memory_cortex=None, config: Optional[dict] = None):
        self._memory_cortex = memory_cortex  # 可选 MemoryCortex 引用
        self._config = config or {}
        self._call_count = 0  # 守护模式计数
        self._initialized = False
        self._shutdown_flag = False

        # 统计
        self._total_chains = 0
        self._total_backtracks = 0
        self._total_llm_calls = 0
        self._latencies: List[float] = []
        self._last_metrics = ModuleMetrics(module_state=ModuleState.UNINITIALIZED)
        
        # P1-P7: code_review skip 计数（绑至本实例，每次 run_chain 重置）
        self._skip_count = 0
        self._total_skips = 0
        self._max_skip_per_session = 10

        # 守护模式日志目录
        self._guard_dir = Path(str(GUARD_LOG_DIR))
        self._guard_mode = self._config.get("guard_mode", True)
        # LLM 可用性探测——缓存避免重复超时
        self._llm_available = self._config.get("llm_available", None)
        # 专用单线程执行器（避免 run_in_executor(None) 的线程累积）
        self._llm_executor = None

    # ----------------------------------------------------------
    # 生命周期
    # ----------------------------------------------------------

    async def initialize(self) -> None:
        """初始化决策链。"""
        self._guard_dir.mkdir(parents=True, exist_ok=True)
        
        # LLM 可用性探测——单次快速检查，避免后续多次超时
        if self._llm_available is None:
            self._llm_available = await self._probe_llm()
            if self._llm_available:
                logger.info("LLM 可用 (Qwen3.7-Max)")
            else:
                logger.info("LLM 不可用——决策链将使用 fallback 方案")
        
        self._initialized = True
        self._last_metrics.module_state = ModuleState.READY
        logger.info(f"决策链初始化完成 (guard_mode={self._guard_mode}, llm={self._llm_available})")

    async def shutdown(self, reason: str = "") -> None:
        self._shutdown_flag = True
        self._last_metrics.module_state = ModuleState.SHUTDOWN
        # 清理 LLM 线程池
        if self._llm_executor is not None:
            self._llm_executor.shutdown(wait=False)
            self._llm_executor = None
        logger.info(f"决策链关闭: {reason}")

    # ----------------------------------------------------------
    # 主推理入口
    # ----------------------------------------------------------

    async def run_chain(self, problem: str, state: Optional[dict] = None) -> ChainResult:
        """执行一次完整的 6 步推理链。

        Args:
            problem: 待决策的问题描述
            state: 可选的系统状态（用于 Memory Cortex 查询）

        Returns:
            ChainResult: 推理链结果
        """
        start = time.perf_counter()
        session_id = f"dec_{uuid.uuid4().hex[:12]}"
        self._call_count += 1
        self._total_chains += 1
        # P1-P7: 每次新链重置 skip_count（绑至本实例）
        self._skip_count = 0

        # 守护模式
        if self._guard_mode and self._call_count <= GUARD_MODE_CALLS:
            return await self._run_guard_mode(session_id, problem, state)

        result = ChainResult(session_id=session_id, guard_mode=False)
        confidence_cap = 1.0
        current_step = DecisionStep.PROBLEM
        backtracks = 0

        while current_step is not None and current_step.value <= DecisionStep.ACTION.value:
            # Wall-clock 超时检查
            elapsed = (time.perf_counter() - start)
            if elapsed > WALL_CLOCK_TIMEOUT_S:
                logger.warning(f"推理链壁钟超时 ({elapsed:.1f}s > {WALL_CLOCK_TIMEOUT_S}s)")
                result.steps.append(StepResult(
                    step=current_step,
                    output={"error": "wall_clock_timeout"},
                    confidence=0.0,
                    elapsed_ms=elapsed * 1000
                ))
                break

            # 执行当前步骤
            step_result = await self._execute_step(
                current_step, problem, state, result.steps, confidence_cap
            )
            result.steps.append(step_result)
            result.total_llm_calls += step_result.llm_calls
            self._total_llm_calls += step_result.llm_calls

            # 检查置信度是否需要回溯
            if (step_result.confidence < CONFIDENCE_THRESHOLD
                    and backtracks < MAX_BACKTRACKS
                    and current_step > DecisionStep.PROBLEM):
                backtracks += 1
                self._total_backtracks += 1
                confidence_cap -= BACKTRACK_CONFIDENCE_DECAY
                # 标记上一步为 hypothesis
                if result.steps:
                    result.steps[-1].is_hypothesis = True
                # 回溯到上一步
                current_step = DecisionStep(max(1, current_step.value - 1))
                logger.info(f"触发回溯 #{backtracks}: 回退到 "
                           f"{STEP_NAMES[current_step]} (cap={confidence_cap:.1f})")
                continue

            # 前进到下一步（不超过最大值）
            next_val = current_step.value + 1
            if next_val > DecisionStep.ACTION.value:
                break
            current_step = DecisionStep(next_val)

        # 完成 - 提取最终决策
        result.backtrack_count = backtracks
        result.total_elapsed_ms = (time.perf_counter() - start) * 1000
        self._latencies.append(result.total_elapsed_ms)

        # 从 ACTION 或 DECISION 步骤提取最终决策
        for step_result in reversed(result.steps):
            if step_result.step == DecisionStep.ACTION and step_result.confidence >= CONFIDENCE_THRESHOLD:
                result.final_decision = step_result.output
                break
            elif step_result.step == DecisionStep.DECISION:
                result.final_decision = step_result.output
                break

        logger.info(f"推理链完成: {session_id} "
                    f"backtracks={backtracks} "
                    f"llm_calls={result.total_llm_calls} "
                    f"elapsed={result.total_elapsed_ms:.0f}ms")

        return result

    async def _run_guard_mode(self, session_id: str, problem: str,
                              state: Optional[dict]) -> ChainResult:
        """守护模式：记录日志但不执行推理。"""
        log_entry = {
            "session_id": session_id,
            "call": self._call_count,
            "problem": problem,
            "state_keys": list(state.keys()) if state else [],
            "timestamp": time.time(),
            "guard_mode": True
        }

        log_file = self._guard_dir / f"guard_{self._call_count:04d}_{session_id}.json"
        try:
            with open(log_file, "w", encoding="utf-8") as f:
                json.dump(log_entry, f, ensure_ascii=False, indent=2)
        except Exception as e:
            logger.warning(f"守护日志写入失败: {e}")

        remaining = GUARD_MODE_CALLS - self._call_count
        if remaining > 0 and remaining % 50 == 0:
            logger.info(f"守护模式: 剩余 {remaining} 次调用")

        return ChainResult(
            session_id=session_id,
            guard_mode=True,
            total_elapsed_ms=0.0
        )

    # ----------------------------------------------------------
    # 步骤执行
    # ----------------------------------------------------------

    async def _execute_step(
        self,
        step: DecisionStep,
        problem: str,
        state: Optional[dict],
        previous_steps: List[StepResult],
        confidence_cap: float,
    ) -> StepResult:
        """执行单个推理步骤。"""
        step_start = time.perf_counter()

        # P1-P7: EVALUATION 入口 — 检查前置 code_review 记录
        if step == DecisionStep.EVALUATION and self._total_skips < self._max_skip_per_session:
            try:
                import sys as _sys
                if str(_BASE_DIR) not in _sys.path:
                    _sys.path.insert(0, str(_BASE_DIR))
                from _write_intent import query_records
                reviews = query_records("code_review", limit=5)
                if not reviews:
                    self._skip_count += 1
                    self._total_skips += 1
                    logger.info(
                        "EVALUATION skipped (no code_review): skip=%d/%d, total=%d/%d",
                        self._skip_count, 3, self._total_skips, self._max_skip_per_session
                    )
                    if self._skip_count < 3:
                        output = {
                            "evaluations": [],
                            "summary": "已跳过评估（缺少前置 code_review 审查记录，skip=%d/3）" % self._skip_count,
                            "_skipped": True
                        }
                        conf = 0.0
                        elapsed_ms = (time.perf_counter() - step_start) * 1000
                        return StepResult(
                            step=step, output=output, confidence=0.0,
                            elapsed_ms=elapsed_ms, llm_calls=0
                        )
                    else:
                        # skip≥3: 强制放行，低置信度
                        logger.warning(
                            "EVALUATION force-execute: skip=%d ≥3, confidence capped at 0.3",
                            self._skip_count
                        )
            except Exception as e:
                logger.warning("code_review check failed (proceeding anyway): %s", e)
        
        if step == DecisionStep.PROBLEM:
            output, conf = await self._step_problem(problem, state)
        elif step == DecisionStep.CONTEXT:
            output, conf = await self._step_context(problem, previous_steps)
        elif step == DecisionStep.OPTIONS:
            output, conf = await self._step_options(problem, previous_steps)
        elif step == DecisionStep.EVALUATION:
            output, conf = await self._step_evaluation(previous_steps)
        elif step == DecisionStep.DECISION:
            output, conf = await self._step_decision(previous_steps, confidence_cap)
        elif step == DecisionStep.ACTION:
            output, conf = await self._step_action(previous_steps, confidence_cap)
        else:
            output, conf = {"error": f"unknown step {step}"}, 0.0

        # P1-P7: skip ≥3 时锁定置信度上限 0.3
        if step == DecisionStep.EVALUATION and self._skip_count >= 3:
            conf = min(conf, 0.3)

        elapsed_ms = (time.perf_counter() - step_start) * 1000

        return StepResult(
            step=step,
            output=output,
            confidence=min(conf, confidence_cap),
            elapsed_ms=elapsed_ms,
            llm_calls=output.get("_llm_calls", 0)
        )

    # ----------------------------------------------------------
    # 各步骤实现
    # ----------------------------------------------------------

    async def _step_problem(self, problem: str, state: Optional[dict]) -> Tuple[Dict, float]:
        """Step 1: 明确定义待决策问题。"""
        return {
            "problem_statement": problem,
            "problem_type": self._detect_problem_type(problem),
            "urgency": "normal",
            "scope": "local",
        }, 0.9

    def _detect_problem_type(self, problem: str) -> str:
        """简单检测问题类型。"""
        p = problem.lower()
        if any(w in p for w in ["信号", "trade", "交易", "买入", "卖出"]):
            return "trading_signal"
        if any(w in p for w in ["安全", "入侵", "攻击", "异常"]):
            return "security"
        if any(w in p for w in ["配置", "config", "参数"]):
            return "configuration"
        return "general"

    async def _step_context(
        self, problem: str, previous_steps: List[StepResult]
    ) -> Tuple[Dict, float]:
        """Step 2: 从 Memory Cortex 收集相关情境。"""
        context = {
            "problem": problem,
            "memory_entries": [],
            "source_count": 0,
        }

        # 使用 Memory Cortex 检索
        if self._memory_cortex and hasattr(self._memory_cortex, 'search'):
            try:
                from _cognitive_interfaces import MemoryQuery
                query = MemoryQuery(query_text=problem, top_k=5)
                entries = await self._memory_cortex.search(query)
                if entries:
                    context["memory_entries"] = [
                        {"id": e.memory_id, "content": e.content[:200],
                         "importance": e.importance, "source": e.source}
                        for e in entries
                    ]
                    context["source_count"] = len(entries)
            except Exception as e:
                logger.debug(f"Memory context retrieval failed: {e}")

        confidence = 0.7 if context["source_count"] > 0 else 0.5
        return context, confidence

    async def _step_options(
        self, problem: str, previous_steps: List[StepResult]
    ) -> Tuple[Dict, float]:
        """Step 3: 使用 LLM 生成 3-5 个候选方案。"""
        context_text = ""
        for ps in previous_steps:
            if ps.step == DecisionStep.CONTEXT:
                context_text = json.dumps(ps.output, ensure_ascii=False)

        system_prompt = (
            "你是CFA交易决策AI。请基于当前问题，生成3-5个具体可操作的候选方案。"
            "每个方案必须包含：方案名称、详细描述、预期效果、风险提示。"
            "以JSON格式输出，格式: {\"options\": [{\"name\": \"...\", "
            "\"description\": \"...\", \"expected_effect\": \"...\", "
            "\"risks\": \"...\", \"initial_confidence\": 0.0-1.0}]}"
        )

        llm_result, llm_calls = await self._call_llm(system_prompt, problem, context_text)

        # 预置 fallback 方案（当 LLM 不可用或解析失败时使用）
        fallback_options = [
            {"name": "方案A: 标准处理", "description": "按默认流程处理",
             "expected_effect": "可预期", "risks": "低", "initial_confidence": 0.6},
            {"name": "方案B: 谨慎处理", "description": "增加额外验证步骤",
             "expected_effect": "更安全", "risks": "耗时更长", "initial_confidence": 0.7},
        ]

        options = {"options": [], "_llm_calls": llm_calls}
        confidence = 0.5

        if llm_result:
            try:
                parsed = self._parse_json_from_llm(llm_result)
                if parsed and "options" in parsed:
                    options["options"] = parsed["options"][:OPTIONS_COUNT_MAX]
                    confs = [o.get("initial_confidence", 0.5) for o in options["options"]]
                    confidence = sum(confs) / len(confs) if confs else 0.5
                else:
                    options["options"] = fallback_options
                    confidence = 0.55
            except Exception as e:
                logger.warning(f"LLM 解析失败 (options): {e}")
                options["options"] = fallback_options
                confidence = 0.55
        else:
            # LLM 不可用时使用 fallback
            options["options"] = fallback_options
            confidence = 0.55

        return options, confidence

    async def _step_evaluation(
        self, previous_steps: List[StepResult]
    ) -> Tuple[Dict, float]:
        """Step 4: 多维度评估各候选方案。"""
        options = []
        for ps in previous_steps:
            if ps.step == DecisionStep.OPTIONS:
                options = ps.output.get("options", [])

        if not options:
            return {"evaluations": [], "summary": "无方案可评估"}, 0.0

        system_prompt = (
            "你是一位严谨的方案评估专家。请从以下维度评估每个候选方案："
            "可行性(0-1)、风险等级(0-1, 越低越好)、资源消耗(0-1, 越低越好)、"
            "预期收益(0-1)。输出JSON格式: {\"evaluations\": [...]}"
        )

        options_text = json.dumps([{"name": o.get("name"), "description": o.get("description")}
                                   for o in options], ensure_ascii=False)

        llm_result, llm_calls = await self._call_llm(
            system_prompt,
            "评估以下候选方案",
            options_text
        )

        # 预置 fallback 评分（当 LLM 不可用或解析失败时使用）
        fallback_evaluations = [
            {"name": o.get("name"), "feasibility": 0.6,
             "risk": 0.3, "resource_cost": 0.4, "expected_gain": 0.6}
            for o in options
        ]

        evaluations = {"evaluations": [], "summary": "", "_llm_calls": llm_calls}
        confidence = 0.5

        if llm_result:
            try:
                parsed = self._parse_json_from_llm(llm_result)
                if parsed and "evaluations" in parsed:
                    evaluations["evaluations"] = parsed["evaluations"]
                    scores = [
                        e.get("feasibility", 0.5) - e.get("risk", 0.3)
                        for e in evaluations["evaluations"]
                    ]
                    confidence = sum(scores) / len(scores) if scores else 0.5
                    confidence = max(0.0, min(1.0, confidence))
                else:
                    evaluations["evaluations"] = fallback_evaluations
                    confidence = 0.5
            except Exception as e:
                logger.warning(f"LLM 解析失败 (evaluation): {e}")
                evaluations["evaluations"] = fallback_evaluations
                confidence = 0.5
        else:
            # LLM 不可用时使用 fallback
            evaluations["evaluations"] = fallback_evaluations
            confidence = 0.5

        return evaluations, confidence

    async def _step_decision(
        self, previous_steps: List[StepResult], confidence_cap: float
    ) -> Tuple[Dict, float]:
        """Step 5: 选择最优方案。"""
        evaluations = []
        options = []
        for ps in previous_steps:
            if ps.step == DecisionStep.EVALUATION:
                evaluations = ps.output.get("evaluations", [])
            if ps.step == DecisionStep.OPTIONS:
                options = ps.output.get("options", [])

        decision = {
            "selected": None,
            "reason": "",
            "confidence": 0.0,
            "alternatives": [],
            "_llm_calls": 0,
        }

        if not evaluations:
            return decision, 0.0

        system_prompt = (
            "基于评估结果，选择最优方案，说明决策理由。"
            "输出JSON格式: {\"selected\": \"方案名\", \"reason\": \"...\", "
            "\"confidence\": 0.0-1.0, \"alternatives\": [\"备选1\", \"备选2\"]}"
        )

        eval_text = json.dumps(evaluations, ensure_ascii=False)
        llm_result, llm_calls = await self._call_llm(system_prompt, "请做出最终决策", eval_text)
        decision["_llm_calls"] = llm_calls

        if llm_result:
            try:
                parsed = self._parse_json_from_llm(llm_result)
                if parsed:
                    decision["selected"] = parsed.get("selected")
                    decision["reason"] = parsed.get("reason", "")
                    decision["confidence"] = parsed.get("confidence", 0.5)
                    decision["alternatives"] = parsed.get("alternatives", [])
                else:
                    # 解析异常：使用 fallback
                    if options:
                        decision["selected"] = options[0].get("name", "方案A")
                        decision["reason"] = "默认方案（LLM 返回异常）"
                        decision["confidence"] = 0.4
            except Exception as e:
                logger.warning(f"LLM 解析失败 (decision): {e}")
                if options:
                    decision["selected"] = options[0].get("name", "方案A")
                    decision["reason"] = "默认方案（LLM 不可用）"
                    decision["confidence"] = 0.4
        else:
            # LLM 不可用时 fallback
            if options:
                decision["selected"] = options[0].get("name", "方案A")
                decision["reason"] = "默认方案（LLM 不可用）"
                decision["confidence"] = 0.4

        conf = min(decision.get("confidence", 0.0), confidence_cap)
        return decision, conf

    async def _step_action(
        self, previous_steps: List[StepResult], confidence_cap: float
    ) -> Tuple[Dict, float]:
        """Step 6: 生成可执行行动计划。"""
        decision = None
        options = []
        for ps in previous_steps:
            if ps.step == DecisionStep.DECISION:
                decision = ps.output
            if ps.step == DecisionStep.OPTIONS:
                options = ps.output.get("options", [])

        action_plan = {
            "plan": [],
            "winner": "",
            "estimated_steps": 0,
            "_llm_calls": 0,
        }

        if not decision or not decision.get("selected"):
            return action_plan, 0.0

        system_prompt = (
            "将选定的决策方案分解为可执行的具体步骤。"
            "每个步骤包含：步骤名称、执行顺序、预计耗时、前置条件。"
            "输出JSON格式: {\"steps\": [{\"name\": \"...\", \"order\": 1, "
            "\"estimated_time\": \"...\", \"prerequisites\": []}]}"
        )

        decision_text = json.dumps(decision, ensure_ascii=False)
        llm_result, llm_calls = await self._call_llm(
            system_prompt, f"生成 '{decision.get('selected')}' 的执行计划", decision_text
        )
        action_plan["_llm_calls"] = llm_calls

        if llm_result:
            try:
                parsed = self._parse_json_from_llm(llm_result)
                if parsed and "steps" in parsed:
                    action_plan["plan"] = parsed["steps"]
                    action_plan["estimated_steps"] = len(parsed["steps"])
                else:
                    action_plan["plan"] = [
                        {"name": "执行决策", "order": 1, "estimated_time": "待评估",
                         "prerequisites": []}
                    ]
                    action_plan["estimated_steps"] = 1
            except Exception as e:
                logger.warning(f"LLM 解析失败 (action): {e}")
                action_plan["plan"] = [
                    {"name": "执行决策", "order": 1, "estimated_time": "待评估",
                     "prerequisites": []}
                ]
                action_plan["estimated_steps"] = 1
        else:
            # LLM 不可用时 fallback
            action_plan["plan"] = [
                {"name": "执行决策", "order": 1, "estimated_time": "待评估",
                 "prerequisites": []}
            ]
            action_plan["estimated_steps"] = 1

        action_plan["winner"] = decision.get("selected", "")
        conf = min(decision.get("confidence", 0.0), confidence_cap)
        return action_plan, conf

    # ----------------------------------------------------------
    # LLM 调用
    # ----------------------------------------------------------

    async def _call_llm(self, system_prompt: str, user_prompt: str,
                        context: str = "") -> Tuple[Optional[str], int]:
        """调用 LLM 并返回结果。

        使用 _qwen_harness._call_qwen()，支持多主机 fallback。
        如果 LLM 不可用，返回 (None, 0)。
        5 秒超时保护——防止 LLM 不可用时阻塞推理链。

        Returns:
            Tuple[Optional[str], int]: (LLM 输出文本, 调用次数)
        """
        # LLM 可用性检查 —— 不可用时直接跳过（避免每次 4s 超时）
        if self._llm_available is False:
            return None, 0
        
        LLM_TIMEOUT = 8.0  # 单次 LLM 调用超时（与 API 典型响应时间 3-6s 匹配）
        try:
            messages = [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": f"{user_prompt}\n\n{context}" if context else user_prompt}
            ]

            # 在专用单线程执行器中执行同步 _call_qwen（带超时）
            if self._llm_executor is None:
                from concurrent.futures import ThreadPoolExecutor
                self._llm_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="llm")
            loop = asyncio.get_event_loop()
            ok, text = await asyncio.wait_for(
                loop.run_in_executor(self._llm_executor, lambda: self._sync_call_qwen(messages)),
                timeout=LLM_TIMEOUT
            )

            if ok:
                return text, 1
            else:
                logger.warning(f"LLM 调用返回失败: {text}")
                return None, 0

        except asyncio.TimeoutError:
            logger.debug(f"LLM 调用超时 ({LLM_TIMEOUT}s) — 标记不可用")
            self._llm_available = False
            return None, 0
        except Exception as e:
            logger.debug(f"LLM 调用异常: {e}")
            return None, 0

    async def _probe_llm(self) -> bool:
        """探测 LLM 是否可用。返回 True 表示可用。"""
        try:
            from urllib.request import Request, urlopen
            from urllib.error import URLError
            from _qapi_config import DEFAULT_HOST, DEFAULT_PORT, DEFAULT_KEY
            
            url = f"http://{DEFAULT_HOST}:{DEFAULT_PORT}/v1/chat/completions"
            body = json.dumps({
                "model": "Qwen3.7-Max",
                "messages": [{"role": "user", "content": "OK"}],
                "max_tokens": 5,
            }).encode("utf-8")
            req = Request(url, data=body, headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {DEFAULT_KEY}",
            })
            if self._llm_executor is None:
                from concurrent.futures import ThreadPoolExecutor
                self._llm_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="llm")
            loop = asyncio.get_event_loop()
            await asyncio.wait_for(
                loop.run_in_executor(self._llm_executor, lambda: urlopen(req, timeout=3)),
                timeout=6.0
            )
            return True
        except Exception:
            return False

    def _sync_call_qwen(self, messages: List[dict]) -> Tuple[bool, str]:
        """同步调用 Qwen API（用于 run_in_executor）。
        
        使用短超时 (3s) 确保 LLM 不可用时快速 fallback。
        直接调用 API（不经过 _qwen_harness 的 fallback 链，避免多层超时累积）。
        """
        timeout = self._config.get("llm_timeout", 8)
        try:
            from urllib.request import Request, urlopen
            from urllib.error import URLError
            from _qapi_config import DEFAULT_HOST, DEFAULT_PORT, DEFAULT_KEY
            
            host = DEFAULT_HOST
            port = DEFAULT_PORT
            key = DEFAULT_KEY
            model = "Qwen3.7-Max"
            
            url = f"http://{host}:{port}/v1/chat/completions"
            body = json.dumps({
                "model": model,
                "messages": messages,
                "max_tokens": 512,
                "temperature": 0.3,
            }, ensure_ascii=False).encode("utf-8")
            
            req = Request(url, data=body, headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {key}",
            })
            
            resp = urlopen(req, timeout=timeout)
            result = json.loads(resp.read())
            text = result["choices"][0]["message"]["content"]
            return True, text
            
        except ImportError:
            logger.debug("Qwen API 依赖不可用")
            return False, "deps not available"
        except (URLError, OSError, json.JSONDecodeError, KeyError) as e:
            logger.debug(f"Qwen API 调用失败: {e}")
            return False, str(e)
        except Exception as e:
            return False, str(e)

    def _parse_json_from_llm(self, text: str) -> Optional[dict]:
        """从 LLM 输出中提取 JSON。LLM 可能包含 markdown 代码块。"""
        # 尝试直接解析
        text = text.strip()
        # 移除 markdown 代码块标记
        if "```json" in text:
            text = text.split("```json")[1].split("```")[0].strip()
        elif "```" in text:
            # 尝试找最外层的代码块
            parts = text.split("```")
            for i, part in enumerate(parts):
                part = part.strip()
                if part.startswith("{") or part.startswith("["):
                    text = part
                    break

        try:
            return json.loads(text)
        except json.JSONDecodeError:
            # 尝试找 JSON 对象边界
            brace_start = text.find("{")
            brace_end = text.rfind("}")
            if brace_start >= 0 and brace_end > brace_start:
                try:
                    return json.loads(text[brace_start:brace_end + 1])
                except json.JSONDecodeError:
                    pass
            return None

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
                "total_chains": self._total_chains,
                "total_backtracks": self._total_backtracks,
                "total_llm_calls": self._total_llm_calls,
                "guard_calls_remaining": max(0, GUARD_MODE_CALLS - self._call_count),
            }
        )

    def health(self) -> bool:
        return self._initialized and not self._shutdown_flag

    def module_id(self) -> str:
        return "decision_chain"


# ============================================================
# CognitiveModule 适配器
# ============================================================

class CognitiveDecisionChain(CognitiveModule):
    """CognitiveModule 协议的 DecisionChain 适配器。

    包装 DecisionChain 为 CognitiveModule 接口，
    供 CognitiveCoordinator 统一调度 (CognitivePhase.DECISION)。
    """
    api_version: str = COGNITIVE_API_VERSION

    def __init__(self, memory_cortex=None, config: Optional[dict] = None):
        self._chain = DecisionChain(memory_cortex, config)
        self._config = config or {}

    async def initialize(self, config: dict) -> None:
        self._config.update(config)
        await self._chain.initialize()

    async def shutdown(self, reason: str = "") -> None:
        await self._chain.shutdown(reason)

    async def on_config_reload(self, new_config: dict) -> bool:
        return True

    async def process(self, state: dict) -> CognitiveResult:
        """处理决策推理请求。

        state 期望包含:
        {
            "decision_problem": "待决策问题描述",
            ... (其他 state 字段)
        }

        如果 state 中没有 decision_problem，返回空结果。
        """
        problem = state.get("decision_problem", "")
        if not problem:
            # 尝试从 authority 状态自动推断问题
            problem = state.get("problem", "常规系统状态评估")

        try:
            result = await self._chain.run_chain(problem, state)

            if result.guard_mode:
                return CognitiveResult(
                    phase=CognitivePhase.DECISION,
                    success=True,
                    confidence=0.5,
                    data=CognitiveDataPayload(
                        phase=CognitivePhase.DECISION,
                        content={
                            "guard_mode": True,
                            "call": self._chain._call_count,
                            "guard_remaining": max(0, GUARD_MODE_CALLS - self._chain._call_count),
                            "session_id": result.session_id
                        }
                    )
                )

            return CognitiveResult(
                phase=CognitivePhase.DECISION,
                success=result.final_decision is not None,
                confidence=result.steps[-1].confidence if result.steps else 0.0,
                data=CognitiveDataPayload(
                    phase=CognitivePhase.DECISION,
                    content=result.to_dict()
                )
            )

        except Exception as e:
            logger.error(f"决策链异常: {e}", exc_info=True)
            return CognitiveResult.error(
                CognitivePhase.DECISION,
                ERR_DEC_TIMEOUT,
                str(e)
            )

    def module_id(self) -> str:
        return "decision_chain"

    def health(self) -> bool:
        return self._chain.health()

    def get_metrics(self) -> ModuleMetrics:
        return self._chain.get_metrics()
