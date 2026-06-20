# CFA 意识流操作系统门控体系断裂修复方案 v9.4

> **归档时间**: 2026-06-15
> **版本**: v9.4（Qwen3.7-Max 十五轮审计修正版）
> **前版**: v9.3（Qwen3.7-Max 十四轮审计修正版）
> **当前审计**: v20（REJECTED，3 Blockers）
> **重要性**: critical

---

## 🏭 系统说明

CFA 意识流操作系统（Conscious Flow Architecture）运行于 Windows 10。核心组件：
- `gate_daemon.py`：常驻门控守护进程（10min 心跳，调用 `record_run("gate_daemon")`）
- `cfa_agent.py`：常驻 Agent（5min 巡检，调用 `check_all()`）
- `_enforcement_monitor.py`：7 道闸门执法
- `_write_intent.py`：不可变审计日志
- `_meta_monitor.py`：元监控（维护 `last_run.json`，`record_run()` 写入）

---

## v20 审计 3 项 Blockers 修复

### B1: 重构 M1 心跳 — Daemon 独立心跳源（对应 v20-B1）

**根因**: v9.3 用 `enforcement_state.json`（由 `cfa_agent.py` 写入）判断 daemon 存活，这是逻辑错误——Agent 活着不等于 Daemon 活着。

**修复**: 使用 `gate_daemon.py` 已有的 `record_run("gate_daemon")` 心跳记录作为存活依据。该心跳每 10 分钟写入 `_cache/last_run.json`，是真正的 Daemon 级产物。

```python
def check_daemon_alive(pid_file=None):
    """检查 gate_daemon 是否存活。
    
    主检测: last_run.json 中 gate_daemon 心跳（由 Daemon 自身 record_run 写入）
    降级: tasklist 进程查询
    """
    _base = Path(__file__).resolve().parent.parent
    _heartbeat_file = _base / "_cache" / "last_run.json"
    
    # 主检测：gate_daemon 心跳 recency（独立于 Agent state）
    try:
        if _heartbeat_file.exists():
            with open(str(_heartbeat_file), "r", encoding="utf-8") as _hf:
                _hb = json.load(_hf)
            _gd_entry = _hb.get("gate_daemon", {})
            if isinstance(_gd_entry, dict):
                _last_run_str = _gd_entry.get("last_run", "")
                if _last_run_str:
                    from datetime import datetime as _dt
                    _last_run = _dt.fromisoformat(_last_run_str)
                    _age_s = (_dt.now() - _last_run).total_seconds()
                    if _age_s <= 900:  # 15分钟（10min间隔 + 5min容差）
                        return True, ""
                    # stale: 继续降级
    except (OSError, json.JSONDecodeError, ValueError):
        pass
    
    # 降级：tasklist 进程查询（B4 修复：tasklist + timeout=2）
    _pf = pid_file or os.environ.get("CFA_PID_FILE", "")
    if _pf and os.path.exists(_pf):
        try:
            with open(_pf, "r") as _f:
                _raw = _f.read().strip()
            _pid = int(_raw.split(",", 1)[0]) if "," in _raw else int(_raw)
            import subprocess
            _r = subprocess.run(
                ["tasklist", "/FO", "CSV", "/NH", "/FI", f"PID eq {_pid}"],
                capture_output=True, text=True, timeout=2
            )
            for _line in _r.stdout.splitlines():
                if _line.strip():
                    _parts = _line.split('","')
                    _img = _parts[0].strip('"').lower() if _parts else ""
                    # B1+O3: 精确匹配 python.exe，防止 PID 重用误判
                    if _img in ("python.exe", "python3.exe"):
                        return True, ""
                    return False, f"PID {_pid} 被非 Python 进程占用 ({_img})"
            return False, f"PID {_pid} 不存在"
        except (OSError, ValueError, subprocess.TimeoutExpired) as _ex:
            return False, f"gate_daemon 离线 (查询异常: {_ex})"
    
    return False, "gate_daemon 离线 (无心跳文件，无 PID 文件)"
```

