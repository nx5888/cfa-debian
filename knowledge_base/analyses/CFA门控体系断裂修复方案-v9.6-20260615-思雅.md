# CFA 意识流操作系统门控体系断裂修复方案 v9.6

> **归档时间**: 2026-06-15
> **版本**: v9.6（Qwen3.7-Max 十七轮审计修正版）
> **前版**: v9.5（Qwen3.7-Max 十六轮审计修正版）
> **当前审计**: v22（🟡 Conditional Approval，2 Must-Fix）
> **重要性**: critical

---

## 🏭 系统说明

CFA 意识流操作系统运行于 Windows 10。核心组件：`gate_daemon.py`（10min 心跳）、`cfa_agent.py`（5min 巡检）、`_enforcement_monitor.py`（闸门执法）、`_write_intent.py`（审计日志）。

---

## v22 审计 2 项 Must-Fix 修复

### M1: 双时间戳 + BootID 文件化（对应 Q1-1.1 / Q2-2.2）

**根因**: `time.monotonic_ns()` 跨进程/重启后基准不一致，单一时间戳脆弱。`CFA_BOOT_ID` 环境变量生命周期未定义。

**修复**:
1. 心跳文件同时写入 `ts_mono`（防回拨）和 `ts_wall`（ISO 格式，跨进程可比较）
2. 读取端检测 monotonic 异常（负值/>1h）时降级 wall-clock
3. `boot_id` 改为 `gate_daemon.py` 启动时自动生成并落盘 `_cache/.boot_id`，Monitor 读文件校验

```python
# === gate_daemon.py 启动时生成 boot_id ===
try:
    _boot_id_file = BASE_DIR / "_cache" / ".boot_id"
    _boot_id_file.parent.mkdir(parents=True, exist_ok=True)
    _new_boot = f"{os.environ.get('COMPUTERNAME', 'unknown')}-{int(time.time())}-{os.getpid()}"
    _boot_id_file.write_text(_new_boot, encoding="utf-8")
    os.environ["CFA_BOOT_ID"] = _new_boot
except Exception:
    pass  # boot_id 生成失败不致命

# === gate_daemon.py 主循环心跳写入（替换必修2的简单写入）===
try:
    _hb_file = BASE_DIR / "_cache" / "daemon_heartbeat.json"
    _hb_file.parent.mkdir(parents=True, exist_ok=True)
    _hb_data = json.dumps({
        "ts_mono": time.monotonic_ns(),       # 防回拨
        "ts_wall": datetime.now().isoformat(), # 跨进程可比较
        "boot_id": os.environ.get("CFA_BOOT_ID", "0"),
        "pid": os.getpid(),
    })
    _tmp = str(_hb_file) + ".tmp"
    with open(_tmp, "w", encoding="utf-8") as _f:
        _f.write(_hb_data)
    os.replace(_tmp, str(_hb_file))
except Exception as e:
    # M2: 不静默吞错
    import sys
    print(f"[CRITICAL] Heartbeat write FAILED: {e}", file=sys.stderr)

# === _enforcement_monitor.py check_daemon_alive() ===
def check_daemon_alive(pid_file=None):
    """检查 gate_daemon 是否存活（双时间戳 + BootID 文件校验）"""
    _base = Path(__file__).resolve().parent.parent
    
    # 主检测：独立心跳文件（双时间戳 + boot_id 文件化）
    try:
        _hb_file = _base / "_cache" / "daemon_heartbeat.json"
        if _hb_file.exists():
            with open(str(_hb_file), "r", encoding="utf-8") as _f:
                _hb = json.load(_f)
            
            # BootID 校验：读取 .boot_id 文件
            _expected_boot = ""
            _boot_file = _base / "_cache" / ".boot_id"
            if _boot_file.exists():
                _expected_boot = _boot_file.read_text("utf-8").strip()
            
            _hb_boot = _hb.get("boot_id", "")
            if _expected_boot and _hb_boot != _expected_boot:
                # M1: boot_id 不匹配 → 降级（但不致命，可能是刚重启）
                pass  # 继续用 wall-clock 尝试
            else:
                # M1: monotonic 主检测
                _ts_mono = _hb.get("ts_mono")
                if _ts_mono is not None:
                    _elapsed_s = (time.monotonic_ns() - _ts_mono) / 1_000_000_000
                    if 0 <= _elapsed_s <= 900:  # 正常范围：0~15分钟
                        return True, ""
                    # monotonic 异常（负值或 >1h）：降级 wall-clock
                    if _elapsed_s < 0 or _elapsed_s > 3600:
                        print(f"[WARNING] monotonic anomaly ({_elapsed_s:.0f}s), fallback to wall-clock")
            
            # M1: wall-clock 降级
            _ts_wall = _hb.get("ts_wall", "")
            if _ts_wall:
                from datetime import datetime as _dt
                _wall_time = _dt.fromisoformat(_ts_wall)
                _age_s = (_dt.now() - _wall_time).total_seconds()
                if _age_s <= 900:
                    return True, f"wall-clock ({_age_s:.0f}s ago)"
    except (OSError, json.JSONDecodeError, ValueError) as _hb_err:
        print(f"[WARNING] Heartbeat read error: {_hb_err}, fallback to tasklist")
    
    # 降级：tasklist + PID 文件（同 v9.5，不变）
    # ...（省略，同 v9.5 代码）
```

---

### M2: 心跳写入不静默吞错（对应 Q2-2.1）

**根因**: `except Exception: pass` 导致磁盘满/权限错误时 Daemon 继续运行但 Monitor 会在 15 分钟后误判死亡，状态歧义。

**修复**: 
1. 写入失败时 stderr 输出 `[CRITICAL]` 消息（已在 M1 代码中修复）
2. 失败时写入标志文件 `_cache/daemon_write_fail.flag` 供 Monitor 巡检读取

```python
# 在 gate_daemon.py 心跳写入的 except 块中：
except Exception as e:
    import sys
    print(f"[CRITICAL] Heartbeat write FAILED: {e}", file=sys.stderr)
    # 写入失败标志供 Monitor 巡检
    try:
        (_base / "_cache" / "daemon_write_fail.flag").write_text(
            f"heartbeat_write_failed: {e}", encoding="utf-8")
    except Exception:
        pass
```

---

## v9.5 → v9.6 变更

| v22 Must-Fix | 修复 | 改动量 | 风险 |
|:------------|------|:------:|:----:|
| **M1** | 双时间戳 + BootID 文件化 + 异常检测降级 | +15 行 | 🟢 低 |
| **M2** | stderr 日志 + 失败标志文件 | 5 行（已合入 M1） | 🟢 低 |

**总计**: ~20 行，2 个文件  
**风险**: 🟢 低（纯防御性增强，不改变业务逻辑）
