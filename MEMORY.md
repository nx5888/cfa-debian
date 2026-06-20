# Agent 长期记忆（索引） <!-- L0_CHECK -->

> MEMORY.md已拆分为4个子文件，按主题检索更高效

## 📋 文件索引

| 文件 | 行数 | 内容 |
|------|------|------|
| MEMORY_CORE.md | 669行 | 核心架构决策、记忆系统、AI操作体系 |
| MEMORY_BUGS.md | 362行 | 历史Bug、已归档任务 |
| MEMORY_LEARNINGS.md | 1735行 | 经验教训、踩坑记录 |
| MEMORY_PROJECTS.md | 204行 | 项目知识、TDX连接、RTS经验 |

## 检索建议

- **架构决策** → 读 MEMORY_CORE.md
- **历史Bug** → 读 MEMORY_BUGS.md
- **经验教训** → 读 MEMORY_LEARNINGS.md
- **项目特定** → 读 MEMORY_PROJECTS.md

> MEMORY.md 于 2026-05-24 拆分为4个子文件，此文件为索引。
> 子文件总大小 ~180KB，与备份版本一致。完整性确认。


## 野生架构师经验

### 模式切换自动固化机制
- 每次退出时自动三重存盘
- 经验格式标准化，支持检索
- 包含问题/原因/流程/教训/预防/范围


# CFA 全自动机制注册表

## 盘古主循环内部
| 机制 | 间隔 | 说明 |
|------|------|------|
| 子进程健康检查 | 5秒 | SubprocessManager 巡检 gate_daemon + GUI |
| PerfMonitor采样 | 60秒 | CPU/内存/线程滑动窗口采样 |
| 告警汇总推送 | 60秒 | AlertOrchestrator 批量推企业微信 |
| HEARTBEAT更新 | 60秒 | 写 HEARTBEAT.md |
| 配置热更新 | 60秒 | config/ 文件变更检测 |
| 元监控检查 | 300秒 | 12项巡检 → 自动修复 |
| 日志清理 | 3600秒 | RotatingFileHandler |

## 自动修复12脚本
detect_stale_tasks, archive_tasks, separate_overdue, auto_archive,
gate_checker, fcg_gate, auto_index, lazy_sync, sync_documents,
hot_cache_loader, gate_daemon, cfamonitor

## 守护进程
gate_daemon(30s), cfa_gui(10s) — 退出自动重启，端口冲突收养

## GUI后台线程
lazy_sync(10min), 定时归档(5min), CLOSE_WAIT看门狗(30s)

## 认知胶囊
详见 knowledge_base/cognitive_capsules/ (11颗, 向量库 source=cognitive_capsules)
