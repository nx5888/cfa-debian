# 千问三问审计报告：CFA 门控链修复 v1.1

> **审计对象**: CFA Git Hook 代码质检 v1.1
> **审计时间**: 2026-06-15 23:59 CST
> **审计结论**: 🚫 **拒绝 (REJECT)** — 存在 2 个致命缺陷 + 1 个高危缺陷，需修复后重新送审

---

## Q1 方案审查（找新工程风险）

### 🔴 [致命] F1-B1: `git show` 失败时静默编译空文件/脏数据

**问题描述**:
B1 修复中，`subprocess.run(["git", "show", f":{f}"])` 的返回值 `_result` **未检查 `returncode`**。
当文件处于以下状态时，`git show :path` 会返回非零退出码且 stdout 为空或包含错误信息：
- 文件在 Index 中被标记为删除（`--diff-filter=ACMR` 理论上排除了 D，但 rename/copy 的边界情况下仍可能触发）
- Index 损坏或并发 rebase/merge 导致 Index 条目不一致
- 路径包含特殊字符导致 git 解析失败

**后果**: `_result.stdout` 为空字符串或错误文本 → 写入临时文件 → `py_compile.compile()` 对空文件返回成功（空文件是合法 Python）→ **语法检查被绕过**。若 stdout 为错误信息，则编译报错但可能被误判为"代码语法错误"而非"Hook 自身故障"。

**严重度**: 🔴 致命
**修复建议**:
```python
_result = subprocess.run(...)
if _result.returncode != 0:
    print(f"  [CRITICAL] git show :{f} failed (rc={_result.returncode})")
    print(f"  [CRITICAL] stderr: {_result.stderr.strip()}")
    print(f"  [CRITICAL] Hook 无法读取暂存区内容，拒绝提交以确保安全")
    return False  # 或直接 raise
# 仅当 returncode == 0 时才继续编译
```

---

### 🔴 [致命] F2-B2: `os._exit(1)` 看门狗在 Windows 上行为不确定 + 资源泄漏

**问题描述**:
1. **平台兼容性**: 送审方案 O3 明确包含 `.bat` 安装脚本，说明需支持 Windows。`os._exit()` 在 Windows 上的语义与 POSIX 不同，且不保证触发 `atexit` 清理。更重要的是，`threading.Timer` 回调在 Windows 上若主线程已阻塞于子进程调用，Timer 线程本身可能被 GIL 或 OS 调度延迟，**30s 熔断不可靠**。
2. **临时文件泄漏**: `os._exit(1)` 硬终止进程，B1 中创建的 `_tmp_fd` / `_tmp_path` **永远不会被清理**。反复超时将耗尽 `_cache/` 目录 inode 或磁盘空间。
3. **子进程孤儿**: 若超时发生在 `py_compile` 内部（CPython 层面），`os._exit` 不会终止可能已 spawn 的子进程。

**严重度**: 🔴 致命
**修复建议**:
- 放弃 `threading.Timer` + `os._exit` 方案
- 改用 `subprocess.run(timeout=30)` 包裹**整个检查逻辑**（将单文件检查封装为独立函数，外层统一超时）
- 或使用 `signal.alarm(30)`（仅 POSIX）+ Windows 下退化为 `subprocess.run(timeout=...)` 双路径
- 临时文件清理必须放在 `finally` 中，且 `finally` 必须在超时机制**之前**注册

---

### 🟠 [高危] H1-B3: 重试 3 次后返回 `True` = 安全机制失效

**问题描述**:
B3 修复中，当 `enforcement_state.json` 连续 3 次读取失败时：
```python
return True, []  # ← 允许提交继续
```
这违反了 **Fail-Closed 原则**。执法状态文件不可读意味着系统无法判断当前是否处于"禁止提交"状态。在量化交易系统中，**未知状态必须等同于最严格限制**。

**攻击向量**: 攻击者或故障只需使该文件不可读（权限修改、文件系统满、符号链接指向 /dev/null），即可绕过所有执法门控。

**严重度**: 🟠 高危
**修复建议**:
```python
# 3次重试全部失败后
print("  [CRITICAL] 执法状态文件损坏或不可读！")
print("  [CRITICAL] Fail-Closed: 拒绝提交直到状态恢复")
return False, ["enforcement_state_unreadable"]
```

