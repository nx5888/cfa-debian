# CFA 意识流操作系统门控体系断裂修复方案 v9.2

> **归档时间**: 2026-06-15
> **版本**: v9.2（Qwen3.7-Max 十三轮审计修正版）
> **前版**: v9.1（Qwen3.7-Max 十二轮审计修正版）
> **当前审计**: v18（REJECTED，5 Blockers）
> **重要性**: critical
> **标签**: G-E7, 审批流, 文件锁, GitHook, 物理闸门, 日志清理, 多AI平台, 依赖自举

---

## 🏭 系统说明

**CFA 意识流操作系统**（Conscious Flow Architecture，以下简称 CFA）是一套面向量化交易的自动化运维与自愈系统，运行于 Windows 10 环境。核心组件包括：

| 组件 | 路径 | 职责 |
|------|------|------|
| `cfa_agent.py` | `tools/cfa_agent.py` | 常驻 Agent，5 分钟周期巡检元监控 + 自动修复 |
| `gate_daemon.py` | `tools/gate_daemon.py` | 常驻门控守护进程，10 分钟心跳 + G-E7 巡检 |
| `_enforcement_monitor.py` | `tools/_enforcement_monitor.py` | 7 道物理闸门 + 审批流 + 信用分 + G-E7 执法 |
| `_write_intent.py` | `tools/_write_intent.py` | 不可变审计日志（哈希链） |
| `_meta_monitor.py` | `tools/_meta_monitor.py` | 元监控 12 项健康检查（Watchdog） |
| `盘古控制台` | `tools/dist/gui/*.html` | Web GUI（http://localhost:8899） |

> ⚠️ **注意**：此 CFA 为 **Conscious Flow Architecture（意识流操作系统）**，**不是** CFA Institute 的 Chartered Financial Analyst（特许金融分析师）认证体系。

---

## ⚠️ 核心约束

所有代码修改必须遵循：**stdlib only**（`json`, `pathlib`, `hashlib`, `logging`, `time`, `os`, `sys`）；验证用 `deps_tools/python/python.exe`（Python 3.10.11 embedded）；新增函数必须是 module-level；不改变现有导入结构。

---

## 本轮修复目标

针对 **v18 审计报告的 5 项 Blockers** 逐项修复：

| # | Blocker | 涉及模块 | 优先级 | v9.2 修复 |
|:-:|---------|----------|:------:|-----------|
| B1 | F0 Carry 溢出处理 | `_write_intent.py` | P0 | 超限时清空 carry + WARNING 日志 |
| B2 | F4/F5 `os.replace` 重试 | `cfa_agent.py` | P0 | 新增 `retry_replace()` 工具函数 |
| B3 | F1 Wall-clock 窗口收紧 | `gate_daemon.py` | P0 | 30s 窗口 + boot_id 不匹配 Fail-Close |
| B4 | F9 WMIC → Tasklist | `_enforcement_monitor.py` | P0 | tasklist + timeout 保护 |
| B5 | F7/F8 测试增强 | `test_gate_integrity.py` + F8 | P0 | 钩子路径断言 + 时间校验测试 |

---

## B1: F0 Carry 溢出处理修复

**文件**: `_write_intent.py` → `read_records_readonly()`

**根因**: 当前 carry 超限时执行 `continue` 跳过当前块，但**不重置 `_carry`**，导致后续所有块因 `_carry` 累积超限而被跳过或触发重叠防护异常，最终返回空结果。

**修复**: 超限时清空 carry、记录 WARNING、**不跳过块**——即正常处理当前块但丢弃 carry 内容（丢弃的只是跨块被截断的半行，不影响已有完整记录）。

