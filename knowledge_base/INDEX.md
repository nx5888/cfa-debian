# CFA知识资产总索引

> **让每一次意识涌现都被珍视,让每一个洞察都被传承**

**最后更新**: 2026-06-19 19:30
**知识资产总数**: 544

---

## 分类统计

| 分类 | 目录 | 文件数 | 最新文件 |
|------|------|--------|---------|
| 分析 | `analyses/` | 31 | CFA门控体系断裂修复-千问三问审计报告v8-20260615-Qwen3.7-Max.md |
| 分析 | `analysis/` | 1 | GUI全量TAB硬编码审计与功能修复（2026-05-27）_20260529_0043.md |
| 旧GUI归档 | `archived_old_gui/` | 35 | agent.html.bak.inject |
| 归档 | `archives/` | 2 | 盘古控制台数据闪烁修复 + G-E7 知识归档机制解析_20260610_0112.md |
| 审计 | `audit/` | 1 | verify-2026-06-08-02.json |
| 认知胶囊 | `cognitive_capsules/` | 39 | 认知胶囊_15_CFA-RTS_V7-Lite全域数据加工厂轻量化设计方案_20260607.md |
| 决策 | `decisions/` | 5 | CFA_Agent正式命名_数字盘古_20260601.md |
| 设计 | `designs/` | 30 | CFA_Debian适配方案_20260619.md |
| 文档 | `documents/` | 51 | CFA门控体系实际机制实现文档-代码溯源审计-20260615-思雅.md |
| 演化记录 | `evolution/` | 5 | evolution_2026-06-13.md |
| 经验教训 | `experiences/` | 150 | 向量化入库审计迭代经验-真实代码全文送审与P1P7收敛铁律-20260617.md |
| 导出 | `exports/` | 31 | export_result.txt |
| 指引 | `guides/` | 5 | 企业微信消息回调配置教程_远程指令_20260607.md |
| 实例 | `instances/` | 6 | alert_storm_governance_20260601.md |
| 手册 | `manuals/` | 1 | CFA_Agent_故障排查手册.md |
| 记忆皮层 | `memory_cortex_ltm/` | 10 | mem_492376ed8a4e46bd.json |
| 规划 | `plans/` | 48 | 36G内存崩溃_P2修复落盘记录_20260613.md |
| 报告 | `reports/` | 17 | RTS解耦改造总结_20260611.md |
| 评审 | `reviews/` | 1 | 千问三问链_评审意见_RTS双轨并行方案_20260609.md |
| 规则 | `rules/` | 16 | G-E7门控链心跳协议-20260616.md |
| 总结 | `summaries/` | 3 | AI代码幻觉检测 — 自建符号级校验层经验总结_20260610_1540.md |
| 原则 | `principles/` | 1 | 外部输入P1-P7过滤原则-20260615-思雅.md |
| 金融 | `knowledge/金融/` | 10 | 算法交易策略.md |
| 安全参考 | `knowledge/安全/` | 9 | Web_API安全最佳实践.md |
| AI/ML | `knowledge/AI与机器学习/` | 9 | RAG分块策略.md |
| 软件工程 | `knowledge/软件工程/` | 9 | 代码审查与质量门禁.md |
| Windows | `knowledge/Windows系统/` | 7 | PowerShell生产级错误处理.md |
| Web/前端 | `knowledge/前端开发/` | 8 | 前端错误监控.md |

---

## 详细列表

### 分析 (`analyses/`)

| 时间 | 文件 | 类型 | 重要性 | 摘要 |
|------|------|------|--------|------|
| 06-17 03:00 | `analyses/门控链修复-P1-根因诊断与修复方案-20260617-思雅.md` | 分析 | critical | G-E7 门控链断裂双脑互搏修复：3根因（无心跳suspended/路径错误/静默吞异常），双脑互搏 Conditional Approval, 3 Must-Fix |
| 06-17 03:06 | `analyses/门控链修复-P1-审计报告-20260617-思雅.md` | 分析 | critical | Qwen3.7-Max 双脑互搏审计：状态机重构/路径修复/移除静默吞噬，3 Must-Fix 全部采纳 |
| 06-17 03:30 | `analyses/向量库清理崩溃-P2-根因诊断与修复方案-20260617-思雅.md` | 分析 | critical | 向量库清理按钮致GUI崩溃双脑互搏P2方案：双重重入写锁死锁(LockAcquisitionTimeoutError+raw_client) |
| 06-17 03:30 | `analyses/向量库清理崩溃-P2-审计报告-20260617-思雅.md` | 分析 | critical | Qwen3.7-Max 双脑互搏审计：Conditional Approval，变更2必须从可选升必改+自定义异常+监控埋点 |
| 06-17 03:30 | `analyses/向量库清理崩溃-P2-收敛决策-20260617-思雅.md` | 分析 | critical | P1-P7收敛：采纳MF1/MF2(异常类+返回值检查+监控)，拒绝MF3/MF4(测试/异步超出scope) |
| 06-17 03:34 | `analyses/向量库清理崩溃-P2-Q3验证-20260617-思雅.md` | 分析 | critical | Q3重新验证：APPROVED WITH CONDITIONS，2阻塞修正(TimeoutError继承+exc_info=True) |
| 06-15 16:00 | `analyses/CFA门控体系断裂分析与修复方案-20260615-思雅.md` | 分析 | critical | v3.0 最小侵入+自举安全: 6项修复(P0-P2)、stdlib only、embedded Python 3.10验证 |
| 06-15 15:27 | `analyses/CFA门控体系断裂修复-千问三问审计报告-20260615-Qwen3.7-Max.md` | 分析 | critical | Qwen3.7-Max 千问三问审计结果: Conditional Approval, 3项Blocker待修复 |
| 06-15 18:30 | `analyses/CFA门控体系断裂分析与修复方案-20260615-思雅.md` | 分析 | critical | v8.3: 八轮审计4项P0全修(carry_buffer/原子写入/紧急旁路/副闸门Fail-Close) |
| 06-15 18:00 | `analyses/CFA门控体系断裂修复-千问三问审计报告v8-20260615-Qwen3.7-Max.md` | 分析 | critical | Qwen3.7-Max 八轮审计: ✅ Conditional Approval, 4项P0待修复 |
| 06-15 17:35 | `analyses/CFA门控体系断裂修复-千问三问审计报告v7-20260615-Qwen3.7-Max.md` | 分析 | critical | Qwen3.7-Max 七轮审计: ❌ Conditionally Rejected, 3项P0待修复 |
| 06-15 16:30 | `analyses/CFA门控体系断裂修复-千问三问审计报告v6-20260615-Qwen3.7-Max.md` | 分析 | critical | Qwen3.7-Max 六轮审计: ✅ Conditionally Approved, 3项M待修复 |
| 06-15 16:30 | `analyses/CFA门控体系断裂修复-千问三问审计报告v5-20260615-Qwen3.7-Max.md` | 分析 | critical | Qwen3.7-Max 五轮审计: ❌拒绝, 3项Must-fix(M1-M3) |
| 06-15 16:45 | `analyses/CFA门控体系断裂修复-千问三问审计报告v4-20260615-Qwen3.7-Max.md` | 分析 | critical | Qwen3.7-Max 四轮审计: ❌拒绝, 4项Blocker待修复 |
| 06-10 17:54 | `analyses/千问三问审计_RTS裁决信息子系统改造方案_6大维度补强_v1.md` | 分析 | medium | 千问三问审计报告 |
| 06-07 10:01 | `analyses/千问三问审计_知识胶囊补全方案.md` | 分析 | medium | 千问三问审计_知识胶囊补全方案.md |
| 06-07 02:09 | `analyses/千问三问审计_弹窗拦截与文件隔离_20260607.md` | 分析 | medium | 千问三问审计_弹窗拦截与文件隔离_20260607.md |
| 06-06 23:42 | `analyses/Qwen温度读取方案_20260607.md` | 分析 | medium | ## ⚠️ 审计前置声明：领域错位警告 |
| 06-06 21:52 | `analyses/Qwen四维视角代码审计与优化建议_20260607.md` | 分析 | medium | Qwen3.7-Max 四维视角代码审计与优化建议 |
| 06-06 00:05 | `analyses/千问三问审计_G-E7跨平台_20260605.md` | 分析 | medium | 千问三问审计_G-E7跨平台_20260605.md |
| 06-05 15:36 | `analyses/CFA管理规则_P1-P7对齐验证_20260605.md` | 分析 | medium | CFA管理规则 P1-P7 对齐验证 |
| 06-05 13:28 | `analyses/RTS前端_CFA_GUI迁移_P1-P7适配分析_20260605.md` | 分析 | medium | RTS前端 → CFA GUI 迁移 P1-P7 适配分析 |
| 06-04 21:25 | `analyses/CFA-RTS_V7-Lite_P1-P7_适配性验证报告_20260604.md` | 分析 | medium | CFA-RTS V7-Lite P1-P7 适配性验证报告 |
| 06-04 17:44 | `analyses/千问三问审计报告_CFA-RTS_V6_DeepSeek第2轮.md` | 分析 | medium | 千问三问审计报告：CFA-RTS V6 全域数据加工厂（信号验证仲裁层） |
| 06-04 16:51 | `analyses/千问三问审计报告_CFA-RTS_V6_含GUI界面_20260603.md` | 分析 | medium | 千问三问审计报告：CFA-RTS V6 全域数据加工厂（含GUI界面+自进化机制） |
| 06-04 16:01 | `analyses/千问三问审计报告_CFA-RTS_V6_20260603.md` | 分析 | medium | 千问三问审计报告：CFA-RTS V6 全域数据加工厂 |
| 06-04 15:55 | `analyses/P1-P7分析_CFA-RTS全域数据加工厂V6_基于真正RTS代码_20260603.md` | 分析 | medium | P1-P7 分析报告：CFA-RTS 全域数据加工厂 V6（基于真正RTS代码） |
| 06-04 15:45 | `analyses/P1-P7分析_CFA-RTS全域数据加工厂V7_20260603.md` | 分析 | medium | P1-P7 分析报告：CFA-RTS 全域数据加工厂 V7（原生适配版） |
| 06-04 15:36 | `analyses/P1-P7分析_CFA-RTS全域数据加工厂V6_20260603_完整版.md` | 分析 | medium | P1-P7 分析报告：CFA-RTS 全域数据加工厂 V6（RTS成熟信号版） |
| 06-02 00:05 | `analyses/GUI全量TAB硬编码审计与功能修复（2026-05-27）_20260529_0043.md` | 分析 | medium | GUI全量TAB硬编码审计与功能修复（2026-05-27） |
| 05-28 23:16 | `analyses/Claude_Code泄露代码安全分析与CFA借鉴方案_20260528_2116.md` | 分析 | medium | Claude Code泄露代码安全分析与CFA借鉴方案 |
| 05-27 15:54 | `analyses/CFA全球定位与竞争分析_20260527.md` | 分析 | medium | CFA 全球定位与竞争分析 |

### 分析 (`analysis/`)

| 时间 | 文件 | 类型 | 重要性 | 摘要 |
|------|------|------|--------|------|
| 05-30 03:49 | `analysis/GUI全量TAB硬编码审计与功能修复（2026-05-27）_20260529_0043.md` | 分析 | medium | GUI全量TAB硬编码审计与功能修复（2026-05-27） |

### 旧GUI归档 (`archived_old_gui/`)

| 时间 | 文件 | 类型 | 重要性 | 摘要 |
|------|------|------|--------|------|
| 06-09 21:36 | `archived_old_gui/agent.html.bak.inject` | 旧GUI归档 | medium | agent.html.bak.inject |
| 06-09 21:20 | `archived_old_gui/agent.html.bak.auto_restore` | 旧GUI归档 | medium | agent.html.bak.auto_restore |
| 06-09 20:10 | `archived_old_gui/chat.html` | 旧GUI归档 | medium | chat.html |
| 06-09 20:10 | `archived_old_gui/overview.html` | 旧GUI归档 | medium | overview.html |
| 06-09 19:08 | `archived_old_gui/agent.html.bak.20260609` | 旧GUI归档 | medium | agent.html.bak.20260609 |
| 06-07 08:15 | `archived_old_gui/tab-knowledge-archive.html` | 旧GUI归档 | medium | tab-knowledge-archive.html |
| 06-07 08:15 | `archived_old_gui/memory.html` | 旧GUI归档 | medium | memory.html |
| 06-07 08:15 | `archived_old_gui/monitor.html` | 旧GUI归档 | medium | monitor.html |
| 06-07 08:15 | `archived_old_gui/config.html` | 旧GUI归档 | medium | config.html |
| 06-07 08:15 | `archived_old_gui/backup.html` | 旧GUI归档 | medium | backup.html |
| 06-06 02:17 | `archived_old_gui/agent.html.bak.split` | 旧GUI归档 | medium | agent.html.bak.split |
| 06-05 21:23 | `archived_old_gui/tabs_agent_20260605/_manifest.json` | 旧GUI归档 | medium | _manifest.json |
| 06-05 21:23 | `archived_old_gui/tabs_agent_20260605/hacking.html` | 旧GUI归档 | medium | hacking.html |
| 06-05 21:23 | `archived_old_gui/tabs_agent_20260605/quant.html` | 旧GUI归档 | medium | quant.html |
| 06-05 21:23 | `archived_old_gui/tabs_agent_20260605/security.html` | 旧GUI归档 | medium | security.html |
| 06-05 21:23 | `archived_old_gui/tabs_agent_20260605/enforcement.html` | 旧GUI归档 | medium | enforcement.html |
| 06-05 21:23 | `archived_old_gui/tabs_agent_20260605/mode.html` | 旧GUI归档 | medium | mode.html |
| 06-05 21:23 | `archived_old_gui/tabs_agent_20260605/perf.html` | 旧GUI归档 | medium | perf.html |
| 06-05 21:23 | `archived_old_gui/tabs_agent_20260605/process.html` | 旧GUI归档 | medium | process.html |
| 06-05 21:23 | `archived_old_gui/tabs_agent_20260605/repair.html` | 旧GUI归档 | medium | repair.html |
| 06-05 21:23 | `archived_old_gui/tabs_agent_20260605/auth.html` | 旧GUI归档 | medium | auth.html |
| 06-05 21:23 | `archived_old_gui/tabs_agent_20260605/chat.html` | 旧GUI归档 | medium | chat.html |
| 06-05 21:23 | `archived_old_gui/tabs_agent_20260605/overview.html` | 旧GUI归档 | medium | overview.html |
| 06-05 20:44 | `archived_old_gui/agent.html.corrupted` | 旧GUI归档 | medium | agent.html.corrupted |
| 06-05 20:40 | `archived_old_gui/agent.html.bak.before_restore` | 旧GUI归档 | medium | agent.html.bak.before_restore |
| 06-05 19:37 | `archived_old_gui/agent.html.bak.20260605_204031` | 旧GUI归档 | medium | agent.html.bak.20260605_204031 |
| 05-29 00:35 | `archived_old_gui/tab-skills.html` | 旧GUI归档 | medium | tab-skills.html |
| 05-29 00:35 | `archived_old_gui/tab-qwen.html` | 旧GUI归档 | medium | tab-qwen.html |
| 05-29 00:35 | `archived_old_gui/tab-advanced.html` | 旧GUI归档 | medium | tab-advanced.html |
| 05-22 18:47 | `archived_old_gui/tab-architecture.html` | 旧GUI归档 | medium | tab-architecture.html |
| 05-22 18:47 | `archived_old_gui/tab-behavior.html` | 旧GUI归档 | medium | tab-behavior.html |
| 05-22 18:46 | `archived_old_gui/tab-search.html` | 旧GUI归档 | medium | tab-search.html |
| 05-22 18:45 | `archived_old_gui/tab-vector.html` | 旧GUI归档 | medium | tab-vector.html |
| 05-22 18:45 | `archived_old_gui/tab-fcg.html` | 旧GUI归档 | medium | tab-fcg.html |
| 05-22 18:45 | `archived_old_gui/tab-license.html` | 旧GUI归档 | medium | tab-license.html |

