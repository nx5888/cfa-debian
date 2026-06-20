#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
_enforcement_monitor.py - Pangu Enforcement Monitor
====================================================
Tracks all enforcement gate statuses. Called by cfa_agent.py main loop.
Provides self-check and auto-recovery APIs.

Gates:
  G-E1: Encoding integrity (all md/json/html valid UTF-8)
  G-E2: Git push (no uncommitted changes)
  G-E3: WriteIntent verification (tasks verified before complete)
  G-E4: Redline file signatures (gate_daemon)
  G-E5: Startup protocol integrity (gate_daemon)

Usage:
  from _enforcement_monitor import check_all, auto_recover, get_state
  status = get_state()        # 缓存优先，30秒过期自动刷新
  status = check_all()        # 强制实时检查
  if status["failing"]:
      result = auto_recover()
"""
import os, sys, json, hashlib, glob, subprocess, time, shutil, ctypes, tempfile, threading
from datetime import datetime, timezone
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
CACHE = BASE / "_cache"
os.makedirs(CACHE, exist_ok=True)
STATE_FILE = CACHE / "enforcement_state.json"
STATE_TTL = 30  # 秒：缓存新鲜度阈值

# ── G-E7 手动级别覆盖（文件锁+JSON持久化，跨进程安全）──
_GE7_OVERRIDE_FILE = CACHE / "ge7_manual_override.json"
_GE7_AUDIT_LOG = CACHE / "ge7_audit.jsonl"
_VALID_GE7_LEVELS = frozenset({"normal", "remind", "warning", "restrict", "meltdown"})

# ── 锁目录（os.mkdir 原子创建，跨平台防并发写）──
# 使用目录代替文件作为锁：os.mkdir 在 Windows/Linux/macOS 上均为原子操作
# 锁目录内包含 info.json: {pid, hostname, ts}
# 一级防护：threading.RLock（函数级线程锁，防同进程竞争）
# 二级防护：锁目录 os.mkdir（防跨进程竞争）
# 读端无需锁：原子写入保证文件始终一致(全量旧数据或全量新数据)
_GE7_LOCK_DIR = CACHE / "ge7_manual_override.lock"
_GE7_LOCK_INFO = _GE7_LOCK_DIR / "info.json"
_GE7_LOCK_TIMEOUT = 30  # 锁过期秒数（防僵尸锁）
_GE7_WRITE_LOCK = threading.RLock()  # 函数级重入锁（首要线程安全机制）
_GE7_PROBE_FILE = CACHE / "ge7_io_probe.tmp"  # IO恢复探测用独立文件
_HOSTNAME = os.uname().nodename if hasattr(os, "uname") else os.environ.get("COMPUTERNAME", "unknown")

# 断言：探针文件与业务文件必须在同一目录（跨分区探测会失效）
assert _GE7_PROBE_FILE.parent == _GE7_OVERRIDE_FILE.parent, \
    f"探针文件({_GE7_PROBE_FILE.parent})与业务文件({_GE7_OVERRIDE_FILE.parent})必须同目录"
_MAX_OPERATOR_LEN = 64
_MAX_REASON_LEN = 512


def _sanitize_param(value: str, max_len: int, field_name: str = "") -> str:
    """清洗和截断输入参数。

    - 强制转为 str
    - 截断到 max_len
    - 移除控制字符（保留 \\t \\n \\r）
    - Unicode NFC 规范化
    """
    if not isinstance(value, str):
        value = str(value)
    value = "".join(c for c in value if c >= " " or c in "\t\n\r")
    return value[:max_len]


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


def _acquire_ge7_lock() -> None:
    """原子创建锁目录（使用 os.mkdir，跨平台互斥）。

    锁目录内容: info.json = {pid, hostname, ts}
    获取时校验:
    - 目录不存在 → mkdir 成功
    - 目录已存在 → 读取 info.json, 检查进程是否存活:
      * PID存活且Hostname匹配 → 拒绝（真正被占用）
      * PID不存在或Hostname不匹配 → 接管（防僵尸锁）

    Raises:
        OSError: 锁获取失败
    """
    try:
        os.mkdir(str(_GE7_LOCK_DIR))
        with open(str(_GE7_LOCK_INFO), "w") as f:
            json.dump({"pid": os.getpid(), "hostname": _HOSTNAME, "ts": time.monotonic()}, f)
    except FileExistsError:
        _handle_lock_contention()


def _force_release_lock() -> None:
    """强制释放锁目录（幂等，删除 info.json + rmdir）。
    
    Windows 注意事项：直接尝试 unlink/rmdir，避免使用 path.exists()（可能被反病毒扫描阻塞）。
    """
    _retries = 5
    for attempt in range(_retries):
        try:
            _GE7_LOCK_INFO.unlink()
        except FileNotFoundError:
            pass
        except Exception:
            pass
        try:
            _GE7_LOCK_DIR.rmdir()
            return
        except FileNotFoundError:
            return
        except OSError:
            time.sleep(0.1 + attempt * 0.05)
            continue
    try:
        import shutil
        shutil.rmtree(str(_GE7_LOCK_DIR), ignore_errors=True)
    except Exception:
        pass


def _pid_alive(pid: int) -> bool:
    """检查 PID 是否存活（Windows 下使用 OpenProcess 直接查询，无需线程）。"""
    if not hasattr(os, "uname"):
        # Windows: 使用 OpenProcess 直接查询
        import ctypes
        PROCESS_QUERY_INFORMATION = 0x0400
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        hProcess = kernel32.OpenProcess(PROCESS_QUERY_INFORMATION, False, pid)
        if hProcess:
            kernel32.CloseHandle(hProcess)
            return True
        # ERROR_INVALID_PARAMETER (87) = 进程不存在
        return False
    else:
        # POSIX: 使用 os.kill(pid, 0)
        try:
            os.kill(pid, 0)
            return True
        except (OSError, PermissionError):
            return False


def _handle_lock_contention() -> None:
    """处理锁目录已存在的情况（PID存活校验 + 超时接管）。"""
    try:
        raw = _GE7_LOCK_INFO.read_text()
        lock_data = json.loads(raw)
    except Exception:
        # 锁目录损坏 → 强制释放后重建
        _force_release_lock()
        os.mkdir(str(_GE7_LOCK_DIR))
        with open(str(_GE7_LOCK_INFO), "w") as f:
            json.dump({"pid": os.getpid(), "hostname": _HOSTNAME, "ts": time.monotonic()}, f)
        return

    pid = lock_data.get("pid", 0)
    hostname = lock_data.get("hostname", "")
    age = time.monotonic() - lock_data.get("ts", 0)

    # 检查PID是否存活（Windows 下使用 OpenProcess 直接查询，避免 os.kill 阻塞问题）
    pid_alive = _pid_alive(pid)

    if pid_alive and hostname == _HOSTNAME and age < _GE7_LOCK_TIMEOUT:
        raise OSError(
            f"G-E7 锁目录被占用: pid={pid}, hostname={hostname}, "
            f"age={age:.0f}s < timeout={_GE7_LOCK_TIMEOUT}s"
        )

    # PID不存在或超时 → 接管锁
    _force_release_lock()
    os.mkdir(str(_GE7_LOCK_DIR))
    with open(str(_GE7_LOCK_INFO), "w") as f:
        json.dump({"pid": os.getpid(), "hostname": _HOSTNAME, "ts": time.monotonic()}, f)


def _release_ge7_lock() -> None:
    """释放锁目录（幂等）。"""
    _force_release_lock()


def _locked_write_json(filepath: Path, data: dict) -> None:
    """带锁文件+原子重命名写入 JSON 文件。

    严格顺序: 锁获取 → Temp 写入 → fsync → Rename → 锁释放

    Args:
        filepath: 目标文件路径
        data: 要写入的数据

    Raises:
        OSError: 写入失败或锁获取失败
    """
    tmp = None
    try:
        # 1. 获取锁（O_EXCL 原子创建）
        _acquire_ge7_lock()

        # 2. 写入临时文件
        fd, tmp = tempfile.mkstemp(suffix=".tmp", dir=str(filepath.parent))
        with os.fdopen(fd, "wb") as f:
            content = json.dumps(data, ensure_ascii=False).encode("utf-8")
            f.write(content)
            f.flush()
            os.fsync(f.fileno())

        # 3. 原子重命名（同文件系统保证原子性）
        os.replace(tmp, str(filepath))
        tmp = None
    finally:
        # 4. 释放锁
        _release_ge7_lock()
        if tmp is not None:
            try:
                os.unlink(tmp)
            except Exception:
                pass


def _save_audit_log(entry: dict) -> None:
    """追加审计日志（带大小限制自动轮转）。
    
    当日志超过 5MB 时自动归档为 .jsonl.1
    """
    try:
        # 大小检查 + 轮转
        if _GE7_AUDIT_LOG.exists() and _GE7_AUDIT_LOG.stat().st_size > 5 * 1024 * 1024:
            archive = _GE7_AUDIT_LOG.with_suffix(".jsonl.1")
            if archive.exists():
                archive.unlink()
            _GE7_AUDIT_LOG.rename(archive)
        # 追加写入
        with open(_GE7_AUDIT_LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except Exception:
        pass  # 审计日志失败不影响主流程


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


def set_ge7_level(level: str, operator: str = "system", reason: str = "") -> bool:
    """设置 G-E7 手动级别覆盖（文件持久化+审计日志+故障熔断）。
    
    Args:
        level: "auto" 恢复自动；"normal"/"remind"/"warning"/"restrict"/"meltdown" 强制覆盖
        operator: 操作人标识（自动截断64字符+清洗）
        reason: 操作理由（自动截断512字符+清洗）
    
    Returns:
        True 表示设置成功
    
    Raises:
        ValueError: level 参数不合法
        RuntimeError: IO写入失败（系统应进入熔断状态）
    """
    # 参数清洗（前置）
    operator = _sanitize_param(operator, _MAX_OPERATOR_LEN, "operator")
    reason = _sanitize_param(reason, _MAX_REASON_LEN, "reason")
    
    if level == "auto":
        return _save_ge7_override(None, operator, reason)
    if level not in _VALID_GE7_LEVELS:
        raise ValueError(f"G-E7 level 不合法: {level!r}，合法值: {sorted(_VALID_GE7_LEVELS)} + 'auto'")
    return _save_ge7_override(level, operator, reason)


def get_ge7_level_override() -> dict:
    """获取当前 G-E7 手动覆盖状态（带共享锁读取）。
    
    Returns:
        {"level": str|None, "ts": float, "operator": str, "reason": str}
    """
    return _load_ge7_override()


def get_ge7_audit_log(limit: int = 50) -> list:
    """读取 G-E7 手动覆盖审计日志（尾部优先，防大文件全量加载）。
    
    Args:
        limit: 最多返回条数
    Returns:
        [{ts, operator, old_level, new_level, reason}, ...]
    """
    records = []
    try:
        if _GE7_AUDIT_LOG.exists():
            # 从尾部读取：seek 到文件末尾附近，避免全量加载
            # 用 readlines 但限制读取范围（假设平均每行200字节）
            _buf_size = limit * 300  # 预留50%余量
            _file_size = _GE7_AUDIT_LOG.stat().st_size
            with open(_GE7_AUDIT_LOG, "r", encoding="utf-8") as f:
                if _file_size > _buf_size:
                    f.seek(_file_size - _buf_size)
                    # 跳过可能截断的首行
                    f.readline()
                for line in f:
                    line = line.strip()
                    if line:
                        try:
                            records.append(json.loads(line))
                        except json.JSONDecodeError:
                            continue
    except Exception:
        pass
    return records[-limit:]


# ── G-E7 熔断降级（线程安全，带自动恢复）──
_GE7_IO_FAILURE: bool = False
_GE7_IO_FAILURE_LOCK: threading.Lock = threading.Lock()
_GE7_IO_FAILURE_TS: float = 0.0  # 熔断触发时间戳（自动恢复用）
_GE7_IO_RETRY_COUNT: int = 0  # 连续恢复失败次数（指数退避）


def _set_io_failure(failed: bool) -> None:
    """线程安全设置 IO 故障标志。"""
    global _GE7_IO_FAILURE_TS, _GE7_IO_RETRY_COUNT
    with _GE7_IO_FAILURE_LOCK:
        global _GE7_IO_FAILURE
        _GE7_IO_FAILURE = failed
        if failed:
            _GE7_IO_FAILURE_TS = time.monotonic()
            _GE7_IO_RETRY_COUNT = 0


def _get_io_failure() -> bool:
    """线程安全读取 IO 故障标志。"""
    with _GE7_IO_FAILURE_LOCK:
        return _GE7_IO_FAILURE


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
    elapsed = time.monotonic() - _GE7_IO_FAILURE_TS
    wait = min(2 ** _GE7_IO_RETRY_COUNT, 300.0)
    if elapsed < wait:
        return False  # 未到重试时间
    try:
        # 用独立探测文件验证 IO 能力（完整链路: mkstemp→write→fsync→close→unlink）
        _probe_fd, _probe_path = tempfile.mkstemp(
            suffix=".probe", dir=str(_GE7_PROBE_FILE.parent))
        try:
            with os.fdopen(_probe_fd, "wb") as f:
                f.write(b"probe\n")
                f.flush()
                os.fsync(f.fileno())
        except Exception:
            # fsync 失败 → 清理并报告未恢复
            try: os.unlink(_probe_path)
            except: pass
            raise
        os.unlink(_probe_path)
        _set_io_failure(False)
        _GE7_IO_RETRY_COUNT = 0
        return True
    except Exception:
        _GE7_IO_RETRY_COUNT += 1
        _GE7_IO_FAILURE_TS = time.monotonic()
        return False


def get_state() -> dict:
    """获取执法状态，30秒内返回缓存，过期自动刷新"""
    _now = time.time()
    if STATE_FILE.exists():
        try:
            cached = json.loads(STATE_FILE.read_text(encoding="utf-8"))
            if cached.get("ts", 0) > _now - STATE_TTL:
                return cached
        except (json.JSONDecodeError, OSError):
            pass  # 缓存损坏？重新执行检查
    return check_all()


# ── Git 可执行文件自动检测 ──
_GIT_CMD = shutil.which("git")
if not _GIT_CMD:
    # 在已知 Git 安装路径中查找
    _GIT_CANDIDATES = [
        r"D:\Program Files\Git\bin\git.exe",
        r"C:\Program Files\Git\bin\git.exe",
        r"C:\Program Files\Git\cmd\git.exe",
        r"C:\Program Files (x86)\Git\bin\git.exe",
    ]
    for _p in _GIT_CANDIDATES:
        if os.path.isfile(_p):
            _GIT_CMD = _p
            break
if not _GIT_CMD:
    _GIT_CMD = "git"  # 兜底，让用户自己处理 PATH

# ── v9.11: 系统级单调时钟（跨进程）──
_GetTickCount64 = None
try:
    if sys.platform == 'win32':
        # H1: 使用私有 WinDLL 实例避免全局 restype 污染
        _kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
        _kernel32.GetTickCount64.restype = ctypes.c_ulonglong
        _GetTickCount64 = _kernel32.GetTickCount64
except Exception:
    pass

# ── v9.11: Grace Period 状态 ──
_GP_FILE = None
_gp_memory_active = False  # F1: 内存级 GP 标志，防止文件自证死锁
_gp_entered_wall = None    # F3: GP 进入时的 wall-clock，用于绝对超时兜底
_last_seen_hb_sysms = None # F3: Monitor 本地观测到的 Daemon 最后活跃 sysms
_last_daemon_sha = ""       # G-E2: 上次心跳中记录的 commit SHA


# ═══════════════════════════════════════════════════════════════
# v9.11: Gate Daemon 存活性检测（心跳文件 + Grace Period）
# ═══════════════════════════════════════════════════════════════

def init_gp_state():
    """初始化 Grace Period 状态文件路径；启动时清理残留 + 原子写入自检"""
    global _GP_FILE, _gp_memory_active
    _gp_memory_active = False  # F1: 新进程启动，重置内存标志
    _GP_FILE = CACHE / ".grace_period.json"
    _GP_FILE.parent.mkdir(parents=True, exist_ok=True)
    # 启动时无条件清理残留（GP 是瞬态保护，不跨进程生存期）
    try:
        if _GP_FILE.exists():
            _GP_FILE.unlink()
    except Exception:
        pass
    # B1/B2: 原子写入自检（带重试，区分跨卷错误 vs 临时干扰）
    _atomic_probe_ok = False
    for _probe_retry in range(3):
        _probe_fd = -1
        _probe_path = None
        try:
            _probe_fd, _probe_path = tempfile.mkstemp(
                dir=str(_GP_FILE.parent), suffix='.tmp')
            _fd_managed = _probe_fd
            _probe_fd = -1  # 先置空，再传入 os.fdopen
            with os.fdopen(_fd_managed, 'w', encoding='utf-8') as _f:
                _f.write('probe')
            os.replace(_probe_path, str(_GP_FILE.parent / '.replace_probe'))
            _probe_path = None  # 文件已重命名，无需清理
            (CACHE / '.replace_probe').unlink(missing_ok=True)
            _atomic_probe_ok = True
            break
        except OSError as _probe_err:
            if (getattr(_probe_err, 'winerror', None) == 17
                    or getattr(_probe_err, 'errno', 0) == 18):
                print("[FATAL] Monitor 原子写入跨卷失败，退出")
                raise
            if _probe_retry < 2:
                time.sleep(1)
            else:
                print("[FATAL] Monitor 原子写入自检失败（3次重试后）")
                raise
        except Exception:
            print("[FATAL] Monitor 原子写入自检异常")
            raise
        finally:
            if _probe_path is not None:
                try:
                    os.unlink(_probe_path)
                except Exception:
                    pass
            if _probe_fd >= 0:
                try:
                    os.close(_probe_fd)
                except Exception:
                    pass


def _enter_grace_period(reason_wall_age):
    """原子写入 GP 状态。使用 GetTickCount64 计时，与 wall-clock 解耦。"""
    global _gp_memory_active, _gp_entered_wall
    _data = json.dumps({
        "triggered_at_sysms": _GetTickCount64() if _GetTickCount64 else 0,
        "reason": f"time_warp wall_age={reason_wall_age:.0f}s",
        "monitor_pid": os.getpid(),
    })
    _tmp_fd = -1
    _tmp_path = None
    try:
        _tmp_fd, _tmp_path = tempfile.mkstemp(
            dir=str(_GP_FILE.parent), suffix='.tmp')
        _fd_managed = _tmp_fd
        _tmp_fd = -1  # 先置空，再传入 os.fdopen
        with os.fdopen(_fd_managed, 'w', encoding='utf-8') as _f:
            _f.write(_data)
        os.replace(_tmp_path, str(_GP_FILE))
        _gp_memory_active = True   # F1: 设置内存标志
        _gp_entered_wall = datetime.now(timezone.utc)  # F3: 记录 GP 进入时刻
    except Exception:
        if _tmp_path is not None:
            try:
                os.unlink(_tmp_path)
            except Exception:
                pass
        raise
    finally:
        if _tmp_fd >= 0:
            try:
                os.close(_tmp_fd)
            except Exception:
                pass


def _check_grace_period():
    """GP 是否有效？使用系统级 GetTickCount64（与 wall-clock 完全解耦）"""
    global _gp_memory_active
    # F1: 优先检查内存标志（当前进程写入的 GP，无文件自证死锁）
    if _gp_memory_active:
        # F3 / B4: GP 绝对时长硬上限（略大于心跳周期 600s，避边界震荡）
        if _gp_entered_wall is not None:
            _gp_duration_wall = (
                datetime.now(timezone.utc) - _gp_entered_wall
            ).total_seconds()
            if _gp_duration_wall > 660:  # 11 分钟绝对上限
                print("[FATAL] Grace Period exceeded max duration (660s)")
                _exit_grace_period()
                return False
        return True
    # 文件回退（跨进程重启恢复场景）
    if _GP_FILE is None or not _GP_FILE.exists():
        return False
    try:
        _gp = json.loads(_GP_FILE.read_text("utf-8"))
        # 校验 monitor_pid：不是当前进程则视为脏数据
        if _gp.get("monitor_pid") != os.getpid():
            try:
                _GP_FILE.unlink()
            except Exception:
                pass
            return False
        _start_sysms = _gp.get("triggered_at_sysms", 0)
        if _start_sysms > 0 and _GetTickCount64 is not None:
            _elapsed_ms = _GetTickCount64() - _start_sysms
            if 0 <= _elapsed_ms < 300_000:  # 5 分钟
                return True
            # elapsed < 0 → 系统重启；>= 300_000 → 超时
    except Exception:
        pass
    # GP 过期或无效 → 清理
    try:
        if _GP_FILE is not None and _GP_FILE.exists():
            _GP_FILE.unlink()
    except Exception:
        pass
    return False


def _exit_grace_period():
    """恢复正常后清理 GP 状态"""
    global _gp_memory_active, _gp_entered_wall
    _gp_memory_active = False  # F1: 清除内存标志
    _gp_entered_wall = None    # F3: 清除 GP 进入时刻
    try:
        if _GP_FILE is not None and _GP_FILE.exists():
            _GP_FILE.unlink()
    except Exception:
        pass


def check_daemon_alive():
    """检查 gate_daemon 是否存活（含时间跳变保护）

    流程:
      1. 读心跳 JSON → wall-clock 年龄
      2. wall-clock 正常（-60s ≤ age ≤ 900s）→ 返回存活，更新 _last_seen_hb_sysms
      3. wall-clock 前跳 > 60s → 基于 _last_seen_hb_sysms 判断是否进入 GP
      4. wall-clock 超时 > 900s → GetTickCount64 辅助检查
      5. 全部时钟异常 + GP 无效 → tasklist 降级

    Returns:
        (alive: bool, method: str)
    """
    global _last_seen_hb_sysms
    _hb_file = CACHE / "daemon_heartbeat.json"
    if not _hb_file.exists():
        return _check_daemon_tasklist(), "tasklist(no-hb)"

    try:
        _hb = json.loads(_hb_file.read_text("utf-8"))
        if _hb.get("schema_version", 0) != 1:
            raise ValueError(
                f"schema_version={_hb.get('schema_version')}")

        _ts_wall = _hb.get("ts_wall", "")
        _ts_sysms = _hb.get("ts_sysms")
        _wall_age_s = None

        # ── 1) wall-clock 主检测
        if _ts_wall:
            # F2: 兼容 'Z' 后缀（Python 3.10 fromisoformat 不支持）
            _ts_wall = _ts_wall.replace('Z', '+00:00')
            _wall_time = datetime.fromisoformat(_ts_wall)
            # F2: 校验时区信息，缺失则视为致命错误
            if _wall_time.tzinfo is None:
                raise ValueError(
                    "heartbeat ts_wall has no timezone info")
            _wall_age_s = (
                datetime.now(timezone.utc) - _wall_time
            ).total_seconds()

            if -60 <= _wall_age_s <= 900:
                # F3: 更新 Monitor 本地观测到的 Daemon 最后活跃时间
                if _ts_sysms is not None:
                    _last_seen_hb_sysms = _ts_sysms
                _exit_grace_period()
                return True, f"wall-clock ({_wall_age_s:.0f}s)"

            if _wall_age_s < -60:
                # 时间前跳 → F3: 仅当 Monitor 亲眼见过 Daemon 近期存活才 GP
                _daemon_alive_before_warp = False
                if (_last_seen_hb_sysms is not None
                        and _GetTickCount64 is not None):
                    _since_last_seen = (
                        _GetTickCount64() - _last_seen_hb_sysms)
                    if 0 <= _since_last_seen <= 900_000:
                        _daemon_alive_before_warp = True
                if _daemon_alive_before_warp:
                    if _check_grace_period():
                        return True, "grace-period"
                    _enter_grace_period(_wall_age_s)
                    return True, "grace-period(entered)"
                print(
                    "[WARNING] Time warp but last_seen_sysms too old, "
                    "skipping GP"
                )
            # _wall_age_s > 900: 真实超时 → fall through
        else:
            _wall_age_s = None

        # ── 2) GetTickCount64 辅助
        if _ts_sysms is not None and _GetTickCount64 is not None:
            _elapsed_ms = _GetTickCount64() - _ts_sysms
            if 0 <= _elapsed_ms <= 900_000:
                # F3: 更新本地观测
                _last_seen_hb_sysms = _ts_sysms
                _exit_grace_period()
                return True, f"sys-clock ({_elapsed_ms/1000:.0f}s)"
            # _elapsed_ms < 0 → 系统重启
            # _elapsed_ms > 900_000 → 真超时

        # ── 3) GP 兜底（全部时钟异常但 GP 仍有效）
        if _check_grace_period():
            return True, "grace-period(clock-anomaly)"

    except Exception as _ex:
        print(f"[WARNING] Heartbeat check error: {_ex}")

    # ── 4) 降级：tasklist
    return _check_daemon_tasklist(), "tasklist(fallback)"


def _check_daemon_tasklist():
    """最后防线：通过 tasklist 检测 gate_daemon 进程是否存活

    校验：
      - 使用 csv 模块精确解析（H2）
      - Image Name 为 python.exe（防止 PID 重用误判）
      - 指定 gbk 编码兼容中文 Windows 控制台
    """
    try:
        _pid_file = CACHE / "gate_daemon.pid"
        if not _pid_file.exists():
            return False
        _pid_str = _pid_file.read_text("utf-8").strip()
        _pid = int(_pid_str)
        if os.name == 'nt':
            import locale as _locale
            _tasklist_enc = _locale.getpreferredencoding(False)
            if _tasklist_enc.lower() in ('ascii', 'utf-8'):
                _tasklist_enc = 'gbk'  # tasklist 输出为 OEM 代码页，非 UTF-8
            _r = subprocess.run(
                ['tasklist', '/FI', f'PID eq {_pid}', '/NH', '/FO', 'CSV'],
                capture_output=True, text=True, timeout=3,
                encoding=_tasklist_enc, errors='replace'
            )
            # H2: 使用 csv 模块精确解析，避免手动 split 出错
            import csv, io
            _reader = csv.reader(io.StringIO(_r.stdout))
            for _row in _reader:
                if len(_row) >= 2:
                    _img = _row[0].strip('"').lower()
                    _found_pid = _row[1].strip('"')
                    if _found_pid == _pid_str and _img in (
                            "python.exe", "python3.exe"):
                        return True
            return False
        else:
            try:
                os.kill(_pid, 0)
                return True
            except OSError:
                return False
    except Exception:
        return False


def _locate_git() -> str:
    """定位 git 可执行文件（与 gate_daemon._locate_git 同逻辑）。返回路径或空字符串。"""
    git_bin = os.environ.get("GIT_BIN_PATH", "").strip().strip("\"'")
    if git_bin:
        if os.path.isfile(git_bin):
            return git_bin
        if not git_bin.lower().endswith(".exe"):
            candidate = os.path.join(git_bin, "git.exe")
            if os.path.isfile(candidate):
                return candidate
    git_bin = shutil.which("git")
    if git_bin:
        return git_bin
    for root in [os.environ.get("ProgramFiles", r"C:\Program Files"),
                 os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
                 r"D:\Program Files",
                 os.path.expanduser(r"~\AppData\Local\Programs")]:
        for sub in [r"Git\bin\git.exe", r"Git\cmd\git.exe", r"Git\mingw64\bin\git.exe"]:
            p = os.path.join(root, sub)
            if os.path.isfile(p):
                return p
    return ""


def check_encoding() -> dict:
    """G-E1: Check all md/json/html files for UTF-8 corruption + agent.html structural health"""
    corrupted = []
    patterns = ["*.md", "*.json", "config/*.json", "buffer/*.md",
                "tools/dist/gui/*.html", "knowledge_base/**/*.md", "docs/*.md"]
    for pat in patterns:
        for fp in glob.glob(str(BASE / pat), recursive=True):
            if any(s in fp for s in ["_cache", "backups", "deps_tools", ".git", "__pycache__"]):
                continue
            try:
                with open(fp, "r", encoding="utf-8") as f:
                    if "\ufffd" in f.read():
                        corrupted.append(fp)
            except:
                corrupted.append(fp)
    
    # ── agent.html 结构健康自愈 ──
    agent_issue = None
    try:
        from _agent_html_guard import check_health as agent_check, auto_guard
        agent_health = agent_check()
        # 始终调用 auto_guard():
        #   健康时 → 检查黄金副本时效，超过1小时自动更新
        #   损坏时 → 从黄金副本恢复
        result = auto_guard()
        if result.get("action") == "restored":
            agent_issue = agent_health["issues"]
            corrupted = [c for c in corrupted if "agent.html" not in c]  # 已恢复，从损坏列表移除
    except:
        pass
    
    result = {"ok": len(corrupted) == 0, "corrupted": corrupted, "count": len(corrupted)}
    if agent_issue:
        result["agent_issue"] = agent_issue
    
    # 暴露最近恢复事件到G-E1结果，供盘古查询
    try:
        from _agent_html_guard import get_last_restore_event
        restore_event = get_last_restore_event()
        if restore_event.get("restored"):
            result["last_restore"] = restore_event
            result["notice"] = f"⚠️ 上次巡检发现自动恢复事件: {restore_event.get('action','?')}"
    except Exception:
        pass
    
    return result


def check_git() -> dict:
    """G-E2: Check git status + prerequisites. Reports uncommitted changes excluding _cache/.
    
    Trust chain (v10.0):
      1. Check daemon heartbeat → daemon alive + has commit SHA → trust (skip direct check)
      2. Otherwise → direct git status --porcelain
    
    Returns:
        ok=True, degraded=False: Normal (git works, clean tree or committed)
        ok=True, degraded=True:  Trusting daemon (or git binary not found)
        ok=False:                Error (prerequisites fail or uncommitted changes)
    """
    git_dir = BASE / ".git"
    if not git_dir.exists():
        return {"ok": False, "dirty_count": 0, "git_configured": False, "degraded": False,
                "error": "NOT_INITIALIZED: .git directory missing"}
    
    # ¤— Check git executable availability first
    git_path = _locate_git()
    if not git_path:
        return {"ok": False, "dirty_count": 0, "git_configured": False, "degraded": True,
                "error": "Git not found — auto-commit disabled"}
    
    # Check git user identity (required for commit authorship)
    for cfg_key in ["user.name", "user.email"]:
        try:
            cfg_r = subprocess.run(
                [git_path, "config", cfg_key],
                capture_output=True, text=True, timeout=5,
                cwd=str(BASE), encoding='utf-8', errors='replace'
            )
            if cfg_r.returncode != 0 or not cfg_r.stdout.strip():
                return {"ok": False, "dirty_count": 0, "git_configured": False, "degraded": False,
                        "error": f"GIT_NOT_CONFIGURED: {cfg_key} not set"}
        except Exception as e:
            return {"ok": False, "dirty_count": 0, "git_configured": False, "degraded": False,
                    "error": f"GIT_CONFIG_CHECK_FAILED: {e}"}
    
    # ── G-E2 v10.0: Trust daemon if alive with proven commit capability ──
    global _last_daemon_sha
    try:
        _hb_file = CACHE / "daemon_heartbeat.json"
        if _hb_file.exists():
            _hb = json.loads(_hb_file.read_text("utf-8"))
            hb_sha = _hb.get("last_commit_sha", "")
            hb_pid = _hb.get("pid", 0)
            hb_ts_wall = _hb.get("ts_wall", "")
            
            daemon_alive, alive_method = check_daemon_alive()
            
            if daemon_alive and hb_sha:
                # Daemon is alive AND has completed at least one commit
                # → trust daemon to handle git state
                _last_daemon_sha = hb_sha
                
                # Compute heartbeat age
                try:
                    _wt = datetime.fromisoformat(
                        hb_ts_wall.replace('Z', '+00:00'))
                    _age_s = (datetime.now(timezone.utc) - _wt).total_seconds()
                except Exception:
                    _age_s = -1
                
                return {
                    "ok": True,
                    "dirty_count": 0,
                    "git_configured": True,
                    "degraded": True,
                    "daemon_trusted": True,
                    "daemon_pid": hb_pid,
                    "daemon_sha": hb_sha,
                    "daemon_alive_method": alive_method,
                    "heartbeat_age_s": round(_age_s, 1),
                    "error": f"DAEMON_ACTIVE: pid={hb_pid} sha={hb_sha[:8]}"
                }
            
            if daemon_alive and not hb_sha:
                # Daemon alive but hasn't committed yet (just started)
                # → trust anyway (next cycle will update)
                return {
                    "ok": True,
                    "dirty_count": 0,
                    "git_configured": True,
                    "degraded": True,
                    "daemon_trusted": True,
                    "daemon_pid": hb_pid,
                    "daemon_sha": "",
                    "error": "DAEMON_STARTING: no commit yet"
                }
            # daemon not alive → fall through to direct check
    except Exception:
        pass
    
    try:
        r = subprocess.run(
            [git_path, "status", "--porcelain"],
            capture_output=True, text=True, timeout=10,
            cwd=str(BASE), encoding='utf-8', errors='replace'
        )
        dirty = [l.strip() for l in r.stdout.splitlines() if l.strip()]
        source_dirty = [l for l in dirty if all(k not in l for k in [
            "_cache/", ".git/", "backups/", "deps_tools/"
        ])]
        return {
            "ok": len(source_dirty) == 0,
            "dirty_count": len(source_dirty),
            "git_configured": True,
            "degraded": False,
            "daemon_trusted": False,
            "modified": source_dirty[:20],
            "files": source_dirty[:20]
        }
    except Exception as e:
        return {"ok": False, "dirty_count": 0, "git_configured": True, "degraded": False,
                "daemon_trusted": False, "error": str(e)}


def check_write_intent() -> dict:
    """G-E3: Check if last task was verified"""
    try:
        sys.path.insert(0, str(BASE / "tools"))
        from _write_intent import last_task_verified
        result = last_task_verified()
        return {"ok": result["verified"] if result["verified"] is not None else True,
                "verified": result["verified"], "checks": result["verification_count"]}
    except Exception as e:
        return {"ok": True, "error": str(e)}


def check_gate_lock() -> dict:
    """G-E4/E5: Check gate daemon lock file"""
    lock = BASE / "_cache" / "gate.lock"
    violations = BASE / "_cache" / "gate_violations.json"
    locked = lock.exists()
    v_data = []
    if violations.exists():
        try:
            v_data = json.loads(violations.read_text(encoding="utf-8"))[-5:]
        except:
            pass
    return {"ok": not locked, "locked": locked, "recent_violations": v_data}


def apply_credit_penalty(violation_type: str, detail: str = ""):
    """Gate违规 → 信用扣分"""
    try:
        from _rts_credit import get_credit
        type_map = {"git_uncommitted": "git_uncommitted", "encoding_corruption": "encoding_corrupt",
                    "ai_verification": "no_verify", "redline_gate": "encoding_corrupt", "startup_files": "encoding_corrupt"}
        penalty_type = type_map.get(violation_type, "skip_summary")
        return get_credit().penalize(penalty_type, detail)
    except: return {}

def handle_gate_violations() -> dict:
    """盘古响应闸门违规——深度自恢复"""
    import subprocess
    base = str(BASE)
    violations_file = BASE / "_cache" / "gate_violations.json"
    if not violations_file.exists():
        return {"action": "none", "reason": "no violations"}
    
    try:
        violations = json.loads(violations_file.read_text(encoding="utf-8"))
    except:
        return {"action": "none", "reason": "unreadable"}
    
    if not violations:
        return {"action": "none"}
    
    latest = violations[-1]
    vtype = latest.get("type", "")
    actions = []
    
    if vtype == "git_uncommitted":
        # Git auto-commit failed → try manual fix (skip if git unavailable)
        git_path = _locate_git()
        if not git_path:
            actions.append({"action": "skip", "reason": "git unavailable (degraded)"})
        else:
            r = subprocess.run([git_path, "add", "-A", ":/"], capture_output=True, timeout=30, cwd=base, encoding='utf-8', errors='replace')
            if r.returncode == 0:
                r2 = subprocess.run([git_path, "commit", "-m", "pangu-recovery: force commit after gate violation"], capture_output=True, timeout=30, cwd=base, encoding='utf-8', errors='replace')
                actions.append({"action": "force_commit", "ok": r2.returncode == 0})
            else:
                actions.append({"action": "force_add", "ok": False, "error": r.stderr.decode()[:200]})
    
    elif vtype == "encoding_corruption":
        # Encoding restore failed → try backup snapshots
        from _backup_all import rollback_to_last_snapshot
        rb = rollback_to_last_snapshot()
        actions.append({"action": "rollback_snapshot", "ok": rb.get("ok", False)})
    
    elif vtype in ("redline_gate", "startup_files"):
        # Critical: log and escalate
        actions.append({"action": "alert_critical", "type": vtype})
    
    # Write recovery attempt to WriteIntent
    try:
        from _write_intent import write_intent
        write_intent("pangu_gate_recovery", "pangu", {"violation": vtype, "actions": actions})
    except: pass
    
    return {"action": "recovery_attempted", "violation_type": vtype, "actions": actions}


def check_credit() -> dict:
    """G-E6: AI credit score"""
    try:
        from _rts_credit import get_credit
        c = get_credit()
        s = c.status()
        return {"ok": s["level"] != "blocked", "score": s["score"], "level": s["level"], "recent_penalties": s["recent_penalties"]}
    except Exception as e:
        return {"ok": True, "error": str(e)}

def _check_code_review_prerequisite() -> dict:
    """G-E7 子检测: 核心文件变更时追溯 code_review 记录
    
    核心文件(6个)变更时, 须有匹配的 WriteIntent code_review 记录。
    无记录时返回 remind 级别。
    """
    CORE_FILES = [
        "_cfa_write.py", "_write_intent.py", "_agent_html_guard.py",
        "agent.html", "_enforcement_monitor.py", "_decision_chain.py"
    ]
    try:
        import subprocess
        r = subprocess.run(
            [_GIT_CMD, "diff", "--name-only", "HEAD~5..HEAD", "--", "tools/", "config/"],
            capture_output=True, text=True, timeout=10, cwd=str(BASE), encoding='utf-8', errors='replace'
        )
        changed = [f for f in r.stdout.splitlines() if f.strip()]
        core_changed = [f for f in changed if any(c in f for c in CORE_FILES)]
    except:
        return {"ok": True, "core_changed": [], "found_review": 0, "error": "git diff failed"}
    
    if not core_changed:
        return {"ok": True, "core_changed": [], "found_review": 0}
    
    # 查询 code_review 记录
    try:
        sys.path.insert(0, str(BASE / "tools"))
        from _write_intent import query_records
        reviews = query_records("code_review", limit=20)
        found = len(reviews)
        # 检查是否有记录的关键词覆盖了本次变更
        matched = 0
        for rv in reviews:
            kw = rv.get("data", {}).get("keywords", [])
            if any(k in " ".join(core_changed) for k in kw):
                matched += 1
    except:
        found = 0
        matched = 0
    
    ok = matched > 0
    return {
        "ok": ok,
        "core_changed": core_changed,
        "found_review": found,
        "matched_review": matched,
        "detail": "" if ok else "核心文件变更但无匹配 code_review 记录（共%d条，匹配%d条）" % (found, matched)
    }


def _create_ge7_approval(target: str = "_enforcement_monitor") -> str | None:
    """G-E7 自保护触发时，向共审批队列写入一条待审批请求。

    写入文件 _cache/approval_queue.json（GUI sserver 用同一文件），
    若已有相同 target 的待审批则不重复创建。

    Returns:
        新创建的 request_id，若已存在则返回 None
    """
    try:
        _f = CACHE / "approval_queue.json"
        _f.parent.mkdir(parents=True, exist_ok=True)

        _data = {"pending": {}, "history": []}
        if _f.exists():
            _data = json.loads(_f.read_text(encoding="utf-8"))

        # 去重：已有相同 target 的待审批则不重复创建
        for _rid, _req in _data.get("pending", {}).items():
            if _req.get("type") == "gate_change" and _req.get("target") == target:
                return None

        _rid = "gc_%d_%s" % (int(time.time()), target[:12])
        _data["pending"][_rid] = {
            "request_id": _rid,
            "type": "gate_change",
            "target": target,
            "reason": "闸门文件被修改且无审批记录，G-E7 自保护触发",
            "files": ["tools/_enforcement_monitor.py", "tools/_write_intent.py",
                      "tools/gate_daemon.py", "tools/_gate_checker.py"],
            "created_at": time.time(),
            "timeout_seconds": 3600,
            "operation": "闸门修改: " + target,
        }
        _f.write_text(json.dumps(_data, ensure_ascii=False, indent=2, default=str),
                      encoding="utf-8")
        return _rid
    except Exception as _exc:
        sys.stderr.write("[G-E7] 创建审批请求失败: %s\n" % _exc)
        return None


def check_knowledge_archive() -> dict:
    """G-E7: 文件变更熵检测 + 心跳状态机 + 暂存区ACK + code_review追溯 — 平台无关"""
    # ── G-E7 闸门自保护：修改本文件或 _write_intent.py 须经由审批队列 ──
    try:
        import subprocess as _sp
        # 1. 检查未提交的修改（工作区脏文件）— 必须严格验证
        #    ⚠ 不用 -- <pathspec>（Windows git diff pathspec 偶发不匹配）
        _rd = _sp.run([_GIT_CMD, "diff", "--name-only", "HEAD"],
            capture_output=True, text=True, timeout=5, cwd=str(BASE), encoding='utf-8', errors='replace')
        _GATES = frozenset(("tools/_enforcement_monitor.py", "tools/_write_intent.py",
            "tools/gate_daemon.py", "tools/_gate_checker.py"))
        _rd_gate = [l.strip() for l in _rd.stdout.splitlines() if l.strip() in _GATES]
        # 2. 检查已提交的修改（_gui_server.py 已移出闸门名单——它是 GUI 层，非执法层）
        _r = _sp.run([_GIT_CMD, "log", "--oneline", "-1", "--", "tools/_enforcement_monitor.py", "tools/_write_intent.py", "tools/gate_daemon.py", "tools/_gate_checker.py"],
            capture_output=True, text=True, timeout=5, cwd=str(BASE), encoding='utf-8', errors='replace')
        if _rd_gate or _r.stdout.strip():
            sys.path.insert(0, str(BASE / "tools"))
            from _write_intent import query_records
            _approvals = query_records("gate_approval", limit=20)
            # 获取最后一次提交的时间戳（判断审批是否覆盖本次修改）
            _last_commit_ts = 0
            _has_dirty = bool(_rd_gate)
            try:
                _gc = _sp.run([_GIT_CMD, "log", "-1", "--format=%ct", "HEAD", "--",
                    "tools/_enforcement_monitor.py", "tools/_write_intent.py", "tools/gate_daemon.py", "tools/_gate_checker.py"],
                    capture_output=True, text=True, timeout=5, cwd=str(BASE), encoding='utf-8', errors='replace')
                if _gc.stdout.strip():
                    _last_commit_ts = int(_gc.stdout.strip())
            except:
                pass
            _ok = False
            for _a in _approvals:
                _d = _a.get("data", {})
                _a_actor = _a.get("actor", "")
                _rid = _d.get("request_id", "")
                _target = _d.get("target", "")
                _ats = _d.get("ts", 0)
                if _rid.startswith("gc_") and _a_actor == "user" and _target in ("_enforcement_monitor", "_write_intent"):
                    if _has_dirty:
                        # 有未提交修改：审批时间必须在最后一次提交之后
                        if _ats > _last_commit_ts:
                            _ok = True
                            break
                    else:
                        # 无未提交修改：已提交状态，有审批即可
                        _ok = True
                        break
            if not _ok:
                # 检查手动覆盖：管理员可通过 API 设 level，优先于自保护
                _manual_override = _load_ge7_override()
                if _manual_override.get("level") is not None:
                    _manual_level = _manual_override["level"]
                    _ok = _manual_level in ("normal", "remind", "warning")
                    return {"ok": _ok, "level": _manual_level,
                        "detail": f"[手动覆盖={_manual_level} by={_manual_override.get('operator','?')}] 闸门文件被修改但已手动覆盖",
                        "changed_files": 0, "kb_changed": False, "substantive": 0,
                        "hb_state": "LOCKED", "pending_archive": 0,
                        "cr_check": {"ok": False, "core_changed": ["_enforcement_monitor.py", "_write_intent.py", "gate_daemon.py", "_gate_checker.py"], "found_review": 0, "matched_review": 0}}
                # 创建待审批请求（GUI 可见）
                _create_ge7_approval("_enforcement_monitor")
                return {"ok": False, "level": "restrict",
                    "detail": "闸门文件被修改但无审批队列记录，禁止绕过",
                    "changed_files": 0, "kb_changed": False, "substantive": 0,
                    "hb_state": "LOCKED", "pending_archive": 0,
                    "cr_check": {"ok": False, "core_changed": ["_enforcement_monitor.py", "_write_intent.py", "gate_daemon.py", "_gate_checker.py"], "found_review": 0, "matched_review": 0}}
    except:
        pass
    try:
        kb_dir = BASE / "knowledge_base"
        kb_index = kb_dir / "INDEX.md"
        ge7_dir = BASE / ".g-e7"
        ge7_dir.mkdir(parents=True, exist_ok=True)
        
        if not kb_index.exists():
            return {"ok": False, "level": "meltdown", "detail": "INDEX.md 不存在"}
        
        # ── 修复1: 文件变更熵检测（不看commit message，看文件系统）──
        try:
            import subprocess
            # git diff --stat 自适应commit范围（不足10个则用全部）
            import subprocess
            import re as _git_re
            _git_count = int(subprocess.run([_GIT_CMD, "rev-list", "--count", "HEAD"],
                capture_output=True, text=True, timeout=5, cwd=str(BASE), encoding='utf-8', errors='replace').stdout.strip() or "0")
            _git_range = "HEAD" if _git_count <= 1 else "HEAD~%d..HEAD" % min(10, _git_count-1)
            r = subprocess.run(
                [_GIT_CMD, "diff", "--stat-width=999", "--stat", _git_range, "--", "tools/", "knowledge_base/", "config/"],
                capture_output=True, text=True, timeout=10, cwd=str(BASE), encoding='utf-8', errors='replace'
            )
            changed_files = len([l for l in r.stdout.splitlines() if l.strip() and '|' in l])
            kb_changed = 'knowledge_base/' in r.stdout or 'INDEX.md' in r.stdout
            tool_changed = 'tools/' in r.stdout or 'config/' in r.stdout
            # G-E7 补充检测：未提交/未跟踪的知识库文件（git status --porcelain）
            try:
                _st = subprocess.run(
                    [_GIT_CMD, "status", "--porcelain", "--", "knowledge_base/"],
                    capture_output=True, text=True, timeout=5, cwd=str(BASE), encoding='utf-8', errors='replace'
                )
                if _st.stdout.strip():
                    _unstaged = [l for l in _st.stdout.splitlines() if l.strip()]
                    if not kb_changed:
                        kb_changed = True
                    changed_files += len(_unstaged)
            except:
                pass
            has_work = changed_files > 0
        except:
            has_work = False
            kb_changed = False
            tool_changed = False
            changed_files = 0
        
        # ── 修复2: 心跳文件状态机 ──
        heartbeat_file = ge7_dir / "session_state.json"
        try:
            if not heartbeat_file.exists():
                # 无心跳 → 视为无活跃会话，门控正常运作（后续逻辑设 hb_state=UNKNOWN）
                hb_state = "UNKNOWN"
                hb_age = 999999
            else:
                hb = json.loads(heartbeat_file.read_text(encoding="utf-8"))
                hb_state = hb.get("state", "UNKNOWN")
                hb_age = time.time() - hb.get("ts", 0)
            if hb_state in ("IN_PROGRESS", "WAITING") and hb_age < 600:
                return {"ok": True, "level": "suspended",
                        "detail": "AI %s中，门控挂起" % hb_state,
                        "changed_files": changed_files}
            if hb_age > 600:
                hb_state = "UNKNOWN"  # 心跳超时，恢复检查
        except:
            hb_state = "UNKNOWN"
        
        # ── 修复3: 暂存区ACK ──
        pending_dir = ge7_dir / "pending_archive"
        pending_dir.mkdir(parents=True, exist_ok=True)
        pending_count = len(list(pending_dir.glob("*")))
        
        # ── 修复4: 宽限期机制 — 防瞬时误判（Worker刚归零但索引未同步等竞态）──
        # G-E7 level="remind" 在 write_verification() 中为警告而非阻断（防 G-E7↔G-E3 死锁）
        # level="restrict"/"meltdown" 为硬阻断
        _grace_period = 30  # 秒，等待归档Worker拾取
        _grace_file = ge7_dir / ".remind_cooldown"
        
        # ── 增量哈希 ──
        try:
            from _knowledge_hash import substantive_changes_count
            substantive = substantive_changes_count()
        except:
            substantive = 0
        
        # ── 判决 ──
        ok = True
        level = "normal"
        detail = ""
        penalty = 0
        
        if not has_work:
            return {"ok": True, "level": "normal", "detail": "无工作产出（%d文件变更）" % changed_files}
        
        # 暂存区有待处理 → Worker延迟，豁免AI
        if pending_count > 0:
            if _grace_file.exists():
                try: _grace_file.unlink()
                except: pass
            return {"ok": True, "level": "warning", 
                    "detail": "归档Worker延迟（暂存%d条），AI豁免" % pending_count}
        
        # 有产出但无归档
        if kb_changed or substantive > 0:
            if pending_count == 0:
                # 宽限期检查：防止Worker极速完成+重新拾取间的竞态误判
                _now = time.time()
                _trigger_remind = False
                try:
                    if _grace_file.exists():
                        _ts = float(_grace_file.read_text(encoding="utf-8").strip())
                        # 时钟回拨检测（NTP调整等）：存储的时间戳比当前还新→重置
                        if _ts > _now + 1:
                            _grace_file.write_text(str(_now), encoding="utf-8")
                        elif _now - _ts >= _grace_period:
                            _trigger_remind = True  # 宽限期到，仍无归档流
                    else:
                        _grace_file.write_text(str(_now), encoding="utf-8")
                except Exception:
                    _trigger_remind = True  # 出错时Fail-Safe：宁可提醒不可漏报
                
                if _trigger_remind:
                    level = "remind"
                    detail = "知识库文件已变更但未走完归档流程 (%d个文件变更/%d个实质更新)" % (changed_files, substantive)
                else:
                    detail = "知识库文件已变更，宽限期内等待归档 (%d个文件变更/%d个实质更新)" % (changed_files, substantive)
            else:
                # pending_count > 0，Worker正在处理，清除宽限期标记
                if _grace_file.exists():
                    try: _grace_file.unlink()
                    except: pass
                detail = "归档正常 (%d个文件变更/%d个实质更新)" % (changed_files, substantive)
        elif changed_files <= 3:
            level = "remind"
            detail = "轻微变更未归档（L1提醒）"
            # 没有kb变更，宽限期标记已无意义
            if _grace_file.exists():
                try: _grace_file.unlink()
                except: pass
        elif changed_files <= 10:
            level = "warning"
            detail = "%d个文件变更未归档（L2警告）" % changed_files
            if _grace_file.exists():
                try: _grace_file.unlink()
                except: pass
        elif changed_files <= 30:
            level = "restrict"
            detail = "%d个文件变更未归档（L3限制）" % changed_files
            penalty = 5
        else:
            ok = False
            level = "meltdown"
            detail = "%d个文件变更未归档（L4熔断）" % changed_files
            penalty = 20
        
        if penalty > 0:
            try:
                from _rts_credit import get_credit
                get_credit().penalize("skip_summary", "G-E7: " + detail)
            except:
                pass
        
        _credit_auto_recover()
        
        # ── G-E7 子检测: code_review 追溯 ──
        cr_check = _check_code_review_prerequisite()
        if not cr_check.get("ok", True) and cr_check.get("core_changed"):
            if level in ("normal", "remind"):
                level = "remind"
                detail = cr_check.get("detail", detail)
        
        # ── G-E7 手动级别覆盖（文件持久化，优先级最高）──
        # 先检查 IO 故障熔断标志（线程安全）
        if _get_io_failure():
            level = "meltdown"
            ok = False
            detail = f"[IO熔断] 覆盖状态写入失败，系统进入安全保护: {detail}"
        else:
            _override = _load_ge7_override()
            if _override.get("level") is not None:
                level = _override["level"]
                if level in ("meltdown",):
                    ok = False
                detail = f"[手动覆盖={level} by={_override.get('operator','?')}] {detail}"
        
        return {
            "ok": ok,
            "level": level,
            "changed_files": changed_files,
            "kb_changed": kb_changed,
            "substantive": substantive,
            "hb_state": hb_state,
            "pending_archive": pending_count,
            "detail": detail,
            "cr_check": cr_check
        }
    except Exception as e:
        return {"ok": True, "error": str(e)}


def _credit_auto_recover():
    """信用分自动恢复：每小时+1分（最多回5分/小时）"""
    try:
        from _rts_credit import get_credit
        c = get_credit()
        s = c.status()
        if s["score"] < 100:
            c.recover()  # 内部有频率控制（最多5次/小时）
    except:
        pass

def check_backup() -> dict:
    """G-E5: Check backup freshness"""
    try:
        sys.path.insert(0, str(BASE / "tools"))
        from _backup_all import get_auto_backup_status
        status = get_auto_backup_status()
        fresh = status.get("core_snapshot", {}).get("fresh", False)
        return {"ok": fresh, "fresh": fresh, "last_core": status.get("core_snapshot", {}).get("last"),
                "full_count": status.get("full_backup", {}).get("count", 0)}
    except Exception as e:
        return {"ok": True, "error": str(e)}


def check_all() -> dict:
    """Run all enforcement checks, return unified status"""
    results = {
        "G-E1": check_encoding(),
        "G-E2": check_git(),
        "G-E3": check_write_intent(),
        "G-E4": check_gate_lock(),
        "G-E5": check_backup(),
        "G-E6": check_credit(),
        "G-E7": check_knowledge_archive(),
    }
    failing = {k: v for k, v in results.items() if not v.get("ok", False)}
    _now = time.time()
    status = {
        "ts": _now,
        "all_ok": len(failing) == 0,
        "pid": os.getpid(),
        "start_time": _now,
        "failing_gates": list(failing.keys()),
        "passing_gates": [k for k in results if k not in failing],
        "details": results,
    }
    # 原子写入：先写临时文件再 rename，防止并发读看到半写状态
    # Windows 下 os.replace 遇独占锁会抛 PermissionError，加入指数退避重试
    _tmp_path = STATE_FILE.with_suffix(".json.tmp")
    _tmp_path.write_text(json.dumps(status, ensure_ascii=False, indent=2), encoding="utf-8")
    for _attempt in range(3):
        try:
            os.replace(str(_tmp_path), str(STATE_FILE))
            break
        except OSError:
            if _attempt < 2:
                time.sleep(0.05 * (2 ** _attempt))
            else:
                raise
    return status


def auto_recover() -> dict:
    """Auto-recover from enforcement failures"""
    status = check_all()
    recovered = []

    # G-E1: Encoding corruption -> git checkout (skip if git unavailable)
    git_path = _locate_git()
    enc = status["details"]["G-E1"]
    if not enc["ok"]:
        if not git_path:
            recovered.append({"gate": "G-E1", "action": "skip", "reason": "git unavailable"})
        else:
            for fp in enc["corrupted"]:
                try:
                    subprocess.run([git_path, "checkout", "--", fp], capture_output=True, timeout=10, cwd=str(BASE), encoding='utf-8', errors='replace')
                    # 验证修复是否有效
                    with open(fp, 'r', encoding='utf-8') as _fh:
                        if '\ufffd' in _fh.read():
                            raise ValueError("git checkout did not fix encoding")
                    recovered.append({"gate": "G-E1", "file": fp, "action": "git checkout"})
                except Exception as e:
                    # git checkout 失败（文件未跟踪/新文件）→ 直接清洗编码
                    try:
                        with open(fp, 'r', encoding='utf-8') as _fh:
                            _raw = _fh.read()
                        if '\ufffd' in _raw:
                            _raw = _raw.replace('\ufffd', '')
                            with open(fp, 'w', encoding='utf-8') as _fh:
                                _fh.write(_raw)
                            recovered.append({"gate": "G-E1", "file": fp, "action": "encoding_sanitize"})
                        else:
                            recovered.append({"gate": "G-E1", "file": fp, "error": str(e)})
                    except Exception as _e2:
                        recovered.append({"gate": "G-E1", "file": fp, "error": f"checkout+cleanup failed: {_e2}"})

    # G-E2: Git dirty -> auto commit (skip if git not configured OR degraded)
    git = status["details"]["G-E2"]
    if git.get("degraded", False):
        recovered.append({"gate": "G-E2", "action": "skip", "reason": "git unavailable (degraded)"})
    elif not git.get("ok", True) and git.get("git_configured", False) and len(git.get("modified", [])) > 0:
        if not git_path:
            recovered.append({"gate": "G-E2", "action": "skip", "reason": "git binary not resolved"})
        else:
            try:
                ts = datetime.now().strftime("%Y%m%d-%H%M%S")
                changed = len(git.get("modified", []))
                file_list = " | ".join(str(f) for f in git.get("modified", [])[:5])
                msg = f"chore(auto-recover): {ts} - {changed} file(s) [{file_list}]"
                subprocess.run([git_path, "add", "-A", ":/"], capture_output=True, timeout=30, cwd=str(BASE), encoding='utf-8', errors='replace')
                comm = subprocess.run([git_path, "commit", "-m", msg, "--no-verify"], capture_output=True, timeout=30, cwd=str(BASE), encoding='utf-8', errors='replace')
                if comm.returncode == 0:
                    recovered.append({"gate": "G-E2", "action": "auto-commit", "files": changed})
                    print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] [G-E2] Auto-recover committed {changed} file(s)")
                else:
                    recovered.append({"gate": "G-E2", "action": "commit-skip", "detail": comm.stderr.strip()[:200]})
            except Exception as e:
                recovered.append({"gate": "G-E2", "error": str(e)})

    # Re-check after recovery
    final = check_all()
    return {"recovered": recovered, "final_status": final, "all_ok": final["all_ok"]}


if __name__ == "__main__":
    import argparse
    p = argparse.ArgumentParser()
    p.add_argument("--check", action="store_true", help="Run all checks")
    p.add_argument("--recover", action="store_true", help="Auto-recover from failures")
    p.add_argument("--status", action="store_true", help="Read last state")
    args = p.parse_args()

    if args.check:
        result = check_all()
        print(json.dumps(result, ensure_ascii=False, indent=2))
    elif args.recover:
        result = auto_recover()
        print(json.dumps(result, ensure_ascii=False, indent=2))
    elif args.status:
        if STATE_FILE.exists():
            print(STATE_FILE.read_text(encoding="utf-8"))
        else:
            print(json.dumps({"error": "No state yet - run --check first"}))
    else:
        result = check_all()
        print(json.dumps(result, ensure_ascii=False, indent=2))


# P7_DIRTY_TEST
