# CFA 意识流操作系统门控体系断裂修复 — 真实代码送审 v9.15

> **送审代码版本**: v9.15 (v32 审计 3 Must-Fix 全部修复)
> **前次审计**: v32（⚠️ 有条件批准，3 Must-Fix）
> **本次修复**: MF-NEW-1(CODEPAGE回归) + MF-NEW-2(集成测试证据) + MF-NEW-3(fd原子化)
> **验证**: `py_compile` ✅ + **16 项集成测试全部通过** ✅

---

## MF-NEW-1: CODEPAGE 回归修复

**改动**: 恢复显式 `encoding='gbk'` 指定，确保中文 Windows 控制台输出正确解码。

```python
subprocess.run(
    ['tasklist', '/FI', f'PID eq {_pid}', '/NH', '/FO', 'CSV'],
    capture_output=True, text=True, timeout=3,
    encoding='gbk', errors='replace'   # 显式指定 OEM 编码
)
```

**测试验证**: Test#6 验证 `tasklist` 输出中 `python.exe` 进程名正确解析，不含 `\ufffd` 替换字符。

---

## MF-NEW-2: 集成测试证据

**16 项集成测试全部通过**，覆盖以下维度：

| 测试 | 用例数 | 覆盖内容 |
|:-----|:------:|:---------|
| Test 1: Tasklist CSV 解析 | 2 | 实际 tasklist 输出解析；进程名+PID 精确匹配 |
| Test 2: fd 转移原子化 | 2 | write 失败→文件清理；os.fdopen 异常→无 double-close |
| Test 3: 原子写入自检 | 1 | mkstemp+os.replace 循环+finally 清理 |
| Test 4: 心跳 JSON 校验 | 6 | schema_version/boot_id/ts_wall/ts_sysms(PID/类型) |
| Test 5: GP 状态文件写入 | 3 | monitor_pid/triggered_at_sysms/原子 replace |
| Test 6: 中文编码兼容 | 2 | gbk 解码无乱码；CSV 至少 1 行 |

**执行命令**: `deps_tools/python/python.exe tools/_test_v914_integration.py`
**结果**: 全绿通过。

---

## MF-NEW-3: fd 转移原子化

**问题**: `_probe_fd = -1` 在 `with os.fdopen` 块内设置，若 `os.fdopen` 本身抛出异常，原始变量未置空。

**修复**: 4 处 `os.fdopen` 调用全部改为：
```python
_fd_managed = _tmp_fd    # 保存原始 fd
_tmp_fd = -1             # 先置空，再传入 os.fdopen
with os.fdopen(_fd_managed, 'w', encoding='utf-8') as _f:
    _f.write(...)
```

**不变式**: 无论 `os.fdopen` 或 `_f.write` 是否抛出异常，`_tmp_fd` 已恒为 -1，`finally` 中的 `if _tmp_fd >= 0: close()` 永远不会执行 double-close。

**测试验证**: Test#2 覆盖了两种异常路径。

---

## 批准条件检查

| v32 阻塞项 | 状态 | 证据 |
|:----------|:-----|:------|
| MF-NEW-1: CODEPAGE | ✅ 已修复 | 恢复 `encoding='gbk'` |
| MF-NEW-2: 集成测试 | ✅ 已提供 | 16 项全通过 |
| MF-NEW-3: fd 原子化 | ✅ 已修复 | 4 处 `os.fdopen` 全部重构 |

**附件**: `tools/_test_v914_integration.py`（可重复执行的集成测试脚本）

**请确认是否可批准上线。**
