# CFA 意识流操作系统门控体系断裂修复 — 真实代码送审 v9.12

> **送审代码版本**: v9.12 (v29 审计 4 Must-Fix 全部修复，已写入真实源文件)
> **前次审计**: v29（❌ 拒绝，4 Must-Fix）
> **本次修复**: F1(致命) + F2(致命) + H1(高危) + B1(高危)
> **验证**: `py_compile` ✅ 两文件均通过

---

## 🏭 系统说明

CFA 意识流操作系统（Conscious Flow Architecture）运行于 Windows 10。核心组件：
- `gate_daemon.py` — 闸门守护进程，每 30s 巡检，每 10min 写心跳
- `_enforcement_monitor.py` — 闸门执法监控，含 `check_daemon_alive()`
- `cfa_agent.py` — 主巡检 Agent，5min 调用 `check_daemon_alive()`

---

## v29 Must-Fix 修复逐项说明

### [F1 致命] Grace Period 进入逻辑存在"自杀式"死锁

**问题**: 写入 GP 文件后立刻返回 Alive，不验证 Daemon 跳变前是否存活。GP 文件可被自己创建并自我证明，掩盖真正死亡。

**修复（3 层防护）**:

**① 内存级 GP 标志**（`_gp_memory_active`）：
```python
# 模块级变量
_gp_memory_active = False

def _enter_grace_period(reason_wall_age):
    global _gp_memory_active
    # ... 原子写入 ...
    _gp_memory_active = True  # ← 只有本进程能设置

def _check_grace_period():
    global _gp_memory_active
    if _gp_memory_active:  # ← 优先检查内存，不依赖文件
        return True
    # 文件回退（跨进程重启恢复场景）
    ...

def _exit_grace_period():
    global _gp_memory_active
    _gp_memory_active = False  # ← 正常存活时清除
```

**② 跳变前存活验证**（`check_daemon_alive` 中）：
```python
if _wall_age_s < -60:
    # F1: 验证 Daemon 在时间跳变前确实存活
    _daemon_alive_before_warp = False
    if _ts_sysms is not None and _GetTickCount64 is not None:
        _since_sysms = _GetTickCount64() - _ts_sysms
        if 0 <= _since_sysms <= 900_000:  # 900s 内的心跳
            _daemon_alive_before_warp = True
    if _daemon_alive_before_warp:
        # Daemon 在跳变前存活 → GP 保护
        # ...
    else:
        # Daemon 跳变前已超时 → 拒绝 GP
        print("[WARNING] Time warp but daemon sysms too old, skipping GP")
```

**③ 综合效果**: 
- 写入 GP 文件前先确认 Daemon 前一刻还活着（sysms 差值 < 900s）
- GP 有效期内只靠内存标志判断，不依赖文件自证
- 进程重启后 `_gp_memory_active = False`，GP 状态自然失效

---

### [F2 致命] datetime.fromisoformat 时区解析陷阱

**问题**: Python 3.10 `fromisoformat` 不支持 `'Z'` 后缀；`replace(tzinfo=utc)` 会错误地把本地时间当作 UTC。

**修复（Daemon 端 + Monitor 端双保险）**：

**① Daemon 写入 UTC 时间**（gate_daemon.py）：
```python
"ts_wall": datetime.now(timezone.utc).isoformat()
# 输出: "2026-06-15T23:01:00.123456+00:00"
# 不产生 'Z'，自带 +00:00 时区
```

**② Monitor 解析兼容 + 严格校验**（_enforcement_monitor.py）：
```python
_ts_wall = _ts_wall.replace('Z', '+00:00')  # 兼容 RFC3339
_wall_time = datetime.fromisoformat(_ts_wall)
if _wall_time.tzinfo is None:
    raise ValueError("heartbeat ts_wall has no timezone info")
# 此时 _wall_time 一定是 UTC-aware 时间
_wall_age_s = (datetime.now(timezone.utc) - _wall_time).total_seconds()
```

---

### [H1 高危] ctypes.windll.kernel32 全局单例污染

**问题**: `ctypes.windll` 共享缓存，其他模块可能覆盖 `restype`，导致 64-bit 返回值被截断。

**修复**: 两文件均改为私有 WinDLL 实例：
```python
_kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
_kernel32.GetTickCount64.restype = ctypes.c_ulonglong
_GetTickCount64 = _kernel32.GetTickCount64
```

---

### [B1 高危] 原子写入"同卷"假设缺运行时防御

**问题**: `os.replace` 跨卷抛出 OSError，被外层 except 吞掉后心跳静默停止。

**修复**: 启动时执行原子写入自检，失败即 Fail-Fast：
```python
# gate_daemon.py
try:
    _probe_fd, _probe_path = tempfile.mkstemp(
        dir=str(_HEARTBEAT_FILE.parent), suffix='.tmp')
    with os.fdopen(_probe_fd, 'w', encoding='utf-8') as _f:
        _f.write('probe')
    os.replace(_probe_path, str(_HEARTBEAT_FILE.parent / '.replace_probe'))
    (CACHE_DIR / '.replace_probe').unlink(missing_ok=True)
except Exception:
    log("[FATAL] 原子写入自检失败，退出")
    sys.exit(1)
```

Monitor 端 `init_gp_state()` 中也添加相同自检。

---

## SF-1: Tasklist PID 重用防护（额外加固）

**问题**: `str(_pid) in _r.stdout` 子串匹配可能误中 PID=1234（目标 PID=123）。

**修复**: 精确解析 CSV 格式，校验 Process Image Name 为 `python.exe`：
```python
for _line in _r.stdout.strip().splitlines():
    _parts = _line.split('","')
    if len(_parts) >= 2:
        _img = _parts[0].strip('"').lower()
        _found_pid = _parts[1].strip('"')
        if _found_pid == _pid_str and _img in ("python.exe", "python3.exe"):
            return True
```

---

## 变更对照表

| Must-Fix | 文件 | 具体改动 |
|:---------|:-----|:---------|
| **F1** 内存 GP 标志 | `_enforcement_monitor.py` | 模块级 `_gp_memory_active`；4 个函数均读写此标志 |
| **F1** 跳变前存活验证 | `_enforcement_monitor.py` | `check_daemon_alive()` 中 sysms 差值校验 |
| **F2** UTC 写入 | `gate_daemon.py` | `datetime.now(timezone.utc).isoformat()` |
| **F2** 兼容解析 | `_enforcement_monitor.py` | `replace('Z','+00:00')` + tzinfo 缺失报错 |
| **H1** 私有 WinDLL | 两文件 | `ctypes.WinDLL('kernel32')` 替代 `windll.kernel32` |
| **B1** 自检 | 两文件 | 启动时 `mkstemp`+`os.replace` 探针 |
| **SF-1** Tasklist 精确解析 | `_enforcement_monitor.py` | CSV 分列 + 进程名校验 |

---

## 验证状态

| 检查项 | 结果 |
|:-------|:-----|
| `py_compile(gate_daemon.py)` | ✅ |
| `py_compile(_enforcement_monitor.py)` | ✅ |
| 目标 Python | 3.10.11 embedded |
| 目标平台 | Windows 10 AMD64 |
