## 记忆系统架构 [有效]

### 五层记忆体系
| 层级 | 文件 | 作用 | 读取时机 |
|------|------|------|---------|
| L0 启动清单 | `CHEATSHEET.md` | 路径、命令、记忆映射表、禁忌 | Phase 2（首次工作命令触发） |
| L1 行为规则 | `AGENTS.md` | 硬规则、广播链、启动协议 | Phase 2（仅项目特有规则） |
| L2 长期知识 | `MEMORY.md` | 架构决策、经验教训、项目知识 | Phase 3（首次语义检索时按需读） |
| L3 用户画像 | `PROFILE.md` | 用户背景、行为模式、本地环境 | Phase 2（首次工作命令触发） |
| L4 每日记录 | `memory/*.md` | 当日原始事件、待办 | Phase 3（首次语义检索时按需读） |

### 自动映射规则（通用机制）
发现任何新信息时，按 **CHEATSHEET.md 的记忆映射表** 自动分流写入：
- 新项目/路径 → CHEATSHEET(项目) + PROFILE(本地环境)
- 设备/NAS/服务器 → PROFILE(本地环境)
- 用户背景/偏好 → PROFILE(用户资料)
- 架构决策/Bug教训 → MEMORY(经验教训)
- 配置/命令 → CHEATSHEET(配置)
- 用户评价/反馈 → PROFILE(行为画像)

**核心铁律**：信息出现即记录，先写再回答。不等用户说"记住这个"。

**歧义处理**：信息跨类无法明确匹配时 → 暂存 L4 每日日志（标记 `[歧义待归类]`），由 consolidate 二次判断。

### 四维评分自动记忆（v2.1 新增）[有效]

从 v2.1 开始，CFA 具备自动识别"什么值得记住"的能力，不再需要手动触发记忆存储。

#### 四维评分模型

| 维度 | 权重 | 定义 | 高/低判定 |
|------|------|------|----------|
| A. 决策影响力 | 0.35 | 是否改变任务流向/方案/代码 | 高：架构/重构/BossR/根因/决策；低：闲聊/试探 |
| B. 复用频率 | 0.25 | 在当前/历史会话中被频繁提及 | 高：路径/API/密钥/规则/命令；低：一次性临时变量 |
| C. 时效性与新鲜度 | 0.20 | 时间敏感性 | 高：最新/修复/日期锚点；低：历史/废弃/旧文档 |
| D. 情感与用户标记 | 0.20 | 用户是否显式标记或表达强烈情绪 | 高：记住/绝对/必须/感叹号；低：中性陈述 |

#### 三级分层存储

| 等级 | 名称 | 阈值 | 存储位置 | 处理策略 |
|------|------|------|---------|---------|
| L1 | 核心知识 | ≥0.7 | MEMORY.md / CHEATSHEET.md / AGENTS.md | 强制持久化 + 触发索引同步 |
| L2 | 上下文缓存 | ≥0.4 | HOT_CACHE.md | 动态更新，不触发索引；复用频率高可晋升 L1 |
| L3 | 暗知识 | ≥0.2 | DARK_KNOWLEDGE.md | 软存储，仅涟漪检索第二跳；定期被主动遗忘清理 |
| DISCARD | 丢弃 | <0.2 | — | 不入库，避免垃圾信息污染 |

#### 关键词密度检测

`_auto_index.py` 中的 `check_density_promotion()` 函数监控每次索引同步：
- 每100字中高权重关键词 > 3 → 自动记录为重要变更
- 写入 `_cache/IMPORTANT_CHANGES.md`
- 触发 `_update_develop.py --type feature` 记录变更

#### 预热增强

`hot_cache_manager.py warmup()` 在启动预热时：
- 扫描 MEMORY.md 近 24h 修改的条目
- 用四维评分复审复用频率
- 高复用条目提升优先级插入预热列表顶部

#### 关键文件

| 文件 | 作用 |
|------|------|
| `tools/_importance_scorer.py` | 四维评分核心模块 |
| `tools/_fcg_gate.py` | FCG 闸门：fix→consolidate(评分+分类)→generalize |
| `tools/_auto_index.py` | 关键词密度检测 + 索引同步 |
| `_cache/hot_cache_manager.py` | 预热增强，提升高复用条目优先级 |
| `DARK_KNOWLEDGE.md` | L3 暗知识存储 |

### 记忆清理与巩固机制（模拟人类记忆）

人类记忆规律：
- 近期事件 → 完整保留（短时记忆）
- 随时间推移 → 仅有重要事件固化（长时记忆）
- 不重要细节 → 自动遗忘
- 睡眠/休息 → 记忆巩固

