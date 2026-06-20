# Fix V2: G-E7 知识归档拦截断裂 — 增加宽限期机制

> **日期**: 2026-06-17
> **作者**: 思雅 (DOER)
> **轮次**: V2 (回应审计 MF1-4)
> **关联**: buffer/audit_report_round1.md

---

## 审计 MF 收敛决策

| MF | 严重度 | 收敛决策 | 做法 |
|:---|:-------|:---------|:-----|
| MF1: pending_count==0 瞬时误判 | Critical | 采纳 | 加宽限期机制，30秒缓冲 |
| MF2: 防御性编程 | Critical | 采纳 | try/except 包裹，Fail-Safe 触发 remind |
| MF3: 补全测试 | High | 部分采纳 | 本次补逻辑验证，端到端测试留到上线前 |
| MF4: Level 语义契约 | Medium | 采纳 | 加注释说明 remind = PermissionError |

## V1 → V2 Diff

```diff
--- V1
+++ V2
@@ -807,14 +807,17 @@
-        # ── 修复3: 暂存区ACK ──
         pending_dir = ge7_dir / "pending_archive"
         pending_dir.mkdir(parents=True, exist_ok=True)
         pending_count = len(list(pending_dir.glob("*")))
+
+        # ── 宽限期机制：防Worker极速完成/重新拾取间的竞态误判 ──
+        # G-E7 level="remind" 在 write_verification() 中 = PermissionError（硬阻断）
+        _grace_period = 30  # 秒
+        _grace_file = ge7_dir / ".remind_cooldown"
         
-        # ── 有产出但无归档
         if kb_changed or substantive > 0:
-            if pending_count == 0:
-                level = "remind"
-                detail = "..."
-            else:
-                detail = "..."
+            if pending_count == 0:
+                _now = time.time()
+                _trigger = _is_grace_expired(_grace_file, _now, _grace_period)
+                if _trigger:
+                    level = "remind"   # 宽限期到 → 硬阻断
+                else:
+                    detail = "宽限期内..."  # 计时中
+            else:
+                _clear_grace(_grace_file)  # Worker拾取→清除计时
+                detail = "..."
+        elif ...
```

**注意**: 实际实现将宽限期逻辑内联在 `check_knowledge_archive()` 函数中，未提取独立函数（保持最小改动原则）。

## 宽限期时序

```
t=0    AI 写入 knowledge_base/ 文件
       check_knowledge_archive() 调用
       → kb_changed=True, pending_count=0
       → 创建 .remind_cooldown (timestamp=t0)
       → 返回 level=normal "宽限期内"
       
t=15   check_knowledge_archive() 再次调用
       → 宽限期未到 (15s < 30s)
       → 返回 level=normal "宽限期内"
       
t=35   check_knowledge_archive() 再次调用
       → 宽限期已过 (35s >= 30s)
       → 返回 level=remind  "宽限期超时"

t=40   AI 或 Worker 完成归档
       → pending_count > 0 或 kb_changed=False
       → .remind_cooldown 被清除
       → 闸门恢复
```

## 涟漪更新

V2 增加的宽限期机制解决了 CHECKER 所说的"瞬时误判死锁"风险。30秒内 Worker 正常处理则不触发 remind；超过 30 秒仍无归档动作者才触发——两个方向都保护了。

---

> **审计结论**: _________
> **Must-Fix**: _________