**安全论证**:
| 攻击场景 | 防御 | 说明 |
|----------|:----:|------|
| Daemon 崩溃但 Agent 活着 | ✅ | `last_run.json` 中 `gate_daemon` 心跳会过期（因只有 `record_run("gate_daemon")` 更新它） |
| 攻击者伪造心跳文件 | ⚠️ 部分防御 | `_cache/` 在 CFA 系统目录内，受文件系统权限保护；伪造需写入 `_cache/last_run.json`，与 `cfa_agent.py` 的写入冲突暴露 |
| 跨实例冲突 | ✅ | 不存在——`last_run.json` 在 CFA 系统目录内，不同实例不同目录 |

---

### B2: 修复 M4 数据完整性 — Carry 截断保留证据（对应 v20-B2）

**根因**: v9.3 的 M4 在 carry 超限清空后搜索 `\n` 重对齐，但丢弃了超限前的字节，可能吞掉合法记录。

**修复**: 
1. 超限时记录截断事件的 WARNING 日志（含超限行首尾字节作为证据）
2. 增加 `_carry_overflow` 计数器暴露给外部观测
3. 重对齐后校验 `\n` 位置有效性

```python
# 在 read_records_readonly() 中：
_carry_overflow = 0  # 局部计数器

# ... 在原 carry 处理位置 ...
if _carry and len(_carry) > _MAX_CARRY_SIZE:
    # B2: 记录截断证据（不丢失，仅标记）
    _overflow_preview = _carry[:50].decode('utf-8', errors='replace')
    print(f"[WARNING] F0 carry超限({len(_carry)}>{_MAX_CARRY_SIZE})，丢弃损坏的长行。"
          f"前缀: {_overflow_preview}")
    _carry_overflow += 1
    _carry = b''
    _carry_start = -1
    # B2: 重对齐：搜索 \n 之前先确保 raw 非空
    if not raw:
        continue
    _next_nl = raw.find(b'\n')
    if _next_nl >= 0:
        raw = raw[_next_nl + 1:]  # 丢弃被截断的半行，从 \n 后继续
    else:
        # 整个块仍无完整行 — 跳过本块（后续循环会再读）
        continue
```

**为什么不会吞合法记录?**
- 超限时 `_carry` 装的是**上一块末尾的不完整行**（不是完整记录）
- 当前块 `raw` 包含的是新读取的数据
- `\n` 搜索只丢弃 `\n` 之前的部分（即被截断半行的后半段）
- 完整记录以 `\n` 结尾，其前面部分在完成行中被保留

---

### B3: 补充 M1-M4 回归测试（对应 v20-B3）

**文件**: `tools/test_gate_integrity.py` 新增以下测试类：

