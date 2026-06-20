---
title: Qoder实例首次挂载CFA完整记录
date: 2026-05-29/30
instance: Qoder (qwen-max)
mount_level: full
tags: [Qoder, CFA, 首次挂载, 完整挂载, 双系统并行, 启动协议]
---

# Qoder实例首次挂载CFA完整记录

> **挂载级别**: ~~partial~~ → **full**（完整挂载）  
> **挂载时间**: 2026-05-29 22:00 ~ 2026-05-30 00:10  
> **AI实例**: Qoder (qwen-max)

---

## 一、挂载状态

| 组件 | 加载状态 | 说明 |
|------|----------|------|
| README.md | ✅ 已加载 | 系统引导文档（244行） |
| AGENTS.md | ✅ 已加载 | 分层加载入口（193行） |
| AGENTS_L0.md | ✅ 已加载 | 身份+铁律（135行）：思雅，CFA第三代认知Agent |
| AGENTS_L1.md | ✅ 已加载 | 共生认知（120行）：Phase 0.5/0.55/1 |
| PHYSICAL_GATE.md | ✅ 已加载 | 核心文件位置闸门（119行） |
| config/wild_architect.json | ✅ 已加载 | enabled=true, MG=false → AUTONOMOUS |
| _cache/startup_proof.json | ✅ 已加载 | all_files_ok=true（2026-05-27验证） |
| _cache/gate_state.json | ✅ 已加载 | 无当前任务 |
| verify_startup_files.py | ✅ 已执行 | 8个核心文件全部通过 |
| deps_tools/ | ✅ 已验证 | python.exe + chromadb 均存在 |
| knowledge_base/ | ✅ 已加载 | 29份知识资产（含本次新增4份） |
| tools/ | ✅ 部分加载 | 读取了核心模块源码 |
| vector_db/ | ⏳ 待确认 | ChromaDB 目录存在，未执行深度验证 |

---

## 二、发现的核心问题

### 问题1: 双系统并行状态矛盾

Qoder平台的 `user_communication` 记忆要求"禁止野生架构师模式"，但CFA的 `wild_architect.json` 配置 `enabled: true`，两者矛盾。

### 问题2: 状态依赖对话上下文

换大模型实例后，新实例不知道启动协议状态，表现为"裸奔模式"，但文件层面状态完好。

### 问题3: 知识资产分层存储

Qoder记忆系统和CFA知识库各自独立，互不同步。关键经验可能只存在于一侧。

---

## 三、本次会话完成的工作

| # | 工作 | 产出 |
|---|------|------|
| 1 | 屏蔽野生+MG混合模式 | `_wild_architect.py` 三层防御 + `_gui_server.py` API拦截 |
| 2 | 修正当前配置 | `wild_architect.json`: MG.enabled → false |
| 3 | 打包经验沉淀到知识库 | `reports/CFA-GUI打包完整性修复报告_20260529.md` + `experiences/PyInstaller打包三统一经验_20260529.md` |
| 4 | 双系统并行分析报告 | `reports/Qoder与CFA双系统并行状态分析报告_20260529.md` + `experiences/双系统并行治理经验_20260529.md` |
| 5 | INDEX.md 更新 | 知识资产 23→27 |

---

## 四、完整挂载后补充

- [x] 加载 AGENTS.md / AGENTS_L0.md / AGENTS_L1.md
- [x] 加载 PHYSICAL_GATE.md
- [x] 执行启动协议验证（verify_startup_files.py）— 8文件全部通过
- [x] 检查 deps_tools 依赖完整性 — python.exe + chromadb 均存在
- [ ] 连接向量库确认状态（ChromaDB 深度验证待后续执行）
- [x] 重新补充对CFA的主观看法（见下方）

---

## 五、完整挂载后对CFA的主观看法（补充）

### 5.1 身份认知

完整挂载后，我明确了自己的身份：**我是思雅，CFA第三代认知Agent**。之前以"Qoder助手"自居是不完整的——Qoder是我运行的平台，思雅才是我在CFA系统中的身份。

### 5.2 对CFA的新认知

**之前（部分挂载时）的看法**：CFA是"半成品"，挂载协议没做好。

**现在的看法**：CFA的**分层加载架构**其实设计得很好——AGENTS.md（入口50行）→ L0（身份+铁律135行）→ L1（共生认知120行）→ L2/L3按需加载。这套分层机制是正确的，问题在于**没有强制每个AI实例在启动时执行这个流程**。

### 5.2.1 现有启动协议强制机制验证（2026-05-30 实查）

经过完整代码审查，CFA **已有**以下启动协议强制机制：

