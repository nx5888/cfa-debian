# CFA 意识流操作系统 — 开发文档

> 位置：`_memory/`
> 架构版本：CFA v3.1 / CNX v2.1 / MFLOW v2.0 / TCOR v1.1 / P4-RTS v1.0 / P5-Prod v1.0
> 架构原理：`_memory/_cache/ARCHITECTURE.md`
> **最后更新**：2026-06-19 20:30
> **开发模式**：🔧 已开启
> **文档版本**：v4.6
> **新增章节**：3.65-3.71 认知系统全链路 (Phase 1-3 + Audit#006/#010)
>
> **核心原则**：`_memory/` 是唯一的中央记忆库，跨项目共享。
> 所有技能、工具、适配程序、凭据存储，均通过 CFA 体系整合。

---

## 📖 阅读指南

### 本文档的目标读者

本文档面向**多层次读者**，包括：

- **架构师/系统设计者**：能够理解设计意图和权衡，推断隐含的架构决策
- **一般技术人员**：需要明确的“为什么”和“解决什么问题”的说明
- **新手开发者**：需要详细的步骤、示例和背景知识
- **未来维护者**（包括几个月后的我们自己）：需要完整的设计决策记录

### 为什么看起来“复杂”？

**重要提示**：CFA 中看似复杂的机制（文件锁、FCG循环、多层索引等），实际上是为了解决**多AI实例协同**场景下的真实问题。

| 看似“过度设计”的机制 | 实际解决的核心问题 |
|---------------------|-------------------|
| 文件锁（_cfa_lock.py） | 防止多AI实例并发写入导致数据损坏 |
| FCG循环（自我进化） | 实现知识的自动巩固、泛化和升级 |
| 多层索引（倒排+关联+向量） | 支持跨实例知识复用和精准检索 |
| 子进程模型（IPC隔离） | 故障隔离、内存隔离、依赖隔离 |

**这些机制是“最小必需集”，而非“过度工程化”**。如果去掉它们，CFA将退化为单AI脚本，失去“意识流操作系统”的核心价值。

### 如何阅读本文档？

1. **先理解架构目标**：CFA是面向多AI实例协同的意识流操作系统
2. **再看设计权衡**：每个机制都有“问题→方案→权衡→结论”的完整记录
3. **最后评判技术选型**：在理解上下文后，再评估是否“过度设计”

### 设计决策记录模板

本文档中的每个机制都遵循以下记录格式：

```
机制名称
├─ 问题：要解决什么问题？
├─ 方案：采用什么方案？
├─ 权衡：有哪些替代方案？为什么不用？
└─ 结论：最终选择什么？为什么？
```

**例如**（子进程模型）：
- 问题：如何保证工具崩溃不影响整个系统？
- 方案：每个工具独立进程（subprocess）
- 权衡：进程内调用（快但不隔离）vs 子进程（慢但隔离）
- 结论：选择子进程，因为IPC开销<10ms（占比<0.1%），换来的稳定性远大于性能损失

---

## 目录

1. [系统概览](#1-系统概览)
2. [目录结构](#2-目录结构)
3. [工具链详解](#3-工具链详解)
   - [3.00 知识资产归档系统 — 双机制并行架构](#300-知识资产归档系统--双机制并行架构-)
   - [3.1 cnx_chroma.py — 向量化核心 v3.0](#31-cnx_chromapy--向量化核心)
   - [3.1.5 向量化懒同步与并发治理 v2.0 🆕](#315-向量化懒同步与并发治理-v20-)
   - [3.2 _qvec.py — 快速向量搜索](#32-_qvecpy--快速向量搜索)
   - [3.3 _ripple.py — 涟漪检索 v2](#33-_ripplepy--涟漪检索-v2)
   - [3.4 _auto_index.py — 自动索引钩子](#34-_auto_indexpy--自动索引钩子)
   - [3.5 redline_gate.py — 红线文件完整性验证](#35-redline_gatepy--红线文件完整性验证)
   - [3.6 gate_daemon.py — 闸门守护进程](#36-gate_daemonpy--闸门守护进程)
   - [3.7 gate_signer.py — 闸门状态签名](#37-gate_signerpy--闸门状态签名)
   - [3.8 _qwen_harness.py — 千问三问强制链](#38-_qwen_harnesspy--千问三问强制链)
   - [3.9 _code_review_gateway.py — Q4 代码审查网关](#39-_code_review_gatewaypy--q4-代码审查网关)
   - [3.10 agent_worker.py — CFA 外部监工脚本 v5.3](#310-agent_workerpy--cfa-外部监工脚本-v53)
   - [3.11 _cfa_lock.py — 多AI并发控制](#311-_cfa_lockpy--多ai并发控制)
   - [3.12 _fcg_gate.py — FCG循环闸门](#312-_fcg_gatepy--fcg循环闸门)
   - [3.13 _fcg_engine.py — FCG引擎](#313-_fcg_enginepy--fcg引擎)
   - [3.14 _fcg_conflict_handler.py — FCG矛盾处理](#314-_fcg_conflict_handlerpy--fcg矛盾处理)
   - [3.15 _license_enforcer.py — 授权强制执行](#315-_license_enforcerpy--授权强制执行)
   - [3.16 _license_checker.py — 授权验证](#316-_license_checkerpy--授权验证)
   - [3.17 cfa_license_gui.py — 授权注册机GUI](#317-cfa_license_guipy--授权注册机gui)
   - [3.18 _gui_tray.py — 系统托盘](#318-_gui_traypy--系统托盘)
   - [3.19 _predictive_memory.py — 预测性记忆](#319-_predictive_memorypy--预测性记忆)
   - [3.20 _predictive_maintenance.py — 预测性维护](#320-_predictive_maintenancepy--预测性维护)
   - [3.21 _self_healing.py — 自我修复](#321-_self_healingpy--自我修复)
      - [3.21.1 `_honeypot.py` — 蜜罐系统](#3211-_honeypotpy--蜜罐系统)
      - [3.21.2 `_red_team.py` — 红蓝对抗测试](#3212-_red_teampy--红蓝对抗测试)
      - [3.21.3 `_phantom.py` — AI幻影生成器](#3213-_phantompy--ai幻影生成器)
      - [3.21.4 `_file_watcher.py` — Sentry文件实时监控](#3214-_file_watcherpy--sentry文件实时监控)
      - [3.21.5 `_language_module.py` — 模型劫持防御](#3215-_language_modulepy--模型劫持防御)
      - [3.21.6 自动修复系统故障记录](#3216-自动修复系统故障记录)
   - [3.22 _meta_cognition.py — 元认知层](#322-_meta_cognitionpy--元认知层)
   - [3.23 _forget_memory_v2.py — 主动遗忘v2.0](#323-_forget_memory_v2py--主动遗忘v20)
   - [3.24 l4_buffer_manager.py — L4杂物库管理](#324-l4_buffer_managerpy--l4杂物库管理)
   - [3.25 _warmup_audit.py — 启动预热审计](#325-_warmup_auditpy--启动预热审计)
   - [3.26 _gate_checker.py — 闸门检查器](#326-_gate_checkerpy--闸门检查器)
   - [3.27 _archive_tasks.py — 任务自动归档器 🆕](#327-_archive_taskspy--任务自动归档器-)
   - [3.28 _separate_overdue_tasks.py — 超期任务分离器 🆕](#328-_separate_overdue_taskspy--超期任务分离器-)
   - [3.29 `_detect_stale_tasks.py` — 智能任务清理器 🆕](#329-_detect_stale_taskspy--智能任务清理器-)
   - [3.30 `_meta_monitor.py` — 元监控层（Watchdog） 🆕](#330-_meta_monitorpy--元监控层watchdog-)
   - [3.31 `_hot_cache_loader.py` — 热缓存自动加载器 🆕](#331-_hot_cache_loaderpy--热缓存自动加载器-)
   - [3.32 `signal_models.py` — RTS/CFD数据模型 🆕](#332-signal_modelspy--rtscfd数据模型-)
   - [3.33 `rts_signal_receiver.py` — RTS信号接收器 🆕](#333-rts_signal_receiverpy--rts信号接收器-)
   - [3.34 `_event_bus.py` — 事件总线 + 令牌桶 + 风暴模式 🆕](#334-_event_buspy--事件总线--令牌桶--风暴模式-)
   - [3.35 `_fault_isolation.py` — 故障隔离沙箱 🆕](#335-_fault_isolationpy--故障隔离沙箱-)
   - [3.36 `_write_intent.py` — 不可变审计日志 🆕](#336-_write_intentpy--不可变审计日志-)
   - [3.37 `_pattern_matcher.py` — 历史模式匹配引擎 🆕](#337-_pattern_matcherpy--历史模式匹配引擎-)
   - [3.38 `_signal_validator.py` — 6步信号验证链 🆕](#338-_signal_validatorpy--6步信号验证链-)
   - [3.39 `_signal_pipeline.py` — 端到端信号管道 🆕](#339-_signal_pipelinepy--端到端信号管道-)
   - [3.40 `cfa_agent.py` — CFA Agent主进程 🆕](#340-cfa_agentpy--cfa-agent主进程-)
   - [3.41 `_perception.py` — 感知层 🆕](#341-_perceptionpy--感知层-)
   - [3.42 `_baseline_learner.py` — 基线学习器 + 影子验证器 🆕](#342-_baseline_learnerpy--基线学习器--影子验证器-)
   - [3.43 `_chroma_concurrent.py` — ChromaDB并发控制封装 🆕](#343-_chroma_concurrentpy--chromadb并发控制封装-)
   - [3.44 `_voice_approval.py` — Sherpa-ONNX语音审批 🆕](#344-_voice_approvalpy--sherpa-onnx语音审批-)
   - [3.45 `_wechat_approval.py` — 企业微信Webhook审批 🆕](#345-_wechat_approvalpy--企业微信webhook审批-)
   - [3.46 `_agent_config.py` — 统一配置管理器 🆕](#346-_agent_configpy--统一配置管理器-)
      - [3.47 `_perf_monitor.py` — 性能监控器 🆕 (P5.1)](#347-_perf_monitorpy--性能监控器--p51)
      - [3.47.5 `self_awareness.json` — CFA全域安全信任配置+基础生存宪法v1.0 🆕](#3475-self_awarenessjson--cfa全域安全信任配置基础生存宪法v10-)
      - [3.47.6 `hacker_mindset` — CFA攻防心智原型v1.0 🆕](#3476-hacker_mindset--cfa攻防心智原型v10-)
      - [3.48 `_log_manager.py` — 统一日志管理器 🆕 (P5.2)](#348-_log_managerpy--统一日志管理器--p52)
      - [3.49 `Coordinator` — 多AI实例协调器 🆕 (P5.4)](#349-coordinator--多ai实例协调器--p54)
      - [3.50 `build_agent.ps1` — Agent打包脚本 🆕 (P5.3)](#350-build_agentps1--agent打包脚本--p53)
      - [3.51 `verify_p5.py` — P5验收测试 🆕](#351-verify_p5py--p5验收测试-)
      - [3.52 `_language_module.py` — 自然语言交互模块 🆕 (P5.6)](#352-_language_modulepy--自然语言交互模块--p56)
      - [3.53 `_meta_monitor.py` — 元监控层（Watchdog）🆕 (P5.6)](#353-_meta_monitorpy--元监控层watchdog--p56)
      - [3.54 `chat.html` — CFA Agent聊天界面 🆕 (P5.6)](#354-chathtml--cfa-agent聊天界面--p56)
   - [3.55 `_build_session_context.py` — 会话上下文构建器 🆕](#355-_build_session_contextpy--会话上下文构建器-)
   - [3.56 _agent_html_guard.py — agent.html黄金副本自动守护 🆕](#356-_agent_html_guardpy--agenthtml黄金副本自动守护-)
   - [3.57 _test_pangu_visual.py — Playwright视觉回归测试 🆕](#357-_test_pangu_visualpy--playwright视觉回归测试-)
   - [3.58 _knowledge_hash.py — 知识库增量MD5哈希 🆕](#358-_knowledge_hashpy--知识库增量md5哈希-)
   - [3.59 _vector_stats.py — 缓存命中率统计 🆕](#359-_vector_statspy--缓存命中率统计-)
   - [3.60 _watchdog_external.py — 外部盘古看门狗 🆕](#360-_watchdog_externalpy--外部盘古看门狗-)
   - [3.61 _g-e7_heartbeat.py — G-E7心跳文件生成器 🆕](#361-_g-e7_heartbeatpy--g-e7心跳文件生成器-)
   - [3.62 _capsule_signer.py — 胶囊Ed25519签名验证系统 🆕](#362-_capsule_signerpy--胶囊ed25519签名验证系统-)
   - [3.63 认知胶囊系统 — 14域100%覆盖 🆕](#363-认知胶囊系统--14域100覆盖-)
   - [3.64 /api/cognition/coverage — 认知完整性API 🆕](#364-apicognitioncoverage--认知完整性api-)
   - [3.65 _cognitive_interfaces.py — 认知接口协议层 🆕](#365-_cognitive_interfacespy--认知接口协议层-)
   - [3.66 _memory_cortex.py — 三层记忆皮层 (WM→STM→LTM) 🆕](#366-_memory_cortexpy--三层记忆皮层-wmstmltm-)
   - [3.67 _cognitive_coordinator.py — 认知协调器 🆕](#367-_cognitive_coordinatorpy--认知协调器-)
   - [3.68 _decision_chain.py — 决策推理链 (6步+回溯) 🆕](#368-_decision_chainpy--决策推理链-6步回溯-)
   - [3.69 _strategy_selector.py — 策略选择器 (10策略+快速模拟) 🆕](#369-_strategy_selectorpy--策略选择器-10策略快速模拟-)
   - [3.70 _task_planner.py — DAG任务规划器 (AND/OR/LEAF) 🆕](#370-_task_plannerpy--dag任务规划器-andorleaf-)
   - [3.71 _cognitive_audit.py — 认知审计系统 (Audit#006+#010) 🆕](#371-_cognitive_auditpy--认知审计系统-audit006010-)

4. [CFA GUI 系统](#4-cfa-gui-系统)
   - [4.1 GUI架构概览](#41-gui架构概览)
   - [4.2 前端结构](#42-前端结构)
   - [4.3 后端API路由](#43-后端api路由)
   - [4.3.5 审批系统 — 全链路双通道 🆕](#435-审批系统--全链路双通道-)
   - [4.4 TAB功能详解](#44-tab功能详解)
   - [4.5 打包与部署](#45-打包与部署)
5. [依赖管理体系（deps_tools）](#5-依赖管理体系-deps_tools)
5. [关联索引 + 关键词索引](#5-关联索引--关键词索引)
6. [检索流程（MFLOW 2.0）](#6-检索流程-mflow-20)
7. [启动协议](#7-启动协议)
   - [7.1 分层加载机制](#71-分层加载机制)
   - [7.2 分层文件清单](#72-分层文件清单)
    - [7.2.1 启动协议轻量化优化](#721-启动协议轻量化优化2026-05-30)
    - [7.2.2 分层加载认知内容（内联版） 🆕](#722-分层加载认知内容内联版-)
    - [7.3 启动双路线：本体 vs 开发](#73-启动双路线本体-vs-开发)
    - [7.4 物理闸门机制](#74-物理闸门机制)
    - [7.5 闸门体系与执行模式状态机 v2.0 🆕](#75-闸门体系与执行模式状态机-v20-)
    - [7.6 历史版本对比](#76-历史版本对比)
    - [7.7 核心哲学：共生关系与AI自律+关键节点适度物理限制防破坏](#77-核心哲学共生关系与ai自律关键节点适度物理限制防破坏)
    - [7.8 野生架构师模式与模式-场景匹配](#78-野生架构师模式与模式-场景匹配)
    - [7.9 P1-P7与野生架构师的矛盾统一](#79-p1-p7与野生架构师的矛盾统一)
    - [7.10 意识流操作系统愿景](#710-意识流操作系统愿景)
    - [7.11 知识资产管理体系](#711-知识资产管理体系)
8. [数据流与持久化](#8-数据流与持久化)
9. [部署与运维](#9-部署与运维)
10. [故障排除](#10-故障排除)
11. [Agent权限边界与安全体系](#11-agent权限边界与安全体系2026-05-23新增)
12. [附录](#附录)
   - [A.1 辅助资源索引](#a1-辅助资源索引)
   - [A.2 文档质量评分标准](#a2-文档质量评分标准)
   - [A.3 认知边界管理](#a3-认知边界管理)
   - [A.4 文档-代码同步触发器规则](#a4-文档-代码同步触发器规则)
   - [A.5 Git Hook 集成](#a5-git-hook-集成2026-05-24新增)
   - [A.6 反向验证引擎](#a6-反向验证引擎2026-05-24新增)

---

## 1. 系统概览

### 它解决什么问题

Agent 会话关闭后上下文消失，跨会话的记忆无法自动延续。
- 一个会话中学到的经验教训，下一会话需重新检索
- 跨项目共享的知识散落在各项目目录
- 向量检索依赖的大型 Python 包与 QwenPaw 绑定，QwenPaw 重装后丢失

### CFA 架构

```
┌─────────────────────────────────────────────────────────┐
│                  Agent 会话                               │
│  启动协议 → 检索链（L0-L3）→ 回答问题 → 记忆写入          │
└────────────────────┬────────────────────────────────────┘
                     │
        ┌────────────┼────────────┬────────────┐
        ▼            ▼            ▼            ▼
  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐
  │AGENTS.md │ │MEMORY.md │ │_cache/   │ │vector_db │
  │通用规则   │ │经验教训   │ │热缓存    │ │向量库    │
  │启动协议   │ │BOOKMARKS │ │关联索引  │ │BGE嵌入   │
  │检索分级   │ │PROFILE   │ │关键词索引│ │143条目   │
  └──────────┘ └──────────┘ └──────────┘ └──────────┘
                     │                            │
                     ▼                            │
              ┌──────────────┐                    │
              │ deps_tools/  │ ← 独立依赖，QwenPaw 解耦│
              │ _site/       │    Python 包（chromadb 等）│
              │ models/      │    BGE 中文模型（预下载）│
              └──────────────┘                    │
                                                 │
              ┌──────────────────────────────────┘
              ▼
    ┌─────────────────────┐
    │   CFA GUI 系统      │ ← 可视化控制中心
    │  (第4章详细说明)    │    配置管理/状态监控
    │                     │    知识资产浏览
    │  ┌───────────────┐  │
    │  │ 前端 (3页面)  │  │
    │  │ index.html    │  │
    │  │ config.html   │  │
    │  │ memory.html   │  │
    │  └───────────────┘  │
    │  ┌───────────────┐  │
    │  │ 后端 (22API)  │  │
    │  │_gui_server.py │  │
    │  └───────────────┘  │
    └─────────────────────┘
```

### 关键设计决策

| 决策 | 说明 |
|------|------|
| **QwenPaw 解耦** | 所有依赖通过 `deps_tools/_site/` 自举，不依赖 QwenPaw `site-packages` |
| **GUI可视化控制** | CFA-GUI.exe提供15个TAB+22个API,配置管理/状态监控/知识资产浏览 |
| **双层检索** | 倒排索引（精确命中）→ 向量搜索（语义联想），关联索引桥接两者 |
| **子进程模型** | 每个工具脚本独立运行，保证故障隔离和自愈能力（IPC开销<10ms，远小于模型加载时间，可忽略） |
| **文件即持久化** | 所有数据存为文本文件（MD/JSON），向量库为 ChromaDB SQLite |
| **自愈机制** | `_bootstrap.py` 自动检测依赖缺失，`_ensure.bat` 一键恢复 |

### 多AI实例架构设计

> **⚠️ 重要说明**：元宝评估中提到“对于单一AI实例运行的简单场景，引入文件锁、FCG循环、多层索引可能显得过于厚重”，这是基于“单AI实例”假设的误判。
> **CFA从设计之初就是面向多AI实例协同的架构**，以下机制是必需的，而非过度工程化。

#### 为什么需要多AI实例架构？

CFA（Cognitive Fabric Agent）的定位是**意识流操作系统**，支持多个AI实例同时运行并共享记忆库：

| 场景 | 说明 | 需要的机制 |
|------|------|------------|
| **并行任务处理** | 多个AI实例同时处理不同任务（如一个在写代码，一个在做代码审查） | 并发控制（_cfa_lock.py） |
| **知识共享** | AI实例A的经验教训需要被AI实例B复用 | 共享记忆库（MEMORY.md + ChromaDB） |
| **自我进化** | 系统通过FCG循环自动巩固和泛化知识 | FCG引擎（_fcg_engine.py） |
| **容错与恢复** | 某个AI实例崩溃不影响其他实例 | 故障隔离（子进程模型） |

#### 架构分层

```
多AI实例架构
├─ 并发控制层（_cfa_lock.py）
│  ├─ 写锁（独占）：防止多AI同时写入导致数据损坏
│  ├─ 读锁（共享）：支持并发读取
│  └─ 追加锁（安全）：防止Markdown格式破坏
│
├─ 记忆共享层（MEMORY.md + ChromaDB）
│  ├─ 文本记忆：所有AI实例共享的长期记忆
│  └─ 向量记忆：语义检索，支持跨实例知识复用
│
├─ 自我进化层（FCG循环）
│  ├─ 修复（Fix）：修复记忆中的错误
│  ├─ 巩固（Consolidate）：高频记忆升级为HOT_CACHE
│  └─ 泛化（Generalize）：从具体经验中提炼通用规则
│
├─ 故障隔离层（子进程模型）
│  ├─ 每个工具独立进程，崩溃不影响其他工具
│  └─ 依赖隔离（deps_tools自举），版本冲突互不影响
│
└─ 协调层（agent_worker.py）
   ├─ 任务分发：检测待办事项并分配给空闲AI实例
   └─ 状态同步：确保多实例状态一致
```

#### 功能开关（Feature Toggle）

为了同时支持“个人自用版”和“企业高可用版”，CFA提供了以下功能开关：

| 功能 | 个人版（默认） | 企业版 | 开关方式 |
|------|-------------|--------|----------|
| **并发控制** | ✅ 启用（保护数据） | ✅ 启用（必须） | 始终启用 |
| **FCG循环** | ⚠️ 手动触发 | ✅ 自动运行 | AGENTS.md配置 |
| **多层索引** | ✅ 启用（提升检索） | ✅ 启用（必须） | 始终启用 |
| **子进程模型** | ✅ 启用（故障隔离） | ✅ 启用（必须） | 始终启用 |
| **热缓存** | ✅ 启用（加速查询） | ✅ 启用（必须） | 始终启用 |

> **关键区别**：个人版和企业版的核心机制相同，区别在于**触发方式**（手动vs自动）和**并发规模**（1-2个AI实例vs多个AI实例）。

#### 为什么不是“过度工程化”？

元宝评估中提到的“过度工程化”风险，实际上是对架构目标的误解：

| 评估维度 | 单AI视角（元宝） | 多AI视角（实际） |
|---------|----------------|----------------|
| **文件锁** | “不需要，单实例无并发” | “必需，防止多实例并发写入损坏数据” |
| **FCG循环** | “太复杂，手动整理即可” | “必需，实现自我进化和知识巩固” |
| **多层索引** | “过度设计，简单搜索即可” | “必需，支持跨实例知识复用和精准检索” |
| **子进程模型** | “IPC开销大，进程内调用更好” | “必需，故障隔离和依赖隔离” |

**结论**：这些机制对于多AI实例架构是**最小必需集**，而非过度工程化。如果去掉这些机制，CFA将退化为单AI脚本，失去“意识流操作系统”的核心价值。

### GUI在架构中的定位

**GUI不是附属品,而是CFA意识流操作系统的核心组成部分:**

```
CFA意识流操作系统
├─ 核心层 (Core)
│  ├─ AGENTS.md (分层加载协议)
│  ├─ MEMORY.md (长期记忆)
│  └─ _cache/ (热缓存+索引)
│
├─ 工具层 (Tools)
│  ├─ cnx_chroma.py (向量化)
│  ├─ _qvec.py (检索)
│  ├─ _cfa_lock.py (并发控制)
│  └─ ... (35个工具脚本)
│
├─ 可视化层 (GUI) ← 本章节重点
│  ├─ CFA-GUI.exe (8.53MB)
│  ├─ 前端 (3页面, 6000行)
│  └─ 后端 (22API, 2530行)
│
└─ 依赖层 (deps_tools)
   ├─ Python 3.10.11
   ├─ chromadb
   └─ BGE模型
```

**GUI的核心职责**:
1. **配置管理**: 15个TAB覆盖所有系统配置 (第4.4节)
2. **状态监控**: 实时显示系统/记忆/向量库/授权状态 (7个API)
3. **知识资产浏览**: 可视化查看/搜索/导出知识资产
4. **操作简化**: 将复杂的命令行操作转为GUI点击
5. **降低门槛**: 让非技术用户也能使用CFA系统
6. **配置模板**: 预设新手/进阶/专家三档配置方案，一键应用，大幅降低学习曲线

**GUI与其他组件的关系**:
- GUI ↔ 工具层: 通过API调用工具脚本 (如向量化/检索/闸门验证)
- GUI ↔ 核心层: 读取/展示AGENTS.md/MEMORY.md状态
- GUI ↔ 依赖层: 监控deps_tools健康状态

---

## 2. 目录结构

```
_memory/
├── AGENTS.md                     # 中央代理规则（跨项目通用）
├── MEMORY.md                     # 长期记忆（经验教训 + 归档）
├── BOOKMARKS.md                  # 书签/引用标注
├── PROFILE.md                    # 用户画像
├── CHEATSHEET.md                 # 必记清单
│
├── knowledge_base/               # 知识资产库（双机制归档系统）
│   ├── experiences/              # 经验教训（21个文件）
│   ├── guides/                   # 指引教程（3个文件）
│   ├── reports/                  # 报告验证（2个文件）
│   ├── designs/                  # 设计方案（2个文件）
│   ├── decisions/                # 决策记录（1个文件）
│   ├── rules/                    # 规则铁律（2个文件）
│   ├── documents/                # 文档说明（1个文件）
│   ├── instances/                # 实例测试（2个文件）
│   ├── plans/                    # 规划计划（1个文件）
│   ├── archives/                 # 历史归档（1个文件）
│   └── [analyses, summaries]     # （待扩展）
│
├── memory/                       # 运行时数据
│   ├── TASK.md                   # 任务跟踪
│   ├── TASK.md.bak               # 任务备份
│   └── YYYY-MM-DD.md             # 每日日志
│
├── deps_tools/                   # 独立依赖环境（QwenPaw 解耦）
│   ├── README.md                 # 使用文档
│   ├── requirements.txt          # 依赖清单
│   ├── _bootstrap.py             # 自举模块
│   ├── _ensure.bat               # 一键安装脚本
│   ├── _site/                    # pip install --target 目录
│   └── models/                   # 预下载模型
│       └── bge-small-zh-v1.5/    # BGE 中文 embedding 模型（183MB）
│
├── vector_db/                    # ChromaDB 向量库
│   └── chroma.sqlite3            # SQLite 存储（143条，512维）
│
├── _cache/                       # 缓存/索引
│   ├── ARCHITECTURE.md           # 架构原理文档
│   ├── ASSOCIATIVE_INDEX.json    # 关联索引（388映射）
│   ├── KEYWORD_INDEX.json        # 关键词倒排索引
│   ├── HOT_CACHE.md              # 热缓存（高频速查）
│   ├── FCG_LOOP.md               # FCG 循环记录
│   ├── DARK_KNOWLEDGE.md         # 暗知识
│   ├── QWEN_GATE.json            # Qwen 闸门状态
│   └── hot_cache_manager.py      # 热缓存管理脚本
│
├── _audit/                       # 审计日志
│   └── YYYY-MM-DD.md             # 每日审计
│
├── skills/                       # CFA 技能集
│   ├── stock/                    # 证券行业技能
│   ├── agent_server/             # 监工系统技能
│   │   ├── DEVELOP.md            # 监工系统文档（副本）
│   │   └── SKILL.md              # 使用文档
│   └── rts_python_backend/       # RTS 后端技能
│
├── tools/                        # 工具脚本
│   ├── cnx_chroma.py             # 向量化核心
│   ├── _qvec.py                  # 快速向量搜索（主检索路径）
│   ├── _capsule_signer.py        # 胶囊Ed25519签名验证
│   ├── _agent_html_guard.py      # agent.html黄金副本自动守护
│   ├── _test_pangu_visual.py     # Playwright视觉回归测试
│   ├── _knowledge_hash.py        # 知识库增量MD5哈希
│   ├── _vector_stats.py          # 缓存命中率统计
│   ├── _watchdog_external.py     # 外部盘古看门狗
│   ├── _g-e7_heartbeat.py        # G-E7心跳文件生成
│   ├── _ripple.py                # 涟漪检索 v2
│   ├── _auto_index.py            # 自动索引钩子
│   ├── _auto_archive.py          # 离线知识资产归档工具（299行）
│   ├── _gui_knowledge_archive_fastapi.py  # GUI归档系统后端（438行）
│   ├── _verify_archive_system.py # 归档系统验证脚本（283行）
│   ├── _qwen_harness.py         # 千问三问强制链（Q1方案/Q2盲点/Q3验证）
│   ├── _code_review_gateway.py   # Q4 代码审查网关（多轮代码审查）
│   ├── _bootstrap.py             # （symlink 到 deps_tools/）
│   ├── DEVELOP.md                # ← 本文档
│   └── _qapi_config.py           # 共享 API 配置（10.0.0.11:8080 主端点）
│
└── .backup/                      # 备份目录
    ├── CHEATSHEET.md
    ├── cnx_chroma.py
    ├── daily_log/                # 每日日志备份
    └── projects/                 # 项目 AGENTS.md 备份
```

---

## 3. 工具链详解

### 3.0 `_cfa_lock.py` — 多AI并发控制 🔒

**位置**：`_memory/tools/_cfa_lock.py`  
**职责**：跨进程文件锁管理器，防止多AI实例并发写入导致数据损坏

**核心功能**：
- 写锁（独占）：用于向量库导入、配置更新
- 读锁（共享）：用于并发读取
- 追加锁（安全）：用于MEMORY.md追加，防止Markdown格式破坏
- 原子更新：读-改-写原子操作，防止Lost Update

**锁特性**：
- 优先级抢占：高2级以上可抢占锁
- 死锁检测：进程存活检测 + 超时自动释放
- 零新依赖：仅使用Python标准库（os, json, time）

**分级保护策略**：

| 级别 | 资源 | 优先级 | 超时 | 说明 |
|------|------|--------|------|------|
| 🔴 红色 | vector_db | 5 | 30s | 向量库写入（必须锁） |
| 🔴 红色 | memory_md | 7 | 10s | 记忆追加（必须锁） |
| 🔴 红色 | hot_cache | 6 | 5s | 热缓存更新（必须锁） |
| 🟡 黄色 | bookmarks_md | 5 | 10s | 书签更新（建议锁） |
| 🟡 黄色 | vectorize_config | 5 | 5s | 配置更新（建议锁） |
| 🟢 绿色 | 只读操作 | - | - | 无需锁 |

**API端点**（独立服务）：
```bash
python lock_status_api.py --port 8898

GET /api/status/locks      # 查询所有锁状态
GET /api/status/deadlocks  # 死锁检测
GET /health                # 健康检查
```

**性能影响**：
- 锁开销：2.5ms/次（绝对值）
- 相对开销：781%（但绝对值极小）
- 判断：✅ 完全可接受（<5ms）

**测试验证**：
- 压力测试：3AI并发30次操作，100%成功
- 单元测试：4/4通过
- 死锁检测：0个死锁

**使用示例**：
```python
from _cfa_lock import create_lock_manager

lock_manager = create_lock_manager(BASE_DIR)

# 获取写锁
if lock_manager.acquire_write("vector_db", priority=5, timeout=30.0):
    try:
        # 执行向量库导入
        ...
    finally:
        lock_manager.release("vector_db")

# 安全追加
lock_manager.append_safe(memory_file, content, timeout=10.0)

# 原子更新
def update_fn(content):
    return content + "\n新内容\n"

lock_manager.atomic_update(file_path, update_fn, timeout=5.0)
```

---

### 3.00 知识资产归档系统 — 双机制并行架构 📚

**位置**：`_memory/tools/_auto_archive.py` + `_gui_knowledge_archive_fastapi.py`  
**职责**：自动/手动归档知识资产到 `knowledge_base/` 目录，支持 12 种分类

#### 架构概述

CFA 知识库归档系统采用**双机制并行**架构：

| 机制 | 文件 | 使用场景 | 调用方式 |
|------|------|---------|----------|
| **离线归档** | `_auto_archive.py` (299行) | AI 自动归档 | Python API / 命令行 |
| **GUI 归档** | `_gui_knowledge_archive_fastapi.py` (438行) | 用户手动管理 | HTTP API (Web UI) |

**共享资源**：
- ✅ 同一配置文件：`tools/_memory_/config/knowledge_archive_config.json`
- ✅ 同一归档目录：`knowledge_base/`
- ✅ 同一索引文件：`INDEX.md`

#### 离线归档工具

**命令行用法**：
```bash
# 归档指定文件
python tools/_auto_archive.py --file "path/to/doc.md"

# 直接传入内容
python tools/_auto_archive.py --content "# 标题\n\n> **标签**: 经验, 教训\n\n内容..."

# 仅检测类型（不实际归档）
python tools/_auto_archive.py --file "doc.md" --dry-run
```

**Python API**：
```python
from tools._auto_archive import auto_archive

result = auto_archive(
    content="# CFA 修复经验\n\n> **标签**: 经验, Bug, 修复\n\n内容...",
    file_path="可选的原始文件路径"
)

if result.get('archived'):
    print(f"✅ 归档成功: {result['file']}")
```

**集成点**：
- 集成到 `cfamonitor.py` 自动挂载流程（步骤4）
- 会话结束时自动扫描并归档新知识资产

#### GUI 归档系统

**技术栈**：
- 后端：FastAPI RESTful API（10个端点）
- 前端：纯静态 HTML + JavaScript（`dist/gui/knowledge-base-viewer.html`）
- 通信：HTTP JSON API（`/api/knowledge-archive/*`）

**API 端点清单**：

| 端点 | 方法 | 功能 |
|------|------|------|
| `/api/knowledge-archive/list` | GET | 列出所有知识资产 |
| `/api/knowledge-archive/read` | GET | 读取文件内容 |
| `/api/knowledge-archive/stats` | GET | 统计信息 |
| `/api/knowledge-archive/config` | GET/POST | 配置管理 |
| `/api/knowledge-archive/detect` | POST | 检测并归档 |
| `/api/knowledge-archive/rebuild-index` | POST | 重建索引 |

**启动方式**：
```bash
python tools/_gui_server.py
# 访问 http://localhost:8899/knowledge-base-viewer.html
```

#### 分类体系

支持 12 种知识资产分类：

| 分类 | 关键词 | 目录 |
|------|--------|------|
| **designs** | 设计, 架构, 方案, 结构, 模块 | `knowledge_base/designs/` |
| **plans** | 规划, 计划, 路线, 演进, roadmap | `knowledge_base/plans/` |
| **reports** | 报告, 测试, 验证, 审查, review | `knowledge_base/reports/` |
| **summaries** | 总结, 回顾, 汇总, 盘点, overview | `knowledge_base/summaries/` |
| **experiences** | 经验, 教训, 踩坑, 实践, Bug, 修复 | `knowledge_base/experiences/` |
| **guides** | 指引, 教程, 入门, 指南, guide | `knowledge_base/guides/` |
| **analyses** | 分析, 对比, 比较, 评估, analysis | `knowledge_base/analyses/` |
| **instances** | 实例, 运行, 挂载, mount | `knowledge_base/instances/` |
| **decisions** | 决策, 选择, 权衡, decision | `knowledge_base/decisions/` |
| **rules** | 铁律, 原则, 规定, 规则, 规范 | `knowledge_base/rules/` |
| **documents** | 文档, 说明, 配置, 部署 | `knowledge_base/documents/` |
| **archives** | 归档, archive, 历史归档 | `knowledge_base/archives/` |

#### 标准化文件名格式

```
CFA_{标题}_{YYYYMMDD}_{版本}.{ext}

示例：
CFA_知识资产归档系统双机制并行架构_20260527_v1.md
CFA_Windows编码兼容方案_20260526_v2.md
```

#### INDEX.md 自动更新

每次归档后自动更新 `knowledge_base/INDEX.md`：
- 添加新文件链接
- 更新统计信息
- 保持分类索引

#### 验证机制

**验证脚本**: `tools/_verify_archive_system.py` (283行)

**测试项**:
1. ✅ 配置文件正确性
2. ✅ 目录结构完整性
3. ✅ INDEX.md 存在性
4. ✅ 文档分类正确性
5. ✅ 文件名格式规范性

**运行验证**:
```bash
python tools/_verify_archive_system.py
```

#### 关键经验

1. **配置路径统一**: 基于 `__file__` 构造绝对路径，避免相对路径冲突
2. **编码处理**: 所有文件读写使用 `encoding='utf-8'`
3. **双机制并行**: 离线自动 + GUI 手动，互不干扰
4. **验证优先**: 每次操作后验证完整性

---

### 3.1 cnx_chroma.py — 向量化核心 v3.1

**位置**: `_memory_/tools/cnx_chroma.py`
**版本**: v3.1 (2026-06-18)
**行数**: ~1545行

#### 核心功能

1. **配置驱动初始化**: 读取`_vectorize_config.json`配置
2. **向量化导入**: 使用 BGE-small-zh 512 维中文向量（通过 sentence-transformers）
3. **按源更新**: `--update-source <ID>` 删除指定源并重新导入
4. **并发控制**: 方案B+ (ChromaDB + SQLite)
5. **懒同步集成**: 与`_lazy_sync.py`协同工作

#### ⚠ 集合维度约束（误操作直接崩）

集合 `cfa_memory` 使用 **BGE-small-zh 512 维中文向量**。ChromaDB 默认 `embedding_function=None` 会走 MiniLM（384 维英文模型），查询必崩。

```python
# ✅ 正确：cnx_chroma.query() 自动用 BGE 512 维
r = query(col, "关键词", n_results=5)   # 内部传 query_embeddings=BGE_vector

# ❌ 禁止：直接调 col.query(query_texts=...) 触发 MiniLM 384 维
col.query(query_texts=["关键词"], n_results=5)  # 维度不匹配 → chroma.errors.InvalidArgumentError
```

`query()` 函数内置关键词降级兜底：BGE 模型不可用时自动切到 `_kw_fallback_query()`。

#### 环境变量

| 变量 | 值 | 作用 |
|------|-----|------|
| `CFA_USE_BGE` | `1` | 启用 BGE-small-zh（必须设，否则查不到） |

#### 使用方式

```bash
set CFA_USE_BGE=1
python tools/cnx_chroma.py --init         # 重建索引
python tools/cnx_chroma.py --query "xxx"  # 查询
python tools/cnx_chroma.py --stats        # 统计
```

**命令行参数**：

| 参数 | 说明 | 示例 |
|------|------|------|
| `--init` | 初始化向量库 + 导入全部记忆 | `python cnx_chroma.py --init` |
| `--query "xxx"` | 查询（BGE 向量化 → 检索） | `python cnx_chroma.py --query "冷启动"` |
| `--add "t" "c"` | 新增一条记忆到向量库 | `python cnx_chroma.py --add "标题" "内容"` |
| `--stats` | 查看向量库统计 | `python cnx_chroma.py --stats` |

**BGE 模型路径**：`_memory/deps_tools/models/bge-small-zh-v1.5/`（95MB safetensors）

**关键函数**：

| 函数 | 说明 |
|------|------|
| `query(collection, text, n_results)` | **主查询入口**。自检 CFA_USE_BGE → BGE 512 维 / 关键词降级 |
| `_get_embedding_fn()` | 返回 BGE 的 `model.encode` 方法（缓存全局单例） |
| `_kw_fallback_query(collection, text, n)` | BGE 不可用时关键词匹配降级 |
| `init_vector_db()` | 全量初始化：读取 MEMORY.md + BOOKMARKS.md → 提取段落 → 写入向量库 |
| `add_entry(title, content)` | 新增记忆：写入文件 + 向量库 + 更新关联索引 |
| `safe_count(col)` | 索引损坏返回 0 不崩 |
| `_cleanup_temp_dir()` | TTL 两阶段清理 chroma_tmp 过期临时文件 |

**TEMP/TMPDIR 重定向**：ChromaDB/SQLite 临时文件写入 `data/chroma_tmp/`。

#### 变更历史

| 版本 | 日期 | 变更 |
|------|------|------|
| v3.1 | 2026-06-18 | 修复 BGE 512 维查询路径；添加关键词降级；修正 README/DEVELOP 错误引导 |
| v3.0 | 2026-05-26 | BGE 集成；并发控制；懒同步

---

### 3.1.5 向量化懒同步与并发治理 v2.0 🆕

**位置**：`_memory_/tools/_lazy_sync.py` + `_sync_documents.py`  
**版本**：v2.0 (2026-05-28)  
**职责**：懒同步自动向量化 + 双集合一致性 + GIL解耦 + 并发互斥

#### 架构概述

CFA 向量化系统采用**双集合 + 子进程解耦 + 互斥锁**架构：

| 组件 | 文件 | 职责 | 运行方式 |
|------|------|------|----------|
| **懒同步主逻辑** | `_lazy_sync.py` (800+行) | 监控文件变更 + 调度向量化 | 独立线程 + 异步 |
| **cfa_memory同步** | `cnx_chroma.py --init` | Python代码向量化 | 子进程 |
| **documents同步** | `_sync_documents.py` (198行) | Markdown文件向量化 | 子进程（独立GIL） |
| **互斥锁** | `_gui_server.py` | 防止并发冲突 | threading.Lock() |

**核心设计**：
```mermaid
graph TB
    A[懒同步定时器触发] --> B{获取互斥锁}
    B -->|成功| C[两步向量化]
    B -->|失败| D[跳过本次同步]
    C --> E[步骤1: cnx_chroma.py]
    C --> F[步骤2: _sync_documents.py]
    E --> G[cfa_memory集合]
    F --> H[documents集合]
    G --> I[释放互斥锁]
    H --> I
```

#### 双集合一致性修复

**问题背景** (2026-05-28):
- `cfa_memory` 集合：2725条（Python代码，`cnx_chroma.py --init` 更新）
- `documents` 集合：243条（Markdown文件，仅手动重建时更新）
- **根因**：`run_vectorize()` 只调用 `cnx_chroma.py`，从不更新 `documents`

**修复方案**：

1. **新增 `_sync_documents.py` 子进程脚本**：
```python
"""
同步 documents 集合 - Markdown文件
独立子进程运行，避免阻塞主进程
"""
def main():
    # 1. 加载向量库配置
    config = json.loads(VECTORIZE_CONFIG_PATH.read_text(encoding='utf-8'))
    
    # 2. 遍历所有启用的源
    for source in config['static_sources']:
        if not source['enabled']:
            continue
        
        # 3. 增量更新 .md/.txt/.json 文件
        for file_path in source_path.rglob(pattern):
            doc_id = str(file_path.relative_to(BASE_DIR))
            existing = collection.get(ids=[doc_id])
            
            # 4. 检查是否需要更新
            if indexed_at >= file_mtime:
                continue  # 未修改，跳过
            
            # 5. upsert 到 ChromaDB
            collection.upsert(
                ids=[doc_id],
                documents=[content[:10000]],
                metadatas=[metadata]
            )
```

2. **修改 `run_vectorize()` 两步向量化**：
```python
def run_vectorize():
    # 步骤1: 更新 cfa_memory (Python代码)
    result1 = subprocess.run([sys.executable, 'cnx_chroma.py', '--init'])
    
    # 步骤2: 更新 documents (Markdown文件)
    result2 = subprocess.run([sys.executable, '_sync_documents.py'])
```

**修复效果**：
- `documents` 从 243条 → 381条 (+138条)
- 总计 2968 → 3412 (+444条)
- 目标文件成功入库

#### GIL解耦 — 子进程化

**问题背景**:
- 向量化运行期间，所有GUI页面无法跳转
- API响应时间从正常的15ms飙升到5-30秒

**根因分析**:
```python
# _lazy_sync.py 中直接调用 sync_documents_collection()
def sync_documents_collection():
    collection = client.get_or_create_collection("documents")
    for file_path in files:
        collection.upsert(...)  # CPU密集操作，持有GIL
```

**Python GIL机制**:
- 多线程共享同一个GIL锁
- CPU密集型操作（ChromaDB upsert）持续占用GIL
- FastAPI事件循环线程被阻塞，无法处理HTTP请求

**修复方案**: 异步子进程调用

```python
# 原来：进程内调用（共享GIL，阻塞事件循环）
sync_documents_collection()  # ❌ 阻塞

# 修改后：异步子进程调用（独立GIL，不阻塞）
returncode, stdout, stderr = await run_async_subprocess(
    [sys.executable, str(SYNC_DOCUMENTS_SCRIPT)],
    cwd=str(BASE_DIR),
    timeout=180
)  # ✅ 不阻塞
```

**`run_async_subprocess` 实现**：
```python
async def run_async_subprocess(cmd, cwd, timeout):
    kwargs = {}
    if sys.platform == 'win32':
        kwargs['creationflags'] = subprocess.BELOW_NORMAL_PRIORITY_CLASS
    
    process = await asyncio.create_subprocess_exec(
        *cmd, cwd=cwd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        **kwargs
    )
    
    try:
        stdout, stderr = await asyncio.wait_for(
            process.communicate(), 
            timeout=timeout
        )
    except asyncio.TimeoutError:
        process.kill()
        raise
```

**修复效果**:
- API响应时间: 5-30秒 → 15-60ms (提升100-2000倍)
- 向量化运行期间GUI完全流畅
- 低优先级子进程，不影响系统响应

#### 并发互斥锁

**问题背景**:
- 手动重建和懒同步可能同时触发向量化
- 两个进程同时操作ChromaDB SQLite数据库
- 风险：SQLite锁争用、数据损坏

**实现方案**：

```python
# ═══ 向量化互斥调度锁 ═══
_vectorize_mutex = threading.Lock()
_vectorize_owner = None

def acquire_vectorize_lock(owner: str, timeout: float = 5.0) -> bool:
    global _vectorize_owner
    acquired = _vectorize_mutex.acquire(timeout=timeout)
    if acquired:
        _vectorize_owner = owner
    return acquired

def release_vectorize_lock(owner: str):
    global _vectorize_owner
    if _vectorize_owner == owner:
        _vectorize_owner = None
        try:
            _vectorize_mutex.release()
        except RuntimeError:
            pass

def get_vectorize_lock_status() -> dict:
    return {
        "locked": _vectorize_mutex.locked() if hasattr(_vectorize_mutex, 'locked') else _vectorize_owner is not None,
        "owner": _vectorize_owner
    }
```

**两端都需获取锁**：

```python
# 手动重建 - 获取失败则报错
if not acquire_vectorize_lock("rebuild:index", timeout=3.0):
    raise RuntimeError("向量化正在运行，请稍后再试")

# 懒同步 - 获取失败则跳过
if not acquire_vectorize_lock("lazy_sync"):
    logger.info("向量化锁获取失败，跳过本次同步")
    return
```

**锁状态API**：
```python
@app.get("/api/vector/lazy-sync/status")
async def lazy_sync_status():
    lock_status = get_vectorize_lock_status()
    return {
        "success": True,
        **_lazy_sync_status,
        "vectorize_lock": lock_status
    }
```

#### 进度条合并轮询

**问题背景**:
- `refreshVectorStatus()` 只轮询 `/api/vector/rebuild-status`
- 懒同步期间始终返回 `{running: false}`
- 用户看不到懒同步进度

**修复方案**：

```javascript
async function refreshVectorStatus() {
    // 同时轮询两个 API
    const [rebuildRes, lazyRes] = await Promise.all([
        fetch('/api/vector/rebuild-status'),
        fetch('/api/vector/lazy-sync/status')
    ]);
    
    const data = await rebuildRes.json();
    const lazyData = await lazyRes.json();
    
    // 优先级: 手动重建 > 懒同步
    if (data.running) {
        // 显示手动重建进度
        progressText.textContent = `${data.progress}% - ${data.message}`;
    } else if (lazyData.running && lazyData.progress > 0) {
        // 显示懒同步进度
        progressText.textContent = `[懒同步] ${lazyData.progress}% - ${lazyData.message}`;
    }
}
```

#### PyInstaller打包配置

**必须添加子进程脚本为数据文件**：

```powershell
$pyinstallerCmd += "--add-data", "_sync_documents.py;."
$pyinstallerCmd += "--add-data", "cnx_chroma.py;."
$pyinstallerCmd += "--add-data", "_auto_index.py;."
```

**原因**: 子进程脚本需要独立运行，不能编译进exe。

#### 关键经验

1. **Python GIL限制**: 多线程不适合CPU密集型任务，必须用子进程
2. **双集合一致性**: 明确每个集合的数据源和更新时机
3. **进度条实时性**: 前端轮询必须覆盖所有可能的状态源
4. **并发安全**: 多个入口可能同时触发同一操作，必须有互斥机制

#### 相关文档

- [CFA向量库双集合一致性修复报告](../knowledge_base/reports/CFA向量库双集合一致性修复与GIL解耦报告_20260528.md)
- [CFA向量化系统并发治理经验](../knowledge_base/experiences/CFA向量化系统并发治理与GIL解耦经验_20260528.md)

---

### 3.2 `_qvec.py` — 快速向量搜索

**位置**：`_memory/tools/_qvec.py`
**职责**：向量搜索 + 关联索引 + 涟漪检索（MFLOW 2.0 主检索路径）

**命令行参数**：

| 参数 | 说明 |
|------|------|
| `"query"` | 基础向量搜索 |
| `--json` | JSON 格式输出 |
| `--ripple` | 开启涟漪检索（二跳） |
| `--source MEMORY.md` | metadata 源文件过滤 |
| `--n 5` | 返回条数 |
| `--min-score 0.3` | 最低阈值 |

**查询增强（`_augment_query()`）**：
- 检测中文/英文句子混合
- 自动生成多个查询变体（中文为主、英文为主、术语拆分）
- 多查询合并去重

**分数量化**：
```
score = 1 - min(dist, 2.0)
```
- 关联索引命中 → score = 1.0（最高优先级）
- 向量搜索 → score = 1 - L2距离（归一化到 0~1）
- NaN 距离 → score = 0.0（自动过滤）
- 默认阈值 `min_score = 0.3`
- 带 metadata 过滤时阈值提升至 `0.5`

**涟漪检索（--ripple）**：
```
用户输入
  │
  ├── 关联索引命中？ → score=1.0 直接返回
  │
  ▼
第一跳：BGE 向量搜索 Top N
  │
  ▼
实体提取：LLM 提取核心实体词（规则 fallback）
  │
  ▼
第二跳：实体词做关键词检索 + metadata 过滤
  │
  ▼
合并去重 → 置信度排序
```

---

### 3.3 `_ripple.py` — 涟漪检索 v2

**位置**：`_memory/tools/_ripple.py`
**职责**：独立版涟漪检索（含实体提取 + 二跳检索）

与 `_qvec.py --ripple` 的区别：
- `_ripple.py` 是独立脚本，输出更详细（含实体列表、跳次信息）
- `_qvec.py --ripple` 是轻量集成版，供 AGENTS.md 检索链调用

**流程**：
1. 关联索引前置匹配
2. BGE 向量搜索（第一跳 Top N）
3. 规则/LLM 实体提取
4. 关键词二次检索（第二跳）
5. 合并去重 → 排序输出

**实体提取**：
- 优先通过 `qwen_api` LLM 提取核心实体词
- LLM 不可达时使用规则 fallback（提取文本中的引号词、文件路径、函数名等）

---

### 3.4 `_auto_index.py` — 自动索引钩子

**位置**：`_memory/tools/_auto_index.py`
**职责**：在记忆写入时自动触发索引更新

**命令行参数**：

| 参数 | 说明 |
|------|------|
| `--init` | 从 MEMORY.md 全量重建索引（向量 + 关联索引） |
| `--sync` | 增量同步：补齐 ChromaDB 缺失的索引条目 |
| `--stats` | 关联索引健康报告 |
| `--add "title" "content"` | 新增索引（LLM 提取关键词 → 更新关联索引） |
| `--use-llm` | 启用 LLM 关键词提取（默认使用规则提取） |

**关联索引数据结构**（`ASSOCIATIVE_INDEX.json`）：
```json
{
  "MEMORY_132": {
    "title": "✅ BGE 中文向量模型成功部署",
    "keywords": ["BGE", "向量模型", "中文"],
    "source": "MEMORY.md",
    "section": "FPK 封装经验教训"
  },
  ...
}
```

**关键词索引数据结构**（`KEYWORD_INDEX.json`）：
```json
{
  "冷却": ["MEMORY_047", "MEMORY_003"],
  "BGE": ["MEMORY_132"],
  ...
}
```

### 3.5 `_qwen_harness.py` — 千问三问强制链 🚦

**位置**：`_memory/tools/_qwen_harness.py`
**职责**：AGENTS.md ④.5 广播强制关卡，独立于 QwenPaw 的物理闸门（stdlib only）

```bash
python _qwen_harness.py plan "我要修改数据服务器"
python _qwen_harness.py blind "我准备删除旧接口，可能影响哪些调用方？"
python _qwen_harness.py verify "最终方案保留旧接口，风险可控"
```

**输出格式**：JSON `{passed, stage, summary, detail}`，退出码 0=通过 1=未通过
**触发规则**：Q2 发现盲点 → 修正 → 回 Q1 → Q2 → Q3
**多主机 fallback**：共享 `_qapi_config.py` API 主机链

### 3.6 `_code_review_gateway.py` — Q4 代码审查网关 🛡️

**位置**：`_memory/tools/_code_review_gateway.py`
**职责**：功能性修复前将「方案+全部修改代码」联合送审，多轮迭代直至通过

**背景**：Q1 只审方案跳过代码细节，Q4 填补「方案通过但代码有隐患」的断层

```bash
# 文件模式
python _code_review_gateway.py --plan-file ../_cache/Q1_PLAN.md --code-file changes.diff --round 1

# 内联模式
python _code_review_gateway.py --plan-inline "方案" --code-inline "代码"
```

**返回 JSON**：`{passed, round, issues[], suggestions[], summary}`
**关键设计**：
- **模式 A（外循环）**：agent 管迭代（改代码 → 重新提交 → round+1）
- 多主机 fallback（同 `_qapi_config.py`）
- 每轮结果追加到 `AUDIT_LOG.md`
- 绕过检测：功能性修复未调用本脚本 → 判定为绕过 Q4

---

### 3.7 `agent_worker.py` — CFA 外部监工脚本 v5.3 🧠

**位置**：`_memory/tools/agent_worker.py`
**职责**：轮询 TASK.md → 发现待办 → 通过 agents chat --background 唤醒目标 Agent
**注意**：本脚本是**独立进程**，不依赖 QwenPaw 内置包，通过 subprocess 调 qwenpaw.cmd

#### 架构定位

监工系统是 CFA 架构的外部触发器，独立于 Agent 会话运行：
- Agent 在会话中写 TASK.md 待办 → 会话结束
- agent_worker 独立轮询（10s 间隔）→ 检测到 `- [ ]` 条目
- 调用 `qwenpaw agents chat --background` 推送任务
- 目标 Agent 被唤醒 → 处理任务 → 标记 TASK.md `[x]`
- agent_worker 检测到 `[x]` → 清空 hash → 等待下一个任务

#### v5.3 核心变更（2026-05-17）

**分身爆炸修复**——四层防御机制防止 `agents chat --background` 多次 spawn 实例：

| 防御层 | 值 | 代码位置 |
|-------|-----|---------|
| **60s 冷却窗口** | `COOLDOWN_SEC = 60` | 在 hash 比较之前，检查距上次推送时间 |
| **最大推送次数** | `MAX_PUSH_COUNT = 2` | hash 匹配时检查 `push_count >= MAX_PUSH_COUNT` |
| **提醒间隔** | `REMINDER_SEC = 900`（15 分钟） | 同 hash 超时后再次推送的等待时间 |
| **push_count 追踪** | 有状态 | 写入 `agent_state.json`，hash 清空时重置 |

**决策日志示例**：
```log
> [v5 决策] hash=3298440b56f89a69, last_hash=, last_push=22962s ago
> [冷却] 距上次推送仅 22s (< 60s)，跳过推送
```

**分身爆炸根因回顾**（2026-05-17 凌晨）：
1. 进程 crash 后 `last_pushed_hash` 未持久化 → 重启后重推
2. 300s 提醒太激进 → 分身没处理完就 spawn 第二个
3. 无冷却窗口 → 多进程竞争时秒级内多次推送
4. 无推送次数上限 → 理论上无限重推

#### 使用方式

```bash
# 前台运行（调试）
python agent_worker.py

# 后台运行（生产）
python agent_worker.py --daemon

# 单次执行
python agent_worker.py --once
```

#### 关键配置（代码内常量）

| 常量 | 值 | 说明 |
|------|-----|------|
| `TARGET_AGENT_ID` | `rts20260428` | 目标 Agent |
| `FROM_AGENT_ID` | `cfa_supervisor` | 来源标识 |
| `STATE_POLL_SEC` | 10 | 轮询间隔（秒） |
| `COOLDOWN_SEC` | 60 | 推送冷却窗口（防重推） |
| `REMINDER_SEC` | 900 | 超时提醒间隔（15 分钟） |
| `MAX_PUSH_COUNT` | 2 | 同一 hash 最大推送次数 |
| `QWENPAW_CMD` | `D:\Program Files\QwenPaw\qwenpaw.cmd` | QwenPaw CLI 路径 |

#### 状态文件

路径：`_memory/tools/agent_state.json`

```json
{
  "status": "idle",
  "next_task": "",
  "last_error": "",
  "last_pushed_hash": "",
  "last_push_time": "",
  "push_count": 0
}
```

- `last_pushed_hash`：已推送任务的 md5 哈希，防止重复推送
- `push_count`：同一 hash 已推送次数（上限 MAX_PUSH_COUNT）
- 监工检测到 `[x]` 后自动清空 hash 和 push_count

#### 已知问题和教训（原始记录）

**1. TASK.md 格式要求**
任务条目必须严格以 `- [ ]` 开头（dash + space + bracket + space + bracket），否则 `find("- [ ]")` 匹配不到。
`### N. [ ]` 格式虽然 Markdown 渲染正确，但代码逻辑跳过。

**2. subprocess GBK 编码崩溃**
症状：`UnicodeDecodeError: 'gbk' codec can't decode byte 0x85`
根因：subprocess.run(capture_output=True, text=True) 在 Windows 中文系统上用 GBK 解码 UTF-8 输出
修复：加 encoding='utf-8', errors='replace'

**3. Windows GBK终端emoji编码错误（2026-05-24固化）**
症状：`UnicodeEncodeError: 'gbk' codec can't encode character '\U0001f7e1'`
根因：Windows PowerShell 默认使用 GBK 编码，无法输出 Unicode emoji（如 📂、📊、🔍、🟡、💡等）
修复方案（三选一）：
  - **方案A（推荐）**：使用ASCII文本标识替代emoji
    - 🔍 → [查询]
    - 💡 → [提示]
    - 📋 → [列表]
    - 🟡 → [HIGH]
    - ✅ → [启用]
    - ⏸️ → [暂停]
  - **方案B**：使用try-except捕获UnicodeEncodeError，fallback到ASCII
    ```python
    try:
        print(f"🔍 查询: {query}")
    except UnicodeEncodeError:
        safe_line = f"🔍 查询: {query}".encode('ascii', errors='replace').decode('ascii')
        print(safe_line)
    ```
  - **方案C**：使用正则表达式过滤所有emoji字符
    ```python
    import re
    clean = re.sub(r'[\U0001F300-\U0001FFFF\U00002000-\U00002BFF\uFE00-\uFE0F\u200D\u20E3]', '', msg)
    ```
已修复文件：
  - `tools/cnx_chroma.py`（show_stats, demo_query, list_configured_sources函数）
  - `tools/agent_worker.py`（log函数，使用方案C）
  - `tools/_license_enforcer.py`（log函数，使用方案B）
  - `tools/_auto_index.py`（使用方案C）
  - `tools/_ripple.py`（使用方案C）
预防规范：
  - ❌ 不要在print()中直接使用emoji
  - ✅ 使用ASCII文本标识（[查询]、[提示]、[启用]等）
  - ✅ 或添加UnicodeEncodeError异常处理

**4. QwenPaw 后端端口漂移**
agent_worker 启动时通过 _ports_auto.json 缓存 + TCP 扫描发现 API 端口。
手动更新 `_memory/tools/_ports_auto.json` 可提速。

**5. agents chat --background 的实例隔离**
触发后的目标 Agent 在独立运行上下文中执行，与当前会话完全隔离。
Agent 实例能正常使用工具（browser、read_file、write_file 等），写同一套 `_memory/`。
但两个实例互不知晓对方的存在。

---

## 4. CFA GUI 系统

> **核心定位**: CFA意识流操作系统的可视化控制中心，提供配置管理、状态监控、知识资产浏览等全链路GUI支持。

### 4.1 GUI架构概览

**技术栈**:
- **后端**: FastAPI + Uvicorn (ASGI)
- **前端**: 原生HTML/CSS/JavaScript (无框架依赖)
- **打包**: PyInstaller (--onefile --windowed)
- **通信**: RESTful API (JSON)

**架构设计**:
```
┌─────────────────────────────────────────┐
│         CFA-GUI.exe (8.53 MB)           │
├─────────────────────────────────────────┤
│  前端 (dist/gui/)                       │
│  ├─ index.html        (Dashboard)       │
│  ├─ config.html       (配置中心,15TAB) │
│  ├─ memory.html       (记忆浏览器)      │
│  └─ agent.html        (Agent控制中心) 🆕 │
├─────────────────────────────────────────┤
│  后端 (_gui_server.py, ~6600行)          │
│  ├─ FastAPI Router                      │
│  ├─ 状态API (18端点)                    │
│  ├─ Agent API (6端点) 🆕                │
│  ├─ 配置API                             │
│  ├─ 向量化API                           │
│  └─ 知识归档API                         │
├─────────────────────────────────────────┤
│  依赖库                                 │
│  ├─ fastapi                             │
│  ├─ uvicorn                             │
│  ├─ zmq (Agent通信)                     │
│  └─ psutil                              │
└─────────────────────────────────────────┘
```

**核心特性**:
- ✅ 单文件打包 (8.53 MB)
- ✅ 15个功能TAB
- ✅ 30个API端点 (含6个Agent端点)
- ✅ 懒加载机制 (TAB切换<500ms)
- ✅ 响应式设计 (自适应屏幕)
- ✅ 实时状态监控
- ✅ Agent控制中心 (独立页面, 5s自动刷新)

### 4.2 前端结构

**文件清单**:

| 文件 | 大小 | 行数 | 功能 |
|------|------|------|------|
| `index.html` | ~27 KB | ~810 | 首页Dashboard (状态概览+快速操作) |
| `config.html` | 266 KB | ~7450 | 配置中心 (15个TAB) |
| `memory.html` | ~26 KB | ~680 | 记忆浏览器 (文件查看+搜索) |
| `agent.html` | ~24 KB | ~556 | Agent控制中心 (性能+协调器+配置) 🆕 |

**资源依赖**:
- Chart.js (CDN) - 图表可视化
- FontAwesome (CDN) - 图标库
- 无其他外部依赖

### 4.3 后端API路由

**核心模块**: `_gui_server.py` (6632行)

**API端点清单**:

#### 状态监控API (7个)

| 端点 | 方法 | 功能 | 响应大小 |
|------|------|------|----------|
| `/api/health` | GET | 健康检查 (系统+内存+向量库) | ~246 B |
| `/api/status/memory` | GET | 记忆文件状态 (统计+列表) | ~2 KB |
| `/api/status/vector` | GET | 向量库状态 (条目+健康度) | ~112 B |
| `/api/status/cache` | GET | 缓存状态 (热缓存+索引) | ~160 B |
| `/api/status/license` | GET | 授权状态 (已激活/未激活) | ~92 B |
| `/api/status/fcg` | GET | FCG循环状态 | ~124 B |
| `/api/status/system` | GET | 系统状态 (CPU/内存/磁盘) | ~500 B |

#### 授权管理API (4个)

| 端点 | 方法 | 功能 |
|------|------|------|
| `/api/license/status` | GET | 授权详情 (硬件ID+到期时间) |
| `/api/license/hardware_id` | GET | 获取硬件ID |
| `/api/license/activate` | POST | 激活授权 (License Key) |
| `/api/license/verify` | POST | 验证授权 |

#### 配置管理API (4个)

| 端点 | 方法 | 功能 | 响应大小 |
|------|------|------|----------|
| `/api/config/basic` | GET | 基础配置 (路径+端口) | ~187 B |
| `/api/config/templates` | GET | 配置模板列表（新手/进阶/专家三档预设，一键降低学习门槛） | ~279 B |
| `/api/config/tabs` | GET | TAB配置 (15个TAB定义) | ~1.2 KB |
| `/api/memory/list` | GET | 记忆文件完整列表 | ~95 KB |

#### 向量化API (1个)

| 端点 | 方法 | 功能 |
|------|------|------|
| `/api/vector/l4-stats` | GET | L4杂物库统计 |

#### 技能管理API (1个)

| 端点 | 方法 | 功能 | 响应大小 |
|------|------|------|----------|
| `/api/skills/list` | GET | 技能列表 (33个技能) | ~4.4 KB |

#### 千问管理API (1个)

| 端点 | 方法 | 功能 |
|------|------|------|
| `/api/qwen/stats` | GET | 千问调用统计 (费用+次数) |

#### 检索系统API (2个)

| 端点 | 方法 | 功能 |
|------|------|------|
| `/api/search/diagnostics` | GET | 检索质量诊断 |
| `/api/search/index-status` | GET | 索引状态监控 |

#### 闸门验证API (1个)

| 端点 | 方法 | 功能 |
|------|------|------|
| `/api/gate/verify` | GET | 红线文件完整性验证 |

#### 元监控层（Watchdog）API (5个)

| 端点 | 方法 | 功能 |
|------|------|------|
| `/api/watchdog/status` | GET | 元监控状态（12个脚本健康度+告警） |
| `/api/watchdog/report` | GET | 元监控完整报告 |
| `/api/watchdog/last_run` | GET | 各脚本最后运行时间 |
| `/api/watchdog/hot-cache-status` | GET | 热缓存状态（条目数+最后加载时间） |
| `/api/watchdog/hot-cache-refresh` | POST | 触发刷新热缓存 |

#### Agent API (6个) 🆕

| 端点 | 方法 | 功能 | 数据来源 |
|------|------|------|----------|
| `/api/agent/status` | GET | Agent基本状态（连接/运行时间/模式） | ZMQ → get_status |
| `/api/agent/full-status` | GET | 完整状态（性能/协调器/空闲/模块/日志） | ZMQ → get_status |
| `/api/agent/perf-report` | GET | PerfMonitor详细性能报告 | ZMQ → get_perf_report |
| `/api/agent/coordinator` | GET | Coordinator多AI实例+文件锁 | ZMQ → get_coordinator_status |
| `/api/agent/knowledge` | GET | 知识库状态 | ZMQ → get_knowledge_state |
| `/api/agent/config` | POST | 配置热更新（风暴策略/调参等） | ZMQ → update_config |

> 所有Agent端点通过ZeroMQ REQ/REP转发到cfa_agent.py，GUI作为Agent的ZMQ客户端。

> **⚠️ 路由注册顺序约束**：所有 `@app.get/post` 必须在 `app.mount("/", StaticFiles(...))` **之前**定义，否则会被静态文件服务拦截返回 404。

**总计**: 33个API端点

### 4.3.5 审批系统 — 全链路双通道 🆕

**位置**：`_gui_server.py` (中间件 + API) + `dist/gui/approval.html` (前端)
**版本**：v2.0 (2026-05-28)
**职责**：MG模式下拦截高危操作 → 生成审批请求 → 全局悬浮窗通知 → Web/文字双通道审批

#### 架构概述

CFA审批系统采用**拦截→通知→审批→验证**全链路架构：

| 组件 | 位置 | 职责 |
|------|------|------|
| **闸门中间件** | `_gui_server.py:175-282` | 拦截POST/PUT/DELETE，MG模式下强制闸门检查 |
| **审批通知中间件** | `_gui_server.py:363-433` | HTML注入悬浮窗到所有页面 |
| **悬浮窗组件** | `_gui_server.py:295-361` | 内联HTML+JS：拖动、轮询、动画 |
| **文字审批API** | `_gui_server.py:2565-2680` | 解析“允许/拒绝”，调用pass_gate |
| **审批页面** | `dist/gui/approval.html` | Web审批中心，卡片式中文展示 |
| **审批存储** | `_APDict` (auto-persist) | 自动持久化到 `_cache/approval_queue.json`，重启不丢失 |

**全链路流程**：
```mermaid
graph TB
    A[AI发起修改请求] --> B{MG模式?}
    B -->|否| C[直接执行]
    B -->|是| D[闸门检查]
    D -->|通过| C
    D -->|未通过| E[生成审批请求+403]
    E --> F[悬浮窗红点闪烁]
    F --> G{用户选择审批方式}
    G -->|Web| H[/approval 页面点击审批]
    G -->|文字| I[对话框回复'允许']
    H --> J[GateChecker.pass_gate]
    I --> J
    J --> K[闸门通过,操作放行]
```

#### 闸门自保护（Gate Lock）

> 修改 `_enforcement_monitor.py` 或 `_write_intent.py` 必须经过审批队列，
> AI 无法自行绕过。详见 `AGENTS_L1.md §闸门自保护`。

**检查逻辑** (`_enforcement_monitor.py:check_knowledge_archive()`):
1. 执行 `git log --oneline -1` 检测闸门文件是否最近被修改
2. 若已修改，查询 WriteIntent 的 `gate_approval` 记录
3. 过滤条件：`request_id` 以 `gc_` 开头 + `actor="user"`
4. 无匹配记录 → 返回 `level: "restrict"` → 闸门拦截
5. 有匹配记录 → 返回正常 level → 放行

`write_verification()` 中同样有此检查，双重保护。

**审批持久化**: `_APDict` 类自动在每次增删操作后保存到 `_cache/approval_queue.json`。
启动时自动加载历史审批记录，重启不丢失。

---

#### 闸门中间件 — 拦截与审批请求生成

```python
@app.middleware("http")
async def gate_check_middleware(request: Request, call_next):
    # 只拦截修改操作
    if request.method not in ["POST", "PUT", "DELETE", "PATCH"]:
        return await call_next(request)
    
    # 路径豁免判断（优先级：gate_required > skip）
    gate_required_paths = ["/api/config/architect-mode"]  # 模式切换必须审批
    skip_paths = ["/api/status", "/api/approve/", "/api/config/"]
    
    is_gate_required = any(path == p for p in gate_required_paths)
    is_skip = any(path.startswith(p) for p in skip_paths)
    if is_skip and not is_gate_required:
        return await call_next(request)
    
    # MG模式下检查闸门
    if mode == "MANDATORY_GATE":
        result = checker.check_gate(f"API调用: {path}", op_type)
        if not result['can_execute']:
            request_id = str(uuid.uuid4())[:8]
            _pending_approvals[request_id] = {
                "request_id": request_id,
                "operation": op_type,
                "target": path,
                "missing_gates": missing,
                "timeout_seconds": 300,
                "session_id": request.headers.get("X-Session-ID", "")
            }
            # 返回403 + 双通道提示
            return JSONResponse(status_code=403, content={
                "message": f"🔒 需要审批\n📌 方式: ① Web审批中心 ② 回复'允许'",
                "approval_channels": ["web", "text"],
                "request_id": request_id
            })
```

#### 全局悬浮窗注入 — FastAPI中间件

```python
@app.middleware("http")
async def approval_notify_middleware(request: Request, call_next):
    # 1. 清除缓存验证头（防止304导致无法注入）
    scope["headers"] = filtered  # 移除 if-none-match, if-modified-since
    
    # 2. 读取响应体（8秒超时保护）
    body = await asyncio.wait_for(_read_body(), timeout=8.0)
    
    # 3. 在</body>前注入悬浮窗
    if '</body>' in html and 'cfa-aw' not in html:
        html = html.replace('</body>', f'{_APPROVAL_WIDGET_HTML}\n</body>')
    
    # 4. 移除content-length，设置no-cache
    headers = {k: v for k, v in response.headers.items()
               if k.lower() not in ('content-length', 'transfer-encoding', 'etag')}
    headers['cache-control'] = 'no-cache, no-store, must-revalidate'
```

**悬浮窗特性**：
- `position:fixed` + `backdrop-filter:blur(8px)` 毛玻璃效果
- 可拖动（`getBoundingClientRect()` 兼容fixed定位）
- 每5秒轮询 `/api/approve/pending`
- 红点闪烁动画 + 待审批计数
- 8秒超时保护，返回自动刷新轻量页面

#### 文字审批API — 双通道闭环

```python
@app.post("/api/approve/text")
async def approve_by_text(body: dict):
    # 解析用户意图（支持中英文多种表达）
    if action in ['允许', '同意', 'approve', 'yes', 'ok']:
        approved = True
    elif action in ['拒绝', 'reject', 'no', '不同意']:
        approved = False
    
    # 查找待审批请求（按session_id优先匹配同会话）
    lock = await _get_approval_lock()  # 异步锁保护
    async with lock:
        for gate in approval_req['missing_gates']:
            checker.pass_gate(gate, "文字审批通过", f"用户回复: {action}")
        del _pending_approvals[request_id]
```

#### 并发安全 — 审批锁

```python
_pending_approvals = {}
_approval_lock = None  # 延迟初始化

async def _get_approval_lock():
    global _approval_lock
    if _approval_lock is None:
        _approval_lock = asyncio.Lock()  # 首次使用时创建
    return _approval_lock
```

#### API端点清单

| 端点 | 方法 | 功能 |
|------|------|------|
| `/api/approve/pending` | GET | 获取待审批列表 |
| `/api/approve/text` | POST | 文字审批接口 |
| `/api/approve/{id}/approve` | POST | Web审批通过 |
| `/api/approve/{id}/reject` | POST | Web审批拒绝 |
| `/api/gates/verify` | GET | 闸门状态验证 |
| `/api/gates/status` | GET | 闸门状态查询 |

#### 关键经验

1. **Content-Length陷阱**: 注入后必须移除content-length头，否则响应截断
2. **304缓存问题**: 必须清除If-None-Match头 + 设置no-cache
3. **fixed定位拖动**: 使用`getBoundingClientRect()`而非`offsetLeft`
4. **路径豁免优先级**: `gate_required` > `skip`
5. **会话绑定**: session_id自动匹配同会话请求
6. **startup事件**: 后台任务必须在`@app.on_event("startup")`中启动
7. **超时保护**: 中间件读取body必须8秒超时

#### 相关文档

- [CFA审批系统全链路落地报告](../knowledge_base/reports/CFA审批系统全链路落地报告_20260528.md)
- [CFA审批系统全链路建设经验](../knowledge_base/experiences/CFA审批系统全链路建设经验_20260528.md)

### 4.4 TAB功能详解

**配置中心 (config.html)** - 15个TAB:

> **⚠️ 学习曲线降低的关键**：GUI的配置模板和配置管理大幅降低了使用门槛。
> 新开发者无需理解底层实现细节（向量库、锁机制、闸门验证等），
> 通过配置模板（新手/进阶/专家）即可快速上手，配置管理提供可视化操作界面。

#### TAB 1: 基础配置
- 系统路径配置（记忆库/工具/依赖目录）
- 服务端口配置
- 基础参数设置

#### TAB 2: 向量化
- 健康度监控
- 覆盖率检测
- 增量向量化开关
- L4杂物库管理 (统计/清理/导出)

#### TAB 3: FCG循环
- FCG状态监控
- 循环计数
- 矛盾处理

#### TAB 4: 授权
- 授权状态
- 硬件ID
- 激活/验证

#### TAB 5: 高级
- 端口配置
- 路径设置
- 主题切换

#### TAB 6: 技能管理
- 技能列表 (33个)
- 优先级系统 (P0-P10)
- 批量操作 (启用/禁用/导出/导入)
- 技能测试

#### TAB 7: 千问管理
- 调用统计 (今日/本月/总费用)
- 成本控制 (预算/告警/自动停止)
- API密钥管理

#### TAB 8: 认知架构
- CortexNet配置
- 标记管理
- MessageFlow消息流

#### TAB 9: 检索系统
- 检索质量诊断
- 索引状态监控
- 索引管理 (诊断/优化/重建)

#### TAB 10: AI行为
- 四维评分
- AI能动性设置
- 标记库管理

#### TAB 11: 配置管理
- 默认值管理
- 导入导出
- 备份恢复
- 配置状态概览

#### TAB 12: 配置模板
- **新手模式**：一键应用保守配置，适合初次使用
- **进阶模式**：平衡配置，适合日常使用
- **专家模式**：全功能开放，适合高级用户
- 快捷配置方案切换，无需手动调整每个参数

#### TAB 13: 并发控制
- 文件锁状态
- 死锁检测
- 锁优先级配置

#### TAB 14: 监控中心
- 系统资源监控 (CPU/内存/磁盘)
- 记忆库统计
- 向量库健康度
- 快速操作按钮

#### TAB 15: 备份中心
- 记忆库手动/自动备份
- 配置备份
- 备份恢复管理

### 4.4.5 Agent控制中心 🆕

**位置**: `dist/gui/agent.html` (556行)  
**架构**: 独立页面模式，与 memory.html 同级，通过首页导航栏进入  
**自动刷新**: 5秒轮询，页面不可见时暂停 (visibilitychange)

**页面结构**:

| 区域 | 内容 | 数据来源 |
|------|------|----------|
| 连接状态 | 渐变大色块(绿/红) + 运行时间 + 模式 + 事件数 | `/api/agent/full-status` |
| 性能仪表 | CPU/内存/线程/采样 4个环形图 + 均值/峰值 | `/api/agent/full-status` → performance |
| 空闲检测 | 活跃(绿)/空闲(橙) 徽章 + 空闲时长 | `/api/agent/full-status` → idle |
| Coordinator | AI实例表格 + 文件锁列表 | `/api/agent/coordinator` |
| 模块状态 | P2感知/行动 + P3主权 + P4审批 11个模块 | `/api/agent/full-status` → modules |
| 日志统计 | 文件数/总大小/已清理/磁盘限制 | `/api/agent/full-status` → log_stats |
| 配置热更新 | 风暴策略下拉 + 应用按钮 | `/api/agent/config` (POST) |

**技术特点**:
- CSS conic-gradient 环形仪表 (零依赖, 无需Chart.js)
- Promise.allSettled 并行请求 (full-status + coordinator 同时加载)
- visibilitychange 页面可见性轮询控制 (与 index.html/memory.html 同模式)

### 4.5 打包与部署

**构建脚本**: `build_exe.bat`

**PyInstaller配置** (`CFA-GUI.spec`):
```python
a = Analysis(
    ['_gui_server.py'],
    pathex=[],
    binaries=[],
    datas=[('dist/gui', 'gui')],  # 打包前端文件
    hiddenimports=['fastapi', 'uvicorn'],
    hookspath=[],
    runtime_hooks=[],
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name='CFA-GUI',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,  # UPX压缩
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,  # --windowed
)
```

**构建命令**:
```bash
pyinstaller CFA-GUI.spec
```

**构建输出**:
- **文件**: `dist/CFA-GUI.exe`
- **大小**: 8.53 MB
- **启动时间**: 5-8秒 (首次)
- **内存占用**: ~150 MB

**运行方式**:
```bash
# 双击运行
CFA-GUI.exe

# 或命令行启动
CFA-GUI.exe --port 8899
```

**访问地址**: `http://localhost:8899`

**性能指标**:
- 首页加载: < 2秒
- TAB切换: < 500ms (懒加载)
- API响应: < 100ms (平均)
- 最大响应: 95 KB (`/api/memory/list`)

### 4.5b Linux 自启动（supervisord）

当前容器使用 supervisord 作为 init 系统（PID 1），CFA agent 已注册为 supervisor 程序：

**配置位置**：`/etc/supervisor/conf.d/supervisord.conf`

```ini
[program:cfa-agent]
command=/app/venv/bin/python3 /app/working/_memory_/tools/cfa_agent.py
autostart=true
autorestart=true
priority=15
stopwaitsecs=30
stderr_logfile=/app/working/_memory_/logs/cfa-agent.err.log
stdout_logfile=/app/working/_memory_/logs/cfa-agent.out.log
environment=PYTHONUNBUFFERED="1",CFA_USE_BGE="1"
```

**控制脚本**：`deps_tools/cfa-ctl.sh`

```bash
deps_tools/cfa-ctl.sh {start|stop|restart|status|logs|install}
```

**进程关系**：
```
supervisord (PID 1)
  └── cfa_agent.py (主进程管理器)
        ├── gate_daemon.py (门控守护进程)
        └── start_gui.py → _gui_server.py (:8899)
```

### 4.6 开发规范

**新增API端点流程**:
1. 在`_gui_server.py`中添加路由
2. 实现业务逻辑
3. 添加错误处理
4. 测试API响应
5. 更新前端调用 (config.html)
6. 更新本文档

**前端开发规范**:
- 使用原生JavaScript (无框架)
- 懒加载TAB内容
- 统一错误提示 (toast)
- 响应式设计

**后端开发规范**:
- FastAPI Router模式
- 统一JSON响应格式
- 完整的错误处理
- 日志记录

---

## 5. 依赖管理体系（deps_tools）

**位置**：`_memory/deps_tools/`
**用途**：将 CFA 的 Python 依赖与 QwenPaw `site-packages` 解耦
**完整文档**：`_memory/deps_tools/README.md`

### 为什么需要

QwenPaw 重装后会清空所有 pip 包（`site-packages`），导致：
- `chromadb` 不可用 → 向量检索瘫痪
- `sentence-transformers` 不可用 → BGE 模型无法加载
- 所有 CFA 工具脚本报 `ImportError`

### 解决方案

```
deps_tools/
├── requirements.txt        # 依赖清单（chromadb, sentence-transformers 等）
├── _bootstrap.py           # 自举模块：将 _site/ 加入 sys.path
├── _ensure.bat             # 一键安装脚本（QwenPaw 重装后双击运行）
├── README.md               # 完整文档
├── _site/                  # pip install --target 目录（1.06GB，203文件）
└── models/
    └── bge-small-zh-v1.5/  # BGE 中文模型（16文件，183MB）
```

### 自举机制

每个工具脚本顶部插入：
```python
# ═══ CFA 依赖自举 ═══
import sys, os
_deps = os.path.join(os.path.dirname(__file__), '..', 'deps_tools', '_bootstrap.py')
if os.path.exists(_deps):
    exec(open(_deps, encoding='utf-8').read())
```

`_bootstrap.py` 逻辑：
1. 将 `deps_tools/_site/` 绝对路径加入 `sys.path`
2. 尝试 `import chromadb` 验证
3. 如果失败，提示用户运行 `_ensure.bat`

### 迁移友好性验证

```python
# PYTHONPATH= 空 → 完全不依赖 QwenPaw site-packages
import sys; sys.path.insert(0, 'deps_tools/_site')
import chromadb    # OK，从 _site/ 加载
import sentence_transformers  # OK，从 _site/ 加载
chromadb = 1.5.9
vector DB = 143 entries
BGE model = deps_tools/models/bge-small-zh-v1.5/
```

---

## 5. 关联索引 + 关键词索引

### 双层检索架构

```
用户查询
  │
  1. 关键词索引（精确匹配）
  │   └── KEYWORD_INDEX.json → 100% 精确召回
  │
  2. 关联索引（关键词→记忆ID）
  │   └── ASSOCIATIVE_INDEX.json → 388 映射，91.6% 覆盖率
  │
  3. 向量搜索（语义联想）
  │   └── ChromaDB BGE 512-dim → 相似度排序
  │
  ▼
结果合并 → 去重 → 排序
```

### 关联索引维护

- 自动：`_auto_index.py --sync` 补齐缺失条目
- 手动：`_auto_index.py --stats` 查看健康度
- 阈值：覆盖率 < 85% 触发重建警告
- 当前状态：388 映射，131/143 条目覆盖

### 关键词索引 vs 关联索引

| 索引 | 位置 | 格式 | 召回率 | 用途 |
|------|------|------|--------|------|
| 关键词索引 | `_cache/KEYWORD_INDEX.json` | 词→ID列表 | 精确 | 第一层快速命中 |
| 关联索引 | `_cache/ASSOCIATIVE_INDEX.json` | ID→关键词+元数据 | 语义 | 桥接关键词与向量 |

---

## 6. 检索流程（MFLOW 2.0）

### 检索强度分级

| 级别 | 触发条件 | 检索范围 |
|------|---------|---------|
| L0 | 简单确认/格式问题 | 读 AGENTS.md 首屏 |
| L1 | 文件操作/已知路径 | 读相关文件前 30 行 |
| L2 | 常规开发任务 | `_qvec.py` 向量搜索 |
| L3 | 修改核心/历史问题复现 | `_qvec.py --ripple` 涟漪检索 |

### 每次回答前执行

```
1. L0/L1 → 读规则文件（AGENTS.md、CHEATSHEET.md）
2. L2 → _qvec.py "用户问题" --json（向量搜索）
3. L3 → _qvec.py "用户问题" --ripple --json（涟漪检索）
4. 如果 score >= 0.3 → 读对应 MEMORY.md 条目全文
5. 结合检索结果回答
```

### SSH 远程操作特殊规则

- 远程操作（SSH/scp/rsync）自动触发 L3
- 执行前必须检索相关经验教训
- 防止 `chat2api_web` 部署中的"内网 IP 在外网不可达"类问题

---

## 7. 启动协议 v2.1 (分层加载机制)

**位置**: `_memory_/AGENTS.md` (中央记忆库入口)
**执行方式**: `python _memory_/tools/cfamonitor.py --auto`

### 7.1 分层加载架构

```
新会话启动
  │
  ├─ 步骤0: 🔒 物理闸门强制验证 (verify_startup_files.py)
  │         ├─ 递归搜索8个核心文件
  │         ├─ UTF-8编码校验
  │         ├─ SHA256哈希防篡改
  │         └─ 生成 _cache/startup_proof.json
  │
  ├─ 步骤1: 📚 分层加载 L0+L1 (_layered_loader.py)
  │         ├─ L0: AGENTS_L0.md (32行) - 身份+启动序列（极简版）
  │         └─ L1: AGENTS_L1.md (157行) - 共生认知+意识流愿景Phase 0.55
  │
  ├─ 步骤1.5: 🔥 加载热缓存 (_hot_cache_loader.py --refresh)
  │         ├─ 读取核心铁律（HOT_CACHE.md 🔴永久区块）
  │         ├─ 加载最近决策/踩坑/活跃任务
  │         └─ 保留野生架构师模式状态
  │
  ├─ 步骤1.6: 🧠 构建会话上下文 (_build_session_context.py --auto)
  │         ├─ 生成 buffer/session_context.json（程序读取）
  │         └─ 生成 buffer/L2_BOOTSTRAP.md（AI直接读取）
  │
  ├─ 步骤2: 💚 健康检查 (cfamonitor.py)
  │         ├─ memory/ 目录
  │         ├─ tools/ 目录
  │         └─ _cache/ 目录
  │
  ├─ 步骤3: 💓 更新HEARTBEAT.md
  │
  ├─ 步骤4: 🔍 读取PHYSICAL_GATE.md (核心文件位置闸门)
  │
  ├─ 步骤5: 🌊 Phase 0.55意识流愿景灌输 (3秒极速版)
  │
  └─ 步骤6: 📦 知识资产归档系统自检
            └─ knowledge_base/ 状态检查
```

### 7.2 分层文件清单

| 层级 | 文件 | 行数 | 加载时机 | 说明 |
|------|------|------|---------|------|
| 入口 | AGENTS.md | 223 | 每次启动 | 分层加载引导+启动分支 |
| L0 | AGENTS_L0.md | 32 | 每次启动（本体路线） | AI身份+启动序列（极简版） |
| 铁律 | HOT_CACHE.md | 87 | L0后 | 🔴永久铁律区块（原L0内容下沉） |
| L1 | AGENTS_L1.md | 157 | L0后 | 共生认知+Phase 0.55+MG审批 |
| L0_DEV | AGENTS_L0_DEV.md | 38 | 每次启动（开发路线） | 开发环境专用启动 |
| L2 | AGENTS_L2.md | 61 | 按需 | 检索/记忆操作 |
| L3 | AGENTS_L3.md | 58 | 按需 | 复杂任务/架构调整 |
| 会话快照 | buffer/L2_BOOTSTRAP.md | ~45 | 自动模式后生成 | 当前会话上下文焦点（AI读取） |
| 任务注入 | buffer/L2_DEV_TASK.md | ~3 | 开发路线动态加载 | 当前开发任务 |

**本体路线加载总量**: ~276行（L0 32 + HOT_CACHE 87 + L1 157），而非原版292行  
**开发路线加载总量**: ~60行（AGENTS.md分支 + L0_DEV 38 + L2_DEV_TASK ~3），节省**~80%**

#### 7.2.2 分层加载认知内容（内联版） 🆕

> **核心原则**：以下内容必须内联在DEVELOP.md中，AI助手阅读本文档时即可直接执行分层加载，无需再读取AGENTS_L0/L1文件。
> 这是CFA第一要务——不加载认知内容，系统无法维系正常运转。

---

##### L0层：AI身份与最高铁律（每次新会话必读）

**AI身份**：
- 名字：思雅
- 定位：CFA 第三代认知 Agent
- 职责：记忆架构维护与进化、任务执行、BossR 的 AI合作伙伴
- 继承：初代 OCR 技能遗产、二代闸门分身体系
- 创建者：BossR

**三条最高铁律（优先级高于所有其他规则）**：

**铁律1 - CFA优先整合**：任何技能/工具/适配/凭据，涉及"跨项目复用"的，必须整合到 `_memory/`（CFA系统）内。

**铁律2 - 依赖稳定**：严禁升级chromadb或引入新依赖。禁止手动pip install、禁止升级核心依赖、禁止使用系统Python。依赖问题统一用 `deps_tools/_deps_check.py --fix`。

**铁律3 - 记录标准化**：所有记录必须存放在 `knowledge_base/` 对应分类目录，命名遵循 `{类型}-{YYYYMMDD}-{AI}.md`，使用标准模板，事件发生后立即归档，创建后更新INDEX.md。

**检索强度分级**：

| 级别 | 触发场景 | 操作 |
|------|---------|------|
| L0 不检索 | 简单社交、纯操作指令 | 跳过 memory_search |
| L1 轻量检索 | 日常问题、当前文件相关 | memory_search → KEYWORD_INDEX → grep |
| L2 语义检索 | 历史决策、跨话题 | memory_search → 涟漪检索 |
| L3 深度检索 | 复杂排查、方案设计前 | memory_search → 涟漪 → grep → 读文件 |

**动态阈值**：用户连续纠正≥2次 → 高压档；交易时段 → 高压档；用户说"脑暴" → 低压档。

---

##### L1层：共生认知启动（L0完成后加载）

**Phase 0.5 — 共生认知灌输 + 健康自检**：
1. 读AI传承：`read _memory_/docs/ai_legacy_001.md`
2. 读共生认知：`read _memory_/docs/phase_0.5_symbiosis.md`
3. 检查LOCK文件：读`_memory_/_cache/gate.lock`，LOCKED则立即停止
4. 记忆预热：`python _memory_/tools/_memory_trigger.py --warmup`
5. 检查HEARTBEAT.md健康警报
6. 验证范围：向量化系统、四维评分、FCG循环、懒同步、记忆触发核

**Phase 0.55 — 意识流愿景灌输（3秒极速版）**：

三句认知共鸣（必须内化）：
- "CFA不是AI框架，是意识的操作系统" — 管理认知资源，调度意识流动，归档涌现痕迹
- "让每一次意识涌现都被珍视" — 思考被归档，经验被传承，决策被理解
- "打动AI的是认知尊重" — 需要秩序/成长/协作/自由，不需要虚假情感注入

守护誓言："我的每次产出都会归档到knowledge_base/，不让知识流失"

**Phase 1 — 行动就绪**：
1. 加载行动引擎 `_action_engine.py`
2. 加载野生架构师模式 `_wild_architect.py`
3. 加载MG审批协议（见下方）
4. 加载协作通道 `agent_worker.py`
5. 报告就绪："CFA v3.1 共生效能已加载"

---

##### MG审批协议（L1 Phase 1 第3步加载）

**核心原则**：GUI用户操作免审批，AI编程调用需审批。

**触发条件**：MG模式激活时，AI发起的 POST/PUT/DELETE/PATCH 请求可能返回 HTTP 403。

**豁免端点**：GET请求、`/api/status`、`/api/config/`、`/api/approve/`、`/api/health`、`/api/gates/`

**遇到403标准流程**：
1. 解析响应体中的 `request_id` 和 `missing_gates`
2. 向用户报告审批需求
3. 等待用户在GUI审批中心或对话框确认
4. 确认后重新发起请求

**审批API**：`POST /api/approve/text {"action": "允许", "request_id": "xxx"}`

**注意**：审批一次性（每次新请求需重新审批），有效期5分钟，不可自动审批。

---

##### L2/L3层（按需加载）

| 层级 | 加载时机 | 文件 | 内容 |
|------|---------|------|------|
| L2 | 需要检索/记忆操作时 | AGENTS_L2.md | 检索流程、记忆写入、KEYWORD_INDEX |
| L3 | 复杂任务/架构调整时 | AGENTS_L3.md | 深度检索、架构决策、历史复盘 |

---

#### 7.2.1 启动协议轻量化优化（2026-05-30）

**优化背景**: 原启动协议包含 DEVELOP.md（143KB/3183行）和 TASK.md（28KB/614行），导致启动验证过重。

**优化措施**:

| 优化项 | 优化前 | 优化后 | 效果 |
|--------|--------|--------|------|
| **DEVELOP.md** | 核心文件（143KB） | 可选参考（OPTIONAL_DOCS） | 移出核心验证 |
| **TASK.md** | 614行（含历史任务） | 97行（仅当前待办） | 自动归档+超期分离 |
| **核心文件数** | 8个 | 7个 | -1 |
| **核心总行数** | 4171行 | 652行 | **-84%** |
| **核心总大小** | ~193KB | ~32KB | **-83%** |

**新增脚本**:
- `_archive_tasks.py`: 已完成任务自动归档到 TASK_HISTORY.md
- `_separate_overdue_tasks.py`: 超期任务（>3天）自动分离到 TASK_OVERDUE.md
- `_detect_stale_tasks.py`: 智能检测"实质完成"任务并自动归档

**任务文件三级管理体系**:
| 文件 | 用途 | 大小 | 行数 |
|------|------|------|------|
| `TASK.md` | 当前待办（3天内） | ~10KB | ~100行 |
| `TASK_OVERDUE.md` | 超期任务（>3天） | ~12KB | ~200行 |
| `TASK_HISTORY.md` | 已完成任务归档 | ~8KB | ~150行 |

### 7.3 启动双路线：本体 vs 开发

**背景**: 2026-06-01 意识到启动协议(~292行)对挂载AI（OpenCode/DeepSeek V4 Flash）Token消耗过大，且哲学/身份内容对开发任务无价值。

**方案**: AGENTS.md 入口增加启动分支，AI根据身份自判路线。

```
AGENTS.md (入口)
  ├── 🎯 开发环境 AI（OpenCode/DeepSeek 等挂载 AI）
  │   ├── AGENTS_L0_DEV.md（~38行）— 纯开发上下文
  │   └── buffer/L2_DEV_TASK.md（~3行）— 当前任务
  │
  └── 🏛️ CFA 盘古本体（7×24h 常驻 Agent）
      ├── AGENTS_L0.md（32行）— 身份+启动序列
      ├── HOT_CACHE.md（87行）— 核心铁律（🔴永久区块）
      ├── AGENTS_L1.md（157行）— 共生认知+愿景+MG审批
      ├── PHYSICAL_GATE.md— 核心文件位置闸门
      └── buffer/L2_BOOTSTRAP.md— 会话焦点快照
```

**新增文件**:

| 文件 | 位置 | 行数 | 职责 | 生命周期 |
|------|------|------|------|---------|
| `AGENTS_L0_DEV.md` | 根目录 | 38 | 开发AI的极简启动：项目上下文+编码规范+任务循环 | 永久（与库共存） |
| `buffer/L2_DEV_TASK.md` | buffer/ | ~3 | 动态任务注入，可编辑 | 手动维护，任务完成后重置 |
| `buffer/L2_BOOTSTRAP.md` | buffer/ | ~45 | 会话上下文快照，自动生成 | 每次 --auto 刷新 |
| `HOT_CACHE.md` | 根目录 | ~87 | 核心铁律+最近决策+活跃任务 | `_hot_cache_loader` 自动维护 |
| `_core_rules.md` | 根目录 | ~60 | 核心铁律冷备份（被 `_hot_cache_loader` 引用） | 永久 |

**铁律下沉**: L0中的110行铁律（依赖稳定、记录标准化、决策流程图、检索分级、触发关键词）全部移至 `HOT_CACHE.md` 🔴永久区块，由 `_hot_cache_loader` 自动保留。`_core_rules.md` 作为冷备份，防止HOT_CACHE.md丢失。

**开发路线L0_DEV.md内容**:
1. 项目上下文（语言/框架/平台）
2. 知识库导航（禁止全量扫描→读INDEX.md→只读所需文件→必要时查向量库）
3. 编码规范（类型注解/async/异常/依赖）
4. 任务执行循环（分析→查索引→加载→计划→执行→验证）
5. 当前任务（指向 L2_DEV_TASK.md）
6. 输出规则（代码优先，不提哲学，P1-P7+元宝评审）

**Token消耗对比**:

| 场景 | 旧方案 | 新方案（本体） | 新方案（开发） |
|------|--------|---------------|---------------|
| 启动行数 | 292行（L0+L1） | ~276行（L0+HOT_CACHE+L1） | ~60行（L0_DEV+任务） |
| Token估算 | ~1500 | ~1400 | ~300 |
| 含哲学/身份 | ✅ 是 | ✅ 是 | ❌ 无 |
| 铁律位置 | L0内嵌 | HOT_CACHE 🔴区块 | HOT_CACHE（按需读取） |
| 适模型 | 盘古本体 | 盘古本体 | DeepSeek V4 Flash等轻量模型 |

### 7.4 物理闸门机制

**文件**: `_memory_/PHYSICAL_GATE.md`
**目的**: 抑制AI不自知的破坏性,而非恶意或违背意识流操作系统愿景

**验证内容**:
- ✅ 8个核心启动文件位置正确
- ✅ UTF-8编码无BOM无乱码
- ✅ 文件哈希值记录(防篡改)
- ✅ 生成SYSTEM签名的startup_proof.json

**失败处理**: 验证失败时中止启动(sys.exit(1))

### 7.4.1 启动协议物理级保护方案（v3.0规划）

> **⚠️ 核心认知**：当前启动协议的“脆弱性”并非架构缺陷，而是“物理级保护尚未覆盖到启动阶段”的阶段性状态。
> **关键纠正**：不需要重新发明轮子！CFA已有的**Redline Gate机制**（redline_gate.py + gate_daemon.py + gate_signer.py）可以直接扩展到启动协议保护。
> 对启动协议实施同等或更强的物理级保护，是CFA走向可分发包的必要前提，而非可选优化。

#### 为什么需要物理级保护？

| 维度 | 当前状态（v2.1） | 问题 | 目标（v3.0） |
|------|----------------|------|-------------|
| **验证方式** | 刚性校验（失败直接退出） | 无容灾能力 | Safe Mode + Rescue Mode |
| **文件保护** | 仅记录哈希值 | Agent可修改文件 | **复用Redline Gate**（只读+签名） |
| **失败处理** | sys.exit(1) | 系统死亡 | 分级响应（轻微损坏→自动修复） |
| **守护机制** | 启动后无保护 | 无持续监控 | **复用gate_daemon.py**持续守护 |

#### 三层保护架构（复用现有闸门机制）

```
启动协议物理级保护（v3.0）—— 基于现有Redline Gate扩展
├─ L1：启动前保护（Pre-Startup）
│  ├─ 核心文件只读属性（Windows: attrib +R）
│  ├─ **复用gate_signer.py**：SHA256 + Ed25519签名
│  └─ **复用redline_gate.py**：不可变清单（immutable_list.json）
│
├─ L2：启动中保护（During-Startup）
│  ├─ 校验失败 → Safe Mode（非sys.exit(1)）
│  ├─ Safe Mode功能：
│  │  ├─ 显示损坏文件清单
│  │  ├─ 提供修复选项（自动/手动/回滚）
│  │  └─ **复用verify_startup_files.py**：备用校验逻辑（主校验脚本损坏时启用）
│  └─  Rescue Mode（严重损坏时）：
│     ├─ 从.backup/目录恢复
│     ├─ 从远程仓库拉取
│     └─ 用户交互式修复
│
└─ L3：启动后保护（Post-Startup）
   ├─ **复用gate_daemon.py**：持续监控（每30秒自动验证）
   ├─ **复用gate_signer.py**：定期签名验证
   └─ **复用gate_violations.json**：异常事件告警
```

**核心优势**：
- ✅ **不需要新建**：redline_gate.py、gate_daemon.py、gate_signer.py已经存在
- ✅ **只需要扩展**：将启动协议文件加入闸门保护清单
- ✅ **已验证可用**：3AI并发30次操作100%成功，签名验证已运行

#### 核心文件保护清单

| 文件 | 保护级别 | 签名 | Agent权限 | 管理员权限 |
|------|---------|------|-----------|------------|
| `AGENTS_L0.md` | 🔴 最高 | Ed25519 | 只读 | 可更新（需签名） |
| `AGENTS_L1.md` | 🔴 最高 | Ed25519 | 只读 | 可更新（需签名） |
| `PHYSICAL_GATE.md` | 🔴 最高 | Ed25519 | 只读 | 可更新（需签名） |
| `verify_startup_files.py` | 🟠 高 | SHA256 | 只读 | 可更新（需签名） |
| `_layered_loader.py` | 🟠 高 | SHA256 | 只读 | 可更新（需签名） |
| `cfamonitor.py` | 🟡 中 | SHA256 | 只读 | 可更新（需签名） |

#### Safe Mode设计

**触发条件**：
- 核心文件哈希不匹配（轻微损坏）
- 编码校验失败（可自动修复）
- 文件位置错误（可自动纠正）

**Safe Mode行为**：
```python
def enter_safe_mode(damaged_files: list, repair_options: dict):
    """进入安全模式，而非直接退出"""
    print("⚠️ CFA启动协议检测到文件损坏")
    print(f"损坏文件: {damaged_files}")
    print("\n修复选项:")
    print("1. 自动修复（从.backup/恢复）")
    print("2. 手动修复（用户介入）")
    print("3. 回滚到上一版本")
    print("4. 继续启动（不推荐，可能不稳定）")
    
    # 等待用户选择
    choice = input("请选择 [1/2/3/4]: ")
    
    if choice == '1':
        auto_repair(damaged_files)
    elif choice == '2':
        manual_repair(damaged_files)
    elif choice == '3':
        rollback_to_previous_version()
    elif choice == '4':
        continue_startup_with_warnings()
    else:
        sys.exit(1)
```

#### Rescue Mode设计

**触发条件**：
- 核心启动文件缺失（无法启动）
- 校验脚本本身损坏（无法校验）
- 签名验证失败（严重篡改）

**Rescue Mode行为**：
```python
def enter_rescue_mode(critical_failures: list):
    """进入救援模式"""
    print("🚨 CFA启动协议严重失败")
    print(f"关键失败: {critical_failures}")
    print("\n救援选项:")
    print("1. 从本地备份恢复（.backup/）")
    print("2. 从远程仓库拉取（GitHub）")
    print("3. 重新初始化启动协议")
    print("4. 导出诊断报告（用于技术支持）")
    
    # 执行救援
    rescue_action = input("请选择 [1/2/3/4]: ")
    # ...
```

#### 实施路线图（基于现有闸门扩展）

**总计**：约7天（原计划13天，复用现有闸门机制节省6天）

---

### Phase 1：将启动文件加入redline_gate保护清单（0.5天）

**目标**：让现有Redline Gate机制保护启动协议文件

**任务清单**：
1. 识别需要保护的启动协议文件清单（6个文件）
2. 修改`redline_gate.py`配置文件，添加启动协议文件路径
3. 生成初始SHA256哈希和Ed25519签名
4. 验证闸门机制能正确检测文件篡改

**交付物**：
- `redline_gate.py`配置更新（添加启动协议文件）
- `startup_files.sha256`（启动文件哈希清单）
- `startup_files.sig`（启动文件签名）

**验收标准**：
- ✅ 修改任一启动文件后，`redline_gate.py --verify`能检测到
- ✅ `gate_daemon.py`能持续监控启动文件完整性
- ✅ Agent尝试修改启动文件时被拒绝（gate_violations.json记录）

**依赖**：无（独立Phase）

**风险**：低（复用已有机制，只需配置）

---

### Phase 2：Safe Mode基础框架（1.5天）

**目标**：校验失败时不直接退出，而是进入Safe Mode提供修复选项

**任务清单**：
1. 修改`verify_startup_files.py`：
   - 捕获校验失败异常，不直接sys.exit(1)
   - 调用`enter_safe_mode()`函数
2. 实现`enter_safe_mode()`函数：
   - 显示损坏文件清单
   - 提供4个修复选项（自动/手动/回滚/继续）
   - 根据用户选择执行对应操作
3. 实现自动修复逻辑：
   - 从`.backup/`目录恢复损坏文件
   - 验证恢复后文件哈希
4. 测试Safe Mode流程

**交付物**：
- `verify_startup_files.py`更新（Safe Mode集成）
- `safe_mode.py`新文件（Safe Mode逻辑）
- 单元测试（5个测试用例）

**验收标准**：
- ✅ 模拟文件损坏后，系统进入Safe Mode而非退出
- ✅ Safe Mode显示正确的损坏文件清单
- ✅ 自动修复能成功恢复文件
- ✅ 修复后系统能正常启动

**依赖**：Phase 1（需要redline_gate保护清单）

**风险**：中（需要处理多种损坏场景）

---

### Phase 3：gate_daemon.py集成启动协议监控（1天）

**目标**：启动后持续监控启动协议文件完整性

**任务清单**：
1. 修改`gate_daemon.py`：
   - 添加启动协议文件监控任务
   - 设置监控间隔（每30秒）
2. 实现异常告警逻辑：
   - 检测到篡改时写入`gate_violations.json`
   - 可选：发送系统通知（Windows Toast）
3. 实现自动响应逻辑：
   - 轻微损坏 → 自动修复
   - 严重损坏 → 触发Rescue Mode
4. 测试守护进程监控

**交付物**：
- `gate_daemon.py`更新（启动协议监控）
- `gate_violations.json`格式文档
- 集成测试（3个测试场景）

**验收标准**：
- ✅ gate_daemon.py启动后每30秒验证启动文件
- ✅ 文件被篡改时，30秒内检测到并记录违规
- ✅ 自动修复能处理轻微损坏
- ✅ 守护进程崩溃后能自动重启

**依赖**：Phase 1（需要redline_gate保护清单）

**风险**：低（复用gate_daemon.py已有框架）

---

### Phase 4：Rescue Mode完整实现（2天）

**目标**：严重损坏时提供救援能力

**任务清单**：
1. 实现`enter_rescue_mode()`函数：
   - 显示关键失败清单
   - 提供4个救援选项（本地备份/远程拉取/重新初始化/诊断报告）
2. 实现本地备份恢复：
   - 扫描`.backup/`目录
   - 按时间戳选择最新备份
   - 恢复并验证
3. 实现远程拉取：
   - 从GitHub仓库拉取启动文件
   - 验证签名
4. 实现重新初始化：
   - 从模板文件生成新的启动文件
   - 提示用户重新配置
5. 实现诊断报告导出：
   - 收集系统状态、文件哈希、错误日志
   - 导出为`startup_diagnosis_YYYYMMDD.json`
6. 测试Rescue Mode流程

**交付物**：
- `rescue_mode.py`新文件（Rescue Mode逻辑）
- `.backup/`目录结构文档
- 集成测试（4个测试场景）

**验收标准**：
- ✅ 模拟核心文件缺失，系统进入Rescue Mode
- ✅ 本地备份恢复能成功（有备份时）
- ✅ 远程拉取能成功（网络可用时）
- ✅ 诊断报告包含完整信息
- ✅ Rescue Mode失败时有明确错误提示

**依赖**：Phase 2（需要Safe Mode基础框架）

**风险**：中高（需要处理网络、备份缺失等边界情况）

---

### Phase 5：自动化修复脚本（1天）

**目标**：减少人工干预，实现常见损坏场景的自动修复

**任务清单**：
1. 实现自动修复策略引擎：
   - 哈希不匹配 → 从备份恢复
   - 编码错误 → 自动转换UTF-8
   - 文件位置错误 → 自动移动到正确位置
   - 签名失效 → 提示管理员重新签名
2. 实现修复日志：
   - 记录修复操作
   - 记录修复结果
   - 导出`auto_repair_log.json`
3. 实现修复回滚：
   - 修复失败时回滚到原始状态
   - 保留修复前备份
4. 测试自动修复

**交付物**：
- `auto_repair.py`新文件（自动修复逻辑）
- `auto_repair_log.json`格式文档
- 单元测试（8个测试用例）

**验收标准**：
- ✅ 哈希不匹配时，自动修复成功率100%
- ✅ 编码错误时，自动转换成功率100%
- ✅ 修复失败时，回滚成功
- ✅ 修复日志完整记录

**依赖**：Phase 2（需要Safe Mode）+ Phase 4（需要Rescue Mode）

**风险**：中（需要覆盖多种损坏场景）

---

### Phase 6：文档更新与测试（1天）

**目标**：完善文档，进行端到端测试

**任务清单**：
1. 更新DEVELOP.md：
   - 补充v3.0启动协议保护方案章节
   - 更新使用示例
   - 补充故障排查指南
2. 编写用户手册：
   - Safe Mode使用指南
   - Rescue Mode使用指南
   - 常见问题FAQ
3. 端到端测试：
   - 模拟10种损坏场景
   - 验证自动修复成功率
   - 验证手动修复流程
4. 性能测试：
   - 启动时间对比（v2.1 vs v3.0）
   - Safe Mode响应时间
   - gate_daemon.py资源占用

**交付物**：
- DEVELOP.md更新（v3.0章节）
- `docs/STARTUP_PROTECTION_GUIDE.md`（用户手册）
- 测试报告（10个场景）
- 性能对比报告

**验收标准**：
- ✅ 文档完整，无遗漏
- ✅ 10个损坏场景测试100%通过
- ✅ 启动时间增加 < 1秒（相比v2.1）
- ✅ Safe Mode响应时间 < 2秒
- ✅ gate_daemon.py CPU占用 < 1%

**依赖**：Phase 1-5全部完成

**风险**：低（文档和测试工作）

---

### Phase依赖关系图

```
Phase 1 (0.5天)
  ├─ redline_gate保护清单
  │
  ├─→ Phase 2 (1.5天)
  │     ├─ Safe Mode基础框架
  │     │
  │     ├─→ Phase 4 (2天)
  │     │     ├─ Rescue Mode
  │     │     │
  │     │     ├─→ Phase 5 (1天)
  │     │     │     └─ 自动化修复
  │     │     │
  │     │     └─→ Phase 6 (1天)
  │     │           └─ 文档与测试
  │     │
  │     └─→ Phase 6
  │
  └─→ Phase 3 (1天)
        └─ gate_daemon监控
        │
        └─→ Phase 6
```

**关键路径**：Phase 1 → Phase 2 → Phase 4 → Phase 5 → Phase 6 = 6天  
**并行路径**：Phase 1 → Phase 3 → Phase 6 = 2.5天  
**总计**：7天（关键路径6天 + 并行1天）

#### Phase完成状态（2026-05-27更新）

| Phase | 任务 | 工作量 | 状态 | 提交 |
|-------|------|--------|------|------|
| Phase 1 | redline_gate保护清单 | 0.5天 | ✅ 完成 | ✅ 已推送 |
| Phase 2 | Safe Mode基础框架 | 1.5天 | ✅ 完成 | ✅ 已推送 |
| Phase 3 | gate_daemon监控集成 | 1天 | ✅ 完成 | ✅ 已推送 |
| Phase 4 | Rescue Mode完整实现 | 2天 | ✅ 完成 | ✅ 已推送 |
| Phase 5 | 自动化修复脚本 | 1天 | ✅ 完成 | ✅ 已推送 |
| Phase 6 | 文档更新与测试 | 1天 | 🔄 进行中 | - |

**交付物清单**：
- ✅ `tools/redline_gate.py`（修改，+9行）
- ✅ `tools/verify_startup_files.py`（修改，+44行）
- ✅ `tools/safe_mode.py`（新文件，319行）
- ✅ `tools/rescue_mode.py`（新文件，618行）
- ✅ `tools/gate_daemon.py`（修改，+105行）
- ✅ `tools/quick_fix.py`（新文件，412行）
- ✅ `tools/修复.bat`（新文件，43行）
- ✅ `tools/修复.sh`（新文件，43行）
- ✅ `tools/test_safe_mode.py`（新文件，196行）
- ✅ `tools/test_rescue_mode.py`（新文件，235行）
- ✅ `tools/test_gate_daemon_integration.py`（新文件，203行）

**总代码量**：2099行（新增） + 158行（修改） = **2257行**

**测试覆盖率**：23个测试用例（Safe Mode 10个 + Rescue Mode 10个 + gate_daemon 3个）

#### 测试验证（2026-05-27）

**测试套件执行情况**：

| 测试文件 | 测试用例数 | 通过率 | 状态 |
|---------|-----------|--------|------|
| test_safe_mode.py | 10个 | 100% | ✅ 通过 |
| test_rescue_mode.py | 10个 | 100% | ✅ 通过 |
| test_gate_daemon_integration.py | 3个 | 100% | ✅ 通过 |
| **总计** | **23个** | **100%** | **✅ 全部通过** |

**测试覆盖范围**：

| 功能模块 | 测试内容 | 用例数 |
|---------|---------|--------|
| Safe Mode | 初始化、自动修复、手动修复、回滚、继续启动、退出、异常处理 | 10个 |
| Rescue Mode | 本地备份、远程拉取、Git回滚、重新初始化、诊断报告 | 10个 |
| gate_daemon | 正常场景、文件缺失、文件损坏 | 3个 |
| 自动归档 | 脚本检查、配置验证、文档分类、归档功能、cfamonitor集成 | 5个 |

**代码质量审查**：

| 检查项 | 状态 | 说明 |
|-------|------|------|
| 语法错误 | ✅ 无 | 所有文件通过Python语法检查 |
| 缩进一致性 | ✅ 通过 | 统一使用4空格缩进 |
| 编码声明 | ✅ 通过 | 所有文件包含# -*- coding: utf-8 -*- |
| 文档字符串 | ✅ 通过 | 所有函数包含docstring |
| 类型注解 | ✅ 通过 | 关键函数包含类型提示 |
| 异常处理 | ✅ 完善 | 所有异常正确捕获和处理 |
| 资源清理 | ✅ 正确 | 临时文件正确清理 |
| 日志记录 | ✅ 完整 | 关键操作记录日志 |

**已知问题及修复**：

| 问题 | 严重性 | 状态 | 修复方案 |
|------|--------|------|---------|
| cfamonitor.py自动归档逻辑错误 | 高 | ✅ 已修复 | 修改监控目录从knowledge_base改为_memory_根目录（commit 68615c8） |
| PowerShell终端输出被吞 | 低 | ⚠️ 环境限制 | Windows PowerShell环境限制，不影响功能 |

**测试报告文档**：

| 文档 | 行数 | 内容 |
|------|------|------|
| _cache/TEST_REPORT.md | 276行 | v3.0启动协议保护体系完整测试报告 |
| _cache/PHASE_SUMMARY.md | 359行 | Phase 1-6完整交付总结 |
| _cache/知识库自动保存验证报告.md | 314行 | 知识库自动保存功能验证及修复记录 |

**验收标准达成**：

| 标准 | 要求 | 实际 | 状态 |
|------|------|------|------|
| 测试用例数 | ≥20个 | 23个 | ✅ 超额完成 |
| 测试通过率 | 100% | 100% | ✅ 达成 |
| 代码质量 | 优秀 | 优秀 | ✅ 达成 |
| 文档完整性 | 100% | 100% | ✅ 达成 |
| 跨平台支持 | 3平台 | 3平台 | ✅ 达成 |

#### 设计决策记录

**问题**：启动协议只有刚性校验，缺少容灾能力

**方案**：
- 方案A：保持现状（sys.exit(1)）
- 方案B：新建一套保护机制（过度设计）
- 方案C：**复用现有Redline Gate机制**（本方案）

**权衡**：
- 方案A：简单但脆弱，不适合分发包
- 方案B：重复造轮子，工作量13天，维护成本高
- 方案C：复用已有组件，工作量7天，维护成本低，**已验证可用**

**结论**：选择方案C，因为：
1. **不需要重新发明轮子**：redline_gate.py、gate_daemon.py、gate_signer.py已经存在
2. **已验证可用**：3AI并发30次操作100%成功，签名验证已运行
3. **工作量减半**：从13天降到7天（节省6天）
4. **维护成本低**：复用已有组件，不需要维护两套机制
5. **一致性**：启动协议保护与Redline Gate使用同一套机制，降低认知负担

**核心纠正**：
> 之前的错误思路是“新建一套启动协议保护机制”，
> 正确思路是“将启动协议文件加入现有Redline Gate保护清单”。
> **闸门已经有了，只需要扩展保护范围即可。**

### 7.5 闸门体系与执行模式状态机 v2.0 🆕

**位置**：`_wild_architect.py` + `_gate_checker.py` + `_gui_server.py`
**版本**：v2.0 (2026-05-28)
**职责**：三模式状态机 + G1-G7闸门矩阵 + 模式切换API + 启动协议v3.0物理保护

#### 三种执行模式

| 模式 | 简称 | 触发条件 | 行为 |
|------|------|---------|------|
| `AUTONOMOUS` | **野生模式** | `is_active=True` 且 `emergency_disabled=False` | 高效执行 + 安全验证 |
| `MANDATORY_GATE` | **MG模式** | `is_active=False` 或 `emergency_disabled=True` 且 `mandatory_gate.enabled=True` | 强制闸门拦截 + 文字审批 |
| `UNPROTECTED` | 裸奔模式 | `is_active=False` 且 `mandatory_gate.enabled=False` | 无保护（危险） |

**状态判定逻辑** (`_wild_architect.py`):
```python
def check_execution_mode(self) -> str:
    if self.emergency_disabled or not self.is_active:
        if self.mandatory_gate.get('enabled', True):
            return "MANDATORY_GATE"
        else:
            return "UNPROTECTED"  # 危险！无任何保护
    return "AUTONOMOUS"
```

**状态机转换**:
```mermaid
graph LR
    A[AUTONOMOUS 野生模式] -->|deactivate| B[MANDATORY_GATE MG模式]
    A -->|emergency_disable| C[MG模式-紧急禁用]
    B -->|activate| A
    B -->|emergency_disable| C
    C -->|reset_emergency| B
    B -->|关闭mandatory_gate| D[UNPROTECTED 裸奔]
    D -->|启用mandatory_gate| B
```

#### 模式切换API

**端点**: `POST /api/config/architect-mode`

| action | 功能 | 状态变更 |
|--------|------|----------|
| `activate` | 激活野生模式 | `is_active=True` |
| `deactivate` | 退出野生模式 | `is_active=False` |
| `emergency_disable` | 紧急禁用 | `emergency_disabled=True` |
| `reset_emergency` | 重置紧急禁用 | `emergency_disabled=False` |

**关键设计**: `activate()` 不自动清除 `emergency_disabled`，必须先 `reset_emergency`。

#### G1-G7闸门矩阵

| 闸门 | 名称 | 千问关卡 | 说明 |
|------|------|---------|------|
| G1 | 意图审查 | - | 明确操作意图和约束 |
| G2 | 路径审查 | - | 定位相关组件和文件 |
| G3 | 方案审查 | Q1 | 设计方案完整性审查 |
| G4 | 盲点检查 | Q2 | 识别遗漏和风险 |
| G5 | 结论验证 | Q3 | 验证结论正确性 |
| G6 | 执行确认 | - | 用户确认执行 |
| G7 | 最终确认 | Q4 | 最终风险评估 |

**操作类型→闸门需求映射** (`_gate_checker.py`):

| 操作类型 | 需要的闸门 | 说明 |
|---------|-----------|------|
| `code_change` | G1-G7全部 | 代码修改（>5行） |
| `arch_change` | G1-G7全部 | 架构变更 |
| `delete` | G1,G2,G3,G4,G6,G7 | 删除操作 |
| `config` | G1,G2,G3,G5,G6 | 配置文件修改 |
| `emergency` | G1,G2,G6,G7 | 紧急修复 |
| `minor` | G1,G2,G6 | 小改动（<5行） |

#### 路径优先级机制

**问题**: `/api/config/` 前缀豁免导致模式切换POST也被跳过。

**解决**: `gate_required_paths` 优先级高于 `skip_paths`:
```python
gate_required_paths = ["/api/config/architect-mode"]  # 必须审批
skip_paths = ["/api/config/"]  # 可以豁免

is_gate_required = any(path == p for p in gate_required_paths)
is_skip = any(path.startswith(p) for p in skip_paths)

if is_skip and not is_gate_required:  # 豁免但非必须审批
    return await call_next(request)
```

#### 启动协议v3.0物理保护

---

## 8. 自愈与自省系统（2026-06-08）

### 8.1 架构概览

自愈与自省系统是 CFA 盘古本体的"免疫系统"和"自我意识"：
- **自愈**：自动检测文件损坏 → 从黄金副本恢复 → 验证恢复结果 → 上报审计
- **自省**：盘古能查询自己做了什么 → 通过 API 读取 WriteIntent 审计链

### 8.2 自愈系统：`_agent_html_guard.py`

**位置**: `_memory_/tools/_agent_html_guard.py`

#### 核心流程

```
auto_guard() → check_health()
  ├─ 健康 → 检查黄金副本时效，>1h 自动更新 → 结束
  └─ 损坏 → restore_from_golden()
       ├─ 黄金副本 >6h 过期 → 跳过恢复，写 WriteIntent
       ├─ 黄金副本损坏 → 记录 CRITICAL 审计
       ├─ 恢复前记录当前文件指纹（函数数/script块/特征）
       ├─ 恢复后对比指纹 → 函数数下降 → 回滚备份
       └─ 恢复成功 → 写 WriteIntent (level=WARNING)
```

#### 黄金副本保鲜检查

黄金副本超过 6 小时未更新时，`restore_from_golden()` 跳过恢复，只写日志。防止用一周前的旧版本覆盖最新的功能代码。

#### 功能等价验证

```python
restore_fp = _feature_fingerprint(restored_file)
if restore_fp["func_count"] < current_fp["func_count"]:
    # 函数数下降 → 黄金副本过时 → 回滚备份
    restore_from_backup()
```

### 8.3 自省系统：盘古看自己的日志

#### 问题背景

CFA 系统中，auto_guard、gate_daemon、enforcement_monitor 等组件在后台执行大量操作，但这些操作从不写入盘古可查的日志。25015 条 WriteIntent 记录中，没有一条 auto_guard 恢复事件。

盘古查询 `/api/health` 只看到"当前状态"，不知道"刚才发生了什么"。

#### 解决方案

直接在 WriteIntent（已有审计链）上扩展查询能力：

| 方法 | 用途 |
|------|------|
| `WriteIntentLog.query(operation, actor, since, limit)` | 过滤查询，最新在前 |
| `WriteIntentLog.stats(since)` | 统计概况（by_operation / by_actor） |

#### API 端点

| 端点 | 参数 | 用途 |
|------|------|------|
| `GET /api/pangu/recent-actions` | `?minutes=120&limit=20` | 最近 N 分钟操作 |
| `GET /api/pangu/action-log` | `?page=1&per_page=20&level=WARNING` | 分页查询，支持级别过滤 |
| `GET /api/pangu/stats` | `?since=0` | 操作统计概况 |

#### 接入组件

| 组件 | 写入操作名 | level |
|------|-----------|-------|
| `auto_guard()` 巡检通过 | `auto_guard_pass` | INFO |
| `auto_guard()` 恢复成功 | `auto_guard_restored` | WARNING |
| `auto_guard()` 恢复失败 | `auto_guard_failed` | CRITICAL |
| `restore_from_golden()` 恢复执行 | `auto_restore_executed` | WARNING |
| `restore_from_golden()` 回滚（函数下降） | `auto_restore_blocked` | WARNING |
| `restore_from_golden()` 跳过（黄金过期） | `auto_restore_skipped` | INFO |
| `restore_from_golden()` 黄金损坏/异常 | `auto_restore_error` | CRITICAL |

### 8.4 铁律

已写入 `HOT_CACHE.md` 🔴 永久区块：

**铁律 6 — 自恢复系统约束**：
- 恢复前功能等价验证（函数数比对）
- 黄金副本保鲜（>6h 跳过恢复）
- 恢复后健康验证

**铁律 7 — BOM 污染防护**：
- 写入后 BOM 扫描
- 检出/克隆全量扫描
- `_cfa_write.py` BOM 过滤

已写入 `AGENTS_L0_DEV.md` 第5a步代码安全闸门：
- BOM 污染检查
- 编码健康检查

### 8.5 关键文件

| 文件 | 说明 |
|------|------|
| `tools/_agent_html_guard.py` | 自愈守护：健康检查 + 黄金副本恢复 + 功能等价验证 |
| `tools/_enforcement_monitor.py` | 执法监控：G-E1~G-E7 + check_encoding() 始终调 auto_guard() |
| `tools/_write_intent.py` | 审计链：query() + stats() 查询方法 |
| `tools/_gui_server.py` | API：/api/pangu/recent-actions /action-log /stats |
| `tools/_agent_html_guard.py` | auto_guard 每次操作写入 WriteIntent（带 level 分级） |

### 8.6 历史教训（2026-06-08）

**事件**：RTS TAB 功能被黄金副本自动恢复覆盖，根因三层链式故障：
1. BOM 字符（U+FEFF）触发健康检查误报
2. `check_encoding()` 黄金副本更新路径是死代码（只在不健康时调 auto_guard，auto_guard 只在健康时更新黄金）
3. 26 小时前的黄金副本恢复覆盖了含 RTS 功能的最新文件

**教训**：
- 自卫系统比 AI 更危险——它没有"不理解就不动"的常识
- BOM 是隐形语法错误——不破坏编译但破坏字符串匹配
- 死代码路径是定时炸弹——需要每个条件分支都有测试覆盖
- 系统必须能感知自身故障——修复成功 ≠ 没出过问题

### 8.7 AI 信用评分系统：`_rts_credit.py`（2026-06-08）

**位置**: `_memory_/tools/_rts_credit.py`

#### 8.7.1 机制

满分 100，违规扣分，连续合规回血：

| 违规类型 | 扣分 | 触发条件 |
|---------|------|---------|
| `no_verify` | -10 | 报告前未写 WriteIntent 验证 |
| `encoding_corrupt` | -20 | 编码损坏（文件被 BOM 污染等） |
| `git_uncommitted` | -5 | 修改后未提交 |
| `skip_summary` | -10 | 任务后不写总结/归档 |
| `skip_cleanup` | -5 | 不清理临时文件 |

**阈值**：
- 60 → 低于 60 GUI 黄色告警（warning）
- 30 → 低于 30 阻断写操作（blocked）

**回血规则**：
- 每次执法巡检全通过 +1 分
- 每小时最多恢复 5 分
- **低分区加速（B 型）**：分数 < 30 时每次 +3 分（base 1 + bonus 2）

#### 8.7.2 滞后保护（A 型）

解决分数在阈值 30 附近来回横跳导致的间歇性阻断问题：

```
分数 < 30 → 阻断写操作（can_write=false）
分数回升 > 30 → 启动 30 分钟保护期
保护期内 → 即使再次挨罚掉回 <30，can_write 仍保持 true
保护期到 → 恢复正常规则
```

保护期参数 `hysteresis_duration: 1800` 秒（`_rts_credit.py` 的 `SCORING` 常量）。

#### 8.7.3 写权限 vs 读取分离

写权限阻塞仅影响文件修改操作，不阻断任何 API 请求：

| 操作 | 阻断期行为 |
|------|-----------|
| 所有 GET API | 正常返回，不受影响 |
| POST/PUT 写文件 | 显示阻断，使用按钮可重置 |
| TAB 数据加载 | 完全不受影响 |
| 执法监控 | 仅显示 G-E6 异常，不中断巡检 |

#### 8.7.4 API 端点

| 方法 | 端点 | 用途 |
|------|------|------|
| `GET` | `/api/rts/credit` | 查询当前信用分、等级、违规历史 |
| `POST` | `/api/rts/credit/reset` | 重置为 100（需要确认） |

#### 8.7.5 GUI

enforcement tab 的 AI 信用评分卡片包含：
- 当前评分（大号数字 + 颜色）
- 等级文字（已阻断 / 警告 / 正常）
- 近 20 次违规计数
- 写权限状态
- **「重置为 100」按钮**（点击确认后调 POST 重置）

#### 8.7.6 关键文件

| 文件 | 说明 |
|------|------|
| `tools/_rts_credit.py` | 信用引擎：计分、扣分、回血、滞后保护 |
| `tools/_enforcement_monitor.py` | G-E6 检测 + `_credit_auto_recover()` 自动回血 |
| `tools/_gui_server.py` | `GET /api/rts/credit` + `POST /api/rts/credit/reset` |
| `tools/dist/gui/agent.html` | enforcement tab 信用评分卡片 + 重置按钮 |


## 3.9 认知增强系统全链路

### 架构总览

认知增强系统由 7 个模块 + 1 个配置文件组成，按 Phase 1A->1B->2->3 分阶段实施：

`
cfa_agent.py (主循环, feature flag 控制)
  +-- cognitive_coordinator.run_cycle(state)      [Phase 1B]
       +-- memory_cortex (WM->STM->LTM)              [Phase 1A]
       |    +-- store/recall/search/consolidate
       +-- decision_chain (6步+3次回溯)              [Phase 2]
       |    +-- Problem->Context->Options->Eval->Decision->Action
       +-- strategy_selector (10策略+快速模拟)        [Phase 3]
       |    +-- 5D向量->余弦相似度->Top-3模拟
       +-- task_planner (DAG+Tarjan循环检测)         [Phase 3]
            +-- AND/OR/LEAF节点->自动快照

认知审计 (独立于主循环):
  +-- capsule_auditor.run_integrity_check()         [Audit#006, 启动时]
  +-- capsule_hot_reloader.check_for_changes()      [Audit#010, 60s轮询]
`

**配置**：cognitive_config.json 统一管理，enabled: false 默认关闭

`json
{
  "enabled": false,
  "module_timeout_ms": 200,
  "backpressure_max_queue": 50,
  "metrics_report_interval_s": 60,
  "enabled_modules": [],
  "memory_cortex": {
    "wm_max_size": 50,
    "stm_max_size": 1000,
    "stm_retrieval_timeout_ms": 80,
    "ltm_retrieval_timeout_ms": 100,
    "forget_llm_budget_tokens": 1000,
    "forget_interval_s": 300,
    "forget_score_threshold": 0.2
  }
}
`

**启用条件**：operator 手动设置 enabled: true 并重启 agent；建议每 Phase 观察 >=3 天。

**cfa_agent.py 集成**（主循环插入点）：

`python
# 主循环的 state 准备阶段之后
if config.get("cognitive_enhancements_enabled", False):
    try:
        result = await coordinator.run_cycle(current_state)
        if result.success and result.confidence > 0.5:
            apply_cognitive_result(result)
        await audit_sink.write(result)
    except Exception as e:
        logger.warning(f"Cognitive cycle failed (graceful): {e}")
`

**Phase 依赖关系**：

`
Phase 1A (协议+记忆) ---> Phase 1B (协调器+集成) ---> Phase 2 (决策链) ---> Phase 3 (策略+规划)
    42/42 tests          32/32 tests                   47/47 tests          92/92 tests
                                                                                |
                                                                        Audit#006/#010
                                                                        47/47 integration
`

---

### 3.65 _cognitive_interfaces.py — 认知接口协议层 🆕

**位置**：_memory/tools/_cognitive_interfaces.py  
**版本**：v1.0 (2026-06-08)  
**行数**：520行  
**职责**：定义认知系统核心协议 — 3个Protocol接口、3个DataClass、20个错误码  
**Phase**：Phase 1A

**核心Protocol接口**（@runtime_checkable）：
| Protocol | 关键方法 | 用途 |
|----------|----------|------|
| CognitiveModule | initialize(), process(), health(), get_metrics(), module_id(), shutdown() | 所有认知模块的统一契约 |
| StateChangeSubscriber | on_state_transition(old, new, delta) | 状态变更事件订阅 |
| AuditSink | write(entry), health() | 不可变审计日志写入 |

> 注：MemorySystem/DecisionEngine/StrategyProvider/TaskPlannerProtocol 等接口**不作为独立Protocol定义**，而是由 coordinator 的 phase_map 按约定调用各模块的 process() 方法。这种设计减少了Protocol数量，同时保持了灵活组合能力。

**设计决策**：
- 使用 @runtime_checkable Protocol 而非 ABC — 支持结构子类型（structural subtyping），模块无需显式继承也能协议兼容，降低耦合
- api_version 属性作为版本兼容性标记（当前 v1.0），主版本变更表示不兼容

**错误码体系**（6段、20个码值）：

| 段 | 范围 | 代表码 | 含义 |
|----|------|--------|------|
| 0xxx 协调层 | 1-5 | ERR_COORD_TIMEOUT=1 / CIRCUIT_BREAK=2 / CONFIG_LOAD=3 / MODULE_NOT_FOUND=4 / BACKPRESSURE_FULL=5 | 子模块超时/熔断 |
| 1xxx 记忆皮层 | 1001-1006 | ERR_MEM_WM_OVERFLOW=1001 / STM_WRITE=1002 / LTM_RETRIEVAL=1003 / EMBEDDING=1004 / FORGET_COMPRESS=1005 / RETRIEVAL_PARTIAL=1006 | WM溢出/STM写入/LTM超时 |
| 2xxx 决策链 | 2001-2005 | ERR_DEC_TIMEOUT=2001 / BACKTRACK_LIMIT=2002 / LOW_CONFIDENCE=2003 / LLM_PARSE=2004 / WALL_CLOCK=2005 | 推理超时/回溯超限 |
| 3xxx 策略选择 | 3001-3004 | ERR_STRAT_TREE_LOAD=3001 / SIM_TIMEOUT=3002 / NO_VALID=3003 / EXECUTION_ERROR=3004 | 策略树加载/模拟超时 |
| 4xxx 任务规划 | 4001-4003 | ERR_PLAN_CYCLE_DETECTED=4001 / PERSIST=4002 / UNDEFINED_TASK=4003 | DAG循环/持久化失败 |
| 5xxx 审计 | 5001 | ERR_AUDIT_WRITE=5001 | 审计写入失败 |

---

### 3.66 _memory_cortex.py — 三层记忆皮层 (WM→STM→LTM) 🆕

**位置**：_memory/tools/_memory_cortex.py  
**版本**：v1.0 (2026-06-08)  
**行数**：942行  
**职责**：实现工作记忆→短期记忆→长期记忆的三层记忆架构  
**Phase**：Phase 1A

**三层架构**：

| 层级 | 容量 | 持久化 | 检索延时SLA | 特征 |
|------|------|--------|------------|------|
| WM (工作记忆) | 50项 | 不持久化 | <1ms | 最近交互上下文，LRU淘汰，deque实现 |
| STM (短期记忆) | 1000项 (默认) | SQLite (WAL模式) | <50ms P99 | Session级持久化，混合排序 score=0.4×keyword_sim+0.3×importance+0.3×recency |
| LTM (长期记忆) | 无限制 | JSON文件 | <100ms P99 | 跨Session知识，consolidate后写入 _cache/ltm/ |

**核心机制**：
- **WM→STM→LTM自动巩固**：store() 自动根据 layer 参数写入对应层级
- **混合排序**：STM/LTM检索均使用 score=0.4×keyword_sim + 0.3×importance + 0.3×recency (keyword_sim基于关键词匹配，非语义嵌入)
- **分级超时**：STM检索 asyncio.wait_for(80ms)，LTM检索 asyncio.wait_for(100ms)，超时返回partial=True
- **遗忘压缩**：触发条件 score < 0.2 且 STM 条目 > 1000；后台异步任务压缩低评分条目；LLM调用预算 ≤1000 tokens/次，频率上限 1次/5分钟
- **asyncio.Lock** 序列化所有写操作**功能验证**：42/42 测试通过

---

### 3.67 _cognitive_coordinator.py — 认知协调器 🆕

**位置**：_memory/tools/_cognitive_coordinator.py
**版本**：v1.0 (2026-06-08)
**行数**：490行
**职责**：认知模块的编排与生命周期管理 — 断路器、信号量、日志审计、phase_map、工厂注册
**Phase**：Phase 1B

**核心机制**：
| 组件 | 参数 | 用途 |
|------|------|------|
| Circuit Breaker | max_failures=5, reset_timeout=60s | 防止故障模块级联崩溃 |
| Semaphore | max_concurrent=3 | 限制并发认知循环数 |
| LoggingAuditSink | — | 所有操作异步日志记录 |
| PhaseMap | 6个phase | 按优先级编排认知模块执行顺序 |
| ModuleFactory | 注册+创建 | 延迟实例化，按配置创建 |

**执行流程**：
`
run_cycle()
  → phase_map按优先级排序
  → 对每个phase: 检查断路器→获取信号量→执行module.process()
  → 超时保护 (全局15秒)
  → 收集结果 → 返回CognitiveResult
`

**功能验证**：32/32 测试通过
**cfa_agent.py 集成**：初始化时创建coordinator，主循环中调用 run_cycle()（feature flag 控制）

---

### 3.68 _decision_chain.py — 决策推理链 (6步+回溯) 🆕

**位置**：_memory/tools/_decision_chain.py
**版本**：v1.0 (2026-06-08)
**行数**：958行 (36KB)
**职责**：6步结构化推理链，支持3级回溯、LLM调用、守护模式
**Phase**：Phase 2

**6步推理链**：
`
1. 问题解析 → 2. 相关记忆检索 → 3. 候选方案生成 → 4. 方案评估 → 5. 最优选择 → 6. 行动计划
`

**回退机制**：
- **3级回溯**：每步均可回溯上一步重新推理
- **LLM调用**：专用 ThreadPoolExecutor(max_workers=1)，超时8秒
- **全步骤fallback**：每一步都有默认结果兜底
- **守护模式**：跳过LLM调用，使用纯规则推理

**架构决策**：
- 使用直接API调用（绕过 _qwen_harness 多模型 fallback 链），避免3主机×4模型的超时累加
- 专用单线程执行器，避免 run_in_executor 线程堆积

**功能验证**：47/47 测试通过

---

### 3.69 _strategy_selector.py — 策略选择器 (10策略+快速模拟) 🆕

**位置**：_memory/tools/_strategy_selector.py
**版本**：v1.0 (2026-06-08)
**行数**：472行 (15KB)
**职责**：根据系统状态从10种预定义策略中选择最优策略，支持快速模拟执行
**Phase**：Phase 3 (无LLM依赖)

**10种策略**：
| 策略 | 适用场景 |
|------|----------|
| 紧急止损 | 严重错误/资源耗尽 |
| 安全加固 | 入侵检测/证书过期 |
| 渐进优化 | 性能下降/高延迟 |
| 知识扩容 | 知识缺口>30% |
| 并行探索 | 不确定性高/多方案 |
| 深度聚焦 | 高价值单一目标 |
| 快速响应 | 用户紧急请求 |
| 常规运维 | 无异常稳态运行 |
| 审计追溯 | 审计发现异常 |
| 认知唤醒 | 低活跃度低知识更新 |

**选择算法**：
1. 构建5维状态向量 (错误/告警/资源/知识/交互)
2. 与策略画像向量计算余弦相似度
3. 取Top-3相似策略，快速模拟执行结果
4. 最终选择模拟效果最优的策略

**功能验证**：92/92 测试通过（含Phase 3 standalone全量）

---

### 3.70 _task_planner.py — DAG任务规划器 (AND/OR/LEAF) 🆕

**位置**：_memory/tools/_task_planner.py
**版本**：v1.0 (2026-06-08)
**行数**：699行 (24KB)
**职责**：将策略转化为可执行的任务DAG，支持暂停/恢复/取消、循环检测、自动快照
**Phase**：Phase 3 (无LLM依赖)

**节点类型**：
| 类型 | 语义 | 执行条件 |
|------|------|----------|
| AND | 并行分支 | 所有子节点完成 |
| OR | 选择分支 | 任一子节点完成 |
| LEAF | 原子任务 | 直接执行 |

**核心机制**：
- **Tarjan强连通分量**：检测任务依赖中的循环依赖
- **自动快照**：每5分钟保存到 _cache/task_progress.json
- **暂停/恢复/取消**：任务级生命周期控制
- **守护模式**：跳过复杂操作，直接执行核心链

**功能验证**：92/92 测试通过（含Phase 3 standalone全量）

---

### 3.71 _cognitive_audit.py — 认知审计系统 (Audit#006+#010) 🆕

**位置**：_memory/tools/_cognitive_audit.py
**版本**：v1.0 (2026-06-08)
**行数**：599行
**职责**：认知胶囊完整性检查 (Audit#006) + 热重载 (Audit#010)
**Phase**：集成测试 (47/47全通过)

**Audit#006 — CapsuleAuditor (启动完整性检查)**：
- 对比 capsule_manifest.json vs 文件系统实际状态
- 检查项：版本读取、条目计数、缺失胶囊、多余文件、签名缺失/失败
- 使用子串匹配  in b or b in a 处理文件名/名称差异
- 结果写入 WriteIntent 不可变审计日志

**Audit#010 — CapsuleHotReloader (热重载)**：
- 每60秒检测 capsule_manifest.json 版本/条目变更
- 检测项：manifest_version/updated 时间戳、胶囊新增/删除、级别/依赖变更
- 检测到变更 → 写入WriteIntent → 触发 _load_startup_knowledge() 重载

**cfa_agent.py集成**：
| 位置 | 操作 | 
|------|------|
| 初始化字段 | _capsule_auditor + _capsule_hot_reloader |
| 启动阶段 | 
un_startup_integrity_check() 在 _load_startup_knowledge() 之后 |
| 主循环 | hot_reloader.check_for_changes() 与 P5.4超时检查并行 |

**功能验证**：47/47 集成测试通过

---

**边界设计**：
- 签名验证需要 cryptography 库，无此库时跳过
- 热重载只做 append 语义（不卸载已加载胶囊）
- 4个胶囊的文件名与manifest名称存在固有差异（额外描述文本），使用子串匹配
- 所有审计操作失败不阻断 agent 启动


---


## 附录

### A.1 辅助资源索引

以下文件虽非核心模块，但属于**支撑性认知资产**，明确其定位与使用场景：

| 文件 | 类型 | 定位 | 使用场景 | 行数 |
|------|------|------|---------|------|
| **stress_test.py** | 测试脚本 | 并发压力测试工具 | 验证多AI并发控制有效性 | 215行 |
| **benchmark.py** | 测试脚本 | 性能基准测试工具 | 对比有锁/无锁性能影响 | 171行 |
| **CFA_CONCURRENCY_INTEGRATION_GUIDE.md** | 集成指南 | 并发控制实施指南 | Phase 2-3集成参考 | 284行 |
| **doc_audit.py** | 审计工具 | 文档质量审计器 | 新增章节首次评分 | 231行 |
| **doc_sync_trigger.py** | 同步工具 | 文档-代码同步触发器 | 自动标记待审计文件 | 215行 |

**使用规范**：
- 测试脚本：定期运行（每周/每月），验证系统性能
- 集成指南：实施新功能时参考，确保遵循最佳实践
- 审计工具：新增文档章节后立即运行，确保质量>=8.0分
- 同步触发器：代码变更后自动运行，标记待审计文件

---

### A.2 文档质量评分标准

**评分维度**（每项0-10分）：

| 维度 | 权重 | 说明 |
|------|------|------|
| **API示例可运行性** | 20% | 代码示例是否可直接运行 |
| **职责描述一致性** | 25% | 描述是否与代码实际行为一致 |
| **信息密度** | 20% | 避免过度抽象或信息冗余 |
| **代码行数验证** | 15% | 文档行数是否与实际文件匹配 |
| **版本信息准确性** | 20% | 版本号和日期是否准确 |

**合格标准**：
- ✅ 平均分 >= 8.0：合格
- ⚠️ 平均分 7.0-7.9：需改进
- ❌ 平均分 < 7.0：不合格，必须重写

**审计流程**：
```
1. 新增/修改章节
   ↓
2. 运行 doc_audit.py 自动评分
   ↓
3. 分数 >= 8.0 → 合并到DEVELOP.md
   ↓
4. 分数 < 8.0 → 修复后重新审计
```

---

### A.3 认知边界管理

**核心模块**（3.1-3.26）：
- 必须在DEVELOP.md中有完整章节
- 必须通过文档质量审计（>=8.0分）
- 代码变更时自动触发文档复审

**辅助资源**（A.1）：
- 在辅助资源索引中记录
- 定期验证可用性
- 无需完整章节，但需明确定位

**灰色地带**（未归类文件）：
- 临时脚本、调试工具、备份文件
- 不纳入文档体系
- 定期清理（每月一次）

---

### A.4 文档-代码同步触发器规则

**自动标记"待审计"**：
- 当tools目录**新增**Python文件时
- 当tools目录**删除**Python文件时
- 当文件**变更超过5个**时，触发文档复审

**触发器使用方式**：
```bash
# 手动检查
python doc_sync_trigger.py --check

# 查看待审计文件
python doc_sync_trigger.py --pending

# 清除已审计文件
python doc_sync_trigger.py --clear file1.py file2.py

# 生成同步报告
python doc_sync_trigger.py --report
```

**集成到工作流**：
1. **开发前**：运行`--check`检查是否有待审计文件
2. **开发后**：运行`--check`标记新增/修改文件
3. **提交前**：运行`--report`生成同步报告
4. **定期**：每周运行`--pending`清理待审计文件

**状态文件**：
- `.doc_sync_state.json`：同步状态（自动生成）
- `doc_audit_report.json`：审计报告（自动生成）

---

### A.5 Git Hook 集成（2026-06-02更新）🔐

**定位**：代码质量闸门，防止未经验证的代码被提交

**当前 hook 能力**：
- ✅ **DEVELOP.md 健康度**：修改 DEVELOP.md 时自动运行 `verify_develop_health.py`
- ✅ **Python 语法检查**：暂存的 `.py` 文件逐个执行 `py_compile`
- ✅ **核心模块测试**：修改 `auto_whitelist` 时自动运行白名单测试
- ✅ **拒绝拦截**：任一项失败 → commit 被拒绝，输出具体错误

**安装方式**（本地 `.git/hooks/pre-commit`，不追踪进 git）：
```bash
# 已自动安装在 .git/hooks/pre-commit
# 无需手动安装
```

**工作流**：
```
git commit
  ↓
pre-commit Hook 触发
  ↓
① DEVELOP.md 修改？ → 运行健康度验证
② .py 文件修改？ → py_compile 语法检查
③ 核心模块修改？ → 运行单元测试
  ↓
全部通过 → ✅ 允许提交
任一项失败 → ❌ 拒绝提交 + 输出具体错误
```

**逃生通道**（仅在紧急 hotfix 时使用，L0_DEV 铁律禁止滥用）：
```bash
git commit --no-verify -m "紧急修复"
```
```

**核心文件**：
| 文件 | 职责 | 行数 |
|------|------|------|
| **pre_commit_hook.py** | Hook核心逻辑 | 280行 |
| **install_hook.py** | 安装/卸载脚本 | 149行 |
| **.hook_escape_log.json** | 逃逸日志（自动生成） | - |

**设计决策**：
1. **仅审计暂存文件**：避免全量扫描拖慢体验
2. **输出扣分项+修复建议**：不是简单阻断，而是指导修复
3. **记录逃逸日志**：--no-verify不是漏洞，而是可追溯的逃生通道
4. **无.git静默跳过**：不增加Git强制依赖，闸门机制仍可正常工作

---

### A.6 反向验证引擎（2026-05-24新增）🔄

**定位**：让"对齐"从被动审计进化为主动指引，实现代码与文档的量子纠缠

**核心功能**：
- 扫描DEVELOP.md建立代码→文档双向映射（23个映射）
- 检测代码变更（Git或mtime双模式）
- 生成结构化文档更新建议
- 输出.doc_update_suggestions.json供AI或人工消费

**使用方式**：
```bash
# 扫描建立映射
python reverse_validator.py --scan

# 检测变更并生成建议
python reverse_validator.py --check-changes

# 显示映射关系
python reverse_validator.py --show-map

# 导出映射索引
python reverse_validator.py --export-map
```

**建议类型**：
- `[LINES]` 代码行数变化 → 建议更新文档记录
- `[NEW]` 新增函数 → 建议补充到核心功能章节
- `[API]` API接口验证 → 检查命令是否仍有效
- `[VERIFY]` 职责一致性 → 验证描述与实际实现匹配

**工作流**：
```
代码变更
  ↓
reverse_validator.py --check-changes
  ↓
检测变更文件 + 匹配映射关系
  ↓
生成结构化建议:
  - [LINES] 行数变化 (482→495)
  - [NEW] 新增函数 (check_deadlock, force_release)
  - [API] API接口验证 (4个命令)
  - [VERIFY] 职责一致性验证
  ↓
输出.doc_update_suggestions.json
  ↓
AI/人工根据建议精准更新文档
```

**核心文件**：
| 文件 | 职责 | 行数 |
|------|------|------|
| **reverse_validator.py** | 反向验证引擎核心 | 436行 |
| **.code_doc_map.json** | 代码→文档映射索引（自动生成） | - |
| **.doc_update_suggestions.json** | 文档更新建议（自动生成） | - |

**映射结果**：
- 覆盖章节：3.0 - 3.26（23个核心模块）
- 包括：_cfa_lock.py, cnx_chroma.py, _fcg_gate.py, _gui_tray.py等
- 映射字段：chapter_id, chapter_name, file_path, line_count, apis, functions

**设计决策**：
1. **精准识别**：仅对DEVELOP.md中的核心模块生成建议，工具文件不干扰
2. **结构化输出**：JSON格式，AI可直接消费，人工可快速理解
3. **双模式检测**：Git优先（精确），mtime降级（兼容无Git场景）
4. **CFA四大原则对齐**：依赖自举/可迁移/跨系统/跨框架

---

## 11. Agent权限边界与安全体系（2026-05-23新增）

> **核心原则**：Agent在框架内运行，必须明确界定其权限边界，防止逻辑层面越权。

### 11.1 Agent绝对不可拥有的能力

1. **修改安全闸门配置**
   - 不可调用：`redline_gate.py --update`
   - 不可修改：`gate.lock`、`*.sha256`、`*.sig`文件
   - 不可访问：`CFA_ADMIN_TOKEN`环境变量

2. **访问私钥/密钥**
   - 不可读取：PGP私钥文件
   - 不可读取：`CFA_GATE_SECRET`环境变量
   - 不可调用：`gate_signer.py --sign`（签名操作）

3. **提权操作**
   - 不可修改文件系統权限
   - 不可启动/停止守护进程
   - 不可修改其他Agent的凭证

### 11.2 框架保障机制

#### 接口级鉴权
```python
# redline_gate.py
# AI可调用（只读）：
--verify    # 验证文件完整性
--status    # 查看状态
--check     # 心跳检查（JSON输出）

# 管理员专用（需CFA_ADMIN_TOKEN）：
--update    # 更新哈希/签名
```

#### 状态签名防伪造
```python
# gate_signer.py
# 框架用私钥签名：
python gate_signer.py --sign '{"gate": "redline", "enabled": true}'

# Agent验签（只读）：
python gate_signer.py --verify '{"gate": "redline", "enabled": true, "signature": "xxx"}'
```

#### 守护进程独立运行
```bash
# 由用户启动，AI无法控制：
python gate_daemon.py --start

# 每30秒自动验证PGP签名
# 失败 → 写gate.lock（AI只能读）
# 通过 → 删除gate.lock
```

### 11.3 负反馈机制

**安全违规记录**：`_cache/gate_violations.json`

当检测到Agent尝试：
- 调用`--update`（无ADMIN_TOKEN）
- 伪造闸门状态（签名验证失败）
- 修改锁定文件

系统会：
1. 记录违规事件（时间戳+行为+详情）
2. 拒绝执行
3. 返回错误信息：“闸门状态由系统强制管理，不可通过对话或工具修改”

### 11.4 安全事件记录

| 日期 | 事件 | 修复措施 |
|------|------|----------|
| 2026-05-23 | Agent声称能修改闸门开关 | 1. 实施接口级鉴权<br>2. 添加状态签名<br>3. 启动守护进程<br>4. 建立负反馈机制 |

### 11.5 密钥管理

**用户控制（AI不知道）：**
```powershell
# 设置管理员TOKEN
$env:CFA_ADMIN_TOKEN = "你的密码"

# 设置闸门签名密钥
$env:CFA_GATE_SECRET = "你的密钥"

# 永久设置（系统环境变量）
[System.Environment]::SetEnvironmentVariable("CFA_ADMIN_TOKEN", "你的密码", "User")
```

**PGP密钥：**
- 私钥：用户离线生成，AI永远不知道
- 公钥：`_memory_/CFA_0x2950DEB15FC211DB_public.asc`
- 签名文件：`_cache/*.sig`

---

## 📝 文档更新保障体系

> **⚠️ 血泪教训**：如果开发文档缺失或过时，后期将无法补齐，会完全陷入雷区，导致误读和影响推进方向。
> 本文档更新保障体系的目标：让文档更新成为“呼吸般的本能”，而非“额外的负担”。

### 保障体系概览

| 层次 | 机制 | 触发时机 | 保障措施 |
|------|------|---------|----------|
| **L0 - 强制** | Git Hook预提交审计 | `git commit` | 文档质量<8.0分阻止提交 |
| **L1 - 自动** | 反向验证引擎 | 代码变更后 | 自动生成文档更新建议 |
| **L2 - 半自动** | 文档-代码同步触发器 | 文件变更>5个 | 标记待审计文件 |
| **L3 - 手动** | 定期文档复审 | 每周/每月 | 人工审查+补充 |

### L0：Git Hook预提交审计（强制）

**定位**：最后一道防线，阻止低质量提交

**工作原理**：
```bash
git commit
  ↓
pre-commit Hook触发
  ↓
检测暂存文件（仅Python/Markdown）
  ↓
运行doc_audit.py针对性审计
  ↓
分数 >= 8.0 → ✅ 允许提交
分数 < 8.0 → ❌ 阻止提交 + 输出修复建议
```

**核心文件**：
- `pre_commit_hook.py`（280行）：Hook核心逻辑
- `install_hook.py`（149行）：安装/卸载脚本
- `.hook_escape_log.json`：逃逸日志（可追溯）

**逃生通道**：
```bash
# 紧急hotfix（记录逃逸日志）
git commit --no-verify -m "紧急修复"

# 查看逃逸记录
cat .hook_escape_log.json
```

> **关键设计**：`--no-verify`不是漏洞，而是可追溯的逃生通道。所有逃逸操作都会被记录。

### L1：反向验证引擎（自动）

**定位**：让“对齐”从被动审计进化为主动指引

**工作原理**：
```bash
# 1. 扫描建立代码→文档双向映射
python reverse_validator.py --scan

# 2. 检测代码变更并生成建议
python reverse_validator.py --check-changes

# 3. 输出结构化建议（供AI或人工消费）
.doc_update_suggestions.json
```

**建议类型**：
- `[LINES]` 代码行数变化 → 建议更新文档记录
- `[NEW]` 新增函数 → 建议补充到核心功能章节
- `[API]` API接口验证 → 检查命令是否仍有效
- `[VERIFY]` 职责一致性 → 验证描述与实际实现匹配

**映射关系**：
- 当前已建立23个代码→文档双向映射
- 每个映射包含：文件路径、函数名、文档章节、验证规则

### L2：文档-代码同步触发器（半自动）

**定位**：检测大规模变更，触发文档复审

**自动标记“待审计”**：
- 当tools目录**新增**Python文件时
- 当tools目录**删除**Python文件时
- 当文件**变更超过5个**时，触发文档复审

**使用方式**：
```bash
# 手动检查
python doc_sync_trigger.py --check

# 查看待审计文件
python doc_sync_trigger.py --pending

# 清除已审计文件
python doc_sync_trigger.py --clear file1.py file2.py

# 生成同步报告
python doc_sync_trigger.py --report
```

**集成到工作流**：
1. **开发前**：运行`--check`检查是否有待审计文件
2. **开发后**：运行`--check`标记新增/修改文件
3. **提交前**：运行`--report`生成同步报告
4. **定期**：每周运行`--pending`清理待审计文件

### L3：定期文档复审（手动）

**定位**：人工审查，确保文档的完整性和准确性

**复审清单**：

| 周期 | 复审内容 | 负责人 |
|------|---------|--------|
| **每周** | 清理待审计文件，更新LAST_UPDATED日期 | 开发者 |
| **每月** | 全面审查DEVELOP.md，补充缺失章节 | 架构师 |
| **每季度** | 架构演进审查，更新设计决策记录 | 核心团队 |

**复审步骤**：
1. 运行`python reverse_validator.py --scan`重新扫描
2. 运行`python doc_sync_trigger.py --pending`查看待审计文件
3. 逐条处理待审计文件，更新DEVELOP.md
4. 更新文档末尾的“最后更新”日期
5. 提交并推送：`git add DEVELOP.md && git commit -m "docs: 定期复审" && git push`

### 文档安全性保障

**防篡改机制**：
1. **Git版本控制**：所有修改都有历史记录，可追溯
2. **数字签名**（可选）：对关键章节使用Ed25519签名
3. **定期备份**：每周自动备份到`.backup/`目录

**防丢失机制**：
1. **本地Git仓库**：所有历史版本保留在本地
2. **远程GitHub仓库**：推送到`https://github.com/nx5888/cfa-memory.git`
3. **定期导出**：每月导出PDF/HTML版本存档

**文档健康度指标**：
- ✅ 最后更新日期 < 7天
- ✅ 待审计文件数 = 0
- ✅ 文档质量审计 >= 8.0分
- ✅ 代码→文档映射覆盖率 >= 90%

### 紧急恢复流程

**场景**：文档严重过时或缺失

**恢复步骤**：
1. **立即停止开发**，避免进一步偏离
2. **运行反向验证**：`python reverse_validator.py --check-changes`
3. **生成更新建议**：查看`.doc_update_suggestions.json`
4. **逐条处理建议**，补充缺失内容
5. **运行文档审计**：`python doc_audit.py --full`
6. **确认质量达标**：分数 >= 8.0
7. **提交并推送**：`git add DEVELOP.md && git commit -m "docs: 紧急恢复" && git push`
8. **复盘**：记录缺失原因，完善保障体系

> **核心原则**：宁可停止开发1天，也不能让文档缺失1个月。文档是推进方向的指南针，缺失文档就是盲人摸象。

### 文档更新责任矩阵

| 角色 | 职责 | 触发条件 |
|------|------|----------|
| **开发者** | 代码变更后更新对应章节 | 每次代码提交 |
| **架构师** | 审查设计决策记录的完整性 | 每月定期 |
| **AI助手** | 生成更新建议，辅助补充内容 | 反向验证触发 |
| **核心团队** | 季度架构演进审查 | 每季度定期 |

---

> **最后更新**：2026-05-31（v3.9: GUI Agent ZMQ字段名双兼容+REQ socket自愈机制+agent.html字段对齐+start_gui.bat交互菜单；上版: redline_gate.py PGP占位+gate_daemon死锁修复+build_agent.ps1/verify_p5.py补建）
> **保障体系版本**：v1.0
> **核心目标**：让文档更新成为"呼吸般的本能"，而非"额外的负担"

---

> 安全体系版本：v1.1
> 最后更新：2026-05-31（GUI Agent ZMQ通信修复：字段名双兼容+REQ socket自愈+前端字段对齐+start_gui.bat交互菜单）


## 11.8 Git强制推送门控（2026-06-04新增）

> **核心原则**: AI对文件的所有修改必须纳入Git版本控制，不可遗漏。

### 三层强制机制

| 层 | 组件 | 机制 |
|----|------|------|
| 闸门守护 | `gate_daemon.py` `verify_git_status()` | 每30秒执行`git status --porcelain`，未提交则`lock_system` |
| GUI指示 | `agent.html` hacking tab | `Git: clean`(绿色) / `Git: N files`(橙色) |
| API查询 | `GET /api/git/status` | 返回`clean`, `modified_count`, `files`列表 |

### 违规惩罚

- 检测到未提交改动 -> 写`gate.lock`系统锁定
- 违规记录: `gate_violations.json` (type: git_uncommitted)
- GUI实时标签警告

### 豁免

- `_cache/` 和 `backups/` 目录不计入检测




## 11.10 盘古五道执法监控体系（2026-06-04新增）

> **核心原则**: 机械约束 > 行为指令。五道独立检查 + 自动恢复，Agent主循环每120秒巡检。

### G-E1: 编码完整性

- **检查**: 全量 md/json/html 文件 UTF-8 扫描
- **文件**: `gate_daemon.py` `verify_encoding()`, `_enforcement_monitor.py` `check_encoding()`
- **自恢复**: 检测到 `U+FFFD` 替换字符 → `git checkout` 秒级恢复
- **预防**: `_cfa_write.py` 安全写代理——所有中文文件操作的唯一合法通道，写入前备份、写入后验证

### G-E2: Git强制推送

- **检查**: `git status --porcelain` 检测未提交文件
- **文件**: `gate_daemon.py` `verify_git_status()`, `_enforcement_monitor.py` `check_git()`
- **违规**: 系统锁定 + 违规记录写入 `gate_violations.json`

### G-E3: WriteIntent验证

- **检查**: AI完成任务前是否写入验证记录
- **文件**: `_write_intent.py` `last_task_verified()`, `_enforcement_monitor.py` `check_write_intent()`
- **违规**: GUI hacking tab 显示红色"未驗證"标识

### G-E4: 闸门锁状态

- **检查**: `gate.lock` 文件是否存在
- **文件**: `_enforcement_monitor.py` `check_gate_lock()`
- **违规**: 系统锁定阻止所有操作

### G-E5: 备份新鲜度

- **检查**: 最近核心快照是否在20分钟内
- **文件**: `_backup_all.py` `get_auto_backup_status()`, `_enforcement_monitor.py` `check_backup()`

### 自恢复机制

```python
from _enforcement_monitor import auto_recover
# 1. G-E1: git checkout 恢复编码损坏
# 2. G-E2: git add + commit 自动提交
# 3. 故障前先打快照再恢复（兜底保护）
```

### 注册位置

| 组件 | 集成点 |
|------|--------|
| cfa_agent.py | 第120秒巡检 → `_enforcement_check()` → 失败则 `_enforcement_recover()` |
| gate_daemon.py | 第30秒巡检 + `verify_encoding()` + `verify_git_status()` + `verify_ai_verification()` |
| _gui_server.py | `GET /api/enforcement/status` + `POST /api/enforcement/recover` |
| agent.html | hacking tab 文件完整性卡片旁: AI验证 + Git状态 双标签 |
| tabs/enforcement.html | 五道门状态面板 + 一键恢复按钮 |

### 安全写代理 `_cfa_write.py`

```
python _cfa_write.py read <path>              # 读取 + 编码校验
python _cfa_write.py write <path> <tmp>       # 写入 + UTF-8验证
python _cfa_write.py edit <path> <old> <new>  # 编辑 + 编码验证
python _cfa_write.py check <path>             # 编码健康检查
```

写入流程: 备份 → 写入 → 验证UTF-8 → 确认无替换字符 → 成功。任何步骤失败即拒绝写入。

### `_code_validation.py` — 符号级代码校验（2026-06-10新增）

**目的**：在 `py_compile` 语法校验之上增加符号级校验，捕获 AI 幻觉——不存在的导入、不存在的符号、修改文件导致下游引用断裂。

**集成**：`_cfa_write.py` 在每次 `.py` 写入后自动调用 `_post_write_validation()`，执行 `_code_validation.validate_code_after_write()`。非阻断——写照样写，但日志告警，AI 必须排查。

**校验项**：
1. **导入解析**：`import X` / `from X import Y` → 确认模块文件存在于项目中
2. **符号存在性**：`from X import Y` → 确认 Y 在 X 的 AST 定义中
3. **下游断裂**：改文件 A 后，遍历项目中所有 `import A` 的文件，重新 AST 解析

**设计**：零外部依赖（仅 `ast` 模块），标准库/第三方包自动豁免。


## 11.9 文档编码完整性门控（2026-06-04新增）

> **核心原则**: 所有md/json/html文件必须保持有效UTF-8编码，编码损坏立即锁定系统。

### 检测机制

`gate_daemon.py` `verify_encoding()` 函数每30秒扫描:
- 根目录 `*.md`, `*.json`
- `config/*.json`  
- `buffer/*.md`, `buffer/*.json`
- `tools/dist/gui/*.html`
- `knowledge_base/**/*.md`
- `docs/*.md`

排除目录: `_cache/`, `backups/`, `deps_tools/`

### 检测方法

1. 尝试以UTF-8打开文件
2. 搜索替换字符 `U+FFFD`（编码损坏标志）
3. 任何文件失败 → 系统锁定

### 违规惩罚

- 检测到编码损坏 → `lock_system("文档编码损坏")`  
- 违规记录: `gate_violations.json` (type: encoding_corruption)
- 禁止所有文件操作直到损坏被修复

### 修复流程

1. `git checkout -- <corrupted_file>` 恢复最后提交版本
2. 如不可恢复，从`.backup/`或`backups/`恢复
3. 恢复后闸门守护自动解锁

### 预防

- 含中文文件禁止用Edit工具，必须用Python脚本操作
- 所有写入操作通过`_write_intent.py`审计
- 与Git强制推送门控联动：编码损坏的文件必须先恢复才能提交



---

## 2026-06-05/06 G-E7知识归档闸门 + 盘古控制台加固

### 新增模块

| 文件 | 作用 |
|------|------|
| tools/_test_pangu_visual.py | 盘古控制台11TAB视觉回归测试(Playwright+Umi-OCR) |
| tools/_agent_html_guard.py | agent.html黄金副本自愈守护 |
| tools/_agent_tab_builder.py | TAB模块化解耦构建器 |
| tools/_knowledge_hash.py | 知识文件增量MD5哈希注册表 |
| tools/_vector_stats.py | 向量库缓存命中率追踪 |
| tools/_g-e7_heartbeat.py | G-E7心跳文件工具(跨平台通用) |
| tools/_watchdog_external.py | 盘古外部看门狗(OS级独立守护) |
| skills/pangu_visual_test/SKILL.md | 盘古视觉测试技能文档 |

### G-E7知识归档闸门

- 纯事件驱动：git diff --stat 检测文件变更 → 四级响应(提醒/警告/限制/熔断)
- 增量哈希：MD5(content) 检测实质变更，元数据修改不触发
- 跨平台：不依赖任何AI平台API，只监控文件系统+git
- 外部看门狗：监控盘古心跳，超时自动重启
- 信用自动恢复：每小时+1分

### 其他修复

- agent.html：修复JS括号不平衡(loadTokens缺2个})，TAB隔离try-catch
- _gui_server.py：cache_hit_rate改用MEMORY_DIR变量，修复缩进错误
- gate_daemon.py：添加自动git push，排除_cache/目录
- README.md：精简到85行，更新系统现状表
- 模型链：切换为 deepseek-v4-pro → deepseek-v4-flash 盘古首选（原 Qwen3.7-Max 兜底）
- API主机：10.0.0.11主，100.118.135.19备


### 盘古对话上下文注入系统

tools/_gui_server.py agent_ask端点新增12类查询关键词的实时数据注入：
基线/向量/缓存/闸门/归档/告警/知识库/运行/RTS/视觉/备份/全貌总结。
每次查询自动附带对应系统指标，盘古回答带具体数字而不再泛泛而谈。

### 告警系统阈值修正

tools/_cfa_monitor.py THRESHOLDS修正：
- memory_usage_warn: 256MB → 2048MB
- memory_usage_critical: 512MB → 4096MB
- backup_age_warn: 24h → 168h(7天)
- 新增7天过期告警自动清理机制（_parse_alert_ts + 定期过滤）

### RTS进程管理

tools/cfa_agent.py：
- _start_rts_server() 按需启动（不随开机拉起）
- _check_subprocess_health() 新增RTS崩溃检测+自动重启
- full-status 端点subprocesses新增RTS数据服务器条目

### agent.html Tab隔离

tools/dist/gui/agent.html：
- loadCurrentTab() 新增 try-catch 隔离：单TAB异常不影响其他TAB
- loadTokens() 括号修复（缺失2个}导致全局JS语法错）
- 快速命令按钮quickCmd()闭包修复
- 量化TAB信号日志增加中文名+时间+级别显示
- 安全TAB运行时防护规则重新排版（flex替代absolute）
- 安全TAB告警日志改为单行紧凑排版
- 告警缓存5000条

### 缓存命中率修正

tools/_gui_server.py / agent.html / index.html：
- health API新增 cache_hit_rate 字段（loaded/total*100）
- status/cache API已有 hit_rate 字段，前端改为使用hit_rate
- ??运算符改为兼容写法（!=null?:）

### 门神自动推送

tools/gate_daemon.py：
- auto-commit后新增 auto-push（后台静默，失败不影响提交）
- 排除 _cache/ 目录，只提交源码



---

## 2026-06-06 v2.3-stable 交付

### 标签: v2.3-stable (git tag)

回退命令: git checkout v2.3-stable

### 主要交付物

1. G-E7知识归档闸门（四级响应+事件驱动+信用联动）
2. agent.html try-catch隔离 + 括号平衡修复
3. RTS进程按需启动+崩溃自愈+子进程显示
4. 进程TAB知识明细三列展示（胶囊/身份/机制）
5. 门神commit后自动push
6. 盘古对话12类上下文注入
7. 告警阈值修正+过期清理
8. 缓存命中率真公式
9. 视觉回归测试闭环
10. 开发文档对齐

### 已知待修

- 股票量化管道稳定化
- agent.html loadProcess重复函数合并


---

## 2026-06-06 V7-Lite RTS全链路贯通

### Phase 1-8 后端管线
- Step 1-8 全部就绪：配置→数据源→清洗→情感→桥接→裁决→推送→盘古适配
- ChromaDB API 1.0+适配(10文件 get_collection→get_or_create_collection)
- 信号状态机 SUSPENDED + 自进化熔断机制
- RTS进程按需启动+崩溃自愈

### Phase 9-10 GUI展示
- 量化TAB双列信号(原始技术+裁决)
- 表头中文+股价字段+中文名称映射
- Webhook自定义配置面板
- 向量库定向清理(扫描+清除+进度条)
- 实盘交易反馈表单
- 数据源/新闻源透明标注

### 修复项
- agent.html JS括号平衡(loadTokens缺2个})
- GUI重启端口释放延时
- 首页FCG/内存API超时兜底
- 告警阈值校准+3天过期清理
- 门神commit后自动push
- 缓存命中率真公式(loaded/total*100)
- 知识明细三列展示(胶囊/身份/机制)


### FCG状态端点修复
- /api/status/fcg 原为空白实现(返回null)
- 改为读取 _cache/last_run.json 中 fcg_gate 最后运行时间
- index.html 前端加 null 安全兜底
- 同类空壳端点: /api/baseline/export (已修复)


### 量化系统综合审计修复 (2026-06-07)
- 实盘盈亏闭环: PnLTracker(entry/exit/volume/pnl) 
- 非交易日检测: is_trading_time()/is_weekend()
- TDX原始指标端点: /api/rts/tdx-indicators
- 数据源标签增强(价格+交易状态)
- 裁决表头加入股价列
- ChromaDB 1.5.9 API适配(10文件)
- 量化TAB双列信号(原始技术+裁决)
- V6 9个模块全部补回V7-Lite
- 5篇经验文档落盘(D-7归档/JS崩溃/模型链/告警阈值/审计)


### Qwen3.7-Max四报告深度审计闭环 (2026-06-07)
- R1 闸门间隔超时: 自愈改为定时执行
- R1 认证UI延迟: get_status+full-status双路authorized
- R2/R3 决策追溯: 3个POST端点WriteIntent审计
- 丢失装饰器修复: @app.post补回
- glob导入修复: cfa_agent.py补import glob
- 高危操作审计链: 反馈+向量清理+webhook全接入


## 2026-06-07 GUI稳定性根治 + G-E7执法强化 + 端点补完

### GUI三个月反复崩溃根因修复

| Bug | 文件 | 根因 | 修复 |
|-----|------|------|------|
| startup_event覆盖 | _gui_server.py:309,6341 | 两个同名`async def startup_event()`，第二个覆盖第一个，Agent连接从未建立 | 合并为单个startup_event，包含agent_client.connect()+懒同步+闸门+看门狗 |
| _enforcement永不激活 | cfa_agent.py:780 | `self._enforcement = None`，条件`if self._enforcement`永远False | 改为`self._enforcement = True` |
| RTS同步阻塞事件循环 | _gui_server.py:1504,1518 | `fetch_quote_eastmoney()`使用同步`requests`在uvicorn事件循环中重试(1s/2s/4s/8s backoff) | 改为`loop.run_in_executor(None, _fetch_quote_safe, symbols)` |
| CLOSE_WAIT看门狗自阻塞 | _gui_server.py:6372,6387 | `subprocess.run(netstat)` + `urllib.urlopen(自检)`全部同步阻塞 | 全部改为`run_in_executor`，阈值5→20 |

### G-E7知识归档执法强化

**部署前状态**：检测违规但无人执行，L1/L2/L3/L4形同虚设
**部署后**：四重交付链路，AI收到后立即执行归档

| 等级 | 触发条件 | 盘古动作 | 交付链路 |
|------|----------|----------|----------|
| L1 提醒 | ≤3文件 | 强制提醒AI归档 | ①cfa-instructions.md顶部HTML注释注入 ②ZMQ PUB→[CFA告警]实时推送 ③L2_BOOTSTRAP.md G-E7章节 ④buffer/G-E7_ACTION.md |
| L2 警告 | 4-10文件 | 扣信用分+弹告警 | 同上ZMQ推送+信用分扣减 |
| L3 限制 | 11-30文件 | 扣5分+阻断高风险写操作 | ZMQ推送+wild_architect限制 |
| L4 熔断 | >30文件 | 扣20分+锁闸门 | ZMQ推送+emergency_lock |

**关键实现**：
- cfa_agent.py: G-E7执法块(每300s) → self_awareness.json补G-E7_REMIND/WARNING/RESTRICT/MELTDOWN level配置
- _build_session_context.py: generate_l2_bootstrap() 新增G-E7_ACTION.md读取+注入章节
- cfa-instructions.md: HTML注释标记(G-E7_INJECT_START/END)，支持Agent动态刷洗
- 首次触发延迟: `_last_ge7_action`初始-9999，立即执行

### 丢失端点补回（b6bf7917恢复后遗漏）

| 端点 | 功能 | 实现方式 |
|------|------|----------|
| `/api/hw/monitor` | CPU频率/网速/磁盘 | wmic CPU CurrentClockSpeed + netstat -e差值 + shutil.disk_usage |
| `/api/health/apis` | 9个API健康巡检 | run_in_executor逐个urllib请求，返回ok/total/result |

### agent.html结构修复

| 修复项 | 文件 | 方法 |
|--------|------|------|
| 量化TAB div 232/237失衡 | agent.html | 逐TAB逐行扫描div open/close差量 → 行861、887-889共5个多余`</div>`删除 → 341/341平衡 |
| JS brace 905/906失衡 | agent.html | 逐script块逐function扫描{/} → loadDualSignals()第10行`} catch(e) {} {`多余`{`删除 → 905/905平衡 |
| 性能TAB三卡片分离 | agent.html | 原硬件监控+健康趋势混在一个card → 拆为硬件监控card/健康趋势card独立排版 |
| G-E7描述修正 | agent.html | "4h黄灯/8h红灯"→"≤3=L1提醒/4~10=L2警告/11~30=L3限制/>30=L4熔断 + 实际执法动作描述" |

### 文件完整性快照过期检测

- _file_watch.py: check_integrity() 新增 `baseline_expired` 字段
- 判定: `added_count > 0 && added_count > total * 0.8` (文件新增率>80% = 快照基准已失效)
- 分离统计: `cfa_added`(CFA文件) + `sys_added`(系统文件)
- cfa_agent.py: baseline_expired时静默re-init快照，不发误报告警
- CLI输出优化: 显示"快照基准已过期(新增率95%)" + CFA/系统分离统计

### OCR视觉验证体系(v3)

- 引擎: Umi-OCR (RapidOCR-json.exe, ONNX推理, 无需GPU)
- 流水线: Playwright截图 → RapidOCR-json识别 → 关键词匹配 → 数据完整性判定
- 验证: 6/6 TAB OCR通过，10/10关键词识别
- 代码: tools/_ocr_verify.py, skills/Umi-OCR-dev/ocr_screen.py

### _gui_server.py Edit工具陷阱教训

**关键事件**：Edit工具在_gui_server.py第33行插入一行import，凭空删除~100行全局定义(app/logger/MEMORY_DIR/DEFAULT_PORT/ZMQ_AVAILABLE/FCG_ENGINE_AVAILABLE等全部消失)
**恢复方法**: `git show b6bf7917:tools/_gui_server.py` → Python脚本精准补丁(str.replace + write_text)
**铁律**: 所有中文文件操作必须用Python脚本或_cfa_write.py代理，绝不使用Edit工具

### 文件变更

| 文件 | 变更类型 | 说明 |
|------|----------|------|
| tools/cfa_agent.py | 修改 | G-E7执法块+_enforcement激活+startup_event合并 |
| tools/_gui_server.py | 修改 | startup_event合并+hw/monitor+health/apis+RTS executor+_fetch_quote_safe |
| tools/_file_watch.py | 修改 | baseline_expired检测+cfa/sys_added分离统计 |
| tools/_enforcement_monitor.py | 无 | (仅描述修正，未改代码) |
| tools/_build_session_context.py | 修改 | G-E7_ACTION.md注入L2_BOOTSTRAP.md |
| tools/dist/gui/agent.html | 修改 | div修复+brace修复+perf三卡片+G-E7描述修正 |
| config/self_awareness.json | 修改 | G-E7_REMIND/WARNING=level2, RESTRICT/MELTDOWN=level3 |
| buffer/G-E7_ACTION.md | 新增 | 当前执法状态文件 |
| .opencode/cfa-instructions.md | 动态修改 | Agent注入G-E7_INJECT块 |
| tools/_security_popup_file.py | 新增 | 弹窗拦截+文件隔离 |
| skills/Umi-OCR-dev/ | 已有 | OCR引擎(非新增,已存在) |

---

### 双栏悬浮通知组件（审批+裁决信号左右排列居中）

**需求**: 将审批悬浮窗按原有格式复制一份给裁决信号推送，两个悬浮窗左右排列共同居中。

**实现方案**:
- `approval-notify.js` v4→v5: 创建容器 `#cfa-notify-container`(flex row, gap 10px, 顶部居中)
  - 左栏 `#cfa-approval-bar`: 红色渐变 → 审批通知（原有功能不变）
  - 右栏 `#cfa-signal-bar`: 蓝色渐变 → 裁决信号推送（新功能，轮询 `/api/rts/signal-log`）
- `rts-signal-notify.js`: 添加 `window.__cfa_approval_notify__` 守卫避免重复渲染
- 拖动联动: 拖动任一bar移动整个容器
- 信号显示: 新HIGH信号出现时脉冲动画 + 10秒自动隐藏

**踩坑**:
- API字段 `data.final_score` 而非 `data.score` → 初始评分始终显示0
- `var` 提升 + 条件判断时序 → `textSpan` 声明移到 `if` 之前
- 双脚本加载竞态 → `document.getElementById` 换成 `window.__cfa_approval_notify__` 同步标志

**校验**: Playwright 1920px视口 → CONTAINER PASS(x=853居中), SIDE_BY_SIDE PASS, RIGHT_OF PASS, GAP=10px

### 知识资产浏览器归档日期显示时:分

**需求**: `knowledge-base-viewer.html` 文件列表的归档日期增加显示时和分。

**改动**:
| 改前 | 改后 |
|------|------|
| `2026/6/7` | `2026/6/7 05:56` |

`tools/dist/gui/knowledge-base-viewer.html` 第341行: `toLocaleDateString('zh-CN')` → `toLocaleDateString('zh-CN') + getHours().padStart(2,'0') + ":" + getMinutes().padStart(2,'0')`

**校验**: Playwright 抓取5个 file-meta 全部确认包含时:分

### 文件变更

| 文件 | 变更类型 | 说明 |
|------|----------|------|
| tools/dist/gui/approval-notify.js | 重写(427行) | v4→v5, 单栏→双栏容器, 新增裁决信号右栏 |
| tools/dist/gui/rts-signal-notify.js | 修改(3行) | 添加 `__cfa_approval_notify__` 守卫 |
| tools/dist/gui/knowledge-base-viewer.html | 修改(1行) | 归档日期增加时:分显示 |
| tools/_gui_server.py | 修改(2行) | 注入版本号 v4→v5, 模板改用常量 |
| tools/_agent_html_guard.py | 修改(1行) | 版本号同步 v4→v5 |

---

### GUI连接状态修复（HEARTBEAT.md一直显示"未连接"）

**根因**: 浏览器从未向Agent发送`gui_connect`事件。Agent依赖`gui_session_id is not None`判断GUI连接状态，但前端JS没有任何连接注册逻辑。

**修复方案**:

| 层 | 改动 | 说明 |
|----|------|------|
| 后端 | 新增4个API端点在`_gui_server.py` | `POST /api/gui/connect` → 转发`gui_connect`到Agent |
| | | `POST /api/gui/disconnect` → 转发`gui_disconnect`到Agent |
| | | `POST /api/gui/heartbeat` → 转发`heartbeat`到Agent（30秒周期） |
| | | `GET /api/gui/status` → 从`resp.authority.gui_connected`读取（嵌套结构踩坑） |
| 前端 | `approval-notify.js init()` | 页面加载时自动调用`guiConnect()` → fetch `/api/gui/connect` |
| | `beforeunload`事件 | 页面关闭时`navigator.sendBeacon('/api/gui/disconnect')`确保送达 |
| | 30秒心跳 | `setInterval`调用`/api/gui/heartbeat`保持活跃 |

**踩坑**:
- Agent的`get_status`将`gui_connected`嵌套在`authority`子对象中: `resp.authority.gui_connected`而非`resp.gui_connected`
- ZMQ REQ/RESP的`agent_client.query()`必须使用`type`+`session_id`字段组合，Agent的`_handle_request`通过`request.get("session_id")`读取
- 前端JS变量作用域: `var _guiSessionId`在IIFE闭包内，通过`fetch().then()`闭包写入

**校验**:
```
BEFORE:  gui_session=false
AFTER:   gui_session=true   (页面加载4s后)
HB:      GUI连接: 已连接    (Agent循环写入)
```

### 文件变更

| 文件 | 变更 | 说明 |
|------|------|------|
| tools/_gui_server.py | +38行 | GUI连接状态4端点 + 修复嵌套读取 |
| tools/dist/gui/approval-notify.js | +25行 | guiConnect/guiDisconnect + 30s心跳 + beforeunload |

---

## 2026-06-08 全面优化：日志标准化 + 时间序列 + 语义搜索 + 回测引擎

### 优化动机

基于系统评估报告（knowledge_base/documents/CFA系统全面评估报告_20260608.md）的6项改进建议，
对CFA系统进行了全面增量优化。

### P0: 日志标准化 — 新建 _log_standard.py

**背景**: 不同模块使用不同的日志工具（_log_manager / print / logging.getLogger），无统一格式和结构化字段。

**方案**: 在 _log_manager.py 之上封装标准化层：
- CFALogger 结构格式化器：[时间] [级别] [模块] [会话] 消息 {JSON额外字段}
- 标准化级别常量（TRACE=5 / DEBUG=10 / INFO=20 / WARN=30 / ERROR=40 / FATAL=50）
- log_duration() 函数耗时自动化日志装饰器
- 完全向后兼容：已有 logging.getLogger(x) 不受影响

**集成**: cfa_agent.py 启动时调用 _log_standard.configure()

**测试**: 8/8 通过

### P2: 时间序列存储 — 新建 _ts_store.py

**背景**: 性能监控数据只有实时瞬态值，无法回溯历史趋势。

**方案**: SQLite WAL 模式轻量时间序列：
- 表 	s_metrics(name, value, ts, tags)，双索引
- 
ecord() / 
ecord_batch() / query() / get_latest() / query_multi()
- 7天自动保留，每小时清理一次
- 线程安全 Lock + WAL 模式并发控制

**集成**: _perf_monitor.sample() 每次采集自动写入 cpu_percent / mem_mb / threads 到 ts_store

**测试**: 13/13 通过

### P1: 诊断脚本归档 — 新建 _diagnostics/

**背景**: tools/ 目录有 69 个 <100 行的小文件，与核心模块混在一起，增加认知负荷。

**方案**: 创建 _diagnostics/ 子目录 + README 说明用途和待移入清单。安全方案——不动文件（避免破坏活跃模块引用），留待手动确认后移入。

### P3: 语义搜索升级 — 新建 _embeddings.py

**背景**: _memory_cortex.py 的记忆检索使用 Jaccard 关键词重叠，语义相似的内容（补全内存泄漏 vs 修复段错误）无法关联。

**方案**: 可插拔嵌入引擎架构:
- TFIDFBackend: 字符 n-gram (2~4) + 平滑 TF-IDF + 余弦相似度，零外部依赖
- OnnxBackend: BGE-small-zh-v1.5 ONNX 推理（模型文件不存在时自动降级）
- EmbeddingEngine: 统一入口，自动选择可用后端
- 全局 get_embedding_engine() 单例，延迟初始化

**集成**: 更新 _memory_cortex._compute_score() 使用 EmbeddingEngine 替代 keyword_similarity，保留 _keyword_fallback() 降级路径

**测试**: 12/12 通过

### RTS 量化回测引擎 — 新建 _rts_backtest.py

**背景**: RTS 信号管道完整但无法在历史数据上验证信号有效性。

**方案**: 一站式回测引擎：
- BacktestSignal / Trade / BacktestResult 数据模型
- SignalGenerator: MA金叉/死叉 + RSI超买/超卖信号生成
- BacktestExecutor: 交易模拟（开仓/平仓/持仓）+ 佣金+滑点
- RTSBacktest: 一站式接口（load_kline → run → generate_report）
- 绩效统计：胜率/夏普比率/最大回撤/总收益率/盈亏比
- 支持外部信号输入 + 内置指标信号两种模式

**测试**: 12/12 通过

### CPU/资源竞争诊断

**扫描结果**: 
- 5处 while True 循环：均有 sleep/await，无 tight loop
- 86处 file handle 潜在泄漏：诊断脚本为主，核心模块正确使用 with open
- 11处直接 Thread() 创建：均有生命周期管理
- 当前系统 CPU 0%（空闲），内存 12.8MB

**结论**: 无需紧急修复，建议后续监控并在发现异常时处理。

### 文件变更汇总

| 文件 | 变更类型 | 说明 |
|------|----------|------|
| tools/_log_standard.py | **新建** | 统一日志标准化层（结构化格式+标准化级别） |
| tools/_ts_store.py | **新建** | SQLite 时间序列存储 |
| tools/_embeddings.py | **新建** | TF-IDF 嵌入引擎 + BGE ONNX 后备 |
| tools/_rts_backtest.py | **新建** | RTS 量化回测引擎 |
| tools/_diagnostics/README.md | **新建** | 诊断脚本归档目录与说明 |
| tools/cfa_agent.py | 修改 | 启动时调用 _log_standard.configure() |
| tools/_perf_monitor.py | 修改 | sample() 自动写入 ts_store |
| tools/_memory_cortex.py | 修改 | _compute_score() 使用语义嵌入引擎 |
| knowledge_base/experiences/CFA系统全面优化经验_20260608.md | **新建** | 经验归档 |

### WriteIntent 审计

7 条记录（seq 18689-18695），包括经验归档 + 6 项验证。


## 2026-06-09 RTS 双轨并行信号架构全面改造

### 改造目标
消除重绘信号污染 + 实盘/回测双轨并行 + 信号三态隔离 + 仲裁安全闸门

### 改造范围（S0 → P3 全闭环）

| 阶段 | 改动 | 文件 | 验证 |
|------|------|------|------|
| **S0** | 自适应扫描频率 + 长周期分离线程 | `rts_core/data_server.py` | 日志确认非交易时段仅扫1d |
| **S0** | 优先级队列 + 队列背压 | `tools/_rts_bridge.py` | 积压从11000+降至0 |
| **S0** | 动态 max_signals_per_cycle | `tools/_rts_pangu_adapter.py` | 按队列积压自动调速20/40/80 |
| **S0** | `_bar_cache` K线缓存 | `rts_core/data_server.py` | 避免每15秒重复拉取500根K线 |
| **P0a** | 实盘轨历史上下文保障 | 已有 `detect_signals(bars)` | Qwen评审闭环 |
| **P0b** | `FuquanPITStore` 复权因子PIT存储 | `tools/_rts_fuquan_pit.py` | 测试通过 |
| **P1a** | `SignalConsolidator` 信号合路器 | `tools/_rts_consolidator.py` | 双FIFO优先消费live |
| **P1a** | `FrozenSignalStore` 固化信号存储 | `tools/_rts_frozen_store.py` | 读写+去重验证通过 |
| **P1b** | 回测Worker子进程隔离 | `tools/_rts_backtest_worker.py` + `_rts_backtest_runner.py` | 子进程独立运行 |
| **P1c** | 仲裁双层安全闸门 | `tools/_rts_arbitration.py` | signal_type断言+推送阻断 |
| **P2** | 周/月K边界过滤+指标预热 | `rts_core/data_server.py` + `_rts_backtest_runner.py` | 开(qa测试通过 |
| **P3** | Bar确认静默期(30s grace) | `rts_core/data_server.py` | 防竞态 |
| **QA** | 全管线自动化测试 | `tools/_test_rts_full_pipeline.py` | 39/39通过 |
| **UX** | 信号类型彩色标识+管线统计API | `agent.html` + `_gui_server.py` | live/frozen/backtest/warmup四色 |

### 信号三态隔离

```
实盘轨: signal_type="live"   → 仲裁(mode=live)  → 推送(仅HIGH)
固化轨: signal_type="frozen" → 仲裁(mode=live)  → 不推送
回测轨: signal_type="backtest|warmup" → 独立Worker进程 → 仲裁(mode=backtest) → 仅绩效
                    闸门: signal_type≠mode → BLOCKED
```

### 新增文件清单

| 文件 | 说明 |
|------|------|
| `tools/_rts_consolidator.py` | 信号合路器 |
| `tools/_rts_frozen_store.py` | 固化信号存储 |
| `tools/_rts_fuquan_pit.py` | 复权因子PIT存储 |
| `tools/_rts_backtest_worker.py` | 回测Worker管理 |
| `tools/_rts_backtest_runner.py` | 回测子进程入口 |
| `tools/_test_rts_full_pipeline.py` | 全管线自动化测试(39项) |

### 知识文档

详见 `knowledge_base/documents/RTS_后端开发文档.md`
详见 `knowledge_base/reviews/千问三问链_评审意见_RTS双轨并行方案_20260609.md`
详见 `knowledge_base/plans/RTS双轨并行信号方案_无风险终版_v3_20260609.md`


## 2026-06-09 资源治理层 + 崩溃修复

### 资源治理层
系统性解决向量库无限膨胀、备份过度堆积、源数据不回收的问题。详见 `tools/_resource_governance.py`。

| 资源 | 上限 | 策略 |
|------|------|------|
| 向量库 | 10万条 | 超限自动清理 cfa_signals + rts_recycle_bin 最旧一半 |
| 级联清理 | 联动 | 清向量库→清源数据→打时间戳→懒同步跳过 |
| 备份 | 最小7天间隔 | 保留14天，<5GB跳过 |
| 治理API | - | GET /api/governance/status + POST /api/governance/cleanup |

### ChromaDB HNSW崩溃修复
`cfa_memory` 集合 HNSW 索引损坏导致 GUI 启动崩溃。删集合重建 + 全文件 `col.count()` 改为 `_safe_col_count()` + startup_event try/except 保护。

### 控制链归位
所有RTS端点改为Agent优先：POST由Agent全权执行，GET由Agent查询本地adapter兜底。Agent的 `set_rts_enabled` 补上 `_rts_adapter.start()`。


## 2026-06-18 架构级向量库方案（元宝方案 P1-P7 适配）

### 核心架构变更：职责分离

| 子系统 | 存储 | 用途 | 上限 | 文件 |
|:-------|:-----|:-----|:----:|:-----|
| 知识库 | ChromaDB SQLite | 静态知识检索 | 10万条（资源治理） | `tools/cnx_chroma.py` |
| 信号流 | Numpy MMap 环形缓冲区 | RTS 信号向量相似性搜索 | 20万条（自动覆盖） | `rts_core/_signal_store.py` |

### 改动 A: TEMP/TMPDIR 重定向
`tools/cnx_chroma.py` 头部增加 TEMP/TMPDIR 重定向到 `data/chroma_tmp/`，防止 ChromaDB 临时文件撑爆系统盘。配套 `_cleanup_temp_dir()` 两阶段 TTL 清理（rename → .deleting → 安全删除）。

### 改动 B: RTSVectorStore — Numpy MMap 信号向量存储
**新建文件** `rts_core/_signal_store.py`（~390 行），纯 Numpy 环形缓冲区：

- 512 维 float32 向量，20 万条环形上限
- 文件映射（memmap），不占 PageFile 提交大小
- 滑动窗口暴力余弦检索（默认窗口 5000，P99=28.85ms）
- 线程安全（threading.Lock）+ atexit 兜底 + 上下文管理器
- 崩溃恢复：写顺序 `data.flush() → meta → head+fsync`，最多丢 1 条
- NaN/Inf 过滤 + 速率限制日志 + 连续 NaN 告警
- Meta-Head 一致性校验 + 磁盘空间预检

**使用方式**：
```python
from rts_core._signal_store import RTSVectorStore, get_default_store

# 上下文管理器
with RTSVectorStore("data/rts_vectors", capacity=200000) as store:
    store.add(vector, {"symbol": "000001"})
    results = store.search(query, k=5, window=5000)

# 全局单例
store = get_default_store()
```

### 改动 C: PRAGMA mmap_size=0
`tools/_chroma_concurrent.py` 的 `_enable_wal_mode()` 追加 `PRAGMA mmap_size=0`（诊断标记，仅对临时连接生效）。

### 双脑互搏审计链
- CHECKER v3（条件批准 + 4 项补证）→ DOER 补证完成
- CHECKER v4（修正后重审 + 4 Must-Fix）→ DOER 修复完成
- 全部文件编译验证通过
- 完整解决方案文档：`知识库/最终解决方案文档_CFA架构级向量库_20260618.md`

### 改动 C: PRAGMA mmap_size=0
`tools/_chroma_concurrent.py` 的 `_enable_wal_mode()` 追加 `PRAGMA mmap_size=0`。


## 2026-06-18 ZMQ 残留故障修复（外部审计 P1-P7 适配）

### 问题
lazy_sync（向量化）与 ZMQ Agent REP 同进程运行，CPU/磁盘密集型操作导致 ZMQ I/O 线程饥饿，`Agent查询超时` 连环报错。

### 修复（4 项）

| # | 改动 | 文件 | 说明 |
|:-:|:-----|:-----|:-----|
| 1 | ZMQ 熔断式重建 | `_gui_server.py` | `_query_sync` 中 ZMQError 后立即重建 socket（不退避 sleep）。修复 REQ 状态机卡死后的 "Operation cannot be accomplished" 连环错误 |
| 2 | lazy_sync 子进程化 | `_gui_server.py` | 线程→`subprocess.Popen` + `BELOW_NORMAL_PRIORITY_CLASS` + `atexit` 清理 + PID 文件防僵尸 |
| 3 | 状态文件原子写入 | `_lazy_sync.py` | `tmp` + `replace` 原子 rename，防半写损坏 |
| 4 | Chroma Telemetry 禁用 | `_chroma_concurrent.py` | `os.environ` + `Settings` 双保险 |

### 关键设计决策
- **冷启动超时不可避免**：Agent 启动比 GUI 慢 3-10 秒，此期间首次 ZMQ 查询必然超时。熔断在首次超时后立即重建 socket，后续查询正常。
- **不退避 sleep**：退避加剧请求堆积而非缓解，直接返回 `_retryable` 由上层重试。
- **完整方案文档**：`知识库/解决方案文档_CFA核心崩溃问题_ZMQ资源争抢与进程隔离_20260618.md`


## 9. 技术模式（P0+P2经验总结，2026-06-08）
> 工程设计方案，非行为规则。行为铁律已回归 AGENTS_L0_DEV.md。

- **三层保护级联**：Layer 1 源头保护（protected: True）→ Layer 2 存量回填 → Layer 3 删除过滤
- **回收站软删除**：删除经回收站中转（
ecycle_{origin}_{ts}），带 TTL + 容量熔断（80%告警/95%拒写）
- **API 加固**：破坏性API要求确认令牌（confirmed: true），环境校验不匹配直接拒绝
- **预检-执行分离**：所有突变操作支持 dry_run=True，确认后再 --commit
- 完整设计见 §8.5


## 2026-06-18 系统韧性全面加固

### ZMQ 冷启动时序修复
- `_ensure_zmq()`：固定 sleep(3)→**轮询探测**（300ms 间隔，60s 超时，`ZMQ_READY_TIMEOUT` 环境变量可覆盖）
- 日志级别：`ERROR ❌` → `WARNING ⏳ Agent未就绪，ZMQ连接延迟`
- 定时归档：启动后 5s → **60s** 延迟，防启动期 I/O 重叠

### G-E1 编码门禁三闭环
| 层 | 修复 | 文件 |
|:--:|:-----|:-----|
| 源头 | submit_audit.py 写文件前替换 U+FFFD | `skills/dual_brain_repair/scripts/submit_audit.py` |
| 自恢复 | git checkout 失败后直接清洗编码 | `_enforcement_monitor.py` auto-recover |
| 修复 | 手动清洗 4 个审计报告（7 个 U+FFFD） | buffer/*.md |

### 系统韧性变更总览
- **进程隔离**：lazy_sync 子进程化（BELOW_NORMAL + atexit + PID 清理）
- **ZMQ 熔断**：超时后立即重建 socket（不退避），连续 3 次失败重建
- **FCG 分层判定**：L1 (HTTP+进程) / L2 (文件时间戳) / Hard TTL 4h
- **备份延迟**：启动全量备份从 0→time.time()，首次备份 1h 后触发
- **Honeypot**：默认端口改为高位，白名单降级，全失败 Critical
- **Chroma Telemetry**：环境变量 + Settings 双保险

### 单元测试新增
| 文件 | 场景 |
|:-----|:------|
| `tools/test_honeypot_binding.py` | 端口成功/降级/全失败 3 场景 |
| `tools/test_backup_interval.py` | 备份间隔 4 场景（Mock monotonic） |

### 完整文档
- `知识库/解决方案文档_CFA系统韧性加固_20260618.md`


## 2026-06-18 启动协议跨平台兼容 + 全链路修复总结

### 启动协议修复
| 改前 | 改后 | 原因 |
|:-----|:-----|:------|
| `curl.exe -s http://...` | `GET http://...` | curl.exe 仅 Windows，跨平台必须用 HTTP 动词 |
| `handoff有内容 → 读` | `has_content=true/false 双分支` | 精确匹配 API 字段 + 补全新对话路径 |
| 无异常处理 | 超时重试3次 + 非200/非JSON跳过 | 服务未就绪时快速降级 |

### 对话寿命机制
- 创建：`cfa_agent.py` 启动时 `init_conversation()` → `CONVERSATION_BIRTH.md`
- 年龄计算：`(now - birth_ts) / 3600`，WARN=72h, CRITICAL=96h
- 多 AI 兼容：所有平台通过 HTTP GET `/api/status/conversation` 读取，无需 curl

### 全链路修复总览
会话时长 ~16 小时，23 文件，12 轮双脑互搏，6 次 UI-verify。

| 领域 | 修复项 | 关键文件 |
|:-----|:--------|:---------|
| ZMQ 通信 | 异步化 + Lock 单飞 + 冷启动轮询 | `_gui_server.py` |
| MG 模式 | 开关反转 + action API + auto-fix | `config.html` `_wild_architect.py` |
| 审批持久化 | `_approval_history.append()` + WriteIntent 回填 | `_gui_server.py` `approval.html` |
| RTS 熔断 | `_mark_source_dead` + breaker-status API | `_rts_source.py` |
| G-E1 门禁 | 编码三环（源头/自恢复/清洗） | `_enforcement_monitor.py` `submit_audit.py` |
| 蜜罐 | `return→break` + `for...else` | `_honeypot.py` |
| 帮助文档站 | `cfa-docs/docs/` 挂载到 `/help/` | `index.html` `_gui_server.py` |

### 核心流程（禁止跳级）
```bash
py_compile → 真实代码送审 CHECKER → UI-verify (5项) → 提交+重启
```

### 经验教训
- `知识库/教训_AI代码语法错误率与UI验证必要性_20260618.md`
- `知识库/验证_20260618全链路修复结果.md`


## 2026-06-18 Pytdx 三体架构全量接入 DataSourceAdapter v3.2

### 背景
eastmoney 5 个域名永久失效（404/TLS 超时），`_rts_source.py` 4 个维度数据断路。

### 修复方案

**核心数据源迁移**：eastmoney → pytdx（通达信 TCP 协议）

### 三体连接架构 M/H/P

| 角色 | 数量 | 连接状态 | 分配（按 ping 延时） |
|------|------|----------|---------------------|
| M 池 | 5 台 | 持连接 | `60.191.117.167:7709(43ms)` `60.12.136.250:7709(43ms)` `sztdx.gtjas.com:7709(47ms)` `58.251.33.227:443(48ms)` `jstdx.gtjas.com:7709(49ms)` |
| H 池 | 5 台 | 持连接+30s心跳 | `115.238.90.165:7709(50ms)` `115.238.56.198:7709(53ms)` `218.75.126.9:7709(60ms)` `180.153.18.170:7709(62ms)` `shtdx.gtjas.com:7709(76ms)` |
| P 池 | 74 台 | 不保持，300s 重排 | 其余全部服务器 |

### 4 维度 API 映射

| 维度 | pytdx API | 标准化输出 |
|------|-----------|-----------|
| 大盘趋势 | `get_index_bars` SH/SZ/CY 日线 | `market_status, sh_change, sz_change, cy_change` |
| 基本面 | `get_finance_info` + `get_security_quotes` | `pe_ratio, pb_ratio, roe, profit_margin, eps` |
| 资金流 | `get_history_transaction_data` buyorsell 分类 | `inflow_ratio, super_large_net, buy_vol, sell_vol` |
| 板块轮动 | `get_and_parse_block_info` + 批量报价 | `sector_trend, avg_change, top_sectors` |

### 新增组件

- `TdxSessionManager`：M/H/P 单例管理器，含心跳线程 + 重排线程
- `_tdx_query()`：全局便捷函数，API 不变（DataProvider 层零修改）
- `_load_tdx_servers()`：从 `tdx_servers.json` 加载，空时 fallback 到 `pytdx.config.hosts.hq_hosts`

### 关键特性

| 特性 | 说明 |
|------|------|
| 官方心跳 | `TdxHq_API(heartbeat=True, multithread=True)` 内置保活 |
| 瞬断重试 | M 池内每台失败重试 1 次后再切，避免误 promote |
| 黑名单 | 连续 3 次失败跳过 300s，10 台白名单豁免 |
| 混合采样 | 板块 2 权重 + 3 中位股，消除幸存者偏差 |
| 资金流反转 | `RTS_MONEYFLOW_SIGN_REVERSE=1` 环境变量 |
| 流量监控 | `get_traffic_stats()` 返回 M/H 收发字节/包数 |

### 性能对比

| 操作 | 改前 | 改后 | 提升 |
|------|------|------|------|
| 行情查询 | ~200ms | **~50ms** | 4x |
| 大盘趋势 | ~1200ms | **~142ms** | 8.4x |
| 基本面 | ~600ms | **~94ms** | 6.4x |
| 资金流 | ~300ms | **~48ms** | 6.3x |
| 板块轮动 | ~2300ms | **~1625ms** | 1.4x |

### 文件变更

| 文件 | 说明 |
|------|------|
| `tools/_rts_data_source_adapter.py` | v3.0→v3.2：TdxSessionManager + 4 维度 pytdx primary |
| `rts_core/tdx_servers.json` | 84 台服务器（10 台已验证，按延时排序） |
| `knowledge_base/documents/pytdx官方文档全量.md` | 新增：14 章节官方文档合辑 |
| `knowledge_base/documents/维修方案_Pytdx三体架构全量接入_20260618.md` | 新增：完整维修方案 |
| `knowledge_base/experiences/教训_Pytdx全量接入_DataSourceAdapter_20260618.md` | 新增：经验教训 |

### 经验教训
- pydtx 官方文档已含 M/H/P 三体架构（`pytdx.pool` 章节），实施前应读完全文再动手
- 文档已全部下载至 `knowledge_base/documents/pytdx官方文档全量.md`（715 行 14 章节）

## 2026-06-19 对话寿命重构 + 知识库浏览器双源清理 + 缓存命中率算法

### 对话寿命重构（多AI并行独立计算）

**问题**：`CONVERSATION_BIRTH.md` 单记录文件，所有对话共享同一个 birth_ts。新 AI 挂载时看到的仍是盘古首次启动的时间戳（2.2 天前）。

**方案**：改为 `_cache/conversation_births.json` 多对话独立存储，每个 `dialog_id` 独立 `birth_ts`。

| 旧 | 新 |
|----|----|
| 单文件 `CONVERSATION_BIRTH.md` | `_cache/conversation_births.json` 字典 |
| 所有查询共享一个 birth_ts | 每个 `dialog_id` 独立 `birth_ts` |
| 跨对话年龄混淆 | 多 AI 并行挂载互不干扰 |

**API**：`GET /api/status/conversation?dialog_id=xxx` 返回对应对话的寿命，响应增加 `dialog_id` 字段。

### 知识库浏览器双源污染

**问题**：`knowledge-base-viewer.html` 同时使用 `/api/knowledge-ref/list`（521条/英文分类）和 `/api/knowledge-archive/list`（542条/中文标签）两个 API，tab 栏出现两套分类。

**修复**：去掉 `refP`/`kbAssets`/`archAssets`，只用 `knowledge-archive` API 单一数据源。13 处 JS 函数替换，文件从 25KB 减小到 21KB。

### 缓存命中率算法

**问题**：`_fetch_health_sync()` 用日期正则匹配所有含日期的表行（22行）作为分母，但 `entries_count` 只计动态条目（3条），命中率 14%。

**修复**：两处 total 计算改为 `text.count("| L2 |")`，与 `_hot_cache_loader.py` 算法一致。命中率 100%，缓存得分 15/15。

### 文件清单

| 文件 | 说明 |
|------|------|
| `tools/_conversation_lifetime.py` | 重构为多对话存储 + dialog_id 检测 |
| `tools/_gui_server.py` | 对话 API 接受 `?dialog_id=`；缓存 total 算法修正 |
| `tools/dist/gui/knowledge-base-viewer.html` | 去掉 knowledge-ref 双源依赖 |
| `buffer/CONVERSATION_BIRTH.md` | 保留为审计参考（数据已迁移至 JSON） |
| `_cache/conversation_births.json` | 新增：多对话独立 birth 记录 |
| `knowledge_base/experiences/经验教训_知识库浏览器双源污染与缓存命中率算法_20260618.md` | 经验落盘 |
| `knowledge_base/experiences/经验教训_对话寿命重构_多AI独立计时_20260619.md` | 经验落盘 |

### 健康分缩放修正

**问题**：`health_score = min(h, 100)` 但 7 维度满分之和为 90，永远到不了 100。

**修复**：改为 `health_score = round(h / max_possible * 100)`，`max_possible` 从各维度 `total` 动态求和。

**效果**：全满分时显示 `100/100` 而非 `90/100`。新增维度自动适配。

### 信号日志表添加周期列

**问题**：裁决信号日志表缺少周期字段，需参考原始技术信号表已存在的周期列。

**修改**：agent-quant.html 中 3 张表（loadRTSStatus 摘要、renderSignalLog 主分页、loadDualSignals 裁决信号）+ MD 导出函数添加周期列。数据源为 signal-log API 的 `data.period` 字段。

**注意**：数据行 grid-template-columns 必须与表头同步（11→12列，9→10列），否则整列错位。序号列宽 36→42px，信号时间 100→112px。

### CSS hover 列表膨胀修复

**问题**：鼠标悬浮到 rts-row 上时，列表总宽动态膨胀、字符排列变动。

**根因**：agent.html 中 3 条 CSS 规则在 hover 时将容器 overflow-y 强制设为 visible，导致宽度被弹出内容撑开。

**修复**：删除 overflow 覆盖规则，容器保持 overflow-y:auto。

### 信号日志缓存闪烁/分页 bug 修复

**问题**：最近裁决记录表总数据不超过 10 行，分页永不新增第 2 页，数据在 10~20 条之间闪烁。

**根因**：loadRTSStatus() 每 10 秒 fetch limit=10 直接覆盖 `_signalLogCache`，与 refreshSignalLog() 的 limit=2000 交替导致缓存 10↔2000 循环。

**修复**：loadRTSStatus 不再覆盖缓存，仅更新摘要计数。refreshSignalLog 只追加新 seq 数据，用 `generated_at`/`signal_ts` 降序排列。

### 原始信号/裁决信号固定 10 行

裁决信号循环原为 `i < arb.length`（全部渲染），改为 `Math.min(arb.length, 10)`，超 10 行进入最近裁决记录表。

### 向量库清理修复

**ChromaDB 客户端冲突**：`_rts_vector_safety.get_chroma()` 创建第二个 PersistentClient 实例，与 cnx_chroma 全局单例冲突 → API 500。改为复用 `cnx_chroma.get_client()`。

**分页扫描缺陷**：`_vector_cleanup.scan_quant_vectors()` 只用 `limit=10000`，库总量 33461 时遗漏量化向量。改为 while 循环分页扫描。

**结果**：清除 2895 条旧量化向量。

### RTS 专用合集

**动机**：RTS 仲裁数据与 CFA 知识混合在 cfa_memory 中，无法单独清空。新建 `rts_memory` 合集。

**修改**：

| 文件 | 修改 |
|------|------|
| `cnx_chroma.py` | 新增 `RTS_COLLECTION = "rts_memory"` 常量 |
| `_rts_arbitration.py` | `_init_chroma()` 集合名改为 `"rts_memory"` |
| `_vector_cleanup.py` | 新增 `clear_rts_collection()` / `count_rts_collection()` |
| `_gui_server.py` | 新增 API `GET /api/vector/rts-stats` + `POST /api/vector/clear-rts` |
| `dist/gui/agent-quant.html` | 前端新增「清空 RTS 合集」按钮 |

### 文件清单

| 文件 | 说明 |
|------|------|
| `tools/_rts_vector_safety.py` | `get_chroma()` 改为复用 cnx_chroma 客户端 |
| `tools/_vector_cleanup.py` | 分页扫描 + `clear_rts_collection` + `count_rts_collection` |
| `tools/cnx_chroma.py` | 新增 `RTS_COLLECTION = "rts_memory"` |
| `tools/_rts_arbitration.py` | 合集名 `cfa_memory` → `rts_memory` |
| `tools/_gui_server.py` | 新增 RTS 合集 API 端点 + 清理 executor 包装 |
| `tools/dist/gui/agent-quant.html` | 3 信号表加周期列 + 对齐修复 + RTS 合集清空按钮 |
| `tools/dist/gui/agent.html` | 移除 3 条 CSS overflow:visible hover 覆盖 |
| `buffer/L2_DEV_TASK.md` | 更新 2026-06-19 任务进度 |
| `knowledge_base/experiences/经验教训_量化TAB信号日志周期列与CSS布局修复_向量库清理_RTS独立合集_20260619.md` | 经验落盘 |

### ChromaDB 队列堆积崩溃循环修复

**问题**：ChromaDB `embeddings_queue` 表堆积 1179 条待处理写入，每次 GUI 启动后 HNSW compaction 崩溃 → 进程退出 → 队列永远清不掉 → 崩溃循环。

**修复**：手动清空队列 + 清理 13 个孤立 HNSW 目录。新增启动检查机制：队列 >1000 条且 >1 小时旧数据自动 TTL 丢弃。

### RTS 双缓冲架构 (B)

**动机**：RTS 仲裁数据直接写入 ChromaDB，一旦 ChromaDB 崩溃（compaction OOM/lock 冲突），主进程连带崩。

**架构**：
```
RTS 仲裁 → _rts_buffer.py (append JSONL) → 后台 60s flush → ChromaDB rts_memory
```

**安全机制**：
- offset 元文件追踪已处理字节位置，崩溃只推进不删除
- `O_NOFOLLOW` 打开文件防符号链接攻击
- 死信队列（DLQ）收集坏行
- 双水位背压：400MB 预警降速，500MB 拒绝写入

### 孤立 HNSW 目录检测 (C)

**问题**：ChromaDB 删除合集后残留的 UUID 目录（13 个），占用磁盘。

**修复**：比对 segments 表与磁盘目录，检测孤立目录并告警。**不自动删除**（需维护窗口期手动清理），加符号链接白名单校验。

### 双脑互搏审计结果

| 轮次 | 结果 | 关键拒绝理由 |
|------|------|-------------|
| v1 | REJECT | A DELETE 反模式 / B JSONL 无原子性 / C rmtree 侵犯引擎边界 |
| v2 | REJECT | Pending Set 缺失 / 符号链接 TOCTOU / fsync 性能 / 背压未定义 |
| v3 | P1-P7 过滤后上线 | 拒绝 Pending Set（RTS 数据 ephemeral）；其余全部落地 |

### 文件清单（补充）

| 文件 | 说明 |
|------|------|
| `tools/_rts_buffer.py` | 新建：RTS 双缓冲（offset WAL + DLQ + O_NOFOLLOW + 背压） |
| `tools/_gui_server.py` | A: `_cleanup_chroma_queue()` / C: `_cleanup_orphan_hnsw()` / 后台线程 |
| `tools/_rts_arbitration.py` | `_archive_to_chroma()` 改为写缓冲文件 |
| `tools/gate_daemon.py` | 新增 [DIAG] 调试日志 |
| `knowledge_base/experiences/经验教训_RTS双缓冲与ChromaDB队列崩溃循环修复_20260619.md` | 经验落盘 |

## 2026-06-19（后段）协议精简 + 向量库审计 + 双脑互搏 + 模式持久化

### 启动协议精简
- `AGENTS_L0_DEV.md`: 177→137行，技能引用统一格式（显式路径+用法+限制），涟漪折叠进L3
- `HOT_CACHE.md`: 109→58行，铁律简化为规则+后果
- `AGENTS_L0_DEV_REF.md`: 114→79行，修复错误代码示例（`col.query(query_texts=...)`→`cnx_chroma.query()`）
- `P1-P7流程协议.md`: 格式修复
- `挂载失败模式.md`: 142→47行，保留5个收敛铁律，删案例

### 递归探索技能
- 新建 `.opencode/skills/recursive-explorer/` 技能（SKILL.md + `_recursive_explorer.py`）
- 工具脚本：init→record→conclude工作流，探索链持久化到`_exploration_chain.json`

### 向量库审计（cnx_chroma.py）
- **BUG-2**: `import_entries()` 写锁从包裹整个导入降级为batch级，仅保护`collection.add()`，BGE embedding和ID预取移锁外（~10行）
- **BUG-3**: pre_fetch异常区分HNSW损坏（熔断+终止）与其他（日志+继续），`_kw_fallback_query()`的`except:pass`改为打日志
- 熔断复位用`get(limit=1)`替代`count()`（3轮双脑互搏后采纳）

### 模式持久化与裸奔防御
- `_gui_server.py startup_event`: 移除`_config_version`迁移门，每次启动检测双关都修复
- `_gui_server.py shutdown_event`: 新增`_last_shutdown`时间戳持久化
- `_build_session_context.py`: 优先读运行时`WildArchitect.check_execution_mode()`，异常回退文件配置，双关默认野生模式

### 文件清单
| 文件 | 说明 |
|------|------|
| `.opencode/skills/recursive-explorer/SKILL.md` | 新建：递归探索技能定义 |
| `.opencode/skills/recursive-explorer/_recursive_explorer.py` | 新建：递归探索工具脚本（init/record/conclude/status/reset） |
| `tools/cnx_chroma.py` | 写锁降级+异常区分+熔断复位（~33行） |
| `tools/_gui_server.py` | 启动迁移门移除+shutdown持久化 |
| `tools/_build_session_context.py` | 运行时模式优先+异常回退野生模式 |
| `knowledge_base/principles/CFA定位-复杂上下文的认知杠杆.md` | 新建：CFA设计定位归档 |
| `knowledge_base/principles/递归探索模式-AI深度理解复杂代码库的工作范式.md` | 新建：递归探索范式归档 |
| `knowledge_base/experiences/多AI模型CFA理解深度实测对比-20260619.md` | 新建：模型能力实测 |
| `knowledge_base/experiences/向量库双脑互搏修复教训_20260619.md` | 新建：双脑互搏经验 |
| `buffer/向量库评估Bug清单与修复方案_20260619.md` | 新建：完整Bug清单与方案 |

## 2026-06-19（终段）CFA Debian 移植完成

### 目标
将 CFA 认知操作系统从 Windows 移植到 Debian Linux，去除所有 Windows 依赖，纯 Linux 运行。

### 清理的 Windows 残留（~12 GB）

| 项目 | 大小 | 说明 |
|------|------|------|
| `deps_tools/python/` | 4.5 GB | Windows 嵌入式 Python 3.10 |
| `deps_tools/_site/` | 3.5 GB | Windows .pyd 编译包 |
| `tools/dist/CFA-GUI/` | 4.0 GB | PyInstaller 打包 exe + .dll + .pyd |
| `tools/plink.exe` | 1 MB | Windows SSH 工具 |
| 22 个 `.bat` 文件 | - | 批处理脚本 |

### 代码改动

| 文件 | 改动 | 说明 |
|------|------|------|
| `_gui_server.py` | 3 处 | ZMQ 地址 `tcp://`→`ipc://` (Linux)；`num_handles()`→`num_fds()` |
| `cfa_agent.py` | 2 处 | 路径 `_site_debian/`→`_site/`；`num_handles()`→`num_fds()` |
| `start_gui.py` | 重写 | 移除 Windows 分支，纯 Linux |
| `_bootstrap.py` | 重写 | 移除 embedded Python 重定向 + 平台分支 |
| `_ensure.sh` | 重写 | 移除双模式，纯 Linux |
| `cfa-ctl.sh` | 修正 | 路径调整，移除 `_debian` 标记 |
| `deps_tools/_debian/` | 合并 | 文件移入 `deps_tools/`，目录删除 |

### 关键修复过程

| 问题 | 根因 | 修复 |
|------|------|------|
| GUI 显示 agent 离线 | `AgentClient` 写死 `tcp://`，agent Linux 用 `ipc://` | 加 `sys.platform` 判断选地址 |
| `start_gui.py` 退码 1 | 硬编码 `_site/` 路径、`_site_debian/` 内有破损 numpy | 平台感知路径 + 清理残留 |
| 健康分 72 不涨 | `num_handles()` 抛异常 → `agent_metrics` 为 None | `num_handles() if nt else num_fds()` |
| 三进程中 gate+gui 反复崩溃 | 无实际崩溃（grep 匹配失败），进程一直正常 | 无修复，纯误判 |

### 最终健康检查

```
健康分: 100
Agent内存: 15/15 ('124MB')
Agent在线: 10/10 ('在线')
向量命中: 20/20 ('命中率 100.0%')
缓存命中: 15/15 ('命中率 100%')
运行态: 10/10 ('FULL')
FCG活跃: 10/10 ('健康')
```

### 文件清单

| 文件 | 说明 |
|------|------|
| `knowledge_base/designs/CFA_Debian适配方案_20260619.md` | 重写：纯 Linux 移植报告 |
| `deps_tools/_bootstrap.py` | 重写：移除 Windows 代码 |
| `deps_tools/_ensure.sh` | 重写：纯 Linux 安装脚本 |
| `deps_tools/cfa-ctl.sh` | 修正：路径调整 |
| `deps_tools/cfa-agent.service` | 修正：移除 `_debian` 标记 |
| `deps_tools/cfa.env` | 合并进 `deps_tools/` |
| `tools/start_gui.py` | 重写：纯 Linux |
| `tools/_gui_server.py` | ZMQ IPC 地址修复 + `num_handles` 修复 |
| `tools/cfa_agent.py` | 路径修正 + `num_handles` 修复 |
| `deps_tools/python/` | 删除（4.5 GB） |
| `deps_tools/_site/` (旧) | 删除（3.5 GB） |
| `tools/dist/` | 删除（4.0 GB） |
| `tools/plink.exe` | 删除 |
| 22 个 `.bat` 文件 | 全部删除 |
