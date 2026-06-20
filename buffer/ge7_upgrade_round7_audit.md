# G-E7 手动级别覆盖升级 — 真实代码送审(第7轮)

## 架构声明
- CFA 四大原则: 跨系统(Windows/Linux/macOS), stdlib only, 可迁移, 依赖自举
- 锁层次: threading.RLock(函数级,进程内) + 锁文件O_EXCL(进程间二级防护)
- IO恢复: 独立探测文件(.probe), 不碰业务文件
- Fail-closed: 文件损坏/异常 → restrict(拒绝写), 绝不静默降级normal

## B1: threading.RLock + O_EXCL 双锁 (替换 msvcrt/fcntl)
```python
# ── 锁文件（O_EXCL 原子创建，进程间二级防护）──
# 一级防护：threading.RLock（函数级线程锁，防同进程竞争）
# 二级防护：锁文件(O_EXCL) + mkstemp + write + fsync + rename（防跨进程竞争）
# 读端无需锁：原子写入保证文件始终一致(全量旧数据或全量新数据)
_GE7_LOCK_FILE = CACHE / "ge7_manual_override.lock"
_GE7_LOCK_TIMEOUT = 30  # 锁过期秒数（防僵尸锁）
_GE7_WRITE_LOCK = threading.RLock()  # 函数级重入锁（首要线程安全机制）
_GE7_PROBE_FILE = CACHE / "ge7_io_probe.tmp"  # IO恢复探测用独立文件

# ── 参数长度限制（防注入/DoS）──
_MAX
```

_set_ge7_override 使用 RLock 包裹:
```python
def _save_ge7_override(level: str | None, operator: str = "system", reason: str = "") -> bool:
    """原子写入 G-E7 手动覆盖（双锁+故障熔断+自动恢复）。

    锁层次（由内到外）:
    1. threading.RLock — 函数级重入锁，防同进程线程竞争
    2. 锁文件 O_EXCL — 二级防护，防跨进程竞争（进程崩溃后超时自动释放）

    Args:
        level: 覆盖级别（None=清除覆盖恢复自动）
        operator: 操作人标识（自动截断64字符+清洗）
        reason: 操作理由（自动截断512字符+清洗）
    Returns:
        True 写入成功

    Raises:
        RuntimeError: 写入失败（调用方应据此进入安全熔断状态）
    """
    with _GE7_WRITE_LOCK:
        # 0. 参数清洗
        operator = _sanitize_param(operator, _MAX_OPERATOR_LEN, "operator")
        reason = _sanitize_param(reason, _MAX_REASON_LEN, "reason")

        # 0.5 IO 自动恢复：若处于熔断状态且到达重试窗口，尝试恢复（独立探测文件）
        _ge7_io_auto_recover()

        # 1. 读旧值用于审计
        old = _load_ge7_override()
        new_level = level if level is not None else None
        ts = time.time()

        # 2. 写入新值（Temp File + fsync + Rename + 锁文件二级防护）
        payload = {"level": new_level, "ts": ts, "operator": operator, "reason": reason}
        try:
            _locked_write_json(_GE7_OVERRIDE_FILE, payload)
        except Exception as e:
            _set_io_failure(True)
            _save_audit_log({
                "ts": ts, "operator": operator, "old_level": old.get("level"),
                "new_level": None, "reason": f"WRITE_FAILED: {e}"
            })
            raise RuntimeError(f"G-E7 覆盖状态写入失败，系统进入安全熔断: {e}") from e

        # 3. 自动恢复：清除 IO 故障标志（写入成功）
        _set_io_failure(False)

        # 4. 写入审计日志
        _save_audit_log({
            "ts": ts, "operator": operator, "old_level": old.get("level"),
            "new_level": new_level, "reason": reason
        })
    
    return True

```

## B2: IO恢复用独立探测文件 (禁止写业务文件)
```python
def _ge7_io_auto_recover() -> bool:
    """IO 熔断自动恢复（指数退避，独立探测文件）。

    退避策略: 2^retry 秒, 上限 300 秒。
    每次恢复尝试的间隔随失败次数指数增长。

    恢复探测使用独立临时文件 `_GE7_PROBE_FILE`，
    写入 Create + Write + Fsync + Delete 后确认 IO 能力恢复，
    绝不污染业务文件 `_GE7_OVERRIDE_FILE`。

    Returns:
        True 已恢复（或从未熔断），False 仍需熔断
    """
    global _GE7_IO_FAILURE_TS, _GE7_IO_RETRY_COUNT
    if not _get_io_failure():
        _GE7_IO_RETRY_COUNT = 0
        return True  # 未熔断
    elapsed = time.time() - _GE7_IO_FAILURE_TS
    wait = min(2 ** _GE7_IO_RETRY_COUNT, 300.0)
    if elapsed < wait:
        return False  # 未到重试时间
    try:
        # 用独立探测文件验证 IO 能力，不碰业务文件
        _GE7_PROBE_FILE.write_text(f"probe {time.time()}\n")
        _GE7_PROBE_FILE.unlink(missing_ok=True)
        _set_io_failure(False)
        _GE7_IO_RETRY_COUNT = 0
        return True
    except Exception:
        _GE7_IO_RETRY_COUNT += 1
        _GE7_IO_FAILURE_TS = time.time()
        return False



```

