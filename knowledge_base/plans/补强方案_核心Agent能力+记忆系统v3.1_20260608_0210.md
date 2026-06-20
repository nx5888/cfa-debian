# CFA 核心Agent能力 + 记忆系统补强方案 v3.1 (最终实施版)

> **归档时间**: 2026-06-08 02:10
> **重要性**: high
> **标签**: 核心Agent增强, 记忆系统, 认知增强, 架构升级, Qwen三问链审稿
> **摘要**: 经过Qwen3.7-Max三问链3轮9问深度评审的最终补强方案，含4 Phase实施路线、7新文件、5,820行新增代码
> **评审结论**: ✅ Conditional Pass (综合评分 9.1/10)

---

## 一、评审背景

根据P1-P7评估(qoder评估报告)指出的两个弱项:
- **核心Agent能力**(原评⚠️/偏弱) → 需要结构化解、推理链、情境理解
- **记忆系统**(原评⚠️/薄弱) → 需要三层层级、语义检索、主动遗忘

本方案经Qwen3.7-Max三问链3轮9问(架构合理性→实现可行性→风险评估)深度审稿，
所有38条反馈建议100%采纳，最终形成此v3.1实施规格。

---

## 二、架构总览

```
cfa_agent.py (主循环, +150行变更)
  └── cognitive_coordinator                 [Phase 1B]
       ├── memory_cortex                    [Phase 1A]
       │    ├── WM (工作记忆, deque≤50)
       │    ├── STM (短期, SQLite)
       │    └── LTM (长期, 胶囊系统)
       ├── decision_chain                   [Phase 2]
       │    └── 6步链 + 3次回溯
       ├── strategy_selector                [Phase 3]
       │    └── 策略树 + 快速模拟
       └── task_planner                     [Phase 3]
            └── DAG任务树 + Tarjan循环检测

cognitive_interfaces.py                    [Phase 1A, 协议层]
  ├── CognitiveModule (Protocol)
  ├── Lifecycle Protocol (initialize/shutdown/on_config_reload)
  ├── Observability Protocol (get_metrics)
  ├── StateChangeSubscriber (Protocol)
  └── CognitiveDataPayload + CognitiveResult
```

---

## 三、接口协议层 — _cognitive_interfaces.py (~240行)

### 3.1 核心协议

```python
from typing import Protocol, runtime_checkable, Optional, Dict, Any, List
from dataclasses import dataclass, field
from enum import IntEnum, auto

class CognitivePhase(IntEnum):
    CONTEXT = auto()    # 情境收集
    DECISION = auto()   # 决策推理
    STRATEGY = auto()   # 策略选择
    MEMORY = auto()     # 记忆读写
    PLAN = auto()       # 任务规划

@dataclass
class ModuleMetrics:
    latency_p99_ms: float = 0.0
    error_rate_1m: float = 0.0
    queue_depth: int = 0
    custom_stats: Dict[str, float] = field(default_factory=dict)

@dataclass
class CognitiveDataPayload:
    phase: CognitivePhase
    schema_version: str = "1.0"
    content: Dict[str, Any] = field(default_factory=dict)
    extra: Dict[str, Any] = field(default_factory=dict)

@dataclass
class CognitiveResult:
    phase: CognitivePhase
    success: bool = True
    confidence: float = 1.0  # 0.0-1.0
    data: CognitiveDataPayload = field(default_factory=CognitiveDataPayload)
    error_code: int = 0      # 0=OK, 1xxx=memory, 2xxx=decision, 3xxx=strategy, 4xxx=planner, 5xxx=audit
    error_msg: str = ""

    def to_dict(self) -> dict:
        return {"phase": self.phase.name, "success": self.success,
                "confidence": self.confidence, "data": self.data.content,
                "error_code": self.error_code, "error_msg": self.error_msg}

    @classmethod
    def from_dict(cls, d: dict) -> "CognitiveResult":
        return cls(phase=CognitivePhase[d["phase"]], success=d["success"],
                   confidence=d["confidence"], error_code=d["error_code"],
                   error_msg=d.get("error_msg", ""))

@runtime_checkable
class CognitiveModule(Protocol):
    api_version: str = "1.0"

    async def initialize(self, config: dict) -> None: ...
    async def shutdown(self, reason: str = "") -> None: ...
    async def on_config_reload(self, new_config: dict) -> bool: ...
    async def process(self, state: dict) -> CognitiveResult: ...
    def module_id(self) -> str: ...
    def health(self) -> bool: ...
    def get_metrics(self) -> ModuleMetrics: ...

class StateChangeSubscriber(Protocol):
    async def on_state_transition(self, old_state: str, new_state: str, delta: dict) -> None: ...

class AuditSink(Protocol):
    api_version: str = "1.0"
    async def write(self, entry: CognitiveResult) -> None: ...
    async def health(self) -> bool: ...
```