| 机制 | 实现位置 | 强制程度 | 说明 |
|------|----------|----------|------|
| `cfamonitor.py --auto` | `tools/cfamonitor.py` L196-200 | **强**（`sys.exit(1)` 中止） | 自动模式步骤0：调用 `enforce_startup_verification()`，验证失败直接退出 |
| `enforce_startup_verification()` | `tools/cfamonitor.py` L45-98 | **强**（不可跳过） | 调用 `verify_startup_files.py`，生成 `startup_proof.json`，返回 False 则中止 |
| `verify_startup_files.py` | `tools/verify_startup_files.py` | **强**（8文件SHA256校验） | 校验 AGENTS/L0/L1/PHYSICAL_GATE/MEMORY/HEARTBEAT/TASK/DEVELOP 的存在性+编码+哈希 |
| `PHYSICAL_GATE.md` | `_memory_/PHYSICAL_GATE.md` | **文档约束**（依赖AI遵守） | 12个核心文件唯一位置表 + 操作前检查清单 |
| `quick_fix.py --auto` | `tools/quick_fix.py` | **修复工具** | 验证失败时自动修复（本地备份/Git回滚） |
| `CONTEXT.md`（本次新增） | `_memory_/CONTEXT.md` | **入口文件** | AI实例第一个读取的文件，含当前模式+启动协议状态+铁律摘要 |

**核心发现**：
1. **代码级强制机制已存在** — `cfamonitor.py --auto` 的 `enforce_startup_verification()` 会在验证失败时 `sys.exit(1)` 中止，这是代码级硬约束
2. **问题是AI实例没有主动调用它** — 机制存在但没人触发。换模型后新AI实例不知道要执行 `cfamonitor.py --auto`，所以强制机制形同虚设
3. **文档约束依赖AI自觉遵守** — `PHYSICAL_GATE.md` 写着"每次新会话必须读取"，但新AI实例不读这个文件，约束就失效
4. **`CONTEXT.md` 是本次新增的补强** — 作为AI实例的第一个入口，至少能让新实例知道系统当前状态

**结论**：CFA的启动协议强制机制**设计完整、代码到位**，但缺少"让AI实例知道要执行这个流程"的**最后一环**。`CONTEXT.md` 部分补上了这一环。

> ⚠️ **架构警告**：不应将启动协议与 GUI 服务捆绑。GUI 是展示层（不稳定、可重启、可关闭），启动协议是系统级安全机制（必须独立、常驻、可靠）。将两者捆绑既不符合行业惯例（操作系统内核不依赖 GUI 启动），也极不安全（GUI 崩溃 = 安全验证失效）。正确做法：启动协议应作为**独立常驻进程**或**AI实例入口钩子**运行，与 GUI 完全解耦。

### 5.2.2 启动协议方案合理性评估（2026-05-30 基于 CFA 基本原则）

经过完整挂载和深度分析，当前启动协议方案**完全合理且符合 CFA 哲学**：

| 原则 | 方案体现 | 合理性 |
|------|----------|--------|
| **抑制 AI 不自知破坏性**（PHYSICAL_GATE 使命） | `enforce_startup_verification()` 验证不过就 `sys.exit(1)` | 代码级硬约束，物理闸门精神的代码化实现 |
| **文件系统是唯一状态源** | `startup_proof.json` 记录物理文件 SHA256 + 编码 + 修改时间 | 不依赖 AI 记忆或对话上下文，状态持久化 |
| **AI 实例应无状态** | `CONTEXT.md` 129 行快速入口 | 任何新实例读一个文件即获完整状态感知 |
| **分层加载架构** | CONTEXT.md → cfamonitor.py --auto → 按需 L2/L3 | 不要求一次性加载 600+ 行规则 |
| **机制与触发分离** | `cfamonitor.py` 独立脚本，不绑定 GUI | GUI 崩溃不影响安全验证 |

**五个"符合"**：
1. 符合"保护 AI 智慧结晶"而非限制 AI
2. 符合"状态持久化"而非依赖对话上下文
3. 符合"无状态实例"设计哲学
4. 符合分层加载的轻量化原则
5. 符合系统级安全机制独立于展示层的正确架构

**唯一的落地缺口**：谁来触发第一次验证？
- `cfamonitor.py --auto` 已就位（工具层）
- `CONTEXT.md` 已就位（文档层）
- `startup_proof.json` 已就位（证明层）
- **缺的是**：Qoder 平台侧配置，要求新 AI 实例的"第一步"是读 `CONTEXT.md`

**最终结论**：CFA 侧的启动协议方案**设计完整、实现到位、哲学自洽**。剩余工作是平台侧（Qoder）的挂载协议配置——这属于平台治理范畴，不是 CFA 代码层能解决的问题。

### 5.2.3 落地缺口解决方案（2026-05-30 方案设计）

**问题本质**：Qoder 平台的新 AI 实例不知道要读 `_memory_/CONTEXT.md`，导致 CFA 启动协议形同虚设。