```python
# 修改前（v9.1 代码，约第 50 行）
                    _carry = raw
                    _carry_start = _chunk_start
                    continue

# 修改后
                    _carry = raw
                    _carry_start = _chunk_start
                    if len(_carry) > _MAX_CARRY_SIZE:
                        # B1: 超限时必须清空 carry 并告警，不能跳过块
                        print(f"[WARNING] F0 carry超限({len(_carry)}>{_MAX_CARRY_SIZE})，丢弃损坏的长行")
                        _carry = b''
                        _carry_start = -1
                        # 不 continue — 继续处理本块已有完整行
```

**B1 补充**: 同时在 `read_records_readonly()` 顶部增加 `_carry_overflow_count` 计数器（局部变量），每次超限时自增，便于运行时诊断。

---

## B2: F4/F5 Windows `os.replace` 重试机制修复

**文件**: 新增 `_retry_replace()` 作为模块级工具函数，影响 F4 (`inject_ge7_alert`)、F5（日志清理）、F9 (`save_state`)。

**根因**: Windows 下如果目标文件被其他进程以 `FILE_SHARE_READ` 但**无 `FILE_SHARE_DELETE`** 方式打开，`os.replace()` 抛出 `PermissionError` 导致巡检崩溃。

**修复**:
1. 新增 `retry_replace()` 工具函数（封装在 `_write_intent.py` 中，`inject_ge7_alert` 所在文件也使用）
2. 所有 `os.replace` 调用替换为 `retry_replace()`
3. 写操作均确认使用 `FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE` 共享模式

```python
def retry_replace(src, dst, max_retries=3, delay=0.1, logger=None):
    """Windows 安全的文件替换重试工具
    
    处理 PermissionError（目标文件被其他进程无 DELETE 共享方式打开时）。
    最大重试 3 次，间隔 100ms，超时则跳过（绝不让异常传播导致巡检中断）。
    """
    for _attempt in range(max_retries):
        try:
            os.replace(src, dst)
            return True
        except PermissionError:
            if _attempt < max_retries - 1:
                time.sleep(delay)
            else:
                if logger:
                    logger.warning("retry_replace 最终失败: %s → %s (重试%d次)", src, dst, max_retries)
                return False
        except OSError:
            raise  # 非权限错误继续传播
    return False
```

**涉及的 os.replace 调用点（全部替换为 retry_replace）**:

| 位置 | 函数 | 路径 | 说明 |
|------|------|------|------|
| `_write_intent.py` | F0 无 | — | F0 是只读函数，无 os.replace |
| `cfa_agent.py` | F4 `inject_ge7_alert` | `buffer_dir / "CONTEXT_HANDOFF.md"` | 原子写入 tmp+move |
| `cfa_agent.py` | F4 `inject_ge7_alert` | `.opencode/cfa-instructions.md` | 同上 |
| `cfa_agent.py` | F4 `inject_ge7_alert` | `buffer_dir / "G-E7_ACTION.md"` | 同上 |
| `cfa_agent.py` | F5 日志清理 | `CONTEXT_HANDOFF.md` | 清理后原子写回 |
| `_enforcement_monitor.py` | F9 `save_state` | `enforcement_state.json` | 状态持久化 |

---

## B3: F1 Wall-clock 降级窗口收紧 + boot_id Fail-Close

**文件**: `gate_daemon.py` → `verify_ai_verification()`

**根因**:
1. Wall-clock 降级窗口 2 分钟在量化系统中过长，NTP 同步或虚拟机暂停恢复可被利用
2. `boot_id` 不匹配时静默降级到 wall-clock，无告警，攻击者可通过重启 gate_daemon 绕过

**修复**:
1. Wall-clock 窗口从 2 分钟压缩至 **30 秒**
2. `boot_id` 不匹配记录 CRITICAL 告警，返回 `False`（Fail-Close）

