# 认知胶囊 05：容灾与自我修复

> **源文件**: 自动修复机制开发经验, 告警分身爆炸, 盘古告警治理, 向量化并发治理
> **蒸馏时间**: 2026-06-01

---

## 一、自动修复机制（AutoRepair）

12 个监控脚本，每 300 秒检查一次：

| 监控项 | 脚本 | 超时 |
|--------|------|------|
| 智能任务清理 | _detect_stale_tasks.py | 60s |
| 任务归档 | _archive_tasks.py | 90s |
| 超期分离 | _separate_overdue_tasks.py | 90s |
| 知识归档 | _auto_archive.py | 120s |
| 闸门状态 | _gate_checker.py | 30s |
| FCG 循环 | _fcg_gate.py | 30s |
| 自动索引 | _auto_index.py | 90s |
| 懒同步 | _lazy_sync.py | 120s |
| 文档同步 | _sync_documents.py | 120s |
| 热缓存 | _hot_cache_loader.py | 60s |
| 闸门守护 | gate_daemon.py | 30s |
| 监控自检 | cfamonitor.py | 30s |

**安全保护层**：
1. 白名单控制：仅允许已知脚本运行
2. 冷却期：同项 10 分钟不重复
3. 子进程超时：超时自动 kill
4. 备份保护：脚本操作前创建 .bak
5. 审计日志：每次修复记入日志

## 二、告警风暴治理

历史教训（2026-06-01 凌晨：952 条告警/86 分钟）：
- **合并同类**：单分钟同类 > 10 条自动合并
- **动态基线**：PerfMonitor 用滑动窗口 + 2σ 标准差判定，非固定阈值
- **冷却机制**：同类型告警 10 分钟冷却
- **分级映射**：L1/L2→INFO, L3→WARNING, L4→CRITICAL

## 三、子进程熔断

SubprocessManager 重启策略：
- 最多 3 次/5 分钟 → 超限后永久放弃
- 每 10 秒检查 GUI，每 30 秒检查 gate_daemon
- 端口冲突时收养已有进程（`_AdoptedProcess`），不盲重启

## 四、GIL 解耦

ChromaDB 写入使用子进程（`subprocess.Popen`）+ 文件锁（`_cfa_lock.py`）：
- 读锁：超时 10 秒，共享
- 写锁：超时 30 秒，独占
- 避免 GIL 阻塞事件循环

## 五、模型链容灾

API 调用按主机×模型双重 fallback：
```
主机: 10.0.0.11 → 100.118.135.19 → 127.0.0.1
模型: DeepSeek-V4 → GLM-5 → Kimi-K2.6 → Qwen3.5
```
全部失败返回 None，不抛出异常。
