#!/usr/bin/env python3
"""
_cognitive_interfaces.py — CFA 认知增强模块接口协议层

Phase 1A deliverable. Zero dependencies on other CFA modules.
Provides Protocol/ABC interfaces, error codes, and data payloads for all
cognitive enhancement modules.

Design:
- All interfaces are @runtime_checkable Protocol classes
- Error codes follow 5-segment scheme: 0xxx=coord, 1xxx=memory, 2xxx=decision, 3xxx=strategy, 4xxx=planner, 5xxx=audit
- Data classes are plain dataclass (no pydantic dependency)
- Serialization via to_dict()/from_dict() for cross-process communication

Integration:
- Consumed by: _memory_cortex.py, _cognitive_coordinator.py, _decision_chain.py (Phase 2)
- Integrated into: cfa_agent.py main loop via feature flag
"""

import asyncio
from dataclasses import dataclass, field
from enum import IntEnum, auto
from typing import (
    Any, Dict, List, Optional, Protocol, 
    runtime_checkable, Tuple, Union
)
import logging

logger = logging.getLogger(__name__)

# ============================================================
# 常量定义
# ============================================================

COGNITIVE_API_VERSION = "1.0"
"""当前认知接口版本号。变更主版本号时表示不兼容变更。"""

CONFIG_FILE_NAME = "cognitive_config.json"
"""认知增强模块的配置文件路径（相对于 tools/ 目录）。"""

DEFAULT_CONFIG = {
    "enabled": False,
    "module_timeout_ms": 200,
    "backpressure_max_queue": 50,
    "metrics_report_interval_s": 60,
    "enabled_modules": [],
    "memory_cortex": {
        "wm_max_size": 50,
        "stm_max_size": 1000,
        "stm_retrieval_timeout_ms": 80,
        "ltm_retrieval_timeout_ms": 100,
        "forget_llm_budget_tokens": 1000,
        "forget_interval_s": 300,
        "forget_score_threshold": 0.2
    }
}
"""默认配置。enabled=False 确保 feature flag 默认为关闭状态。"""

# ============================================================
# 枚举
# ============================================================

class CognitivePhase(IntEnum):
    """认知处理阶段枚举，定义了协调器调用的 module 顺序。"""
    CONTEXT = auto()    # 情境收集
    MEMORY = auto()     # 记忆读写
    DECISION = auto()   # 决策推理
    STRATEGY = auto()   # 策略选择
    PLAN = auto()       # 任务规划


class MemoryLayer(IntEnum):
    """记忆皮层三层结构枚举。"""
    WORKING = auto()    # 工作记忆（内存级）
    SHORT_TERM = auto() # 短期记忆（SQLite）
    LONG_TERM = auto()  # 长期记忆（文件/胶囊）


class ModuleState(IntEnum):
    """认知模块生命周期状态。"""
    UNINITIALIZED = auto()
    INITIALIZING = auto()
    READY = auto()
    DEGRADED = auto()   # 部分功能可用
    FAILED = auto()
    SHUTDOWN = auto()


# ============================================================
# 错误码常量
# ============================================================

# 协调层错误码 (0xxx)
ERR_COORD_TIMEOUT = 1
ERR_COORD_CIRCUIT_BREAK = 2
ERR_COORD_CONFIG_LOAD = 3
ERR_COORD_MODULE_NOT_FOUND = 4
ERR_COORD_BACKPRESSURE_FULL = 5

# 记忆皮层错误码 (1xxx)
ERR_MEM_WM_OVERFLOW = 1001
ERR_MEM_STM_WRITE = 1002
ERR_MEM_LTM_RETRIEVAL = 1003
ERR_MEM_EMBEDDING = 1004
ERR_MEM_FORGET_COMPRESS = 1005
ERR_MEM_RETRIEVAL_PARTIAL = 1006

# 决策链错误码 (2xxx)
ERR_DEC_TIMEOUT = 2001
ERR_DEC_BACKTRACK_LIMIT = 2002
ERR_DEC_LOW_CONFIDENCE = 2003
ERR_DEC_LLM_PARSE = 2004
ERR_DEC_WALL_CLOCK = 2005