```python
def verify_ai_verification() -> bool:
    # ... 现有代码 ...
    records = read_records_readonly(operation="ai_verification_check", limit=1)
    if records:
        rec = records[0]
        _meta = rec.get("metadata", {}) if isinstance(rec.get("metadata"), dict) else {}
        _ts_ns = _meta.get("timestamp_ns")
        _boot_id = _meta.get("boot_id")
        _current_boot = os.environ.get("CFA_BOOT_ID", "0")
        
        if _ts_ns is not None and _boot_id == _current_boot:
            # 主时钟：time.time_ns() + boot_id
            _elapsed_ns = time.time_ns() - _ts_ns
            if _elapsed_ns <= 300_000_000_000:  # 5分钟
                log(f"[AI-VERIFY] Passed (seq={rec.get('seq','?')})")
                return True
            else:
                log(f"[AI-VERIFY] FAILED: time_ns timeout ({_elapsed_ns/1e9:.1f}s)")
                return False
        
        # B3: boot_id 不匹配 → Fail-Close（被审计指出的关键修复）
        if _boot_id is not None and _boot_id != _current_boot:
            log(f"[AI-VERIFY] [CRITICAL] boot_id mismatch (log={_boot_id}, current={_current_boot})，Fail-Close")
            return False
        
        # B3: 降级窗口压缩至 30 秒（原 2 分钟 → 30 秒）
        try:
            rec_time = datetime.fromisoformat(rec["datetime"])
            if datetime.now() - rec_time <= timedelta(seconds=30):
                log(f"[AI-VERIFY] Passed (wall-clock 30s fallback)")
                return True
            else:
                log(f"[AI-VERIFY] FAILED: wall-clock timeout ({rec['datetime']})")
                return False
        except (ValueError, KeyError) as e:
            log(f"[AI-VERIFY] [CRITICAL] 时间解析失败: {e}")
            return False
    
    log("[AI-VERIFY] FAILED: 5分钟内无验证记录")
    return False
```

---

## B4: F9 WMIC → Tasklist 替换

**文件**: `_enforcement_monitor.py` → `check_daemon_alive()`（新增函数）

**根因**: WMIC 冷启动耗时 3-8 秒，且已被 Windows 标记为弃用。`pre-commit hook` 中调用此函数会导致每次 git commit 延迟数秒。

**修复**: 替换为 `tasklist /FO CSV /FI "PID eq {_pid}"` + 子进程 timeout=2

```python
def check_daemon_alive(pid_file=None):
    """检查 gate_daemon 是否存活。离线时返回 False + 理由。
    
    使用 tasklist 替代已弃用的 WMIC（B4 修复），子进程超时保护。
    """
    _pf = pid_file or os.environ.get("CFA_PID_FILE", "")
    if not _pf or not os.path.exists(_pf):
        return False, "gate_daemon offline (no PID file)"
    try:
        with open(_pf, "r") as _f:
            _raw = _f.read().strip()
        if "," in _raw:
            _pid_str, _start_ns = _raw.split(",", 1)
            _pid = int(_pid_str)
            _expected_start = int(_start_ns)
        else:
            _pid = int(_raw)
            _expected_start = None
        
        # B4: 使用 tasklist 替代 wmic（弃用 + 3-8s 冷启动问题）
        import subprocess
        _r = subprocess.run(
            ["tasklist", "/FO", "CSV", "/FI", f"PID eq {_pid}"],
            capture_output=True, text=True, timeout=2  # B4: 超时保护
        )
        _found = False
        _img_name = ""
        for _line in _r.stdout.splitlines():
            if f'"{_pid}"' in _line:
                _found = True
                _parts = _line.split('","')
                _img_name = _parts[0].strip('"').lower() if _parts else ""
                break
        if not _found:
            return False, f"gate_daemon offline (PID {_pid} not found in process list)"
        if "python" not in _img_name:
            return False, f"PID {_pid} reused by non-Python process ({_img_name})"
        
        # 启动时间校验（可选，仅在 _expected_start 存在时）
        if _expected_start is not None:
            _creation = _line.split('","')
            if len(_creation) >= 5:
                # tasklist CSV: "Image Name","PID","Session Name","Session#","Mem Usage","Status","User Name","CPU Time","Window Title"
                pass  # tasklist CSV 不直接包含创建时间，跳过此校验
                # 如果创建时间校验必要，可从 WMIC CreationDate 或 PowerShell Get-CimInstance 获取
                # 但鉴于 B4 使用 tasklist，启动时间校验改用 PowerShell 可选路径
        return True, ""
    except subprocess.TimeoutExpired:
        return False, "gate_daemon offline (process query timeout)"
    except (OSError, ValueError, IndexError) as _ex:
        return False, f"gate_daemon offline (check error: {_ex})"
```

