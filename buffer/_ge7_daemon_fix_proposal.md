# 千问三问送审 — G-E7 自保护断裂修复（daemon 循环顺序问题）

## 系统定位

本方案修复 CFA 门控体系中 G-E7 自保护机制的拦截断裂。**不是新增功能，是修复已有机制的失效路径。**

## 背景

G-E7 自保护用于检测 `tools/_enforcement_monitor.py` 等 5 个闸门文件被 AI 修改时，自动返回 restrict 级别拦截写入。但实测发现即使修改闸门文件，G-E7 仍返回 normal。

## 根因分析

守护进程 `gate_daemon.py` 一直运行，但其主循环的执行顺序导致 G-E7 无法生效：

```
当前 daemon 循环顺序（gate_daemon.py L886-920）：
1. verify_gates()          → G-E4 红线
2. verify_startup_files()  → G-E5 启动协议
3. verify_git_status()     → G-E2 自动提交（清理脏文件）
4. verify_encoding()       → G-E1 编码
5. verify_ai_verification()→ AI 验证
```

**G-E7 检查完全不在 daemon 循环中。** 而 G-E2 自动提交（`verify_git_status()`）检测到脏文件后立即 `git add -A :/` + `git commit`，30 秒内将 AI 对闸门文件的修改自动提交，使文件变为 clean。G-E7 的 `check_knowledge_archive()` 用 `git diff --name-only HEAD` 检测脏文件，但此时的脏文件已被 G-E2 清理，因此永远返回 ok=True。

**实际断裂链**：
```
AI 修改 tools/_enforcement_monitor.py（脏）
    ↓（30 秒内）
daemon G-E2: git add -A :/ + commit → 文件变 clean
    ↓
G-E7 check_knowledge_archive() 执行（如果有被调用）
    → git diff 空 → 返回 normal
    ↓
AI 继续修改，永远不被拦截
```

## 修复方案

在 daemon 循环中，在 G-E2 自动提交**之前**插入 G-E7 检查。如果 G-E7 自保护触发（闸门文件脏且无审批记录）→ 跳过本轮 G-E2 自动提交，让 G-E7 保持 restrict 状态。

### 改动位置

`gate_daemon.py` 的 `daemon_loop()` 函数，L903-906 位置（G-E2 调用之前）。

### 改动内容

```python
# ── 新增：G-E7 先行门控（在 G-E2 自动提交之前）──
_skip_autocommit = False
try:
    sys.path.insert(0, str(BASE_DIR / "tools"))
    from _enforcement_monitor import check_knowledge_archive
    _ge7 = check_knowledge_archive()
    if not _ge7.get("ok", True):
        log(f"[G-E7] 自保护触发 level={_ge7.get('level')}，跳过本轮 G-E2")
        _skip_autocommit = True
except Exception as _ge7_e:
    log(f"[G-E7] 检查异常（降级放行）: {_ge7_e}")

# 4. G-E2（受 G-E7 门控）
if not _skip_autocommit:
    if not verify_git_status():
        log_violation("git_uncommitted", {"status": "commit_precondition_failed"})
```

### 改动理由

1. G-E2 自动提交是基础设施功能，不应被 G-E7 长期阻塞。但**当 G-E7 明确检测到闸门文件被非法修改时，G-E2 应该让路**，因为闸门安全优先于自动提交便利性。
2. `check_knowledge_archive()` 的 pathspec bug 已在上一轮修复（改为 Python set 过滤）——所以此调用是可靠的。
3. G-E7 只在闸门文件脏时返回 restrict。正常工况下 (<1ms 检查) 不影响 daemon 循环。

## 涟漪效应

| 涟漪 | 影响 |
|------|------|
| G-E7 restrict → G-E2 跳过 | 代码暂不提交，直到审批通过或手动覆盖 |
| daemon 长时间 restrict | 不影响其他检查（红线/编码/AI验证） |
| `_enforcement_monitor` import 失败 | try/except 降级放行，G-E2 正常执行 |

## 验证方案

1. 模拟：修改 `_enforcement_monitor.py` 添加脏标记
2. 调用 `check_knowledge_archive()` → 应返回 level=restrict
3. 确认 daemon 循环中 G-E2 被跳过
4. 确认 git status 显示文件仍脏（未提交）

---

请执行 Q1 方案审查、Q2 盲点检测、Q3 风险评估。
