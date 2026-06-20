# CFA 意识流操作系统门控体系断裂修复 — 真实代码送审

> **送审代码版本**: v9.11-real-code
> **送审时间**: 2026-06-15
> **前次审计**: v28（❌ 拒绝，原因：伪代码存在定义缺失、资源泄漏等问题）
> **本次改进**: 全部代码已写入真实源文件并通过 `py_compile` 语法验证

---

## 🏭 系统说明

CFA 意识流操作系统（Conscious Flow Architecture）运行于 Windows 10。核心组件：
- `gate_daemon.py` — 闸门守护进程，每 30s 巡检红线/启动协议，每 10min 写心跳
- `_enforcement_monitor.py` — 闸门执法监控，G-E1~G-E7 状态检查
- `cfa_agent.py` — 主巡检 Agent，5min 调用一次 `check_daemon_alive()`

---

## 本次代码变更概览

| 文件 | 变更类型 | 行数 | 说明 |
|:----|:---------|:----:|:-----|
| `gate_daemon.py` | 新增模块级 | ~18 行 | `_GetTickCount64` 加载、`_BOOT_ID`、`_HEARTBEAT_FILE`、启动时清理 |
| `gate_daemon.py` | 修改心跳块 | ~28 行 | 原 `record_run` 保留，增加原子写入 JSON 心跳文件 |
| `_enforcement_monitor.py` | 新增模块级 | ~16 行 | `_GetTickCount64` 加载、`_GP_FILE` 初始化 |
| `_enforcement_monitor.py` | 新增函数 | ~120 行 | `init_gp_state()`、`_enter_grace_period()`、`_check_grace_period()`、`_exit_grace_period()`、`check_daemon_alive()`、`_check_daemon_tasklist()` |

**总计**: ~182 行新增代码  
**验证**: `py_compile` ✅ 语法无错误

---

## 变更加载位置（精确行号）

### gate_daemon.py 变更

**① 导入新增**（L25-L27）：
```python
import ctypes
import tempfile
import uuid as _uuid
```

**② 模块级配置**（L43-L60）：
```python
# ── v9.11: 系统级单调时钟（跨进程）──
_GetTickCount64 = None
try:
    if sys.platform == 'win32':
        _kernel32 = ctypes.windll.kernel32
        _kernel32.GetTickCount64.restype = ctypes.c_ulonglong
        _GetTickCount64 = _kernel32.GetTickCount64
except Exception:
    pass

# ── v9.11: 心跳文件配置 ──
_BOOT_ID = _uuid.uuid4().hex  # 进程级 BootID，随进程重启变化
_HEARTBEAT_FILE = CACHE_DIR / "daemon_heartbeat.json"

# 启动时清理上次残留临时文件
try:
    for _residual in CACHE_DIR.glob("daemon_heartbeat*.tmp"):
        _residual.unlink()
except Exception:
    pass
```

**③ 心跳写入块**（daemon_loop 内，L651-L694）：
```python
            # 元监控心跳：每 HEARTBEAT_INTERVAL 秒记录一次（证明进程存活）
            if time.time() - _last_heartbeat_ts >= HEARTBEAT_INTERVAL:
                # 1. Meta-monitor record (existing)
                try:
                    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
                    from _meta_monitor import record_run
                    record_run("gate_daemon")
                except Exception:
                    pass
                # 2. v9.11: 原子写入心跳 JSON（供 _enforcement_monitor.check_daemon_alive 使用）
                try:
                    _hb_data = json.dumps({
                        "ts_wall": datetime.now().isoformat(),
                        "ts_sysms": _GetTickCount64() if _GetTickCount64 else None,
                        "boot_id": _BOOT_ID,
                        "pid": os.getpid(),
                        "schema_version": 1,
                    })
                    _HEARTBEAT_FILE.parent.mkdir(parents=True, exist_ok=True)
                    _tmp_fd = -1
                    _tmp_path = None
                    try:
                        _tmp_fd, _tmp_path = tempfile.mkstemp(
                            dir=str(_HEARTBEAT_FILE.parent), suffix='.tmp')
                        with os.fdopen(_tmp_fd, 'w', encoding='utf-8') as _f:
                            _f.write(_hb_data)
                        _tmp_fd = -1  # fd 已由 os.fdopen 管理并关闭
                        os.replace(_tmp_path, str(_HEARTBEAT_FILE))
                    except Exception:
                        if _tmp_path is not None:
                            try:
                                os.unlink(_tmp_path)
                            except Exception:
                                pass
                        raise
                    finally:
                        if _tmp_fd >= 0:
                            try:
                                os.close(_tmp_fd)
                            except Exception:
                                pass
                except Exception as e:
                    log(f"[DAEMON] Heartbeat JSON write failed: {e}")
                _last_heartbeat_ts = time.time()
```

### _enforcement_monitor.py 变更

