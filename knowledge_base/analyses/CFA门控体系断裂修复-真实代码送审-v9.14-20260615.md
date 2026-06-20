# CFA 意识流操作系统门控体系断裂修复 — 真实代码送审 v9.14

> **送审代码版本**: v9.14 (v31 有条件批准，1 Must-Fix 已验证 + 3 Should-Fix 已修)
> **前次审计**: v31（⚠️ 有条件批准）
> **本次**: Must-Fix #1 验证通过 + Should-Fix #1/#2/#3 代码修复
> **验证**: `py_compile` ✅ 两文件均通过

---

## Must-Fix #1: TickCount 基准一致性验证 ✅ 通过

**验证结果**: `gate_daemon.py:690` 确认 `_ts_sysms` 数据源：
```python
"ts_sysms": _GetTickCount64() if _GetTickCount64 else None,
```

其中 `_GetTickCount64` 的定义为：
```python
_kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
_kernel32.GetTickCount64.restype = ctypes.c_ulonglong
_GetTickCount64 = _kernel32.GetTickCount64
```

**结论**: Daemon 和 Monitor 使用完全相同的 `GetTickCount64` 源，基准一致。已添加显式契约注释：
```python
# CONTRACT: ts_sysms MUST be GetTickCount64().
# Monitor (_enforcement_monitor.py) depends on identical clock source
# for cross-process monotonic comparison.
```

---

## 3 Should-Fix 修复

### Should-Fix #1: CODEPAGE — 移除硬编码 gbk

**改动**: `_check_daemon_tasklist()` 中去掉 `encoding='gbk'`，由 Python locale 自动检测：
```python
_r = subprocess.run(
    ['tasklist', '/FI', f'PID eq {_pid}', '/NH', '/FO', 'CSV'],
    capture_output=True, text=True, timeout=3,
    errors='replace'  # 不再硬编码 gbk
)
```

### Should-Fix #2: GP-TUNING — 绝对上限 600s → 660s

**改动**: `_check_grace_period()` 中 GP 硬上限调整为 660s（心跳周期 600s + 60s buffer）：
```python
if _gp_duration_wall > 660:  # 11 分钟绝对上限
```

### Should-Fix #3: CLEANUP — 临时文件不残留

**改动**: B2 探针循环中增加 `finally` 块清理临时文件。核心改进：`_probe_fd = -1` 转移时机调整至 `with os.fdopen` 块内第一行，确保 `_f.write()` 抛出异常时 `finally` 不会 double-close。

---

## 变更总结

| 审计项 | 文件 | 改了什么 |
|:-------|:-----|:---------|
| Must-Fix #1: 验证 | `gate_daemon.py:690` | ✅ 源确认 + 契约注释 |
| SF #1: CODEPAGE | `_enforcement_monitor.py` | `encoding='gbk'` → 自动检测 |
| SF #2: GP-TUNING | `_enforcement_monitor.py` | `600s` → `660s` |
| SF #3: CLEANUP | 两文件 | `finally` 清理 + fd 转移时机修正 |

**总计**: ~20 行修改  
**验证**: `py_compile` ✅ 

---

## 批准条件

v31 审计结论为**有条件批准**，条件为 Must-Fix #1 验证。现已验证通过并完成全部 Should-Fix 修复。**请确认是否可批准上线。**
