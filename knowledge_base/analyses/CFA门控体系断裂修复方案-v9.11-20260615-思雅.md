# CFA 意识流操作系统门控体系断裂修复方案 v9.11

> **归档时间**: 2026-06-15
> **版本**: v9.11（Qwen3.7-Max 二十一轮审计修正版）
> **前版**: v9.10（Qwen3.7-Max 二十轮审计修正版）
> **当前审计**: v27（❌ 拒绝，3 Must-Fix）
> **重要性**: critical

---

## 🏭 系统说明

CFA 意识流操作系统运行于 Windows 10。核心组件：`gate_daemon.py`（10min 心跳）、`cfa_agent.py`（5min 巡检）、`_enforcement_monitor.py`（闸门执法）。

---

## v27 审计 3 项 Must-Fix 修复

整体方案：**GP 状态独立管理**（`.grace_period.json`），使用系统级 `GetTickCount64` 计时，原子写入，正常路径自动退出。

### MF-1: GP 计时器改用 `GetTickCount64`（对应 Q1-1）

**根因**: v9.10 用 `time.time()`（wall-clock）计算 GP 持续时间——若 NTP 前跳触发 GP，wall-clock 也同步跳变，GP 立即过期。

**修复**: Monitor 端使用 `GetTickCount64`（系统级单调时钟）计算 GP 持续时间，与 wall-clock 完全解耦。

```python
# === _enforcement_monitor.py（模块级常量）===
_GP_FILE = None  # 由 init_state() 初始化

def _init_gp(base_dir):
    global _GP_FILE
    _GP_FILE = Path(base_dir) / "_cache" / ".grace_period.json"


def _enter_grace_period(reason_wall_age):
    """原子写入 GP 状态"""
    import tempfile
    _data = json.dumps({
        "triggered_at_sysms": _GetTickCount64() if _GetTickCount64 else 0,
        "triggered_at_mono": time.monotonic(),  # 降级备用
        "reason": f"time_warp wall_age={reason_wall_age:.0f}s",
    })
    # MF-2: 原子写入（mkstemp + os.replace）
    _tmp_fd, _tmp_path = tempfile.mkstemp(dir=str(_GP_FILE.parent), suffix='.tmp')
    try:
        with os.fdopen(_tmp_fd, 'w', encoding='utf-8') as _f:
            _f.write(_data)
        os.replace(_tmp_path, str(_GP_FILE))
    except Exception:
        os.unlink(_tmp_path)
        raise


def _check_grace_period():
    """GP 是否有效？使用系统级单调时钟（与 wall-clock 完全解耦）"""
    if _GP_FILE is None or not _GP_FILE.exists():
        return False
    try:
        _gp = json.loads(_GP_FILE.read_text("utf-8"))
        # MF-1: 优先 GetTickCount64（系统级，跨进程）
        _start_sysms = _gp.get("triggered_at_sysms")
        if _start_sysms is not None and _start_sysms > 0 and _GetTickCount64 is not None:
            _elapsed_ms = _GetTickCount64() - _start_sysms
            if 0 <= _elapsed_ms < 300_000:  # 5 分钟
                return True
        # 降级：time.monotonic（进程级，但 GP 状态不跨进程共享，可用）
        _start_mono = _gp.get("triggered_at_mono")
        if _start_mono is not None:
            _elapsed = time.monotonic() - _start_mono
            if 0 <= _elapsed < 300:
                return True
    except Exception:
        pass
    return False


def _exit_grace_period():
    """MF-3: 恢复正常后清理 GP 状态"""
    try:
        if _GP_FILE is not None and _GP_FILE.exists():
            _GP_FILE.unlink()
    except Exception:
        pass
```

### MF-2: GP 文件原子写入（对应 Q2-1）

已在 MF-1 中修复：`.grace_period.json` 使用 `mkstemp + os.replace` 原子写入模式，与心跳文件一致。

**MF-2 补充**: 运行时 glob 清理改为**启动时一次性清理**：

```python
# === gate_daemon.py 启动时（模块级）===
# 清理上次残留的临时文件
_hb_dir = BASE_DIR / "_cache"
for _residual in _hb_dir.glob("daemon_heartbeat*.tmp"):
    try:
        _residual.unlink()
    except Exception:
        pass
```

运行时心跳写入的清理逻辑简化为：
```python
# 仅在 os.replace 失败时清理当前临时文件
except Exception:
    try:
        os.unlink(_tmp_path)
    except Exception:
        pass
    raise
```