**① 导入新增**（L1）：
```python
import os, sys, json, hashlib, glob, subprocess, time, shutil, ctypes, tempfile
from datetime import datetime, timezone
```

**② 模块级新增**（L30-L46）：
```python
# ── v9.11: 系统级单调时钟（跨进程）──
_GetTickCount64 = None
try:
    if sys.platform == 'win32':
        _kernel32 = ctypes.windll.kernel32
        _kernel32.GetTickCount64.restype = ctypes.c_ulonglong
        _GetTickCount64 = _kernel32.GetTickCount64
except Exception:
    pass

# ── v9.11: Grace Period 状态文件路径（由 init_gp_state 初始化）──
_GP_FILE = None
```

**③ Grace Period 管理函数 + check_daemon_alive**（L48-L193）：
```python
def init_gp_state():
    """初始化 Grace Period 状态文件路径；启动时清理残留"""
    global _GP_FILE
    _GP_FILE = CACHE / ".grace_period.json"
    _GP_FILE.parent.mkdir(parents=True, exist_ok=True)
    # 启动时无条件清理残留（GP 是瞬态保护，不跨进程生存期）
    try:
        if _GP_FILE.exists():
            _GP_FILE.unlink()
    except Exception:
        pass


def _enter_grace_period(reason_wall_age):
    """原子写入 GP 状态。使用 GetTickCount64 计时，与 wall-clock 解耦。"""
    _data = json.dumps({
        "triggered_at_sysms": _GetTickCount64() if _GetTickCount64 else 0,
        "reason": f"time_warp wall_age={reason_wall_age:.0f}s",
        "monitor_pid": os.getpid(),
    })
    _tmp_fd = -1
    _tmp_path = None
    try:
        _tmp_fd, _tmp_path = tempfile.mkstemp(
            dir=str(_GP_FILE.parent), suffix='.tmp')
        with os.fdopen(_tmp_fd, 'w', encoding='utf-8') as _f:
            _f.write(_data)
        _tmp_fd = -1  # fd 已由 os.fdopen 管理并关闭
        os.replace(_tmp_path, str(_GP_FILE))
    except Exception:
        if _tmp_path is not None:
            try:
                os.unlink(_tmp_path)
            except Exception:
                pass
        raise
    finally:
        if _tmp_fd >= 0:
            try:
                os.close(_tmp_fd)
            except Exception:
                pass


def _check_grace_period():
    """GP 是否有效？使用系统级 GetTickCount64（与 wall-clock 完全解耦）"""
    if _GP_FILE is None or not _GP_FILE.exists():
        return False
    try:
        _gp = json.loads(_GP_FILE.read_text("utf-8"))
        # 校验 monitor_pid：不是当前进程则视为脏数据
        if _gp.get("monitor_pid") != os.getpid():
            try:
                _GP_FILE.unlink()
            except Exception:
                pass
            return False
        _start_sysms = _gp.get("triggered_at_sysms", 0)
        if _start_sysms > 0 and _GetTickCount64 is not None:
            _elapsed_ms = _GetTickCount64() - _start_sysms
            if 0 <= _elapsed_ms < 300_000:  # 5 分钟
                return True
    except Exception:
        pass
    # GP 过期或无效 → 清理
    try:
        if _GP_FILE is not None and _GP_FILE.exists():
            _GP_FILE.unlink()
    except Exception:
        pass
    return False


def _exit_grace_period():
    """恢复正常后清理 GP 状态"""
    try:
        if _GP_FILE is not None and _GP_FILE.exists():
            _GP_FILE.unlink()
    except Exception:
        pass


def check_daemon_alive():
    """检查 gate_daemon 是否存活（含时间跳变保护）

    流程:
      1. 读心跳 JSON → wall-clock 年龄
      2. wall-clock 正常（-60s <= age <= 900s）→ 返回存活
      3. wall-clock 前跳 > 60s → Grace Period（GetTickCount64 计时）
      4. wall-clock 超时 > 900s → GetTickCount64 辅助检查
      5. 全部时钟异常 + GP 无效 → tasklist 降级

    Returns:
        (alive: bool, method: str)
    """
    _hb_file = CACHE / "daemon_heartbeat.json"
    if not _hb_file.exists():
        return _check_daemon_tasklist(), "tasklist(no-hb)"

    try:
        _hb = json.loads(_hb_file.read_text("utf-8"))
        if _hb.get("schema_version", 0) != 1:
            raise ValueError(
                f"schema_version={_hb.get('schema_version')}")

        _ts_wall = _hb.get("ts_wall", "")
        _ts_sysms = _hb.get("ts_sysms")
        _wall_age_s = None

        # ── 1) wall-clock 主检测
        if _ts_wall:
            _wall_time = datetime.fromisoformat(_ts_wall)
            if _wall_time.tzinfo is None:
                _wall_time = _wall_time.replace(tzinfo=timezone.utc)
            _wall_age_s = (
                datetime.now(timezone.utc) - _wall_time
            ).total_seconds()

            if -60 <= _wall_age_s <= 900:
                _exit_grace_period()
                return True, f"wall-clock ({_wall_age_s:.0f}s)"

            if _wall_age_s < -60:
                # 时间前跳 → GP 保护（GetTickCount64 计时）
                if _check_grace_period():
                    return True, "grace-period"
                _enter_grace_period(_wall_age_s)
                return True, "grace-period(entered)"
            # _wall_age_s > 900: 真实超时 → fall through
        else:
            _wall_age_s = None

        # ── 2) GetTickCount64 辅助
        if _ts_sysms is not None and _GetTickCount64 is not None:
            _elapsed_ms = _GetTickCount64() - _ts_sysms
            if 0 <= _elapsed_ms <= 900_000:
                _exit_grace_period()
                return True, f"sys-clock ({_elapsed_ms/1000:.0f}s)"
            # _elapsed_ms < 0 → 系统重启
            # _elapsed_ms > 900_000 → 真超时

        # ── 3) GP 兜底（全部时钟异常但 GP 仍有效）
        if _check_grace_period():
            return True, "grace-period(clock-anomaly)"

    except Exception as _ex:
        print(f"[WARNING] Heartbeat check error: {_ex}")

    # ── 4) 降级：tasklist
    return _check_daemon_tasklist(), "tasklist(fallback)"


def _check_daemon_tasklist():
    """最后防线：通过 tasklist 检测 gate_daemon 进程是否存活"""
    try:
        _pid_file = CACHE / "gate_daemon.pid"
        if not _pid_file.exists():
            return False
        _pid_str = _pid_file.read_text("utf-8").strip()
        _pid = int(_pid_str)
        if os.name == 'nt':
            _r = subprocess.run(
                ['tasklist', '/FI', f'PID eq {_pid}', '/NH', '/FO', 'CSV'],
                capture_output=True, text=True, timeout=3
            )
            return str(_pid) in _r.stdout
        else:
            try:
                os.kill(_pid, 0)
                return True
            except OSError:
                return False
    except Exception:
        return False
```

