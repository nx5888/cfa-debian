# 教训：git diff -- <pathspec> 在 Windows 上偶发不匹配，G-E7 自保护断裂

> **分类**: 经验教训 / 代码安全
> **日期**: 2026-06-17
> **严重度**: CRITICAL — 闸门自我防护完全失效
> **影响**: `_enforcement_monitor.py` + `_write_intent.py` 两处自保护入口
> **修复**: P6 最小改动，两文件同步修

---

## 现象

G-E7 自保护（检测闸门文件被修改 → 返回 restrict/meltdown）永远返回 normal，即使在 `_enforcement_monitor.py` 中写入了脏标记。

通过 `git diff --name-only HEAD`（无 pathspec）可以检测到文件已脏，但用 `check_knowledge_archive()` 中 `git diff --name-only HEAD -- tools/_enforcement_monitor.py`（带 pathspec）返回空。

## 根因

`git diff --name-only HEAD -- <pathspec>` 在 Windows 上偶发不匹配。确切原因可能是：
- Windows 文件系统事件延迟 + Git index stat cache 的时序竞争
- 并非每次必现，但一旦触发，自保护完全失效

对比验证：
- `git diff --name-only HEAD`（无 pathspec）→ **稳定工作** ✅
- `git log --oneline -1 -- <pathspec>` → **不受影响** ✅（因为 log 查的是提交历史，不依赖 stat cache）

## 断裂链

```
git diff --name-only HEAD -- <files> 返回空（偶发）
    ↓
_rd.stdout.strip() 为空
    ↓
_has_dirty = False（实际文件已脏！）
    ↓
L1241 进入 else 分支（无未提交修改=已提交状态）
    ↓
旧审批记录也被接受，不做时间戳校验
    ↓
自保护永不触发，G-E7 永远 normal
```

## 修复

去掉 `-- <pathspec>`，改为 Python 侧 set 过滤：

```python
# 改前
_rd = _sp.run([_GIT_CMD, "diff", "--name-only", "HEAD", "--",
    "tools/_enforcement_monitor.py", ...])

# 改后
_rd = _sp.run([_GIT_CMD, "diff", "--name-only", "HEAD"])
_GATES = frozenset(("tools/_enforcement_monitor.py", ...))
_rd_gate = [l.strip() for l in _rd.stdout.splitlines() if l.strip() in _GATES]
_has_dirty = bool(_rd_gate)
```

## 影响范围

- `_enforcement_monitor.py` L1208（自保护 diff 检测）
- `_write_intent.py` L644（同款自保护，同一模式）
- `git log` 相关的 pathspec **不必改**（经测试正常工作）

## 验证

P7 E2E 测试通过：
- T1: 文件干净 → ok=True ✅
- T2: 脏闸门文件 → ok=False level=restrict + 自动创建审批队列 ✅
- T3: 非闸门文件脏 → 不触发自保护 ✅
- T4: 重复检查 → 审批请求去重 ✅

---

## 关联经验

- `教训_元监控路径硬编码_加载失败修复_20260614.md` - 也是 Windows 路径问题
- `教训_GUI进程管理_Pangu重启冲突_20260610.md` - Windows 进程管理差异
- `CFA全面检修_闸门自保护_审批持久化_RTS修复_20260611.md` - 审批队列设计模式

> **原则**: 在跨平台代码中，**不要依赖 `git` pathspec 做过滤条件**。用 Python 侧集合匹配代替。