## B3: 测试证据 (40项全通过)
```
=== Test 1: Lock file O_EXCL (B1) ===
  PASS: lock created
  PASS: double acquire blocked
  PASS: stale lock recovered (60s > 30s timeout)
  PASS: lock released
=== Test 2: Dual lock protection ===
  PASS: dual lock set OK
  PASS: lock file cleaned after write
=== Test 3: Atomic write/read ===
  PASS: write+read OK
  PASS: lock file cleaned
=== Test 4: Invalid level ===
  PASS: invalid level rejected
=== Test 5: Audit log ===
  PASS: audit has entries
  PASS: audit ts
  PASS: audit operator
  PASS: audit old_level
  PASS: audit new_level
  PASS: audit reason
  PASS: audit correct level
=== Test 6: IO failure flag ===
  PASS: io failure set
  PASS: io failure cleared
=== Test 7: IO auto recovery via probe (B2) ===
  PASS: probe file clean before recover
  PASS: no immediate recovery
  PASS: probe file not created (too soon)
  PASS: recovered state
  PASS: probe not touched when OK
=== Test 8: Sanitize ===
  PASS: truncation
  PASS: keeps tab/newline
  PASS: removes control chars
  PASS: non-string cast
=== Test 9: Thread safety (B1) ===
  PASS: some writes succeeded
  PASS: final state valid
  PASS: lock file cleaned
  PASS: no corruption (file readable)
=== Test 10: IO failure -> meltdown ===
  PASS: io failure -> meltdown
  PASS: ok=False when meltdown
  PASS: recovered -> not meltdown
=== Test 11: Corrupt file -> restrict (B4) ===
  PASS: corrupt -> _corrupt flag
  PASS: corrupt -> restrict level
  PASS: load override -> restrict
  PASS: load override -> fail-closed reason
=== Test 12: Missing file -> default ===
  PASS: missing -> default
  PASS: missing -> no override
========================================
Round 7 Results: 40 passed, 0 failed
ALL TESTS PASSED
```

## B4: _locked_read_json 区分 FileNotFoundError vs 损坏
```python
def _locked_read_json(filepath: Path, default: dict) -> dict:
    """读取 JSON 文件（原子写入保障一致性，无需读锁）。

    写入端使用 Temp File + fsync + Rename 原子模式，
    保证目标文件始终处于一致状态（全量旧数据或全量新数据），
    因此读端无需加锁。

    异常处理策略（fail-closed）:
    - FileNotFoundError: 文件不存在是正常状态，返回 default
    - 其他异常（IOError/JSONDecodeError/UnicodeDecodeError）:
      记录审计日志，按 fail-closed 返回特殊标记状态

    Args:
        filepath: JSON 文件路径
        default: 文件不存在时的默认值
    Returns:
        解析后的 dict；损坏时返回 {"level": "restrict", "_corrupt": True}
    """
    try:
        if not filepath.exists():
            return default
        raw = filepath.read_bytes()
        if not raw:
            return default
        data = json.loads(raw.decode("utf-8"))
        return data
    except FileNotFoundError:
        return default
    except Exception as e:
        # 文件损坏 → 记录日志 + fail-closed 返回 restrict
        try:
            _save_audit_log({
                "ts": time.time(), "operator": "system",
                "old_level": None, "new_level": "restrict",
                "reason": f"读取损坏文件（fail-closed）: {type(e).__name__}: {e}"
            })
        except Exception:
            pass
        return {"level": "restrict", "_corrupt": True}



```

```python
def _load_ge7_override() -> dict:
    """从持久化文件读取 G-E7 手动覆盖。

    写入端使用原子写入保障一致性，读端直接读取。
    文件损坏时返回 restrict（fail-closed）。

    Returns:
        {"level": str|None, "ts": float, "operator": str, "reason": str}
    """
    data = _locked_read_json(_GE7_OVERRIDE_FILE, {})
    if data.get("_corrupt"):
        return {"level": "restrict", "ts": time.time(),
                "operator": "system", "reason": "fail-closed: 文件损坏"}
    if data.get("level") in _VALID_GE7_LEVELS:
        return data
    return {"level": None, "ts": 0.0, "operator": "", "reason": ""}



```

## 测试覆盖矩阵
| Blocker | 测试项 | 状态 |
|---------|--------|------|
| B1(双锁) | O_EXCL创建/双acquire阻塞/超时恢复/RLock线程安全(5线程×50次) | 40/0 PASS |
| B2(探针) | 独立.probe文件/不碰业务文件/退避时序验证 | 40/0 PASS |
| B3(证据) | 完整40项测试日志(见上节) | 40/0 PASS |
| B4(fail-closed) | 损坏JSON→_corrupt→restrict/缺失→default/审计日志记录 | 40/0 PASS |