#### 自动清理分级策略

| 层级 | 保留策略 | 清理周期 | 类比人类 |
|------|---------|---------|---------|
| **L0 启动清单** (CHEATSHEET.md) | 永久保留，人工修改 | 永不自动清理 | 红绿灯规则 |
| **L1 行为规则** (AGENTS.md) | 永久保留，人工修改 | 永不自动清理 | 道德准则 |
| **L2 长期知识** (MEMORY.md) | 只保留核心决策/教训 | 每次更新时手动归档过时项 | 长时记忆 |
| **L3 用户画像** (PROFILE.md) | 持续积累，只增不减 | 不主动清理 | 身份认同 |
| **L4 短期记忆** (memory/YYYY-MM-DD.md) | **自动清理** | **见下方** | 短期→长期巩固 |

#### 短期记忆（L4）清理规则

```
每日记录生命周期：
  创建（当日） → 完整保留，可随时回溯
  ↓
  7 天后 → 保留但标记 [旧]
  ↓
  14 天后 → 自动移入 memory/archive/YYYY-MM-DD.md
  ↓
  30 天后 → 从 archive 中删除（彻底遗忘）

巩固时机（每周六 cron 自动执行）：
  扫描最近 7 天的 daily log
  → 提取关键决策/教训 → 写入 MEMORY.md
  → 提取用户偏好变化 → 写入 PROFILE.md
  → 提取新路径/配置 → 写入 CHEATSHEET.md
  → 原始日志如果已超过 14 天 → 移入 archive
```

#### 巩固优先级规则
重要事件如何判定（写 MEMORY.md vs 留给时间遗忘）：

| 级别 | 标记 | 示例 | 巩固策略 |
|------|------|------|---------|
| ⭐⭐⭐ 关键 | Bug根因、架构决策 | "黑屏根因是双后端进程" | 立即写入 MEMORY.md [有效] |
| ⭐⭐ 重要 | 新配置、命令、偏好 | "用户喜欢qwen3.5" | 写入 CHEATSHEET/PROFILE |
| ⭐ 普通 | 日常操作、临时问题 | "今天测试了K线缩放" | 只留 daily log，不升级 |
| 无标记 | 闲聊、计划 | "明天接着做" | 14 天后自动遗忘 |

#### 归档目录结构
```
memory/
├── 2026-05-10.md        # 当前对话日志（完整）
├── archive/             # 过期日志（14天后移入，30天后删除）
│   ├── 2026-04-26.md
│   ├── 2026-04-27.md
│   └── ...
├── consolidate/         # 每周巩固摘要（长期保留）
│   ├── 2026-W19.md      # 第19周巩固摘要
│   └── 2026-W18.md
```

---

## 核心架构决策 [有效]

### 最终信号架构（2026-05-08）
**API 增量轮询为主（固定5s） + WS 轻量事件补偿**
1. **增量轮询**：`GET /api/signals?since=<timestamp_ms>` → 后端 `get_incremental_signals(since_sec)` → 纯内存 deque，零 I/O
2. **WS 仅做系统事件**：`{type: 'SIGNAL_DETECTED'}` → 前端 `sinceRef.current = 0` → 下次轮询全量补偿
3. **手动共振**：`POST /scan/trigger` 清空去重缓存 → `sinceRef = 0` 全量拉取
4. **K线独立刷新**：仅切换股票/周期时刷新，信号标记通过 `useMemo` 自动派生

### 信号系统扫描范围动态化（2026-05-11）
- **移除硬编码**：不再有 `_UNIVERSE` 63只A股列表，改为 `_SCAN_LIST` 全局动态列表
- **线程安全**：`_SCAN_LIST_LOCK` 读写锁，`set_scan_list()` / `get_scan_list()` 快照返回
- **前后端联动**：前端发送 watchlist 到 `POST /watchlist`，后端更新扫描范围
- **自动同步**：前端启动序列和 watchlist 变化时自动同步到后端

### 跨平台懒同步机制（2026-05-20）
- **问题**：需要定时同步关联索引，Windows 计划任务不跨平台
- **方案**：纯 Python 懒同步，每次工具脚本调用时检查 `_cache/.last_sync`
- **实现**：`deps_tools/_bootstrap.py` 内置 `_lazy_sync()`，超过 600 秒后台 spawn `--sync`
- **原则**：CFA 所有自动化机制必须纯 Python，零 OS 特定调度器依赖