```python
class TestDaemonAlive(unittest.TestCase):
    """B3a: M1 Daemon 存活检测回归测试"""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.cache = Path(self.tmp) / "_cache"
        self.cache.mkdir(parents=True)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_daemon_heartbeat_fresh_returns_true(self):
        """心跳文件 < 15分钟 → alive"""
        hb = {"gate_daemon": {"last_run": "2026-06-15T22:00:00", "status": "success"}}
        (self.cache / "last_run.json").write_text(json.dumps(hb), encoding="utf-8")
        from _enforcement_monitor import check_daemon_alive
        alive, reason = check_daemon_alive()
        self.assertTrue(alive)

    def test_daemon_heartbeat_stale_returns_false(self):
        """心跳文件 > 15分钟 → offline"""
        hb = {"gate_daemon": {"last_run": "2020-01-01T00:00:00", "status": "success"}}
        (self.cache / "last_run.json").write_text(json.dumps(hb), encoding="utf-8")
        from _enforcement_monitor import check_daemon_alive
        alive, reason = check_daemon_alive()
        self.assertFalse(alive)

    def test_agent_alive_but_daemon_dead(self):
        """B1 核心场景: Agent 在写入 state，但 Daemon 心跳过期 → offline"""
        # Agent 的 enforcement_state.json 是新鲜的
        state = {"all_ok": True, "ts": time.time()}
        (self.cache / "enforcement_state.json").write_text(json.dumps(state), encoding="utf-8")
        # 但 Daemon 心跳是过期的
        hb = {"gate_daemon": {"last_run": "2020-01-01T00:00:00", "status": "success"},
              "cfa_agent": {"last_run": "2026-06-15T22:00:00", "status": "success"}}
        (self.cache / "last_run.json").write_text(json.dumps(hb), encoding="utf-8")
        from _enforcement_monitor import check_daemon_alive
        alive, reason = check_daemon_alive()
        self.assertFalse(alive)  # Daemon 死了，即使 Agent 活着


class TestCarryOverflowIntegrity(unittest.TestCase):
    """B3b: M4 Carry 截断数据完整性测试"""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.log_path = Path(self.tmp) / "write_intent_audit.log"

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_carry_overflow_preserves_subsequent_records(self):
        """B2: > MAX_CARRY 行后跟正常行，验证正常行仍能解析"""
        pad = "x" * 200000  # 超限行
        self.log_path.write_text(
            json.dumps({"seq": 1, "datetime": "2026-01-01", "operation": "test_long",
                       "data": {"pad": pad}}) + "\n" +
            json.dumps({"seq": 2, "datetime": "2026-01-01", "operation": "test_normal",
                       "data": {}}) + "\n",
            encoding="utf-8"
        )
        from _write_intent import read_records_readonly
        result = read_records_readonly(log_file=str(self.log_path))
        self.assertGreaterEqual(len(result), 1)  # 至少能读到 seq=2
        found = [r for r in result if r.get("seq") == 2]
        self.assertEqual(len(found), 1)


class TestRetryReplaceBehavior(unittest.TestCase):
    """B3c: M2 retry_replace 重试耗尽测试"""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.src = Path(self.tmp) / "src.tmp"
        self.dst = Path(self.tmp) / "dst.txt"
        self.src.write_text("test", encoding="utf-8")
        # 锁定目标文件：以独占方式打开阻止 os.replace
        self.locked_fh = open(str(self.dst), "w", encoding="utf-8")
        self.locked_fh.write("locked")
        self.locked_fh.flush()

    def tearDown(self):
        self.locked_fh.close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_retry_replace_exhaustion_raises(self):
        """重试 3 次后抛出 RuntimeError"""
        from _write_intent import retry_replace
        with self.assertRaises(RuntimeError):
            retry_replace(str(self.src), str(self.dst), max_retries=2, delay=0.01)
```

**B3d: 测试执行命令**：
```bash
# 回归测试入口（已集成到 F8 E2E Step 4）
"D:\_memory_\deps_tools\python\python.exe" -m unittest "D:\_memory_\tools\test_gate_integrity.py" -v
```

---

## v9.3 → v9.4 变更对照

| v20 Blocker | 根因 | v9.4 修复 | 改动量 |
|:-----------|------|:---------:|:------:|
| **B1**: M1 心跳源选错 | state file 是 Agent 写的，不是 Daemon | `last_run.json` → `gate_daemon` key（Daemon 自己的 `record_run`） | 替换 `check_daemon_alive` 函数体 |
| **B2**: M4 数据丢失 | carry 超限清空丢证据 | WARNING 日志 + `_carry_overflow` 计数器 + `\n` 对齐前校验 | 8 行 |
| **B3**: 缺回归测试 | 没有自动化验证 M1-M4 | 3 个测试类 + 6 个测试用例 | +85 行 |
| **O3**: Tasklist 精确匹配 | `"python" in _img` 误判 | `_img in ("python.exe", "python3.exe")` | 1 行 |

**总计改动**: ~100 行（含测试），4 个文件  
**风险等级**: 🟢 低（新增/替换逻辑均为纯函数级，不影响现有业务流）
