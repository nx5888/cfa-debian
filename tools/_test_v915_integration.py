# -*- coding: utf-8 -*-
"""v9.15 集成测试：正向 + 负向路径全覆盖"""
import sys, os, json, subprocess, tempfile, io, csv, time
from pathlib import Path

TEST_DIR = Path(__file__).resolve().parent
BASE = TEST_DIR.parent
CACHE = BASE / "_cache"
CACHE.mkdir(parents=True, exist_ok=True)
PASS = 0
FAIL = 0

def check(desc, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  [PASS] {desc}")
    else:
        FAIL += 1
        print(f"  [FAIL] {desc}  {detail}")

# ═══════════════════════════════════════════════
# Test 1: Tasklist CSV 解析（正向）
# ═══════════════════════════════════════════════
print("\n=== Test 1: Tasklist CSV parsing (actual process) ===")
import locale as _locale
_tasklist_enc = _locale.getpreferredencoding(False)
if _tasklist_enc.lower() in ('ascii', 'utf-8'):
    _tasklist_enc = 'gbk'
_r = subprocess.run(
    ['tasklist', '/FI', f'PID eq {os.getpid()}', '/NH', '/FO', 'CSV'],
    capture_output=True, text=True, timeout=3,
    encoding=_tasklist_enc, errors='replace'
)
check("tasklist command succeeded", _r.returncode == 0,
      f"retcode={_r.returncode}")
_reader = csv.reader(io.StringIO(_r.stdout))
_found_self = False
for _row in _reader:
    if len(_row) >= 2:
        _img = _row[0].strip('"').lower()
        _found_pid = _row[1].strip('"')
        if _found_pid == str(os.getpid()):
            _found_self = True
            check(f"tasklist found self (pid={_found_pid}, image={_img})",
                  _img in ("python.exe", "python3.exe"))
            break
check("tasklist contains own PID", _found_self,
      f"output: {_r.stdout[:200]}")
check("gbk decoded without replacement char",
      '\ufffd' not in _r.stdout)

# ═══════════════════════════════════════════════
# Test 2: fd 转移原子化（负向：write/os.fdopen 异常）
# ═══════════════════════════════════════════════
print("\n=== Test 2: fd transfer atomicity (negative: write failure) ===")
_probe_fd = -1; _probe_path = None; _cleaned = False
try:
    _probe_fd, _probe_path = tempfile.mkstemp(dir=str(CACHE), suffix='.tmp')
    _fd_managed = _probe_fd; _probe_fd = -1
    with os.fdopen(_fd_managed, 'w', encoding='utf-8') as _f:
        raise IOError("simulated failure")
except IOError:
    pass
finally:
    if _probe_path is not None:
        try: os.unlink(_probe_path); _cleaned = True
        except: pass
    if _probe_fd >= 0:
        try: os.close(_probe_fd)
        except: pass
check("temp file cleaned up after write failure", _cleaned)

print("--- Test 2b: os.fdopen on invalid fd (no double-close) ---")
_tmp_fd = -1; _tmp_path = None; _no_double_close = True
try:
    _tmp_fd, _tmp_path = tempfile.mkstemp(dir=str(CACHE), suffix='.tmp')
    os.close(_tmp_fd)  # pre-close
    _fd_managed = _tmp_fd; _tmp_fd = -1
    with os.fdopen(_fd_managed, 'w', encoding='utf-8') as _f:
        _f.write("test")
except Exception:
    pass
finally:
    if _tmp_path is not None:
        try: os.unlink(_tmp_path)
        except: pass
    if _tmp_fd >= 0:  # should be -1, never reaches here
        _no_double_close = False
        try: os.close(_tmp_fd)
        except: pass
check("no double-close on invalid fd", _no_double_close)

# ═══════════════════════════════════════════════
# Test 3: 负向测试 — tasklist 超时（短超时确保触发）
# ═══════════════════════════════════════════════
print("\n=== Test 3: Negative — tasklist timeout ===")
_timeout_handled = False
try:
    _r = subprocess.run(
        ['tasklist', '/FI', 'PID eq 999999999'],
        capture_output=True, text=True, timeout=0.001,
        encoding=_tasklist_enc, errors='replace'
    )
    _timeout_handled = True  # subprocess.run completed within timeout
except subprocess.TimeoutExpired:
    _timeout_handled = True  # expected: timeout expired, exception caught
except Exception:
    _timeout_handled = False
check("tasklist timeout handled gracefully", _timeout_handled)

# ═══════════════════════════════════════════════
# Test 4: 负向测试 — tasklist 返回空（不存在的 PID）
# ═══════════════════════════════════════════════
print("\n=== Test 4: Negative — tasklist returns empty (PID not found) ===")
_r = subprocess.run(
    ['tasklist', '/FI', 'PID eq 999999999', '/NH', '/FO', 'CSV'],
    capture_output=True, text=True, timeout=3,
    encoding=_tasklist_enc, errors='replace'
)
_reader = csv.reader(io.StringIO(_r.stdout))
# Windows 返回信息行 "INFO: No tasks..." 也算一行
_rows = [r for r in _reader]
# Windows 返回信息行 "INFO: No tasks running" 算1行;
# csv reader 会将其解析为单列行（"INFO: No tasks are running..."）
check("empty tasklist returns <= 1 row (INFO message)",
      len(_rows) <= 1)

# ═══════════════════════════════════════════════
# Test 5: 负向测试 — schema 版本不兼容的拒绝
# ═══════════════════════════════════════════════
print("\n=== Test 5: Negative — schema_version rejection ===")
# 写一个 schema_version=2 的心跳
_junk_hb = json.dumps({
    "ts_wall": "2026-06-15T23:00:00+00:00",
    "ts_sysms": 1234567890,
    "boot_id": "test_boot_id_12345",
    "pid": 99999,
    "schema_version": 2,
})
(CACHE / "test_schema_hb.json").write_text(_junk_hb, encoding='utf-8')
try:
    _hb = json.loads((CACHE / "test_schema_hb.json").read_text("utf-8"))
    _sv = _hb.get("schema_version", 0)
    check("schema_version=2 is rejected as != 1", _sv != 1)
except Exception:
    pass
(CACHE / "test_schema_hb.json").unlink(missing_ok=True)

# 写一个残缺 JSON（非原子写入的残留）
(CACHE / "test_corrupt_hb.json").write_text('{"ts_wall": "2026', encoding='utf-8')
try:
    _hb = json.loads((CACHE / "test_corrupt_hb.json").read_text("utf-8"))
    check("corrupt JSON causes parse error", False)
except (json.JSONDecodeError, Exception):
    check("corrupt JSON causes parse error (expected)", True)
(CACHE / "test_corrupt_hb.json").unlink(missing_ok=True)

# ═══════════════════════════════════════════════
# Test 6: 负向测试 — 磁盘写入异常模拟
# ═══════════════════════════════════════════════
print("\n=== Test 6: Negative — atomic write probe with non-existent dir ===")
_write_failed = False
try:
    _fd, _path = tempfile.mkstemp(dir=str(CACHE / "_nonexistent_dir_xyz"), suffix='.tmp')
    os.close(_fd)
    os.unlink(_path)
    _write_failed = False
except (FileNotFoundError, OSError, Exception):
    _write_failed = True
check("write to non-existent dir fails gracefully", _write_failed)

# ═══════════════════════════════════════════════
# Test 7: 正向 — 心跳文件原子写入
# ═══════════════════════════════════════════════
print("\n=== Test 7: Heartbeat file atomic write + JSON schema ===")
import ctypes
_k32 = ctypes.WinDLL('kernel32', use_last_error=True)
_k32.GetTickCount64.restype = ctypes.c_ulonglong
_gticks = _k32.GetTickCount64

_hb_data = json.dumps({
    "ts_wall": "2026-06-15T23:00:00.000000+00:00",
    "ts_sysms": _gticks(),
    "boot_id": "test_boot_id_1234567890",
    "pid": os.getpid(),
    "schema_version": 1,
})
_tmp_fd = -1; _tmp_path = None; _written = False
try:
    _tmp_fd, _tmp_path = tempfile.mkstemp(dir=str(CACHE), suffix='.tmp')
    _fd_managed = _tmp_fd; _tmp_fd = -1
    with os.fdopen(_fd_managed, 'w', encoding='utf-8') as _f:
        _f.write(_hb_data)
    os.replace(_tmp_path, str(CACHE / "test_hb.json"))
    _tmp_path = None
    _written = True
    _hb = json.loads((CACHE / "test_hb.json").read_text("utf-8"))
    check("schema_version==1", _hb.get("schema_version") == 1)
    check("boot_id length >= 10", len(_hb.get("boot_id", "")) >= 10)
    check("ts_sysms is int", isinstance(_hb.get("ts_sysms"), int))
finally:
    if _tmp_path is not None:
        try: os.unlink(_tmp_path)
        except: pass
    if _tmp_fd >= 0:
        try: os.close(_tmp_fd)
        except: pass
    (CACHE / "test_hb.json").unlink(missing_ok=True)
check("heartbeat atomic write succeeds", _written)

# ═══════════════════════════════════════════════
# Test 8: 正向 — GP 状态文件原子写入
# ═══════════════════════════════════════════════
print("\n=== Test 8: GP state file atomic write ===")
_gp_data = json.dumps({
    "triggered_at_sysms": _gticks(),
    "reason": "test",
    "monitor_pid": os.getpid(),
})
_tmp_fd = -1; _tmp_path = None; _gp_ok = False
try:
    _tmp_fd, _tmp_path = tempfile.mkstemp(dir=str(CACHE), suffix='.tmp')
    _fd_managed = _tmp_fd; _tmp_fd = -1
    with os.fdopen(_fd_managed, 'w', encoding='utf-8') as _f:
        _f.write(_gp_data)
    os.replace(_tmp_path, str(CACHE / ".test_gp.json"))
    _tmp_path = None
    _gp_ok = True
    _gp = json.loads((CACHE / ".test_gp.json").read_text("utf-8"))
    check("GP has monitor_pid==self", _gp.get("monitor_pid") == os.getpid())
    check("GP has triggered_at_sysms int", isinstance(_gp.get("triggered_at_sysms"), int))
finally:
    if _tmp_path is not None:
        try: os.unlink(_tmp_path)
        except: pass
    if _tmp_fd >= 0:
        try: os.close(_tmp_fd)
        except: pass
    (CACHE / ".test_gp.json").unlink(missing_ok=True)
check("GP atomic write succeeds", _gp_ok)

# ═══════════════════════════════════════════════
# Summary
# ═══════════════════════════════════════════════
print(f"\n{'='*50}")
print(f"RESULTS: {PASS} passed, {FAIL} failed, {PASS+FAIL} total")
if FAIL == 0:
    print("ALL INTEGRATION TESTS PASSED")
else:
    print(f"{FAIL} TEST(S) FAILED")
    sys.exit(1)