# 策略选择器错误码 (3xxx)
ERR_STRAT_TREE_LOAD = 3001
ERR_STRAT_SIM_TIMEOUT = 3002
ERR_STRAT_NO_VALID = 3003
ERR_STRAT_EXECUTION_ERROR = 3004

# 任务规划器错误码 (4xxx)
ERR_PLAN_CYCLE_DETECTED = 4001
ERR_PLAN_PERSIST = 4002
ERR_PLAN_UNDEFINED_TASK = 4003

# 审计错误码 (5xxx)
ERR_AUDIT_WRITE = 5001


# ============================================================
# 数据类
# ============================================================

@dataclass
class MetricSample:
    """单个性能指标采样点。"""
    name: str = ""
    value: float = 0.0
    unit: str = "ms"


@dataclass
class ModuleMetrics:
    """认知模块性能与健康度量。由 CognitiveModule.get_metrics() 返回。"""
    latency_p99_ms: float = 0.0
    error_rate_1m: float = 0.0
    queue_depth: int = 0
    module_state: ModuleState = ModuleState.READY
    custom_stats: Dict[str, float] = field(default_factory=dict)
    samples: List[MetricSample] = field(default_factory=list)


@dataclass
class CognitiveDataPayload:
    """认知数据的标准化载荷，带 schema 版本控制。

    所有认知模块的 process() 输出数据应封装在此结构中。
    content 字段存放核心数据，extra 为扩展字段。
    """
    phase: CognitivePhase = CognitivePhase.CONTEXT
    schema_version: str = COGNITIVE_API_VERSION
    content: Dict[str, Any] = field(default_factory=dict)
    extra: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "phase": self.phase.name,
            "schema_version": self.schema_version,
            "content": self.content,
            "extra": self.extra
        }

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "CognitiveDataPayload":
        return cls(
            phase=CognitivePhase[d.get("phase", "CONTEXT")],
            schema_version=d.get("schema_version", COGNITIVE_API_VERSION),
            content=d.get("content", {}),
            extra=d.get("extra", {})
        )


@dataclass
class CognitiveResult:
    """认知模块处理结果。

    - success: 处理是否成功
    - confidence: 置信度 (0.0~1.0)
    - data: 标准化数据载荷
    - error_code: 错误码（0=无错误）
    - error_msg: 人类可读的错误描述
    """
    phase: CognitivePhase = CognitivePhase.CONTEXT
    success: bool = True
    confidence: float = 1.0
    data: CognitiveDataPayload = field(default_factory=CognitiveDataPayload)
    error_code: int = 0
    error_msg: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "phase": self.phase.name,
            "success": self.success,
            "confidence": self.confidence,
            "data": self.data.to_dict(),
            "error_code": self.error_code,
            "error_msg": self.error_msg
        }

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "CognitiveResult":
        data_dict = d.get("data", {})
        data = CognitiveDataPayload.from_dict(data_dict) if isinstance(data_dict, dict) else CognitiveDataPayload()
        return cls(
            phase=CognitivePhase[d.get("phase", "CONTEXT")],
            success=d.get("success", True),
            confidence=d.get("confidence", 1.0),
            data=data,
            error_code=d.get("error_code", 0),
            error_msg=d.get("error_msg", "")
        )

    @classmethod
    def error(cls, phase: CognitivePhase, code: int, msg: str = "") -> "CognitiveResult":
        """快捷创建一个错误结果。"""
        return cls(
            phase=phase,
            success=False,
            confidence=0.0,
            error_code=code,
            error_msg=msg or f"Error {code}"
        )

    @classmethod
    def ok(cls, phase: CognitivePhase, content: Optional[Dict[str, Any]] = None,
           confidence: float = 1.0) -> "CognitiveResult":
        """快捷创建一个成功结果。"""
        payload = CognitiveDataPayload(phase=phase, content=content or {})
        return cls(phase=phase, success=True, confidence=confidence, data=payload)


# ============================================================
# 记忆条目
# ============================================================

