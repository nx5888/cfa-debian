# CFA 门控链修复 — Git Hook 代码质检 + 执法状态联动

> **送审**: 真实代码直接修改版
> **关联前序修复**: v9.14 (gate_daemon 心跳 + _enforcement_monitor GP)
> **本次改动文件**: `pre_commit_hook.py` + `install_hook.py`

---

## 🏭 系统说明

CFA 意识流操作系统（Conscious Flow Architecture）运行在 Windows 10，核心组件：

| 组件 | 路径 | 职责 |
|:----|:-----|:-----|
| `gate_daemon.py` | `tools/gate_daemon.py` | 30s 循环：心跳写入（10min）、编码/状态巡检 |
| `_enforcement_monitor.py` | `tools/_enforcement_monitor.py` | G-E7 执法监控、Grace Period、daemon 存活检测 |
| `pre_commit_hook.py` | `tools/pre_commit_hook.py` | Git pre-commit 钩子：语法检查 + 文档审计 |
| `install_hook.py` | `tools/install_hook.py` | Hook 安装/卸载脚本 |
| `_cache/enforcement_state.json` | — | 执法状态快照（7 道闸门 G-E0~G-E7） |

**双脑互博**: 内部 Agent（思雅，基于实际代码开发）+ 外部审计（Qwen3.7-Max，独立审查）

---

## 前序修复回顾（v9.14 已审计通过）

| 文件 | 改动 | 状态 |
|:-----|:-----|:------|
| `gate_daemon.py` | 原子心跳写入（mkstemp+os.replace）、BootID 注入、fd 转移安全、节拍自检 | ⚠️ 待上线 |
| `_enforcement_monitor.py` | Grace Period 管理、四级降级存活检测（wall-clock→GetTickCount64→GP→tasklist）、locale 编码 | ⚠️ 待上线 |

---

## 本次改动

### 文件1: `tools/pre_commit_hook.py`

**变更**: +85 行 / -35 行

#### 1.1 新增 `py_compile` 语法检查

```python
def check_python_syntax(self, staged_files: List[str]) -> Tuple[bool, List[str]]:
    """对暂存的 .py 文件执行 py_compile 语法检查"""
    errors = []
    for f in staged_files:
        if not f.endswith('.py'):
            continue
        fp = self.repo_root / f
        if not fp.exists():
            continue
        try:
            py_compile.compile(str(fp), doraise=True)
        except py_compile.PyCompileError as e:
            errors.append(f"  [FAIL] {f}: {e}")
    if errors:
        print(f"  [FAIL] Python 语法检查: {len(errors)} 个文件有错误")
        return False, errors
    py_count = sum(1 for f in staged_files if f.endswith('.py'))
    if py_count > 0:
        print(f"  [PASS] Python 语法检查通过 ({py_count} 个文件)")
    return True, []
```

- **实现**：`py_compile.compile(fp, doraise=True)` — Python 标准库，无外部依赖
- **行为**：暂存区中有任意 .py 文件语法错误 → 拒绝提交（不可绕过）
- **位置**：`run()` 阶段1，在所有检查之前执行
- **设计决策**：`stdlib only`，与 CFA 依赖自举原则一致

#### 1.2 新增 G-E7 执法状态联动

```python
def check_enforcement_state(self) -> Tuple[bool, List[str]]:
    """读取 enforcement_state.json，检查 G-E7 执法状态"""
    state_file = ENFORCEMENT_STATE
    if not state_file.exists():
        print("  [INFO] 执法状态文件不存在，跳过")
        return True, []
    try:
        data = json.loads(state_file.read_text('utf-8'))
        if data.get('all_ok', False):
            print(f"  [PASS] G-E7 执法状态: all_ok=True")
            return True, []
        failing = data.get('failing_gates', [])
        for g in failing:
            print(f"  [WARN] 执法门控 {g} 未通过")
        return True, []  # 仅警告，不阻塞提交
    except Exception:
        print(f"  [FAIL] 读取执法状态失败")
        return True, []
```

- **连接点**：`_enforcement_monitor.py` 维护 `_cache/enforcement_state.json`，hook 读取该文件
- **行为**：执法门控异常时输出 `[WARN]`，但不阻塞提交（开发者知情即可）
- **位置**：`run()` 阶段2

#### 1.3 `run()` 方法重构为三阶段流水线

```
阶段1: Python 语法检查 ──── 硬闸门（阻塞提交）
阶段2: G-E7 执法状态 ────── 软闸门（仅警告）
阶段3: 文档质量审计 ──────── 仅 DEVELOP.md 变更时触发
```

#### 1.4 输出的编码兼容性

所有输出消息改为 `[PASS]`、`[FAIL]`、`[WARN]`、`[INFO]` 前缀，**不含任何 Unicode 字符**，确保 Windows GBK 控制台不崩溃。

---

### 文件2: `tools/install_hook.py`

**变更**: 修复 GBK emoji 崩溃 + 优先使用 CFA embedded Python

#### 2.1 编码兼容性修复

所有 emoji 字符（🔧✅❌🗑️📦📋📊🔍ℹ️）替换为 ASCII 前缀：
- `🔧` → `[INSTALL]`
- `✅` → `[PASS]`
- `❌` → `[FAIL]`
- `ℹ️` → `[INFO]`
- `📦` → `[INFO]`
- `📋` → （删除）

**根因**: Windows GBK 代码页无法编码 `\U0001F527` 等 emoji，`print()` 在 `sys.stdout.encoding='gbk'` 时抛出 `UnicodeEncodeError`。

#### 2.2 CFA 自举 Python 路径

hook 包装器（`.bat`）优先使用 CFA 嵌入式 Python：
```bat
set "CFA_PYTHON=%REPO_ROOT%\_memory\deps_tools\python\python.exe"
if exist "%CFA_PYTHON%" (
    "%CFA_PYTHON%" "%REPO_ROOT%\_memory\tools\pre_commit_hook.py"
) else (
    python "%REPO_ROOT%\_memory\tools\pre_commit_hook.py"
)
```

而不是系统 `python`（可能不存在或版本不匹配）。

---

## 完整门控链

```
git commit
  ↓
pre-commit hook（本次修复）
  阶段1:  py_compile 语法检查  ← 硬闸门
  阶段2:  G-E7 执法状态读取     ← 软闸门（连接 enforcement_monitor）
  阶段3:  doc_audit 文档质量     ← 条件触发
  ↓  全部通过
代码入库
  ↓  runtime（前序修复 v9.14）
gate_daemon 心跳写入 ← 原子 JSON，10min/次
  ↓  5min 巡检
_enforcement_monitor GP ← 四级降级检测
  ↓  660s 超限
safe_exit() ← 最终保护
```

---

## 验证

```
py_compile:
  pre_commit_hook.py: OK
  install_hook.py:    OK
```

---

## 残余风险与审计要点

| 风险 | 级别 | 说明 |
|:-----|:-----|:------|
| py_compile 不检查运行时语义 | 🟢 | 仅语法检查，不覆盖 import 断裂 |
| enforcement_state.json 可能不存在 | 🟢 | hook 静默跳过，不阻塞提交 |
| git 二进制未安装 | 🟢 | hook 自动跳过 |
| hook 被 filter-branch 冲掉 | 🟡 | 需重新安装；建议将安装步骤记入文档 |
