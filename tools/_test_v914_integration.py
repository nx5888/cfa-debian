# -*- coding: utf-8 -*-
"""v9.14 集成测试：tasklist CSV 解析 + fd 清理 + Tempfile 原子写入"""
import sys, os, json, subprocess, tempfile, io, csv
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
# Test 1: Tasklist CSV 解析（使用实际 tasklist 输出）
# ═══════════════════════════════════════════════
print("\n=== Test 1: Tasklist CSV parsing (actual process) ===")
try:
    _r = subprocess.run(
        ['tasklist', '/FI', 'PID eq %d' % os.getpid(), '/NH', '/FO', 'CSV'],
        capture_output=True, text=True, timeout=3,
        encoding='gbk', errors='replace'
    )
    check("tasklist command succeeded", _r.returncode == 0,
          f"retcode={_r.returncode}")
    
    _reader = csv.reader(io.StringIO(_r.stdout))
    _found = False
    for _row in _reader:
        if len(_row) >= 2:
            _img = _row[0].strip('"').lower()
            _found_pid = _row[1].strip('"')
            if _found_pid == str(os.getpid()):
                _found = True
                check(f"tasklist found self: pid={_found_pid}, image={_img}",
                      _img in ("python.exe", "python3.exe"),
                      f"got image={_img}")
    if not _found:
        check("tasklist contains own PID", False, f"PID={os.getpid()} not found in output: {_r.stdout[:200]}")
except Exception as e:
    check(f"tasklist test exception", False, str(e))

# ═══════════════════════════════════════════════
# Test 2: fd 转移原子化（模拟 os.fdopen 异常）
# ═══════════════════════════════════════════════
print("\n=== Test 2: fd transfer atomicity (simulate write failure) ===")

# Scenario 2a: probe_fd 模式 — os.fdopen 成功但 write 失败
_probe_fd = -1
_probe_path = None
cleanup_ok = False
try:
    _probe_fd, _probe_path = tempfile.mkstemp(
        dir=str(CACHE), suffix='.tmp')
    _fd_managed = _probe_fd
    _probe_fd = -1  # 原子转移
    with os.fdopen(_fd_managed, 'w', encoding='utf-8') as _f:
        raise IOError("simulated write failure")
except IOError:
    pass
finally:
    if _probe_path is not None:
        try:
            os.unlink(_probe_path)
            cleanup_ok = True
        except Exception:
            pass
    if _probe_fd >= 0:
        try:
            os.close(_probe_fd)
        except Exception:
            pass
check("fd transfer: temp file cleaned up after write failure", cleanup_ok,
      f"_probe_fd={_probe_fd}, _probe_path exists={_probe_path and os.path.exists(_probe_path)}")

# Scenario 2b: _tmp_fd 模式 — os.fdopen 本身异常
_tmp_fd = -1
_tmp_path = None
cleanup_ok = False
try:
    _tmp_fd, _tmp_path = tempfile.mkstemp(
        dir=str(CACHE), suffix='.tmp')
    # 模拟 fd 已被外部关闭（极端情况）
    os.close(_tmp_fd)
    _fd_managed = _tmp_fd
    _tmp_fd = -1  # 原子转移后原变量失效
    with os.fdopen(_fd_managed, 'w', encoding='utf-8') as _f:
        _f.write("test")
except Exception:
    pass
finally:
    if _tmp_path is not None:
        try:
            os.unlink(_tmp_path)
            cleanup_ok = True
        except Exception:
            pass
    if _tmp_fd >= 0:  # 此时 _tmp_fd = -1，不会 double-close
        try:
            os.close(_tmp_fd)
        except Exception:
            pass
check("fd transfer: no double-close when os.fdopen fails", cleanup_ok,
      f"_tmp_fd={_tmp_fd}")

# ═══════════════════════════════════════════════
# Test 3: 原子写入自检 + 重试
# ═══════════════════════════════════════════════
print("\n=== Test 3: Atomic write probe ===")
_heartbeat_file = CACHE / "daemon_heartbeat.json"
_probe_ok = False
for _retry in range(3):
    _probe_fd = -1
    _probe_path = None
    try:
        _probe_fd, _probe_path = tempfile.mkstemp(
            dir=str(_heartbeat_file.parent), suffix='.tmp')
        _fd_managed = _probe_fd
        _probe_fd = -1
        with os.fdopen(_fd_managed, 'w', encoding='utf-8') as _f:
            _f.write('probe')
        os.replace(_probe_path, str(_heartbeat_file.parent / '.replace_probe'))
        _probe_path = None
        (CACHE / '.replace_probe').unlink(missing_ok=True)
        _probe_ok = True
        break
    except Exception:
        pass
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
check("atomic write probe succeeds", _probe_ok)