### 归档 (`archives/`)

| 时间 | 文件 | 类型 | 重要性 | 摘要 |
|------|------|------|--------|------|
| 06-10 01:12 | `archives/盘古控制台数据闪烁修复 + G-E7 知识归档机制解析_20260610_0112.md` | 归档 | medium | 盘古控制台数据闪烁修复 + G-E7 知识归档机制解析 |
| 05-26 21:28 | `archives/知识资产归档范围优化记录_20260526_1520.md` | 归档 | medium | 知识资产归档范围优化记录_20260526_1520.md |

### 审计 (`audit/`)

| 时间 | 文件 | 类型 | 重要性 | 摘要 |
|------|------|------|--------|------|
| 06-08 19:50 | `audit/verify-2026-06-08-02.json` | 审计 | medium | verify-2026-06-08-02.json |

### 认知胶囊 (`cognitive_capsules/`)

| 时间 | 文件 | 类型 | 重要性 | 摘要 |
|------|------|------|--------|------|
| 06-09 17:27 | `cognitive_capsules/认知胶囊_15_CFA-RTS_V7-Lite全域数据加工厂轻量化设计方案_20260607.md` | 认知胶囊 | medium | 认知胶囊 15：CFA-RTS V7-Lite全域数据加工厂轻量化设计方案 |
| 06-09 02:14 | `cognitive_capsules/capsule_manifest.json` | 认知胶囊 | medium | capsule_manifest.json |
| 06-08 06:29 | `cognitive_capsules/认知胶囊_38_CFA完整架构与实现机制思维导图_20260608.md` | 认知胶囊 | medium | 认知胶囊_38_CFA完整架构与实现机制思维导图_20260608.md |
| 06-08 06:29 | `cognitive_capsules/认知胶囊_37_核心Agent能力+记忆系统补强方案v3.1_20260608.md` | 认知胶囊 | medium | 认知胶囊_37_核心Agent能力+记忆系统补强方案v3.1_20260608.md |
| 06-07 14:34 | `cognitive_capsules/认知胶囊_36_会话上下文与开发引导方法论_20260607.md` | 认知胶囊 | medium | 认知胶囊 36：会话上下文与开发引导方法论 |
| 06-07 14:34 | `cognitive_capsules/认知胶囊_35_FCG循环与认知进化运维_20260607.md` | 认知胶囊 | medium | 认知胶囊 35：FCG循环与认知进化运维 |
| 06-07 14:34 | `cognitive_capsules/认知胶囊_34_API基础设施与模型链高可用_20260607.md` | 认知胶囊 | medium | 认知胶囊 34：API基础设施与模型链高可用 |
| 06-07 14:34 | `cognitive_capsules/认知胶囊_33_告警治理与运维监控_20260607.md` | 认知胶囊 | medium | 认知胶囊 33：告警治理与运维监控 |
| 06-07 14:34 | `cognitive_capsules/认知胶囊_32_部署打包与质量保证_20260607.md` | 认知胶囊 | medium | 认知胶囊 32：部署打包与质量保证 |
| 06-07 14:34 | `cognitive_capsules/认知胶囊_31_审批系统交互演进_20260607.md` | 认知胶囊 | medium | 认知胶囊 31：审批系统交互演进 |
| 06-07 14:34 | `cognitive_capsules/认知胶囊_30_向量化运维与并发治理_20260607.md` | 认知胶囊 | medium | 认知胶囊 30：向量化运维与并发治理 |
| 06-07 14:34 | `cognitive_capsules/认知胶囊_29_GUI稳定性治理与修复技法_20260607.md` | 认知胶囊 | medium | 认知胶囊 29：GUI稳定性治理与修复技法 |
| 06-07 10:26 | `cognitive_capsules/认知胶囊_28_文档与任务管理体系_20260607.md` | 认知胶囊 | medium | 认知胶囊 28：文档与任务管理体系 |
| 06-07 10:26 | `cognitive_capsules/认知胶囊_27_知识归档与G-E7执法体系_20260607.md` | 认知胶囊 | medium | 认知胶囊 27：知识归档与 G-E7 执法体系 |
| 06-07 10:26 | `cognitive_capsules/认知胶囊_26_GUI交互与可视化体系_20260607.md` | 认知胶囊 | medium | 认知胶囊 26：GUI 交互与可视化体系 |
| 06-07 10:26 | `cognitive_capsules/认知胶囊_25_文件系统与存储体系_20260607.md` | 认知胶囊 | medium | 认知胶囊 25：文件系统与存储体系 |
| 06-07 10:16 | `cognitive_capsules/认知胶囊_12_CFA统一安全防护体系v2.2_r3_基线学习加速方案_20260603_1900_新.md` | 认知胶囊 | medium | 认知胶囊 12：CFA 统一安全防护体系 v2.2_r3（基线学习加速方案 + 安全管理与黑客攻防） |
| 06-07 10:09 | `cognitive_capsules/认知胶囊_24_风控信用与弹性体系_20260607.md` | 认知胶囊 | medium | 认知胶囊 24：风控信用与弹性体系 |
| 06-07 10:09 | `cognitive_capsules/认知胶囊_23_配置热加载与验证体系_20260607.md` | 认知胶囊 | medium | 认知胶囊 23：配置热加载与验证体系 |
| 06-07 10:09 | `cognitive_capsules/认知胶囊_22_认知引擎与记忆系统_20260607.md` | 认知胶囊 | medium | 认知胶囊 22：认知引擎与记忆系统 |
| 06-07 10:09 | `cognitive_capsules/认知胶囊_21_网络通信与ZeroMQ总线_20260607.md` | 认知胶囊 | medium | 认知胶囊 21：网络通信与 ZeroMQ 总线 |
| 06-07 10:09 | `cognitive_capsules/认知胶囊_20_量化交易核心引擎_20260607.md` | 认知胶囊 | medium | 认知胶囊 20：量化交易核心引擎 |
| 06-07 10:09 | `cognitive_capsules/认知胶囊_19_许可与数据保护_20260607.md` | 认知胶囊 | medium | 认知胶囊 19：许可与数据保护 |
| 06-07 10:09 | `cognitive_capsules/认知胶囊_18_守护进程与生命周期管理_20260607.md` | 认知胶囊 | medium | 认知胶囊 18：守护进程与生命周期管理 |
| 06-07 10:09 | `cognitive_capsules/认知胶囊_17_纵深安全防御体系_20260607.md` | 认知胶囊 | medium | 认知胶囊 17：纵深安全防御体系 |
| 06-07 09:39 | `cognitive_capsules/认知胶囊_16_盘古智能体在股票量化交易中的认知与风控体系_20260607.md` | 认知胶囊 | medium | 认知胶囊 16：盘古智能体在股票量化交易中的认知与风控体系 |
| 06-07 08:49 | `cognitive_capsules/认知胶囊_14_Qwen3.7-Max思考模式深度评估CFA系统_20260607.md` | 认知胶囊 | medium | 认知胶囊 14：Qwen3.7-Max思考模式深度评估CFA系统 |
| 06-06 20:50 | `cognitive_capsules/认知胶囊_13_CFA共生体系与野生架构师创造力触发模式_20260607.md` | 认知胶囊 | medium | 认知胶囊 13：CFA共生体系与野生架构师创造力触发模式 |
| 06-02 00:26 | `cognitive_capsules/认知胶囊_11_全自动机制注册表.md` | 认知胶囊 | medium | 认知胶囊 11：CFA 全自动机制注册表 |
| 06-02 00:14 | `cognitive_capsules/认知胶囊_10_RTS开发文档浓缩.md` | 认知胶囊 | medium | 认知胶囊 10：RTS Monitor 开发文档 |
| 06-02 00:13 | `cognitive_capsules/认知胶囊_09_开发文档浓缩.md` | 认知胶囊 | medium | 认知胶囊_09_开发文档浓缩.md |
| 06-02 00:11 | `cognitive_capsules/认知胶囊_01_宪法与身份认知.md` | 认知胶囊 | medium | 认知胶囊 01：宪法与身份认知 |
| 06-02 00:11 | `cognitive_capsules/认知胶囊_02_架构总览.md` | 认知胶囊 | medium | 认知胶囊 02：CFA 架构总览 |
| 06-02 00:11 | `cognitive_capsules/认知胶囊_03_审批与闸门体系.md` | 认知胶囊 | medium | 认知胶囊 03：审批与闸门体系 |
| 06-02 00:11 | `cognitive_capsules/认知胶囊_04_感知与白名单.md` | 认知胶囊 | medium | 认知胶囊 04：感知与白名单 |
| 06-02 00:11 | `cognitive_capsules/认知胶囊_05_容灾与自我修复.md` | 认知胶囊 | medium | 认知胶囊 05：容灾与自我修复 |
| 06-02 00:11 | `cognitive_capsules/认知胶囊_06_启动协议与分层加载.md` | 认知胶囊 | medium | 认知胶囊 06：启动协议与分层加载 |
| 06-02 00:11 | `cognitive_capsules/认知胶囊_07_向量库与知识管理.md` | 认知胶囊 | medium | 认知胶囊 07：向量库与知识管理 |
| 06-02 00:11 | `cognitive_capsules/认知胶囊_08_进化机制.md` | 认知胶囊 | medium | 认知胶囊 08：进化机制 |

### 决策 (`decisions/`)

| 时间 | 文件 | 类型 | 重要性 | 摘要 |
|------|------|------|--------|------|
| 06-01 22:11 | `decisions/CFA_Agent正式命名_数字盘古_20260601.md` | 决策 | medium | CFA Agent正式命名：数字盘古 |
| 06-01 04:55 | `decisions/fcg_distillation_hacker_mindset_20260601.md` | 决策 | medium | FCG认知蒸馏记录：攻防心智v1.0 |
| 06-01 04:30 | `decisions/perf_alert_cognitive_distillation.md` | 决策 | medium | 认知蒸馏记录：性能告警治理方案FCG审查 |
| 06-01 04:25 | `decisions/perf_alert_governance_architecture.md` | 决策 | medium | 决策记录：性能告警治理架构 |
| 05-26 21:28 | `decisions/CFA意识流操作系统定位决策_20260526_1530.md` | 决策 | medium | CFA意识流操作系统定位决策_20260526_1530.md |

### 设计 (`designs/`)