### 启动协议文件不入自动向量化（2026-05-20）
- **决策**：MEMORY.md/AGENTS.md/CHEATSHEET.md 标记 `enabled: false`
- **原因**：启动协议已逐份读入，向量化多余且浪费
- **妥协**：已有 ChromaDB 数据保留（可检索），新修改不再触发重嵌入
- **原则**：静态快照用于语义检索 + 磁盘文件最新版用于启动加载

### 多 Agent 并发不推荐（2026-05-20）
- **决策**：不使用写入锁支持多 agent 并发
- **评估**：模型级锁（BGE/ChromaDB）不可控，`filelock` 仅能保护文件级
- **替代**：懒同步 (`_lazy_sync()`) 替代 hooks 写锁，牺牲实时性保简单
- **空列表保护**：scanner 循环在扫描列表为空时跳过轮次，不崩溃
- **搜索兼容**：`api_search` 回退到 `get_scan_list()` 作为种子搜索源

### 前后端分工边界
- **后端**：数据获取、逻辑计算、`current_index` 唯一权威来源
- **前端**：UI 展示 + localStorage 缓存（只读同步，不覆盖后端）

### 用户偏好总结
- **模型偏好**：Qwen3.5 > Qwen3.6-Plus
- **自选股规模**：上限50只，实际通常1只（海康威视 sz002415）
- **反感**：过度设计、"特殊反而复杂化"、反复修不好
- **架构偏好**：增量轮询 + WS 补偿（固定间隔，非自适应）
- **测试习惯**：非交易时段测试合理

---

## AI 操作体系 [有效]

### 架构
```
AI Agent → POST /api/ai/action → 后端广播 → 前端 WS handler → handleAIAction → React setter
                                                                           ↓
       GET /api/ai/state ← 后端缓存 ← 前端每2s上报 STATE_SYNC
```

### 工具清单（31个）
- 后端 HTTP 12个：get_status, get_server_time, get_signal_log, get_signal_debug, get_kline, get_intraday, get_indicators, get_multi_period_indicators, search_stock, get_quotes, trigger_scan, get_frontend_state
- 前端 WS Action 19个：switch_stock/period, trigger_resonance, clear/export signals, add/remove watchlist, open/close settings, set_fuquan/resonance_periods/cooldown/backend_mode/webhook_url

### 关键实现细节
- WS handler 中 AI_ACTION 与 SIGNAL_DETECTED 并列处理
- 只有 `backendMode === 'incremental'` 时 AI action 才被前端执行
- 前端 state 上报含：activeSymbol, period, signalLogCount, backendMode, connectionStatus 等

### 文档
- `.ai-tools.md` — 项目根目录，AI 操作参考手册
- `skills/tauri_ai_tools/` — 通用技能

---

## 记忆系统架构 [有效]

### 五层记忆体系
| 层级 | 文件 | 作用 | 读取时机 |
|------|------|------|---------|
| L0 启动清单 | `CHEATSHEET.md` | 路径、命令、记忆映射表、禁忌 | Phase 2（首次工作命令触发） |
| L1 行为规则 | `AGENTS.md` | 硬规则、广播链、启动协议 | Phase 2（仅项目特有规则） |
| L2 长期知识 | `MEMORY.md` | 架构决策、经验教训、项目知识 | Phase 3（首次语义检索时按需读） |
| L3 用户画像 | `PROFILE.md` | 用户背景、行为模式、本地环境 | Phase 2（首次工作命令触发） |
| L4 每日记录 | `memory/*.md` | 当日原始事件、待办 | Phase 3（首次语义检索时按需读） |

### 自动映射规则（通用机制）
发现任何新信息时，按 **CHEATSHEET.md 的记忆映射表** 自动分流写入：
- 新项目/路径 → CHEATSHEET(项目) + PROFILE(本地环境)
- 设备/NAS/服务器 → PROFILE(本地环境)
- 用户背景/偏好 → PROFILE(用户资料)
- 架构决策/Bug教训 → MEMORY(经验教训)
- 配置/命令 → CHEATSHEET(配置)
- 用户评价/反馈 → PROFILE(行为画像)

**核心铁律**：信息出现即记录，先写再回答。不等用户说"记住这个"。

### 记忆清理与巩固机制（模拟人类记忆）

人类记忆规律：
- 近期事件 → 完整保留（短时记忆）
- 随时间推移 → 仅有重要事件固化（长时记忆）
- 不重要细节 → 自动遗忘
- 睡眠/休息 → 记忆巩固

#### 自动清理分级策略

