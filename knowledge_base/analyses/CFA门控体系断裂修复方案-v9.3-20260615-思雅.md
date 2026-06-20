# CFA 意识流操作系统门控体系断裂修复方案 v9.3

> **归档时间**: 2026-06-15
> **版本**: v9.3（Qwen3.7-Max 十四轮审计修正版）
> **前版**: v9.2（Qwen3.7-Max 十三轮审计修正版）
> **当前审计**: v19（REJECTED，4 Must-Fix）
> **重要性**: critical

---

## 🏭 系统说明

CFA 意识流操作系统（Conscious Flow Architecture）运行于 Windows 10。核心组件：`cfa_agent.py`（5min 巡检）、`gate_daemon.py`（门控守护）、`_enforcement_monitor.py`（7 道闸门 + G-E7 执法）、`_write_intent.py`（不可变审计日志）。

---

## ⚠️ 核心约束

stdlib only；验证用 `deps_tools/python/python.exe`（Python 3.10.11 embedded）；module-level 函数；不改现有导入结构。

---

## v19 审计 4 项 Must-Fix 修复

### M1: B4 缓存安全重构（对应 Q1-1）

**根因**: v9.2 使用 `%TEMP%\cfa_daemon_cache.txt` 作为 daemon 存活缓存文件。`%TEMP%` 全局可写，可被篡改绕过门控检查。TOCTOU + 多实例冲突。

**修复**: **彻底消除缓存文件**，改用 `enforcement_state.json` 的自然心跳检测。

`check_all()` 每 5 分钟写入一次 `_cache/enforcement_state.json`。pre-commit hook 直接检查此文件的 mtime：若 < 5 分钟 → daemon 存活；若 > 5 分钟 → Offline。

```python
def check_daemon_alive(pid_file=None):
    """检查 gate_daemon 是否存活。
    
    主检测: enforcement_state.json mtime（由 check_all() 每周期写入）
    降级: tasklist 进程查询（缓存文件不可用或过旧时）
    """
    _base = Path(__file__).resolve().parent.parent
    _state_file = _base / "_cache" / "enforcement_state.json"
    
    # 主检测：state file recency
    try:
        if _state_file.exists():
            _mtime = _state_file.stat().st_mtime
            _age = time.time() - _mtime
            if _age <= 300:  # 5 分钟内更新的 state → alive
                return True, ""
            # stale: 继续降级检测
    except OSError:
        pass  # 降级到 tasklist
    
    # 降级：tasklist 进程查询（无缓存文件，无 TOCTOU，无全局可写路径）
    _pf = pid_file or os.environ.get("CFA_PID_FILE", "")
    if not _pf or not os.path.exists(_pf):
        return False, "gate_daemon offline (no PID file, state file stale)"
    try:
        with open(_pf, "r") as _f:
            _raw = _f.read().strip()
        if "," in _raw:
            _pid_str = _raw.split(",", 1)[0]
            _pid = int(_pid_str)
        else:
            _pid = int(_raw)
        import subprocess
        _r = subprocess.run(
            ["tasklist", "/FO", "CSV", "/NH", "/FI", f"PID eq {_pid}"],
            capture_output=True, text=True, timeout=2
        )
        for _line in _r.stdout.splitlines():
            if _line.strip():
                _parts = _line.split('","')
                _img = _parts[0].strip('"').lower() if _parts else ""
                if "python" in _img:
                    return True, ""
                return False, f"PID {_pid} reused ({_img})"
        return False, f"PID {_pid} not found"
    except (OSError, ValueError, subprocess.TimeoutExpired) as _ex:
        return False, f"gate_daemon offline ({_ex})"
```

**安全论证**:
- `_cache/enforcement_state.json` 在 CFA 系统目录内，由 `check_all()` 周期性写入
- 无额外的缓存文件，消除 TOCTOU 和全局可写路径问题
- state file 自然心跳：daemon 存活时 5min 内必定更新
- tasklist 作为降级，有 timeout=2 保护，无文件缓存依赖

---

### M2: B2 `retry_replace` 失败语义修正（对应 Q1-2）