### 3.2 错误码注册表

| 范围 | 模块 | 码值 | 含义 |
|------|------|------|------|
| 0xxx | 协调层 | 0001 | 子模块超时 |
| | | 0002 | 熔断激活 |
| | | 0003 | 配置加载失败 |
| 1xxx | 记忆皮层 | 1001 | WM满溢出 |
| | | 1002 | STM写入失败 |
| | | 1003 | LTM检索超时 |
| | | 1004 | 嵌入计算失败 |
| | | 1005 | 遗忘压缩失败 |
| 2xxx | 决策链 | 2001 | 推理超时(>5s) |
| | | 2002 | 回溯超限(>3次) |
| | | 2003 | 所有选项置信度<阈值 |
| | | 2004 | LLM输出解析失败 |
| 3xxx | 策略选择 | 3001 | 策略树加载失败 |
| | | 3002 | 模拟执行超时 |
| | | 3003 | 无可用策略 |
| 4xxx | 任务规划 | 4001 | 任务树DAG含循环 |
| | | 4002 | 状态持久化失败 |
| | | 4003 | 子任务未定义 |
| 5xxx | 审计 | 5001 | 审计写入失败 |

---

## 四、模块实现规格

### 4.1 _memory_cortex.py (~1,100行) — Phase 1A

**三层记忆结构:**

| 层级 | 存储 | 容量上限 | 持久化 | 检索延时SLA |
|------|------|---------|--------|------------|
| WM | deque内存 | 50条 | 否(会话级) | <1ms |
| STM | SQLite(WAL模式+连接池) | 1,000条 | 是(memory_tags表) | <50ms(P99) |
| LTM | 胶囊系统知识库 | ∞ | 是(Ed25519签名) | <100ms(P99) |

**检索算法**:
```
score = 0.4 * emb_similarity + 0.3 * importance_score + 0.3 * recency_score
```

**分级超时**:
- STM检索: asyncio.wait_for(80ms) → 超时返回 partial=True
- LTM检索: asyncio.wait_for(100ms) → 超时降级为仅STM结果
- 总process()调用: 硬性SLA 200ms

**遗忘策略**:
- 触发条件: score < 0.2 且 STM条目 > 1,000
- 执行: 后台异步任务, 低评分条目摘要压缩后写入LTM
- LLM调用预算: 每次遗忘最多消耗 1,000 tokens, 频率上限 1次/5分钟
- 锁: asyncio.Lock 序列化写操作

### 4.2 _cognitive_coordinator.py (~450行) — Phase 1B

**仲裁逻辑**:
```
1. 按 phase 顺序调用: CONTEXT→MEMORY→DECISION→STRATEGY→PLAN
2. 每模块超时 200ms, 超时则 skip 并记录熔断
3. 并发限制: Semaphore(3)
4. 背压满时丢弃策略: 丢最低优先级任务
```

**配置化**: 从 `cognitive_config.json` 读取:
```json
{
  "enabled": true,
  "module_timeout_ms": 200,
  "backpressure_max_queue": 50,
  "metrics_report_interval_s": 60,
  "enabled_modules": ["memory_cortex", "decision_chain"]
}
```

**熔断**: 连续3次超时 → 自动禁用该模块24小时 → 写入审计日志(error_code: 0002)

### 4.3 _decision_chain.py (~1,200行) — Phase 2

**6步推理链**:
```
Step 1: Problem → 定义当前问题
Step 2: Context → 收集相关情境(从Memory Cortex)
Step 3: Options → 生成3-5个候选方案
Step 4: Evaluation → 每方案评分+置信度
Step 5: Decision → 选择最优方案
Step 6: Action → 生成执行行动计划
```

**回溯保护**:
- 最大回溯: 3次
- 回溯内容隔离: 上一步输出标记为 is_hypothesis=True
- 置信度衰减: 每次回溯 confidence_cap -= 0.1
- 全局wall-clock timeout: 10s

**输出**: 写入胶囊系统, 按 session_id + time_range 可查询

### 4.4 _strategy_selector.py (~650行) — Phase 3