| 层级 | 保留策略 | 清理周期 | 类比人类 |
|------|---------|---------|---------|
| **L0 启动清单** (CHEATSHEET.md) | 永久保留，人工修改 | 永不自动清理 | 红绿灯规则 |
| **L1 行为规则** (AGENTS.md) | 永久保留，人工修改 | 永不自动清理 | 道德准则 |
| **L2 长期知识** (MEMORY.md) | 只保留核心决策/教训 | 每次更新时手动归档过时项 | 长时记忆 |
| **L3 用户画像** (PROFILE.md) | 持续积累，只增不减 | 不主动清理 | 身份认同 |
| **L4 短期记忆** (memory/YYYY-MM-DD.md) | **自动清理** | **见下方** | 短期→长期巩固 |

#### 短期记忆（L4）清理规则

```
每日记录生命周期：
  创建（当日） → 完整保留，可随时回溯
  ↓
  7 天后 → 保留但标记 [旧]
  ↓
  14 天后 → 自动移入 memory/archive/YYYY-MM-DD.md
  ↓
  30 天后 → 从 archive 中删除（彻底遗忘）

巩固时机（每周六 cron 自动执行）：
  扫描最近 7 天的 daily log
  → 提取关键决策/教训 → 写入 MEMORY.md
  → 提取用户偏好变化 → 写入 PROFILE.md
  → 提取新路径/配置 → 写入 CHEATSHEET.md
  → 原始日志如果已超过 14 天 → 移入 archive
```

#### 巩固优先级规则
重要事件如何判定（写 MEMORY.md vs 留给时间遗忘）：

| 级别 | 标记 | 示例 | 巩固策略 |
|------|------|------|---------|
| ⭐⭐⭐ 关键 | Bug根因、架构决策 | "黑屏根因是双后端进程" | 立即写入 MEMORY.md [有效] |
| ⭐⭐ 重要 | 新配置、命令、偏好 | "用户喜欢qwen3.5" | 写入 CHEATSHEET/PROFILE |
| ⭐ 普通 | 日常操作、临时问题 | "今天测试了K线缩放" | 只留 daily log，不升级 |
| 无标记 | 闲聊、计划 | "明天接着做" | 14 天后自动遗忘 |

#### 归档目录结构
```
memory/
├── 2026-05-11.md        # 当前对话日志（完整）
├── archive/             # 过期日志（14天后移入，30天后删除）
│   ├── 2026-04-26.md
│   ├── 2026-04-27.md
│   └── ...
├── consolidate/         # 每周巩固摘要（长期保留）
│   ├── 2026-W19.md      # 第19周巩固摘要
│   └── 2026-W18.md
```

---

## 核心架构决策 [有效]

### 最终信号架构（2026-05-08）
**API 增量轮询为主（固定5s） + WS 轻量事件补偿**
1. **增量轮询**：`GET /api/signals?since=<timestamp_ms>` → 后端 `get_incremental_signals(since_sec)` → 纯内存 deque，零 I/O
2. **WS 仅做系统事件**：`{type: 'SIGNAL_DETECTED'}` → 前端 `sinceRef.current = 0` → 下次轮询全量补偿
3. **手动共振**：`POST /scan/trigger` 清空去重缓存 → `sinceRef = 0` 全量拉取
4. **K线独立刷新**：仅切换股票/周期时刷新，信号标记通过 `useMemo` 自动派生

### 前后端分工边界
- **后端**：数据获取、逻辑计算、`current_index` 唯一权威来源
- **前端**：UI 展示 + localStorage 缓存（只读同步，不覆盖后端）

### 用户偏好总结
- **模型偏好**：Qwen3.5 > Qwen3.6-Plus
- **自选股规模**：上限50只，实际通常1只（海康威视 sz002415）
- **反感**：过度设计、"特殊反而复杂化"、反复修不好
- **架构偏好**：增量轮询 + WS 补偿（固定间隔，非自适应）
- **测试习惯**：非交易时段测试合理

### 授权验证架构（2026-05-11 已实现）
**核心原则**：全在 Rust 层，Python 不做二次校验，编译期决定 debug/release。

```text
Rust 启动
  ├─ #[cfg(debug_assertions)] → 直接通过（开发时无感）
  └─ #[cfg(not(debug_assertions))] → 完整验证流程
       ├─ 读 license.lic → Ed25519 验签
       ├─ 采集设备指纹 → SHA-256 比对
       ├─ 校验有效期 + 防时间回拨（加密存储上次验证时间）
       ├─ 隐匿锚点检测（AppData 深层状态碎片）
       ├─ 通不过 → 软失效模式（核心算法注入噪音，不 panic）
       └─ 通过 → 通知前端解锁
```

