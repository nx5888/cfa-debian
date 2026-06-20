# CFA Git Hook v1.4 — 终审（2 项 Must-Fix 修复 + 代码证据）

> **送审轮次**: 第 5 轮
> **前次状态**: 🟡 有条件批准 (2 Must-Fix)
> **本次修复**: Must-Fix 1 (fchmod 0o600) + Must-Fix 2 (timeout 代码证据)

---

## Must-Fix #1: 临时文件权限

```python
_tmp_fd, _tmp_path = tempfile.mkstemp(...)
os.fchmod(_tmp_fd, 0o600)  # 显式收紧权限
```

## Must-Fix #2: 所有 subprocess.run 均有 timeout 参数

```
line 91:  git diff --cached       timeout=10
line 125: git show :path           timeout=10     ← 审计点
line 276: doc_audit.py             timeout=60
line 335: git log                  timeout=5
```

`timeout=10` 在 `check_python_syntax` 中已存在，前次送审文档未完整展示。

## 验证

```
py_compile pre_commit_hook.py: OK
```
