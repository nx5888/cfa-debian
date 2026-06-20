我是量化交易系统架构师与技术审计专家。针对 **双脑互搏 DOER 提交 v2 — 外部方案适配 [2026-06-17]**，以下是严格按照 Q1→Q2→Q3 流程执行的审计报告。

---

# 🔍 千问三问审计报告：DOER v2 向量库重置与内存优化适配

**审计对象**: `cnx_chroma.py` 修改方案 (v2)
**审计时间**: 2026-06-17 23:29
**审计结论**: 🟡 **有条件批准 (Conditional Approve)** — 需补充 2 项防御性代码后方可合入

---

## Q1 方案审查（找新工程风险）

**审查重点**: v1→v2 修复逻辑的正确性、原子性保证、依赖安全性。

| 检查项 | 严重度 | 发现/风险 | 分析与评价 |
| :--- | :--- | :--- | :--- |
| **Rename 原子性与跨卷** |  Low | 方案已确认 `shutil.move` 在 `BASE_DIR` 内退化为 `os.rename`，具备原子性。 | ✅ 修复有效。但需注意：若 `BASE_DIR` 被运维误配置为挂载点或符号链接指向不同文件系统，`rename` 将抛出 `OSError: Invalid cross-device link`。**建议**: 在 rename 前增加 `os.stat` 校验 st_dev 一致性，或在 except 中捕获该特定错误并降级为“复制+删除”模式（带锁）。 |
| **psutil 可选依赖降级** | 🟡 Medium | `diagnose_process_vm()` 使用 try/except 包裹 psutil。 | ⚠️ **风险**: 若 psutil 安装损坏（非缺失），import 可能抛出非 `ImportError` 异常（如 `SyntaxError`, `SystemError`）。仅捕获 `ImportError` 不够健壮。**建议**: 捕获 `(ImportError, OSError)` 或宽泛的 `Exception` 并记录 warning，确保诊断失败绝不阻塞主流程。 |
| **异步清理 rmtree bak** | 🟡 Medium | rename 后异步删除备份目录。 | ⚠️ **资源竞争**: 若系统在异步清理期间重启/崩溃，bak 目录将残留。下次启动时若未处理残留 bak，可能导致磁盘空间泄漏或命名冲突。**建议**: 启动初始化阶段必须包含“孤儿 bak 目录扫描与清理”逻辑。 |
| **生成器契约验证** | 🟢 Low | 确认 2 处调用点均为 Iterable 消费。 | ✅ 修复有效。Python 生成器是惰性求值，只要不对其调用 `len()` 或索引访问即安全。代码审查通过。 |

### 💡 Q1 修复建议
1.  **[Must]** 扩展 psutil import 异常捕获范围至 `(ImportError, OSError)`。
2.  **[Should]** 在服务启动入口（init）增加 `cleanup_orphan_backups(base_dir)` 防御性逻辑。
3.  **[Nice]** rename 操作增加跨设备链接错误的显式处理日志。

---

## Q2 盲点检测（发现遗漏）

**检测重点**: 边界条件、并发安全、可观测性、数据完整性。

| 盲点类别 | 严重度 | 描述 | 影响评估 |
| :--- | :--- | :--- | :--- |
| **并发写入冲突** | 🔴 High | rename + 异步 rmtree 期间，若有其他进程/线程尝试写入同一 collection？ | 方案未提及文件锁或 ChromaDB 客户端连接断开机制。若 reset 期间有新查询/写入到达，可能导致 SQLite WAL 损坏或读取到半删除状态。**必须确认**: reset 操作是否在维护窗口执行？是否有全局写锁？ |
| **Checkpoint 粒度不足** | 🟡 Medium | “每 10 batch 打印 checkpoint” 仅为日志，非持久化断点。 | 若在 batch 5 时 OOM/断电，重启后无法从 batch 5 续传，只能全量重跑。对于大数据量恢复场景，这不符合“零缺陷”标准。**建议**: 至少记录 last_success_batch_id 到元数据文件，支持幂等重试。 |
| **safe_count 验证缺失** | 🟡 Medium | 风险自评 P5 标注 ⚠️ 需验证，但方案未给出验证方法。 | count 是向量库核心指标。若 rename 后 metadata 与实际 segment 文件不一致，count 可能返回错误值。**建议**: 在 reset/rebuild 完成后，强制执行 `assert safe_count() == expected_total`，不等式成立则触发告警而非静默通过。 |
| **mmap 诊断时机** | 🟢 Low | diagnose_process_vm() 何时调用？ | 若仅在启动时调用一次，运行中 VSS/RSS 增长无法感知。建议集成到健康检查端点或定期巡检任务中。 |

### 💡 Q2 修复建议
1.  **[Must-Fix]** 明确 reset 操作的**并发控制策略**。若无外部协调，必须在代码层实现排他锁（FileLock 或 Redis Lock），防止 reset 期间有读写请求进入。
2.  **[Must-Fix]** 补充 `safe_count` 的具体验证实现与阈值判定逻辑，消除 P5 不确定性。
3.  **[Should]** 将 checkpoint 从纯日志升级为轻量级持久化状态（如 `.progress.json`），支持中断续传。

---

## Q3 最终验证（风险评估与结论）

### 综合评分卡

| 维度 | 评分 | 说明 |
| :--- | :--- | :--- |
| 架构安全性 | 8/10 | rename 软删设计合理，但并发保护缺失扣分 |
| 故障恢复能力 | 7/10 | 异步清理有孤儿风险，checkpoint 不可续传 |
| 可观测性 | 8/10 | batch 日志+诊断函数良好，缺 count 校验反馈 |
| 变更侵入性 | 9/10 | ~50行改动，涟漪分析完整，侵入性极低 |
| 生产就绪度 | 7/10 | P5 未闭环，并发场景未定义 |

### 🎯 最终审计结论

#### 🟡 有条件批准 (Conditional Approve)

**批准前提**：必须在合入前完成以下 **2 项 Must-Fix**：

1.  **并发安全补全**: 在 `reset_collection` 入口添加排他锁机制，或在文档/注释中明确声明“此操作仅限停机维护窗口执行”，并在代码中添加运行时环境检查（如检测 active_connections > 0 时拒绝执行）。
2.  **P5 闭环**: 提交 `safe_count` 验证代码片段及测试用例，证明 rebuild 后数据计数准确。

**修正后无需重审**：上述两项修复属于局部防御性增强，不改变核心架构，修复后可由 Tech Lead 直接 Code Review 合入。

**拒绝红线**（若出现以下情况则直接 Reject）：
-   发现 rename 操作实际跨越了文件系统边界
-   psutil 降级路径在测试中被证实会抛出未捕获异常导致服务崩溃
-   无法提供任何形式的数据完整性校验手段

---

### 📋 给 DOER 的行动清单

```markdown
- [ ] [Must] 扩展 psutil 异常捕获: except (ImportError, OSError)
- [ ] [Must] 添加 reset 操作并发保护（锁 or 运行时检查）
- [ ] [Must] 实现并测试 safe_count 验证逻辑
- [ ] [Should] 启动时扫描清理孤儿 bak 目录
- [ ] [Should] checkpoint 持久化支持断点续传
- [ ] [Nice] rename 前校验 st_dev 一致性
```

> **审计员备注**: v2 相比 v1 已有显著改进，rename 软删和生成器契约修复方向正确。当前剩余风险主要集中在**运维边界条件**而非核心逻辑，修复成本可控。建议在下次版本迭代中将“向量库热重置”纳入集成测试矩阵。