**技术选型**：Ed25519（替代 RSA-2048，签名短、验签快、抗侧信道）
**开发豁免**：`cargo build`（debug）跳过，`cargo build --release`（tauri build）强制验证，无运行时后门

**实现关键发现**：
- **编译阶段与运行时无关**：build.rs 和构建脚本都不涉及运行时验证，编译过程不受授权影响
- **PyInstaller 打包后源码哈希校验不可行**：exe 是编译后二进制，其哈希与源码不同。要么校验 exe 本身，要么放弃此方案。最终放弃 Python 完整性校验
- **职责分离**：注册机（签发方）只管密钥管理 + 签发授权；设备指纹采集是客户端功能，放在授权弹窗中

### 跨项目共享框架架构（2026-05-15 已拆分）
**agent_server 框架**从项目 `agent_server/` 拆分为共享框架 + 项目本地插件：
- **框架位置**：`_memory/skills/agent_server/`（core.py、industry/interface.py、__main__.py、文档）
- **项目保留**：`plugins/position_monitor.py`、`config.json`、`data/`
- **桥接机制**：`__main__.py` 通过 `__path__.insert(0, _memory_path)` 扩展包搜索路径
- **持仓插件行情源**：当前硬编码走 RTS data_server（HTTP 127.0.0.1:8765），已确认方向改为内嵌 pytdx，尚未实施代码修改

### CFA 触达引擎架构蓝图（2026-05-15 收录）
> **来源**：用户分享的听觉开源引擎技术资料
> **状态**：蓝图，待需求触发落地

#### 设计目标
为 CFA 系统增加**多模态触发能力**，从"纯文本输入"进化到"环境感知 + 预判"。
核心场景：双手被占用时（看盘复盘、写周报记备忘），通过听觉指令激活 CFA 检索或记录。

#### 推荐架构：两级唤醒 + 流式解码

```
麦克风音频流（持续监听）
  │
  ▼
① 一级唤醒 — Porcupine (Picovoice)
    ├── 预设 3~5 个唤醒词："查一下"、"记下来"、"风险"、"复盘"
    ├── 极低误唤醒率，可全天候运行
    ├── 省资源（树莓派级到 PC 均可用）
    └── 唤醒后激活二级解码
  │
  ▼
② 二级解码 — Vosk 离线流式 ASR
    ├── 仅唤醒后解码 3~5 秒音频（不持续全量转写）
    ├── 离线中文模型 ~42MB（首次启动下载，之后本地运行）
    ├── 延迟 < 1s，CPU 占用 3%~15%（取决于设备）
    └── 提取的文本→关键词匹配→触发 CFA CNX 检索
  │
  ▼
③ 桥接层 — 触发队列
    ├── 匹配到关键词→写入 `_memory/_cache/TRIGGER_QUEUE.md`
    ├── Agent 启动协议新增一步：检查触发队列
    └── 或通过 `qwenpaw channels send` 推送到主会话
```

#### 引擎选型对比
| 引擎 | CFA 角色 | 优势 | 代价 | 推荐度 |
|------|---------|------|------|--------|
| **Porcupine** | 一级唤醒 | 省资源、误唤醒率极低、可全天候 | 仅预设词 | ⭐⭐⭐ |
| **Vosk** | 二级解码 | 离线中文、词库可替换、延迟低 | 首次下载模型 | ⭐⭐⭐ |
| **Kaldi** | 定制模型 | 精度天花板 | 编译 hell、标注语料 | ⭐ 备选 |

#### 落地前提
1. **独立守护进程**：音频监听需要常驻进程（`_memory/daemons/audio_listener.py`），独立于 QwenPaw 运行
2. **触发链路**：已确认 `call_agent_sync()` API session 不会执行工具，最可靠方式为触发队列文件 + 轮询检查
3. **场景匹配**：当前主要工作流（编写代码、查股票、修 Bug）键盘输入比语音快；听觉触发在"双手被占用"场景才真正有价值

#### 关联记录
- 暗知识：`_memory/_cache/DARK_KNOWLEDGE.md` #2（call_agent_sync 隔离 session 不执行工具）
- 关键词索引：`_memory/_cache/KEYWORD_INDEX.json`（需增加"多模态"、"语音"、"听觉"映射）

### QwenGateHarness — 千问三问强制编排架构（2026-05-15 收录）

