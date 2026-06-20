# 千问三问送审 — G-E7 绕过路径审批缺口修复

## 背景

G-E7 自保护检测到闸门文件脏且无审批时返回 restrict 级别。但 `POST /api/enforcement/ge7-level` 端点不经过审批即可直接设置 `level=normal`，绕过了自保护。修复 G-E7 模块级 import + daemon 循环前置的努力将被这个旁路抵消。

## 修复方案

在 `POST /api/enforcement/ge7-level` 中增加审批检查：

```
API 调用 POST /api/enforcement/ge7-level
    ↓
检查 G-E7 当前状态
    ↓
如果当前 G-E7 处于 restrict（闸门脏 + 无审批）
    ↓
检查是否有 gate_approval 记录（WriteIntent query_records）
    ↓
无有效审批 → 拒绝覆盖，返回 403 + "请先完成审批"
有有效审批 → 允许覆盖
```

## 改动位置

`_gui_server.py` 的 `enforcement_ge7_level_set()` 路由（L2485-2499）。

## 涟漪效应

| 涟漪 | 影响 |
|------|------|
| 正常情况（G-E7 normal）设覆盖 | 不受影响 — 审批检查仅在 restrict 时触发 |
| restrict 时人工紧急绕过 | 审批流仍然存在 — 但审批本身就是'允许绕过'的授权记录 |
| 审批创建者无法调用此 API | 需要走文字审批 `/api/approve/text` 而非直接设 level |

请执行 Q1 方案审查、Q2 盲点检测、Q3 风险评估。