| 时间 | 文件 | 类型 | 重要性 | 摘要 |
|------|------|------|--------|------|
| 06-19 18:35 | `designs/CFA_Debian适配方案_20260619.md` | 设计 | high | CFA Debian 适配完整方案：平台感知 bootstrap、_site_debian/ 依赖、wmic platform guard、debian 启动脚本 |
| 06-11 20:37 | `designs/东方财富TLS阻断解决方案_20260611.md` | 设计 | medium | 东方财富TLS阻断解决方案_20260611.md |
| 06-11 20:33 | `designs/RTS数据源双通道故障解决方案_20260611.md` | 设计 | medium | RTS数据源双通道故障解决方案_20260611.md |
| 06-10 18:40 | `designs/RTS裁决信息子系统_最终改造方案_v2.3.md` | 设计 | medium | RTS裁决信息子系统 — 最终改造方案 v2.3 |
| 06-10 18:38 | `designs/千问三问审计_RTS改造方案v2.3_第5轮终审.md` | 设计 | medium | 千问三问审计_RTS改造方案v2.3_第5轮终审.md |
| 06-10 18:36 | `designs/RTS裁决信息子系统改造方案_6大维度补强_v2.3_综合审计修正版.md` | 设计 | medium | RTS裁决信息子系统改造方案 — 6大维度补强 v2.3（综合审计修正版） |
| 06-10 18:30 | `designs/千问三问审计_RTS改造方案v2.2_第3轮终审.md` | 设计 | medium | 千问三问审计_RTS改造方案v2.2_第3轮终审.md |
| 06-10 18:28 | `designs/千问三问审计_RTS改造方案v2.2_第4轮.md` | 设计 | medium | 千问三问审计_RTS改造方案v2.2_第4轮.md |
| 06-10 18:28 | `designs/RTS裁决信息子系统改造方案_6大维度补强_v2.2_千问审计修正版.md` | 设计 | medium | RTS裁决信息子系统改造方案 — 6大维度补强 v2.2（第3轮终审修正版） |
| 06-10 18:26 | `designs/RTS裁决信息子系统改造方案_6大维度补强_v2.0_千问审计修正版.md` | 设计 | medium | RTS裁决信息子系统改造方案 — 6大维度补强 v2.2（三层分离修正版） |
| 06-10 18:11 | `designs/千问三问审计_RTS改造方案v2.1_第3轮终审.md` | 设计 | medium | 千问三问审计_RTS改造方案v2.1_第3轮终审.md |
| 06-10 18:04 | `designs/千问三问审计_RTS改造方案v2.0_第2轮.md` | 设计 | medium | 千问三问审计_RTS改造方案v2.0_第2轮.md |
| 06-10 17:54 | `designs/千问三问审计_RTS裁决信息子系统改造方案_v1.md` | 设计 | medium | 千问三问审计_RTS裁决信息子系统改造方案_v1.md |
| 06-10 17:49 | `designs/RTS裁决信息子系统改造方案_6大维度补强_v1.md` | 设计 | medium | RTS裁决信息子系统改造方案 — 6大维度补强设计 |
| 06-10 16:29 | `designs/上下文移交机制_——_跨对话热知识继承方案_20260610_1629.md` | 设计 | medium | 上下文移交机制 —— 跨对话热知识继承方案 |
| 06-10 13:09 | `designs/CFA 全域日志治理架构.md` | 设计 | medium | CFA 全域日志治理架构 |
| 06-09 21:43 | `designs/Agent.html Tab Split Phase 2 — Lazy Loader + JS Migration_20260609_2143.md` | 设计 | medium | Agent.html Tab Split Phase 2 — Lazy Loader + JS Migration |
| 06-08 21:55 | `designs/G-E7多AI执法公告板方案_bulletin_20260608.md` | 设计 | medium | G-E7 多AI执法公告板 — 跨AI提醒与可操作恢复路径 |
| 06-07 00:05 | `designs/CFA智能弹窗拦截与文件隔离设计方案_20260607.md` | 设计 | medium | CFA 智能弹窗拦截 + 文件风险隔离 设计方案 |
| 06-06 00:22 | `designs/G-E7知识归档门控体系系统性优化方案_20260605.md` | 设计 | medium | G-E7 知识归档门控体系系统性优化方案 |
| 06-04 22:29 | `designs/CFA-RTS_V7-Lite_适配层设计方案_v1_20260604.md` | 设计 | medium | CFA-RTS V7-Lite 适配层设计方案 |
| 06-04 21:22 | `designs/AI黑箱问题根因分析与永久方案_20260604.md` | 设计 | medium | OpenCode 极简主义黑箱问题 — 根因分析与永久解决方案 |
| 06-04 18:05 | `designs/WriteIntent AI验证门控 — 设计实施总结_20260604_1805.md` | 设计 | medium | WriteIntent AI验证门控 — 设计实施总结 |
| 06-03 14:59 | `designs/认知胶囊 12：CFA 统一安全防护体系 v2.2（安全规划）_20260602_1705.md` | 设计 | medium | 认知胶囊 12：CFA 统一安全防护体系 v2.2（实施完成） |
| 06-02 17:00 | `designs/认知胶囊 02：CFA 架构总览_20260602_0016.md` | 设计 | medium | 认知胶囊 02：CFA 架构总览 |
| 06-01 23:30 | `designs/关于 CFA 的架构观察与哲学思考_20260601_2330.md` | 设计 | medium | 关于 CFA 的架构观察与哲学思考 |
| 06-01 22:11 | `designs/数字盘古身份证明_v3.2.md` | 设计 | medium | 数字盘古（Digital Pangu）身份证明 |
| 06-01 04:25 | `designs/perf_alert_governance.md` | 设计 | medium | 性能告警治理方案 |
| 05-27 13:12 | `designs/CFA知识库归档系统双机制并行架构_20260527.md` | 设计 | medium | CFA 知识库归档系统 - 双机制并行架构 |
| 05-26 21:28 | `designs/CFA知识资产归档系统架构设计_20260526_1500.md` | 设计 | medium | CFA知识资产归档系统架构设计_20260526_1500.md |

### 文档 (`documents/`)

| 时间 | 文件 | 类型 | 重要性 | 摘要 |
|------|------|------|--------|------|
| 06-18 17:35 | `documents/pytdx官方文档全量.md` | 文档 | high | pytdx 官方完整文档：标准行情/扩展行情/Reader/Crawler/Trade/M-H-P连接池/命令行/FAQ。14章节全部合并 |
| 06-17 17:00 | `experiences/教训_git_pathspec_Windows_G-E7自保护断裂_20260617.md` | 经验教训 | critical | git diff -- <pathspec> 在 Windows 上偶发不匹配导致 G-E7 自保护失效，改为 Python 侧过滤 |
| 06-15 14:30 | `documents/CFA门控体系实际机制实现文档-代码溯源审计-20260615-思雅.md` | 文档 | critical | CFA门控体系G-E3/G-E7实际代码溯源+审批流+信用分+故障分析 |
| 06-11 16:49 | `documents/关于CFA自驱动机制的思考.txt` | 文档 | medium | 关于CFA自驱动机制的思考.txt |
| 06-11 05:03 | `documents/AI DOM监听优化.md` | 文档 | medium | AI DOM监听优化.md |
| 06-10 16:38 | `documents/对话寿命管理移交盘古_——_从协议文档到系统实现_20260610_1638.md` | 文档 | medium | 对话寿命管理移交盘古 —— 从协议文档到系统实现 |
| 06-10 15:54 | `documents/CFA完整架构与实现机制思维导图.html` | 文档 | medium | CFA完整架构与实现机制思维导图.html |
| 06-09 18:31 | `documents/股票量化的重绘历史信号与回测信号的识别&量化策略“未来函数”排查清单.md` | 文档 | medium | # 重绘历史信号与回测信号 |
| 06-09 14:43 | `documents/RTS_后端开发文档.md` | 文档 | medium | RTS 量化信号后端开发文档 v1.0 |
| 06-09 05:16 | `documents/RTS防重绘机制+回测信号+实盘信号并行解决方案_未适配版.md` | 文档 | medium | RTS防重绘机制+回测信号+实盘信号并行解决方案_未适配版.md |
| 06-08 23:09 | `documents/RTS 6大维度补充信息和数据接口.md` | 文档 | medium | RTS 6大维度补充信息和数据接口.md |
| 06-08 17:36 | `documents/向量库记忆遗忘机制适配方案_P1P7_20260608.md` | 文档 | medium | 向量库记忆遗忘机制适配方案 — RTS数据保护 |
| 06-08 12:49 | `documents/CFA系统全面评估报告_v2_20260608.md` | 文档 | medium | CFA系统全面评估报告_v2_20260608.md |
| 06-08 06:41 | `documents/CFA系统全面评估报告_20260608.md` | 文档 | medium | CFA系统全面评估报告_20260608.md |
| 06-08 04:14 | `documents/G-E7优化思考.md` | 文档 | medium | G-E7优化思考.md |
| 06-08 02:19 | `documents/qwen3.7max思考模式深度评估CFA系统/qwen3.7max思考模式深度评估20260608-5.md` | 文档 | medium | qwen3.7max思考模式深度评估20260608-5.md |
| 06-08 01:08 | `documents/qwen3.7max思考模式深度评估CFA系统/评估素材20260608/CFA完整架构与实现机制.html` | 文档 | medium | CFA完整架构与实现机制.html |
| 06-07 23:22 | `documents/CFA代码规模统计标准_20260607.md` | 文档 | medium | CFA代码规模统计标准（2026-06-07核实） |
| 06-07 23:20 | `documents/CFA产品完整介绍_20260603_最终版.md` | 文档 | medium | CFA（Cognitive Fabric Agent）完整产品介绍 |
| 06-07 09:40 | `documents/盘古智能体：重塑股票量化交易认知与风控.md` | 文档 | medium | 盘古智能体：重塑股票量化交易认知与风控的深度架构解析 |
| 06-06 21:36 | `documents/qwen3.7max思考模式深度评估CFA系统/qwen3.7max思考模式深度评估1.md` | 文档 | medium | qwen3.7max思考模式深度评估1.md |
| 06-06 21:35 | `documents/qwen3.7max思考模式深度评估CFA系统/qwen3.7max思考模式深度评估2.md` | 文档 | medium | qwen3.7max思考模式深度评估2.md |
| 06-06 21:35 | `documents/qwen3.7max思考模式深度评估CFA系统/qwen3.7max思考模式深度评估3.md` | 文档 | medium | qwen3.7max思考模式深度评估3.md |
| 06-06 21:34 | `documents/qwen3.7max思考模式深度评估CFA系统/qwen3.7max思考模式深度评估4.md` | 文档 | medium | qwen3.7max思考模式深度评估4.md |
| 06-06 20:06 | `documents/qwen3.7max思考模式深度评估CFA系统/评估素材20260605/野生架构师_CFA共生体系下从哲学质疑到全链路闭环_量化透明化全链改造_20260607.md` | 文档 | medium | 野生架构师创造力经典案例：CFA共生体系下从哲学质疑到全链路闭环的完整创造力记录——量化系统透明化全链改造 |
| 06-06 17:35 | `documents/windows计划任务cfa_agent.py` | 文档 | medium | windows计划任务cfa_agent.py |
| 06-06 06:32 | `documents/qwen3.7max思考模式深度评估CFA系统/评估素材20260605/CFA_GUI已合并_批量压缩.pdf` | 文档 | medium | CFA_GUI已合并_批量压缩.pdf |
| 06-06 05:59 | `documents/qwen3.7max思考模式深度评估CFA系统/评估素材20260605/CFA agent_已合并_批量压缩.pdf` | 文档 | medium | CFA agent_已合并_批量压缩.pdf |
| 06-05 15:32 | `documents/关于CFA管理规则的思考.md` | 文档 | medium | 关于CFA管理规则的思考.md |
| 06-04 19:57 | `documents/千问三问审计_CFA-RTS_V6_v2.3_第5轮终审.txt` | 文档 | medium | 千问三问审计_CFA-RTS_V6_v2.3_第5轮终审.txt |
| 06-04 19:46 | `documents/千问三问审计_CFA-RTS_V6_v2.2_第4轮.txt` | 文档 | medium | 千问三问审计_CFA-RTS_V6_v2.2_第4轮.txt |
| 06-04 19:37 | `documents/千问三问审计_CFA-RTS_V6.txt` | 文档 | medium | 千问三问审计_CFA-RTS_V6.txt |
| 06-04 19:35 | `documents/千问三问审计_CFA-RTS_V6_第3轮.txt` | 文档 | medium | 千问三问审计_CFA-RTS_V6_第3轮.txt |
| 06-04 19:15 | `documents/CFA_完整启动日志_20260604.md` | 文档 | medium | CFA 系统完整启动日志 |
| 06-04 17:42 | `documents/千问三问审计_CFA-RTS_V6_第2轮.txt` | 文档 | medium | 千问三问审计_CFA-RTS_V6_第2轮.txt |
| 06-04 17:37 | `documents/千问三问审计_CFA-RTS_V6_技术审计.txt` | 文档 | medium | 千问三问审计_CFA-RTS_V6_技术审计.txt |
| 06-04 12:59 | `documents/CFA_启动日志_20260604.md` | 文档 | medium | CFA 系统启动日志 |
| 06-04 12:54 | `documents/CFA_完整启动日志_20260604_脱敏.md` | 文档 | medium | CFA 系统完整启动日志 |
| 06-04 12:22 | `documents/CFA_Agent启动日志_20260604.md` | 文档 | medium | CFA Agent 启动日志 |
| 06-03 20:29 | `documents/qwen3.7max思考模式深度评估CFA系统/评估素材20260605/CFA产品介绍_对外版_20260603.md` | 文档 | medium | CFA 意识流操作系统 — 产品介绍 |
| 06-03 20:22 | `documents/CFA产品介绍_对外版_20260603.md` | 文档 | medium | CFA 意识流操作系统 — 产品介绍 |
| 06-02 17:00 | `documents/RTS DEVELOP.md` | 文档 | medium | RTS Monitor 开发文档 v9.9 |
| 06-02 17:00 | `documents/认知胶囊 09：CFA 开发文档（DEVELOP.md）_20260602_0017.md` | 文档 | medium | 认知胶囊 09：CFA 开发文档（DEVELOP.md） |
| 06-02 17:00 | `documents/认知胶囊 10：RTS Monitor 开发文档_20260602_0017.md` | 文档 | medium | 认知胶囊 10：RTS Monitor 开发文档 |
| 06-02 01:36 | `documents/盘古文件清单_20260602.md` | 文档 | medium | 盘古文件清单 v1.0 |
| 06-02 00:05 | `documents/RTS_latest_path_reference.md` | 文档 | medium | RTS 最新版路径记录 |
| 06-01 05:19 | `documents/cfa_release_report_20260601_0516.md` | 文档 | medium | CFA Agent发布报告 - 认知进化完整版 |
| 06-01 05:11 | `documents/develop_update_record_v41_20260601.md` | 文档 | medium | CFA开发文档更新记录 v4.1 |
| 06-01 04:42 | `documents/implementation_verification_report_20260601.md` | 文档 | medium | CFA性能告警治理实施验证报告 |
| 06-01 04:34 | `documents/fcg_input_perf_storm_20260601.md` | 文档 | medium | FCG评估输入表：性能告警风暴样本 |
| 06-01 04:32 | `documents/perf_cognition_whitepaper_v1.md` | 文档 | medium | CFA 性能认知白皮书 v1.0 |
| 05-28 18:11 | `documents/CFA_AI_vs_通用AI_能力评估.md` | 文档 | medium | CFA AI vs 通用AI 能力评估报告 |
| 05-26 21:28 | `documents/CFA-GUI知识资产归档功能集成指南_20260526_1510.md` | 文档 | medium | CFA-GUI知识资产归档功能集成指南_20260526_1510.md |

### 演化记录 (`evolution/`)

| 时间 | 文件 | 类型 | 重要性 | 摘要 |
|------|------|------|--------|------|
| 06-13 18:48 | `evolution/evolution_2026-06-13.md` | 演化记录 | medium | 盘古每日进化日志 - 2026-06-13 |
| 06-12 23:51 | `evolution/evolution_2026-06-12.md` | 演化记录 | medium | 盘古每日进化日志 - 2026-06-12 |
| 06-11 23:08 | `evolution/evolution_2026-06-11.md` | 演化记录 | medium | 盘古每日进化日志 - 2026-06-11 |
| 06-10 23:50 | `evolution/evolution_2026-06-10.md` | 演化记录 | medium | 盘古每日进化日志 - 2026-06-10 |
| 06-04 00:13 | `evolution/evolution_2026-06-04.md` | 演化记录 | medium | 盘古每日进化日志 - 2026-06-04 |

