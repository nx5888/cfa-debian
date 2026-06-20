# CFA 意识流操作系统门控体系断裂修复方案 v9.9

> **归档时间**: 2026-06-15
> **版本**: v9.9（Qwen3.7-Max 二十轮审计修正版）
> **前版**: v9.8（Qwen3.7-Max 十九轮审计修正版）
> **当前审计**: v25（🟡 Conditional Approval，1 Must-Fix）
> **重要性**: critical

---

## 🏭 系统说明

CFA 意识流操作系统运行于 Windows 10。核心组件：`gate_daemon.py`（10min 心跳）、`cfa_agent.py`（5min 巡检）、`_enforcement_monitor.py`（闸门执法）。

---

## v25 审计 Must-Fix 修复

### MF-1: 废弃跨进程 `monotonic_ns`，改为 wall-clock UTC 主检测（对应 Q1-1）

**根因**: `time.monotonic_ns()` 是**进程级**时钟，各进程基准点不同。用 Daemon 写入的 `ts_mono` 与 Monitor 自身的 `monotonic_ns()` 做差值计算**数学上不成立**（可能为任意值）。

**修复**:
1. Monitor 端：**仅使用 wall-clock UTC** 作为主检测（跨进程可比）
2. Daemon 端：`ts_mono` 仅用于进程内自检，不再写入供跨进程消费
3. 跨进程高频精度如需保障：新增 `ts_sysms`（`GetTickCount64`，系统级单调时钟，CTypes 调用）