---

### 🟡 [中危] M1-B1: 临时文件命名冲突风险

**问题描述**:
`hook_pyc_{os.getpid()}.pyc` — 同一 PID 在短时间内处理多个 `.py` 文件时，pyc 文件名相同，后一个覆盖前一个。虽然 pyc 仅用于验证编译结果不影响正确性，但在并发 hook 场景（如 IDE 自动保存触发的 pre-commit）下可能导致竞态。

**严重度**: 🟡 中危
**修复建议**: 使用 `f"hook_pyc_{os.getpid()}_{id(f)}.pyc"` 或直接用 `_tmp_path + 'c'` 作为 cfile。

---

## Q2 盲点检测（发现遗漏）

### 🔴 [致命] B4: 缺少临时文件 finally 清理（代码缺失）

**问题描述**:
B1 修复声明了 "finally 块清理临时文件"，但**实际代码片段中没有 finally 块**。`_tmp_fd` 通过 `os.fdopen` 打开后，若 `py_compile.compile()` 抛出异常，文件句柄和磁盘文件均不会被清理。

**严重度**: 🔴 致命（与 F1-B1 叠加构成完整的数据完整性风险）
**修复建议**:
```python
_tmp_fd, _tmp_path = _tmpfile.mkstemp(...)
try:
    with os.fdopen(_tmp_fd, 'w', encoding='utf-8') as _tf:
        _tf.write(_result.stdout)
    py_compile.compile(_tmp_path, doraise=True, cfile=...)
finally:
    # 确保 fd 关闭 + 文件删除
    try: os.close(_tmp_fd)
    except OSError: pass
    try: os.unlink(_tmp_path)
    except OSError: pass
    try: os.unlink(cfile_path)
    except OSError: pass
```

---

### 🟠 [高危] H2: `_cache/` 目录不存在时 mkstemp 直接崩溃

**问题描述**:
B1 中 `mkstemp(dir=str(self.repo_root / "_cache"))` 假设 `_cache/` 目录已存在。首次安装或 `_cache/` 被意外删除后，`mkstemp` 抛出 `FileNotFoundError`，且该异常**不在 B3 的重试范围内**，也不在看门狗保护范围内（因为发生在 Timer 启动之前的初始化阶段）。

**严重度**: 🟠 高危
**修复建议**: 在 `check_python_syntax` 入口处添加：
```python
_cache_dir = self.repo_root / "_cache"
_cache_dir.mkdir(parents=True, exist_ok=True)
```

---

### 🟠 [高危] H3: `encoding='utf-8'` 硬编码 vs 仓库实际编码

**问题描述**:
`git show` 输出和临时文件写入均硬编码 `utf-8`。若仓库中存在 GBK/Latin-1 编码的遗留 Python 文件（量化系统中常见于旧策略脚本），`git show` 的 `text=True, encoding='utf-8'` 会抛出 `UnicodeDecodeError`，导致该文件检查中断。

**严重度**: 🟠 高危
**修复建议**: 
- 先以 `bytes` 模式读取 (`text=False`)
- 尝试 UTF-8 解码，失败后回退到 `latin-1`（无损字节映射）
- 或使用 `tokenize.detect_encoding()` 探测源码编码

---

### 🟡 [中危] M2: 看门狗 30s 对大型暂存集不足

**问题描述**:
30s 超时是全局值。若一次 commit 暂存了 200+ 个 Python 文件，每个文件 `git show` + 编译耗时 ~150ms，总耗时可达 30s+。合法的大批量重构提交会被误杀。

**严重度**: 🟡 中危
**修复建议**: 
- 超时改为 `max(30, len(staged_files) * 0.5)` 动态计算
- 或在配置文件中允许用户自定义超时阈值

---

### 🟡 [中危] M3: O3 版本探针位置错误

**问题描述**:
O3 的版本断言放在 `.bat` 安装脚本中，仅在**安装时**执行一次。若用户在安装后切换了 Python 环境（如 conda activate 切换版本），运行时不再校验。

**严重度**: 🟡 中危
**修复建议**: 将版本检查移入 `pre_commit_hook.py` 的 `run()` 方法入口处，每次执行都校验。

