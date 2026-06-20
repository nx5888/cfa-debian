# 认知胶囊 37：核心Agent能力+记忆系统补强方案 v3.1

> **源文件**: 补强方案_核心Agent能力+记忆系统v3.1_20260608_0210.md, _cognitive_interfaces.py, _memory_cortex.py, _cognitive_coordinator.py, _decision_chain.py, _strategy_selector.py, _task_planner.py, _cognitive_audit.py
> **蒸馏时间**: 2026-06-08

---

## 一、方案综述

经 Qwen3.7-Max 三问链3轮9问深度评审，综合评分 9.1/10，Conditional Pass。针对P1-P7评估指出的两个弱项（核心Agent能力原评⚠️、记忆系统原评⚠️）设计4 Phase实施路线。

**新增代码**：7个新文件，4,808行（实际） / 5,820行（规划）
**Phase路线**：Phase 1A（协议+记忆）→ 1B（协调器+集成）→ 2（决策链）→ 3（策略+规划）+ Audit#006/#010

## 二、架构总览

`
cfa_agent.py (主循环, feature flag 控制)
  └── cognitive_coordinator.run_cycle(state)      [Phase 1B]
       ├── memory_cortex (WM->STM->LTM)              [Phase 1A]
       │    +-- store/recall/search/consolidate
       ├── decision_chain (6步+3次回溯)              [Phase 2]
       │    +-- Problem->Context->Options->Eval->Decision->Action
       ├── strategy_selector (10策略+快速模拟)        [Phase 3]
       │    +-- 5D向量->余弦相似度->Top-3模拟
       └── task_planner (DAG+Tarjan循环检测)         [Phase 3]
            +-- AND/OR/LEAF节点->自动快照

认知审计 (独立于主循环):
  +-- capsule_auditor.run_integrity_check()         [Audit#006, 启动时]
  +-- capsule_hot_reloader.check_for_changes()      [Audit#010, 60s轮询]
`

## 三、接口协议层 (_cognitive_interfaces.py, 实际520行)

**3个 Protocol**：CognitiveModule (initialize/process/health/get_metrics/module_id/shutdown)、StateChangeSubscriber (on_state_transition)、AuditSink (write/health)

**3个 DataClass**：CognitiveResult (phase/success/confidence/error_code/error_msg)、StateDelta、AuditEntry

**20个错误码**：6段——0xxx协调(5码)、1xxx记忆(6码)、2xxx决策(5码)、3xxx策略(4码)、4xxx规划(3码)、5xxx审计(1码)

设计决策：@runtime_checkable Protocol 支持结构子类型，模块无需显式继承；api_version 属性作为版本兼容标记。

**实际差异**（vs 原始规划）：Protocol 从规划5个精简到3个实际；行数从240行膨胀到520行（错误码注册表+DataClass序列化）。

## 四、三层记忆皮层 (_memory_cortex.py, 实际942行)

| 层级 | 存储 | 容量 | 持久化 |
|------|------|------|--------|
| WM | deque内存 | 50条 | 否(会话级) |
| STM | SQLite(WAL模式) | 1,000条 | 是 |
| LTM | 文件系统 | ∞ | 是 |

**检索评分**：score = 0.4 * keyword_sim + 0.3 * importance + 0.3 * recency

**遗忘策略**：L0→L1→L2→L3→L4 五级降级 + LLM压缩摘要写入LTM，触发条件 score<0.2 且 STM>1000，LLM预算≤1000 tokens/次，频率≤1次/5分钟

**实际差异**：STM使用SQLite非JSON、评分使用keyword_sim而非emb_similarity（无向量嵌入依赖）

## 五、认知协调器 (_cognitive_coordinator.py, 实际618行)

- **断路器**：max_failures=5 / reset_timeout=60s，自动熔断→半开→恢复
- **并发控制**：Semaphore(max_concurrent=3)，背压队列(max=50)
- **phase_map**：Phase 1A/1B/2/3 自动注册路由
- **LoggingAuditSink**：模块级审计日志
- 熔断连续3次超时→禁用该模块24小时→写入审计日志

**实际差异**：熔断次数从规划3次提升到5次（减少误熔断）；Semaphore(3) 匹配背压队列(50)

## 六、决策推理链 (_decision_chain.py, 实际958行)

**6步推理链**：Problem → Context → Options → Eval → Decision → Action

- **3次回溯**：置信度不足时回溯前一步，is_hypothesis=True 隔离，confidence_cap -= 0.1/次
- **LLM探针**：专用 ThreadPoolExecutor(1线程)，8s超时（非规划5s），直接API调用（绕过 _qwen_harness 链）
- **护栏模式**：关键决策自动触发审批
- **wall-clock timeout**：实际8s（规划10s）

## 七、策略选择器 (_strategy_selector.py, 实际472行)

10个预定义策略（保守/激进/均衡/防御/探索/惯性/反转/动量/套利/对冲），5D状态向量（volatility/trend_strength/sentiment/liquidity/risk_appetite），余弦相似度排序→Top-3快速模拟（得分+风险+容量预估），护栏模式下高风险策略要求确认。

纯逻辑，零LLM依赖。

## 八、DAG任务规划器 (_task_planner.py, 实际699行)

DAG任务树 AND/OR/LEAF 节点，Tarjan循环检测，pause/resume/cancel 全生命周期，自动快照（每5分钟持久化）。

纯逻辑，零LLM依赖。

## 九、认知审计系统 (_cognitive_audit.py, 实际599行)

- **Audit#006**：CapsuleAuditor.run_integrity_check() 启动时验证 capsule_manifest.json vs 文件系统（36/36胶囊，子串匹配处理4个名称差异）
- **Audit#010**：CapsuleHotReloader 60s轮询 manifest version/updated 变化 → 触发 _load_startup_knowledge()

## 十、测试结果

| 模块 | 测试数 | 通过 |
|------|--------|------|
| Phase 1A (接口+记忆) | 42 | 42/42 |
| Phase 1B (协调器) | 32 | 32/32 |
| Phase 2 (决策链) | 47 | 47/47 |
| Phase 3 (策略选择器) | 92 | 92/92 |
| Phase 3 (任务规划器) | 92 | 92/92 |
| 集成测试 (Audit#006+#010+全链) | 47 | 47/47 |

## 十一、关键设计决策

1. **Phase 2 LLM 使用直接API调用**（非 _qwen_harness fallback链），避免3主机×4模型超时累积
2. **Phase 3 纯逻辑零LLM** — 策略选择用启发式+余弦相似度，任务规划用纯DAG
3. **STM SQLite WAL模式**（非JSON），支持并发读写
4. **feature flag 默认关闭**（cognitive_enhancements_enabled: false），operator手动启用
5. **审计独立于主循环** — Audit#006启动时运行、Audit#010 60s轮询，不阻塞认知循环
