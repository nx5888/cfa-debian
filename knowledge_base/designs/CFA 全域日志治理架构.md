# CFA 全域日志治理架构

> **归档时间**: 2026-06-10 13:10
> **重要性**: critical
> **标签**: 日志治理, 遗忘机制, 资源治理, 系统架构, WriteIntent, 轮转归档
> **摘要**: CFA 所有日志文件的统一遗忘机制——短期轮转 + 远期归档清理，防止任何日志无限增长阻塞系统

---

## 问题背景

CFA 系统运行过程中会产生大量日志文件，这些文件缺乏统一的增长控制机制：

| 问题 | 表现 | 后果 |
|------|------|------|
| 单文件无限增长 | `write_intent_audit.log` 达 48MB/6万条 | 启动时全文件扫描 O(n)，阻塞 Agent 初始化 |
| 组件各自为政 | 每个模块写自己的日志，无统一轮转 | 16 个日志文件散落各处，各自增长 |
| 无远期遗忘 | 日志只追加不清理 | 磁盘空间持续消耗，冷数据无意义保留 |
| 链式哈希特殊要求 | WriteIntent 需要保持链连续性 | 普通轮转会破坏哈希链 |

## 设计原则

### 三级遗忘体系

```
短期（Active）        中期（Archive）         远期（Forget）
   │                      │                      │
   ▼                      ▼                      ▼
当前日志文件 ──超限──→ 归档文件 ──超期──→ 删除
  < 5MB               保留 ≤30天             >30天
                       保留 ≤14个             >14个
```

### 统一治理循环

所有资源（日志/向量库/源文件/备份）共享同一治理线程，每 30 分钟巡检一次：

```
治理循环（每 30 分钟）
  ├── check_vector_db_quota()    # 向量库：超 8 万条触发清理
  ├── governance_backup_vector_db() # 备份：超 7 天间隔执行
  └── rotate_cfa_logs()         # 日志：超 5MB 轮转 + 归档清理
```

## 实现细节

### 1. 日志注册表 (`_resource_governance.py` → `_LOG_REGISTRY`)

统一登记所有已知日志文件，每项包含路径、描述、是否链式哈希：

```python
_LOG_REGISTRY = [
    ("_cache/write_intent_audit.log",   "WriteIntent审计日志", True),
    ("tools/logs/gui_server.log",      "GUI服务器日志",      False),
    ("rts_core/debug.log",             "RTS调试日志",        False),
    ("rts_core/signals.log",           "RTS信号日志",        False),
    ("signals.log",                    "Agent信号日志",      False),
    ("tools/cnx_chroma.log",           "ChromaDB日志",       False),
    ("tools/qwenpaw.log",              "QwenPaw日志",        False),
    ("logs/self_observation.log",      "自我观察日志",       False),
    ("logs/rts_parse_errors.log",      "RTS解析错误日志",    False),
    ("logs/knowledge_archive.log",     "知识归档日志",       False),
    ("_cache/gui_err.log",             "GUI stderr缓存",     False),
    ("_cache/gui_out.log",             "GUI stdout缓存",     False),
    ("buffer/_gui_err.log",            "Buffer GUI stderr",  False),
    ("buffer/_gui_err2.log",           "Buffer GUI stderr2", False),
    ("buffer/_gui_out.log",            "Buffer GUI stdout",  False),
    ("buffer/_gui_out2.log",           "Buffer GUI stdout2", False),
]
```

### 2. 轮转机制 (`rotate_cfa_logs`)

```python
def rotate_cfa_logs():
    for path_glob, desc, chain_hash in _LOG_REGISTRY:
        # 1. 检查文件大小是否超限（默认 5MB）
        if fsize < max_bytes:
            _clean_log_archives(file_path)  # 不轮转只清理归档
            continue
        
        # 2. 重命名当前文件 → 归档（带时间戳）
        archive_name = f"{stem}_{YYYYMMDD_HHMMSS}{suffix}"
        os.rename(current, archive)
        file_path.touch()  # 创建新空文件
        
        # 3. 链式哈希日志写 chain anchor
        if chain_hash:
            _log_chain_anchor(archive_name, file_path)
        
        # 4. 清理过期归档
        _clean_log_archives(file_path)
```

### 3. Chain Anchor（链式哈希连续性）

WriteIntent 审计日志使用链式哈希（每条记录包含 `prev_hash`），普通轮转会破坏链连续性。

解决方案：轮转时在新文件首行写入 `__chain_anchor__` 记录：

