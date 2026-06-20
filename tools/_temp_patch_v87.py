# -*- coding: utf-8 -*-
"""批量修 v8.7: Q1-01 carry硬限 + Q1-02 time.time_ns + Q2-01 state persistence + Q2-02 E2E hook test"""
import sys
sys.path.insert(0, r'D:\_memory_')
from skills.qwen_api.qwen_audit import send_to_audit

# Read current document
with open(r'D:\_memory_\knowledge_base\analyses\CFA门控体系断裂分析与修复方案-20260615-思雅.md', 'r', encoding='utf-8') as f:
    doc = f.read()

# === Q1-01: F0 _MAX_CARRY_SIZE硬限制 ===
# Add after _MAX_LINE_LENGTH
doc = doc.replace(
    "_MAX_LINE_LENGTH = 65536\n    result = []\n    _offset = 0\n    _carry = b''\n    _carry_start = -1",
    "_MAX_LINE_LENGTH = 65536\n    _MAX_CARRY_SIZE = 131072  # carry 累积硬限，超限丢弃防 OOM（Q1-01 resolved）\n    result = []\n    _offset = 0\n    _carry = b''\n    _carry_start = -1"
)

# Add carry len check in the continue branch
doc = doc.replace(
    "                else:\n                    # 整个块无换行（单行 >128KB，极异常）\n                    if len(_carry) > _MAX_LINE_LENGTH:\n                        # carry 熔断：累积超过 64KB 时丢弃并告警（Q1-01 resolved）\n                        _carry = b''\n                        _carry_start = -1\n                        continue\n                    _carry = raw\n                    _carry_start = _chunk_start",
    "                else:\n                    # 整个块无换行（单行 >128KB，极异常）\n                    if len(_carry) > _MAX_LINE_LENGTH:\n                        _carry = b''; _carry_start = -1; continue  # carry 熔断\n                    if len(raw) > _MAX_CARRY_SIZE:\n                        _carry = b''; _carry_start = -1; continue  # Q1-01: 硬限防护\n                    _carry = raw\n                    _carry_start = _chunk_start"
)

# === Q1-02: time.time_ns() + boot_id 双校验 ===
# Replace monotonic-based check in F1
old_mono = """            # 优先使用 monotonic clock（写入时由 caller 在 metadata 中添加）
            _mono = rec.get("metadata", {}).get("monotonic") if isinstance(rec.get("metadata"), dict) else None
            if _mono is not None:
                _elapsed = time.monotonic() - _mono
                if _elapsed <= 300:  # 5分钟
                    log(f"[AI-VERIFY] Passed (seq={rec.get('seq','?')}, mono_diff={_elapsed:.1f}s)")
                    return True
                else:
                    log(f"[AI-VERIFY] FAILED: monotonic 超时 ({_elapsed:.1f}s)")
                    return False
            # 降级：无 monotonic 字段（旧日志），使用 wall-clock + 2分钟窗口防回拨
            try:
                rec_time = datetime.fromisoformat(rec["datetime"])
                if datetime.now() - rec_time <= timedelta(minutes=2):
                    log(f"[AI-VERIFY] Passed (wall-clock fallback, seq={rec.get('seq','?')})")
                    return True
                else:
                    log(f"[AI-VERIFY] FAILED: wall-clock 超时 ({rec['datetime']})")
                    return False
            except (ValueError, KeyError) as e:
                log(f"[AI-VERIFY] [CRITICAL] 时间解析失败: {e}")
                return False"""