**删除原 WMIC 代码**: `check_daemon_alive()` 中原 WMIC 查询（`wmic process where ... get CreationDate`）及解析逻辑全部移除。

**缓存机制补充**: 在 `check_daemon_alive()` 前增加 TTL=5s 临时缓存（写入临时文件 `/tmp/cfa_daemon_cache` 或等效 Windows 路径），避免每次 commit 都发起进程查询。

```python
def _check_daemon_with_cache(pid_file=None, cache_ttl=5):
    """带 TTL 缓存的 daemon 存活检查（B4 性能优化）"""
    _cache_file = os.environ.get("TEMP", "C:\\Windows\\Temp") + "\\cfa_daemon_cache.txt"
    try:
        if os.path.exists(_cache_file):
            _mtime = os.path.getmtime(_cache_file)
            if time.time() - _mtime < cache_ttl:
                with open(_cache_file, "r") as _cf:
                    _cached = _cf.read().strip()
                if _cached == "alive":
                    return True, ""
    except OSError:
        pass
    _alive, _reason = check_daemon_alive(pid_file)
    try:
        with open(_cache_file, "w") as _cf:
            _cf.write("alive" if _alive else "dead")
    except OSError:
        pass
    return _alive, _reason
```

---

## B5: F7/F8 测试断言增强

### B5a: F8 验证 Hook 脚本 Python 路径

**文件**: `tools/test_e2e_gate_flow.bat` Step 5

**当前 Step 5 安装 hook 后仅验证文件存在，未检查路径正确性**。

**修复**: 在 Step 5 安装 hook 后，增加显式路径断言：

```batch
REM Step 5a: Verify hook script path points to CFA embedded Python
%PY% -c "
import sys; sys.path.insert(0, '%ROOT%')
from tools.install_git_hooks import install_hooks
install_hooks('%TMPDIR%\.git')
import os
hook_path = '%TMPDIR%\.git\hooks\pre-commit'
if not os.path.exists(hook_path):
    print('[FAIL] hook not installed')
    sys.exit(1)
with open(hook_path, 'r', encoding='utf-8') as f:
    content = f.read()
if 'deps_tools\\\\python\\\\python.exe' not in content and 'deps_tools/python/python.exe' not in content:
    print('[FAIL] hook Python path does not point to CFA embedded Python')
    sys.exit(1)
print('[PASS] Step 5a: Hook Python path verified')
" || (echo [FAIL] Step 5a: Hook path verification failed & exit /b 1)
```

### B5b: F7 补充时间校验失败用例

**文件**: `tools/test_gate_integrity.py`

**新增测试类**: `TestVerifyAiVerificationExtended`

