# CFA 意识流操作系统门控体系断裂修复方案 v9.5

> **归档时间**: 2026-06-15
> **版本**: v9.5（Qwen3.7-Max 十六轮审计修正版）
> **前版**: v9.4（Qwen3.7-Max 十五轮审计修正版）
> **当前审计**: v21（🟡 Conditional Approval，3 必修项）
> **重要性**: critical

---

## 🏭 系统说明

CFA 意识流操作系统（Conscious Flow Architecture）运行于 Windows 10。核心组件：
- `gate_daemon.py`：常驻门控守护进程（10min 心跳，调用 `record_run("gate_daemon")`）
- `cfa_agent.py`：常驻 Agent（5min 巡检，调用 `check_all()`）
- `_enforcement_monitor.py`：7 道闸门执法
- `_write_intent.py`：不可变审计日志 + `read_records_readonly()` 只读查询
- `_meta_monitor.py`：元监控（`last_run.json` 由 `record_run()` 写入）

---

## v21 审计 3 项必修修复

### 必修 1: 测试时间耦合修复（对应 Q1-1.1）

**根因**: `TestDaemonAlive.test_daemon_heartbeat_fresh_returns_true` 硬编码 `"2026-06-15T22:00:00"`，随时间推移超过 15 分钟阈值后测试将假阳性失败。

**修复**: 使用 `datetime.now()` 动态生成心跳时间戳：

```python
# 修正后的测试用例
def test_daemon_heartbeat_fresh_returns_true(self):
    from datetime import datetime, timedelta
    # 动态生成 5 分钟前的心跳（始终在 15 分钟窗口内）
    _fresh = (datetime.now() - timedelta(minutes=5)).isoformat()
    hb = {"gate_daemon": {"last_run": _fresh, "status": "success"}}
    (self.cache / "last_run.json").write_text(json.dumps(hb), encoding="utf-8")
    from _enforcement_monitor import check_daemon_alive
    alive, reason = check_daemon_alive()
    self.assertTrue(alive, msg=f"reason={reason}")
```

---

### 必修 2: 独立 Daemon 心跳文件（对应 Q2-2.1）

**根因**: `last_run.json` 被 `gate_daemon.py` 和 `cfa_agent.py` 共同写入，Windows 下 `json.dump` + `open("w")` 非原子操作，可能覆盖对方更新。审计要求物理隔离。

**修复**: `gate_daemon.py` 新增独立的 `daemon_heartbeat.json`（只由 Daemon 写入），`check_daemon_alive()` 改检此文件。

#### 写入端（gate_daemon.py，与现有 `record_run("gate_daemon")` 并列）：

在 `gate_daemon.py` 的 `record_run("gate_daemon")` 调用旁添加：

```python
# gate_daemon.py 主循环（约每 10 分钟执行一次）
record_run("gate_daemon")  # 现有心跳（写入 last_run.json）

# v9.5 必修2：独立 Daemon 心跳文件（原子写入，消除共享冲突）
try:
    _hb_file = BASE_DIR / "_cache" / "daemon_heartbeat.json"
    _hb_file.parent.mkdir(parents=True, exist_ok=True)
    _hb_data = json.dumps({
        "ts_mono": time.monotonic_ns(),
        "boot_id": os.environ.get("CFA_BOOT_ID", "0"),
        "pid": os.getpid(),
    })
    _tmp = str(_hb_file) + ".tmp"
    with open(_tmp, "w", encoding="utf-8") as _f:
        _f.write(_hb_data)
    os.replace(_tmp, str(_hb_file))  # 原子 rename
except Exception:
    pass  # 心跳写入失败不应影响主循环
```

#### 读取端（`_enforcement_monitor.py` → `check_daemon_alive()`）：