---

## 对应审计 Must-Fix 的修复对照表

| 审计轮次 | Must-Fix | 在本代码中如何修复 |
|:---------|:---------|:------------------|
| **v26** MF-1 | 时间跳变 → Grace Period | `check_daemon_alive()` 中 `_wall_age_s < -60` 分支进入 GP |
| **v26** MF-2 | 心跳原子写入 | `gate_daemon.py`: `mkstemp` + `os.replace` 原子写入 |
| **v27** MF-1 | GP 用 wall-clock 计时 | `_check_grace_period()` 使用 `GetTickCount64()`，与 wall-clock 解耦 |
| **v27** MF-2 | GP 文件非原子写入 | `_enter_grace_period()` 使用 `mkstemp` + `os.replace` |
| **v27** MF-3 | GP 无退出机制 | 正常路径（wall-clock 或 sys-clock 判定存活）调用 `_exit_grace_period()` |
| **v28** MF-NEW-1 | `_GetTickCount64` 未定义 | 模块级 `ctypes.windll.kernel32.GetTickCount64` + `restype=c_ulonglong` |
| **v28** MF-NEW-2 | `time.monotonic()` 持久化 + 残留 GP + 缺 monitor_pid | 移除 monotonic 字段；`init_gp_state()` 启动时清理；GP JSON 包含 `monitor_pid` |
| **v28** MF-NEW-3 | 原子写入资源泄漏 | `_tmp_fd = -1` 初始化；`finally` 中检查 `_tmp_fd >= 0` 后 `os.close`；`_tmp_path` 判 None 后 unlink |

---

## 验证状态

| 检查项 | 结果 |
|:-------|:-----|
| `py_compile.compile(gate_daemon.py)` | ✅ 通过 |
| `py_compile.compile(_enforcement_monitor.py)` | ✅ 通过 |
| `deps_tools/python/python.exe` (3.10.11) | ✅ 目标验证环境 |

---

## 风险说明

1. **兼容性**：`os.replace()` 在 Windows NTFS 上为原子操作（同盘符），`mkstemp` 和 `_HEARTBEAT_FILE` 均位于 `D:\_memory_\_cache\`，同盘符无跨盘问题。
2. **降级安全**：任何异常路径最终 fallback 到 `tasklist` 直接查进程，不依赖文件系统完整性。
3. **GP 瞬态保护**：启动时清理 `.grace_period.json`，确保不跨进程生存期。GP 过期后自动清理。
4. **ctypes 可用性**：`ctypes` 为 Python 标准库，3.10.11 embedded 自带。`kernel32.GetTickCount64` 自 Windows Vista 起可用（Windows 10 必可用）。
