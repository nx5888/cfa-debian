# 认知胶囊 06：启动协议与分层加载

> **源文件**: 启动协议极简重构经验, 随时落盘原则
> **蒸馏时间**: 2026-06-01

---

## 一、双路线设计

### 开发路线（默认，~60 行）
```
AGENTS.md (入口 50 行) → AGENTS_L0_DEV.md (~25 行) → buffer/L2_DEV_TASK.md
```
适用于 OpenCode / DeepSeek V4 Flash 等挂载 AI，token 消耗低

### 本体路线（~276 行）
```
AGENTS.md (50 行) → AGENTS_L0.md (32 行) → HOT_CACHE.md (87 行) → AGENTS_L1.md (157 行)
→ PHYSICAL_GATE.md → buffer/L2_BOOTSTRAP.md
```
适用于盘古 7×24 常驻 Agent，包含完整认知灌输

## 二、分层文件结构

| 层级 | 文件 | 行数 | 内容 |
|------|------|------|------|
| 入口 | AGENTS.md | 50 | 分层加载引导 |
| L0 | AGENTS_L0.md | 32 | AI 身份 + 启动序列 |
| 铁律 | HOT_CACHE.md | 87 | 永久铁律区块 |
| L1 | AGENTS_L1.md | 157 | 共生认知 + 意识流愿景 + MG 审批 |
| L2 | AGENTS_L2.md | 61 | 检索/记忆操作指南 |
| L3 | AGENTS_L3.md | 58 | 架构调整/复杂任务 |
| L2 快照 | buffer/L2_BOOTSTRAP.md | 45 | 当前会话上下文焦点 |

## 三、自动模式

```bash
python _memory_/tools/cfamonitor.py --auto
```
自动完成：加载 L0→L1→健康检查→HEARTBEAT 更新→闸门自检→认知灌输→L2 快照加载

## 四、随时落盘原则

完成任务后必须归档：
- 经验教训（bug 修复/踩坑/最佳实践）
- 设计方案（架构/模块/方案）
- 决策记录（选择/权衡/决策）
- 分析报告（对比/评估/分析）
- 规则铁律（原则/规定/规范）

落盘方式：通过 `/api/knowledge-archive/detect` API 归档，不手动保存文件
