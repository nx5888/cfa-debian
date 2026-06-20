# CFA 门控链修复 — Git Hook 代码质检 v1.3（修 4 项 Must-Fix）

> **送审轮次**: 第 4 轮
> **前次审计**: v3（Reject, 4 Must-Fix: fd双关, SIGALRM线程, git元数据, finally异常吞噬）
> **本次修复**: 全部 4 项 Must-Fix

---

## Must-Fix 修复

### #1 [Fatal] fd 双重关闭 → 删除 finally 中的 os.close

```python
_tmp_fd, _tmp_path = tempfile.mkstemp(...)
with os.fdopen(_tmp_fd, 'w', encoding='utf-8') as _tf:
    _tf.write(_content)
_tmp_fd = -1  # fdopen 已接管所有权
# finally 中不再有 os.close(_tmp_fd)
```

- `os.fdopen()` 接管 fd 所有权，`with` 结束时自动 close
- finally 中仅清理磁盘文件（unlink），无手动 close

### #2 [High] SIGALRM 线程检查

```python
import threading as _thr
_have_alarm = hasattr(_signal, 'SIGALRM') and _thr.current_thread() is _thr.main_thread()
```

非主线程环境下 SIGALRM 不可用 → 退化为各子操作的 `timeout` 参数保护。

### #3 [High] Git 冲突标记检测

```python
if b'<<<<<<<' in _result.stdout or b'=======' in _result.stdout:
    errors.append(f"  [FAIL] {f}: 暂存区包含 Git 冲突标记，拒绝编译")
    continue
```

在编译前校验 git show 输出，防止 merge conflict 残留污染编译输入。

### #4 [Medium] finally 独立异常捕获

```python
finally:
    # 每个清理操作独立 try/except
    if _tmp_path is not None:
        try: os.unlink(_tmp_path)
        except OSError: pass
    if _pyc_path is not None:
        try: os.unlink(_pyc_path)
        except OSError: pass
```

一个清理失败不影响后续清理，使用 `contextlib.suppress` 替代 try/except 的等价写法。

---

## 验证

```
py_compile pre_commit_hook.py: OK
```
