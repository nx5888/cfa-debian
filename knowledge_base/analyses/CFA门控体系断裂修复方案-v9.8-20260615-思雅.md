# CFA 意识流操作系统门控体系断裂修复方案 v9.8

> **归档时间**: 2026-06-15
> **版本**: v9.8（Qwen3.7-Max 十九轮审计修正版）
> **前版**: v9.7（Qwen3.7-Max 十八轮审计修正版）
> **当前审计**: v24（REJECTED，1 致命 Must-Fix）
> **重要性**: critical

---

## 🏭 系统说明

CFA 意识流操作系统运行于 Windows 10。核心组件：`gate_daemon.py`（10min 心跳）、`cfa_agent.py`（5min 巡检）、`_enforcement_monitor.py`（闸门执法）。

---

## v24 审计 Must-Fix 修复

### MF-1: Monitor 端 BootID 校验 — 消除环境变量依赖（对应 Q1-1.1）

**根因**: v9.7 在 Monitor 端用 `os.environ.get("CFA_BOOT_ID")` 获取 BootID，但 `os.environ` 是进程隔离的，Monitor 作为独立进程永远读不到 Daemon 设置的环境变量，导致 `_boot_match` 永远为 False。

**修复**: Monitor 不依赖外部环境变量，**所有校验基于心跳文件自身内容**：

```python
def check_daemon_alive(pid_file=None):
    """检查 gate_daemon 是否存活。
    
    主检测: daemon_heartbeat.json（单文件自包含校验）
    降级: tasklist 进程查询
    """
    _base = Path(__file__).resolve().parent.parent
    
    try:
        _hb_file = _base / "_cache" / "daemon_heartbeat.json"
        if _hb_file.exists():
            with open(str(_hb_file), "r", encoding="utf-8") as _f:
                _hb = json.load(_f)
            
            # === MF-1: 自包含校验（不依赖跨进程环境变量）===
            _hb_boot = _hb.get("boot_id", "")
            if not _hb_boot or len(_hb_boot) < 10:
                print(f"[WARNING] Heartbeat: invalid boot_id ({_hb_boot!r}), fallback to tasklist")
                raise ValueError("boot_id format check failed")
            
            # Q2-2.3: schema version 校验
            if _hb.get("schema_version", 0) != 1:
                print(f"[WARNING] Heartbeat: unknown schema_version={_hb.get('schema_version')}")
            
            # 1) monotonic 主检测（心跳文件自身 + 当前进程 monotonic 足够）
            _ts_mono = _hb.get("ts_mono")
            if _ts_mono is not None:
                _elapsed_s = (time.monotonic_ns() - _ts_mono) / 1_000_000_000
                if 0 <= _elapsed_s <= 900:   # 0~15min → alive
                    return True, ""
                # 异常检测（Q1-2.1: 休眠/挂起恢复场景）
                if _elapsed_s < 0 or _elapsed_s > 3600:
                    # 交叉验证 wall-clock，若也在合理范围则标记为 POST_SLEEP_RECOVERY
                    _ts_wall = _hb.get("ts_wall", "")
                    if _ts_wall:
                        from datetime import datetime as _dt
                        _wall_time = _dt.fromisoformat(_ts_wall)
                        _age_s = (_dt.now().astimezone() - _wall_time).total_seconds()
                        if -60 <= _age_s <= 1800:  # wall-clock 在 30min 内 → 可能是休眠恢复
                            print(f"[WARNING] POST_SLEEP_RECOVERY: mono={_elapsed_s:.0f}s, wall={_age_s:.0f}s")
                            return True, f"post_sleep_recovery (wall={_age_s:.0f}s)"
            
            # 2) wall-clock 降级（Q2-2.2: 强制 UTC）
            _ts_wall = _hb.get("ts_wall", "")
            if _ts_wall:
                from datetime import datetime as _dt, timezone as _tz
                _wall_time = _dt.fromisoformat(_ts_wall)
                # 确保比对在相同时区
                if _wall_time.tzinfo is None:
                    _wall_time = _wall_time.replace(tzinfo=_tz.utc)
                _age_s = (_dt.now(_tz.utc) - _wall_time).total_seconds()
                if -60 <= _age_s <= 900:  # 双边界：下界 -60s 防 NTP 回拨
                    return True, f"wall-clock ({_age_s:.0f}s ago)"
                if _age_s < -60:
                    print(f"[WARNING] TIME_WARP suspect: wall_age={_age_s:.0f}s")
    except Exception as _ex:
        print(f"[WARNING] Heartbeat check error: {_ex}")
    
    # 降级：tasklist + PID 文件（同前）
    # ...（略）
```

**关键变化**:
| 项目 | v9.7（❌ 错误） | v9.8（✅ 正确） |
|------|:--------------:|:--------------:|
| BootID 来源 | `os.environ.get("CFA_BOOT_ID")`（跨进程不可访问） | 心跳文件 `_hb.get("boot_id")`（自包含） |
| 校验方式 | 与外部环境变量比对 | 格式合法性校验（非空+长度≥10） |
| 跨进程依赖 | 🔴 有 | ✅ 无 |

---

### SR-1: Flag 写入重试失败兜底（对应 Q2-2.1）

```python
# v9.7 的 3 次重试全静默吞错 → v9.8 在循环后检查
_flag_written = False
for _retry in range(3):
    try:
        (_base / "_cache" / "daemon_write_fail.flag").write_text(
            f"heartbeat_failed:{_heartbeat_failures}:{e}", encoding="utf-8")
        _flag_written = True
        break
    except Exception:
        if _retry < 2:
            time.sleep(0.05)
if not _flag_written:
    # 3 次全失败 → 必须输出 CRITICAL（不能再静默）
    print(f"[CRITICAL] daemon_write_fail.flag write FAILED after 3 retries", file=sys.stderr)
```

---

### SR-2: 时间戳标准化（对应 Q2-2.2）

```python
# gate_daemon.py 心跳写入端：
_hb_data = json.dumps({
    "ts_mono": time.monotonic_ns(),
    "ts_wall": datetime.now(timezone.utc).isoformat(),  # ✅ 强制 UTC
    "boot_id": _BOOT_ID,
    "pid": os.getpid(),
    "schema_version": 1,
})
```

---

## v9.7 → v9.8 变更

| v24 Must-Fix | 修复 | 改动量 | 风险 |
|:------------|------|:------:|:----:|
| **MF-1**: 跨进程 BootID | 自包含校验（格式+长度+时间戳） | 10 行 | 🟢 低 |
| **SR-1**: Flag 兜底 | 3 次失败后 CRITICAL 日志 | 4 行 | 🟢 低 |
| **SR-2**: UTC 标准化 | `datetime.now(timezone.utc)` | 2 行 | 🟢 低 |

**总计**: ~16 行，2 个文件  
**风险**: 🟢 低
