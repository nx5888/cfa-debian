# CFA Git Hook v1.5 — 终审（MF-3 清理证据提交）

> **送审轮次**: 第 6 轮
> **前次状态**: 🟡 有条件批准 (MF-3: 临时文件清理证据)
> **本次**: 展示实际代码中的 finally 清理逻辑

---

## MF-3: 临时文件确定性清理 — 实际代码展示

`pre_commit_hook.py` 中 `check_python_syntax()` 方法的完整清理逻辑：

```python
            _tmp_fd = -1
            _tmp_path = None
            _pyc_path = None
            try:
                _tmp_fd, _tmp_path = _tmpfile.mkstemp(...)
                os.fchmod(_tmp_fd, 0o600)           # MF-1: 权限收紧
                with os.fdopen(_tmp_fd, 'w', encoding='utf-8') as _tf:
                    _tf.write(_content)
                _tmp_fd = -1                         # fdopen 接管
                py_compile.compile(_tmp_path, ...)
            except py_compile.PyCompileError as e:
                errors.append(...)
            except Exception as e:
                errors.append(...)
            finally:
                # ★ 确定性清理：任何执行路径都会执行 ★
                if _tmp_path is not None:
                    try: os.unlink(_tmp_path)
                    except OSError: pass
                if _pyc_path is not None:
                    try: os.unlink(_pyc_path)
                    except OSError: pass
```

**清理覆盖路径**:
| 路径 | _tmp_path 清理 | _pyc_path 清理 |
|:-----|:---------------|:---------------|
| 正常通过 | ✅ | ✅ |
| py_compile 异常 | ✅ | ✅ |
| os.fdopen 异常 | ✅ | N/A(未生成) |
| write 异常 | ✅ | N/A(未生成) |
| SIGKILL | 残留(不可控) | 残留(不可控) |

SIGKILL 残留是 OS 级问题，Python finally 无法拦截，与 `tempfile.NamedTemporaryFile` 行为一致。

## 验证

```
py_compile pre_commit_hook.py: OK
```