@dataclass
class MemoryEntry:
    """记忆皮层中的一条记忆记录。"""
    memory_id: str = ""
    content: str = ""
    content_type: str = "text"  # text, decision, event, summary
    layer: MemoryLayer = MemoryLayer.WORKING
    importance: float = 0.0
    timestamp: float = 0.0
    access_count: int = 0
    embedding: Optional[List[float]] = None
    tags: List[str] = field(default_factory=list)
    source: str = ""  # 记忆来源描述
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "memory_id": self.memory_id,
            "content": self.content,
            "content_type": self.content_type,
            "layer": self.layer.name,
            "importance": self.importance,
            "timestamp": self.timestamp,
            "access_count": self.access_count,
            "embedding": self.embedding,
            "tags": self.tags,
            "source": self.source,
            "metadata": self.metadata
        }

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "MemoryEntry":
        return cls(
            memory_id=d.get("memory_id", ""),
            content=d.get("content", ""),
            content_type=d.get("content_type", "text"),
            layer=MemoryLayer[d.get("layer", "WORKING")],
            importance=d.get("importance", 0.0),
            timestamp=d.get("timestamp", 0.0),
            access_count=d.get("access_count", 0),
            embedding=d.get("embedding"),
            tags=d.get("tags", []),
            source=d.get("source", ""),
            metadata=d.get("metadata", {})
        )


@dataclass
class MemoryQuery:
    """记忆检索查询参数。"""
    query_text: str = ""
    top_k: int = 10
    min_importance: float = 0.0
    layer_filter: Optional[MemoryLayer] = None
    content_type_filter: Optional[str] = None
    tags_filter: List[str] = field(default_factory=list)
    time_range: Tuple[float, float] = (0.0, 0.0)  # (start, end), 0=unbounded
    include_embeddings: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "query_text": self.query_text,
            "top_k": self.top_k,
            "min_importance": self.min_importance,
            "layer_filter": self.layer_filter.name if self.layer_filter else None,
            "content_type_filter": self.content_type_filter,
            "tags_filter": self.tags_filter,
            "time_range": list(self.time_range),
            "include_embeddings": self.include_embeddings
        }


# ============================================================
# 错误码 -> 可读消息映射
# ============================================================

ERROR_MESSAGES: Dict[int, str] = {
    # 0xxx: 协调层
    ERR_COORD_TIMEOUT: "子模块超时",
    ERR_COORD_CIRCUIT_BREAK: "熔断激活 — 模块已自动禁用24小时",
    ERR_COORD_CONFIG_LOAD: "配置文件加载失败",
    ERR_COORD_MODULE_NOT_FOUND: "未知模块ID",
    ERR_COORD_BACKPRESSURE_FULL: "背压队列已满",
    # 1xxx: 记忆皮层
    ERR_MEM_WM_OVERFLOW: "工作记忆溢出",
    ERR_MEM_STM_WRITE: "短期记忆写入失败",
    ERR_MEM_LTM_RETRIEVAL: "长期记忆检索超时",
    ERR_MEM_EMBEDDING: "嵌入计算失败",
    ERR_MEM_FORGET_COMPRESS: "遗忘压缩失败",
    ERR_MEM_RETRIEVAL_PARTIAL: "检索仅部分结果",
    # 2xxx: 决策链
    ERR_DEC_TIMEOUT: "推理超时 (>5s)",
    ERR_DEC_BACKTRACK_LIMIT: "回溯超限 (>3次)",
    ERR_DEC_LOW_CONFIDENCE: "所有选项置信度低于阈值",
    ERR_DEC_LLM_PARSE: "LLM 输出解析失败",
    ERR_DEC_WALL_CLOCK: "全局 wall-clock 超时 (>10s)",
    # 3xxx: 策略选择
    ERR_STRAT_TREE_LOAD: "策略树加载失败",
    ERR_STRAT_SIM_TIMEOUT: "模拟执行超时",
    ERR_STRAT_NO_VALID: "无可用策略",
    ERR_STRAT_EXECUTION_ERROR: "策略执行异常",
    # 4xxx: 任务规划
    ERR_PLAN_CYCLE_DETECTED: "任务树 DAG 存在循环依赖",
    ERR_PLAN_PERSIST: "状态持久化失败",
    ERR_PLAN_UNDEFINED_TASK: "子任务未定义",
    # 5xxx: 审计
    ERR_AUDIT_WRITE: "审计日志写入失败",
}


def error_message(code: int) -> str:
    """根据错误码返回人类可读的错误消息。未知错误码返回通用消息。"""
    return ERROR_MESSAGES.get(code, f"未知错误 (code={code})")


