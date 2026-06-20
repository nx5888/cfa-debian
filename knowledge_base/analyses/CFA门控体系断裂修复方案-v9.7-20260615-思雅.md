# CFA 意识流操作系统门控体系断裂修复方案 v9.7

> **归档时间**: 2026-06-15
> **版本**: v9.7（Qwen3.7-Max 十八轮审计修正版）
> **前版**: v9.6（Qwen3.7-Max 十七轮审计修正版）
> **当前审计**: v23（🟡 Conditional Approval，2 Must-Fix）
> **重要性**: critical

---

## 🏭 系统说明

CFA 意识流操作系统运行于 Windows 10。核心组件：`gate_daemon.py`（10min 心跳）、`cfa_agent.py`（5min 巡检）、`_enforcement_monitor.py`（闸门执法）。

---

## v23 审计 2 项 Must-Fix 修复

### MF-1: BootID 合并至心跳文件 + Wall-clock 下界（对应 Q1-1.1 / Q2-2.2）

**根因**: v9.6 维护独立 `.boot_id` 文件，Monitor 先读 `.boot_id` 再读 `daemon_heartbeat.json`，存在 TOCTOU 竞态。BootID 生成失败被 `except: pass` 静默吞掉。

**修复**:
1. 废弃独立 `.boot_id` 文件 — BootID 在 Daemon 内存中生成，随每次心跳写入 JSON
2. BootID 生成失败 → `sys.exit(1)`（致命，不能带病运行）
3. Wall-clock 降级增加 `-60s ≤ age ≤ 900s` 双边界校验