```
归档文件（旧）                        当前文件（新）
┌──────────────────┐                ┌──────────────────────┐
│ seq=1000,        │                │ seq=1001,            │
│ record_hash=abc  │  ──rename──→  │ operation="__chain_  │
│ ...              │                │   anchor__",          │
│ seq=60678,       │                │ prev_hash=abc,        │
│ record_hash=xyz  │                │ record_hash=def      │
└──────────────────┘                │                      │
                                    │ seq=1002,            │
                                    │ prev_hash=def        │
                                    │ ...                  │
                                    └──────────────────────┘
```

- 归档文件末条 `record_hash` = `xyz`
- 新文件首条 `prev_hash` = `xyz`（Chain anchor）
- 链式哈希跨文件连续，`verify_integrity` 可逐段验证

### 4. 归档清理 (`_clean_log_archives`)

双保险策略：

```python
def _clean_log_archives(file_path):
    # 策略 1：超 30 天 → 删除
    for f in archives:
        if age_days > max_days:
            f.unlink()
    
    # 策略 2：保留最近 14 个 → 超出删旧
    if len(remaining) > max_files:
        for f in remaining[:-max_files]:
            f.unlink()
```

### 5. WriteIntent 内部轮转 (`_write_intent.py`)

WriteIntentLog 类在 `write()` 方法前自动检查文件大小，超限轮转：

```python
def write(self, operation, actor, data=None):
    self._maybe_rotate()  # ← 写入前检查轮转
    # ... 正常写入逻辑
```

这意味着即使 GUI 治理线程未启动，WriteIntent 自身也会保持文件可控。

### 6. `_read_state()` 优化

`_read_state()` 从"全文件逐行扫描"改为"只读末尾 8KB"：

```python
def _read_state(self):
    file_size = self.audit_file.stat().st_size
    chunk_size = min(8192, file_size)
    with open(self.audit_file, 'rb') as f:
        f.seek(file_size - chunk_size)
        tail = f.read(chunk_size)
        # 从末尾找到最后一个完整 JSON 行
        # 解析 seq 和 record_hash
    return seq + 1, last_hash
```

效果：48MB 文件扫描从 ~10 秒降至 0.001 秒。

## 配置项

遗忘机制的所有阈值集中在 `_resource_governance.py` 的 `QUOTAS` 字典：

```python
QUOTAS = {
    # ── 向量库 ──
    "vector_db_max_records": 100_000,      # 硬上限 10 万条
    "vector_db_clean_trigger": 80_000,     # 触发线 8 万条
    "signal_history_max_age_days": 30,     # 量化源数据保留 30 天
    "frozen_signals_max_age_days": 90,     # 固化信号保留 90 天
    
    # ── 备份 ──
    "backup_max_age_days": 14,             # 备份保留 14 天
    "backup_min_interval_hours": 168,      # 备份最小间隔 7 天
    
    # ── 日志 ──
    "log_max_size_mb": 5,                  # 单文件超 5MB 轮转
    "log_archive_max_files": 14,           # 保留最近 14 个归档
    "log_archive_max_days": 30,            # 归档保留 30 天
    "log_chain_hash": True,                # WriteIntent 写 chain anchor
}
```

## 文件修改清单

| 文件 | 改动 |
|------|------|
| `_memory_/tools/_write_intent.py` | 新增 `_maybe_rotate()`, `_cleanup_archives()`, 优化 `_read_state()` 尾读 8KB |
| `_memory_/tools/_resource_governance.py` | 新增 `rotate_cfa_logs()`, `_log_chain_anchor()`, `_clean_log_archives()`, 注册 `_LOG_REGISTRY` 16 类日志 |
| `_memory_/tools/_gui_server.py` | 资源治理后台线程新增 `rotate_cfa_logs()` 调用（启动+每 30 分钟） |

## 验证

### 启动速度
```
WriteIntentLog init: 0.000s  (原 ≈10s)
rotate_cfa_logs():   0.016s  (16 类日志扫描)
```

### 链式哈希连续性
```
归档文件末条: seq=60678, record_hash=95b17338a6aa...
新文件首条:   seq=60679, operation=__chain_anchor__, prev_hash=95b17338a6aa...
新文件次条:   seq=60680, prev_hash=b682673d93dc... (anchor 的 record_hash)
```

### 归档清理验证
```
write_intent_audit_20260610_130039.log → 48MB 已归档
write_intent_audit.log                → 1.8KB 活跃文件
```

## 未来扩展

1. **跨文件链式验证**：`verify_integrity()` 当前只验证单文件，未来可扩展为跨所有归档文件的完整链验证
2. **日志分类归档**：目前所有日志统一轮转，未来可按重要性分级（ERROR 日志保留更久）
3. **治理面板**：在 GUI 中添加日志治理状态页，展示各日志当前大小、归档数、下次轮转时间