new_time = """            # 双时钟校验（Q1-02 resolved）：优先 time.time_ns()，boot_id 防跨重启
            _meta = rec.get("metadata", {}) if isinstance(rec.get("metadata"), dict) else {}
            _ts_ns = _meta.get("timestamp_ns")  # 写入端记录的 time.time_ns()
            _boot_id = _meta.get("boot_id")      # 写入端记录的系统启动标识
            _current_boot = os.environ.get("CFA_BOOT_ID", "0")  # 注入启动标识
            if _ts_ns is not None and _boot_id == _current_boot:
                _elapsed_ns = time.time_ns() - _ts_ns
                if _elapsed_ns <= 300_000_000_000:  # 5分钟 = 300e9 ns
                    log(f"[AI-VERIFY] Passed (seq={rec.get('seq','?')}, ns_diff={_elapsed_ns/1e9:.1f}s)")
                    return True
                else:
                    log(f"[AI-VERIFY] FAILED: time_ns 超时 ({_elapsed_ns/1e9:.1f}s)")
                    return False
            # 降级：无 timestamp_ns 或 boot_id 不匹配（跨重启），wall-clock + 2分钟
            try:
                rec_time = datetime.fromisoformat(rec["datetime"])
                if datetime.now() - rec_time <= timedelta(minutes=2):
                    log(f"[AI-VERIFY] Passed (wall-clock fallback, seq={rec.get('seq','?')})")
                    return True
                else:
                    log(f"[AI-VERIFY] FAILED: wall-clock 超时 ({rec['datetime']})")
                    return False
            except (ValueError, KeyError) as e:
                log(f"[AI-VERIFY] [CRITICAL] 时间解析失败: {e}")
                return False"""

doc = doc.replace(old_mono, new_time)