```python
# === gate_daemon.py 启动时（模块级或 main 入口）===
import uuid

# MF-1: BootID 在内存生成（不落盘），随每次心跳写入 JSON
# 生成失败 → 致命错误（不允许带病运行）
try:
    _BOOT_ID = f"{os.environ.get('COMPUTERNAME', 'unknown')}-{uuid.uuid4().hex[:8]}"
except Exception as _boot_err:
    print(f"[FATAL] BootID generation failed: {_boot_err}", file=sys.stderr)
    sys.exit(1)

# 写入环境变量供同一进程内其他函数使用
os.environ["CFA_BOOT_ID"] = _BOOT_ID


# === gate_daemon.py 主循环心跳写入 ===
_heartbeat_failures = 0  # MF-2: 连续失败计数器

try:
    _hb_file = BASE_DIR / "_cache" / "daemon_heartbeat.json"
    _hb_file.parent.mkdir(parents=True, exist_ok=True)
    _hb_data = json.dumps({
        "ts_mono": time.monotonic_ns(),
        "ts_wall": datetime.now().isoformat(),
        "boot_id": _BOOT_ID,    # MF-1: 每次心跳携带内存中的 BootID
        "pid": os.getpid(),
        "schema_version": 1,    # 建议优化 SO-1
    })
    _tmp = str(_hb_file) + ".tmp"
    with open(_tmp, "w", encoding="utf-8") as _f:
        _f.write(_hb_data)
    os.replace(_tmp, str(_hb_file))
    _heartbeat_failures = 0  # MF-2: 写入成功，重置计数器
except Exception as e:
    _heartbeat_failures += 1
    print(f"[CRITICAL] Heartbeat write FAILED (attempt {_heartbeat_failures}): {e}", file=sys.stderr)
    # MF-2: 连续 3 次失败 → Daemon 自尽
    if _heartbeat_failures >= 3:
        print(f"[FATAL] {_heartbeat_failures} consecutive heartbeat failures, exiting", file=sys.stderr)
        sys.exit(1)
    # 非致命失败：写标志文件（带 retry）
    for _retry in range(3):
        try:
            (_base / "_cache" / "daemon_write_fail.flag").write_text(
                f"heartbeat_failed:{_heartbeat_failures}:{e}", encoding="utf-8")
            break
        except Exception:
            pass


# === _enforcement_monitor.py check_daemon_alive() ===
def check_daemon_alive(pid_file=None):
    """检查 gate_daemon 是否存活（单文件 + 双时间戳 + BootID 内嵌）"""
    _base = Path(__file__).resolve().parent.parent
    
    try:
        _hb_file = _base / "_cache" / "daemon_heartbeat.json"
        if _hb_file.exists():
            with open(str(_hb_file), "r", encoding="utf-8") as _f:
                _hb = json.load(_f)
            
            # MF-1: BootID 在心跳文件内（无需外部文件校验）
            _current_boot = os.environ.get("CFA_BOOT_ID", "")
            _hb_boot = _hb.get("boot_id", "")
            _boot_match = bool(_current_boot) and _hb_boot == _current_boot
            
            if _boot_match:
                # monotonic 主检测（仅 boot_id 匹配时使用）
                _ts_mono = _hb.get("ts_mono")
                if _ts_mono is not None:
                    _elapsed_s = (time.monotonic_ns() - _ts_mono) / 1_000_000_000
                    if 0 <= _elapsed_s <= 900:  # 正常范围
                        return True, ""
                    if _elapsed_s < 0 or _elapsed_s > 3600:
                        print(f"[WARNING] monotonic anomaly ({_elapsed_s:.0f}s)")
            
            # wall-clock 降级（MF-1: 增加 -60s ≤ _age_s ≤ 900s 双边界）
            _ts_wall = _hb.get("ts_wall", "")
            if _ts_wall:
                from datetime import datetime as _dt
                _wall_time = _dt.fromisoformat(_ts_wall)
                _age_s = (_dt.now() - _wall_time).total_seconds()
                if -60 <= _age_s <= 900:  # 下界 -60s 防护 NTP 回拨
                    _method = "wall-clock" if not _boot_match else "monotonic-degraded"
                    return True, f"{_method} ({_age_s:.0f}s ago)"
                # age < -60: 时间前跳嫌疑 → 强验证
                if _age_s < -60:
                    print(f"[WARNING] TIME_WARP suspect: wall_age={_age_s:.0f}s, forcing PID verify")
                    # 降级到下面的 tasklist 验证
            
            # heartbeat stale 或 time_warp → 继续降级
    except Exception as _ex:
        print(f"[WARNING] Heartbeat check error: {_ex}")
    
    # 降级：tasklist + PID 文件（同前，不变）
    # ...（省略，同 v9.5 代码）
```

---

### MF-2: 写入失败分级处理（对应 Q2-2.1）

**根因**: v9.6 的 flag 文件缺乏老化判断和连续失败自愈机制；静默吞错导致 Daemon 僵尸态。

**已在 MF-1 代码中完整修复**：

| 机制 | 实现 | 效果 |
|------|------|------|
| 连续失败计数器 | `_heartbeat_failures += 1` | 区分瞬时 vs 持久故障 |
| 3 次自杀 | `if _heartbeat_failures >= 3: sys.exit(1)` | 防止僵尸态 |
| Flag 重试 | `for _retry in range(3): write` | 提高 flag 写入成功率 |
| Monitor 检测 Flag | v9.6 已有 `daemon_write_fail.flag` | Monitor 发现时升级 CRITICAL |

---

## v9.6 → v9.7 变更

| v23 Must-Fix | 修复 | 改动量 | 风险 |
|:------------|------|:------:|:----:|
| **MF-1** | 合并 BootID 至心跳 + Wall-clock `-60s` 下界 + 生成失败 exit(1) | +15 行，-10 行（删 .boot_id） | 🟢 低 |
| **MF-2** | 连续失败计数器 + 3 次自杀 + flag 重试 | 合入 MF-1，+8 行 | 🟢 低 |
| **SO-1** | `schema_version` 字段 | 1 行 | 🟢 低 |

**总计**: ~25 行净增，2 个文件  
**风险**: 🟢 低（防御性增强，核心逻辑不变）