### MF-3: GP 退出/重置机制（对应 Q2-2）

**根因**: v9.10 的 GP 进入后无退出条件，文件残留可能导致后续时钟抖动复用旧状态。

**修复**: 在 `check_daemon_alive()` 的正常存活判定路径中主动 `_exit_grace_period()`：

```python
def check_daemon_alive(pid_file=None):
    """检查 gate_daemon 是否存活（含 GP 自动退出）"""
    # ... 初始化省略 ...
    
    try:
        # === 读取心跳文件 ===
        _hb = json.loads(_hb_file.read_text("utf-8"))
        if _hb.get("schema_version", 0) != 1:
            raise ValueError("schema version")
        
        # === 1) wall-clock 主检测 ===
        _ts_wall = _hb.get("ts_wall", "")
        if _ts_wall:
            _wall_time = _dt.fromisoformat(_ts_wall)
            if _wall_time.tzinfo is None:
                _wall_time = _wall_time.replace(tzinfo=_tz.utc)
            _wall_age_s = (_dt.now(_tz.utc) - _wall_time).total_seconds()
            
            if -60 <= _wall_age_s <= 900:
                _exit_grace_period()  # MF-3: 正常 → 退出 GP
                return True, f"wall-clock ({_wall_age_s:.0f}s)"
            
            if _wall_age_s < -60:
                # MF-1: 时间前跳 → GP 保护（使用系统级单调时钟计时）
                if _check_grace_period():
                    return True, "grace-period"
                # 首次进入 GP
                _enter_grace_period(_wall_age_s)
                return True, "grace-period (entered)"
            # _wall_age_s > 900: 真实超时
        else:
            _wall_age_s = None
        
        # === 2) GetTickCount64 辅助 ===
        _ts_sysms = _hb.get("ts_sysms")
        if _ts_sysms is not None and _GetTickCount64 is not None:
            _elapsed_ms = _GetTickCount64() - _ts_sysms
            if 0 <= _elapsed_ms <= 900_000:
                _exit_grace_period()
                return True, f"sys-clock ({_elapsed_ms/1000:.0f}s)"
        
        # === 3) GP 兜底（所有时钟异常但仍在 GP 窗口内）===
        if _check_grace_period():
            return True, "grace-period (clock anomaly)"
        
    except Exception as _ex:
        print(f"[WARNING] Heartbeat check error: {_ex}")
    
    # === 4) 降级：tasklist ===
    # ...（同 v9.9）
```

---

## 建议优化项

### SF-1: GP 期间独立告警
```python
def _enter_grace_period(reason_wall_age):
    # ... 原子写入 ...
    # SF-1: GP 进入时写入告警文件
    try:
        _alert = _GP_FILE.parent / "alerts" / "time_warp.json"
        _alert.parent.mkdir(parents=True, exist_ok=True)
        _alert.write_text(json.dumps({
            "ts": datetime.now(timezone.utc).isoformat(),
            "type": "grace_period_entered",
            "reason": f"time_warp wall_age={reason_wall_age:.0f}s",
            "gp_window_s": 300,
        }), encoding="utf-8")
    except Exception:
        pass
```

### SF-2: 运行时仅精确删除
已在 MF-2 中修复：移除了 glob，仅 `os.unlink(_tmp_path)`。

### SF-3: tasklist 降级不依赖时间戳
tasklist 降级仅使用 PID（`int(_pid_str)`）+ 进程名（`_img in ("python.exe", "python3.exe")`）——两者均不依赖时间戳，已在 v9.9 代码中验证。

---

## v9.10 → v9.11 变更

| v27 Must-Fix | 修复 | 改动量 | 风险 |
|:------------|------|:------:|:----:|
| **MF-1**: GP 计时 | `GetTickCount64` / `time.monotonic()`，与 wall-clock 解耦 | +20 行新函数 | 🟢 低 |
| **MF-2**: GP 原子写入 | `mkstemp + os.replace`；运行时仅精确删除 | 替换原写入 | 🟢 低 |
| **MF-3**: GP 退出 | 正常路径 `_exit_grace_period()` | +3 处调用 | 🟢 低 |

**总计**: ~40 行，1 个文件（`_enforcement_monitor.py`）  
**风险**: 🟢 低（纯防御性机制，不影响现有业务流）