# Also update the explanation below the F1 code
doc = doc.replace(
    "- **写入端**: 在 `gate_daemon.py` 的巡检循环中原本的 `write_intent()` 调用处，补充 `\"monotonic\": time.monotonic()` 到 metadata（1 行修改）\n- **读取端**: F1 优先使用 monotonic，降级 wall-clock 缩短窗口至 2 分钟",
    "- **写入端**: 在 `gate_daemon.py` 巡检循环的 `write_intent()` 调用处，补充 `\"timestamp_ns\": time.time_ns(), \"boot_id\": os.environ.get(\"CFA_BOOT_ID\", \"0\")` 到 metadata（2 行修改）\n- **读取端**: F1 优先使用 time.time_ns() + boot_id 双校验，降级 wall-clock 缩短窗口至 2 分钟"

# === Q2-01: State persistence ===
# Add F9 section before 三、聚合审计
state_section = """

### 修复 F9：门控运行时状态持久化与启动恢复（Q2-01 resolved）

**文件**: `_enforcement_monitor.py`  
**改动**: 新增 `save_state()` / `restore_state()` + Git Hook 守护进程存活检查

```python
import json
import os
from pathlib import Path

_STATE_FILE = None  # 由 init_enforcement_state() 初始化

def init_enforcement_state(base_dir):
    global _STATE_FILE
    _STATE_FILE = str(Path(base_dir) / "_cache" / "enforcement_state.json")

def save_state(state_dict):
    \"\"\"持久化关键运行时状态到 JSON（含简单校验和）\"\"\"
    if _STATE_FILE is None:
        return
    try:
        Path(_STATE_FILE).parent.mkdir(parents=True, exist_ok=True)
        _data = json.dumps(state_dict, ensure_ascii=False, sort_keys=True)
        _checksum = str(hash(_data))  # 防简单篡改
        with open(_STATE_FILE + ".tmp", "w", encoding="utf-8") as _f:
            _f.write(json.dumps({"data": state_dict, "checksum": _checksum}, ensure_ascii=False))
        os.replace(_STATE_FILE + ".tmp", _STATE_FILE)
    except Exception:
        pass  # 持久化失败不应导致主流程崩溃

def restore_state():
    \"\"\"启动时恢复状态。状态缺失或损坏时默认 restrict 模式（Fail-Close）\"\"\"
    if _STATE_FILE is None or not os.path.exists(_STATE_FILE):
        return {"level": "restrict", "credit": 0, "pending_approvals": [],
                "reason": "状态文件缺失，默认 restrict（Fail-Close）"}
    try:
        with open(_STATE_FILE, "r", encoding="utf-8") as _f:
            _raw = json.load(_f)
        _data = _raw.get("data", {})
        _checksum = str(hash(json.dumps(_data, ensure_ascii=False, sort_keys=True)))
        if _raw.get("checksum") != _checksum:
            raise ValueError("State file checksum mismatch")
        return _data
    except Exception as e:
        return {"level": "restrict", "credit": 0, "pending_approvals": [],
                "reason": f"状态恢复失败: {e}，默认 restrict"}

# Git Hook 守护进程存活检查（在 pre-commit 脚本中调用）
def check_daemon_alive(pid_file=None):
    \"\"\"检查 gate_daemon 是否存活。离线时拒绝提交。\"\"\"
    if pid_file is None:
        pid_file = os.environ.get("CFA_PID_FILE", "")
    if not pid_file or not os.path.exists(pid_file):
        return False, "gate_daemon 离线（PID 文件不存在）"
    try:
        with open(pid_file, "r") as f:
            pid = int(f.read().strip())
        if sys.platform == "win32":
            # Windows: 用 tasklist 检查进程
            import subprocess
            r = subproc es.run(["tasklist", "/FI", f"PID eq {pid}"], capture_output=True, text=True)
            if str(pid) in r.stdout:
                return True, ""
            return False, f"gate_daemon 离线（PID {pid} 不存在）"
        else:
            os.kill(pid, 0)  # POSIX: 发信号 0 检查存活
            return True, ""
    except (OSError, ValueError):
        return False, "gate_daemon 离线（检查异常）"
```
"""

# Insert after F8 section and before 写入端审计 section
doc = doc.replace(
    "**F8 验证逻辑**：Step2 检测变量名错误（`NameError` → exit code 1）、Step3 检测空日志容错、Step4 关联全部 F7 回归测试（0 ERROR + 0 FAILURE）。\n\n---\n\n### 写入端安全审计",
    "**F8 验证逻辑**：Step2 检测变量名错误（`NameError` → exit code 1）、Step3 检测空日志容错、Step4 关联全部 F7 回归测试（0 ERROR + 0 FAILURE）。\n\n---\n" + state_section + "\n---\n\n### 写入端安全审计"
)

# Fix typo in state_section (subproc esses → subprocess)
doc = doc.replace("subproc es.run", "subprocess.run")

# === Q2-02: F8 E2E test update ===
doc = doc.replace(
    "echo [E2E] All 4 steps passed",
    "REM Step 5: Hook 功能性测试 — 模拟违规提交应被拦截\n\
deps_tools\\python\\python.exe -c \"\n\
import sys, os, tempfile, subprocess\n\
tmp = tempfile.mkdtemp()\n\
os.chdir(tmp)\n\
subprocess.run(['git', 'init'], capture_output=True)\n\
open('test.txt', 'w').write('bad code')\n\
subprocess.run(['git', 'add', '.'], capture_output=True)\n\
r = subprocess.run(['git', 'commit', '-m', 'test'], capture_output=True, text=True)\n\
if r.returncode != 0 and 'G-E7' in r.stderr:\n\
    print('[F8] Hook correctly blocked violation')\n\
    sys.exit(0)\n\
else:\n\
    print(f'[F8] FAILED: hook returned {r.returncode}, stderr: {r.stderr}')\n\
    sys.exit(1)\n\
\" || exit /b 1\n\
echo [E2E] All 5 steps passed\n\
\n\
**F8 v2 新增 Step5**: 创建临时 Git 仓库 → 模拟违规提交 → 验证 Hook 拦截并输出 G-E7 错误。"

# Save
with open(r'D:\_memory_\knowledge_base\analyses\CFA门控体系断裂分析与修复方案-20260615-思雅.md', 'w', encoding='utf-8') as f:
    f.write(doc)

print("v8.7 patch applied successfully")