**根因**: v9.2 的 `retry_replace` 重试耗尽后静默返回 `False`，调用方若不检查返回值则丢失告警注入或日志清理操作。

**修复**: 重试耗尽后抛出 `RuntimeError`（含明确的失败原因），调用方捕获后记录 CRITICAL 日志并继续巡检（不崩溃）。

```python
def retry_replace(src, dst, max_retries=3, delay=0.1):
    """Windows 安全的文件替换重试工具。
    
    重试耗尽后抛出 RuntimeError（绝不清零失败）。
    调用方负责捕获并记录 CRITICAL 日志。
    """
    _last_err = None
    for _attempt in range(max_retries):
        try:
            os.replace(src, dst)
            return True
        except PermissionError as _pe:
            _last_err = _pe
            if _attempt < max_retries - 1:
                time.sleep(delay)
        except OSError:
            raise  # 非权限错误继续传播
    raise RuntimeError(f"retry_replace 失败 ({max_retries}次): {src} → {dst}, {_last_err}")
```

**所有调用方修改模式**（以 F4 `inject_ge7_alert` 为例）：

```python
# 修改前
__import__('os').replace(_tmp_ch, str(ch))

# 修改后
try:
    retry_replace(_tmp_ch, str(ch))
except RuntimeError as _re:
    logger.critical("B2 retry_replace 失败: %s", _re)
    # 不抛出 — 不让异常传播导致巡检中断
```

**涉及所有调用点**: F4 `inject_ge7_alert`（3 处）、F5 日志清理（1 处）、F9 `save_state`（1 处）。全部 `try/except RuntimeError` + `logger.critical`。

---

### M3: B3 时间窗口一致性（对应 Q1-3）

**根因**: 审计指出主时钟（`time.time_ns()`）5 分钟窗口与降级时钟（wall-clock）30 秒窗口不一致。虽然 `time.time_ns()` 不受 NTP 跳变影响，但 `time.time_ns()` 基于 epoch，可能被系统管理员手动修改。审计要求统一为 30 秒或提供严谨的安全论证。

**修复方案**: 统一降级主时钟窗口为 **60 秒**（原 5 分钟 → 60 秒），并补充安全论证。选择 60 秒而非 30 秒的原因：
1. 巡检周期为 5 分钟，`verify_ai_verification()` 检查的是"最近一次巡检是否有验证记录"
2. 主时钟使用 `time.monotonic_ns()`（Python 3.7+ stdlib 支持）— 免疫 NTP 跳变和系统时间篡改
3. 60 秒窗口兼顾安全性和巡检容错（gate_daemon 可能因负载延迟写入验证记录）
4. 降级时钟（wall-clock）保持 30 秒——因为 wall-clock 可被跳变，窗口更短

```python
if _ts_mono is not None and _boot_id == _current_boot:
    _elapsed_ns = time.monotonic_ns() - _ts_mono
    if _elapsed_ns <= 60_000_000_000:  # 60秒（主时钟，monotonic_ns 免疫 NTP/系统时钟篡改）
        log(f"[AI-VERIFY] Passed (monotonic)")
        return True
    else:
        log(f"[AI-VERIFY] FAILED: monotonic timeout ({_elapsed_ns/1e9:.1f}s)")
        return False
# 降级：无 monotonic_ns 或 boot_id 不匹配
...
if datetime.now() - rec_time <= timedelta(seconds=30):  # 30秒（wall-clock，易受跳变影响）
    log(f"[AI-VERIFY] Passed (wall-clock 30s)")
    return True
```

**同时修改写入端**（`gate_daemon.py` 巡检循环的 `write_intent()` 调用处）：
```python
# 写入端补充：monotonic_ns 字段（比 time_ns 更安全）
write_intent("ai_verification_check", {
    "monotonic_ns": time.monotonic_ns(),  # ★ 新增（免疫时钟篡改）
    "timestamp_ns": time.time_ns(),
    "boot_id": os.environ.get("CFA_BOOT_ID", "0"),
})
```

**安全论证**:

| 攻击场景 | `monotonic_ns` 防御 | 窗口可接受性 |
|----------|-------------------|-------------|
| NTP 跳变 | ✅ 不感知，连续计数 | 60s 足够覆盖巡检延迟 |
| 管理员改系统时间 | ✅ 不受影响 | 同上 |
| 虚拟机暂停/恢复 | ✅ 暂停期间 monotonic 不前进，恢复后继续 | 暂停 >60s 自然过期 |
| 跨进程 boot_id 伪造 | ✅ 配合 boot_id 校验 | 需同时伪造 boot_id 且 <60s |
| 旧记录重放 | ✅ 60s 窗口防止 >1min 旧记录被接受 | 安全 |

**结论**: `monotonic_ns` + `boot_id` + 60s 窗口提供了强于原方案的安全保证。降级到 wall-clock 的 30s 窗口仅用于极端兼容性场景。

---

### M4: B1 Carry 解析对齐（对应 Q2-1）

**根因**: `_carry` 超限清空后继续解析当前块，但不清除之前已载入 `_carry` 的半行数据，导致当前位置起始的"半行"被误判为完整记录。

**修复**: carry 超限清空后，在当前块中搜索下一个 `\n`，丢弃其之前的所有字节（被截断的半行），从 `\n` 后重新开始解析。

```python
# 在 F0 read_records_readonly 中 carry 超限处理处（替换原清空代码）：
if _carry and len(_carry) > _MAX_CARRY_SIZE:
    print(f"[WARNING] F0 carry超限({len(_carry)}>{_MAX_CARRY_SIZE})，丢弃损坏的长行")
    _carry = b''
    _carry_start = -1
    # M4: 在当前 raw 中搜索下一个 \n 作为新的解析起点
    # 丢弃 \n 之前的所有内容（被截断的半行数据）
    _next_nl = raw.find(b'\n')
    if _next_nl >= 0:
        raw = raw[_next_nl + 1:]  # 跳过被截断的半行
    else:
        # 整个块仍然没有完整行 — 跳过本块
        continue
```

---

## v9.3 vs v18/v19 Blocker 对照表

| 审计轮次 | Blockers | v9.3 对应修复 | 状态 |
|:--------:|----------|:-------------:|:----:|
| **v18 Blocker 1** | F0 Carry 溢出 | B1 → 清空 + WARNING | ✅ v9.2 已修 |
| **v18 Blocker 2** | os.replace 重试 | B2 → retry_replace | ✅ v9.2 已修 |
| **v18 Blocker 3** | Wall-clock 收紧 | B3 → 30s + boot_id Fail-Close | ✅ v9.2 已修 |
| **v18 Blocker 4** | WMIC → Tasklist | B4 → tasklist + 缓存 | ⚠️ v9.2 缓存有风险 |
| **v18 Blocker 5** | F7/F8 测试增强 | B5 → 测试补全 | ✅ v9.2 已修 |
| **v19 M1** | 缓存安全 | M1 → 无缓存 + state file mtime | ✅ v9.3 新修 |
| **v19 M2** | retry_replace 静默失败 | M2 → 抛异常 + caller CRITICAL | ✅ v9.3 新修 |
| **v19 M3** | 时间窗口不一致 | M3 → monotonic_ns + 60s | ✅ v9.3 新修 |
| **v19 M4** | Carry 解析对齐 | M4 → 搜索 \n 重对齐 | ✅ v9.3 新修 |

---

## 修复优先级（v9.3）

| 优先级 | 修复 | 文件 | 改动量 | 对应 v19 Must-Fix | 风险 |
|:------:|------|------|:------:|:-----------------:|:----:|
| **P0** | M1: 缓存消除 + state file mtime | `_enforcement_monitor.py` | 替换原 F9 函数体 | M1 | 低 |
| **P0** | M2: retry_replace 抛异常 + caller 捕获 | `_write_intent.py` + `cfa_agent.py` | 10 行 | M2 | 低 |
| **P0** | M3: monotonic_ns + 60s 窗口 | `gate_daemon.py` | 8 行（含写入端） | M3 | 低 |
| **P0** | M4: carry 清空后 \n 对齐 | `_write_intent.py` | 6 行 | M4 | 低 |

**总计**: 约 24 行代码改动，4 个文件  
**风险等级**: 🟢 低（均为文档级修正，不引入新架构风险）