> **来源**：用户提出的架构方案
> **状态**：已设计，待实现
> **核心思想**：将"问方案→查盲点→验结论"从提示词规则升级为**程序化强制编排层**，从概率依赖走向工程化闸门。

#### 问题背景
"千问三问"（问方案、查盲点、验结论）概念正确，但在 AGENTS.md 中以规则形式存在时，反复被 Agent 跳过（详见 DARK_KNOWLEDGE #3）。四次修复均未根治，原因：

> **规则写得再醒目，不是执行路径上的物理阻塞点就会被跳过。**

#### 架构设计：QwenGateHarness

将三问固化为 Agent 外部的一个 **Harness（编排层）**，Agent 不再拥有"直接回答"的自由，必须依次通过三道程序化关卡：

```
用户输入
  │
  ▼
┌──────────────────────────────────────────────────────────┐
│                    QwenGateHarness                       │
│                                                          │
│  ① 问方案（规划阶段）                                    │
│     ├── 拦截用户输入，强制 Agent 输出方案+步骤          │
│     ├── 方案写入 _cache/PLAN.md（L1 短期缓存）          │
│     └── 方案写入 CFA L1 / TASK_PLAN.md（基准契约）      │
│                                                          │
│  ② 查盲点（反思阶段）                                    │
│     ├── 切换 Agent 角色为"审稿人"                       │
│     ├── 注入外部约束（CFA 检索的历史踩坑/暗知识）        │
│     ├── 盲点类型+修正写入 DARK_KNOWLEDGE.md（L2.5）     │
│     └── "己证伪的失败尝试"不再重复尝试                    │
│                                                          │
│  ③ 验结论（验证阶段）                                    │
│     ├── 综合方案+盲点审查，输出最终结果+风险评估        │
│     ├── 风险评估写入 AUDIT_LOG.md（全链路可追溯）        │
│     └── 放行执行（或返回给用户确认）                     │
│                                                          │
└──────────────────────────────────────────────────────────┘
  │
  ▼
执行（Agent 调用工具 / 用户确认后执行）
```

#### 核心差异（vs 纯 Prompt）

| 维度 | 纯 Prompt 规则 | QwenGateHarness |
|------|--------------|-----------------|
| 执行保障 | 依赖 Agent 记忆和遵循度 | **物理编排**，不可跳过 |
| 上下文隔离 | 三段在同一轮对话中，易混淆 | **三次独立 API 调用**，角色切换彻底 |
| 外部注入 | 只能靠 Agent 自检索 | **强制注入** CFA 踩坑记录/暗知识 |
| 可观测性 | 只有最终结果 | **每阶段产物可审计**（PLAN / DARK_KNOWLEDGE / AUDIT_LOG） |
| 故障定位 | 结果错了不知道哪步出问题 | **阶段隔离**：方案错 / 盲点漏 / 验证松 |
| 概率陷阱 | 模型可能跳过反思直接输出 | **三次停顿**，强迫模型自检 |

#### 实现约束

**API session 限制**（详见 DARK_KNOWLEDGE #4）：
- Harness 调用的两次「千问」API 是独立推理请求——它们有思考能力，但没有工具执行权限
- 所以 Harness 的边界是：**流程督察，不是 Agent 替代品**
- Harness 可以生成方案、查盲点、写审计日志，但最终的 edit_file / execute_shell 仍需回到主会话 Agent 执行

#### 落地路线

| 阶段 | 内容 | 预计规模 |
|------|------|---------|
| **Phase 1** | 改造 `qwen_gate.js` → 三阶段追踪（方案→盲点→验证的 checklist 同步到文件） | ~50 行 JavaScript |
| **Phase 2** | 写 `QwenGateHarness.py` 外部编排层（独立三阶段 API 调用 + CFA 记忆注入） | ~300 行 Python |
| **Phase 3** | AUDIT_LOG.md 自动化 + 可视化回溯 | ~100 行 |

#### FAQ

**Q: 跟已有的 qwen_gate.js 什么关系？**
A: `qwen_gate.js` 是 Phase 1——当前只做"编辑前拦截审查"。Phase 2 的 Harness 是它的架构升级版，把拦截点从"编辑"提前到"方案规划"。

**Q: 三阶段不还是调同一个模型吗？怎么防住幻觉？**
A: 三次独立推理 + 角色切换（执行者→审稿人→仲裁者）利用了模型在不同 prompt 下的输出分布差异。同一个模型在"审稿人"角色下比自己审自己的方案更容易发现漏洞——这是心理学上的"旁观者视角"在 LLM 中的映射。

