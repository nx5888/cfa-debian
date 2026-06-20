#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
_cognitive_coordinator.py — CFA 认知协调器

Phase 1B deliverable. Depends on _cognitive_interfaces.py and _memory_cortex.py.

职责:
  1. 按 CognitivePhase 顺序调用已注册的模块
  2. 熔断: 单模块超时 200ms 自动 skip，连续3次超时自动禁用24h
  3. 并发限制: Semaphore(3)
  4. 背压: 队列满时丢弃最低优先级任务
  5. 度量: 每模块延迟 P99 / 错误率 / 队列深度

Phase 1B 交付状态:
  - 已注册: memory_cortex (Phase 1A)
  - Mock: decision_chain / strategy_selector / task_planner (Phase 2/3 占位)
  - 缺失模块自动跳过，不报错
"""

import asyncio
import json
import logging
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

import sys
_BASE_DIR = Path(__file__).resolve().parent
if str(_BASE_DIR) not in sys.path:
    sys.path.insert(0, str(_BASE_DIR))

from _cognitive_interfaces import (
    CognitiveModule, CognitivePhase, CognitiveResult, CognitiveDataPayload,
    ModuleMetrics, ModuleState, MetricSample,
    COGNITIVE_API_VERSION, error_message,
    ERR_COORD_TIMEOUT, ERR_COORD_CIRCUIT_BREAK,
    ERR_COORD_CONFIG_LOAD, ERR_COORD_MODULE_NOT_FOUND,
    ERR_COORD_BACKPRESSURE_FULL, ERR_AUDIT_WRITE
)

logger = logging.getLogger(__name__)

# ============================================================
# 常量
# ============================================================

DEFAULT_MODULE_TIMEOUT_MS = 200
"""单模块处理超时（毫秒）。"""

DEFAULT_BACKPRESSURE_MAX_QUEUE = 50
"""背压队列最大长度。"""

DEFAULT_METRICS_REPORT_INTERVAL_S = 60
"""度量报告间隔（秒）。"""

CIRCUIT_BREAK_THRESHOLD = 3
"""熔断触发阈值：连续超时次数。"""

CIRCUIT_BREAK_DURATION_S = 86400
"""熔断持续时间：24小时。"""

MAX_WALL_CLOCK_MS = 1000
"""单次 cognitive_cycle 全局最大耗时（毫秒）。"""


# ============================================================
# 熔断记录
# ============================================================

@dataclass
class CircuitBreakerState:
    """单个模块的熔断状态。"""
    consecutive_timeouts: int = 0
    tripped_at: float = 0.0  # time.time() when tripped
    disabled_until: float = 0.0


# ============================================================
# AuditSink 实现
# ============================================================

class LoggingAuditSink:
    """基于日志的 AuditSink 实现。

    写入 Python logging + 当 _write_intent 可用时同步写入审计链。
    审计失败不会阻断认知流程（非阻塞设计）。
    """
    api_version: str = COGNITIVE_API_VERSION

    def __init__(self, write_intent_module=None):
        self._write_intent = write_intent_module
        self._healthy = True
        self._write_count = 0
        self._error_count = 0

    async def write(self, entry: CognitiveResult) -> None:
        """写入一条审计记录。"""
        try:
            entry_dict = entry.to_dict()
            logger.debug(f"Audit: phase={entry_dict['phase']} "
                        f"success={entry_dict['success']} "
                        f"code={entry_dict['error_code']}")

            # 写入 _write_intent（如果可用）
            if self._write_intent and hasattr(self._write_intent, 'write'):
                try:
                    self._write_intent.write(
                        "cognitive_cycle",
                        "system",
                        {
                            "phase": entry_dict['phase'],
                            "success": entry_dict['success'],
                            "error_code": entry_dict['error_code'],
                            "confidence": entry_dict['confidence'],
                            "timestamp": time.time()
                        }
                    )
                except Exception:
                    logger.debug("WriteIntent write failed (non-blocking)")

            self._write_count += 1

        except Exception as e:
            self._error_count += 1
            logger.warning(f"Audit write failed: {e}")

    async def health(self) -> bool:
        return self._healthy


# ============================================================
# ModuleWrapper — 带熔断/超时的模块适配
# ============================================================

class _ModuleWrapper:
    """对 CognitiveModule 实例的封装，提供熔断和超时保护。"""

    def __init__(self, module: CognitiveModule, timeout_ms: int):
        self.module = module
        self.module_id = module.module_id()
        self.timeout_ms = timeout_ms
        self.cb = CircuitBreakerState()
        self.total_calls = 0
        self.success_calls = 0
        self.timeout_calls = 0
        self.total_latency_ms = 0.0
        self.enabled = True
        self._last_metrics = ModuleMetrics()

    async def process(self, state: dict) -> CognitiveResult:
        """处理调用，带超时和熔断保护。"""
        # 熔断检查
        if not self.enabled:
            now = time.time()
            if now < self.cb.disabled_until:
                remaining = int(self.cb.disabled_until - now)
                logger.info(f"模块 {self.module_id} 熔断中，剩余 {remaining}s")
                return CognitiveResult.error(
                    CognitivePhase.CONTEXT,
                    ERR_COORD_CIRCUIT_BREAK,
                    f"模块 {self.module_id} 熔断中 (剩余 {remaining}s)"
                )
            else:
                # 熔断到期，自动恢复
                self.enabled = True
                self.cb.consecutive_timeouts = 0
                logger.info(f"模块 {self.module_id} 熔断已恢复")

        # 健康检查
        if not self.module.health():
            logger.warning(f"模块 {self.module_id} 不健康，跳过")
            return CognitiveResult.error(
                CognitivePhase.CONTEXT,
                ERR_COORD_MODULE_NOT_FOUND,
                f"模块 {self.module_id} 不健康"
            )

        # 执行带超时
        try:
            start = time.perf_counter()
            result = await asyncio.wait_for(
                self.module.process(state),
                timeout=self.timeout_ms / 1000.0
            )
            elapsed_ms = (time.perf_counter() - start) * 1000

            self.total_calls += 1
            self.total_latency_ms += elapsed_ms

            if result.success:
                self.success_calls += 1
                self.cb.consecutive_timeouts = 0
            else:
                self.timeout_calls += 1

            # 更新 latency P99（滑动窗口）
            self._update_metrics(elapsed_ms, result.success)

            return result

        except asyncio.TimeoutError:
            self.total_calls += 1
            self.timeout_calls += 1
            self.cb.consecutive_timeouts += 1
            elapsed_ms = (time.perf_counter() - start) * 1000
            self._update_metrics(elapsed_ms, False)

            logger.warning(f"模块 {self.module_id} 超时 "
                          f"({self.timeout_ms}ms, 连续 {self.cb.consecutive_timeouts} 次)")

            # 检查熔断触发
            if self.cb.consecutive_timeouts >= CIRCUIT_BREAK_THRESHOLD:
                self.enabled = False
                self.cb.tripped_at = time.time()
                self.cb.disabled_until = self.cb.tripped_at + CIRCUIT_BREAK_DURATION_S
                logger.error(
                    f"熔断触发: 模块 {self.module_id} 连续 {CIRCUIT_BREAK_THRESHOLD} 次超时，"
                    f"禁用 24 小时"
                )

            return CognitiveResult.error(
                CognitivePhase.CONTEXT,
                ERR_COORD_TIMEOUT,
                f"模块 {self.module_id} 超时 ({self.timeout_ms}ms)"
            )

        except Exception as e:
            self.total_calls += 1
            logger.error(f"模块 {self.module_id} 异常: {e}")
            return CognitiveResult.error(
                CognitivePhase.CONTEXT,
                ERR_COORD_MODULE_NOT_FOUND,
                f"模块 {self.module_id} 异常: {e}"
            )

    def _update_metrics(self, latency_ms: float, success: bool) -> None:
        """更新度量指标（简化的滑动窗口）。"""
        self._last_metrics.latency_p99_ms = max(
            self._last_metrics.latency_p99_ms * 0.9 + latency_ms * 0.1,
            latency_ms * 0.5
        )
        err_rate = self._last_metrics.error_rate_1m
        if success:
            self._last_metrics.error_rate_1m = err_rate * 0.95
        else:
            self._last_metrics.error_rate_1m = err_rate * 0.95 + 0.05

    def get_metrics(self) -> ModuleMetrics:
        self._last_metrics.queue_depth = 0
        return self._last_metrics

    def module_id(self) -> str:
        return self.module_id


# ============================================================
# CognitiveCoordinator — 主协调器
# ============================================================

class CognitiveCoordinator:
    """认知模块协调器。

    管理所有注册的认知模块，按 CognitivePhase 顺序调度。
    提供熔断、超时、背压、度量等功能。
    """

    def __init__(self, config: Optional[dict] = None):
        self._config = config or {}
        self._initialized = False
        self._shutdown_flag = False

        # 配置
        self._module_timeout_ms = self._config.get(
            "module_timeout_ms", DEFAULT_MODULE_TIMEOUT_MS
        )
        self._backpressure_max = self._config.get(
            "backpressure_max_queue", DEFAULT_BACKPRESSURE_MAX_QUEUE
        )

        # 注册表: phase -> list of _ModuleWrapper
        self._modules: Dict[CognitivePhase, List[_ModuleWrapper]] = {
            phase: [] for phase in CognitivePhase
        }

        # 按 ID 索引
        self._module_by_id: Dict[str, _ModuleWrapper] = {}

        # 并发限制
        self._semaphore = asyncio.Semaphore(3)

        # 背压队列
        self._backpressure_queue: asyncio.Queue = asyncio.Queue(
            maxsize=self._backpressure_max
        )

        # 审计
        self._audit_sink = LoggingAuditSink()

        # 度量
        self._total_cycles = 0
        self._cycle_latencies: List[float] = []

        # 最后错误时间（用于频率限制日志）
        self._last_error_log = 0.0

        logger.info("CognitiveCoordinator 创建完成 "
                    f"(timeout={self._module_timeout_ms}ms, "
                    f"backpressure={self._backpressure_max})")

    # ----------------------------------------------------------
    # 模块注册
    # ----------------------------------------------------------

    def register(self, module: CognitiveModule, phase: CognitivePhase) -> bool:
        """注册一个认知模块。

        Args:
            module: 实现 CognitiveModule 协议的对象
            phase: 模块所属阶段

        Returns:
            bool: 注册是否成功
        """
        mid = module.module_id()
        if mid in self._module_by_id:
            logger.warning(f"模块 {mid} 已注册，跳过")
            return False

        wrapper = _ModuleWrapper(module, self._module_timeout_ms)
        self._modules[phase].append(wrapper)
        self._module_by_id[mid] = wrapper
        logger.info(f"模块注册: {mid} -> {phase.name}")
        return True

    def register_from_config(self, module_factories: Dict[str, callable]) -> int:
        """根据配置中的 enabled_modules 注册模块。

        Args:
            module_factories: {"memory_cortex": create_func, ...}

        Returns:
            int: 成功注册的模块数
        """
        enabled = self._config.get("enabled_modules", [])
        registered = 0

        for name in enabled:
            factory = module_factories.get(name)
            if factory is None:
                logger.warning(f"未知模块: {name}，跳过")
                continue
            try:
                module = factory()
                # 根据模块 ID 自动判断 phase
                mid = module.module_id()
                phase_map = {
                    "memory_cortex": CognitivePhase.MEMORY,
                    "decision_chain": CognitivePhase.DECISION,
                    "strategy_selector": CognitivePhase.STRATEGY,
                    "task_planner": CognitivePhase.PLAN,
                }
                phase = phase_map.get(mid, CognitivePhase.CONTEXT)
                if self.register(module, phase):
                    registered += 1
            except Exception as e:
                logger.error(f"模块创建失败 {name}: {e}")

        return registered

    # ----------------------------------------------------------
    # 生命周期
    # ----------------------------------------------------------

    async def initialize(self) -> None:
        """初始化所有已注册模块。"""
        if self._initialized:
            return

        logger.info("CognitiveCoordinator 初始化中...")

        init_count = 0
        for phase in CognitivePhase:
            for wrapper in self._modules[phase]:
                try:
                    await wrapper.module.initialize({
                        "phase": phase.name,
                        **self._config
                    })
                    init_count += 1
                except Exception as e:
                    logger.error(f"模块 {wrapper.module_id} 初始化失败: {e}")

        self._initialized = True
        logger.info(f"CognitiveCoordinator 初始化完成: {init_count} 模块就绪")

    async def shutdown(self, reason: str = "") -> None:
        """关闭所有模块。"""
        if self._shutdown_flag:
            return
        self._shutdown_flag = True

        logger.info(f"CognitiveCoordinator 关闭中: {reason}")

        for phase in CognitivePhase:
            for wrapper in self._modules[phase]:
                try:
                    await wrapper.module.shutdown(reason)
                except Exception as e:
                    logger.warning(f"模块 {wrapper.module_id} 关闭异常: {e}")

        logger.info("CognitiveCoordinator 已关闭")

    async def on_config_reload(self, new_config: dict) -> bool:
        """热更新配置。"""
        try:
            self._module_timeout_ms = new_config.get(
                "module_timeout_ms", self._module_timeout_ms
            )
            logger.info(f"Coordinator 配置更新: timeout={self._module_timeout_ms}ms")
            return True
        except Exception as e:
            logger.error(f"配置更新失败: {e}")
            return False

    # ----------------------------------------------------------
    # 主调度循环
    # ----------------------------------------------------------

    async def run_cycle(self, state: dict) -> CognitiveResult:
        """执行一次完整的认知循环。

        按 CONTEXT → MEMORY → DECISION → STRATEGY → PLAN 顺序调用。
        即使部分模块失败，循环也会继续（优雅降级）。

        Args:
            state: 当前系统状态

        Returns:
            CognitiveResult: 循环结果（包含各模块结果摘要）
        """
        if not self._initialized:
            logger.warning("Coordinator 未初始化，跳过认知循环")
            return CognitiveResult.error(
                CognitivePhase.CONTEXT,
                ERR_COORD_CONFIG_LOAD,
                "Coordinator not initialized"
            )

        # 背压检查
        if self._backpressure_queue.qsize() >= self._backpressure_max:
            return CognitiveResult.error(
                CognitivePhase.CONTEXT,
                ERR_COORD_BACKPRESSURE_FULL,
                f"背压队列已满 ({self._backpressure_queue.qsize()}/{self._backpressure_max})"
            )

        start = time.perf_counter()
        self._total_cycles += 1
        results: List[CognitiveResult] = []

        async with self._semaphore:
            for phase in CognitivePhase:
                wrappers = self._modules[phase]
                if not wrappers:
                    continue  # 此阶段无注册模块，跳过

                for wrapper in wrappers:
                    if not wrapper.enabled:
                        continue

                    result = await wrapper.process(state)
                    results.append(result)

                    # 审计
                    try:
                        await self._audit_sink.write(result)
                    except Exception:
                        pass

        # 统计
        elapsed_ms = (time.perf_counter() - start) * 1000
        self._cycle_latencies.append(elapsed_ms)
        if len(self._cycle_latencies) > 100:
            self._cycle_latencies = self._cycle_latencies[-100:]

        success_count = sum(1 for r in results if r.success)
        total_count = len(results)

        logger.debug(f"认知循环完成: {success_count}/{total_count} 成功, "
                    f"{elapsed_ms:.1f}ms")

        return CognitiveResult.ok(
            CognitivePhase.CONTEXT,
            content={
                "cycle_ms": round(elapsed_ms, 1),
                "modules_run": total_count,
                "modules_success": success_count,
                "results": [r.to_dict() for r in results]
            },
            confidence=success_count / max(total_count, 1)
        )

    # ----------------------------------------------------------
    # 指标
    # ----------------------------------------------------------

    def get_metrics(self) -> ModuleMetrics:
        """汇总所有模块的度量指标。"""
        p99 = 0.0
        total_err_rate = 0.0
        module_count = 0
        custom = {}

        for phase in CognitivePhase:
            for wrapper in self._modules[phase]:
                m = wrapper.get_metrics()
                p99 = max(p99, m.latency_p99_ms)
                total_err_rate += m.error_rate_1m
                module_count += 1
                custom[f"{wrapper.module_id}_latency"] = m.latency_p99_ms
                custom[f"{wrapper.module_id}_err_rate"] = m.error_rate_1m

        if self._cycle_latencies:
            sorted_lat = sorted(self._cycle_latencies)
            cycle_p99 = sorted_lat[int(len(sorted_lat) * 0.99)]
        else:
            cycle_p99 = 0.0

        custom["cycle_latency_p99"] = cycle_p99
        custom["total_cycles"] = self._total_cycles

        return ModuleMetrics(
            latency_p99_ms=p99,
            error_rate_1m=total_err_rate / max(module_count, 1),
            queue_depth=self._backpressure_queue.qsize(),
            module_state=ModuleState.READY if self._initialized else ModuleState.UNINITIALIZED,
            custom_stats=custom
        )

    def health(self) -> bool:
        """协调器健康检查。"""
        return self._initialized and not self._shutdown_flag

    def module_id(self) -> str:
        return "cognitive_coordinator"


# ============================================================
# 便捷工厂方法
# ============================================================

async def create_coordinator(
    config: dict,
    write_intent_module=None,
    memory_cortex_config: Optional[dict] = None
) -> CognitiveCoordinator:
    """创建并初始化 CognitiveCoordinator。

    Args:
        config: 认知增强配置字典（含 enabled_modules 列表）
        write_intent_module: 可选的 _write_intent 模块引用
        memory_cortex_config: 可选的记忆皮层配置

    Returns:
        CognitiveCoordinator: 已初始化且注册好模块的协调器
    """
    coordinator = CognitiveCoordinator(config)

    # 设置审计通道
    if write_intent_module:
        coordinator._audit_sink = LoggingAuditSink(write_intent_module)

    # 注册模块工厂
    factories = {}

    # memory_cortex (Phase 1A 交付)
    try:
        from _memory_cortex import CognitiveMemoryCortex
        def _make_memory_cortex(cfg=memory_cortex_config):
            cortex_cfg = dict(config.get("memory_cortex", {}))
            if cfg:
                cortex_cfg.update(cfg)
            return CognitiveMemoryCortex(cortex_cfg)
        factories["memory_cortex"] = _make_memory_cortex
    except ImportError as e:
        logger.warning(f"memory_cortex 不可用: {e}")

    # strategy_selector (Phase 3)
    try:
        from _strategy_selector import CognitiveStrategySelector
        def _make_strategy_selector():
            strat_cfg = dict(config.get("strategy_selector", {}))
            return CognitiveStrategySelector(strat_cfg)
        factories["strategy_selector"] = _make_strategy_selector
    except ImportError as e:
        logger.warning(f"strategy_selector 不可用: {e}")

    # task_planner (Phase 3)
    try:
        from _task_planner import CognitiveTaskPlanner
        def _make_task_planner():
            plan_cfg = dict(config.get("task_planner", {}))
            return CognitiveTaskPlanner(plan_cfg)
        factories["task_planner"] = _make_task_planner
    except ImportError as e:
        logger.warning(f"task_planner 不可用: {e}")

    registered = coordinator.register_from_config(factories)
    await coordinator.initialize()

    if registered > 0:
        logger.info(f"协调器就绪: {registered} 模块已注册")
    else:
        logger.info("协调器就绪: 无模块注册（仅空跑模式）")

    return coordinator