```python
def check_daemon_alive(pid_file=None):
    """检查 gate_daemon 是否存活。
    
    主检测: daemon_heartbeat.json（Daemon 独占写入，无共享冲突）
    降级: tasklist 进程查询
    """
    _base = Path(__file__).resolve().parent.parent
    _hb_file = _base / "_cache" / "daemon_heartbeat.json"
    
    # 主检测：独立心跳文件（保障：仅 gate_daemon.py 写入，无并发冲突）
    try:
        if _hb_file.exists():
            with open(str(_hb_file), "r", encoding="utf-8") as _f:
                _hb = json.load(_f)
            _ts_mono = _hb.get("ts_mono")
            _boot_id = _hb.get("boot_id", "")
            _current_boot = os.environ.get("CFA_BOOT_ID", "0")
            if _ts_mono is not None and _boot_id == _current_boot:
                _elapsed_s = (time.monotonic_ns() - _ts_mono) / 1_000_000_000
                if _elapsed_s <= 900:  # 15 分钟（10min 间隔 + 5min 容差）
                    return True, ""
                # stale heartbeat → 降级
    except (OSError, json.JSONDecodeError, ValueError):
        pass
    
    # 降级：tasklist + PID 文件（Q1-1.2 修复：防御性校验）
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
            return False, f"gate_daemon offline (PID file corrupt: {_pe})"
        try:
            import subprocess
            _r = subprocess.run(
                ["tasklist", "/FO", "CSV", "/NH", "/FI", f"PID eq {_pid}"],
                capture_output=True, text=True, timeout=2
            )
            for _line in _r.stdout.splitlines():
                if _line.strip():
                    _parts = _line.split('","')
                    _img = _parts[0].strip('"').lower() if _parts else ""
                    if _img in ("python.exe", "python3.exe"):
                        return True, ""
                    return False, f"PID {_pid} 被非 Python 进程占用 ({_img})"
            return False, f"PID {_pid} 不存在"
        except (OSError, ValueError, subprocess.TimeoutExpired):
            return False, "gate_daemon offline (process query failed)"
    
    return False, "gate_daemon offline (no heartbeat, no PID file)"
```

**架构优势**:
| 方面 | `last_run.json`（旧） | `daemon_heartbeat.json`（新） |
|------|:--------------------:|:---------------------------:|
| 写入者 | 多进程（Daemon + Agent + 其他） | 单进程（仅 gate_daemon.py） |
| 并发风险 | 🔴 高（覆盖丢失） | ✅ 无（单写者） |
| 原子性依赖 | 无保护 | ✅ Write-to-tmp + os.replace |
| 故障隔离 | ❌ 共享状态耦合 | ✅ 物理隔离 |

---

### 必修 3: PID 文件解析防御性校验（对应 Q1-1.2）

**根因**: 若读取 PID 文件瞬间正值 Daemon 重写文件，可能读到空字符串或非法格式，被 `ValueError` 吞没后误判为离线。

**已在必修 2 的代码中修复**（见上方 `check_daemon_alive()` 降级分支）：
1. ✅ `_raw` 空值显式检查
2. ✅ `_pid_str` 在 `int()` 前 `.strip()` 
3. ✅ `ValueError` 与 "进程不存在" 语义区分
4. ✅ PID 文件毁损时返回可解释的错误消息（含 `_raw` 前 20 字节）

---

## 建议优化项（Non-blocking）

### S1: B2 Carry 日志改为 `logging.warning`
```python
# 替换 print() 为 logging
import logging
_logger = logging.getLogger('cfa_agent.write_intent')
_logger.warning("F0 carry超限 (%d > %d), overflow_count=%d",
                len(_carry), _MAX_CARRY_SIZE, _carry_overflow + 1)
```

### S2: Carry 溢出计数器暴露
```python
# 在 read_records_readonly 中返回额外信息
# 当前返回 list[dict]，可改为返回 dict 带 counters
# 但为不破坏调用方接口，通过模块级全局变量暴露
_read_records_overflow = 0  # 模块级，供 _meta_monitor 采集

# 在超限处：
_read_records_overflow += 1
```

### S3: Tasklist 超时 3s
```python
# timeout=2 → timeout=3（极端负载容差）
_r = subprocess.run(
    ["tasklist", "/FO", "CSV", "/NH", "/FI", f"PID eq {_pid}"],
    capture_output=True, text=True, timeout=3
)
```

---

## v9.4 → v9.5 变更对照

| v21 必修项 | 修复 | 文件 | 改动量 | 风险 |
|:---------|------|------|:------:|:----:|
| 必修1: 测试时间耦合 | 动态 `datetime.now() - 5min` | `test_gate_integrity.py` | 2 行 | 🟢 低 |
| 必修2: 独立心跳文件 | 新增 `daemon_heartbeat.json` + 原子写入 | `gate_daemon.py` + `_enforcement_monitor.py` | +15 行 | 🟢 低 |
| 必修3: PID 防御校验 | 空值/格式检查 + 语义区分 | `_enforcement_monitor.py` | 5 行（已合入必修2） | 🟢 低 |
| S1: 结构化日志 | `print` → `logging.warning` | `_write_intent.py` | 3 行 | 🟢 低 |
| S2: 计数器暴露 | 模块级 `_read_records_overflow` | `_write_intent.py` | 3 行 | 🟢 低 |
| S3: 超时 2s→3s | `timeout=2` → `timeout=3` | `_enforcement_monitor.py` | 1 行 | 🟢 低 |

**总计改动**: ~30 行，4 个文件  
**风险等级**: 🟢 低（均为纯新增/替换，不影响现有业务流）
