# CFA 意识流操作系统门控体系断裂修复方案 v9.10

> **归档时间**: 2026-06-15
> **版本**: v9.10（Qwen3.7-Max 二十一轮审计修正版）
> **前版**: v9.9（Qwen3.7-Max 二十轮审计修正版）
> **当前审计**: v26（❌ 拒绝，2 Must-Fix）
> **重要性**: critical

---

## 🏭 系统说明

CFA 意识流操作系统运行于 Windows 10。核心组件：`gate_daemon.py`（10min 心跳）、`cfa_agent.py`（5min 巡检）、`_enforcement_monitor.py`（闸门执法）。

---

## v26 审计 2 项 Must-Fix 修复

### MF-1: Wall-clock 时间跳变保护 + Grace Period（对应 Q1-1）

**根因**: `_age_s < -60`（NTP 前调时钟）时当前只打印 WARNING 然后降级，如果降级也失败则误杀 Daemon。

**修复**: 时间前跳时不判定死亡，切换 GetTickCount64 为主检测；若两者都不可用，进入 **Grace Period**（5 分钟内不触发执法，仅告警）。

```python
def check_daemon_alive(pid_file=None):
    """检查 gate_daemon 是否存活（时间跳变安全）"""
    _BASE = Path(__file__).resolve().parent.parent
    
    try:
        _hb_file = _BASE / "_cache" / "daemon_heartbeat.json"
        if not _hb_file.exists():
            raise FileNotFoundError("no heartbeat file")
        
        with open(str(_hb_file), "r", encoding="utf-8") as _f:
            _hb = json.load(_f)
        
        if _hb.get("schema_version", 0) != 1:
            raise ValueError(f"schema_version={_hb.get('schema_version')}")
        
        _hb_boot = _hb.get("boot_id", "")
        if not _hb_boot or len(_hb_boot) < 10:
            raise ValueError(f"invalid boot_id")
        
        _ts_wall = _hb.get("ts_wall", "")
        _ts_sysms = _hb.get("ts_sysms")
        _wall_age_s = None
        
        # === 1) wall-clock 主检测 ===
        from datetime import datetime as _dt, timezone as _tz
        if _ts_wall:
            _wall_time = _dt.fromisoformat(_ts_wall)
            if _wall_time.tzinfo is None:
                _wall_time = _wall_time.replace(tzinfo=_tz.utc)
            _wall_age_s = (_dt.now(_tz.utc) - _wall_time).total_seconds()
            
            if _wall_age_s <= 900:
                if _wall_age_s >= -60:
                    # ✅ 正常范围
                    return True, f"wall-clock ({_wall_age_s:.0f}s ago)"
                # MF-1: 时间前跳 > 60s → 不判定死亡，切换到 GetTickCount64
                print(f"[WARNING] TIME_WARP: wall_age={_wall_age_s:.0f}s, switching to sys-clock")
            else:
                # wall_age > 900: 真正超时，fall through
                pass
        
        # === 2) GetTickCount64 辅助（跨进程系统级单调）===
        if _ts_sysms is not None and _GetTickCount64 is not None:
            _cur_sysms = _GetTickCount64()
            _elapsed_ms = _cur_sysms - _ts_sysms
            if _elapsed_ms >= 0:  # 正常
                if _elapsed_ms <= 900_000:
                    return True, f"sys-clock ({_elapsed_ms/1000:.0f}s ago)"
                # sys-clock 也超时 → 真死
            else:
                # sys-clock 回退 → 系统重启
                print(f"[WARNING] System restart (sysms {_ts_sysms}→{_cur_sysms})")
            # sys-clock 超时或重启 → fall through
        
        # === 3) Grace Period（MF-1: 时钟异常但 daemon 可能活着）===
        if _wall_age_s is not None and _wall_age_s < -60:
            # 时间前跳：进入 5 分钟 Grace Period，不触发执法
            import time as _time_module
            _gp_file = _BASE / "_cache" / ".grace_period"
            try:
                if _gp_file.exists():
                    _gp_start = float(_gp_file.read_text("utf-8").strip())
                    if _time_module.time() - _gp_start < 300:  # 5 分钟宽限期
                        return True, "grace-period (time warp)"
                # 首次进入 GP：写入开始时间
                _gp_file.write_text(str(_time_module.time()), encoding="utf-8")
                return True, "grace-period (time warp entered)"
            except OSError:
                pass  # GP 文件写入失败，fall through
        
    except Exception as _ex:
        print(f"[WARNING] Heartbeat check: {_ex}")
    
    # === 4) 降级：tasklist ===
    # ...（同 v9.9）
```

---

### MF-2: 心跳文件原子写入（对应 Q2-1）

**根因**: Daemon 使用 `json.dumps` + `open().write()` 写入心跳文件，非原子操作。Monitor 在写入中途读取到半边文件会触发 fallback 到 tasklist。

**修复**: 使用 `tempfile.mkstemp` + `os.replace` 原子写入模式：

```python
# === gate_daemon.py 心跳写入（MF-2: 原子写入）===
import tempfile

try:
    _hb_file = BASE_DIR / "_cache" / "daemon_heartbeat.json"
    _hb_file.parent.mkdir(parents=True, exist_ok=True)
    
    _hb_data = json.dumps({
        "ts_wall": datetime.now(timezone.utc).isoformat(),
        "ts_sysms": _GetTickCount64() if _GetTickCount64 else None,
        "boot_id": _BOOT_ID,
        "pid": os.getpid(),
        "schema_version": 1,
    })
    
    # MF-2: 先写临时文件，再原子替换
    _tmp_fd, _tmp_path = tempfile.mkstemp(
        dir=str(_hb_file.parent), suffix='.tmp')
    try:
        with os.fdopen(_tmp_fd, 'w', encoding='utf-8') as _f:
            _f.write(_hb_data)
        os.replace(_tmp_path, str(_hb_file))  # NTFS 原子操作
        _heartbeat_failures = 0
    except Exception:
        os.unlink(_tmp_path)  # 清理残留临时文件
        raise  # 由外层 except 统一处理
    
    # MF-2: 清理旧临时文件（安全防护）
    for _old_tmp in _hb_file.parent.glob("daemon_heartbeat*.tmp"):
        try:
            _old_tmp.unlink()
        except Exception:
            pass
            
except Exception as e:
    _heartbeat_failures += 1
    print(f"[CRITICAL] Heartbeat write FAILED ({_heartbeat_failures}): {e}", file=sys.stderr)
    if _heartbeat_failures >= 3:
        print(f"[FATAL] {_heartbeat_failures} consecutive failures, exiting", file=sys.stderr)
        sys.exit(1)
```

---

## v9.9 → v9.10 变更

| v26 Must-Fix | 修复 | 改动量 | 风险 |
|:------------|------|:------:|:----:|
| **MF-1**: 时间跳变 → Grace Period | 前跳时不判死，宽限期 5min | +15 行 | 🟢 低 |
| **MF-2**: 原子写入 | `mkstemp` + `os.replace` | 替换原写入块 | 🟢 低 |

**总计**: ~25 行，2 个文件  
**风险**: 🟢 低（纯防御性增强）