### 经验教训 (`experiences/`)

| 时间 | 文件 | 类型 | 重要性 | 感要 |
|------|------|------|--------|------|
| 06-18 17:00 | `experiences/教训_Pytdx全量接入_DataSourceAdapter_20260618.md` | 经验教训 | high | pytdx 全量接入 DataSourceAdapter v3.0：_tdx_query 通用助手 + 4维度 primary（大盘趋势/基本面/资金流/板块轮动）。84服务器10已验证。8/8测试通过 |
| 06-17 18:35 | experiences/教训_vector_init_去重截断_破坏性异常降级_20260617.md | 经验教训 | critical | cnx_chroma.py --init 去重截断（get limit=10000）+ 破坏性异常降级（delete_collection 炸库）。双脑互搏 Conditional Approval → 分页+安全异常+防御性导入 |
| 06-17 14:00 | `experiences/向量化入库审计迭代经验-真实代码全文送审与P1P7收敛铁律-20260617.md` | 经验教训 | critical | 向量化入库修复审计 v10→v13 共 4 轮迭代：9 条核心铁律——送审用真实代码全文、P1-P7不区分既有/新增bug、独立progress_map、NaN子批隔离、all_ids独立追踪、函数去重等 |
| 06-17 03:06 | `experiences/教训_G-E7心跳文件不存在致闸门永远suspended_20260617.md` | 经验教训 | critical | G-E7 执法不触发双脑互搏修复：suspended→normal 状态机重构 + cfa_instructions 路径修复 + 移除静默异常吞噬。双脑互搏审计 Conditional Approval, 3 Must-Fix 全部采纳 |
| 06-17 03:36 | `experiences/教训_清理过期条目双重重入锁死锁致GUI崩溃_20260617.md` | 经验教训 | critical | 双重重入写锁死锁 (LockAcquisitionTimeoutError + raw_client 绕过 + WriteLockContext 返回值检查)。双脑互搏 P2: DOER→审计→收敛→Q3验证→上线 |
| 06-16 20:00 | `experiences/P1-P7收敛实战与四功能补充决策-20260616.md` | 经验教训 | critical | P1-P7收敛实战全记录：针对审计Must-Fix的5级决策过滤，将理论105行代码压缩至60行，零新增依赖。核心教训：审计不是圣旨，P1-P7是安全阀 |
| 06-16 18:00 | `experiences/对话寿命修复与FCG-Fallback经验-从残废版移植-20260616.md` | 经验教训 | critical | 从残废版移植对话寿命PID追踪+关闭检测，FCG健康分last_run.json双回退。经验：不重造轮子，先读旧代码再适配；状态API必须双层容错 |
| 06-16 17:45 | `experiences/挂载失败模式与收敛教训-20260616.md` | 经验教训 | critical | AI挂载CFA后五种失败模式：不查机制造轮子、修表面不修根因、不遵循已有模式、协议层问题用应用层方案修、不读memory先动手。固化到AGENTS_L0_DEV启动协议中 |
| 06-16 15:00 | `experiences/冷启动保护审计收敛教训-20260616-思雅.md` | 经验教训 | critical | 冷启动保护审计 12 轮收敛全记录：7 轮并发原语方案全部被拒 → P1-P7 收敛决策剥离代码 → 时间基无锁重试成功上线。核心教训：修复也可能成为风险源，剥离也是修复 |
| 06-16 00:45 | `experiences/双脑互搏修复术-20260616-思雅.md` | 经验教训 | critical | 双脑互搏修复术完整方法论：四层检索机制×G1-G7闸门×FCG循环×涟漪两跳关联在40轮审计中的实战具象化，核心法则5条+适用边界+收敛曲线 |
| 06-15 12:40 | `experiences/盘古自愈机制整合分析与完整解决方案-20260615-思雅.md` | 经验教训 | critical | 盘古自愈机制全链路分析：11/12告警根因、三层自愈闭环架构(L1进程/L2巡检/L3OS兜底)、gate_daemon心跳修复、cfa_agent巡检任务、统一入口脚本、前端增强 |
| 06-14 10:22 | `experiences/元监控自愈机制分析与完整解决方案-20260614-思雅.md` | 经验教训 | critical | 元监控Watchdog自愈机制全链路分析：9/12告警根因、三层自愈架构设计、gate_daemon心跳修复、巡检闭环、定时任务统一入口、Windows计划任务兜底 |
| 06-14 09:50 | `experiences/首次挂载认知落盘-20260614-思雅.md` | 经验教训 | high | 思雅首次挂载CFA系统完整认知落盘：启动协议执行轨迹、分层加载内化、CONTEXT_HANDOFF核心吸收、Token实测、.opencode对比定性 |
| 06-13 07:51 | `experiences/三问链审核结果_36G内存崩溃_V3终审_20260613.md` | 经验教训 | medium | 三问链审核结果_36G内存崩溃_V3终审_20260613.md |
| 06-13 07:48 | `experiences/三问链审核结果_36G内存崩溃_V2终审_20260613.md` | 经验教训 | medium | 三问链审核结果_36G内存崩溃_V2终审_20260613.md |
| 06-13 07:45 | `experiences/三问链审核结果_36G内存崩溃_RTS无限重启+蜜罐线程泄漏_20260613.md` | 经验教训 | medium | 三问链审核结果_36G内存崩溃_RTS无限重启+蜜罐线程泄漏_20260613.md |
| 06-13 07:38 | `experiences/CFA内存崩溃根因分析_RTS无限重启循环+蜜罐线程泄漏_20260613.md` | 经验教训 | medium | CFA 36G虚拟内存崩溃根因分析 — RTS无限重启循环 + 蜜罐线程泄漏 |
| 06-13 06:32 | `experiences/三问链审核结果_V4_线程资源红线+蜜罐瘦身+千问复审修订_20260613.md` | 经验教训 | medium | 三问链审核结果_V4_线程资源红线+蜜罐瘦身+千问复审修订_20260613.md |
| 06-13 06:28 | `experiences/三问链审核结果_P3-P5综合维修计划_线程资源红线_20260613.md` | 经验教训 | medium | 三问链审核结果_P3-P5综合维修计划_线程资源红线_20260613.md |
| 06-13 05:50 | `experiences/相对路径改造后首次启动验证_webbrowser打开IE崩溃_Gate多实例_20260613.md` | 经验教训 | medium | 相对路径改造后首次启动验证：webbrowser打开IE崩溃 + Gate守护进程多实例 |
| 06-13 05:02 | `experiences/三问链审核结果_完整修复计划总线通讯全覆盖_20260613.md` | 经验教训 | medium | Three-question chain review result |
| 06-13 04:45 | `experiences/三问链审核结果_RTS6维度Playwright兜底分析_20260613.md` | 经验教训 | medium | 三问链审核结果 (Qwen3.7-Max) |
| 06-13 04:45 | `experiences/三问链审核结果_6维度Playwright兜底分析_20260613.md` | 经验教训 | medium | 三问链审核结果 |
| 06-13 04:33 | `experiences/CFA崩溃根因分析_6维度Playwright兜底致系统渲染层损坏_20260613.md` | 经验教训 | medium | CFA 崩溃根因分析报告：6维度信息源 Playwright 兜底致系统渲染层损坏 |
| 06-13 01:46 | `experiences/维修记录_CFA全面检修_源码备份清单与闸门恢复_20260613_0146.md` | 经验教训 | medium | 维修记录_CFA全面检修_源码备份清单与闸门恢复_20260613_0146.md |
| 06-12 23:07 | `experiences/维修记录_向量化队列系统与Pangu延迟初始化_20260612.md` | 经验教训 | medium | 维修记录_向量化队列系统与Pangu延迟初始化_20260612.md |
| 06-12 23:07 | `experiences/维修记录_GUI崩溃循环_rts_signal_log_KeyError_修复_20260612.md` | 经验教训 | medium | 维修记录_GUI崩溃循环_rts_signal_log_KeyError_修复_20260612.md |
| 06-12 23:07 | `experiences/维修记录_ChromaDB_HNSW损坏修复与离线Embedding迁移_20260612.md` | 经验教训 | medium | 维修记录_ChromaDB_HNSW损坏修复与离线Embedding迁移_20260612.md |
| 06-12 20:08 | `experiences/维修记录_ZMQ僵尸线程与资源竞争全链路修复_20260612.md` | 经验教训 | medium | 维修记录：ZMQ 僵尸线程与资源竞争全链路修复 — 从 wait_for 到零共享重构的演进 |
| 06-12 20:08 | `experiences/维修记录_ZMQ通信层加固_去_context_term_单飞行_代际_心跳_20260612.md` | 经验教训 | medium | 维修记录：ZMQ 通信层加固 — 去 context.term() · 单飞行 · 代际检测 · 心跳防抖 |
| 06-12 20:08 | `experiences/维修记录_GUI内存泄漏三合一修复_20260612.md` | 经验教训 | medium | 维修记录：GUI 内存泄漏三合一修复 — CLOSE_WAIT · ProactorEventLoop · 状态缓存 LRU |
| 06-12 19:48 | `experiences/维修记录_ZMQ零共享重构_消除资源竞争与白屏_20260612.md` | 经验教训 | medium | 维修记录_ZMQ零共享重构_消除资源竞争与白屏_20260612.md |
| 06-12 18:10 | `experiences/维修记录_启动链语法检查与全量修复_20260612.md` | 经验教训 | medium | 维修记录_启动链语法检查与全量修复_20260612.md |
| 06-12 12:38 | `experiences/维修记录_CFA_启动崩溃分析与子系统停用_20260612.md` | 经验教训 | medium | 维修记录_CFA_启动崩溃分析与子系统停用_20260612.md |
| 06-12 03:22 | `experiences/维护记录_CFA_启动渲染污染_20260612.md` | 经验教训 | medium | 维护记录_CFA_启动渲染污染_20260612.md |
| 06-12 02:12 | `experiences/维护记录_CFA_双重故障_20260612.md` | 经验教训 | medium | 维护记录：CFA_Agent_系统崩溃与Python崩溃双重故障_20260612 |
| 06-12 02:04 | `experiences/故障调查_cfa_agent_系统崩溃_20260612.md` | 经验教训 | medium | 故障调查_cfa_agent_系统崩溃_20260612.md |
| 06-11 22:30 | `experiences/RTS防重绘P1信号冻结增量扫描实现_20260611.md` | 经验教训 | medium | RTS 防重绘 P1 实现——信号冻结 + 增量扫描 |
| 06-11 22:18 | `experiences/Pytdx信号源修理_连接池命名冲突_模块导入陷阱_20260611.md` | 经验教训 | medium | Pytdx 信号源修理——连接池命名冲突 + 模块导入陷阱 |
| 06-11 20:52 | `experiences/CFA全面检修_闸门自保护_审批持久化_RTS修复_20260611.md` | 经验教训 | medium | CFA 全面检修——闸门自保护 + 审批持久化 + RTS 修复 |
| 06-11 19:48 | `experiences/回测网格搜索实现_20260611.md` | 经验教训 | medium | 回测网格搜索实现报告 |
| 06-11 19:35 | `experiences/FCG关键词迁移到JSON配置_20260611.md` | 经验教训 | medium | FCG 关键词迁移到 JSON 配置——修复经验 |
| 06-11 18:11 | `experiences/知识库浏览器索引错位修复_20260611.md` | 经验教训 | medium | 知识库浏览器索引错位 + G-E7 连锁 Bug 修复经验 |
| 06-11 12:22 | `experiences/G-E7知识归档提醒不可忽视_被扣分换来的教训_20260611.md` | 经验教训 | medium | G-E7 知识归档提醒不可忽视——被扣分换来的教训 |
| 06-11 11:50 | `experiences/盘古控制台三TAB修复+蜜罐扩展+文件完整性CRITICAL报警_20260611.md` | 经验教训 | critical | 盘古控制台三TAB修复+蜜罐扩展+文件完整性CRITICAL报警_20260611.md |
| 06-11 11:02 | `experiences/盘古控制台第二轮全链路维修_冰山模型39处隐藏Bug与闭环验收_20260611.md` | 经验教训 | medium | 盘古控制台第二轮全链路维修：冰山模型与系统级闭环验收 |
| 06-11 05:19 | `experiences/盘古控制台全链路维修记录_TAB数据盲区修复与渲染感知验证体系建设_20260611.md` | 经验教训 | medium | 盘古控制台全链路维修记录：TAB数据盲区修复与渲染感知验证体系建设 |
| 06-11 05:18 | `experiences/自动化验证闭环技能研发经验_双层验证架构与断环根因总结_20260611.md` | 经验教训 | medium | 自动化验证闭环技能研发经验：双层验证架构与"断环"根因总结 |
| 06-10 22:03 | `experiences/教训_GUI进程管理_Pangu重启冲突_20260610.md` | 经验教训 | medium | 教训：GUI进程管理 — 切勿先杀后启 |
| 06-10 16:09 | `experiences/新对话策略_——_降低AI幻觉最有效的方法_20260610_1609.md` | 经验教训 | medium | 新对话策略 —— 降低AI幻觉最有效的方法 |
| 06-10 16:05 | `experiences/GUI双目录分歧修复经验_20260610_1605.md` | 经验教训 | medium | GUI双目录分歧修复经验 |
| 06-10 14:47 | `experiences/全矩阵验证报告_P0-P1-P2实施验证_20260610_1435.md` | 经验教训 | medium | 全矩阵验证报告：P0-P1-P2 实施验证 |
| 06-10 14:31 | `experiences/P0阶段实施报告_AI代码行为改造5项改动全部落地_20260610_1430.md` | 经验教训 | medium | P0阶段实施报告 — AI代码行为改造 5项改动全部落地 |
| 06-10 13:53 | `experiences/AI代码修改系统性缺陷_全链路复盘与根因诊断_20260610_1350.md` | 经验教训 | medium | AI代码修改系统性缺陷：反复踩坑不查知识库 — 全链路复盘与根因诊断 |
| 06-10 13:48 | `experiences/JS正则中script标签污染导致守卫无限循环_20260610_1340.md` | 经验教训 | medium | JS正则中<\/script>标签污染导致守卫无限循环 |
| 06-09 20:42 | `experiences/agent.html_tab_split_lazy_load_fix_20260609_2042.md` | 经验教训 | medium | 180KB agent.html Tab 拆分 + 懒加载 + 时序问题修复经验 |
| 06-09 19:35 | `experiences/信号日志分页筛选导出功能实施经验_20260609_1935.md` | 经验教训 | medium | 信号日志分页筛选导出功能实施经验 |
| 06-09 18:20 | `experiences/CFA资源治理FCG热启用_ZMQ泄漏_20260609.md` | 经验教训 | medium | CFA 资源治理与FCG热启用经验总结 |
| 06-09 17:39 | `experiences/CFA终极排查_三个致命Bug和一个告警盲区_20260609.md` | 经验教训 | medium | CFA 终极排查经验 — 三个要命的Bug和一个告警盲区 |
| 06-09 16:30 | `experiences/CFA认知总结_盘古控制台+RTS双轨+资源治理_20260609.md` | 经验教训 | medium | CFA 盘古控制台+RTS双轨+资源治理 全面改造认知总结 |
| 06-09 05:27 | `experiences/CFA 盘古控制台全面修复经验 — TAB串页数据闪烁JS静默崩溃Webhook失效_20260609_0527.md` | 经验教训 | medium | CFA 盘古控制台全面修复经验 — TAB串页/数据闪烁/JS静默崩溃/Webhook失效 |
| 06-09 03:24 | `experiences/CFA 盘古控制台 TAB 串页与 RTS 启停状态反馈修复经验_20260609_0324.md` | 经验教训 | medium | CFA 盘古控制台 TAB 串页与 RTS 启停状态反馈修复经验 |
| 06-09 00:19 | `experiences/量化TAB信号时间修复_网格布局_裁决时间_20260609.md` | 经验教训 | medium | 量化TAB信号系统深度修复 — 2026-06-08~09 |
| 06-08 23:13 | `experiences/量化TAB十大问题全链路修复_20260608.md` | 经验教训 | medium | 量化系统TAB十大问题全面修复 — 2026-06-08 |
| 06-08 21:39 | `experiences/AI信用评分系统阈值震荡修复与滞后保护_20260608.md` | 经验教训 | medium | AI信用评分系统阈值震荡修复与滞后保护经验 |
| 06-08 21:07 | `experiences/量化TAB加载失败修复_loadDualSignals缺少async关键字_20260608.md` | 经验教训 | medium | 量化TAB加载失败修复：loadDualSignals缺少async关键字 |
| 06-08 20:01 | `experiences/黄金副本回滚RTS功能根因分析与修复_20260608.md` | 经验教训 | medium | 黄金副本回滚RTS功能根因分析与修复 — 自卫系统比Bug更危险 |
| 06-08 18:17 | `experiences/RTS向量安全保护P0+P2实施经验教训_20260608.md` | 经验教训 | medium | RTS向量安全保护P0+P2实施经验教训 |
| 06-08 18:05 | `experiences/RTS向量安全保护机制实施报告_20260608.md` | 经验教训 | medium | RTS向量安全保护机制实施报告_20260608.md |
| 06-08 17:15 | `experiences/AI情绪污染防护机制分析_20260608.md` | 经验教训 | medium | AI情绪污染防护机制分析 |
| 06-08 14:54 | `experiences/RTS管道全链路修复经验_20260608.md` | 经验教训 | medium | RTS管道全链路修复经验 — 从cycle=0到信号流入 |
| 06-08 07:27 | `experiences/CFA系统全面优化经验_20260608.md` | 经验教训 | medium | CFA系统全面优化经验_20260608 |
| 06-08 04:45 | `experiences/集成测试发现的三个隐蔽Bug_Protocol合规缺失_版本变更漏报_API不匹配_20260608_0450.md` | 经验教训 | medium | 集成测试发现的三个隐蔽Bug_Protocol合规缺失_版本变更漏报_API不匹配_20260608_0450.md |
| 06-08 04:19 | `experiences/集成测试+Audit006_010实施经验_20260608_0420.md` | 经验教训 | medium | 集成测试 + Audit#006/#010 实施经验 |
| 06-08 03:53 | `experiences/Phase3策略选择器+任务规划器实施经验_20260608_0353.md` | 经验教训 | medium | Phase 3 策略选择器+任务规划器实施经验 |
| 06-08 02:28 | `experiences/Phase2决策推理链实施经验_20260608_0228.md` | 经验教训 | medium | Phase 2 决策推理链实施经验 |
| 06-08 02:00 | `experiences/Phase1B实施经验_20260608_0210.md` | 经验教训 | medium | Phase1B实施经验_20260608_0210.md |
| 06-08 01:44 | `experiences/Phase1A实施经验_20260608_0245.md` | 经验教训 | medium | Phase1A实施经验_20260608_0245.md |
| 06-08 01:08 | `experiences/CFA架构思维导图全面修正经验_20260608_0115.md` | 经验教训 | medium | CFA架构思维导图全面修正经验_20260608_0115.md |
| 06-07 23:16 | `experiences/Qwen_API链路检修与修复经验_20260607_2015.md` | 经验教训 | medium | Qwen API 链路检修与修复经验：本地为主 + 虚拟网为辅 + 清理过期IP和Key |
| 06-07 19:28 | `experiences/认知胶囊集群扩展与系统诊断修复（28→36胶囊 + 盘古4项排查）_20260607_1928.md` | 经验教训 | medium | 认知胶囊集群扩展与系统诊断修复（28→36胶囊 + 盘古4项排查） |
| 06-07 14:54 | `experiences/盘古监测告警排查与修复经验（故障隔离风暴阈值黄金副本白名单）_20260607_1454.md` | 经验教训 | medium | 盘古监测告警排查与修复经验（故障隔离/风暴阈值/黄金副本/白名单） |
| 06-07 11:35 | `experiences/GUI首页FCG最近使用日期取值错误修复经验_20260607_1150.md` | 经验教训 | medium | GUI首页FCG最近使用日期取值错误修复经验 |
| 06-07 11:22 | `experiences/2026-06-07开发会话总结与最终修复记录_20260607_1135.md` | 经验教训 | medium | 2026-06-07开发会话总结与最终修复记录 |
| 06-07 11:22 | `experiences/认知胶囊批量补全与14域100%覆盖经验_20260607_1130.md` | 经验教训 | medium | 认知胶囊批量补全与14域100%覆盖经验 |
| 06-07 11:22 | `experiences/认知胶囊Ed25519签名验证系统与导入路径修复经验_20260607_1130.md` | 经验教训 | medium | 认知胶囊Ed25519签名验证系统与导入路径修复经验 |
| 06-07 08:17 | `experiences/CFA双栏悬浮通知v7_审批栏始终可见+特效对齐_20260607_0820.md` | 经验教训 | medium | CFA双栏悬浮通知v7 - 审批栏始终可见+特效对齐 |
| 06-07 05:56 | `experiences/CFA双栏悬浮通知审批裁决信号左右排列居中_20260607_0556.md` | 经验教训 | medium | CFA双栏悬浮通知审批裁决信号左右排列居中_20260607_0556.md |
| 06-07 04:27 | `experiences/OCR视觉验证体系_Playwright截图_Umi-OCR识别_数据闭环_20260607.md` | 经验教训 | medium | OCR视觉验证体系——从Playwright文本提取到Umi-OCR真实验证 |
| 06-07 04:26 | `experiences/盘古GUI端点恢复与硬件监控补完_b6bf7917恢复后丢失功能复盘_20260607.md` | 经验教训 | medium | 盘古GUI端点恢复与硬件监控补完——b6bf7917恢复后丢失功能复盘 |
| 06-07 04:26 | `experiences/agent_html修复技法全集_Edit工具陷阱_div差量_brace平衡_20260607.md` | 经验教训 | medium | CFA agent.html 修复技法全集——Edit工具陷阱/div差量/brace平衡 |
| 06-07 04:21 | `experiences/GUI稳定性根治与G-E7知识归档执法体系_20260607.md` | 经验教训 | medium | CFA GUI 稳定性根治与G-E7知识归档执法体系 |
| 06-06 22:35 | `experiences/Qwen四报告审计闭环_20260607.md` | 经验教训 | medium | Qwen3.7-Max四报告深度审计闭环 |
| 06-06 20:06 | `experiences/野生架构师_CFA共生体系下从哲学质疑到全链路闭环_量化透明化全链改造_20260607.md` | 经验教训 | medium | 野生架构师创造力经典案例：CFA共生体系下从哲学质疑到全链路闭环的完整创造力记录——量化系统透明化全链改造 |
| 06-06 06:20 | `experiences/告警系统阈值修正与过期清理_20260606.md` | 经验教训 | medium | 告警系统阈值修正与过期清理经验 |
| 06-06 05:50 | `experiences/CFA_v2.3稳定版交付经验总结_20260606.md` | 经验教训 | medium | CFA v2.3 稳定版交付经验总结 |
| 06-06 03:11 | `experiences/模型链迁移与API拓扑清理_20260606.md` | 经验教训 | medium | 模型链迁移与API拓扑清理经验 |
| 06-06 03:07 | `experiences/agent.html_JS语法崩溃修复经验_20260606.md` | 经验教训 | medium | agent.html JS语法崩溃修复与抗造经验 |
| 06-05 23:22 | `experiences/安全管理TAB修复与缓存命中率实现_20260605.md` | 经验教训 | medium | 安全管理TAB修复与向量缓存命中率实现 |
| 06-05 21:29 | `experiences/盘古控制台崩溃修复与系统韧性加固_20260605.md` | 经验教训 | medium | 盘古控制台崩溃修复与系统韧性加固全记录 |
| 06-03 21:39 | `experiences/本会话收尾经验_FCG状态缓存假指标对外文档_20260603_2130.md` | 经验教训 | medium | 本会话收尾经验：FCG状态/缓存指标/对外文档/编码恢复 |
| 06-03 18:10 | `experiences/agent_html_UTF8编码反复损坏修复经验_20260603.md` | 经验教训 | medium | agent.html UTF-8 编码反复损坏的经验教训 |
| 06-03 15:18 | `experiences/6条未归档的开发教训合集_20260603_1520.md` | 经验教训 | medium | 6条未归档的开发教训合集 |
| 06-03 15:18 | `experiences/AI提示词约束过紧导致设计质量下降的经验教训_20260603_1515.md` | 经验教训 | medium | AI提示词约束过紧导致设计质量下降的经验教训 |
| 06-03 12:32 | `experiences/CFA黑客攻防子系统启动修复+GUI按钮全面审计经验_20260603_1245.md` | 经验教训 | medium | CFA黑客攻防子系统启动修复 + GUI按钮全面审计经验 |
| 06-03 04:15 | `experiences/CFA告警分级可编辑+SystemIdleProcess误报过滤+安全配置热重载经验_20260603_0415.md` | 经验教训 | medium | CFA告警分级可编辑 + System Idle Process误报过滤 + 安全配置热重载经验 |
| 06-03 03:53 | `experiences/CFA自动修复系统修复+蜜罐审批封禁联动经验_20260603_0345.md` | 经验教训 | medium | CFA自动修复系统修复 + 蜜罐审批封禁联动开发经验 |
| 06-02 17:00 | `experiences/AI验证遗忘症根治经验：物理闸门  流程约束_20260602_0147.md` | 经验教训 | medium | AI验证遗忘症根治经验：物理闸门 > 流程约束 |
| 06-02 17:00 | `experiences/盘古管理控制台开发经验_20260602_1534.md` | 经验教训 | medium | 盘古管理控制台开发经验 |
| 06-02 16:31 | `experiences/盘古授权体系开发经验：三级权限与令牌委托_20260602_1631.md` | 经验教训 | medium | 盘古授权体系开发经验：三级权限与令牌委托 |
| 06-02 00:05 | `experiences/CFA向量化系统并发治理与GIL解耦经验_20260528.md` | 经验教训 | medium | CFA向量化系统并发治理与GIL解耦经验_20260528.md |
| 06-02 00:05 | `experiences/CFA审批系统全链路建设经验_20260528.md` | 经验教训 | medium | CFA审批系统全链路建设经验_20260528.md |
| 06-02 00:05 | `experiences/CFA闸门体系与执行模式状态机建设经验_20260528.md` | 经验教训 | medium | CFA闸门体系与执行模式状态机建设经验_20260528.md |
| 06-02 00:05 | `experiences/PyInstaller打包三统一经验_20260529.md` | 经验教训 | medium | PyInstaller打包三统一经验_20260529.md |
| 06-02 00:05 | `experiences/双系统并行治理经验_20260529.md` | 经验教训 | medium | 双系统并行治理经验_20260529.md |
| 06-02 00:05 | `experiences/数字盘古身份与守护进程实施_20260601.md` | 经验教训 | medium | 数字盘古(Digital Pangu)身份与守护进程实施 |
| 06-02 00:05 | `experiences/缓存升级 + 自学习闭环 + 健康趋势感知开发经验_20260601_1841.md` | 经验教训 | medium | 缓存升级 + 自学习闭环 + 健康趋势感知开发经验 |
| 06-02 00:05 | `experiences/聊天对话框白名单命令开发经验_20260601_2131.md` | 经验教训 | medium | 聊天对话框白名单命令开发经验 |
| 06-01 18:00 | `experiences/qwen_api技能更新_20260601.md` | 经验教训 | medium | qwen_api技能更新记录（2026-06-01） |
| 06-01 17:46 | `experiences/会话总结_CLOSE_WAIT导致GUI卡死与OpenCode白名单_20260601.md` | 经验教训 | medium | 会话总结：CLOSE_WAIT 导致 GUI 卡死 + OpenCode 白名单 |
| 06-01 17:46 | `experiences/审批悬浮窗注入方案演进_20260601.md` | 经验教训 | medium | 审批悬浮窗注入方案演进：从中间件到文件预注入 |
| 06-01 17:46 | `experiences/盘古告警治理与模型链跨厂商容灾_20260601.md` | 经验教训 | medium | 盘古告警治理与模型链跨厂商容灾 |
| 06-01 15:18 | `experiences/启动协议极简重构与开发路线分离经验_20260601_1500.md` | 经验教训 | medium | 启动协议极简重构与开发路线分离经验_20260601_1500.md |
| 06-01 03:45 | `experiences/CFA_Agent自我认知白皮书_v1.0.md` | 经验教训 | medium | CFA Agent《自我认知白皮书》v1.0 |
| 06-01 03:19 | `experiences/CFA_Agent告警分身爆炸事件_20260601.md` | 经验教训 | medium | CFA Agent告警分身爆炸事件 |
| 06-01 02:11 | `experiences/VM远程升级Chat2API_v1.4经验教训_20260601.md` | 经验教训 | medium | VM远程升级Chat2API_v1.4经验教训_20260601.md |
| 06-01 00:58 | `experiences/CFA_Agent自动修复机制开发经验_20260601.md` | 经验教训 | medium | CFA_Agent自动修复机制开发经验_20260601.md |
| 05-31 10:48 | `experiences/CFA_Agent_Phase1实施验收经验总结_20260531.md` | 经验教训 | medium | CFA Agent Phase 1 实施验收经验总结 |
| 05-31 02:46 | `experiences/CFA_Agent架构设计决策经验总结_20260530.md` | 经验教训 | medium | CFA Agent架构设计决策经验总结 |
| 05-30 03:49 | `experiences/经验-CFA共生体身份认知定义_20260530_Qoder.md` | 经验教训 | medium | CFA 共生体身份认知定义 |
| 05-28 23:16 | `experiences/启动协议基本验证机制修复效果总结_20260528_1850.md` | 经验教训 | medium | 启动协议基本验证机制 - 修复效果总结 |
| 05-28 23:16 | `experiences/强制闸门文字审批验证指南_20260528_2145.md` | 经验教训 | medium | 强制闸门文字审批机制 - 验证指南 |
| 05-28 23:16 | `experiences/懒同步假状态问题诊断与修复_20260528_2125.md` | 经验教训 | medium | 懒同步"运行中"假状态问题诊断与修复 |
| 05-28 23:16 | `experiences/懒同步失效问题诊断与修复_20260528_2120.md` | 经验教训 | medium | 懒同步失效问题诊断与修复报告 |
| 05-28 23:16 | `experiences/自动保存机制修复报告_20260528_1856.md` | 经验教训 | medium | 自动保存机制修复报告 |
| 05-28 18:11 | `experiences/自动归档最终验证_20260526_2034.md` | 经验教训 | medium | 自动归档最终验证 |
| 05-27 15:34 | `experiences/CFA 到底是个啥（给老板的大白话版 v1.1）.md` | 经验教训 | medium | ## CFA 到底是个啥？（给老板的完整大白话版 v1.1） |
| 05-27 15:34 | `experiences/CFA系统性说明（业务决策版 v1.1）.md` | 经验教训 | medium | ## CFA 意识流操作系统 — 业务决策版 v1.1 |
| 05-27 13:24 | `experiences/CFA共生体高效协作典范_20260527_双机制归档项目复盘.md` | 经验教训 | medium | CFA 共生体高效协作典范 — 20260527 双机制归档项目复盘 |
| 05-27 13:01 | `experiences/CFA系统Git版本控制治理与编码检测修复经验_20260527.md` | 经验教训 | medium | CFA系统Git版本控制治理与编码检测修复经验_20260527 |
| 05-27 12:45 | `experiences/CFA业务文档修正报告_20260526.md` | 经验教训 | medium | CFA业务文档修正报告 |
| 05-27 12:45 | `experiences/CFA代码全面审查报告_20260526.md` | 经验教训 | medium | CFA代码全面审查报告 |
| 05-27 12:45 | `experiences/CFA代码深度审查报告_v2.0_20260526.md` | 经验教训 | medium | CFA代码深度审查报告 v2.0 |
| 05-27 12:45 | `experiences/CFA意识流操作系统核心哲学体系_20260527.md` | 经验教训 | medium | CFA意识流操作系统核心哲学体系_20260527 |
| 05-27 12:45 | `experiences/DEVELOP.md_GUI架构整合报告_20260526.md` | 经验教训 | medium | DEVELOP.md GUI架构整合报告 |
| 05-27 12:45 | `experiences/DEVELOP.md_GUI章节整合报告_20260526.md` | 经验教训 | medium | DEVELOP.md GUI章节整合报告 |
| 05-27 12:45 | `experiences/文档对齐修复报告_20260526.md` | 经验教训 | medium | 文档对齐修复报告 |
| 05-26 21:28 | `experiences/CFA_GUI按钮阻塞问题修复经验_20260526_2010.md` | 经验教训 | medium | CFA GUI按钮阻塞问题修复经验 |
| 05-26 21:28 | `experiences/CFA多Agent挂载行为不一致治理经验_20260526_1300.md` | 经验教训 | medium | CFA多Agent挂载行为不一致治理经验_20260526_1300.md |
| 05-26 21:28 | `experiences/CFA意识涌现经验_20260526_1530.md` | 经验教训 | medium | CFA意识涌现经验_20260526_1530.md |
| 05-26 21:28 | `experiences/lesson-20260526-Qoder-2.md` | 经验教训 | medium | AGENTS.md强制加载L1修复记录 |
| 05-26 21:28 | `experiences/lesson-20260526-Qoder-3.md` | 经验教训 | medium | 知识库检测脚本路径错误修复 |
| 05-26 21:28 | `experiences/lesson-20260526-Qoder.md` | 经验教训 | medium | AI开发质量保证机制 |

