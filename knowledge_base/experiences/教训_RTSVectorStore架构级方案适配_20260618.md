# 教训：最终版架构级向量库方案适配 — P1-P7 + 双脑互搏 4 轮审计

## 时间
2026-06-18 00:20

## 来源
plans/最终版、可直接落地的 CFA 架构级向量库解决方案-元宝.md

## P1-P7 清洗适配要点

1. **sqlite3.connect 猴子补丁必须拒绝** — 全局副作用，影响 ChromaDB 和其他模块。通过 `_chroma_concurrent.py` 的 `_enable_wal_mode()` 设置 PRAGMA 即可。
2. **TEMP/TMPDIR 重定向到 data/chroma_tmp** — 零成本，需配合 TTL 两阶段清理防止膨胀。
3. **RTSVectorStore 架构价值** — 纯 Numpy MMap 环形缓冲区，零外部依赖，职责分离（ChromaDB 管知识，Numpy 管信号）。
4. **崩溃恢复设计** — 写顺序 data.flush() → meta → head+fsync，atores：最多丢 1 条，无数据损坏。
5. **单进程多线程限制** — MMap 不适合多进程共享，需明确文档标注。

## 实际改动

### cnx_chroma.py
- TEMP/TMPDIR 重定向到 `data/chroma_tmp/`
- `_cleanup_temp_dir()` 两阶段 TTL 清理

### rts_core/_signal_store.py（新增 ~390 行）
- RTSVectorStore 类：Numpy MMap 环形缓冲区
- 512 维 float32，20 万条上限
- 滑动窗口暴力余弦检索（默认窗口 5000）
- 线程安全（threading.Lock）
- 上下文管理器支持
- atexit 注册兜底
- NaN/Inf 过滤 + 速率限制日志
- 磁盘空间预检
- Meta-Head 一致性校验

### _chroma_concurrent.py
- PRAGMA mmap_size=0 追加到 _enable_wal_mode()

## 性能基准
- 512 维 × 5000 窗口暴力检索：P50=21.68ms, P99=28.85ms

## 审计记录
- CHECKER v3: 条件批准 + 4 项补证
- CHECKER v4: 修正后重审 + 4 项 Must-Fix（均已修复）

## 保留文件
- buffer/DOER_SUBMIT_diff.md
- buffer/AUDIT_REPORT_v3.md
- buffer/AUDIT_REPORT_v4.md
