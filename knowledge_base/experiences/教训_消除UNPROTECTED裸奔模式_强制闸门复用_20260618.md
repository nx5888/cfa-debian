# 教训：消除 UNPROTECTED 裸奔模式 — 强制闸门复用三态漏洞修复

## 时间
2026-06-18 02:50

## 问题
MG 审批中心显示"裸奔模式"，但前端 MG 开关处于开启状态。
AI 不应存在 UNPROTECTED 状态——只有 AUTONOMOUS（野生）和 MANDATORY_GATE（MG）两种合法态。

## 根因
`_wild_architect.py:check_execution_mode()` 在 wild=false + mg=false 时返回 UNPROTECTED，
但设计原则"强制闸门复用"要求野生关闭时 MG 自动激活，UNPROTECTED 不应到达。

## 修复方案（3 层防护）

### 1. 运行时（内存级安全兜底）
- `check_execution_mode()` 检测到双关→强制激活 MG（仅内存，不写配置）
- 遵循 CQS 原则：查询函数不含写副作用

### 2. 保存端（预防 + 提示）
- 保存时检测双关→自动修正 + 返回 warning 提示
- 不拒绝保存（防运维死锁）

### 3. 启动时（原子修复 + 迁移标记）
- `startup_event` 中校验配置完整性
- 原子写入（tmp + rename）
- `_config_version=2` 迁移标记，仅修复一次（防启动风暴）

## 双脑互搏审计记录
- CHECKER v1: 🟡 条件批准 — 4 项 P0/P1 Must-Fix
- CHECKER v2: 🟡 条件批准 — 5 项 Blocker
- 已修复：运行时写配置移除、原子写入、迁移标记、保存端 auto-fix

## 关键原则
1. 查询函数不得写配置（Config Drift 禁忌）
2. 自动修复必须有迁移标记（防启动风暴）
3. 配置写入必须原子操作（tmp+rename）
4. 保存端应 auto-fix 而非 reject（防运维死锁）