---

### 🟢 [低危] L1: `[CRITICAL]` 输出无结构化日志

**题述**:
所有告警仅 `print()` 到 stderr，无文件日志、无时间戳、无机器可读格式。生产环境中难以事后追溯 Hook 拒绝/失败的原因。

**严重度**: 🟢 低危
**修复建议**: 增加 `_cache/hook_audit.log` 追加写入，格式为 ISO 时间戳 + 级别 + 消息。

---

## Q3 最终验证（风险评估）

### 综合评估

| 维度 | 评级 | 说明 |
|------|------|------|
| 架构安全性 | ❌ 不达标 | Fail-Open (H1-B3)、硬终止资源泄漏 (F2-B2) |
| 代码完整性 | ❌ 不达标 | git show 未校验 (F1-B1)、finally 缺失 (B4) |
| 边界处理 | ⚠️ 部分达标 | 编码兼容 (H3)、目录存在性 (H2) 未覆盖 |
| 可运维性 | ⚠️ 部分达标 | 无结构化日志 (L1)、超时静态 (M2) |
| 前次缺陷修复 | ⚠️ 部分达标 | B1/B2/B3 方向正确但实现有致命瑕疵 |

### 残余风险矩阵

| 风险ID | 触发概率 | 影响程度 | 是否可接受 |
|--------|----------|----------|------------|
| F1-B1 | 中 | 致命（绕过检查） | ❌ |
| F2-B2 | 低 | 致命（资源耗尽/平台崩溃） | ❌ |
| H1-B3 | 低 | 高危（安全门控失效） | ❌ |
| B4 | 高 | 致命（与F1叠加） | ❌ |
| H2 | 中 | 高危（首次使用即崩） | ❌ |
| H3 | 中 | 高危（遗留代码误杀） | ❌ |

### 🚫 最终结论：**REJECT — 禁止实施**

本方案在修复 v1 三个 Blocker 的过程中引入了 **2 个新的致命缺陷** 和 **1 个高危安全倒退**。核心问题是：

1. **对外部命令输出的信任假设未验证**（F1-B1）
2. **超时机制选择了错误的原语**（F2-B2）
3. **安全降级策略违反 Fail-Closed 原则**（H1-B3）
4. **声明的清理逻辑与实际代码不一致**（B4）

### 必须修正项（阻塞实施，共 5 项）

| # | ID | 修正要求 | 验证标准 |
|---|-----|---------|---------|
| 1 | F1-B1 + B4 | `git show` 校验 returncode + 完整 finally 清理 | 模拟 git show 失败 → Hook 拒绝提交；模拟 compile 异常 → 临时文件被删除 |
| 2 | F2-B2 | 替换 `threading.Timer + os._exit` 为 `subprocess.run(timeout=)` 或等效可靠超时 | Windows + Linux 双平台 30s 超时测试通过；超时后无残留文件/进程 |
| 3 | H1-B3 | enforcement_state 读取失败 → `return False` | 删除/损坏 state 文件 → Hook 拒绝提交并输出 CRITICAL |
| 4 | H2 | `_cache/` 目录自动创建 | 删除 `_cache/` 后执行 Hook → 正常运行 |
| 5 | H3 | 多编码兼容读取 | GBK 编码 .py 文件暂存 → 语法检查正常执行 |

### 建议优化项（不阻塞实施，但强烈建议）

| # | ID | 建议 |
|---|-----|------|
| 1 | M1 | pyc 文件名加入文件哈希避免冲突 |
| 2 | M2 | 超时阈值动态化或可配置 |
| 3 | M3 | Python 版本检查移入运行时 |
| 4 | L1 | 增加结构化审计日志 |

### 下一步行动

请基于上述 5 项必须修正项完成 v1.2 修复后重新送审。建议在修复后进行以下自动化验证：
- `git show` 返回非零 → 断言 Hook exit code ≠ 0
- 强制超时 → 断言 `_cache/` 下无残留临时文件
- 删除 state 文件 → 断言 Hook exit code ≠ 0
- 准备 UTF-8 / GBK / Latin-1 三种编码测试文件 → 断言均通过语法检查

**审计签字**: 量化系统技术审计组  
**审计时间**: 2026-06-15 23:59 CST