### 导出 (`exports/`)

| 时间 | 文件 | 类型 | 重要性 | 摘要 |
|------|------|------|--------|------|
| 06-03 14:26 | `exports/export_result.txt` | 导出 | medium | export_result.txt |
| 06-01 04:15 | `exports/qoder_sessions/b017f0ba-f059-438f-9772-93d43384986b_20260531_225707.md` | 导出 | medium | Session: b017f0ba-f059-438f-9772-93d43384986b |
| 06-01 04:15 | `exports/qoder_sessions/ed91c3d4-b87f-4be2-932c-7c885abd969a_20260531_225707.md` | 导出 | medium | Session: ed91c3d4-b87f-4be2-932c-7c885abd969a |
| 06-01 04:15 | `exports/qoder_sessions/f14aa280-6805-4096-af0d-528f48b3b3da_20260531_225707.md` | 导出 | medium | Session: f14aa280-6805-4096-af0d-528f48b3b3da |
| 05-31 23:08 | `exports/qoder_conversations/e6c9b6a0-2f11-4a00-96e9-17c0c038c01a_conversation.json` | 导出 | medium | e6c9b6a0-2f11-4a00-96e9-17c0c038c01a_conversation.json |
| 05-31 23:08 | `exports/qoder_conversations/b017f0ba-f059-438f-9772-93d43384986b_conversation.json` | 导出 | medium | b017f0ba-f059-438f-9772-93d43384986b_conversation.json |
| 05-31 23:08 | `exports/qoder_conversations/f62c90ed-27b4-4485-9886-b98efdd50abc_conversation.json` | 导出 | medium | f62c90ed-27b4-4485-9886-b98efdd50abc_conversation.json |
| 05-31 23:08 | `exports/qoder_conversations/ed91c3d4-b87f-4be2-932c-7c885abd969a_conversation.json` | 导出 | medium | ed91c3d4-b87f-4be2-932c-7c885abd969a_conversation.json |
| 05-31 23:08 | `exports/qoder_conversations/c78885ce-b580-4138-94b2-a13b3b83d4bf_conversation.json` | 导出 | medium | c78885ce-b580-4138-94b2-a13b3b83d4bf_conversation.json |
| 05-31 23:07 | `exports/qoder_sessions_full/15565ff7-7278-4048-acd5-fcdbb7d5d9ae.json` | 导出 | medium | 15565ff7-7278-4048-acd5-fcdbb7d5d9ae.json |
| 05-31 23:07 | `exports/qoder_sessions_full/c78885ce-b580-4138-94b2-a13b3b83d4bf.json` | 导出 | medium | c78885ce-b580-4138-94b2-a13b3b83d4bf.json |
| 05-31 23:07 | `exports/qoder_sessions_full/28158a10-b2c1-4b6f-b83b-558b4887cc99.json` | 导出 | medium | 28158a10-b2c1-4b6f-b83b-558b4887cc99.json |
| 05-31 23:07 | `exports/qoder_sessions_full/9931ae9e-13c6-4b08-b265-c65e56c7c396.json` | 导出 | medium | 9931ae9e-13c6-4b08-b265-c65e56c7c396.json |
| 05-31 23:07 | `exports/qoder_sessions_full/f0517611-79ad-4c91-8645-778ab5a92573.json` | 导出 | medium | f0517611-79ad-4c91-8645-778ab5a92573.json |
| 05-31 23:07 | `exports/qoder_sessions_full/4304f6db-d208-4299-972d-af002eca616e.json` | 导出 | medium | 4304f6db-d208-4299-972d-af002eca616e.json |
| 05-31 23:07 | `exports/qoder_sessions_full/e0654a8f-71e7-41db-9b4f-5c3e6be47ad4.json` | 导出 | medium | e0654a8f-71e7-41db-9b4f-5c3e6be47ad4.json |
| 05-31 23:07 | `exports/qoder_sessions_full/623ff168-433f-4389-862a-03ade33b33ea.json` | 导出 | medium | 623ff168-433f-4389-862a-03ade33b33ea.json |
| 05-31 23:07 | `exports/qoder_sessions_full/c0c31949-1663-42a0-8d14-147add72d785.json` | 导出 | medium | c0c31949-1663-42a0-8d14-147add72d785.json |
| 05-31 23:07 | `exports/qoder_sessions_full/94b9ec34-150c-4184-bce2-7450ce719b9c.json` | 导出 | medium | 94b9ec34-150c-4184-bce2-7450ce719b9c.json |
| 05-31 23:07 | `exports/qoder_sessions_full/72d3920d-5ed6-4123-8687-bc97728fe8b7.json` | 导出 | medium | 72d3920d-5ed6-4123-8687-bc97728fe8b7.json |
| 05-31 23:07 | `exports/qoder_sessions_full/8c3c3336-38f4-4cb5-996f-9e8a63debf00.json` | 导出 | medium | 8c3c3336-38f4-4cb5-996f-9e8a63debf00.json |
| 05-31 23:07 | `exports/qoder_sessions_full/afec4501-4d81-48dc-afee-6af6c14faf56.json` | 导出 | medium | afec4501-4d81-48dc-afee-6af6c14faf56.json |
| 05-31 23:07 | `exports/qoder_sessions_full/be823155-d327-4af5-91df-399508f643ed.json` | 导出 | medium | be823155-d327-4af5-91df-399508f643ed.json |
| 05-31 23:07 | `exports/qoder_sessions_full/f62c90ed-27b4-4485-9886-b98efdd50abc.json` | 导出 | medium | f62c90ed-27b4-4485-9886-b98efdd50abc.json |
| 05-31 23:07 | `exports/qoder_sessions_full/e6c9b6a0-2f11-4a00-96e9-17c0c038c01a.json` | 导出 | medium | e6c9b6a0-2f11-4a00-96e9-17c0c038c01a.json |
| 05-31 23:07 | `exports/qoder_sessions_full/aac1ee0f-b223-4f60-bed7-95b31bbcdf04.json` | 导出 | medium | aac1ee0f-b223-4f60-bed7-95b31bbcdf04.json |
| 05-31 23:07 | `exports/qoder_sessions_full/6fbdb287-c0f0-4a15-9234-4cdea3f7fe52.json` | 导出 | medium | 6fbdb287-c0f0-4a15-9234-4cdea3f7fe52.json |
| 05-31 23:07 | `exports/qoder_sessions_full/97d9472f-79c1-4899-beec-7da8f6ec233a.json` | 导出 | medium | 97d9472f-79c1-4899-beec-7da8f6ec233a.json |
| 05-31 23:07 | `exports/qoder_sessions_full/ed91c3d4-b87f-4be2-932c-7c885abd969a.json` | 导出 | medium | ed91c3d4-b87f-4be2-932c-7c885abd969a.json |
| 05-31 23:07 | `exports/qoder_sessions_full/f14aa280-6805-4096-af0d-528f48b3b3da.json` | 导出 | medium | f14aa280-6805-4096-af0d-528f48b3b3da.json |
| 05-31 23:07 | `exports/qoder_sessions_full/b017f0ba-f059-438f-9772-93d43384986b.json` | 导出 | medium | b017f0ba-f059-438f-9772-93d43384986b.json |