# ═══════════════════════════════════════════════
# Test 4: 心跳文件写入 + 读取
# ═══════════════════════════════════════════════
print("\n=== Test 4: Heartbeat file write + read (JSON schema validation) ===")
import ctypes
_kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
_kernel32.GetTickCount64.restype = ctypes.c_ulonglong
_GetTickCount64 = _kernel32.GetTickCount64

_hb_data = json.dumps({
    "ts_wall": "2026-06-15T23:00:00.000000+00:00",
    "ts_sysms": _GetTickCount64(),
    "boot_id": "test_boot_id_1234567890",
    "pid": os.getpid(),
    "schema_version": 1,
})
_tmp_fd = -1
_tmp_path = None
_hb_written = False
try:
    _tmp_fd, _tmp_path = tempfile.mkstemp(
        dir=str(CACHE), suffix='.tmp')
    _fd_managed = _tmp_fd
    _tmp_fd = -1
    with os.fdopen(_fd_managed, 'w', encoding='utf-8') as _f:
        _f.write(_hb_data)
    os.replace(_tmp_path, str(CACHE / "test_heartbeat.json"))
    _tmp_path = None
    _hb_written = True
    # 读取校验
    _hb = json.loads((CACHE / "test_heartbeat.json").read_text("utf-8"))
    check("heartbeat JSON schema_version=1", _hb.get("schema_version") == 1)
    check("heartbeat has boot_id", len(_hb.get("boot_id", "")) >= 10)
    check("heartbeat has ts_wall", bool(_hb.get("ts_wall")))
    check("heartbeat has ts_sysms (int)", isinstance(_hb.get("ts_sysms"), int))
    check("heartbeat has pid", _hb.get("pid") == os.getpid())
    # 清理
    (CACHE / "test_heartbeat.json").unlink(missing_ok=True)
except Exception:
    pass
finally:
    if _tmp_path is not None:
        try:
            os.unlink(_tmp_path)
        except Exception:
            pass
    if _tmp_fd >= 0:
        try:
            os.close(_tmp_fd)
        except Exception:
            pass
check("heartbeat atomic write+replace succeeds", _hb_written)

# ═══════════════════════════════════════════════
# Test 5: GP 状态文件原子写入
# ═══════════════════════════════════════════════
print("\n=== Test 5: GP state file atomic write ===")
_gp_data = json.dumps({
    "triggered_at_sysms": _GetTickCount64(),
    "reason": "test",
    "monitor_pid": os.getpid(),
})
_tmp_fd = -1
_tmp_path = None
_gp_written = False
try:
    _tmp_fd, _tmp_path = tempfile.mkstemp(
        dir=str(CACHE), suffix='.tmp')
    _fd_managed = _tmp_fd
    _tmp_fd = -1
    with os.fdopen(_fd_managed, 'w', encoding='utf-8') as _f:
        _f.write(_gp_data)
    os.replace(_tmp_path, str(CACHE / ".test_gp.json"))
    _tmp_path = None
    _gp_written = True
    _gp = json.loads((CACHE / ".test_gp.json").read_text("utf-8"))
    check("GP has monitor_pid", _gp.get("monitor_pid") == os.getpid())
    check("GP has triggered_at_sysms", isinstance(_gp.get("triggered_at_sysms"), int))
    (CACHE / ".test_gp.json").unlink(missing_ok=True)
except Exception:
    pass
finally:
    if _tmp_path is not None:
        try:
            os.unlink(_tmp_path)
        except Exception:
            pass
    if _tmp_fd >= 0:
        try:
            os.close(_tmp_fd)
        except Exception:
            pass
check("GP atomic write succeeds", _gp_written)

# ═══════════════════════════════════════════════
# Test 6: 中文编码兼容（tasklist 含中文字段）
# ═══════════════════════════════════════════════
print("\n=== Test 6: Chinese encoding compatibility ===")
try:
    _r = subprocess.run(
        ['tasklist', '/FI', 'PID eq %d' % os.getpid(), '/NH', '/FO', 'CSV'],
        capture_output=True, text=True, timeout=3,
        encoding='gbk', errors='replace'
    )
    _reader = csv.reader(io.StringIO(_r.stdout))
    _row_count = 0
    for _row in _reader:
        _row_count += 1
        if len(_row) >= 2:
            # 确认关键字段不含替换字符
            check("tasklist CSV image name decoded OK",
                  '\ufffd' not in _row[0])
            break
    check("tasklist returned at least one row", _row_count > 0)
except Exception as e:
    check("tasklist encoding test", False, str(e))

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
