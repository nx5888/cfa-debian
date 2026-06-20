# 经验教训_RTS双缓冲与ChromaDB队列崩溃循环修复_20260619

## 会话概要
- 时长: ~2小时（2026-06-19 后段）
- 修复: ChromaDB 崩溃循环 + RTS 双缓冲 + 闸门守护进程稳定性
- 文件: 4 个新增/修改

## 问题

### 1. GUI 服务器反复崩溃 → ChromaDB embeddings_queue 堆积 1179 条

**表象**：GUI 启动后运行 30-60 秒即静默退出，无日志。闸门守护进程变成孤儿，PID 文件残留。

**根因**：`embeddings_queue` 表堆积 1179 条未处理的写入请求。每次 GUI 启动后 ChromaDB 开始消费队列 → HNSW compaction 崩溃 → 进程退出 → 队列永不消费 → 下次启动再次崩溃 → 死循环。

**教训**：ChromaDB 的异步 WAL（embeddings_queue）是脆弱的。任何导致写操作中断的崩溃都会让队列永远堆积。

### 2. 闸门守护进程「一闪而过」

**根因**：PID 文件残留。旧守护进程死后 PID 文件没删，Windows 回收该 PID 给新进程（如 PowerShell），`ensure_single_instance()` 发现该 PID 还活着→误判「已在运行」→退出。

**教训**：PID 文件残留 + Windows PID 复用 = 守护进程自杀。

## 解决方案

### A: 启动队列健康检查
- 不再 DELETE 队列（CHECKER 审计指出这是反模式）
- 超过 1000 条时检查最旧条目时间戳，>1 小时自动 TTL 丢弃
- 队列由 RTS 双缓冲后台线程逐步消费

### B: RTS 双缓冲（`_rts_buffer.py`）
- RTS 仲裁先写本地 JSONL（append-only，零 ChromaDB 依赖）
- offset 元文件追踪已处理位置
- 后台 60 秒批量刷入 ChromaDB rts_memory
- DLQ 收集坏行，O_NOFOLLOW 防符号链接
- 400MB 预警 + 500MB 硬限制背压

### C: 孤立 HNSW 目录检测
- 定期比对 segments 表与磁盘目录
- **检测+告警**，不自动删除（防运行时破坏引擎边界）
- 符号链接白名单校验

### 闸门守护进程
- `_start_gate_daemon()` 启动前 `taskkill` 清理残留
- 双脑互搏审计确认

## 双脑互搏审计记录

| 轮次 | CHECKER 结论 | 关键拒绝 | P1-P7 过滤后决策 |
|------|-------------|---------|-----------------|
| v1 | REJECT | DELETE 反模式 / 无原子性 / rmtree | 全部修正 |
| v2 | REJECT | Pending Set 缺失 / TOCTOU / fsync | 拒绝 Pending Set（RTS ephemeral），其余采用 |
| v3 | P1-P7 后上线 | — | 队列熔断 + DLQ + O_NOFOLLOW + 背压落地 |

## 已踩的坑
- ChromaDB `embeddings_queue` 无法通过正常 API 清空，需要直连 SQLite
- `subprocess.Popen` 启动的子进程在父进程崩溃后变成孤儿
- Windows `taskkill` 需要 `/F` 强制杀进程
- atexit 处理在 `os._exit()` / `sys.exit()` 时不执行
- PID 文件 + Windows PID 复用 = 误判「已在运行」

## 待办
- 重启 `start_gui.py` 使全部修改生效
- 观察 RTS 缓冲刷入是否正常
- 维护窗口期清理已知的孤立 HNSW 目录