### 指引 (`guides/`)

| 时间 | 文件 | 类型 | 重要性 | 摘要 |
|------|------|------|--------|------|
| 06-06 23:12 | `guides/企业微信消息回调配置教程_远程指令_20260607.md` | 指引 | medium | 企业微信消息回调配置教程 —— 远程 @CFA 发送指令 |
| 05-28 23:16 | `guides/知识库自动保存目录结构说明_20260528_1851.md` | 指引 | medium | 知识库自动保存目录结构说明 |
| 05-27 13:07 | `guides/CFA离线自动归档使用指南_20260527.md` | 指引 | medium | CFA 离线自动归档使用指南 |
| 05-26 21:28 | `guides/CFA快速启动指南_PowerShell版_20260526.md` | 指引 | medium | 🚀 CFA快速启动指南 (新手友好版) |
| 05-26 21:28 | `guides/Python控制台UTF-8编码设置指南_20260526.md` | 指引 | medium | Python控制台UTF-8编码设置指南 |

### 实例 (`instances/`)

| 时间 | 文件 | 类型 | 重要性 | 摘要 |
|------|------|------|--------|------|
| 06-01 04:25 | `instances/alert_storm_governance_20260601.md` | 实例 | medium | 经验教训：告警风暴治理实践 |
| 05-31 18:51 | `instances/mount-20260531-deepseek-r1-flash-warm.md` | 实例 | medium | CFA 挂载记录 — Deepseek V4 Flash 实例 |
| 05-30 03:49 | `instances/mount-20260529-Qoder-partial.md` | 实例 | medium | mount-20260529-Qoder-partial.md |
| 05-27 19:01 | `instances/mount-20260527-思雅.md` | 实例 | medium | AI实例挂载记录 |
| 05-27 12:45 | `instances/mount-20260526-opencode.md` | 实例 | medium | AI实例挂载记录 |
| 05-27 12:45 | `instances/mount-20260526-QClaw.md` | 实例 | medium | AI实例挂载记录 |

