# Fix: G-E7 知识归档拦截断裂 — check_knowledge_archive() 逻辑短路修复

> **日期**: 2026-06-17
> **作者**: 思雅 (DOER)
> **角色**: DOER
> **关联**: 三个 hook 挂载触发失效诊断

---

## 目标

修复 `check_knowledge_archive()` 第 834 行逻辑短路：当 `kb_changed=True`（文件在 knowledge_base/ 目录中有变更）时直接返回 `level="normal"` + "归档正常"，导致：
1. G-E7 知识归档拦截 hook 永不触发
2. 盘古提醒（cfa_agent 300s 循环）检测不到异常，不写提醒文件
3. `write_verification()` 的 G-E7 硬闸门形同虚设

**不改什么**: 不碰 cfa_agent 盘古提醒的写入逻辑、不碰 write_verification() 的 G-E7 检查、不碰代码检查 hook（独立问题下轮处理）。

## 根因分析

`_enforcement_monitor.py:check_knowledge_archive()` 判决段 (L833-L850)：

```
输入: changed_files=34, kb_changed=True, substantive=82, pending_archive=0, hb_state=UNKNOWN
  ↓
L834: if kb_changed or substantive > 0:
L835:     detail = "归档正常"  ← level 保持 "normal"
  ↓
返回: level="normal" → 所有下游判定为"已归档"
```

**断裂链接**:
1. AI 通过 Write/Edit 工具将文件写入 knowledge_base/ 目录
2. `check_knowledge_archive()` 检测到 kb_changed=True
3. **L834 短路**: 认为"文件已在 kb 目录 = 已归档"，直接返回 normal
4. 下游全链条豁免：write_verification() 不拦截、cfa_agent 不写提醒、盘古提醒不出

**根因分类**: 代码逻辑缺陷（误将"文件在知识库目录"等同于"已完成归档流程"）

## 改动清单

| 文件 | 变更 | 类型 |
|:-----|:------|:------|
| `tools/_enforcement_monitor.py` | L833-L840: 在 `kb_changed` 分支中增加 `pending_count==0` 判断，当无归档 worker 在处理时判 `remind` 而非直接 `normal` | 修复 |

### Diff

```diff
--- a/tools/_enforcement_monitor.py
+++ b/tools/_enforcement_monitor.py
@@ -831,7 +831,12 @@
         # 有产出但无归档
         if kb_changed or substantive > 0:
-            detail = "归档正常 (%d个文件变更/%d个实质更新)" % (changed_files, substantive)
+            # 文件在知识库中有变更，但pending_archive=0说明AI直接写入未走完归档流程
+            if pending_count == 0:
+                level = "remind"
+                detail = "知识库文件已变更但未走完归档流程 (%d个文件变更/%d个实质更新)" % (changed_files, substantive)
+            else:
+                detail = "归档正常 (%d个文件变更/%d个实质更新)" % (changed_files, substantive)
         elif changed_files <= 3:
```

## 涟漪分析

### 一跳（直接效果）
```
check_knowledge_archive() → level="remind" (原 "normal")
    ↓
write_verification() G-E7 闸门 → 匹配 remind→raise PermissionError ✅
    ↓
cfa_agent.py 300s 循环 → 写入 G-E7_ACTION.md + cfa-instructions.md ✅
```

### 二跳（可能副作用）
```
level="remind" → AI 调用 write_verification() 时被 PermissionError 阻断
    ↓
AI 可能不处理异常 → write_verification() 返回失败
    ↓
cfa-instructions.md 要求"验证通过才能报告完成"
    → AI 被强制必须先走归档流程
```

**风险**: remind 是 L1 级别，不影响写操作。不会误拦正常工作流。

## 验证

- [x] py_compile 通过
- [x] 运行时检查: `check_knowledge_archive()` 返回 `level="remind"`（此前 "normal"）
- [ ] P1-P7 过滤
- [ ] G-E7 知识归档（本轮修复本身归档到 knowledge_base/）

---

> **审计结论**: _________
> **Must-Fix**: _________