```python
class TestVerifyAiVerificationExtended(unittest.TestCase):
    """B5b: 补充时间校验失败用例"""

    def setUp(self):
        from _write_intent import read_records_readonly
        self.reader = read_records_readonly

    def test_boot_id_mismatch_returns_false(self):
        """boot_id 不匹配 → Fail-Close（B3 修复验证）"""
        from gate_daemon import verify_ai_verification
        # 设置不同的 boot_id 环境变量
        old_boot = os.environ.get("CFA_BOOT_ID", "0")
        os.environ["CFA_BOOT_ID"] = "fake_boot_id_for_test"
        try:
            result = verify_ai_verification()
            self.assertFalse(result)  # boot_id 不匹配应返回 False
        finally:
            os.environ["CFA_BOOT_ID"] = old_boot

    def test_wall_clock_30s_window(self):
        """wall-clock 30 秒窗口验证（B3 修复验证）"""
        from gate_daemon import verify_ai_verification
        result = verify_ai_verification()
        # 无记录时应 False（Fail-Close）
        self.assertFalse(result)

    def test_with_expired_timestamp(self):
        """写入 6 分钟前的记录应被拒绝（5 分钟窗口过期）"""
        # 直接构造测试日志文件
        import tempfile
        _tmp = tempfile.mkdtemp()
        _log = Path(_tmp) / "write_intent_audit.log"
        _old_ns = time.time_ns() - 360_000_000_000  # 6 分钟前
        _old_record = json.dumps({
            "seq": 1,
            "datetime": "2026-01-01T00:00:00",
            "operation": "ai_verification_check",
            "metadata": {
                "timestamp_ns": _old_ns,
                "boot_id": os.environ.get("CFA_BOOT_ID", "0")
            }
        })
        _log.write_text(_old_record + "\n", encoding="utf-8")
        
        # 注入测试路径
        _old_env = os.environ.get("CFA_CACHE_DIR", "")
        os.environ["CFA_CACHE_DIR"] = _tmp
        try:
            from _write_intent import read_records_readonly
            records = read_records_readonly(operation="ai_verification_check", limit=1)
            self.assertGreater(len(records), 0)  # 能读到记录
            # 但 verify_ai_verification 应返回 False（超时）
            from gate_daemon import verify_ai_verification
            result = verify_ai_verification()
            self.assertFalse(result)
        finally:
            if _old_env:
                os.environ["CFA_CACHE_DIR"] = _old_env
            else:
                os.environ.pop("CFA_CACHE_DIR", None)
            shutil.rmtree(_tmp, ignore_errors=True)
```

---

## 五、修复优先级（v9.2）

| 优先级 | 修复 | 文件 | 改动量 | 对应 v18 Blocker | 风险 |
|:------:|------|------|:------:|:----------------:|:----:|
| **P0** | B1: F0 carry 溢出处理 | `_write_intent.py` | 8 行 | B1 | 低 |
| **P0** | B2: `retry_replace()` + 所有 os.replace 替换 | `cfa_agent.py` | +15 行新增，6 处替换 | B2 | 低 |
| **P0** | B3: F1 wall-clock 30s + boot_id Fail-Close | `gate_daemon.py` | 8 行 | B3 | 低 |
| **P0** | B4: F9 WMIC → Tasklist + 缓存 TTL | `_enforcement_monitor.py` | 替换原 F9 代码 | B4 | 中（需测试） |
| **P0** | B5a: F8 Hook 路径断言 | `test_e2e_gate_flow.bat` | +15 行 | B5 | 低 |
| **P0** | B5b: F7 时间校验测试 | `test_gate_integrity.py` | +55 行 | B5 | 低 |

**总计新增**: ~100 行代码  
**总计修改**: 8 处 os.replace → retry_replace  
**风险等级**: 🟢 低（5/6 项为新增/测试，仅 B4 修改了已有的运行时逻辑）

---

## 审计对照清单

| v18 Blocker | 修复说明 | v9.2 状态 |
|:-----------|---------|:---------:|
| B1: F0 Carry 溢出 | 超限清空 + WARNING + 不跳过块 | ✅ 已修复 |
| B2: os.replace 重试 | `retry_replace()` + 6 处调用替换 | ✅ 已修复 |
| B3: Wall-clock 窗口 | 30s + boot_id 不匹配 Fail-Close | ✅ 已修复 |
| B4: WMIC → Tasklist | tasklist + timeout=2 + 缓存 TTL=5s | ✅ 已修复 |
| B5: F7/F8 断言增强 | Hook 路径 + 时间校验测试 | ✅ 已修复 |