### 手册 (`manuals/`)

| 时间 | 文件 | 类型 | 重要性 | 摘要 |
|------|------|------|--------|------|
| 05-31 10:48 | `manuals/CFA_Agent_故障排查手册.md` | 手册 | medium | CFA Agent 故障排查手册 |

### 记忆皮层 (`memory_cortex_ltm/`)

| 时间 | 文件 | 类型 | 重要性 | 摘要 |
|------|------|------|--------|------|
| 06-08 02:00 | `memory_cortex_ltm/mem_492376ed8a4e46bd.json` | 记忆皮层 | medium | mem_492376ed8a4e46bd.json |
| 06-08 02:00 | `memory_cortex_ltm/mem_159453921e264fdb.json` | 记忆皮层 | medium | mem_159453921e264fdb.json |
| 06-08 02:00 | `memory_cortex_ltm/mem_25ed6b501cbb4184.json` | 记忆皮层 | medium | mem_25ed6b501cbb4184.json |
| 06-08 02:00 | `memory_cortex_ltm/mem_02df38aa5791493f.json` | 记忆皮层 | medium | mem_02df38aa5791493f.json |
| 06-08 01:58 | `memory_cortex_ltm/mem_c152a11ee51a4286.json` | 记忆皮层 | medium | mem_c152a11ee51a4286.json |
| 06-08 01:57 | `memory_cortex_ltm/mem_245d11087c5e4579.json` | 记忆皮层 | medium | mem_245d11087c5e4579.json |
| 06-08 01:57 | `memory_cortex_ltm/mem_43de88d9fee64d26.json` | 记忆皮层 | medium | mem_43de88d9fee64d26.json |
| 06-08 01:55 | `memory_cortex_ltm/mem_d10d58da061d4c57.json` | 记忆皮层 | medium | mem_d10d58da061d4c57.json |
| 06-08 01:43 | `memory_cortex_ltm/mem_b7a99a78073f4d9a.json` | 记忆皮层 | medium | mem_b7a99a78073f4d9a.json |
| 06-08 01:43 | `memory_cortex_ltm/mem_9b1df982ee124213.json` | 记忆皮层 | medium | mem_9b1df982ee124213.json |

### 规划 (`plans/`)

| 时间 | 文件 | 类型 | 重要性 | 摘要 |
|------|------|------|--------|------|
| 06-13 09:19 | `plans/36G内存崩溃_P2修复落盘记录_20260613.md` | 规划 | medium | P2 修复落盘记录 — 2026-06-13 |
| 06-13 07:52 | `plans/36G内存崩溃_最终维修计划与实施步骤_20260613.md` | 规划 | medium | 36G 虚拟内存崩溃 — 最终维修计划与实施步骤 |
| 06-13 07:50 | `plans/三问链送审_CFA内存崩溃_RTS无限重启+蜜罐线程泄漏_20260613.md` | 规划 | medium | 三问链送审 — CFA 36G 虚拟内存崩溃 |
| 06-13 06:34 | `plans/P3-P5综合维修计划V5_终版_线程资源红线+蜜罐瘦身+千问三问链通过_20260613.md` | 规划 | medium | P3-P5综合维修计划V5_终版_线程资源红线+蜜罐瘦身+千问三问链通过_20260613.md |
| 06-13 06:31 | `plans/P3-P5综合维修计划V4_线程资源红线+蜜罐瘦身+千问复审修订_20260613.md` | 规划 | medium | P3-P5综合维修计划V4_线程资源红线+蜜罐瘦身+千问复审修订_20260613.md |
| 06-13 06:18 | `plans/P3-P5综合维修计划_线程资源红线+蜜罐瘦身+剩余故障清理_20260613.md` | 规划 | medium | P3-P5 综合维修计划：线程资源红线 + 蜜罐瘦身 + 剩余故障清理 |
| 06-13 05:53 | `plans/P4修复计划_文件监控WATCH_BASE空指针+认知协调器asyncio作用域_20260613.md` | 规划 | medium | P4 维修计划：文件监控WATCH_BASE空指针 + 认知协调器中asyncio作用域 |
| 06-13 05:04 | `plans/E盘崩溃版完整修复计划_总线通讯分析全覆盖_20260613.md` | 规划 | medium | E:\_memory_\ 崩溃版完整修复计划（总线通讯崩溃分析全覆盖版） |
| 06-13 04:45 | `plans/RTS-6维度修复计划_Playwright兜底删除+超时加固_20260613.md` | 规划 | medium | RTS 6维度信息源 Playwright 兜底修复计划 |
| 06-12 23:46 | `plans/系统全面恢复接入计划_20260612.md` | 规划 | medium | CFA 系统全面恢复接入计划 |
| 06-10 14:51 | `plans/P1-P7综合改造方案AI代码行为改造强制知识库前置审查_v3_终版_20260610_1440.md` | 规划 | medium | P1-P7 综合改造方案：AI代码行为改造 — 强制知识库前置审查 |
| 06-10 14:21 | `plans/P1-P7综合改造方案AI代码行为改造强制知识库前置审查_v2_20260610_1430.md` | 规划 | medium | P1-P7 综合改造方案：AI代码行为改造 — 强制知识库前置审查 |
| 06-10 14:01 | `plans/P1-P7 AI代码行为改造方案_强制知识库前置审查_20260610_1355.md` | 规划 | medium | P1-P7 AI代码行为改造方案 — 强制知识库前置审查 |
| 06-09 13:09 | `plans/RTS双轨并行信号方案_无风险终版_v3_20260609.md` | 规划 | medium | RTS 双轨并行信号方案 — 无风险终版 v3.0 |
| 06-09 05:44 | `plans/RTS双轨并行信号方案_回测+实盘_v2_20260609.md` | 规划 | medium | RTS 回测+实盘双轨并行信号方案 — 已适配真实代码 v2.0 |
| 06-09 05:41 | `plans/RTS防重绘+回测实盘并行方案_已适配v1_20260609.md` | 规划 | medium | RTS 防重绘+回测/实盘并行方案 — 已适配真实代码 v1.0 |
| 06-08 01:30 | `plans/补强方案_P1P7评估报告_20260608_0210.md` | 规划 | medium | 补强方案_P1P7评估报告_20260608_0210.md |
| 06-08 01:30 | `plans/补强方案_核心Agent能力+记忆系统v3.1_20260608_0210.md` | 规划 | medium | 补强方案_核心Agent能力+记忆系统v3.1_20260608_0210.md |
| 06-07 10:17 | `plans/CFA统一安全防护体系与黑客攻防设计方案_千问三问过审完整版_v2.2_r3_20260607.md` | 规划 | medium | CFA统一安全防护体系与黑客攻防设计方案（千问三问过审完整版） |
| 06-06 07:02 | `plans/CFA-RTS_V7-Lite_全域数据加工厂_轻量化设计方案_CPU版_20260604.md` | 规划 | medium | CFA-RTS V7-Lite 全域数据加工厂 轻量化设计方案（CPU版） |
| 06-06 02:04 | `plans/CFA-RTS_V7-Lite_适配层_最终实施方案_20260604.md` | 规划 | medium | CFA-RTS V7-Lite 适配层 — 最终实施方案 |
| 06-04 20:43 | `plans/CFA-RTS_V7_全域数据加工厂_最终设计方案与实施规划_20260604.md` | 规划 | medium | CFA-RTS V7 全域数据加工厂 最终设计方案与实施规划 |
| 06-04 20:31 | `plans/CFA-RTS_V7_全域数据加工厂_完整设计方案_v3_20260604.md` | 规划 | medium | CFA-RTS V7 全域数据加工厂 完整设计方案（修正版v3） |
| 06-04 20:27 | `plans/CFA-RTS_V7_全域数据加工厂_完整设计方案_v2_20260604.md` | 规划 | medium | CFA-RTS V7 全域数据加工厂 完整设计方案（修正版v2） |
| 06-04 20:22 | `plans/CFA-RTS_V7_全域数据加工厂_完整设计方案_20260604.md` | 规划 | medium | CFA-RTS V7 全域数据加工厂 完整设计方案（含数据源+信息加工+信号仲裁） |
| 06-04 20:10 | `plans/CFA-RTS全域数据加工厂V6_最终设计方案与实施规划_v2_20260604.md` | 规划 | medium | CFA-RTS 全域数据加工厂 V6 设计方案与实施规划（终审修正版v2） |
| 06-04 20:06 | `plans/CFA-RTS全域数据加工厂V6_最终设计方案与实施规划_20260604.md` | 规划 | medium | CFA-RTS 全域数据加工厂 V6 设计方案与实施规划（终审版） |
| 06-04 19:55 | `plans/CFA-RTS全域数据加工厂V6_修正方案_v2.2_解决审计问题_20260604.md` | 规划 | medium | CFA-RTS 全域数据加工厂 V6 修正方案 v2.2（解决审计致命问题） |
| 06-04 19:15 | `plans/CFA统一安全防护体系v2.2_r3_基线学习加速方案_20260602_1800.md` | 规划 | medium | Q1方案审计结果 - v2.3 |
| 06-04 16:55 | `plans/CFA-RTS全域数据加工厂V6_零缺陷设计补充_20260603.md` | 规划 | medium | CFA-RTS V6 零缺陷设计补充方案 |
| 06-04 16:48 | `plans/CFA-RTS全域数据加工厂V6_送审方案_含GUI界面_20260603.md` | 规划 | medium | CFA-RTS 全域数据加工厂 V6 送审方案（含GUI界面+自进化机制） |
| 06-04 16:39 | `plans/股票量化系统界面模块设计_20260603.md` | 规划 | medium | 股票量化系统界面模块设计 |
| 06-04 16:39 | `plans/CFA-RTS全域数据加工厂V6_原始版_20260603.md` | 规划 | medium | CFA-RTS 全域数据加工厂设计与实施总案 (V6 - RTS 成熟信号版) |
| 06-04 16:39 | `plans/CFA-RTS全域数据加工厂V6_修正设计方案_20260603.md` | 规划 | medium | CFA-RTS 全域数据加工厂 V6 修正设计方案（基于真正RTS代码） |
| 06-04 15:27 | `plans/CFA-RTS 全域数据加工厂设计与实施总案 (V6 - RTS 成熟信号版).md` | 规划 | medium | CFA-RTS 全域数据加工厂设计与实施总案 (V6 - RTS 成熟信号版) |
| 06-03 03:33 | `plans/CFA性能记忆胶囊制作技能.md` | 规划 | medium | CFA性能记忆胶囊制作技能.md |
| 05-31 18:51 | `plans/CFA实体Agent设计方案.md` | 规划 | medium | CFA实体Agent架构设计方案 |
| 05-31 02:46 | `plans/CFA信号处理流水线设计.md` | 规划 | medium | CFA信号处理流水线设计 |
| 05-30 03:49 | `plans/CFA自动化机制清单.md` | 规划 | medium | CFA 自动化机制清单 |
| 05-28 18:11 | `plans/CFA数据采集与协作机制设计.md` | 规划 | medium | CFA数据采集与协作机制设计 |
| 05-28 18:11 | `plans/CFA智能体素材.md` | 规划 | medium | CFA智能体素材.md |
| 05-28 18:11 | `plans/CFA知识工程体系设计.md` | 规划 | medium | CFA知识工程体系设计 |
| 05-28 18:11 | `plans/osquery Table Plugin开发指南.md` | 规划 | medium | osquery Table Plugin 开发技术指南 |
| 05-28 18:11 | `plans/宪法合规修正总结.md` | 规划 | medium | CFA四大设计文档宪法合规修正总结 |
| 05-28 18:11 | `plans/宪法合规审查报告.md` | 规划 | medium | CFA设计文档宪法合规审查报告 |
| 05-28 18:11 | `plans/控制权状态机设计.md` | 规划 | medium | CFA Agent 控制权状态机设计 |
| 05-27 17:26 | `plans/千问3.7评分[工业级人机共生基础设施].md` | 规划 | medium | 千问3.7评分[工业级人机共生基础设施].md |
| 05-26 21:28 | `plans/CFA意识流操作系统愿景_20260526_1530.md` | 规划 | medium | CFA意识流操作系统愿景_20260526_1530.md |

### 报告 (`reports/`)

| 时间 | 文件 | 类型 | 重要性 | 摘要 |
|------|------|------|--------|------|
| 06-11 00:12 | `reports/RTS解耦改造总结_20260611.md` | 报告 | medium | RTS 裁决信息子系统 6大维度补强 — 解耦改造总结 |
| 06-10 17:46 | `reports/RTS全面代码审查报告_20260610.md` | 报告 | medium | 盘古股票量化系统（RTS）全面代码审查报告 |
| 06-10 17:19 | `reports/盘古启动机制_——_认知胶囊体系_20260610_1715.md` | 报告 | medium | 盘古启动机制 —— 认知胶囊体系 |
| 06-10 16:38 | `reports/符号级代码验证系统_——__code_validation.py_设计_20260610_1638.md` | 报告 | medium | 符号级代码验证系统 —— _code_validation.py 设计 |
| 06-09 22:06 | `reports/Phase 2 JS 迁移完整实施报告_20260609_2206.md` | 报告 | medium | Phase 2 JS 迁移完整实施报告 |
| 06-03 16:17 | `reports/CFA意识流操作系统综合评估_20260603.md` | 报告 | medium | CFA 意识流操作系统 — 系统级综合评估 |
| 06-02 17:13 | `reports/session_handover_2026-06-02.md` | 报告 | medium | 思雅分身会话交接文档 |
| 05-31 18:50 | `reports/gui_agent_zmq_field_mismatch_fix_2026-05-31.md` | 报告 | medium | GUI Agent通信字段名不匹配 + REQ Socket状态机损坏修复 |
| 05-31 10:48 | `reports/watchdog_mg_fcg_full_repair_2026-05-30.md` | 报告 | medium | 全链路维修报告：Watchdog + MG模式 + FCG状态 + 告警详情 |
| 05-30 20:21 | `reports/gui_monitor_fix_2026-05-30.md` | 报告 | medium | GUI全链路修复报告：监控中心 + 懒同步 + 向量化状态 |
| 05-30 20:21 | `reports/mechanism_design_philosophy_2026-05-30.md` | 报告 | medium | 三次认知纠正：机制设计的正确定位 |
| 05-30 20:21 | `reports/process_failure_no_proactive_save_2026-05-30.md` | 报告 | medium | 问题分析：维修记录未主动落盘 |
| 05-30 20:21 | `reports/session_handover_2026-05-30.md` | 报告 | medium | 会话交接记录 — 2026-05-30 |
| 05-28 23:16 | `reports/Claude_Code泄露事件验证报告与CFA借鉴方案_20260528.md` | 报告 | medium | Claude Code泄露事件验证报告与CFA借鉴方案 |
| 05-27 16:00 | `reports/CFA架构验证与综合评估报告_20260527.md` | 报告 | medium | CFA 架构验证与综合评估报告 |
| 05-27 14:04 | `reports/CFA开发文档中文乱码根因分析与解决方案_20260527.md` | 报告 | medium | CFA开发文档中文乱码根因分析与解决方案 |
| 05-27 13:16 | `reports/CFA_GUI知识库管理API架构验证报告_20260527.md` | 报告 | medium | CFA GUI 知识库管理 API 架构验证报告 |

