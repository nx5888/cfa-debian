# 认知胶囊 11：CFA 全自动机制注册表

> **源文件**: CFA自动化机制清单.md, cfa_agent.py auto-repair, 运行时代码普查
> **蒸馏时间**: 2026-06-01
> **用途**: 盘古认知注入——系统里所有自动运行的机制

---

## 一、盘古主循环内部（cfa_agent.py）

| 机制 | 间隔 | 说明 |
|------|------|------|
| 子进程健康检查 | 5 秒 | SubprocessManager 巡检 gate_daemon + GUI |
| PerfMonitor 采样 | 60 秒 | CPU/内存/线程滑动窗口采样 |
| 告警汇总推送 | 60 秒 | AlertOrchestrator 批量推企业微信 |
| HEARTBEAT 更新 | 60 秒 | 写 `_memory_/HEARTBEAT.md` |
| 配置热更新 | 60 秒 | 检查 `config/` 文件变更 |
| Coordinator 超时 | 60 秒 | 多 AI 实例心跳超时检测 |
| 日志清理 | 3600 秒 | RotatingFileHandler |
| 元监控检查 | 300 秒 | MetaMonitor 12 项巡检 → 触发自动修复 |

## 二、自动修复 12 脚本（_REPAIR_WHITELIST）

| 中文名 | 脚本 | 超时 | 已接入 |
|--------|------|------|--------|
| 智能任务清理 | _detect_stale_tasks.py | 60s | ✅ 元监控 |
| 任务归档 | _archive_tasks.py | 60s | ✅ 元监控 |
| 超期任务分离 | _separate_overdue_tasks.py | 60s | ✅ 元监控 |
| 知识资产归档 | _auto_archive.py | 60s | ✅ 元监控 |
| 闸门状态检查 | _gate_checker.py | 30s | ✅ 元监控 |
| FCG 循环闸门 | _fcg_gate.py | 30s | ✅ 元监控 |
| 自动索引 | _auto_index.py | 60s | ✅ 元监控 |
| 懒同步向量化 | _lazy_sync.py | 120s | ✅ 元监控 |
| 文档同步 | _sync_documents.py | 120s | ✅ 元监控 |
| 热缓存加载 | _hot_cache_loader.py | 60s | ✅ 元监控 |
| 闸门守护进程 | gate_daemon.py | 30s | ✅ 元监控 |
| 健康监控自检 | cfamonitor.py | 30s | ✅ 元监控 |

**安全机制**：
- 白名单控制：仅 12 个已知安全脚本可执行
- 冷却期：同项 10 分钟不重复
- 子进程超时：每个脚本独立 timeout
- 审计日志：每次修复写入记录

## 三、SubprocessManager 守护进程

| 进程 | 检查间隔 | 重启策略 |
|------|----------|----------|
| gate_daemon | 30 秒 | 退出自动重启，最多 3 次/5 分钟 |
| cfa_gui | 10 秒 | 退出自动重启，端口冲突时收养已有进程 |

## 四、GUI 后台线程（_gui_server.py）

| 机制 | 间隔 | 说明 |
|------|------|------|
| Lazy sync 循环 | 10 分钟 | 自动检测并向量化新增文件 |
| 定时归档任务 | 5 分钟 | 自动检查并归档待归档知识 |
| CLOSE_WAIT 看门狗 | 30 秒 | 检测并清理 CLOSE_WAIT 连接泄漏 |

## 五、RuntimeMode 自感知

| 输入 | 检查间隔 | 降级条件 |
|------|----------|----------|
| 心跳文件 mtime | 每次 detect() | >120 秒 → LOCKED |
| API 主机可达性 | 15 秒缓存 | 全部可达 FULL, 部分+本地 DEGRADED |
| 健康趋势历史 | 15 秒 | 连续 3 次健康分<60 或缓存<5% → 强制 DEGRADED |

## 六、FCG 认知循环

触发条件：任务完成 / 新知识产生
执行：四维评分（相关性/新颖性/紧迫性/可执行性）→ L1(核心) / L2(缓存) / L3(暗知识)
冷却：同一源 10 分钟内不重复评估
