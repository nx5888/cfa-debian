# 当前开发任务

> 上次更新: 2026-06-19

## 已完成（本会话 2026-06-13）

### 36G 内存崩溃 P2 修复（内存优化）
- [x] P2-1: RATE_LIMIT_STORE 上限 1000 + 线程锁 FIFO 淘汰
- [x] P2-2: _approval_history 上限 200
- [x] P2-3: event_stats.by_type 上限 100
- [x] P2-4: _drift_count 上限 50
- [x] P2-5: 异步审计日志（上轮完成，已验证正常）
- [x] P2-6: 监控大盘 [METRICS] 日志 + 内存色标指示器

### 稳定性修复
- [x] Gate 守护进程：锁定文件残留导致瞬崩，清理后恢复
- [x] rts_signal_log KeyError（`l["data"]` 缺少 data 字段）修复
- [x] GUI 虚拟内存状态条（Dashboard 显示 GUI 进程 VMS）

### 向量库优化
- [x] 源发现排除 `.backup` / `backups` / `_cache` / `_archive` 目录（3306 条禁用，1030 条保留）
- [x] `_lazy_sync.py` `discover_new_sources_from_watched_dirs()` 加排除过滤
- [x] `_dynamic_scanner.py` `exclude_patterns` 追加 4 个模式
- [x] `memory_stats()`, `memory_list()`, `_fetch_memory_sync()` 排除过滤
- [x] 启动预热记忆文件缓存（首次请求快速响应）

### 文档
- [x] `36G内存崩溃_P2修复落盘记录_20260613.md` 写入 knowledge_base
- [x] DEVELOP.md 更新（新 changelog 条目）

## 2026-06-19 会话

### 信号日志优化
- [x] 裁决信号日志添加「周期」列（3个表 + MD导出）
- [x] 数据行 grid 列宽与表头同步（11→12列, 9→10列）
- [x] 序号列宽 36→42px, 信号时间列宽 100→112px

### CSS/hover 修复
- [x] 移除 agent.html 中 3 条 overflow:visible 覆盖（hover时列表总宽膨胀）
- [x] 原始信号/裁决信号固定 10 行（Math.min）

### 缓存/分页闪烁修复
- [x] loadRTSStatus 不再覆盖 `_signalLogCache`（仅更新摘要计数）
- [x] refreshSignalLog 只追加新数据 + 信号时间降序

### 向量库清理
- [x] `_rts_vector_safety.py` ChromaDB 客户端冲突修复（复用 cnx_chroma 单例）
- [x] `_vector_cleanup.py` 分页扫描（limit=10000→全量）
- [x] 清除 2895 条旧量化向量

### RTS 独立合集
- [x] `cnx_chroma.py` 新增 `RTS_COLLECTION = "rts_memory"`
- [x] `_rts_arbitration.py` 仲裁结果改写入 rts_memory
- [x] `_vector_cleanup.py` 新增 clear_rts_collection / count_rts_collection
- [x] `_gui_server.py` 新增 API: `/api/vector/rts-stats`, `/api/vector/clear-rts`
- [x] agent-quant.html 新增「清空 RTS 合集」按钮

### 知识归档
- [x] `经验教训_量化TAB信号日志周期列与CSS布局修复_向量库清理_RTS独立合集_20260619.md`

## 2026-06-19 会话（后段）

### ChromaDB 崩溃循环修复
- [x] `embeddings_queue` 1179 条堆积清空
- [x] 13 个孤立 HNSW 目录清理
- [x] `_gui_server.py`: A 启动队列健康检查 + TTL 丢弃 + C 孤立目录检测告警

### RTS 双缓冲架构 (B)
- [x] 新建 `_rts_buffer.py`：offset 机制 WAL + DLQ + O_NOFOLLOW + 背压
- [x] `_rts_arbitration.py`：`_archive_to_chroma()` 改为写缓冲文件
- [x] 后台 60s 定时刷入 ChromaDB rts_memory
- [x] 启动回放 `replay_on_startup()`

### 闸门守护进程稳定性
- [x] `_start_gate_daemon()` 启动前 `taskkill` 清理残留旧进程
- [x] `gate_daemon.py` 添加 [DIAG] 日志定位闪退点

### 双脑互搏审计
- [x] 送审 Qwen3.7-Max → REJECT v1 → 修正 → REJECT v2 → P1-P7 过滤 → APPROVED
- [x] 审计意见过滤：采用队列熔断/O_NOFOLLOW/DLQ/背压；拒绝 Pending Set

## RTS 维度补强（独立 Phase 2，非内存优化）
参考：`RTS裁决信息子系统改造方案_6大维度补强_v2.3_综合审计修正版.md`

| 任务 | 说明 | 状态 |
|------|------|------|
| sentiment 接入真实数据源 | 替代当前 stub 默认值 | pending |
| northbound 接入真实数据源 | 替代当前 stub 默认值 | pending |
| sector_rotation 接入真实数据源 | 替代当前 stub 默认值 | pending |
| 接口完善+数据标准化 | 按 v2.3 设计文档 | pending |
