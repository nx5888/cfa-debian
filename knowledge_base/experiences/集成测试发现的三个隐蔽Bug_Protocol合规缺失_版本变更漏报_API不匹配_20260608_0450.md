# 集成测试发现的三个隐蔽Bug — Protocol合规 + 版本变更检测缺失 + API不匹配

> **归档时间**: 2026-06-08 04:50
> **重要性**: high
> **标签**: 集成测试, bug修复, Protocol合规, 审计系统, 认知协调器, has_changes, health
> **摘要**: 全认知链路集成测试 (Phase 1A/1B/2/3 + Audit#006/#010) 过程中发现的3个隐蔽Bug及其修复过程

---

## 背景

在 Phase 3 (_strategy_selector.py + _task_planner.py) 完成 standalone 测试 (92/92 通过) 后，执行全链路集成测试 (47项) 时发现了3个交叉模块的隐蔽 Bug。

## Bug #1: `has_changes` 版本变更漏报

**模块**: `_cognitive_audit.py` → `CapsuleHotReloader.check_for_changes()`

**表现**: 模拟 capsule_manifest.json 版本从 1.1 → 1.2 后，`diff.has_changes` 始终为 `False`，热重载不触发。

**根因**:
```python
# 问题代码
diff.has_changes = bool(
    diff.added or diff.removed or diff.level_changes or diff.dependency_changes
)
# 只检查了条目级变更，完全忽略了 version_changed 和 time_changed
```

**修复**:
```python
diff.has_changes = bool(
    version_changed or time_changed
    or diff.added or diff.removed
    or diff.level_changes or diff.dependency_changes
)
```

**教训**: 布尔聚合时所有可能的变更条件都必须纳入。只聚合"结构变更"忽略"元数据变更"是逻辑覆盖不全。

**影响范围**: 如果 manifest 版本号更新但条目内容不变，热重载器完全不会响应。

## Bug #2: `health()` Protocol 合规缺失

**模块**: `_strategy_selector.py` (CogStrategySelector) + `_task_planner.py` (CogTaskPlanner)

**表现**: `CognitiveCoordinator.run_cycle()` 调用 `module.health()` 时抛出 `AttributeError: 'CognitiveStrategySelector' object has no attribute 'health'`

**根因**: `CognitiveModule` Protocol 要求实现 `health()` 方法，但 Phase 3 的 adapter 类只实现了 `process()`, `get_metrics()`, `set_guard_mode()`, `shutdown()`，遗漏了 `health()`。

**修复**: 在两个 adapter 类中添加：
```python
def health(self) -> bool:
    return (
        self._selector._initialized
        and not self._selector._shutdown_flag
    )
```

**教训**: 实现 Protocol 时应系统性地逐项核对所有必需方法，不能凭经验只实现"看起来需要的方法"。Protocol 是一个合约，少一个方法就导致运行时崩溃。

**影响范围**: Phase 3 模块完全无法通过协调器启动，也无法与其他模块协同工作。

## Bug #3: Coordinator API 方法名不匹配

**模块**: `_cache/_test_integration_audit.py`

**表现**: `coordinator.process(state)` 抛出 `AttributeError: 'CognitiveCoordinator' object has no attribute 'process'`

**根因**: 测试代码使用了错误的 API 名称 `process()`，实际方法是 `run_cycle()`。

**修复**: 测试代码 `process()` → `run_cycle()`

**教训**: 编写测试时应先确认目标模块的实际公共 API。认知协调器的方法是 `run_cycle()`（遵循认知循环术语），不是 `process()`（通用术语）。

## 模式总结

| Bug 类型 | 发现方式 | 修复时间 | 预防措施 |
|----------|----------|----------|----------|
| 逻辑覆盖不全 (has_changes) | 集成测试 | 2分钟 | 布尔聚合检查所有条件 |
| Protocol 合规缺失 (health) | 集成测试 | 2分钟 | Protocol 方法逐项核对清单 |
| API 名称错误 (process→run_cycle) | 集成测试 | 1分钟 | 测试前查阅模块文档 |

**核心教训**: Phase 1-3 各自的 standalone 测试 213/213 全部通过，但交叉模块集成测试才暴露了上述3个Bug。**Standalone 通过 ≠ 集成可用**。协议合规、API 一致性、布尔逻辑覆盖这些跨模块问题只能在集成测试中暴露。

---

## 附: 全链路集成测试最终结果

```
PASS=47  FAIL=0  TOTAL=47 ✅

Audit#006 Check:         12 ✅
Audit#010 Hot Reloader:  10 ✅
Audit#010 Version Change: 5 ✅
Startup Integrity:        2 ✅
Coordinator Full Chain:   5 ✅
Coordinator Empty:        2 ✅
WriteIntent Audit:        2 ✅
CognitiveResult Protocol: 6 ✅
Audit#006 With Signer:    2 ✅
```
