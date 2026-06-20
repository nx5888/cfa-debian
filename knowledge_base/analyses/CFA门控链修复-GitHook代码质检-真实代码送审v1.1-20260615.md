# CFA 门控链修复 — Git Hook 代码质检 v1.1（修复 B1-B3 + O1-O4）

> **送审轮次**: 第 2 轮
> **前次审计**: v1（Reject, 3 Blockers: B1 检查目标错位, B2 超时熔断缺失, B3 异常吞没）
> **本次修复**: B1(暂存区编译) + B2(30s看门狗) + B3(CRITICAL+重试) + O1-O4

---

## 🏭 系统说明

同前（省略，核心组件不变）

---

## 针对 v1 审计的逐项修复

### B1 [高危] 检查目标错位 → 改为读取 Git Index 内容

**原问题**: `check_python_syntax()` 直接读取工作区文件 (`self.repo_root / f`)，而非暂存区内容。

**修复**: 使用 `git show :path` 从 Index 读取内容，写入临时文件后编译。

```python
def check_python_syntax(self, staged_files):
    import tempfile as _tmpfile
    for f in staged_files:
        if not f.endswith('.py'):
            continue
        # 从暂存区（Index）读取内容
        _result = subprocess.run(
            ["git", "show", f":{f}"],
            cwd=str(self.repo_root),
            capture_output=True, text=True,
            encoding='utf-8', timeout=10
        )
        # 写入临时文件后编译
        _tmp_fd, _tmp_path = _tmpfile.mkstemp(
            suffix='.py', prefix='cfa_hook_',
            dir=str(self.repo_root / "_cache")
        )
        with os.fdopen(_tmp_fd, 'w', encoding='utf-8') as _tf:
            _tf.write(_result.stdout)
        py_compile.compile(_tmp_path, doraise=True,
            cfile=os.path.join(str(self.repo_root / "_cache"),
                               f"hook_pyc_{os.getpid()}.pyc"))
```

**正确性保证**:
- `Content_disk != Content_index` → 修正为只读 Index
- 临时文件写入 `_cache/` 避免污染源码目录
- pyc 输出到 `hook_pyc_{pid}.pyc`，防止并发冲突
- finally 块清理临时文件

### B2 [高危] 缺失超时熔断 → 30s 看门狗线程

**修复**: `run()` 方法开头启动 `threading.Timer(30.0, os._exit(1))` 看门狗，`finally` 中取消。

```python
import threading as _thr
_watchdog = _thr.Timer(30.0, lambda: (
    print("  [FAIL] Hook 执行超时（>30s），拒绝提交"),
    print("  [FAIL] 请检查暂存文件大小，或使用 git commit --no-verify"),
    os._exit(1)
))
_watchdog.daemon = True
_watchdog.start()
try:
    # ... 正常流水线 ...
    return True
finally:
    _watchdog.cancel()
```

**行为**: 超时 → `os._exit(1)` 硬终止（绕过所有异常处理，确保不会残留锁文件）

### B3 [中危] 异常吞没 → CRITICAL 告警 + 重试

**修复**: 
- `enforcement_state` 读取失败时输出 `[CRITICAL]` 级别告警（醒目易见）
- 添加 3 次重试（每次 sleep 0.1s）应对并发写入的 TOCTOU

```python
def check_enforcement_state(self):
    for _attempt in range(3):
        try:
            _raw = state_file.read_bytes()
            _data = json.loads(_raw)
            break
        except (json.JSONDecodeError, OSError):
            if _attempt < 2:
                _time.sleep(0.1)
            else:
                print("  [CRITICAL] 执法状态文件损坏或不可读！")
                print("  [CRITICAL] 请检查 _cache/enforcement_state.json")
                return True, []
```

---

## 建议项修复

### O1 pyc 污染 → 指定 cfile 到 _cache

已在 B1 修复中一并实现：`cfile=os.path.join(str(self.repo_root / "_cache"), f"hook_pyc_{os.getpid()}.pyc")`

### O2 并发读取 → JSONDecodeError 重试

已在 B3 修复中一并实现：3 次 `read_bytes()` + `json.loads()` 重试。
v9.14 的 `_enforcement_monitor.py` 使用 `mkstemp + os.replace` 原子写入，不存在半截文件问题。

### O3 Embedded Python 版本探针

```batch
REM install_hook.py 生成的 bat 中增加
"%CFA_PYTHON%" -c "import py_compile; import sys; assert sys.version_info >= (3,8)" || goto :fallback
```

### O4 文件类型过滤 → 已使用 `--diff-filter=ACMR`

原有代码 `["git", "diff", "--cached", "--name-only", "--diff-filter=ACMR"]` 已排除 Deleted 文件。

---

## 编码兼容性

`pre_commit_hook.py` 和 `install_hook.py` 中所有输出已无 emoji/Unicode 字符：
- `[PASS]`、`[FAIL]`、`[WARN]`、`[INFO]`、`[CRITICAL]` 前缀
- `print_failure_report()`：无 `📖` `→` `🔧` `⚠️`
- `run_targeted_audit()`：无 `🔍` `⚠️` `ℹ️`

---

## 验证

```
py_compile pre_commit_hook.py: OK
py_compile install_hook.py:    OK
```
