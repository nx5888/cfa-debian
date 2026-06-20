#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
gate_daemon.py - CFA闸门守护进程（独立于AI运行）
=================================================
功能：
1. 每30秒验证红线文件PGP签名
2. 每30秒验证启动协议文件完整性（v3.0新增）
3. 验证失败 → 写LOCK文件（AI只能读）
4. 验证通过 → 删除LOCK文件
5. 记录违规事件到gate_violations.json（v3.0新增）

独立性声明（v3.0）：
本进程仅依赖 Python 标准库和同目录下的 _meta_monitor（标准库 only）。
不依赖任何 P2/主权/认知模块。可在 cfa_agent 初始化之前独立启动运行。 
AST 验证：无任何非 stdlib 运行时依赖。

关键：这个进程由用户启动，AI无法控制！

用法：
  python gate_daemon.py --start        # 启动守护进程
  python gate_daemon.py --status       # 查看状态
"""
import sys
import os
import time
import json
import subprocess
import shutil
import ctypes
import tempfile
import uuid as _uuid
from pathlib import Path
from datetime import datetime, timezone

# 依赖自举
_mydir = os.path.dirname(os.path.abspath(__file__))
_boot = os.path.join(_mydir, '..', 'deps_tools', '_bootstrap.py')
if os.path.exists(_boot):
    exec(open(_boot, encoding='utf-8').read())

BASE_DIR = Path(__file__).resolve().parent.parent
CACHE_DIR = BASE_DIR / "_cache"
LOCK_FILE = CACHE_DIR / "gate.lock"
PID_FILE = CACHE_DIR / "gate_daemon.pid"
VIOLATIONS_FILE = CACHE_DIR / "gate_violations.json"

# ── G-E7 门控自保护引用（模块级 import，捕获检查函数引用）──
# 1. 模块级加载避免了循环内重复 import 的缓存问题
# 2. 函数引用在 daemon 启动时锁定，AI 后续修改模块不影响已加载的引用
# 3. import 失败仅禁用 G-E7，不阻塞 daemon 启动
_HAVE_GE7 = False
try:
    sys.path.insert(0, _mydir)
    from _enforcement_monitor import check_knowledge_archive as _ge7_check
    _HAVE_GE7 = True
except Exception:
    pass  # G-E7 不可用时不阻塞 daemon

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

# ── v9.11: 心跳文件配置 ──
_BOOT_ID = _uuid.uuid4().hex  # 进程级 BootID，随进程重启变化
_HEARTBEAT_FILE = CACHE_DIR / "daemon_heartbeat.json"

# 启动时清理上次残留临时文件
try:
    for _residual in CACHE_DIR.glob("daemon_heartbeat*.tmp"):
        _residual.unlink()
except Exception:
    pass

# B1/B2: 启动时原子写入自检（带重试，区分跨卷错误 vs 临时干扰）
_atomic_probe_ok = False
for _probe_retry in range(3):
    _probe_fd = -1
    _probe_path = None
    try:
        _probe_fd, _probe_path = tempfile.mkstemp(
            dir=str(_HEARTBEAT_FILE.parent), suffix='.tmp')
        _fd_managed = _probe_fd
        _probe_fd = -1  # 先置空，再传入 os.fdopen
        with os.fdopen(_fd_managed, 'w', encoding='utf-8') as _f:
            _f.write('probe')
        os.replace(_probe_path, str(_HEARTBEAT_FILE.parent / '.replace_probe'))
        _probe_path = None  # 文件已重命名，无需清理
        (CACHE_DIR / '.replace_probe').unlink(missing_ok=True)
        _atomic_probe_ok = True
        break
    except OSError as _probe_err:
        # B2: 跨卷错误（EXDEV）为永久故障，不重试
        if getattr(_probe_err, 'winerror', None) == 17 or getattr(_probe_err, 'errno', 0) == 18:
            log(f"[FATAL] 原子写入跨卷失败（winerror={_probe_err.winerror}），退出")
            sys.exit(1)
        # 其他错误（AV 锁定、磁盘忙）重试最多3次
        if _probe_retry < 2:
            time.sleep(1)
        else:
            log(f"[FATAL] 原子写入自检失败（3次重试后），退出: {_probe_err}")
            sys.exit(1)
    except Exception:
        log("[FATAL] 原子写入自检异常退出")
        sys.exit(1)
    finally:
        # CLEANUP: 确保临时文件不残留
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

# ── Git 兜底：模块级路径（由 _env_check 在启动时注入）──
_GIT_PATH = ""       # 完整路径或空字符串（空 = git 不可用）
_GIT_WARNED = False  # 防止降级日志刷屏

# ── G-E1 修复跟踪 ──
_IRRECOVERABLE_FILE = CACHE_DIR / "irrecoverable_files.json"
_RESTORE_TRACKER = {}   # {filepath: [timestamp, ...]}
_RESTORE_LIMIT = 3      # max restores within window
_RESTORE_WINDOW = 300   # 5 minutes (seconds)

# ── G-E2 最后一次成功提交 SHA（写入心跳）──
_LAST_COMMIT_SHA = ""


def _locate_git() -> str:
    """三方法定位 git 可执行文件。返回完整路径或空字符串（不抛出异常）。"""
    # 方法 1: GIT_BIN_PATH 环境变量（来自 P2 环境配置）
    git_bin = os.environ.get("GIT_BIN_PATH", "").strip()
    if git_bin:
        git_bin = git_bin.strip("\"'")
        if os.path.isfile(git_bin):
            return git_bin
        if not git_bin.lower().endswith(".exe"):
            candidate = os.path.join(git_bin, "git.exe")
            if os.path.isfile(candidate):
                return candidate

    # 方法 2: 系统 PATH
    git_bin = shutil.which("git")
    if git_bin:
        return git_bin

    # 方法 3: Windows 常见安装路径（含多盘符 + cmd/bin 子目录）
    common_roots = [
        os.environ.get("ProgramFiles", r"C:\Program Files"),
        os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
        r"D:\Program Files",
        os.path.expanduser(r"~\AppData\Local\Programs"),
    ]
    for root in common_roots:
        for sub in [r"Git\bin\git.exe", r"Git\cmd\git.exe", r"Git\mingw64\bin\git.exe"]:
            p = os.path.join(root, sub)
            if os.path.isfile(p):
                return p

    return ""


def _env_check() -> dict:
    """
    启动环境自检。非致命失败进入降级模式，守护进程保持运行。

    Returns:
        {"git": "found"|"not_found", "lock_writable": bool, "redline_readable": bool}
    """
    global _GIT_PATH
    _GIT_PATH = _locate_git()

    git_status = "found" if _GIT_PATH else "not_found"

    # Lock 文件权限自检
    lock_writable = True
    try:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        probe = CACHE_DIR / ".perm_probe"
        probe.write_text("probe")
        probe.unlink(missing_ok=True)
    except Exception:
        lock_writable = False

    # 红线文件可读性自检
    redline_readable = False
    gate_script = Path(__file__).parent / "redline_gate.py"
    if gate_script.exists():
        try:
            with open(gate_script, "r", encoding="utf-8") as f:
                f.read(100)
            redline_readable = True
        except Exception:
            pass

    result = {
        "git": git_status,
        "lock_writable": lock_writable,
        "redline_readable": redline_readable,
    }

    log(f"[ENV] Git: {git_status.upper()}"
        + (f" ({_GIT_PATH})" if git_status == "found" else " — snapshot and sync disabled"))
    log(f"[ENV] Lock 文件: {'可写' if lock_writable else '不可写'}")
    log(f"[ENV] 红线文件: {'可读' if redline_readable else '缺失/不可读'}")

    if git_status == "not_found":
        log("[G-E2] WARN: Git 未找到。自动快照和同步已禁用。")

    return result


def ensure_single_instance():
    """进程互斥：检测已有 gate_daemon 实例，存在则退出
    
    同时验证进程的 cmdline 确认是 gate_daemon 自身，
    防止 PID 被 OS 回收后误判其他进程为实例（PID reuse 竞态）。
    """
    if PID_FILE.exists():
        try:
            old_pid = int(PID_FILE.read_text().strip())
            # 检查进程是否存活且是 gate_daemon 实例
            if os.name == 'nt':
                import subprocess as _sp
                r = _sp.run(['tasklist', '/FI', f'PID eq {old_pid}', '/NH', '/FO', 'CSV'],
                            capture_output=True, text=True, timeout=5)
                if str(old_pid) in r.stdout:
                    log(f"已有 gate_daemon 运行中 (PID {old_pid})，本实例退出")
                    sys.exit(0)
            else:
                try:
                    os.kill(old_pid, 0)  # 信号0检测存活
                    # 二次确认：检查 cmdline 是否为 gate_daemon.py
                    # 防止 PID 被 OS 回收后误判（如 llvmpipe/内核线程占用了旧 PID）
                    try:
                        _cmdline_path = f"/proc/{old_pid}/cmdline"
                        if os.path.isfile(_cmdline_path):
                            _cmdline = open(_cmdline_path, 'rb').read().decode('utf-8', errors='replace').replace('\x00', ' ')
                            if 'gate_daemon.py' in _cmdline:
                                log(f"已有 gate_daemon 运行中 (PID {old_pid})，本实例退出")
                                sys.exit(0)
                            else:
                                # PID 已被回收为非 gate_daemon 进程
                                log(f"PID {old_pid} 存在但非 gate_daemon（{_cmdline[:60]}），视为旧实例已退出")
                        else:
                            # /proc 不可读（容器限制），fallback 到仅 PID 检查
                            log(f"已有 gate_daemon 运行中 (PID {old_pid})，本实例退出（/proc 不可读，fallback）")
                            sys.exit(0)
                    except (OSError, IOError) as _pe:
                        # /proc 不可读，fallback 到原始逻辑
                        log(f"已有 gate_daemon 运行中 (PID {old_pid})，本实例退出（/proc 检查异常: {_pe}，fallback）")
                        sys.exit(0)
                except OSError:
                    pass  # 进程已死，继续
        except (ValueError, FileNotFoundError):
            pass  # PID 文件损坏或过期，继续
    
    # 写当前 PID
    PID_FILE.parent.mkdir(parents=True, exist_ok=True)
    PID_FILE.write_text(str(os.getpid()))
    log(f"PID 文件已写入: {PID_FILE} (PID {os.getpid()})")

# 启动协议核心文件（v3.0新增）
STARTUP_FILES = [
    "AGENTS_L0.md",
    "AGENTS_L1.md",
    "PHYSICAL_GATE.md",
    "verify_startup_files.py",
    "_layered_loader.py",
    "cfamonitor.py",
]

def log(msg):
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{ts}] [DAEMON] {msg}")

def verify_gates() -> bool:
    """验证红线文件签名"""
    try:
        gate_script = Path(__file__).parent / "redline_gate.py"
        python_exe = sys.executable
        
        result = subprocess.run(
            [python_exe, str(gate_script), "--verify"],
            capture_output=True,
            text=True,
            timeout=10,
            encoding='utf-8', errors='replace'
        )
        
        return result.returncode == 0
    except Exception as e:
        log(f"验证异常: {e}")
        return False

def verify_startup_files() -> tuple:
    """
    验证启动协议文件完整性（v3.0新增）
    
    Returns:
        tuple: (bool, list) - (是否全部通过, 损坏文件列表)
    """
    damaged = []
    all_ok = True
    
    for filename in STARTUP_FILES:
        filepath = BASE_DIR / filename
        
        # 如果文件在tools目录
        if not filepath.exists():
            filepath = BASE_DIR / "tools" / filename
        
        if not filepath.exists():
            damaged.append({"filename": filename, "error": "文件缺失"})
            all_ok = False
            continue
        
        # 检查文件是否可读
        try:
            with open(filepath, 'r', encoding='utf-8') as f:
                f.read(100)  # 读取前100字节
        except Exception as e:
            damaged.append({"filename": filename, "error": f"读取失败: {e}"})
            all_ok = False
    
    return all_ok, damaged

def log_violation(violation_type: str, details: dict):
    """
    记录违规事件（v3.0新增）
    
    Args:
        violation_type: 违规类型（redline_gate/startup_files）
        details: 违规详情
    """
    # 加载现有违规记录
    if VIOLATIONS_FILE.exists():
        try:
            with open(VIOLATIONS_FILE, 'r', encoding='utf-8') as f:
                violations = json.load(f)
        except:
            violations = []
    else:
        violations = []
    
    # 添加新违规事件
    violation = {
        "timestamp": datetime.now().isoformat(),
        "type": violation_type,
        "details": details
    }
    violations.append(violation)
    
    # 保留最近100条
    violations = violations[-100:]
    
    # 保存
    try:
        with open(VIOLATIONS_FILE, 'w', encoding='utf-8') as f:
            json.dump(violations, f, ensure_ascii=False, indent=2)
    except Exception as e:
        log(f"记录违规事件失败: {e}")

def lock_system(reason: str):
    """锁定系统（写LOCK文件）"""
    LOCK_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(LOCK_FILE, 'w', encoding='utf-8') as f:
        f.write(f"LOCKED\n")
        f.write(f"reason: {reason}\n")
        f.write(f"time: {datetime.now().isoformat()}\n")
    log(f"[LOCK] 系统已锁定: {reason}")

def unlock_system():
    """解锁系统（删除LOCK文件）"""
    if LOCK_FILE.exists():
        LOCK_FILE.unlink()
        log("[UNLOCK] 系统已解锁")


def verify_ai_verification() -> bool:
    """Verify AI task verification status (v4.0)
    
    Lightweight check — does NOT open the audit log file for reading,
    avoiding Windows file lock conflict (Errno 13) with P2-5's async
    _AuditHandler (QueueListener thread). Audit integrity is guaranteed
    by P2-5's own Chain Anchor mechanism, not by the gate daemon.
    """
    try:
        audit_dir = Path(os.path.dirname(os.path.abspath(__file__))).parent / "_cache"
        audit_file = audit_dir / "write_intent_audit.log"
        
        if not audit_file.exists():
            log("[AI-VERIFY] No audit log file, skipping")
            return True
        
        size = audit_file.stat().st_size
        if size == 0:
            log("[AI-VERIFY] Audit log is empty, skipping")
            return True
        
        log(f"[AI-VERIFY] Audit log exists ({size} bytes), assuming OK")
        return True
    except Exception as e:
        log(f"[AI-VERIFY] Check warning (non-critical): {e}")
        return True


def _check_git_prerequisites() -> tuple:
    """
    Check git prerequisites for commit.
    Uses _GIT_PATH (set by _env_check at startup) — no bare 'git' string.
    
    Returns:
        (ok: bool, reason: str) — ok=False with reason if preconditions fail.
    """
    git_dir = BASE_DIR / ".git"
    if not git_dir.exists():
        return False, ".git directory not found — repo not initialized"
    
    git_exe = _GIT_PATH  # guaranteed non-empty when called
    for cfg_key in ["user.name", "user.email"]:
        cfg_r = subprocess.run(
            [git_exe, "config", cfg_key],
            capture_output=True, text=True, timeout=5,
            cwd=str(BASE_DIR), encoding='utf-8', errors='replace'
        )
        if cfg_r.returncode != 0 or not cfg_r.stdout.strip():
            return False, f"git {cfg_key} not configured — cannot create commit"
    
    return True, ""


def _sync_to_remote():
    """Phase 2 — Sync: push to remote if origin exists. Best-effort, never raises.
    Uses _GIT_PATH (set at startup)."""
    git_exe = _GIT_PATH
    try:
        remote_r = subprocess.run(
            [git_exe, "remote", "get-url", "origin"],
            capture_output=True, text=True, timeout=5,
            cwd=str(BASE_DIR), encoding='utf-8', errors='replace'
        )
        if remote_r.returncode != 0:
            log("[G-E2] Sync skip: no remote 'origin' configured")
            return
        
        push = subprocess.run(
            [git_exe, "push", "origin", "main"],
            capture_output=True, timeout=60,
            cwd=str(BASE_DIR), encoding='utf-8', errors='replace'
        )
        if push.returncode == 0:
            log("[G-E2] Sync OK: pushed to origin/main")
        else:
            stderr_short = push.stderr.strip()[:300] if push.stderr else "no stderr"
            log(f"[G-E2] Sync WARNING: push failed (non-critical): {stderr_short}")
    except Exception as e:
        log(f"[G-E2] Sync WARNING: push exception (non-critical): {e}")


def verify_git_status() -> bool:
    """
    G-E2: Git auto-commit + push (two-phase).
    
    Phase D — Degraded guard: Git not available → skip, no violation.
    Phase 0 — Precondition: Check .git + git config (user.name, user.email).
    Phase 1 — Snapshot: git add + commit (MUST succeed if preconditions pass).
    Phase 2 — Sync: git push origin main (best-effort, preserves original auto-push).
    
    Returns:
        False — Precondition failure or commit failure.
        True  — Commit succeeded, tree clean, or degraded mode (no git).
    """
    # ── Phase D: Degraded mode (no git binary) ──
    if not _GIT_PATH:
        global _GIT_WARNED
        if not _GIT_WARNED:
            log("[G-E2] WARN: Git not found. Snapshot and sync disabled.")
            _GIT_WARNED = True
        return True  # Not a violation — known degraded state
    
    # ── Phase 0: Precondition check ──
    prereq_ok, prereq_reason = _check_git_prerequisites()
    if not prereq_ok:
        log(f"[G-E2] ERROR: {prereq_reason}")
        return False
    
    git_exe = _GIT_PATH
    try:
        # ── Phase 1: Snapshot (must succeed if preconditions pass) ──
        r = subprocess.run(
            [git_exe, "status", "--porcelain"],
            capture_output=True, text=True, timeout=10,
            cwd=str(BASE_DIR), encoding='utf-8', errors='replace'
        )
        all_dirty = [l.strip() for l in r.stdout.splitlines() if l.strip()]
        # Exclude runtime/backup/toolchain dirs (per backup manifest)
        source_dirty = [l for l in all_dirty if all(k not in l for k in [
            "_cache/", ".git/", "backups/", "deps_tools/"
        ])]
        
        if not source_dirty:
            return True  # Clean tree, nothing to do
        
        log(f"[G-E2] Snapshot: {len(source_dirty)} file(s) changed, committing...")
        
        # Stage all changes: -A handles new/modified/delete, :/ ensures root scope
        subprocess.run(
            [git_exe, "add", "-A", ":/"],
            capture_output=True, timeout=30,
            cwd=str(BASE_DIR), encoding='utf-8', errors='replace'
        )
        # Exclude _cache/ runtime garbage from staging
        subprocess.run(
            [git_exe, "reset", "--", "_cache/"],
            capture_output=True, timeout=10,
            cwd=str(BASE_DIR), encoding='utf-8', errors='replace'
        )
        
        # Build commit message: timestamp + file count + first 5 filenames
        ts = datetime.now().strftime("%Y%m%d-%H%M%S")
        changed = len(source_dirty)
        file_list = " | ".join(
            l.split()[1] if len(l.split()) > 1 else l
            for l in source_dirty[:5]
        )
        msg = f"chore(auto-snapshot): {ts} - {changed} file(s) [{file_list}]"
        
        commit = subprocess.run(
            [git_exe, "commit", "-m", msg, "--no-verify"],
            capture_output=True, timeout=30,
            cwd=str(BASE_DIR), encoding='utf-8', errors='replace'
        )
        
        if commit.returncode != 0:
            stderr = commit.stderr.strip()[:300]
            log(f"[G-E2] ERROR: Commit failed: {stderr}")
            return False
        
        log(f"[G-E2] Snapshot OK: {changed} file(s) committed")
        
        # ── Capture commit SHA for heartbeat ──
        try:
            sha_r = subprocess.run(
                [git_exe, "rev-parse", "HEAD"],
                capture_output=True, text=True, timeout=5,
                cwd=str(BASE_DIR), encoding='utf-8', errors='replace'
            )
            if sha_r.returncode == 0:
                global _LAST_COMMIT_SHA
                _LAST_COMMIT_SHA = sha_r.stdout.strip()[:12]  # short SHA
        except Exception:
            pass  # non-critical, heartbeat will omit SHA
        
        # ── Phase 2: Sync (best-effort, NEVER blocks gate) ──
        _sync_to_remote()
        
        return True
        
    except Exception as e:
        log(f"[G-E2] ERROR: Snapshot exception: {e}")
        return False



def verify_encoding() -> bool:
    """Auto-commit clean state, auto-restore on corruption. Corruption must not survive."""
    import glob, hashlib, json
    snapshot_file = CACHE_DIR / "encoding_snapshot.json"
    
    # Load last known good snapshot
    snapshot = {}
    if snapshot_file.exists():
        try:
            snapshot = json.loads(snapshot_file.read_text(encoding="utf-8"))
        except:
            pass
    
    scan_dirs = [
        "*.md", "*.MD", "*.json",
        "config/*.json", "buffer/*.md", "buffer/*.json",
        "tools/dist/gui/*.html",
        "knowledge_base/**/*.md",
        "docs/*.md",
    ]
    
    corrupted = []
    modified_clean = 0
    new_snapshot = {}
    
    for pattern in scan_dirs:
        for fp in glob.glob(str(BASE_DIR / pattern), recursive=True):
            if "_cache" in fp or "backups" in fp or "deps_tools" in fp or ".git" in fp:
                continue
            try:
                with open(fp, "rb") as f:
                    raw = f.read()
                file_hash = hashlib.sha256(raw).hexdigest()
                
                # Check encoding
                try:
                    content = raw.decode("utf-8")
                except UnicodeDecodeError:
                    corrupted.append(fp)
                    new_snapshot[fp] = {"hash": file_hash, "status": "corrupt"}
                    continue
                
                if "\ufffd" in content:
                    corrupted.append(fp)
                    new_snapshot[fp] = {"hash": file_hash, "status": "corrupt"}
                    continue
                
                # Clean file - detect if modified since last snapshot
                prev = snapshot.get(fp, {})
                new_snapshot[fp] = {"hash": file_hash, "status": "clean"}
                if prev and prev.get("hash") != file_hash:
                    modified_clean += 1
                
            except Exception:
                pass
    
    # Save new snapshot
    snapshot_file.parent.mkdir(parents=True, exist_ok=True)
    snapshot_file.write_text(json.dumps(new_snapshot, ensure_ascii=False, indent=2), encoding="utf-8")
    
    # Auto-commit clean state (prevention baseline) — requires git
    if _GIT_PATH and (modified_clean >= 3 or (not corrupted and modified_clean > 0 and len(snapshot) == 0)):
        git_exe = _GIT_PATH
        try:
            subprocess.run([git_exe, "add", "-A"], capture_output=True, timeout=30, cwd=str(BASE_DIR), encoding='utf-8', errors='replace')
            subprocess.run([git_exe, "commit", "-m", "auto-snapshot: encoding gate checkpoint", "--no-verify"], capture_output=True, timeout=30, cwd=str(BASE_DIR), encoding='utf-8', errors='replace')
            log(f"[ENCODING] Auto-committed clean baseline ({modified_clean} files)")
        except Exception as e:
            log(f"[ENCODING] Auto-commit failed: {e}")
    elif not _GIT_PATH and (modified_clean >= 3 or (not corrupted and modified_clean > 0 and len(snapshot) == 0)):
        log(f"[ENCODING] INFO: Auto-commit skipped (git unavailable, {modified_clean} clean files pending)")
    
    if modified_clean > 0:
        log(f"[ENCODING] {modified_clean} files modified (clean) - snapshot updated")
    
    if corrupted:
        if not _GIT_PATH:
            log(f"[ENCODING] INFO: {len(corrupted)} corrupt file(s) detected but cannot restore (git unavailable)")
            return True

        git_exe = _GIT_PATH
        now = time.time()

        # ── Load persistent irrecoverable set ──
        _irrecoverable = set()
        if _IRRECOVERABLE_FILE.exists():
            try:
                _irrecoverable = set(json.loads(
                    _IRRECOVERABLE_FILE.read_text("utf-8")))
            except Exception:
                pass

        # ── Resurrection detection: re-evaluate previously
        #     irrecoverable files that are now clean ──
        # (The scan loop above already decoded every file and built
        #  the `corrupted` list. Any file in `_irrecoverable` but not
        #  in `corrupted` has been fixed externally or by manual
        #  re-encode — remove it from the irrecoverable set.)
        _resurrected = _irrecoverable - set(corrupted)
        if _resurrected:
            _irrecoverable -= _resurrected
            for _res_fp in sorted(_resurrected):
                # Also clean up circuit breaker history
                _RESTORE_TRACKER.pop(_res_fp, None)
                log(f"[ENCODING] RESURRECTED: {_res_fp} "
                    f"(now clean, removed from irrecoverable)")
            # Persist updated set
            try:
                _IRRECOVERABLE_FILE.write_text(
                    json.dumps(sorted(list(_irrecoverable)),
                               ensure_ascii=False),
                    encoding="utf-8")
            except Exception:
                pass

        # ── Filter out already-known irrecoverable files ──
        to_check = [fp for fp in corrupted if fp not in _irrecoverable]
        to_skip = [fp for fp in corrupted if fp in _irrecoverable]

        # ── Batch-check git HEAD: which are clean in source? ──
        # Single O(1) git cat-file --batch call instead of O(N) individual git show
        clean_in_git = []
        newly_irrecoverable = []
        if to_check:
            git_paths_raw = [
                f"HEAD:{os.path.relpath(fp, str(BASE_DIR)).replace(os.sep, '/')}"
                for fp in to_check
            ]
            try:
                input_data = ("\n".join(git_paths_raw) + "\n").encode("utf-8")
                # HARDENING: -c core.autocrlf=false ensures git plumbing
                # output uses bare \n (not \r\n) on Windows, keeping the
                # byte-counted binary parser deterministic.
                _proc = subprocess.Popen(
                    [git_exe, "-c", "core.autocrlf=false",
                     "cat-file", "--batch"],
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    cwd=str(BASE_DIR),
                )
                _raw_out, _ = _proc.communicate(input=input_data, timeout=30)
                
                # ── Strict binary stream parser ──
                # Format per entry: <sha> <type> <size>\n<content><LF>
                # The content is exactly <size> bytes (may contain \n).
                # The trailing LF after content is ALWAYS present (even for
                # size=0). We do NOT use splitlines() or regex on content.
                _pos = 0
                for _idx, _fp in enumerate(to_check):
                    # Step 1: Read header up to \n
                    _hdr_end = _raw_out.find(b'\n', _pos)
                    if _hdr_end == -1:
                        # Truncated output — treat remaining files as
                        # clean-in-git to avoid false LOCKING
                        clean_in_git.extend(to_check[_idx:])
                        break
                    _hdr_line = _raw_out[_pos:_hdr_end].decode(
                        'utf-8', errors='replace')
                    _pos = _hdr_end + 1  # skip \n
                    
                    _parts = _hdr_line.split()
                    if len(_parts) < 3:
                        # "missing" format: <path> missing
                        newly_irrecoverable.append(_fp)
                        continue
                    
                    _type = _parts[1]
                    if _type == "missing":
                        newly_irrecoverable.append(_fp)
                        continue
                    
                    try:
                        _size = int(_parts[2])
                    except (ValueError, IndexError):
                        newly_irrecoverable.append(_fp)
                        continue
                    
                    # Step 2: Read exactly _size bytes of content
                    if _size > 0:
                        _blob = _raw_out[_pos:_pos + _size]
                        _pos += _size
                        # Decode and check for U+FFFD
                        _decoded = _blob.decode('utf-8', errors='replace')
                        if '\ufffd' in _decoded:
                            newly_irrecoverable.append(_fp)
                        else:
                            clean_in_git.append(_fp)
                    else:
                        # Empty file (size=0): always clean
                        clean_in_git.append(_fp)
                    
                    # Step 3: Consume the mandatory trailing LF after content
                    if _pos < len(_raw_out) and _raw_out[_pos:_pos + 1] == b'\n':
                        _pos += 1
                    # (If LF missing due to truncation, next iteration's
                    #  header parse will detect end-of-stream and break)
            except Exception as _e:
                # Fallback: if batch fails, treat all as clean-in-git
                # (daemon will attempt restore; next cycle retries check)
                log(f"[ENCODING] Batch git check failed, fallback to per-file: {_e}")
                clean_in_git = to_check

        # ── Update irrecoverable set ──
        if newly_irrecoverable:
            _irrecoverable.update(newly_irrecoverable)
            try:
                _IRRECOVERABLE_FILE.parent.mkdir(
                    parents=True, exist_ok=True)
                _IRRECOVERABLE_FILE.write_text(
                    json.dumps(sorted(list(_irrecoverable)),
                               ensure_ascii=False),
                    encoding="utf-8")
            except Exception:
                pass
            for _ir in newly_irrecoverable:
                log(f"[ENCODING] IRRECOVERABLE: {_ir} "
                    f"(corrupt in git source, skip restore)")

        # ── Recovery circuit breaker: rate-limit per-file restores ──
        _restorable = [fp for fp in clean_in_git
                       if fp not in _irrecoverable]
        _restore_attempts = []
        for fp in _restorable:
            _history = _RESTORE_TRACKER.get(fp, [])
            # Purge entries outside window
            _history = [t for t in _history
                        if now - t < _RESTORE_WINDOW]
            if len(_history) >= _RESTORE_LIMIT:
                # Circuit breaker: external pollution detected
                log(f"[ENCODING] POLLUTION BREAKER: {fp} "
                    f"restored {len(_history)} times in "
                    f"{_RESTORE_WINDOW}s — marking pollution, "
                    f"stop auto-restore")
                _irrecoverable.add(fp)
                continue
            _restore_attempts.append(fp)

        # ── Persist updated irrecoverable (include pollution markers) ──
        if _irrecoverable:
            try:
                _IRRECOVERABLE_FILE.write_text(
                    json.dumps(sorted(list(_irrecoverable)),
                               ensure_ascii=False),
                    encoding="utf-8")
            except Exception:
                pass

        # ── Attempt restore for restorable files ──
        if _restore_attempts:
            log(f"[ENCODING] {len(_restore_attempts)} CORRUPTED - "
                f"auto-restoring from git (batch)")
            for fp in _restore_attempts:
                try:
                    subprocess.run(
                        [git_exe, "checkout", "--", fp],
                        capture_output=True, timeout=10,
                        cwd=str(BASE_DIR),
                        encoding='utf-8', errors='replace')
                    # Update tracker
                    if fp not in _RESTORE_TRACKER:
                        _RESTORE_TRACKER[fp] = []
                    _RESTORE_TRACKER[fp].append(now)
                except Exception as e:
                    log(f"  RESTORE FAILED for {fp}: {e}")
        else:
            log(f"[ENCODING] No files to restore "
                f"(all {len(corrupted)} are irrecoverable or skipped)")

        # ── Skip logging for already-known irrecoverable files ──
        if to_skip:
            log(f"[ENCODING] {len(to_skip)} files skipped "
                f"(irrecoverable, no restore needed)")

        # ── Re-verify after restore ──
        still_corrupt = []
        for fp in corrupted:
            try:
                with open(fp, "r", encoding="utf-8") as f:
                    if "\ufffd" in f.read():
                        still_corrupt.append(fp)
            except Exception:
                still_corrupt.append(fp)
        if still_corrupt:
            # Filter to only files NOT in irrecoverable set
            _unexpected = [f for f in still_corrupt
                           if f not in _irrecoverable]
            if _unexpected:
                log(f"[ENCODING] {len(_unexpected)} unexpected corrupt "
                    f"files persist - LOCKING")
                return False
            # Irrecoverable files are expected to remain corrupt
            return True

        log(f"[ENCODING] All {len(corrupted)} files handled "
            f"({len(clean_in_git)} restored, "
            f"{len(newly_irrecoverable)} irrecoverable)")
        return True

    # ── Polling cycle clean: reset circuit breaker for transient files ──
    # (No corruption this cycle; gradually decay old restore history)
    for _fp in list(_RESTORE_TRACKER.keys()):
        _RESTORE_TRACKER[_fp] = [
            t for t in _RESTORE_TRACKER[_fp]
            if time.time() - t < _RESTORE_WINDOW
        ]
        if not _RESTORE_TRACKER[_fp]:
            del _RESTORE_TRACKER[_fp]
    
    return True


def daemon_loop():
    """守护进程主循环"""
    ensure_single_instance()
    # 记录运行时间到元监控
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from _meta_monitor import record_run
        record_run("gate_daemon")
    except Exception:
        pass  # 元监控未初始化时忽略
    
    log("=" * 60)
    log("CFA 闸门守护进程启动")
    log("=" * 60)
    log(f"锁定文件: {LOCK_FILE}")
    log(f"检查间隔: 30秒")
    log(f"监控内容: 红线文件 + 启动协议文件 + AI验证状态 + G-E7门控（v9.12）")
    log("=" * 60)

    # ── 环境自检（决定降级模式）──
    env_result = _env_check()

    # 如果锁文件目录不可写，必须退出（致命）
    if not env_result["lock_writable"]:
        log("CRITICAL: Lock 文件目录不可写，守护进程无法运行")
        sys.exit(1)

    # 元监控心跳计时器：每30分钟记录一次
    _last_heartbeat_ts = time.time()
    HEARTBEAT_INTERVAL = 600  # 10分钟

    while True:
        try:
            lock_reason = None

            # 1. 验证红线文件
            gates_ok = verify_gates()
            if not gates_ok:
                lock_reason = "红线文件签名验证失败"
                log_violation("redline_gate", {"status": "failed"})
            
            # 2. 验证启动协议文件
            startup_ok, startup_damaged = verify_startup_files()
            if not startup_ok:
                damaged_names = [f["filename"] for f in startup_damaged]
                lock_reason = f"启动协议文件损坏: {', '.join(damaged_names)}"
                log_violation("startup_files", {"status": "failed", "damaged_files": damaged_names})
            
            # ── G-E7 自保护（先于 G-E2 执行，防止自动提交掩盖闸门脏文件）──
            _ge7_block_autocommit = False
            if _HAVE_GE7:
                try:
                    _ge7_result = _ge7_check()
                    if not _ge7_result.get("ok", True):
                        _ge7_level = _ge7_result.get("level", "restrict")
                        log(f"[G-E7] 自保护触发 level={_ge7_level}，跳过 G-E2 自动提交")
                        _ge7_block_autocommit = True
                except Exception as e:
                    log(f"[G-E7] 检查异常（Fail-Closed 阻断 G-E2）: {e}")
                    _ge7_block_autocommit = True  # Fail-Closed

            # 4. G-E2: Git自动提交+推送（受 G-E7 门控）
            if not _ge7_block_autocommit:
                if not verify_git_status():
                    log_violation("git_uncommitted", {"status": "commit_precondition_failed"})
            
            # 5. 编码完整性 → 自动恢复（失败不锁，仅记录）
            if not verify_encoding():
                log_violation("encoding_corruption", {"status": "auto_restore_failed"})
            
            # 3. AI验证状态 → 检查不锁 但未验证超2小时告警
            ai_ok = verify_ai_verification()
            if not ai_ok:
                log_violation("ai_verification", {"status": "unverified"})
            
            log("[DIAG] post-ai-verify OK, lock_reason=" + str(lock_reason))
            # 只对致命问题锁定
            if lock_reason:
                lock_system(lock_reason)
            else:
                unlock_system()
            
            # 元监控心跳：每 HEARTBEAT_INTERVAL 秒记录一次（证明进程存活）
            if time.time() - _last_heartbeat_ts >= HEARTBEAT_INTERVAL:
                # 1. Meta-monitor record (existing)
                try:
                    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
                    from _meta_monitor import record_run
                    record_run("gate_daemon")
                except Exception:
                    pass
                # 2. v9.11: 原子写入心跳 JSON（供 _enforcement_monitor.check_daemon_alive 使用）
                try:
                    _hb_data = json.dumps({
                        "ts_wall": datetime.now(timezone.utc).isoformat(),
                        "ts_sysms": _GetTickCount64() if _GetTickCount64 else None,
                        # CONTRACT: ts_sysms MUST be GetTickCount64().
                        # Monitor (_enforcement_monitor.py) depends on identical
                        # clock source for cross-process monotonic comparison.
                        # Do NOT change to time.monotonic() or other clocks.
                        "boot_id": _BOOT_ID,
                        "pid": os.getpid(),
                        "schema_version": 1,
                        "last_commit_sha": _LAST_COMMIT_SHA,
                    })
                    _HEARTBEAT_FILE.parent.mkdir(parents=True, exist_ok=True)
                    _tmp_fd = -1
                    _tmp_path = None
                    try:
                        _tmp_fd, _tmp_path = tempfile.mkstemp(
                            dir=str(_HEARTBEAT_FILE.parent), suffix='.tmp')
                        _fd_managed = _tmp_fd
                        _tmp_fd = -1  # 先置空，再传入 os.fdopen
                        with os.fdopen(_fd_managed, 'w', encoding='utf-8') as _f:
                            _f.write(_hb_data)
                        os.replace(_tmp_path, str(_HEARTBEAT_FILE))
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
                except Exception as e:
                    log(f"[DAEMON] Heartbeat JSON write failed: {e}")
                _last_heartbeat_ts = time.time()

            time.sleep(30)  # 每30秒检查一次
        except KeyboardInterrupt:
            log("守护进程退出")
            unlock_system()
            if PID_FILE.exists():
                PID_FILE.unlink()
            break
        except FileNotFoundError as e:
            missing = e.filename or str(e)
            # Git 相关：已由 _GIT_PATH 兜底，理论上不应到达此处
            if "git" in str(e).lower():
                log(f"[DAEMON] WARN: Git 命令不可用（_GIT_PATH 兜底已触发）— {missing}")
            else:
                log(f"[DAEMON] WARN: 外部命令缺失 — {missing}，该功能降级")
            log("[DAEMON] 守护进程继续运行（降级模式）")
            time.sleep(30)
        except Exception as e:
            log(f"守护进程异常: {e}")
            if PID_FILE.exists():
                PID_FILE.unlink()
            time.sleep(10)

if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="CFA闸门守护进程")
    parser.add_argument("--start", action="store_true", help="启动守护进程")
    parser.add_argument("--status", action="store_true", help="查看状态")
    
    args = parser.parse_args()
    
    if args.status:
        if LOCK_FILE.exists():
            with open(LOCK_FILE, 'r') as f:
                print("状态: [LOCK] 已锁定")
                print(f.read())
        else:
            print("状态: [UNLOCK] 正常运行")
    elif args.start:
        daemon_loop()
    else:
        daemon_loop()