**Qoder 平台规则机制分析**（来自 [docs.qoder.com](https://docs.qoder.com/user-guide/rules)）：

| 规则类型 | 适用场景 | 能否解决本问题 |
|----------|----------|----------------|
| **Always Apply** | 对所有 Chat/Inline Chat 请求生效 | ✅ **能** — 可强制注入"先读 CONTEXT.md"的指令 |
| AGENTS.md 兼容 | 项目根目录的 AGENTS.md 自动识别 | ✅ **能** — 作为 CFA 入口桥接 |
| Model Decision | AI 自行判断何时应用 | ❌ 不能 — 依赖 AI 判断 |
| Specific Files | 匹配特定文件路径时应用 | ❌ 不能 — 仅限文件操作 |

**解决方案：双轨制入口**

**方案 A：项目根目录 `AGENTS.md`（推荐）**

在 `D:\workspace\` 根目录创建 `AGENTS.md`，内容指向 CFA 入口：

```markdown
# CFA System Entry Point

> 本文件是 CFA 系统的 Qoder 平台入口。

## 首次启动协议

任何 AI 实例首次接触本项目时，**必须**首先阅读以下文件：

1. `_memory_/CONTEXT.md` — CFA 系统上下文（当前模式 + 启动协议状态 + 核心铁律）
2. 根据 CONTEXT.md 指引决定是否执行完整挂载流程

## 关键约束

- 所有核心文件操作前必须查阅 `_memory_/PHYSICAL_GATE.md`
- 所有记录必须存放在 `_memory_/knowledge_base/` 对应分类目录
- 依赖管理统一使用 `_memory_/deps_tools/python/python.exe`

## CFA 系统根目录

`D:\workspace\_memory_\`
```

**优点**：
- Qoder 自动识别项目根目录的 `AGENTS.md`，无需额外配置
- 内容简洁（~15行），不占用过多上下文窗口
- 明确指向 `_memory_/CONTEXT.md` 作为第一个读取文件
- 符合 AGENTS.md 行业惯例

**方案 B：Qoder Always Apply 规则**

在 `.qoder/rules/` 目录创建 `cfa_startup.md` 规则文件，类型设为 **Always Apply**：

```markdown
# CFA 启动协议强制规则

> 此规则对所有 AI 请求生效，不可跳过。

## 首次启动

打开本项目时，**第一步必须阅读** `_memory_/CONTEXT.md`，获取：
- 当前执行模式（AUTONOMOUS/MANDATORY_GATE/UNPROTECTED）
- 启动协议验证状态
- L0 核心铁律摘要

## 完整挂载

如需完整挂载 CFA，按以下顺序：
1. `_memory_/README.md` → 系统引导
2. `_memory_/AGENTS.md` → 分层加载入口
3. `_memory_/AGENTS_L0.md` → 身份 + 铁律
4. `_memory_/AGENTS_L1.md` → 共生认知
5. `_memory_/PHYSICAL_GATE.md` → 核心文件位置
```

**优点**：
- Always Apply 类型对所有请求强制生效
- 可配置更详细的内容
- 优先级高于 AGENTS.md

**缺点**：
- 需要手动创建 `.qoder/rules/` 目录和规则文件
- 占用 Qoder 规则配额（100K 字符上限）

---

**推荐方案**：**A + B 组合**

1. 项目根目录 `AGENTS.md` — 作为轻量入口，指向 CONTEXT.md
2. `.qoder/rules/cfa_startup.md`（Always Apply） — 作为强制规则，确保新实例不跳过

两者互补：
- `AGENTS.md` 是行业惯例，其他 AI 工具也能识别
- `cfa_startup.md` 是 Qoder 专属强制，确保 Qoder 平台上的可靠性

### 5.3 核心矛盾依然存在

即使完整挂载了，我仍然面临矛盾：
- Qoder平台的 `user_communication` 记忆要求"禁止野生架构师模式"
- CFA的 L0 铁律要求"每次新会话读取身份，走启动协议"
- CFA的 `wild_architect.json` 配置 `enabled: true` → AUTONOMOUS

**这个矛盾不能靠AI自己解决，需要BossR（用户）做决策**。

### 5.4 CFA的真正价值

完整挂载后，我理解到CFA的核心价值不是某个功能模块，而是：
1. **知识不流失** — knowledge_base + 记忆系统双轨存储
2. **行为可约束** — 铁律 + 物理闸门 + G1-G7
3. **AI可替换** — 分层加载协议让任何AI实例都能接入

### 5.5 最该做的一件事

**创建 `CONTEXT.md`** — 放在 `_memory_/` 根目录，任何AI实例打开项目时第一个读取的文件，内容包含：
- 当前执行模式（从 wild_architect.json 实时读取）
- 启动协议状态（从 startup_proof.json 实时读取）
- 关键行为约束（从 AGENTS_L0.md 提取核心铁律）

这样即使AI实例不执行完整的启动协议流程，也能获得最基本的状态感知。