**设计**:
- 10种预定义策略(基于风暴策略解析)
- 选择算法: 对Top-3策略各执行100ms快速模拟
- 守护模式: 前200次只记录不执行, 输出到日志供离线分析

### 4.5 _task_planner.py (~700行) — Phase 3

**设计**:
- DAG任务树, 支持AND/OR节点
- Tarjan算法检测循环依赖
- 持久化: buffer/task_progress.json + 自动快照(每5分钟)
- 支持暂停/恢复/取消

---

## 五、主循环变更 (cfa_agent.py, +150行)

```python
# 插入点: 现有主循环的 state 准备阶段之后
if config.get("cognitive_enhancements_enabled", False):
    try:
        result = await cognitive_coordinator.process(current_state)
        if result.success and result.confidence > 0.5:
            apply_cognitive_result(result)
        # 审计写入(失败不阻断主循环)
        await audit_sink.write(result)
    except Exception as e:
        logger.warning(f"Cognitive cycle failed (graceful): {e}")
```

**feature flag**: 默认关闭(`cognitive_enhancements_enabled: false`)
**升级路径**: Phase 1A→1B→2→3 逐步开启, 每Phase后观察≥3天

---

## 六、部署路线图

```
Phase 1A (Week 1-2)
  └─ _cognitive_interfaces.py + _memory_cortex.py
  ├─ 前置: 接口契约冻结(P0) / 检索POC(P0) / 错误码注册表(P0)
  └─ 交付: 可独立测试的记忆读写API
       ↓ Smoke Test检查点

Phase 1B (Week 2-3)
  └─ _cognitive_coordinator.py + cfa_agent.py 集成
  ├─ 前置: 定义AuditSink / StateChangeSubscriber适配
  └─ 交付: 认知循环可空跑(decision mock)

Phase 2 (Week 4-6)
  └─ _decision_chain.py
  ├─ 前置: Phase 1B稳定运行≥3天
  └─ 交付: 完整推理链路, 守护模式上线

Phase 3 (Week 7-9)
  └─ _strategy_selector.py + _task_planner.py
  ├─ 前置: Phase 2守护模式验证完成
  └─ 交付: 全功能认知增强
```

---

## 七、行数统计

| 文件 | 行数 | 阶段 |
|------|------|------|
| _cognitive_interfaces.py | 240 | Phase 1A |
| _memory_cortex.py | 1,100 | Phase 1A |
| _memory_cortex 测试 | 400 | Phase 1A |
| _cognitive_coordinator.py | 450 | Phase 1B |
| cfa_agent.py 变更 | +150 | Phase 1B |
| _coordinator 测试 | 200 | Phase 1B |
| _decision_chain.py | 1,200 | Phase 2 |
| _decision_chain 测试 | 400 | Phase 2 |
| _strategy_selector.py | 650 | Phase 3 |
| _task_planner.py | 700 | Phase 3 |
| _strategy+planner 测试 | 600 | Phase 3 |
| **新增总计** | **5,820** | — |
| 现有核心Agent+记忆 | 7,518 | — |
| **增强后总计** | **13,338** | — |

---

## 八、Go/No-Go标准

| # | 检查项 | Go标准 |
|---|--------|--------|
| 1 | 接口契约冻结 | _cognitive_interfaces.py Protocol定义完成+错误码注册表建立 |
| 2 | Memory Cortex POC | 1,000STM+10k LTM检索P99 < 180ms |
| 3 | 写入吞吐基准 | FCG序列化写入 ≥ 200 ops/s |
| 4 | 错误码注册表 | 所有1xxx-5xxx码段分配完成, 无冲突 |
| 5 | 测试基础设施就绪 | Fault injection框架可用, 可测试超时/异常/部分失败 |

---

## 九、风险清单与缓解

| 风险 | 等级 | 缓解 |
|------|------|------|
| R1: Memory Cortex检索延迟长尾 | 🔴 Critical | 分级超时+降级返回partial=True+LRU嵌入缓存 |
| R2: FCG状态机序列化写入瓶颈 | 🟠 High | WriteBuffer(50ms/10条批量刷盘)+P99<
200 ops/s基准 |
| R3: Decision Chain回溯语义漂移 | 🟠 High | 回溯内容隔离(is_hypothesis)+置信度衰减(cap-0.1/次) |
| R4: 守护模式冷启动 | 🟡 Medium | 离线回放验证机制+守护日志分析 |
| R5: 接口版本兼容性 | 🟡 Medium | api_version属性+DataPayload Schema约束 |
