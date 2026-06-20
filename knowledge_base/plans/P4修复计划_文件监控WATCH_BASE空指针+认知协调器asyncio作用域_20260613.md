# P4 维修计划：文件监控WATCH_BASE空指针 + 认知协调器中asyncio作用域

## 背景

启动日志中暴露两个代码缺陷：

1. `_file_watcher.py:87` — `WATCH_BASE` 模块变量始终为 `None`，`os.path.exists(None)` 抛 TypeError
2. `cfa_agent.py:1038` — `asyncio.run()` 调用处未引入 `import asyncio`，抛 `local variable 'asyncio' referenced before assignment`

## Bug 1: `_file_watcher.py` — WATCH_BASE 为 None

### 根因
- `WATCH_BASE = None` 在模块级定义（line 106）
- `KnowledgeFileWatcher.__init__()` 和 `.start()` 都未将 `self.watch_path` 赋值给模块级 `WATCH_BASE`
- 因此 `WATCH_BASE` 永远为 `None`
- 文件变更事件 → `_handle()` line 87 → `os.path.exists(None)` → TypeError

### 修复方案（2处修改）

**① 在 `KnowledgeFileWatcher.__init__()` 中设置 WATCH_BASE：**
```python
def __init__(self, watch_path: str, alert_callback=None):
    global WATCH_BASE
    WATCH_BASE = watch_path
```
注意：line 115 重复赋值 `self.handler`（line 114 赋值后被 line 116 覆盖），需删除 line 115 的冗余初始化。

**② `_handle()` line 87 加强防御：**
```python
rel = os.path.relpath(src, WATCH_BASE) if WATCH_BASE and os.path.exists(WATCH_BASE) else src
```

## Bug 2: `cfa_agent.py` — asyncio 未引入

### 根因
- 第 1038 行 `self._cognitive_coordinator = asyncio.run(...)` 
- 所在函数没有局部 `import asyncio`
- 文件中其他 `asyncio.run()` 调用（如 line 796、823、1059、1080）都各自有局部 `import asyncio`
- 唯独 1038 行所在的函数块没有

### 修复方案（1处修改）
在第 1037 行前加 `import asyncio`：
```python
try:
    import asyncio  # ← 新增
    from _cognitive_coordinator import create_coordinator
    self._cognitive_coordinator = asyncio.run(...)
```

## 风险评级
- 影响范围：小（仅单元级）
- 回滚方式：单行 revert
- 不需要千问审核

## 验证计划（P1-P7）
P1: py_compile 通过
P2: 启动后无 TypeError（文件监控事件触发验证）
P3: 启动后无 "认知协调器初始化失败" WARNING
P4: `_file_watcher.py` 有文件变更 → WATCH_BASE 正确解析
P5: `KnowledgeFileWatcher.__init__()` 无冗余 handler 赋值
P6: cfa_agent.py CognitiveCoordinator 正常初始化（或静默未启用）
P7: 全量 py_compile + git diff