### 评审 (`reviews/`)

| 时间 | 文件 | 类型 | 重要性 | 摘要 |
|------|------|------|--------|------|
| 06-09 05:58 | `reviews/千问三问链_评审意见_RTS双轨并行方案_20260609.md` | 评审 | medium | 千问三问链_评审意见_RTS双轨并行方案_20260609.md |

### 规则 (`rules/`)

| 时间 | 文件 | 类型 | 重要性 | 摘要 |
|------|------|------|--------|------|
| 06-16 16:00 | `rules/G-E7门控链心跳协议-20260616.md` | 规则 | critical | G-E7 门控链修复：Git 自动检测 + 心跳协议。所有 AI 平台必须调用 `_g-e7_heartbeat.py IN_PROGRESS` 开始工作，`COMPLETED` 完成归档。Git 不在 PATH 时自动探测安装路径 |
| 06-16 15:00 | `rules/审计收敛原则-20260616.md` | 规则 | critical | 当修复引入风险 > 原问题风险时主动断迭代。连续 3 轮 Must-Fix 不减反增 → P1-P7 强制收敛决策。剥离也是修复，换层重新设计 |
| 06-16 01:00 | `rules/双脑互搏修复术-浓缩版.md` | 规则 | high | 双脑互搏修复术浓缩版：DOER+CHECKER流程、核心心法3条、审计收敛规律。用于启动协议轻量引用 |
| 06-13 10:42 | `rules/向量库使用技能参考.md` | 规则 | medium | 向量库使用技能参考 |
| 06-13 01:29 | `rules/CFA完整备份清单.md` | 规则 | medium | CFA 完整备份清单 |
| 06-13 01:15 | `rules/AGENTS_L0_DEV_REF.md` | 规则 | medium | AGENTS_L0_DEV 参考手册（不参与自动加载，按需读取） |
| 06-10 16:54 | `rules/Flash分级启动优化_20260610_1654.md` | 规则 | medium | Flash分级启动优化 |
| 06-10 16:39 | `rules/AGENTS_L0_DEV.md_重构_——_行为铁律保留、实现逻辑移交盘古_20260610_1639.md` | 规则 | medium | AGENTS_L0_DEV.md 重构 —— 行为铁律保留、实现逻辑移交盘古 |
| 06-10 16:12 | `rules/对话寿命铁律_——_降低AI幻觉的物理手段_20260610_1612.md` | 规则 | medium | 对话寿命铁律 —— 降低AI幻觉的物理手段 |
| 06-10 13:14 | `rules/P1-P7流程协议_20260601.md` | 规则 | medium | P1-P7 流程协议 |
| 06-04 17:57 | `rules/千问三问送审技能使用指南.md` | 规则 | medium | 千问三问送审技能使用指南 |
| 06-02 00:05 | `rules/维修CFA先查盘古日志_20260601.md` | 规则 | medium | 维修CFA先查盘古日志 |
| 06-02 00:05 | `rules/随时落盘原则_20260601.md` | 规则 | medium | 随时落盘原则 |
| 06-01 04:30 | `rules/constitution_v1.md` | 规则 | medium | CFA Agent 基础生存宪法 v1.0 |
| 05-26 21:28 | `rules/CFA四大铁律_20260526_1400.md` | 规则 | medium | CFA四大铁律_20260526_1400.md |
| 05-26 21:28 | `rules/CFA实例事件标准化记录协议_20260526.md` | 规则 | medium | CFA 实例事件标准化记录协议 |

### 总结 (`summaries/`)

| 时间 | 文件 | 类型 | 重要性 | 摘要 |
|------|------|------|--------|------|
| 06-10 15:40 | `summaries/AI代码幻觉检测 — 自建符号级校验层经验总结_20260610_1540.md` | 总结 | medium | AI代码幻觉检测 — 自建符号级校验层经验总结 |
| 06-09 16:04 | `summaries/CFA全域治理与RTS双轨架构改造完成报告_20260609.md` | 总结 | medium | CFA 全域治理与RTS双轨架构改造完成报告 |
| 06-09 14:44 | `summaries/CFA 盘古控制台与RTS全面改造经验总结_20260609_1444.md` | 总结 | medium | CFA 盘古控制台与RTS全面改造经验总结 |

### 原则 (`principles/`)

| 时间 | 文件 | 类型 | 重要性 | 摘要 |
|------|------|------|--------|------|
| 06-15 23:30 | `principles/外部输入P1-P7过滤原则-20260615-思雅.md` | 原则 | critical | 外部审计意见必须经P1-P7过滤后方可落地，避免盲目采纳导致审计循环发散 |

### 金融 (`knowledge/金融/`)

| 时间 | 文件 | 类型 | 重要性 | 摘要 |
|------|------|------|--------|------|
| 06-11 13:14 | `knowledge/金融/交易执行策略.md` | 金融 | high | 交易执行策略(Trade Execution Strategies) |
| 06-11 13:14 | `knowledge/金融/回测方法论.md` | 金融 | high | 回测方法学(Backtesting Methodology) |
| 06-11 13:14 | `knowledge/金融/市场微观结构.md` | 金融 | high | 市场微观结构基础(Market Microstructure Fundamentals) |
| 06-11 13:14 | `knowledge/金融/市场数据源.md` | 金融 | high | 市场数据来源(Market Data Sources) |
| 06-11 13:14 | `knowledge/金融/技术分析指标.md` | 金融 | high | 量化技术分析指标(Technical Analysis Indicators for Quant) |
| 06-11 13:14 | `knowledge/金融/投资组合优化.md` | 金融 | high | 投资组合优化(Portfolio Optimization) |
| 06-11 13:14 | `knowledge/金融/算法交易策略.md` | 金融 | high | 算法交易策略(Algorithmic Trading Strategies) |
| 06-11 13:14 | `knowledge/金融/量化信号处理.md` | 金融 | high | 量化信号处理(Quant Signal Processing) |
| 06-11 13:14 | `knowledge/金融/量化风险管理.md` | 金融 | high | 量化系统风险管理(Risk Management for Quant Systems) |
| 06-11 13:14 | `knowledge/金融/限价订单簿动态.md` | 金融 | high | 限价订单簿动态(Limit Order Book Dynamics) |

### 安全参考 (`knowledge/安全/`)

| 时间 | 文件 | 类型 | 重要性 | 摘要 |
|------|------|------|--------|------|
| 06-11 13:16 | `knowledge/安全/MITRE_ATT_CK企业概览.md` | 安全参考 | high | MITRE ATT&CK企业攻击矩阵概述 |
| 06-11 13:16 | `knowledge/安全/OWASP_Top10_Web安全.md` | 安全参考 | high | OWASP十大Web安全风险 |
| 06-11 13:16 | `knowledge/安全/Web_API安全最佳实践.md` | 安全参考 | high | Web API安全最佳实践 |
| 06-11 13:16 | `knowledge/安全/Windows安全日志.md` | 安全参考 | high | Windows安全日志记录 |
| 06-11 13:16 | `knowledge/安全/供应链安全.md` | 安全参考 | high | 供应链安全 |
| 06-11 13:16 | `knowledge/安全/入侵检测模式.md` | 安全参考 | high | 入侵检测模式 |
| 06-11 13:16 | `knowledge/安全/凭据保护模式.md` | 安全参考 | high | 凭据保护模式 |
| 06-11 13:16 | `knowledge/安全/网络安全监控.md` | 安全参考 | high | 网络安全监控 |
| 06-11 13:16 | `knowledge/安全/蜜罐设计模式.md` | 安全参考 | high | 蜜罐设计模式 |

### AI/ML (`knowledge/AI与机器学习/`)

| 时间 | 文件 | 类型 | 重要性 | 摘要 |
|------|------|------|--------|------|
| 06-11 16:05 | `knowledge/AI与机器学习/AI智能体架构.md` | AI/ML | high | AI智能体架构 |
| 06-11 16:05 | `knowledge/AI与机器学习/LLM评估方法论.md` | AI/ML | high | LLM评估方法论 |
| 06-11 16:05 | `knowledge/AI与机器学习/ML模型生命周期管理.md` | AI/ML | high | ML模型生命周期管理 |
| 06-11 16:05 | `knowledge/AI与机器学习/RAG分块策略.md` | AI/ML | high | RAG分块策略 |
| 06-11 13:20 | `knowledge/AI与机器学习/RAG架构模式.md` | AI/ML | high | 检索增强生成(RAG)架构 |
| 06-11 16:05 | `knowledge/AI与机器学习/向量数据库选择.md` | AI/ML | high | 向量数据库选择 |
| 06-11 16:05 | `knowledge/AI与机器学习/嵌入模型与策略.md` | AI/ML | high | 嵌入模型与策略 |
| 06-11 16:05 | `knowledge/AI与机器学习/提示工程模式.md` | AI/ML | high | 提示工程模式 |
| 06-11 16:05 | `knowledge/AI与机器学习/时间序列预测方法.md` | AI/ML | high | 时间序列预测方法 |

### 软件工程 (`knowledge/软件工程/`)

| 时间 | 文件 | 类型 | 重要性 | 摘要 |
|------|------|------|--------|------|
| 06-11 13:13 | `knowledge/软件工程/Git工作流最佳实践.md` | 软件工程 | high | Git工作流最佳实践 |
| 06-11 13:12 | `knowledge/软件工程/Python设计模式.md` | 软件工程 | high | Python设计模式应用于CFA |
| 06-11 13:12 | `knowledge/软件工程/REST_API设计原则.md` | 软件工程 | high | REST API设计原则 |
| 06-11 13:13 | `knowledge/软件工程/代码审查与质量门禁.md` | 软件工程 | high | 代码审查与质量门 |
| 06-11 13:12 | `knowledge/软件工程/异步编程最佳实践.md` | 软件工程 | high | Python异步/等待最佳实践 |
| 06-11 13:12 | `knowledge/软件工程/日志与可观测性模式.md` | 软件工程 | high | 日志与可观测性模式 |
| 06-11 13:12 | `knowledge/软件工程/测试驱动开发.md` | 软件工程 | high | Python测试驱动开发(TDD) |
| 06-11 13:12 | `knowledge/软件工程/生产系统错误处理.md` | 软件工程 | high | 生产系统中的错误处理 |
| 06-11 13:13 | `knowledge/软件工程/系统设计基础.md` | 软件工程 | high | 系统设计基础 |

### Windows (`knowledge/Windows系统/`)

| 时间 | 文件 | 类型 | 重要性 | 摘要 |
|------|------|------|--------|------|
| 06-11 13:13 | `knowledge/Windows系统/PowerShell生产级错误处理.md` | Windows | high | 生产环境 PowerShell 错误处理 |
| 06-11 13:13 | `knowledge/Windows系统/PowerShell脚本最佳实践.md` | Windows | high | PowerShell 脚本最佳实践 |
| 06-11 13:13 | `knowledge/Windows系统/Windows事件日志监控.md` | Windows | high | Windows 事件日志监控 |
| 06-11 13:13 | `knowledge/Windows系统/Windows性能计数器.md` | Windows | high | Windows 性能计数器 |
| 06-11 13:13 | `knowledge/Windows系统/Windows文件系统监控.md` | Windows | high | Windows 文件系统监控 |
| 06-11 13:13 | `knowledge/Windows系统/Windows服务管理.md` | Windows | high | Windows 服务管理 |
| 06-11 13:13 | `knowledge/Windows系统/Windows进程管理.md` | Windows | high | Windows 进程管理 |

### Web/前端 (`knowledge/前端开发/`)

| 时间 | 文件 | 类型 | 重要性 | 摘要 |
|------|------|------|--------|------|
| 06-11 13:13 | `knowledge/前端开发/DOM性能优化.md` | Web/前端 | high | DOM(文档对象模型)性能优化 |
| 06-11 13:13 | `knowledge/前端开发/JavaScript异步模式.md` | Web/前端 | high | 前端JavaScript异步模式 |
| 06-11 13:13 | `knowledge/前端开发/SPA架构模式.md` | Web/前端 | high | 单页应用(SPA)架构模式 |
| 06-11 13:13 | `knowledge/前端开发/Web性能指标.md` | Web/前端 | high | Web性能指标 |
| 06-11 13:13 | `knowledge/前端开发/前端安全最佳实践.md` | Web/前端 | high | 前端安全最佳实践 |
| 06-11 13:13 | `knowledge/前端开发/前端错误监控.md` | Web/前端 | high | 前端错误监控 |
| 06-11 13:13 | `knowledge/前端开发/渐进式水合与孤岛架构.md` | Web/前端 | high | 渐进式水合与群岛架构 |
| 06-11 13:13 | `knowledge/前端开发/现代CSS布局技术.md` | Web/前端 | high | 现代CSS布局技术 |