def is_error_code_in_range(code: int, lower: int, upper: int) -> bool:
    """检查错误码是否属于某个范围。"""
    return lower <= code <= upper


# ============================================================
# Protocol 接口定义
# ============================================================

@runtime_checkable
class CognitiveModule(Protocol):
    """认知模块核心协议。

    所有认知增强模块（MemoryCortex, DecisionChain, StrategySelector, TaskPlanner）
    必须实现此接口。Coordinator 通过此协议统一调度。
    """
    api_version: str = COGNITIVE_API_VERSION

    async def initialize(self, config: dict) -> None:
        """异步初始化模块，申请资源（连接池、文件句柄等）。
        
        Args:
            config: 模块专属配置字典
            
        Raises:
            RuntimeError: 初始化失败时抛出
        """
        ...

    async def shutdown(self, reason: str = "") -> None:
        """优雅关闭模块，释放资源。
        
        Args:
            reason: 关闭原因描述
        """
        ...

    async def on_config_reload(self, new_config: dict) -> bool:
        """热更新配置。返回 True 表示重载成功。
        
        Args:
            new_config: 新的配置字典
            
        Returns:
            bool: 重载是否成功
        """
        ...

    async def process(self, state: dict) -> CognitiveResult:
        """核心处理函数。接收当前系统状态，返回认知处理结果。
        
        Args:
            state: 当前系统状态字典（由 Coordinator 提供）
            
        Returns:
            CognitiveResult: 处理结果
        """
        ...

    def module_id(self) -> str:
        """返回模块的唯一标识符。"""
        ...

    def health(self) -> bool:
        """返回模块是否健康可用。"""
        ...

    def get_metrics(self) -> ModuleMetrics:
        """返回模块的当前性能与健康度量。"""
        ...


@runtime_checkable
class StateChangeSubscriber(Protocol):
    """FCG 状态变更订阅者协议。
    
    认知模块如需监听 FCG 状态变更，应实现此接口。
    Coordinator 会在 FCG 状态变更时调用。
    """
    api_version: str = COGNITIVE_API_VERSION

    async def on_state_transition(self, old_state: str, new_state: str,
                                  delta: dict) -> None:
        """FCG 状态变更回调。
        
        Args:
            old_state: 变更前的状态名
            new_state: 变更后的状态名
            delta: 状态变更的差异数据
        """
        ...


@runtime_checkable
class AuditSink(Protocol):
    """审计日志写入协议。
    
    认知模块产生的审计事件通过此接口写入。审计写入失败不应阻断认知流程。
    """
    api_version: str = COGNITIVE_API_VERSION

    async def write(self, entry: CognitiveResult) -> None:
        """写入一条审计记录。
        
        Args:
            entry: 认知处理结果（写入前已保证 to_dict() 可序列化）
        """
        ...

    async def health(self) -> bool:
        """返回审计通道是否可用。"""
        ...


# ============================================================
# 工具函数
# ============================================================

def load_cognitive_config(config_path: str) -> dict:
    """加载认知增强配置文件。
    
    如果文件不存在或解析失败，返回默认配置（enabled=False）。
    这是安全设计——配置缺失不会导致功能异常，只是默认关闭。
    
    Args:
        config_path: 配置文件的完整路径
        
    Returns:
        dict: 配置字典
    """
    import json
    import os
    
    if not os.path.exists(config_path):
        logger.info(f"认知增强配置文件不存在 ({config_path})，使用默认配置 (enabled=False)")
        return dict(DEFAULT_CONFIG)
    
    try:
        with open(config_path, "r", encoding="utf-8") as f:
            config = json.load(f)
        
        # 合并默认配置，确保缺失字段有默认值
        merged = dict(DEFAULT_CONFIG)
        merged.update(config)
        return merged
    except (json.JSONDecodeError, IOError) as e:
        logger.warning(f"认知增强配置文件解析失败: {e}，使用默认配置 (enabled=False)")
        return dict(DEFAULT_CONFIG)


def generate_memory_id() -> str:
    """生成全局唯一的记忆ID。"""
    import uuid
    return f"mem_{uuid.uuid4().hex[:16]}"


def current_timestamp() -> float:
    """返回当前时间戳（秒，浮点数）。"""
    import time
    return time.time()