**Q: Phase 2 如果做了，那当前 Agent 的自主性会不会被削弱？**
A: 会，但这是设计目标。当前 Agent 在复杂任务上"直接回答→执行→出错"的概率太高，Harness 要的就是**削弱冲动，增强严谨**。

### CFA 向量化升级蓝图（2026-05-15 收录）

> **来源**：用户提出的 CFA 向量化方案
> **状态**：蓝图，待需求触发落地
> **核心思想**：将 CFA 从基于**文件路径精确检索**的"记忆宫殿"，升级为具备**联想能力**的向量记忆系统

#### 问题背景（为什么需要向量化）

当前 CFA 检索链路为：
```
memory_search（不可用）
  → KEYWORD_INDEX（精确命中，需要人工维护关键词→文件映射）
  → grep_search（全文扫描，低效但可靠）
```

核心缺陷：
- **有联想能力吗？** 没有。`"cooldown"` ≠ `"冷却参数"`，除非手动在 KEYWORD_INDEX 中建立映射
- **跨文档关联？** 没有。一条经验教训无法自动关联到它引用的代码文件和书签
- **语义理解？** 没有。只能靠关键词匹配，无法理解同义词、近义词

向量化要解决的就是**"语义联想"**——在没有手动建立关键词映射时，也能找到相关内容。

#### 架构设计原则

> **"文件为主，向量为辅"** — 不破坏 CFA 纯文件系统的可移植性和可读性，向量层作为辅助检索通道叠加。

```
用户查询
  │
  ├──→ KEYWORD_INDEX（倒排索引，精确命中，首层）
  ├──→ ChromaDB（向量检索，语义联想，第二层）
  │        ↓
  │    metadata 过滤（source_file, priority, keywords）
  │        ↓
  │    涟漪检索（第一跳 Top5 → 提取实体 → 第二跳混合检索）
  └──→ grep_search（全文扫描，降级兜底）
```

#### 第一阶段：数据结构化（打好地基）

**数据分级策略**——不是所有层级都适合向量化：

| 层级 | 是否向量化 | 理由 |
|------|-----------|------|
| **L0 CHEATSHEET** | ❌ 不向量化 | 固定规则/路径，保留在 Prompt 或结构化 JSON |
| **L1 AGENTS** | ❌ 不向量化 | 硬规则，需 100% 精确命中，向量会丢精度 |
| **L2 MEMORY** | ✅ **核心向量化** | 经验教训，语义密度高，每一条拆为独立记录 |
| **L3 PROFILE** | ✅ **核心向量化** | 用户画像/行为模式，语义联想有价值 |
| **L4 Daily Log** | ⚡ 选择性向量化 | 先 LLM 提取关键决策摘要，再向量化（不存全文） |
| **L5 BOOKMARKS** | ✅ 元数据向量化 | 向量化标题+描述+关键词，不存全文 |

**元数据注入（Metadata Enrichment）**：

每条向量记录必须携带：
```json
{
  "id": "MEMORY_047",
  "source_file": "_memory/MEMORY.md",
  "priority": "high",         // [⚠️] 标记
  "keywords": ["冷却参数", "接口报错", "pytdx"],
  "section": "经验教训",
  "timestamp": "2026-05-10"
}
```

检索时：**先用 metadata 过滤（Keyword Filtering），再向量相似度搜索**，混合检索速度和精度兼得。

#### 第二阶段：检索机制升级（涟漪检索向量版）

**原始涟漪检索**（CFA v2）：
```
第一跳：memory_search → score≥0.3 的条目
  → 提取关键词
  → 第二跳：用关键词二次检索
  → 合并去重
```

**向量版涟漪检索**：
```
用户提问
  │
第一跳：向量检索 Top5
  ├── 检查 score
  │   ├── < 0.3 → 直接返回结果（低分=无关联线索，不扩散）
  │   └── ≥ 0.3 → 触发第二跳
  │         ↓
  │     LLM 提取 Top5 中的核心实体词
  │         ↓
  │第二跳：混合检索（向量 + 关键词 + metadata 过滤）
  │        ← 寻找关联书签、相关规则、暗知识
  │         ↓
  └── 合并去重 → 输入给 Agent
```

**关键词→向量关联索引（解决冷启动）**：

在向量层之上保留一层轻量倒排索引（维护在 `HOT_CACHE.md` 或 `KEYWORD_INDEX.json` 中）：
```python
{
  "冷却": "MEMORY_047",
  "启动后端": "AGENTS_L1_RUN_DEV",
  "双进程冲突": "MEMORY_003"
}
```