```python
import ctypes
from ctypes import wintypes

# 模块级：Windows GetTickCount64（系统级单调时钟，跨进程共享）
_GetTickCount64 = None
if sys.platform == 'win32':
    try:
        _kernel32 = ctypes.windll.kernel32
        _GetTickCount64 = _kernel32.GetTickCount64
        _GetTickCount64.restype = wintypes.ULONGLONG
    except Exception:
        pass  # 降级到 wall-clock


# === gate_daemon.py 心跳写入 ===
_hb_data = json.dumps({
    "ts_wall": datetime.now(timezone.utc).isoformat(),
    "ts_sysms": _GetTickCount64() if _GetTickCount64 else None,  # 系统级单调（跨进程共享）
    "boot_id": _BOOT_ID,
    "pid": os.getpid(),
    "schema_version": 1,
})


# === _enforcement_monitor.py check_daemon_alive() ===
def check_daemon_alive(pid_file=None):
    """检查 gate_daemon 是否存活。
    
    主检测: wall-clock UTC（跨进程可比）
    辅助: GetTickCount64（跨进程系统级单调时钟）
    降级: tasklist 进程查询
    """
    _base = Path(__file__).resolve().parent.parent
    
    try:
        _hb_file = _base / "_cache" / "daemon_heartbeat.json"
        if not _hb_file.exists():
            raise FileNotFoundError("no heartbeat file")
        
        with open(str(_hb_file), "r", encoding="utf-8") as _f:
            _hb = json.load(_f)
        
        # 0) schema version 严格校验（Q2-3）
        if _hb.get("schema_version", 0) != 1:
            print(f"[ERROR] Unknown schema_version={_hb.get('schema_version')}, falling back")
            raise ValueError(f"schema_version mismatch")
        
        # 1) BootID 格式校验
        _hb_boot = _hb.get("boot_id", "")
        if not _hb_boot or len(_hb_boot) < 10:
            raise ValueError(f"invalid boot_id")
        
        # 2) 主检测：wall-clock UTC（跨进程安全）
        _ts_wall = _hb.get("ts_wall", "")
        if _ts_wall:
            from datetime import datetime as _dt, timezone as _tz
            _wall_time = _dt.fromisoformat(_ts_wall)
            if _wall_time.tzinfo is None:
                _wall_time = _wall_time.replace(tzinfo=_tz.utc)
            from datetime import timezone as _tz2
            _age_s = (_dt.now(_tz2.utc) - _wall_time).total_seconds()
            if -60 <= _age_s <= 900:  # 双边界
                return True, f"wall-clock ({_age_s:.0f}s ago)"
            if _age_s < -60:
                print(f"[WARNING] TIME_WARP: wall_age={_age_s:.0f}s")
        
        # 3) 辅助：GetTickCount64 系统级单调时钟（跨进程共享）
        _ts_sysms = _hb.get("ts_sysms")
        if _ts_sysms is not None and _GetTickCount64 is not None:
            _cur_sysms = _GetTickCount64()
            if _cur_sysms >= _ts_sysms:  # 系统级：GetTickCount64 不会回退
                _elapsed_ms = _cur_sysms - _ts_sysms
                if _elapsed_ms <= 900_000:  # 15 分钟
                    return True, f"sys-clock ({_elapsed_ms/1000:.0f}s ago)"
            else:
                # GetTickCount64 回退意味着系统重启或 49.7 天溢出
                print(f"[WARNING] System restart detected ({_ts_sysms}→{_cur_sysms})")
                # 系统重启后心跳文件残留 → 不可信，fallback
        
    except Exception as _ex:
        print(f"[WARNING] Heartbeat check: {_ex}")
    
    # 降级：tasklist + PID 文件（同前）
    _pf = pid_file or os.environ.get("CFA_PID_FILE", "")
    if _pf and os.path.exists(_pf):
        try:
            with open(_pf, "r") as _f:
                _raw = _f.read().strip()
            if not _raw:
                return False, "gate_daemon offline (PID file empty)"
            _pid_str = _raw.split(",", 1)[0].strip()
            _pid = int(_pid_str)
        except (ValueError, OSError) as _pe:
            return False, f"gate_daemon offline (PID corrupt: {_pe})"
        import subprocess
        try:
            _r = subprocess.run(
                ["tasklist", "/FO", "CSV", "/NH", "/FI", f"PID eq {_pid}"],
                capture_output=True, text=True, timeout=3
            )
            for _line in _r.stdout.splitlines():
                if _line.strip():
                    _parts = _line.split('","')
                    _img = _parts[0].strip('"').lower() if _parts else ""
                    if _img in ("python.exe", "python3.exe"):
                        return True, "tasklist"
                    return False, f"PID {_pid} reused ({_img})"
            return False, f"PID {_pid} not found"
        except subprocess.TimeoutExpired:
            return False, "gate_daemon offline (tasklist timeout)"
        except OSError as _oe:
            return False, f"gate_daemon offline ({_oe})"
    
    return False, "gate_daemon offline (no heartbeat, no PID)"
```

**时间语义论证**:

| 时钟源 | 跨进程可比 | NTP/时间篡改免疫 | 系统重启免疫 | Monitor 可用 |
|:------:|:----------:|:----------------:|:----------:|:----------:|
| wall-clock UTC | ✅ | ❌ | ✅ | ✅ 主检测 |
| `GetTickCount64` | ✅ 系统级 | ✅ | ❌（重启归零） | ✅ 辅助 |
| `monotonic_ns` | ❌ 进程级 | ✅ | ❌ | ❌ 不可跨进程 |

**检测策略优先级**: wall-clock UTC（主）→ GetTickCount64（辅助验证）→ tasklist（降级）

---

## v9.8 → v9.9 变更

| v25 Must-Fix | 修复 | 改动量 | 风险 |
|:------------|------|:------:|:----:|
| **MF-1**: 跨进程 monotonic | wall-clock UTC 主检测 + `GetTickCount64` 辅助 | 15 行 | 🟢 低 |
| **Q2-3**: schema 严格校验 | `!= 1 → raise ValueError` | 3 行 | 🟢 低 |

**总计**: ~18 行，2 个文件  
**风险**: 🟢 低（均为已知正确 API 替换，无新架构风险）
