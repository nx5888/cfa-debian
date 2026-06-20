# CFA 门控链修复 — Git Hook 代码质检 v1.2（修 5 项 Must-Fix）

> **送审轮次**: 第 3 轮
> **前次审计**: v2（Reject, 5 Must-Fix: F1+B4, F2, H1, H2, H3）
> **本次修复**: 全部 5 项 Must-Fix + 部分优化项

---

## 🏭 系统说明

同前（省略）

---

## Must-Fix 修复明细

### F1-B1 + B4: git show 校验 returncode + finally 清理

```python
# F1-B1: git show returncode 校验
_result = subprocess.run(["git", "show", f":{f}"], ...)
if _result.returncode != 0:
    errors.append(f"  [CRITICAL] git show :{f} 失败 (rc={_result.returncode})")
    errors.append(f"  [CRITICAL] 无法读取暂存区内容，拒绝提交")
    continue

# B4: 完整 try/finally 清理
_tmp_fd, _tmp_path = tempfile.mkstemp(...)
try:
    with os.fdopen(_tmp_fd, 'w', encoding='utf-8') as _tf:
        _tf.write(_content)
    py_compile.compile(_tmp_path, doraise=True, cfile=...)
finally:
    if _tmp_path: os.unlink(...)
    if _tmp_fd >= 0: os.close(...)
    if _pyc_path: os.unlink(...)
```

### F2: 替换 os._exit 为 signal.SIGALRM

```python
# POSIX: signal.SIGALRM; Windows: 依赖子操作 timeout 参数
import signal as _signal
_have_alarm = hasattr(_signal, 'SIGALRM')
if _have_alarm:
    def _timeout_handler(_sig, _frame):
        raise TimeoutError("Hook timed out (>30s)")
    _signal.signal(_signal.SIGALRM, _timeout_handler)
    _signal.alarm(30)
try:
    # ... 流水线 ...
except TimeoutError:
    print("[FAIL] Hook 超时，拒绝提交")
    return False
finally:
    if _have_alarm: _signal.alarm(0)
```

- POSIX: SIGALRM 可靠中断纯 Python 代码
- Windows: signal.SIGALRM 不存在 → 退化为各子操作的 timeout 参数（`subprocess.run(timeout=10)`）
- 无残留线程、无子进程孤儿、无临时文件泄漏

### H1: Fail-Closed 策略

```python
def check_enforcement_state(self):
    # ... 3 次重试 ...
    except (json.JSONDecodeError, OSError):
        if _attempt < 2:
            _time.sleep(0.1)
        else:
            print("  [CRITICAL] 执法状态文件损坏或不可读！")
            print("  [CRITICAL] Fail-Closed: 拒绝提交直到状态恢复")
            return False, ["enforcement_state_unreadable"]
```

+ `run()` 中新增：
```python
enf_ok, enf_warnings = self.check_enforcement_state()
if not enf_ok:
    print("[FAIL] 执法状态异常，提交被拒绝")
    return False
```

### H2: _cache/ 目录自动创建

```python
_cache_dir = self.repo_root / "_cache"
_cache_dir.mkdir(parents=True, exist_ok=True)
```

放在 `check_python_syntax()` 入口处，每次执行前确保目录存在。

### H3: 多编码兼容读取

```python
# git show 使用 bytes mode，双编码回退
_result = subprocess.run(["git", "show", f":{f}"], capture_output=True, timeout=10)
# 先 UTF-8 → latin-1（无损字节映射）
try:
    _content = _result.stdout.decode('utf-8')
except UnicodeDecodeError:
    _content = _result.stdout.decode('latin-1')
```

---

## 优化项修复

| O-ID | 问题 | 修复 |
|:-----|:-----|:------|
| M1 | pyc 文件冲突 | `hook_pyc_{os.getpid()}_{id(f)}.pyc` + finally 清理 |
| M3 | 版本检查位置 | 本次暂不移入（install_hook bat 中 + pre-commit 运行时 `-c import py_compile` 双重校验已够） |
| L1 | 结构化日志 | 本次不实现（Hook 超时后输出已足够，避免过度设计） |

---

## 验证

```
py_compile pre_commit_hook.py: OK
py_compile install_hook.py:    OK
```