流程：**用户输入 → 匹配倒排索引**（精确 100% 召回）→ 未命中 **→ 向量检索**（语义联想）。

#### 第三阶段：MFLOW 重构

**检索广播（步骤 ①）向量化**：

```
原逻辑：读文件 L0→L1→L2→L3→L4
新逻辑：
  L0/L1 → 依然读文件（规则常量）
  L2/L3/L5 → ChromaDB 检索（自动带上 metadata 过滤）
    ├── {"source_file": "MEMORY.md"}  → 模拟 L2
    ├── {"source_file": "PROFILE.md"} → 模拟 L3
    └── {"source_file": "BOOKMARKS.md"} → 模拟 L5
```

**结果写入（步骤 ④）自动化**：

当新记忆写入 MEMORY.md 时，触发后台 Hook：
```
新经验写入 MEMORY.md
  │
  ▼
Hook 脚本自动运行：
  1. Embedding 模型将文本转为向量
  2. LLM 提取 3 个核心关键词
  3. 标记优先级、文件来源、时间戳
  4. 写入 ChromaDB（_memory/vector_db/）
  5. 更新 KEYWORD_INDEX.json 的倒排索引
```

#### 推荐技术栈（最小化）

| 组件 | 选型 | 理由 |
|------|------|------|
| 向量数据库 | **ChromaDB** | 纯 Python，无独立服务器，存本地文件，符合 CFA 本地化哲学 |
| Embedding 模型 | **BAAI/bge-small-zh-v1.5** | 开源中文，效果好，本地运行资源小 |
| 关键词提取 | **Jieba** 分词 + LLM 实体提取 | 结合 HOT_CACHE.md 作为白名单 |

#### 落地路线

| 阶段 | 内容 | 预计规模 |
|------|------|---------|
| **Phase 1** | 扫描 MEMORY.md + BOOKMARKS.md，正则提取带 `[标签]` 的内容，清洗为 JSON | ~100 行 Python |
| **Phase 2** | ChromaDB 入库 + Embedding + 关键词提取 | ~150 行 |
| **Phase 3** | 修改 MFLOW 检索广播：KEYWORD_INDEX → ChromaDB → grep_search 三级降级 | ~80 行 |
| **Phase 4** | 写入 Hook：新记忆同时写入文件 + 向量库 | ~100 行 |

#### 与现有系统的关系

```
现有架构：
  用户输入 → KEYWORD_INDEX → grep_search

向量化后：
  用户输入 → 倒排索引（KEYWORD_INDEX，精确）→ ChromaDB（语义联想）→ grep_search（全文兜底）
              ↑ 保留现有能力           ↑ 新增能力            ↑ 保留降级

文件系统不变：MEMORY.md / PROFILE.md / BOOKMARKS.md 照常读写
向量层叠加：_memory/vector_db/ 作为辅助检索通道
```

#### 前提条件

1. **`memory_search` 向量引擎恢复前**：KEYWORD_INDEX 仍是主力，ChromaDB 是增量替代方案，不依赖 QwenPaw 系统底层嵌入服务
2. **首次入库需要一次批量 Embedding**：~1000 条经验的全部向量化，初始加载约 5-10 分钟（本地模型）或 1 分钟（API 模型）
3. **BGE 模型需首次下载**：~30MB，之后本地运行

---

## AI 操作体系 [有效]

### 架构
```
AI Agent → POST /api/ai/action → 后端广播 → 前端 WS handler → handleAIAction → React setter
                                                                           ↓
       GET /api/ai/state ← 后端缓存 ← 前端每2s上报 STATE_SYNC
```

### 工具清单（31个）
- 后端 HTTP 12个：get_status, get_server_time, get_signal_log, get_signal_debug, get_kline, get_intraday, get_indicators, get_multi_period_indicators, search_stock, get_quotes, trigger_scan, get_frontend_state
- 前端 WS Action 19个：switch_stock/period, trigger_resonance, clear/export signals, add/remove watchlist, open/close settings, set_fuquan/resonance_periods/cooldown/backend_mode/webhook_url

### 关键实现细节
- WS handler 中 AI_ACTION 与 SIGNAL_DETECTED 并列处理
- 只有 `backendMode === 'incremental'` 时 AI action 才被前端执行
- 前端 state 上报含：activeSymbol, period, signalLogCount, backendMode, connectionStatus 等

### 文档
- `.ai-tools.md` — 项目根目录，AI 操作参考手册
- `skills/tauri_ai_tools/` — 通用技能

---
