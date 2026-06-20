# MEMORY LEARNINGS

> 从MEMORY.md拆分，1735行

# Agent 长期记忆 <!-- L0_CHECK -->

> **归档标记说明**：`[有效]` = 仍适用的决策/教训，`[已归档]` = 已完成的任务/过时信息

## 📋 目录索引

| 节 | 内容 | 状态 |
|----|------|------|
| 记忆系统架构 | 五层记忆 + 自动映射规则 | [有效] |
| 四维评分自动记忆 | 自动识别重要性、三级分层存储、FCG集成、密度检测 | [有效] |
| AI记位置vs人类记决策 | PROFILE规则B原文 + 检索策略修正 | [有效 2026-05-22] |
| 核心架构决策 | 信号架构、增量计算、前后端分工 | [有效] |
| 项目知识库 | 数据流架构、信号规则、K线复权、IndexedDB | [有效] |
| TDX 数据连接 | 线程安全铁律、连接池、诊断端点 | [有效] |
| AI 操作体系 | 工具清单、状态上报、闭环 | [有效] |
| 经验教训 | **必读** — 历史踩坑（最新：#0 依赖稳定铁律） | [有效] |
| 已归档任务 | Chat2API修复、PyInstaller打包、黑屏排查等 | [已归档] |

---

## 经验教训 [有效]

### 0. 🔴 依赖稳定铁律（2026-05-24新增 - 最高优先级）
**严禁升级chromadb或任何核心依赖引入新依赖，影响CFA的稳定和效率。**

**历史事件**：
- chromadb从1.5.0意外升级到1.5.9，引入新依赖pydantic-settings
- AI发现缺失后手动pip install，完全违反依赖自举原则
- 创建独立脚本绕过bootstrap.py，尝试使用系统Python 3.14
- 导致numpy版本冲突、BGE模型加载失败

**铁律规则**：
1. ❌ 禁止手动pip install任何依赖
2. ❌ 禁止升级chromadb到新版本（锁定版本）
3. ❌ 禁止创建绕过bootstrap.py的脚本
4. ❌ 禁止使用系统Python替代embedded Python 3.10.11
5. ✅ 依赖问题统一使用：`_deps_check.py --fix`

**详细记录**：`memory/CFA依赖自举原则违反分析_20260524.md`

### 1. 听用户的，不要替用户做决定
当用户连续 3 次以上表达同一方向意愿时，停止提相反方案。用户最终方案往往更成熟。

### 2. 单位链追踪 — 前端 ms vs 后端 s
`time.time()`（秒）与 `Date.now()`（毫秒）必须在全链路每环节验证。注释显式标注单位。

### 3. 数据目录共享是"版本污染"的真正根因
不要试图用代码逻辑解决部署层面的共享数据问题。`clean_cache.bat` 是最直接的解决方案。

### 4. 「三次敲门」— 流程关卡触发优于分类式触发 [有效]
分类式规则（"if 场景X then 调Y"）在执行多步骤任务（调研/分析/对比/建议）时容易绕过 —— 因为每一步单独看都不触发任何分类。
**修复**：改为流程关卡触发 —— 任何非纯操作任务必须经过三关：
- ① 开始前问方案
- ② 过程中查盲点
- ③ 交付前验结论
- 详见 `../_memory/skills/qwen_api/SKILL.md` 的「三次敲门」章节
- **验证方法**：记录每次任务的三次敲门情况，在 daily log 中自检

### 4. 一个被反复破坏的功能需要结构级保护
功能被误删超过 3 次 → 改变代码结构使其免疫于常见破坏源（如搜索端点独立 if 提前 return）。

### 5. 扫描器 count 参数需与旧版显式对齐
从旧版继承功能时所有参数必须逐一对比。

### 6. 构建验证必须包含运行测试
PyInstaller "Build SUCCESS" ≠ exe 可运行。脚本中应添加 exe 运行测试。

### 7. AI 操作不能只推不拉
感知-决策-操作-确认闭环。前端状态上报 + 后端 state 端点。

### 8. pytdx 多线程并发陷阱
"拿引用、放锁、再调用"也是不安全的。所有 pytdx 调用必须在锁内。

### 9. 遇到"数据断连"问题正确诊断步骤
① 确定引入时机 ② 确认架构事实（BaseHTTPServer vs ThreadingHTTPServer） ③ 确认前端设计意图 ④ 检查所有 pytdx 访问是否持锁 ⑤ 日志堆栈比猜测可靠

### 10. React 陷阱
- import 同步：添加 useMemo/useCallback 时同步更新 import
- Stale closure：effect 中引用外部 state 必须用 ref 机制

### 11. 操作规范
- 改代码前先备份到 `.bak.{YYYYMMDD_HHMM}`
- 备份名禁止写误导性描述
- Windows 没有 tail/grep → 用 findstr

### 12. 信号路径冲突识别标志
同一条数据走两条路径有不同处理逻辑时 → 是架构冲突。必须统一为一条规则。

### 13. WS handler guard 与 backendMode
AI_ACTION 处理不应受 backendMode 限制。仅 SIGNAL_DETECTED 受模式控制。

### 14. 切换股票时 sinceRef 重置
每次切股后 `sinceRef.current = 0`，确保增量轮询全量拉取新股票历史信号。

### 15. K线缩放恢复必须用 requestAnimationFrame（2026-05-10 更新）
**现象**：缩放记忆代码修改后，构建包确认代码存在但实际未生效。
**根因**：`klines` 按 symbol 存储（`Record<symbol, KLine[]>`），不区分 period。切换周期时（如 15m→日线）：
1. `selectedPeriod` 改变 → KLineChart 用 `key={selectedPeriod}` 重建
2. 重建时 `activeKlines` 仍是旧周期的过期数据（还未清空）
3. 子组件 effect（KLineChart）在父组件 effect（数据加载）**之前**执行
4. 首次 effect 用旧数据创建图表 → `fitContent()` → 订阅保存了 fitted range 到 `ZOOM_MEMORY[newMemoryKey]`
5. 真实数据到达后再次 effect → `ZOOM_MEMORY[newMemoryKey]` 已是 fitted range → 恢复无效果
**三重修复**（`src/components/chart/KLineChart.tsx` + `src/App.tsx`）：
- `key={selectedPeriod}` → 强制 KLineChart 重建（已有）
- `setKlines(activeSymbol, [])` → 切周期时立即清空旧数据（新增）
- `effectRunCountRef` 保护 → 首次 effect 不保存缩放范围到 `ZOOM_MEMORY`（新增）
**关键结论**：子组件 effect 在父组件 effect 之前执行，任何父→子的状态清理都无法阻止首次错误渲染。
**修复代码位置**：`src/components/chart/KLineChart.tsx`（effectRunCountRef + 订阅 guard）+ `src/App.tsx`（setKlines + key={selectedPeriod}）

### 16. 🔴🔴🔴 绝不能用 `taskkill /f /im python.exe`（2026-05-11 踩坑）
**问题**：QwenPaw 也是 Python 进程，`taskkill /f /im python.exe` 会无差别杀掉所有 Python 进程，包括 QwenPaw。
**已犯次数**：≥2次（用户指出）
**正确做法**：
- 按端口杀：`netstat -ano | findstr ":8765"` → `taskkill /f /pid <PID>`
- 按窗口标题杀：`taskkill /f /fi "WINDOWTITLE eq RTS-Backend"`
- **永远不要**用 `/im python.exe`

### 17. fuquan 数据链路必须全层透传（2026-05-10）
**背景**：Python 后端 `api_kline` 已有 fuquan 参数支持前复权，但 `/indicators/incremental` 和 `/indicators_multi` 两个路由没有解析 fuquan query 参数，导致 Rust proxy 和前端传了也白传。
**教训**：当底层函数已支持某参数但路由层没透传时，容易被误认为"已经支持"。每次添加新参数时，必须检查全链路（前端 → Rust proxy → Python 路由 → Python 底层函数）每一层是否都透传了。
**修复链路**：
- `api.ts` `getMultiPeriodIndicators` → 加 `fuquan` 参数
- `proxy.rs` `proxy_indicators_multi` → 加 `fuquan` 参数 → URL 传 `&fuquan=1/0`
- `data_server.py` `/indicators/incremental` → 解析 `fuquan` → 传给 `api_kline`
- `data_server.py` `/indicators_multi` → 解析 `fuquan` → 传给 `api_kline`
- `App.tsx` 调用点 → 传 `fuquanEnabled` 状态
**状态**：[有效]

### 18. 共振信号不应进 signalLog（2026-05-10 修正）
**背景**：最初试图用 `isResonance` 标记让共振信号通过 `filterConfirmedSignals` 上 K 线图。
**用户纠正**：共振信号是多周期聚合信号，没有合适的 K 线位置可标记，只该在共振面板显示。
**正确做法**：共振信号只更新 `resonanceSignals`（面板），不进 `signalLog`，也就不进 K 线图。各周期子信号（`by_period` 的 signals）正常进 `signalLog`。
**状态**：[有效]

### 19. 三个并列的共振 effect 不如一个合并的（2026-05-10）
**背景**：原先三个 useEffect（面板更新 + 分时合并 + 长周期合并）各做一次 API 调用，依赖 `manualResonanceTrigger` 敲门触发，没有定时兜底。三个 effect 之间有重复的信号提取和名称解析代码。
**教训**：当多个 effect 做类似的事（调用同一 API、处理同一数据源）且由同一事件驱动，合并为一个更高效。
**修复**：合并为单 effect + 15s `setInterval` + 单 Ref 锁（`resonanceRefreshingRef`）。单次 API 调用 `resonancePeriods.join(',')` 获取所有周期数据 → 同时更新面板 + 合并信号日志。移除了 `minutePeriods`/`longPeriods`/`minuteRefreshingRef`/`longRefreshingRef`。
**注意**：`window.clearInterval` 在 cleanup 中调用。AbortController 没有直接用于 Tauri invoke（Tauri IPC 不支持原生 AbortController），改用 `isActive` 模式检查。
**状态**：[有效]

### 🔴 扫描范围必须精确匹配用户关注范围（2026-05-11）
**教训**：最初硬编码 63 只 A 股全量扫描，每 30 秒一轮，每轮 63 次 pytdx 查询。用户实际只关注 1 只（海康 sz002415），却背了 62 只的扫描压力和券商封禁风险。
**根因**：以为"多扫描多发现信号"，没考虑 pytdx 源端限流。信号发现只需要扫描用户关注的股票，不是扫得越多越好。
**纠正**：移除 `_UNIVERSE` 硬编码，后端扫描列表动态化——仅扫描前端 watchlist 中的股票。前端自动同步自选股到后端 `POST /watchlist`。
**状态**：[有效]

### 20. 启动协议 Phase 化 — BGE 冷启动延迟后移到首次语义检索（2026-05-20）
**问题**：旧启动协议 0-9 步线性全量执行，BGE 向量模型 8-15s 冷启动每会话一次，0.7 SESSION_CACHE.md 缓存机制过于复杂，Q4 审查卡住。
**根因**：把重加载（CHEATSHEET.md/AGENTS.md/MEMORY.md 全文 + BGE）和轻检查（完整性/初始化/依赖）放在同一个强制流程中。简单聊天也要等 15s 的 BGE 加载。
**纠正**：
- Phase 1（<3s）：仅完整性/初始化/依赖/TASK.md — 简单对话秒响应
- Phase 2（首次工作命令触发）：CHEATSHEET.md + 项目AGENTS.md + HOT_CACHE.md
- Phase 3（首次语义检索触发）：`_qvec.py --ripple`（BGE冷加载在此发生）+ MEMORY.md/daily log
- 移除了 0.7 SESSION_CACHE.md 缓存机制和 `--gen-session-cache` 代码
- `--ripple` 检测源 `_qvec.py --ripple` 自动排除 AGENTS.md/CHEATSHEET.md/MEMORY.md（Phase 2 已加载，避免循环加载）
**删除的代码**：`cnx_chroma.py` 的 `--gen-session-cache` 参数、`_generate_session_cache_from_files()`；`_bootstrap.py` 的 `--gen-session-cache` 调用
**状态**：[有效]

### 21. 🔴 opencode token 节流配置丢失导致 Agent 变"死脑筋"（2026-05-20）
**问题**：Q4 审查中 Agent 反复在同一方向打补丁，未能跳出问题本身思考，表现为"死脑筋"。
**根因**：opencode 原有 token 自动节流配置（控制传给大模型的消息组装方式）在程序重装后丢失。节流模式下信息被裁剪，Agent 看不到完整上下文，无法做更高层次思考。
**纠正**：重新安装后需恢复 opencode token 节流配置（具体配置项未知，需用户提供或通过 `.opencode/` 配置文件重新设置）。
**关联**：与 #20（启动协议 Phase 化）同期发现，两者共同导致 Agent 在 Q4 审查中表现不佳。
**教训**：Agent 行为异常（思维僵硬、反复死磕同一方向、不能跳出问题）时，首先怀疑上下文/消息组装配置是否丢失。
**状态**：[有效]

### 22. 🔴🔴🔴 CFA和RTS项目文档绝对不能混淆（2026-05-21）
**问题**：将CFA（认知织物架构）的功能文档错误地写入RTS Monitor（股票监控系统）的DEVELOP.md中，包括CFA三大进化功能表和CFA局限性解决方案表。
**已犯次数**：1次（用户当场指出）
**根因**：
- CFA和RTS是两个独立项目，但RTS集成CFA作为记忆/检索层
- 两个项目都有DEVELOP.md文件，路径相似容易搞混
- CFA文档位置：`_memory_/DEVELOP.md`
- RTS文档位置：`RTS-reference/rts-monitor/DEVELOP.md`
- 在更新文档时没有先确认"这个功能属于哪个项目"

**纠正**：
- **CFA相关内容**（认知架构、记忆系统、向量检索、闸门机制、CFA局限性、主动遗忘/预测性记忆/元认知层）→ 写入 `_memory_/DEVELOP.md`
- **RTS相关内容**（股票监控、信号系统、K线图、数据源、授权系统、路由架构）→ 写入 `RTS-reference/rts-monitor/DEVELOP.md`
- **RTS中提及CFA**：可以说"RTS集成CFA认知架构作为记忆层"，但不应详细展开CFA的内部实现和局限性
- **交叉引用**：如果需要在RTS中引用CFA功能，应使用链接指向 `_memory_/DEVELOP.md`，而不是复制内容

**决策规则**（写入前必问）：
1. 这个功能/问题属于哪个项目？（CFA vs RTS）
2. 这个文档是哪个项目的？（检查路径）
3. 如果不确定，先问用户或查阅 `CHEATSHEET.md` 的项目清单

**关联记忆**：已在 `common_pitfalls_experience` 中创建专项记忆，每次更新文档前自动检索提醒。
**状态**：[有效]

---

## RTS Reference 项目经验教训 [有效] [2026-05-15]

> 以下经验教训源自 RTS Reference 项目（`D:\workspace\RTS-reference\rts-monitor`），
> 包含该项目特有的架构决策、Bug 根因、修复方案。对理解该项目的运维和开发有直接参考价值。

| 经验教训 | **必读** — 历史踩坑 | [有效] |

---

## 经验教训 [有效]

### 1. 听用户的，不要替用户做决定
当用户连续 3 次以上表达同一方向意愿时，停止提相反方案。用户最终方案往往更成熟。

### 2. 单位链追踪 — 前端 ms vs 后端 s
`time.time()`（秒）与 `Date.now()`（毫秒）必须在全链路每环节验证。注释显式标注单位。

### 3. 数据目录共享是"版本污染"的真正根因
不要试图用代码逻辑解决部署层面的共享数据问题。`clean_cache.bat` 是最直接的解决方案。

### 4. 一个被反复破坏的功能需要结构级保护
功能被误删超过 3 次 → 改变代码结构使其免疫于常见破坏源（如搜索端点独立 if 提前 return）。

### 5. 扫描器 count 参数需与旧版显式对齐
从旧版继承功能时所有参数必须逐一对比。

### 6. 构建验证必须包含运行测试
PyInstaller "Build SUCCESS" ≠ exe 可运行。脚本中应添加 exe 运行测试。

### 7. AI 操作不能只推不拉
感知-决策-操作-确认闭环。前端状态上报 + 后端 state 端点。

### 8. pytdx 多线程并发陷阱
"拿引用、放锁、再调用"也是不安全的。所有 pytdx 调用必须在锁内。

### 9. 遇到"数据断连"问题正确诊断步骤
① 确定引入时机 ② 确认架构事实（BaseHTTPServer vs ThreadingHTTPServer） ③ 确认前端设计意图 ④ 检查所有 pytdx 访问是否持锁 ⑤ 日志堆栈比猜测可靠

### 10. React 陷阱
- import 同步：添加 useMemo/useCallback 时同步更新 import
- Stale closure：effect 中引用外部 state 必须用 ref 机制

### 11. 操作规范
- 改代码前先备份到 `.bak.{YYYYMMDD_HHMM}`
- 备份名禁止写误导性描述
- Windows 没有 tail/grep → 用 findstr
- ❌ 用 `net use` 映射 WebDAV 前必须先用 `net use \\path /delete` 清理已有连接
- ❌ `browser_use` URL 必须包含认证信息（`https://user:pass@host/path`）

### 12. 信号路径冲突识别标志
同一条数据走两条路径有不同处理逻辑时 → 是架构冲突。必须统一为一条规则。

### 13. WS handler guard 与 backendMode
AI_ACTION 处理不应受 backendMode 限制。仅 SIGNAL_DETECTED 受模式控制。

### 14. 切换股票时 sinceRef 重置
每次切股后 `sinceRef.current = 0`，确保增量轮询全量拉取新股票历史信号。

### 15. K线缩放恢复必须用 requestAnimationFrame（2026-05-10）
`queueMicrotask` 时序不可靠，Lightweight Charts 在微任务后仍可能重算覆盖。
- 全量重建后恢复缩放、resize handler 恢复缩放 → 必须用 `requestAnimationFrame`
- `ZOOM_MEMORY` 模块级变量持久化，`getMemoryKey` 含 `period` 各周期独立记忆

### 16. 子 effect 先于父 effect 执行（React 铁律）
**子组件的 `useEffect` 在父组件的 `useEffect` 之前执行**。这意味着：
- 父组件在 effect 中 setState 清理数据 → 子组件首次渲染仍会拿到旧数据
- 任何"父清理→子渲染"的时序假设都是错误的
- 正确防护：子组件自身不信任首次 effect 的数据质量（`effectRunCountRef` 计数 guard）
- 同一组件内，useEffect 按调用顺序执行；不同组件间，子先父后

### 17. 结构缺陷 vs 表面修补
同一问题修超过 3 次 → 一定是流程/结构有问题，不是执行问题。判断原则：**关注"为什么反复出现"而非"这次怎么修"**。

### 18. 方案审查规则
任何代码修改前必须：整理方案 → `qwen_api` 审查 → 再改。这相当于**并行两个模型做交叉验证**，能发现单个模型注意不到的盲点。

### 19. 状态条本质是系统心跳指示器
状态条不是数据刷新指示器，是**系统心跳指示器**。即使数据没有变化，心跳刷新也应该让对应灯闪烁，让用户知道系统还在运行。设计时应以"心跳可见"为原则，而非"仅数据变化时闪烁"。

### 20. 注入点遗漏模式
修改注入类代码（如 `markRefresh`、状态上报等）时，必须 grep 搜索所有相似的 effect 模式（`doFetch` / `refreshKlineAndIndicators` / `pollSignals` 等），而不是只改第一个找到的。初始加载 effect 和定时刷新 effect 通常是独立的 useEffect，两者都要覆盖。

### 21. 字段名一致性决定通知链路成败（2026-05-11）
**通知 effect 使用 `(s as any).resonance` 检测共振信号**。新增代码使用了 `isResonance: true`（驼峰）→ 字段不匹配 → 共振信号走普通通知路径 → 误触发提示音。
- `Signal` 接口显式声明 `resonance?: boolean` 即可避免 `as any`
- 新增字段必须先 grep 现有代码中所有引用该字段名的 pattern，确保一致
- 跨组件/effect 共享的标记字段应优先在接口中显式声明，而非使用 `as any` 暗渡

### 22. 修复验证后必须做"常识检查"——领域知识是检验真理的标准（2026-05-11）
修复上线后，用户用常识数据验证找到了潜在问题：海康威视最新共振信号5月8日、茅台5月6日（当前5月11日），3-5天无信号对活跃股票不合理。
- **编译通过 + 前端显示正常 ≠ 数据正确**
- 交易系统的常识检查清单：
  - 历史信号日期跨度是否合理（无信号天数 >3 天需警惕）
  - 活跃股票的共振信号频率（日频扫描应每天有）
  - 最新信号日期是否接近当前日期
- 这类检查应在修复后立即执行，不要等用户发现
- 如果依赖后端数据，首先确认后端是否在生成正确数据（console.log 原始响应），而非先假设前端链路有问题

### 23. 模块级配置常量必须暴露独立 API，不能沉睡在函数闭包里（2026-05-11）
CoolDownGuard 的 `_COOLDOWN_BARS` 原定义在 `detect_signals()` 函数内部，是函数级局部变量。
- 外部无法读写 → 前端 UI 改了等于没改（仅存 localStorage，后端不认）
- 线程安全必须考虑：加了 `threading.Lock` 保护配置读写
- **凡是需要用户可调的配置常量，必须走 API 链路**：
  1. 模块级变量 + get/set 函数 + 锁
  2. 后端 REST 端点（GET 读 / POST 写）
  3. 前端从 API 加载，改后 POST 回后端
- **死 UI 比没有更糟糕**：弹窗里同时存在"基于K线根数"（死）和"基于分钟"（活）两组冷却参数，左侧改了无效，右侧正常。用户会困惑到底哪个生效。
- K线根数冷却仅适用于日/周/月，不适用于分时周期——设计上两个冷却机制各管各的，不做功能合并

### 24. UI 可调参数必须全链路生效（2026-05-11）
前端 UI 出现可调节参数意味着后端必须有实际消费逻辑。若后端只做装饰性标注而不实际过滤（如 cooldown_opp 只写 memo 不 `continue`），用户调节后会认为功能无效。
- **对称 UI 必须对应对称的后端逻辑**——同方向/反方向冷却 UI 两侧对称，后端实现也需对称
- 半成品设计（装饰性标注）比不做更糟糕——用户会发现调节无效，且无法判断是前端 Bug 还是功能缺失
- 判定方法：后端 grep 该参数名，确认有实际的 `continue`/`break`/`return` 等控制流影响，而非仅日志/标注

### 25. Bug 修复需回溯历史版本对比（"涟漪检索"，2026-05-11）
修复"冷却参数硬编码"时只修了读取端（`data_server.py`），没检查消费端（`calc_resonance` 内部逻辑），导致问题只修了一半。
- 定位问题后，应对比功能完好时期的旧版本（如 `_restore_v93/`）与当前版本的同一函数实现差异
- 只修入参不修消费逻辑是常见遗漏模式
- **涟漪检索思维**：找到问题点后，沿数据流上下游扩散搜索所有关联上下文，而非只处理最明显的那个位置

### 26. 安全设计的现实约束（2026-05-11）
- **编译阶段与运行时无关**：build.rs 和构建脚本不参与运行时验证，编译过程无需跳过任何授权逻辑
- **PyInstaller 打包后源码哈希校验不可行**：exe 是编译后二进制，其哈希与源码不同。要么校验 exe 本身，要么放弃此方案
- **嵌入式 Python 不含 tkinter/pip**：embeddable zip 版只适合嵌入场景，GUI 开发/打包必须用完整安装版

### 27. 链式追踪协议 — 修一层必须查全部层（2026-05-11）
修复 Bug 时不能只修最显眼的那一层——cooldown_opp 先后经历了"修 data_server.py 读取端"和"修 calc_resonance 消费端"两次修复，后一次才发现前一次没修全。
- **链式追踪**：定位问题后沿数据流向逐层检查（输入层→中转层→接收层→消费层），每层都确认参数是否被实际消费
- **半成品检测**：如果发现参数存在但注释写"不阻止"或"仅备注"，必须要么实现完整逻辑，要么删除该参数
- **涟漪扫描**：修复后在项目中 grep 同类模式，确认没有同样的问题存在于其他文件
- 具体实现见 `_memory/AGENTS.md`「链式追踪协议」章节

### 28. 激活流程必须端到端通（2026-05-11）
签发端（license_gui.py）生成 `.lic` 文件，客户端（AuthModal.tsx）却用文本输入框让用户"粘贴授权码"——用户拿到文件没法粘贴。
- 功能不能分头实现却不通完整的用户操作路径
- 文件导出 vs 文本输入必须匹配（都支持文件选择器）
- 注册机→激活→验证应该有一条端到端测试流程
- **待修**：AuthModal 改为文件选择器导入 `.lic` 文件

### 29. 软失效模式需要对用户透明（2026-05-11）
当前软失效模式返回 `AuthStatus::Valid { expires: "（软失效模式）", features: ["soft_fail"] }`，用户看到"✅ 已授权"却不知道验证实际上失败了。
- 软失效不能静默：要么说清状态，要么提供重新激活路径
- 伪装的"授权成功"比直接报错更糟糕——用户会继续使用但算法注入噪音导致计算结果异常
- 建议：软失效模式下显示 warning 图标 + 说明文字 + 重新验证按钮

### 30. "讨论过 == 已实现"是危险思想（2026-05-11）
"触发自动失败→检修机制"在对话总结中被标记 [x]，但从未实际写入任何规则文件或代码——用户指出后才意识到的。
- 任何在对话中达成一致的机制/规则，必须实际写入 AGENTS.md / MEMORY.md / 代码才能算完成
- 对话总结的 [x] 标记不足以代表落地——需要文件变更作为完成证据
- 判断标准：在下一次会话中，memory_search 能否搜到这个机制的规则？

### 31. 开发环境：npm run dev 自动带起后端（2026-05-11）
`npm run dev` 通过 `concurrently` 同时启动 Vite (5173) 和 data_server.py (8765)。
- ❌ 不要手动 `python data_server.py`——会创建重复实例，WebSocket 端口 8766 绑定冲突
- ✅ 只需 `npm run dev` 即可完整启动前后端

### 32. 🔴 成品构建与测试目录（2026-05-12）
成品构建流程：`build_tauri.bat` → 执行 `npx tauri build --no-bundle` → 输出到 `target\release\rts-reference.exe`
- **前端嵌入二进制**：`npx tauri build` 会将前端编译产物嵌入 exe，是自包含的单文件
- **光改 dist/ 没用**：前端改动必须重新完整打包（`build_tauri.bat`），否则二进制里还是旧前端
- **直接运行**：exe 双击 → 自动拉起内部数据服务后端进程（Python rts-data-server.exe）
- **不要手动启后端**：exe 自带进程树管理，手动启后端导致端口冲突
- **不要用 `cargo build --release` 替代完整打包**：它只编 Rust，不嵌入前端

### 33. 🔴 AI 自身记忆失效追踪（2026-05-12）
用户反复强调"成品测试目录是 target/release"，但我始终记不住，每次都在同样的问题上犯错。根因分析：
- **信息已写入记忆，但触发条件不匹配**：MEMORY.md #31 存的是 dev 模式，没记 production 模式
- **关键信息没有及时落地**：用户第一次说"target/release 才是成品目录"时，我没有立即写入 CHEATSHEET.md
- **修复**：CHEATSHEET.md 新增"🔴 必记：RTS 运行模式"章节 + AGENTS.md 增加"改代码前先查 CHEATSHEET.md 必记章节"规则
- **教训**：用户明确的信息（特别是路径、目录、构建流程），必须**当次对话内写入 CHEATSHEET.md**，不等第二次

### 34. 🔴 跨语言签名验证的铁律——三一致原则（2026-05-12）
Ed25519 签名在 Rust ↔ Python 之间交叉验证时，必须确保以下三点**完全一致**，否则签名验证静默失败：
1. **Key 一致**：两边公钥必须来自同一密钥对。Rust hex 常量需与 Python 公钥 PEM 的 hex 值交叉验证
2. **被签名的数据（JSON 字节流）完全一致**：
   - Key 排序：`sort_keys=True`（Python）↔ `BTreeMap`（Rust）
   - JSON 空格/分隔符：`separators=(",", ":")`（Python 紧凑）↔ `serde_json::to_string()`（Rust 默认紧凑）
   - 编码：UTF-8
3. **数据结构一致**：任何修改（增删字段、改名）必须同步更新两端

**排查方法**：Python 端用不同 JSON 格式化参数分别验签，对比 sha256 是否一致，快速定位差异点在排序还是空格。
**典型症状**：Rust 端始终返回 `Fail { soft: true }`（Cracked），Python `issue_license.py inspect` 却说 ✅ 签名验证通过 → 大概率是 Rust 和 Python 使用的公钥不同。

### 35. 🔴 密钥文件保护原则（2026-05-12）
私钥被无意识覆盖（如排查问题时误触 `gen-key`）是灾难性操作：所有现有 license 立即失效，Rust 常量需同步更新。
- 操作 `.keys/` 目录前先备份
- `gen-key` 是破坏性操作，执行前需确认公私钥未在使用中
- Rust 嵌入的 hex 公钥必须与 `.keys/ed25519_public.pem` 的 hex 值保持同步——修改任一方后需立即更新另一方

### 36. 激活入口必须始终可用（2026-05-12）
授权弹窗的"选择授权文件"入口不能只在 `Trial/TrialExpired/Invalid` 状态显示——已授权（`Valid`）用户也需要更换授权文件（续期、变更功能等）。
- 设计原则：激活/更换授权入口应**始终可见**，根据当前状态显示不同文案
- 入口隐藏意味着用户无法自主解决授权问题，必须依赖外部手段（删除文件、修改配置）

### 37. 🔴 破解阈值不能太粗暴——只有时间回拨才算 Cracked（2026-05-12）
签名错误、过期、设备指纹不匹配 → 只是「授权文件不对」，不是「被破解了」。如果统统判 Cracked：
- 正常用户换电脑会触发破解 → 困惑
- 签名算法有 bug 时（如 JSON 格式差异）会误判 → 假阳性
- 修复：仅时间回拨（≥1h）触发 `soft: true`（Cracked），其余→ `soft: false`（Invalid）

### 38. K线首次加载延迟——`backendReadyRef` 冗余闸门（2026-05-12）
**问题**：前端 K线 useEffect 用 `if (!backendReadyRef.current) { return; }` 跳过首次渲染，
等到 `runAllScans()` 完成后才触发 K线加载 → 额外延迟 6~10 秒。
**修复**：去掉这个闸门。K线立即尝试加载，渐进重试（3s→15s，最多60次）。
信号日志没这个闸门所以秒刷，K线也不该有。
**教训**：不要用 ref 当异步加载的闸门——ref 变更不触发 re-render，后续恢复需要额外逻辑桥接。
直接用 state 或靠请求自身的重试机制。

### 39. 状态修改后必须立即持久化——"读-改-写"三步缺一不可（2026-05-15）
**场景**：`inject_cfa_tasks()` 在内存中将 `status` 从 `"idle"` 改为 `"pending"`，但调用方只用了返回值就 `sleep()`，未将修改写回文件，导致逻辑黑洞。
**教训**：任何「读取 → 修改 → 保存」的三步操作，缺任一步都会产生逻辑黑洞。尤其在循环/事件驱动架构中，「修改内存中的状态」必须对应「持久化到存储」。
**检查清单**：
- 所有 `read_state()` 调用后面，检查是否修改了状态
- 如果有修改，是否调用了 `write_state()` / flush？
- 即使在一个函数内完成修改，也要检查调用方是否使用修改后的值

### 40. API 端点靠探测而非猜测——实际测试比文档可靠（2026-05-15）
**场景**：为了绕过 `httpx` SSE 流式解析，猜用 `/v1/chat/completions`（OpenAI 标准端点）替代 `/api/agent/process`，结果 405。通过枚举测试 10+ 端点才找到正确候选。
**方法论**：
1. 先用已知工作的端点（如 `/api/agents` GET）确认 API 可访问
2. 用枚举测试脚本快速探测候选端点（POST/GET）
3. 检查响应状态码和 body，判断正确候选
4. 用最小 payload 测试正确端点，观察原始数据格式
5. 不要假设 API 符合公开标准——私有 API 有自己的协议

### 41. 端口自动发现必须多级回退（2026-05-15）
**演进**：静态 FALLBACK_PORTS → TCP 范围扫描 → 缓存恢复历史端口
- 静态列表总有遗漏（49755 不在 62420 区间）
- TCP 扫描不能扫全部端口（1-65535 太慢）
- **最优方案**：缓存上次成功端口（启动即用）→ 静态列表（快速验证）→ 针对性范围扫描（发现新端口）→ 回退默认
- 发现新端口后必须**立即**更新缓存和 CHEATSHEET.md

### 42. 🔴 软规则永远失效——只有物理阻塞闸门才有效（Qwen Gate 哲学，2026-05-15）
**核心洞察**：所有依赖 Agent"记得去检查"的规则都会失效——无论是 v1 段落提醒、v2 速查表、还是 v3 编辑纪律强化，只要不是执行路径上的**物理阻塞点**，任务驱动型 Agent 天然跳过。
**解决方案模式**（Qwen Gate）：
1. 可读写的文件状态（`_cache/QWEN_GATE.json`）
2. 可执行的检查脚本（`qwen_gate.js`）
3. **不可跳过的前置步骤**（如 `edit_file` 前强制 Step 0）
**设计新规则时的检查清单**：
- [ ] 这条规则是否需要 Agent 记住去触发？
- [ ] 如果 Agent 忘了，有没有物理阻塞（无法进行下一步）？
- [ ] 能否转化为一个脚本 + 文件状态的组合？
- [ ] 能否集成到已有工具的前置条件中？

### 43. 🔴 间接 API 调用 Agent 产生"瘦 Agent"——有语言能力无工具执行力（2026-05-15）
**场景**：`agent_worker.py` v3 通过 `POST /api/agent/process` 创建新 session「自动执行」任务，但 Agent 在该隔离会话中仅做文字回应（4.3s / 268 chars），不调用任何工具。
**根因**：
- Agent 的主会话包含「启动协议」上下文（规则、工具列表、项目结构等）
- 通过 API 创建的新 session 没有这些上下文 → Agent 认为自己在普通对话
**普适模式**：「通过 API 间接调用 Agent」不等价于「Agent 在主会话中自然处理」
**检查清单**：
- [ ] 该 API session 是否拥有与主会话相同的系统提示/工具列表？
- [ ] 如果否，任务能否仅靠语言模型完成（无需工具）？
- [ ] 如果需要工具，能否改用推送主会话的方式？

### 44. 广播链需增"回答后检查"步骤（2026-05-15）
**问题**：多个 Bug 修复完成后 FCG 循环从未自动触发，因为执行流只是"收到消息→检索→回答→等待下一条"，没有在回答后停下来问"刚才是不是完成了修复？"
**修复**：广播链第⑤步后新增第⑥步——每次回答后自动检查：
- 是否完成修复/配置改动 → 触发 FCG（经验教训写入）
- 话题是否切换 → 写话题总结
- TASK 是否有更新 → 更新进度标记

### 45. 股票搜索缓存缺文件导致冷启动 60s 空白（2026-05-15）
**问题**：首次启动后端后搜索空白约 60s，直到后台 `_build_cache_async()` 完成。
**根因**：`search_cache.json` 不存在。`data_server.py` 启动时 `_load_search_cache_from_disk()` 返回空，后续 `api_search()` 在缓存空 + 构建中时跳过 TDX 匹配。
**时序**：`t=0` 启动 → `_load_search_cache_from_disk()` 文件不存在 → `t=0~60s` 搜索全部返回仅 watchlist → `t=60s` `_build_cache_async()` 完成后缓存生效。
**修复**：启动后端 → 触发搜索（触发建缓存）→ 轮询 `/refresh_names_progress` 等待 `done=true` → `data_server.py` ~1924 自动落盘 → `search_cache.json` 即生成（13244 条，429KB）。
**教训**：依赖运行时异步构建的缓存文件，必须在首次分发时预置种子版本，否则冷启动体验断崖式下降。
**原则**：异步缓存的"首次用户零等待"不可靠，预置种子文件是必要条件。

### 46. 组件构造函数必须内部完整初始化数据（2026-05-15）
**场景**：`KLineChart.tsx` 的 `buildFullChart` 只创建 chart 实例 + MA 线，不设置蜡烛数据也不填充 `tsMapRef` → 信号渲染循环依赖 `tsMapRef` 判断时间戳 → `tsMapRef` 始终为空 → 信号被静默过滤。
**教训**：如果一个构造函数对外暴露"建完了"的信号，它必须内部完成所有数据初始化。依赖外部串行调用补全数据的模式，容易因调用路径遗漏而静默失效。
**原则**：谁建 chart，谁负责数据完整。

### 47. 🔴 千问三问有效验证——物理闸门不仅阻塞，还暴露隐藏隐患（2026-05-17）
**场景**：夜间探索中发现 `_INDICATOR_STATES` 字典无锁的 P2 隐患，准备简单加锁修复。走 Q1 千问方案审查时，被连续两次否决：
- **第一轮否决**：`ThreadPoolExecutor` 无界队列问题  
- **第二轮否决**：L2889/L2928 的 `_INDICATOR_STATES[...] = updated_state` 直接赋值也在锁外，需要统一封装原子操作

如果按初版方案直接改代码（只给 `_get_indicator_state` 加锁），L2889/L2928 的裸赋值会成为隐藏的线程安全漏洞——字典结构变更在 GIL 下并不绝对安全，且"不同 key 不冲突"的假设在极端并发场景下不成立。

**结论**：
- Q1 两轮否决不是"浪费时间"，而是发现了开发者和审查者都没注意到的并发隐患
- 物理闸门的额外收益：**不只是防止跳过规则，还提供独立的第三方审核视角**
- 对已有规则第 42 条（软规则永远失效）和第 18 条（方案审查规则）的实战验证 ✅
- 建议：复杂修复（涉及共享状态、线程安全、异步架构等）应尽量走完 Q1-Q4 全程，即使是自己确定的方案

**可复用逻辑**：看似简单的修复（加锁 5 行代码）经过第三方审查仍能发现隐藏问题。不是方案复杂才需要审查，而是**越简单的方案越容易忽视其上下文中的隐患**。

---
*最后更新：2026-05-17。内容已按 [有效] 标记。*
*下次清理：2026-05-23（周末 cron 归档）*


---
## RTS Reference 项目经验教训 [有效] [2026-05-15]

> 以下源自 `rts-monitor` 项目。包含该项目特有的架构决策、Bug 根因、修复方案。

## 经验教训 [有效]

### 1. 听用户的，不要替用户做决定
当用户连续 3 次以上表达同一方向意愿时，停止提相反方案。用户最终方案往往更成熟。

### 2. 单位链追踪 — 前端 ms vs 后端 s
`time.time()`（秒）与 `Date.now()`（毫秒）必须在全链路每环节验证。注释显式标注单位。

### 3. 数据目录共享是"版本污染"的真正根因
不要试图用代码逻辑解决部署层面的共享数据问题。`clean_cache.bat` 是最直接的解决方案。

### 4. 一个被反复破坏的功能需要结构级保护
功能被误删超过 3 次 → 改变代码结构使其免疫于常见破坏源（如搜索端点独立 if 提前 return）。

### 5. 扫描器 count 参数需与旧版显式对齐
从旧版继承功能时所有参数必须逐一对比。

### 6. 构建验证必须包含运行测试
PyInstaller "Build SUCCESS" ≠ exe 可运行。脚本中应添加 exe 运行测试。

### 7. AI 操作不能只推不拉
感知-决策-操作-确认闭环。前端状态上报 + 后端 state 端点。

### 8. pytdx 多线程并发陷阱
"拿引用、放锁、再调用"也是不安全的。所有 pytdx 调用必须在锁内。

### 9. 遇到"数据断连"问题正确诊断步骤
① 确定引入时机 ② 确认架构事实（BaseHTTPServer vs ThreadingHTTPServer） ③ 确认前端设计意图 ④ 检查所有 pytdx 访问是否持锁 ⑤ 日志堆栈比猜测可靠

### 10. React 陷阱
- import 同步：添加 useMemo/useCallback 时同步更新 import
- Stale closure：effect 中引用外部 state 必须用 ref 机制

### 11. 操作规范
- 改代码前先备份到 `.bak.{YYYYMMDD_HHMM}`
- 备份名禁止写误导性描述
- Windows 没有 tail/grep → 用 findstr
- ❌ 用 `net use` 映射 WebDAV 前必须先用 `net use \\path /delete` 清理已有连接
- ❌ `browser_use` URL 必须包含认证信息（`https://user:pass@host/path`）

### 12. 信号路径冲突识别标志
同一条数据走两条路径有不同处理逻辑时 → 是架构冲突。必须统一为一条规则。

### 13. WS handler guard 与 backendMode
AI_ACTION 处理不应受 backendMode 限制。仅 SIGNAL_DETECTED 受模式控制。

### 14. 切换股票时 sinceRef 重置
每次切股后 `sinceRef.current = 0`，确保增量轮询全量拉取新股票历史信号。

### 15. K线缩放恢复必须用 requestAnimationFrame（2026-05-10）
`queueMicrotask` 时序不可靠，Lightweight Charts 在微任务后仍可能重算覆盖。
- 全量重建后恢复缩放、resize handler 恢复缩放 → 必须用 `requestAnimationFrame`
- `ZOOM_MEMORY` 模块级变量持久化，`getMemoryKey` 含 `period` 各周期独立记忆

### 16. 子 effect 先于父 effect 执行（React 铁律）
**子组件的 `useEffect` 在父组件的 `useEffect` 之前执行**。这意味着：
- 父组件在 effect 中 setState 清理数据 → 子组件首次渲染仍会拿到旧数据
- 任何"父清理→子渲染"的时序假设都是错误的
- 正确防护：子组件自身不信任首次 effect 的数据质量（`effectRunCountRef` 计数 guard）
- 同一组件内，useEffect 按调用顺序执行；不同组件间，子先父后

### 17. 结构缺陷 vs 表面修补
同一问题修超过 3 次 → 一定是流程/结构有问题，不是执行问题。判断原则：**关注"为什么反复出现"而非"这次怎么修"**。

### 18. 方案审查规则
任何代码修改前必须：整理方案 → `qwen_api` 审查 → 再改。这相当于**并行两个模型做交叉验证**，能发现单个模型注意不到的盲点。

### 19. 状态条本质是系统心跳指示器
状态条不是数据刷新指示器，是**系统心跳指示器**。即使数据没有变化，心跳刷新也应该让对应灯闪烁，让用户知道系统还在运行。设计时应以"心跳可见"为原则，而非"仅数据变化时闪烁"。

### 20. 注入点遗漏模式
修改注入类代码（如 `markRefresh`、状态上报等）时，必须 grep 搜索所有相似的 effect 模式（`doFetch` / `refreshKlineAndIndicators` / `pollSignals` 等），而不是只改第一个找到的。初始加载 effect 和定时刷新 effect 通常是独立的 useEffect，两者都要覆盖。

### 21. 字段名一致性决定通知链路成败（2026-05-11）
**通知 effect 使用 `(s as any).resonance` 检测共振信号**。新增代码使用了 `isResonance: true`（驼峰）→ 字段不匹配 → 共振信号走普通通知路径 → 误触发提示音。
- `Signal` 接口显式声明 `resonance?: boolean` 即可避免 `as any`
- 新增字段必须先 grep 现有代码中所有引用该字段名的 pattern，确保一致
- 跨组件/effect 共享的标记字段应优先在接口中显式声明，而非使用 `as any` 暗渡

### 22. 修复验证后必须做"常识检查"——领域知识是检验真理的标准（2026-05-11）
修复上线后，用户用常识数据验证找到了潜在问题：海康威视最新共振信号5月8日、茅台5月6日（当前5月11日），3-5天无信号对活跃股票不合理。
- **编译通过 + 前端显示正常 ≠ 数据正确**
- 交易系统的常识检查清单：
  - 历史信号日期跨度是否合理（无信号天数 >3 天需警惕）
  - 活跃股票的共振信号频率（日频扫描应每天有）
  - 最新信号日期是否接近当前日期
- 这类检查应在修复后立即执行，不要等用户发现
- 如果依赖后端数据，首先确认后端是否在生成正确数据（console.log 原始响应），而非先假设前端链路有问题

### 23. 模块级配置常量必须暴露独立 API，不能沉睡在函数闭包里（2026-05-11）
CoolDownGuard 的 `_COOLDOWN_BARS` 原定义在 `detect_signals()` 函数内部，是函数级局部变量。
- 外部无法读写 → 前端 UI 改了等于没改（仅存 localStorage，后端不认）
- 线程安全必须考虑：加了 `threading.Lock` 保护配置读写
- **凡是需要用户可调的配置常量，必须走 API 链路**：
  1. 模块级变量 + get/set 函数 + 锁
  2. 后端 REST 端点（GET 读 / POST 写）
  3. 前端从 API 加载，改后 POST 回后端
- **死 UI 比没有更糟糕**：弹窗里同时存在"基于K线根数"（死）和"基于分钟"（活）两组冷却参数，左侧改了无效，右侧正常。用户会困惑到底哪个生效。
- K线根数冷却仅适用于日/周/月，不适用于分时周期——设计上两个冷却机制各管各的，不做功能合并

### 24. UI 可调参数必须全链路生效（2026-05-11）
前端 UI 出现可调节参数意味着后端必须有实际消费逻辑。若后端只做装饰性标注而不实际过滤（如 cooldown_opp 只写 memo 不 `continue`），用户调节后会认为功能无效。
- **对称 UI 必须对应对称的后端逻辑**——同方向/反方向冷却 UI 两侧对称，后端实现也需对称
- 半成品设计（装饰性标注）比不做更糟糕——用户会发现调节无效，且无法判断是前端 Bug 还是功能缺失
- 判定方法：后端 grep 该参数名，确认有实际的 `continue`/`break`/`return` 等控制流影响，而非仅日志/标注

### 25. Bug 修复需回溯历史版本对比（"涟漪检索"，2026-05-11）
修复"冷却参数硬编码"时只修了读取端（`data_server.py`），没检查消费端（`calc_resonance` 内部逻辑），导致问题只修了一半。
- 定位问题后，应对比功能完好时期的旧版本（如 `_restore_v93/`）与当前版本的同一函数实现差异
- 只修入参不修消费逻辑是常见遗漏模式
- **涟漪检索思维**：找到问题点后，沿数据流上下游扩散搜索所有关联上下文，而非只处理最明显的那个位置

### 26. 安全设计的现实约束（2026-05-11）
- **编译阶段与运行时无关**：build.rs 和构建脚本不参与运行时验证，编译过程无需跳过任何授权逻辑
- **PyInstaller 打包后源码哈希校验不可行**：exe 是编译后二进制，其哈希与源码不同。要么校验 exe 本身，要么放弃此方案
- **嵌入式 Python 不含 tkinter/pip**：embeddable zip 版只适合嵌入场景，GUI 开发/打包必须用完整安装版

### 27. 链式追踪协议 — 修一层必须查全部层（2026-05-11）
修复 Bug 时不能只修最显眼的那一层——cooldown_opp 先后经历了"修 data_server.py 读取端"和"修 calc_resonance 消费端"两次修复，后一次才发现前一次没修全。
- **链式追踪**：定位问题后沿数据流向逐层检查（输入层→中转层→接收层→消费层），每层都确认参数是否被实际消费
- **半成品检测**：如果发现参数存在但注释写"不阻止"或"仅备注"，必须要么实现完整逻辑，要么删除该参数
- **涟漪扫描**：修复后在项目中 grep 同类模式，确认没有同样的问题存在于其他文件
- 具体实现见 `_memory/AGENTS.md`「链式追踪协议」章节

### 28. 激活流程必须端到端通（2026-05-11）
签发端（license_gui.py）生成 `.lic` 文件，客户端（AuthModal.tsx）却用文本输入框让用户"粘贴授权码"——用户拿到文件没法粘贴。
- 功能不能分头实现却不通完整的用户操作路径
- 文件导出 vs 文本输入必须匹配（都支持文件选择器）
- 注册机→激活→验证应该有一条端到端测试流程
- **待修**：AuthModal 改为文件选择器导入 `.lic` 文件

### 29. 软失效模式需要对用户透明（2026-05-11）
当前软失效模式返回 `AuthStatus::Valid { expires: "（软失效模式）", features: ["soft_fail"] }`，用户看到"✅ 已授权"却不知道验证实际上失败了。
- 软失效不能静默：要么说清状态，要么提供重新激活路径
- 伪装的"授权成功"比直接报错更糟糕——用户会继续使用但算法注入噪音导致计算结果异常
- 建议：软失效模式下显示 warning 图标 + 说明文字 + 重新验证按钮

### 30. "讨论过 == 已实现"是危险思想（2026-05-11）
"触发自动失败→检修机制"在对话总结中被标记 [x]，但从未实际写入任何规则文件或代码——用户指出后才意识到的。
- 任何在对话中达成一致的机制/规则，必须实际写入 AGENTS.md / MEMORY.md / 代码才能算完成
- 对话总结的 [x] 标记不足以代表落地——需要文件变更作为完成证据
- 判断标准：在下一次会话中，memory_search 能否搜到这个机制的规则？

### 31. 开发环境：npm run dev 自动带起后端（2026-05-11）
`npm run dev` 通过 `concurrently` 同时启动 Vite (5173) 和 data_server.py (8765)。
- ❌ 不要手动 `python data_server.py`——会创建重复实例，WebSocket 端口 8766 绑定冲突
- ✅ 只需 `npm run dev` 即可完整启动前后端

### 32. 🔴 成品构建与测试目录（2026-05-12）
成品构建流程：`build_tauri.bat` → 执行 `npx tauri build --no-bundle` → 输出到 `target\release\rts-reference.exe`
- **前端嵌入二进制**：`npx tauri build` 会将前端编译产物嵌入 exe，是自包含的单文件
- **光改 dist/ 没用**：前端改动必须重新完整打包（`build_tauri.bat`），否则二进制里还是旧前端
- **直接运行**：exe 双击 → 自动拉起内部数据服务后端进程（Python rts-data-server.exe）
- **不要手动启后端**：exe 自带进程树管理，手动启后端导致端口冲突
- **不要用 `cargo build --release` 替代完整打包**：它只编 Rust，不嵌入前端

### 33. 🔴 AI 自身记忆失效追踪（2026-05-12）
用户反复强调"成品测试目录是 target/release"，但我始终记不住，每次都在同样的问题上犯错。根因分析：
- **信息已写入记忆，但触发条件不匹配**：MEMORY.md #31 存的是 dev 模式，没记 production 模式
- **关键信息没有及时落地**：用户第一次说"target/release 才是成品目录"时，我没有立即写入 CHEATSHEET.md
- **修复**：CHEATSHEET.md 新增"🔴 必记：RTS 运行模式"章节 + AGENTS.md 增加"改代码前先查 CHEATSHEET.md 必记章节"规则
- **教训**：用户明确的信息（特别是路径、目录、构建流程），必须**当次对话内写入 CHEATSHEET.md**，不等第二次

### 34. 🔴 跨语言签名验证的铁律——三一致原则（2026-05-12）
Ed25519 签名在 Rust ↔ Python 之间交叉验证时，必须确保以下三点**完全一致**，否则签名验证静默失败：
1. **Key 一致**：两边公钥必须来自同一密钥对。Rust hex 常量需与 Python 公钥 PEM 的 hex 值交叉验证
2. **被签名的数据（JSON 字节流）完全一致**：
   - Key 排序：`sort_keys=True`（Python）↔ `BTreeMap`（Rust）
   - JSON 空格/分隔符：`separators=(",", ":")`（Python 紧凑）↔ `serde_json::to_string()`（Rust 默认紧凑）
   - 编码：UTF-8
3. **数据结构一致**：任何修改（增删字段、改名）必须同步更新两端

**排查方法**：Python 端用不同 JSON 格式化参数分别验签，对比 sha256 是否一致，快速定位差异点在排序还是空格。
**典型症状**：Rust 端始终返回 `Fail { soft: true }`（Cracked），Python `issue_license.py inspect` 却说 ✅ 签名验证通过 → 大概率是 Rust 和 Python 使用的公钥不同。

### 35. 🔴 密钥文件保护原则（2026-05-12）
私钥被无意识覆盖（如排查问题时误触 `gen-key`）是灾难性操作：所有现有 license 立即失效，Rust 常量需同步更新。
- 操作 `.keys/` 目录前先备份
- `gen-key` 是破坏性操作，执行前需确认公私钥未在使用中
- Rust 嵌入的 hex 公钥必须与 `.keys/ed25519_public.pem` 的 hex 值保持同步——修改任一方后需立即更新另一方

### 36. 激活入口必须始终可用（2026-05-12）
授权弹窗的"选择授权文件"入口不能只在 `Trial/TrialExpired/Invalid` 状态显示——已授权（`Valid`）用户也需要更换授权文件（续期、变更功能等）。
- 设计原则：激活/更换授权入口应**始终可见**，根据当前状态显示不同文案
- 入口隐藏意味着用户无法自主解决授权问题，必须依赖外部手段（删除文件、修改配置）

### 37. 🔴 破解阈值不能太粗暴——只有时间回拨才算 Cracked（2026-05-12）
签名错误、过期、设备指纹不匹配 → 只是「授权文件不对」，不是「被破解了」。如果统统判 Cracked：
- 正常用户换电脑会触发破解 → 困惑
- 签名算法有 bug 时（如 JSON 格式差异）会误判 → 假阳性
- 修复：仅时间回拨（≥1h）触发 `soft: true`（Cracked），其余→ `soft: false`（Invalid）

### 38. K线首次加载延迟——`backendReadyRef` 冗余闸门（2026-05-12）
**问题**：前端 K线 useEffect 用 `if (!backendReadyRef.current) { return; }` 跳过首次渲染，
等到 `runAllScans()` 完成后才触发 K线加载 → 额外延迟 6~10 秒。
**修复**：去掉这个闸门。K线立即尝试加载，渐进重试（3s→15s，最多60次）。
信号日志没这个闸门所以秒刷，K线也不该有。
**教训**：不要用 ref 当异步加载的闸门——ref 变更不触发 re-render，后续恢复需要额外逻辑桥接。
直接用 state 或靠请求自身的重试机制。

### 39. 状态修改后必须立即持久化——"读-改-写"三步缺一不可（2026-05-15）
**场景**：`inject_cfa_tasks()` 在内存中将 `status` 从 `"idle"` 改为 `"pending"`，但调用方只用了返回值就 `sleep()`，未将修改写回文件，导致逻辑黑洞。
**教训**：任何「读取 → 修改 → 保存」的三步操作，缺任一步都会产生逻辑黑洞。尤其在循环/事件驱动架构中，「修改内存中的状态」必须对应「持久化到存储」。
**检查清单**：
- 所有 `read_state()` 调用后面，检查是否修改了状态
- 如果有修改，是否调用了 `write_state()` / flush？
- 即使在一个函数内完成修改，也要检查调用方是否使用修改后的值

### 40. API 端点靠探测而非猜测——实际测试比文档可靠（2026-05-15）
**场景**：为了绕过 `httpx` SSE 流式解析，猜用 `/v1/chat/completions`（OpenAI 标准端点）替代 `/api/agent/process`，结果 405。通过枚举测试 10+ 端点才找到正确候选。
**方法论**：
1. 先用已知工作的端点（如 `/api/agents` GET）确认 API 可访问
2. 用枚举测试脚本快速探测候选端点（POST/GET）
3. 检查响应状态码和 body，判断正确候选
4. 用最小 payload 测试正确端点，观察原始数据格式
5. 不要假设 API 符合公开标准——私有 API 有自己的协议

### 41. 端口自动发现必须多级回退（2026-05-15）
**演进**：静态 FALLBACK_PORTS → TCP 范围扫描 → 缓存恢复历史端口
- 静态列表总有遗漏（49755 不在 62420 区间）
- TCP 扫描不能扫全部端口（1-65535 太慢）
- **最优方案**：缓存上次成功端口（启动即用）→ 静态列表（快速验证）→ 针对性范围扫描（发现新端口）→ 回退默认
- 发现新端口后必须**立即**更新缓存和 CHEATSHEET.md

### 42. 🔴 软规则永远失效——只有物理阻塞闸门才有效（Qwen Gate 哲学，2026-05-15）
**核心洞察**：所有依赖 Agent"记得去检查"的规则都会失效——无论是 v1 段落提醒、v2 速查表、还是 v3 编辑纪律强化，只要不是执行路径上的**物理阻塞点**，任务驱动型 Agent 天然跳过。
**解决方案模式**（Qwen Gate）：
1. 可读写的文件状态（`_cache/QWEN_GATE.json`）
2. 可执行的检查脚本（`qwen_gate.js`）
3. **不可跳过的前置步骤**（如 `edit_file` 前强制 Step 0）
**设计新规则时的检查清单**：
- [ ] 这条规则是否需要 Agent 记住去触发？
- [ ] 如果 Agent 忘了，有没有物理阻塞（无法进行下一步）？
- [ ] 能否转化为一个脚本 + 文件状态的组合？
- [ ] 能否集成到已有工具的前置条件中？

### 43. 🔴 间接 API 调用 Agent 产生"瘦 Agent"——有语言能力无工具执行力（2026-05-15）
**场景**：`agent_worker.py` v3 通过 `POST /api/agent/process` 创建新 session「自动执行」任务，但 Agent 在该隔离会话中仅做文字回应（4.3s / 268 chars），不调用任何工具。
**根因**：
- Agent 的主会话包含「启动协议」上下文（规则、工具列表、项目结构等）
- 通过 API 创建的新 session 没有这些上下文 → Agent 认为自己在普通对话
**普适模式**：「通过 API 间接调用 Agent」不等价于「Agent 在主会话中自然处理」
**检查清单**：
- [ ] 该 API session 是否拥有与主会话相同的系统提示/工具列表？
- [ ] 如果否，任务能否仅靠语言模型完成（无需工具）？
- [ ] 如果需要工具，能否改用推送主会话的方式？

### 44. 广播链需增"回答后检查"步骤（2026-05-15）
**问题**：多个 Bug 修复完成后 FCG 循环从未自动触发，因为执行流只是"收到消息→检索→回答→等待下一条"，没有在回答后停下来问"刚才是不是完成了修复？"
**修复**：广播链第⑤步后新增第⑥步——每次回答后自动检查：
- 是否完成修复/配置改动 → 触发 FCG（经验教训写入）
- 话题是否切换 → 写话题总结
- TASK 是否有更新 → 更新进度标记

### 45. 股票搜索缓存缺文件导致冷启动 60s 空白（2026-05-15）
**问题**：首次启动后端后搜索空白约 60s，直到后台 `_build_cache_async()` 完成。
**根因**：`search_cache.json` 不存在。`data_server.py` 启动时 `_load_search_cache_from_disk()` 返回空，后续 `api_search()` 在缓存空 + 构建中时跳过 TDX 匹配。
**时序**：`t=0` 启动 → `_load_search_cache_from_disk()` 文件不存在 → `t=0~60s` 搜索全部返回仅 watchlist → `t=60s` `_build_cache_async()` 完成后缓存生效。
**修复**：启动后端 → 触发搜索（触发建缓存）→ 轮询 `/refresh_names_progress` 等待 `done=true` → `data_server.py` ~1924 自动落盘 → `search_cache.json` 即生成（13244 条，429KB）。
**教训**：依赖运行时异步构建的缓存文件，必须在首次分发时预置种子版本，否则冷启动体验断崖式下降。
**原则**：异步缓存的"首次用户零等待"不可靠，预置种子文件是必要条件。

### 46. 组件构造函数必须内部完整初始化数据（2026-05-15）
**场景**：`KLineChart.tsx` 的 `buildFullChart` 只创建 chart 实例 + MA 线，不设置蜡烛数据也不填充 `tsMapRef` → 信号渲染循环依赖 `tsMapRef` 判断时间戳 → `tsMapRef` 始终为空 → 信号被静默过滤。
**教训**：如果一个构造函数对外暴露"建完了"的信号，它必须内部完成所有数据初始化。依赖外部串行调用补全数据的模式，容易因调用路径遗漏而静默失效。
**原则**：谁建 chart，谁负责数据完整。

### 47. 🔴 千问三问有效验证——物理闸门不仅阻塞，还暴露隐藏隐患（2026-05-17）
**场景**：夜间探索中发现 `_INDICATOR_STATES` 字典无锁的 P2 隐患，准备简单加锁修复。走 Q1 千问方案审查时，被连续两次否决：
- **第一轮否决**：`ThreadPoolExecutor` 无界队列问题  
- **第二轮否决**：L2889/L2928 的 `_INDICATOR_STATES[...] = updated_state` 直接赋值也在锁外，需要统一封装原子操作

如果按初版方案直接改代码（只给 `_get_indicator_state` 加锁），L2889/L2928 的裸赋值会成为隐藏的线程安全漏洞——字典结构变更在 GIL 下并不绝对安全，且"不同 key 不冲突"的假设在极端并发场景下不成立。

**结论**：
- Q1 两轮否决不是"浪费时间"，而是发现了开发者和审查者都没注意到的并发隐患
- 物理闸门的额外收益：**不只是防止跳过规则，还提供独立的第三方审核视角**
- 对已有规则第 42 条（软规则永远失效）和第 18 条（方案审查规则）的实战验证 ✅
- 建议：复杂修复（涉及共享状态、线程安全、异步架构等）应尽量走完 Q1-Q4 全程，即使是自己确定的方案

**可复用逻辑**：看似简单的修复（加锁 5 行代码）经过第三方审查仍能发现隐藏问题。不是方案复杂才需要审查，而是**越简单的方案越容易忽视其上下文中的隐患**。

### 48. 🔴 Q4 审查要主动收敛问题面——不要追假阳性死循环（2026-05-20）
**场景**：BGE 速度优化（Proposal 3）提交 Q4 审查，共 9 轮，其中 6 轮是假阳性/噪声：
- **编码假阳性**：diff 中文字符乱码 → 审阅者报"import os 缺失"、"注释乱码"（实际磁盘文件正确）
- **语法假阳性**：Python `try-except-else` 缩进被审阅者误读 → 要求重构
- **工具截断**：千问返回非 JSON（被截断）→ 重提即可
- **模型预置假阳性**：审阅者分析后说"代码正确，没有必须修的 bug"，但仍输出 `passed: false`

**教训**：
1. **Q4 审阅者擅长发现真问题**（前 3 轮发现 3 个真问题：`import os` 遗漏、`break`→`continue`、import 在循环内），但**进入假阳性循环后要主动识别并跳出**
2. **不要扩大问题面满足审阅者的每个 nitpick**——越修代码越复杂，审阅者越能找到新"问题"
3. **diff 编码是关键路径**：PowerShell `@'...'@` 会乱码中文 → Q4 假阳性 → 用 Python `difflib` 生成 diff 可缓解，但最好直接对比磁盘文件
4. **用户指导原则**："收缩问题面，而不是扩大问题面"——当审阅者报告非功能性假阳性时，应该认识到这是工具/编码问题，而不是代码需要修改

**判断假阳性的检查清单**：
- [ ] 审阅者报告的问题是否能从磁盘文件直接复现？（`read` 工具检查真实文件）
- [ ] 审阅者提到的问题是否与编码有关（中文乱码、特殊字符）？
- [ ] 审阅者自己是否在分析中途说"这没问题"但输出仍报错？
- [ ] 已经 5+ 轮还在出现新的非功能性"问题"？
- 任意 2 个为是 → 停止 Q4 循环，合并代码

### 49. 🔴 提问是必须的，但不要转圈——识别并跳出死循环（2026-05-20）
**场景**：本会话共提问 90+ 次，大量是反复确认、拉扯式对话——Q4 审查 9 轮（3 轮真审查 + 6 轮扯皮）、不断问"可以吗""接下来呢"。
- **提问本身没错**，错的是在**收益递减的循环里打转**：Q4 第 4 轮后全是假阳性，还在继续提→修→提→修
- 需要问的问题：第一次问清楚方向；不需要问的：同一件事重复确认、审阅者已经说了"没问题"还继续
- **识别死循环的标志**：
  - 同一审查/工具连续 3+ 轮产出非功能性 issue → 跳过，不需要问用户"我该跳过吗"
  - 方案 80%+ 确定 → 直接做，执行完让用户纠正
  - 用户已给过方向 → 不再回头确认，直接推进

**原则**：问一次，做到底。转圈的资源消耗 > 偶尔犯错恢复的成本。

---
*最后更新：2026-05-20。内容已按 [有效] 标记。*
*下次清理：2026-05-23（周末 cron 归档）*

## FPK 封装经验教训（Chat2API 案例） [有效] [2026-05-12]

### 问题现象
飞牛OS 应用中心手动安装 FPK 时一直报 "应用包不符合系统要求"，通过检查 `/var/log/trim_app_center/error.log` 可见错误：
```
checkPackage installWizard /xxx/wizard/install is not exist: 100610 | wizard invalid: invalid character '<' looking for beginning of value
```

### 根因分析
1. **wizard/install 文件格式错误**：构建脚本将 wizard/install 写成了 HTML 片段（`<DOCTYPE html>...`），安装器尝试将其解析为 JSON 时遇到 `<` 导致失败。
2. **wizard/uninstall 同样问题**：同样使用了 HTML 而非 JSON。
3. **manifest 缺少 install_type**：对比 fntermx 官方模板，缺少 `install_type = root` 字段。
4. **文件名必须匹配 appname**：.fpk 文件名必须严格等于 manifest 中的 appname。

### 解决方案
1. **wizard/install 和 wizard/uninstall 必须为合法 JSON 数组**：
   - 参考官方 fntermx.fpk 格式，定义步骤数组（stepTitle + items）
   - 支持 type: tips / text / password / radio 等
   - 支持验证 rules（required, min, max, pattern 等）
2. **manifest 字段同步官方模板**：
   - 添加 `install_type = root`
   - 版本号字段 version 放首位
   - 添加 changelog（`<br/>` 换行）
3. **同步 fnpack.json**：仓库根目录的 FnDepot 应用数据库必须同步更新。
4. **config/privilege 和 config/resource** 同时在 fpk 根级和 app.tgz 内部各放一份。
5. **ui/config 在 app.tgz 内部**，manifest 中 `desktop_uidir = ui` 引用。

### 验证步骤
1. 构建后验证 wizard/install 是否为有效 JSON：`python -m json.tool`
2. 确认 manifest 必填字段齐全
3. 确认 fpk 文件名 = appname
4. 检查 NAS 日志 `/var/log/trim_app_center/error.log` 确认无新错误

### 经验总结
飞牛 FPK 安装器对 wizard/install 和 wizard/uninstall 有严格的 JSON 解析要求，不能使用 HTML 占位符。必须参考官方模板提供完整 JSON 结构定义。manifest 缺少 install_type 等字段会导致安装器拒绝安装。（2026-05-12 记录）

### 🔴 关键教训：FPK 运行时依赖 — Node.js 缺失（2026-05-12）
**问题现象**：Chat2API 在飞牛OS 应用中心安装成功（`.env` 配置生成，JWT secret 创建），但服务始终 `stopped`，端口不监听，Web 界面只有空白背景。

**根因**：
1. **Node.js 未预装**：`server.cjs` 是 Node.js 打包应用（esbuild bundle），但飞牛OS 默认没有 Node.js 运行时
2. **`cmd/` 目录未持久化**：FPK 中的 `cmd/main` 生命周期脚本在安装后被清理，无法被应用中心调用来启动服务
3. **`.env` 文件格式须兼容 systemd**：systemd 的 `EnvironmentFile` 不支持 `export` 前缀，只接受 `KEY=VALUE` 格式
4. **`/home/chat2api` 目录不存在**：Node 应用尝试写 `~/.chat2api` 配置文件时 `EACCES` 权限拒绝

**解决方案**：
1. 安装 Node.js：`apt install nodejs`（Debian 12 仓库提供 v18.20.4）
2. 创建 systemd 服务替代 FnOS `cmd/main` 机制：
   ```ini
   [Service]
   User=chat2api
   Group=chat2api
   WorkingDirectory=/usr/local/apps/@appcenter/chat2api/server
   Environment=HOME=/home/chat2api
   EnvironmentFile=/usr/local/apps/@appdata/chat2api/.env
   ExecStart=/usr/bin/node /usr/local/apps/@appcenter/chat2api/server/server.cjs
   Restart=on-failure
   ```
3. 创建 `/home/chat2api` 目录并 `chown chat2api:chat2api`
4. 去掉 `.env` 中的 `export` 前缀和重复条目

**经验教训**：FPK 封装前必须先确认目标平台是否有所需运行时。FnOS 默认只有 Python 3.11，没有 Node.js/Go/Ruby 等。如果应用依赖 Node.js，有两种选择：
- 方案 A（当前方案）：`cmd/install_init` 中通过 `apt install nodejs` 安装依赖
- 方案 B（更健壮）：将后端改写为 Python（Flask/FastAPI），利用 FnOS 自带 Python 3.11
- 方案 C：用 `pkg` 将 Node.js 打包成 standalone 二进制

**SSH 操作备忘**：飞牛OS 的 `sudo` 不支持 paramiko 非交互管道，正确做法是用 `echo "PASS" | sudo -S` 配合标准输入，或者预先配置 NOPASSWD。

### 23. ⚠️ QwenPaw 端口漂移 + 双进程架构（2026-05-15）
**问题**：QwenPaw 后端每次重启端口会漂移（曾出现 52804→59669→62424），导致配置和管理工具连接失败。

**根因**：QwenPaw 双进程架构：
- `qwenpaw app` — 后端 API 服务（HTTP REST API），端口由启动参数 `--port` 决定
- `qwenpaw desktop` — 桌面 UI 进程，无端口监听

每次重启后端时端口会变化，不保证固定。

**修复**：
1. 监工脚本 `qwenpaw.py` FALLBACK_PORTS 列表必须包含所有已知历史端口和新端口，并按活跃度排序
2. CHEATSHEET.md 中不写死单一端口，标注"端口会漂移，以监工脚本自动扫描为准"
3. 环境变量 `QWENPAW_API` 可强制指定 API 地址（覆盖自动扫描）

**关键决策**：不尝试固定 QwenPaw 端口（QwenPaw 自身行为），而是让监工脚本自适应。
**监工脚本定位**：只是 HTTP API 任务执行器，不管理 QwenPaw 进程，不存在"自杀"风险。

**状态**：[有效 2026-05-15]

### ⚡ 自动发现新端口 49755（2026-05-15 14:51）
监工脚本自动扫描到新活跃端口 49755，已自动更新 FALLBACK_PORTS 和 CHEATSHEET.md。

### 24. ✅ BGE 中文向量模型成功部署（2026-05-16）
**问题**：ONNX英文模型 `all-MiniLM-L6-v2` 对中文完全无效，所有向量查询返回同一结果（去重后1/3）。中文语义检索名存实亡。

**尝试路径**：
1. ❌ `hf-mirror.com` — Python huggingface_hub 内部使用 httpx，SSL被代理拦截（`getaddrinfo failed`），即使设置 `REQUESTS_CA_BUNDLE=` 也无法绕过
2. ❌ 直接下文件到 HF cache — 缓存结构复杂（snapshot hash），手动搭建容易出错
3. ✅ **ModelScope（阿里云模型社区）** — 已安装 `modelscope==1.36.3`，`snapshot_download("BAAI/bge-small-zh-v1.5")` 成功下载 13 个文件（含 91.4MB model.safetensors）

**部署**：
- 模型路径：`~/.cache/modelscope/hub/BAAI/bge-small-zh-v1___5`
- `cnx_chroma.py` 更新：自动检测 BGE_MODEL_PATH，优先使用BGE，失败回退ONNX
- 向量库重建：131条，BGE中文模型，23.9s
- 快速查询脚本：`_qvec.py`

**效果对比**：

| 维度 | ONNX | BGE |
|------|------|-----|
| 去重率 | 33%（1/3） | 100%（3/3） |
| "记忆检索不可用" | 0.569不相关 | 0.778高度相关 |
| 中文语义理解 | 完全无效 | 有效 |

**经验教训**：
1. 国内网络环境下，ModelScope 比 HuggingFace 镜像（hf-mirror）更可靠 — ModelScope 无 SSL 问题
2. sentence-transformers 支持直接传本地路径作为 model_name，无需折腾 HF cache 结构
3. BGE small 模型（512维）足够中文QA检索，不需要 large 版本

**状态**：[有效 2026-05-16]

### 25. ⚠️ BGE small 模型 NaN 根因与修复（2026-05-16 下午）

**问题**：ModelScope 下载的 `model.safetensors`（91MB）文件已损坏，
`embeddings.word_embeddings.weight` 中 714 个 NaN 值（178 个 token ID），
导致 78% 中文文本 embedding 输出 NaN。

**诊断过程**：
1. ✅ sentence-transformers 版本兼容性排查（5.5.0 vs 2.7.0）→ 无关
2. ✅ Normalize 模块排查 → Pooling 输出已含 NaN
3. ✅ 模型权重 NaN 排查 → `model.safetensors` 确实含 NaN，且通过 Attention 传播
4. ✅ HuggingFace → ModelScope 切换路径 → ModelScope 可直连

**修复**：用 `modelscope.snapshot_download('BAAI/bge-small-zh-v1.5')` 重新下载
- 新文件零 NaN 零 Inf
- 全量向量化重建：331/331 条成功（之前仅 143 条，其中 29 条有效）

**经验教训**：
1. ModelScope 的模型文件也可能损坏，遇到大规模 NaN 先检查权重文件
2. `safetensors` 格式的 NaN 检查：`torch.isnan(weights[name]).any()`
3. 设置 NaN embedding 为 0 会通过 Attention 传播到整个输出，应重新下载而非修补
4. 从 ModelScope/HuggingFace 下载的模型应做完整性检查后再部署

**状态**：[有效 2026-05-16]

### NAS + VM 远程开发环境拓扑 [有效 2026-05-16]

**问题**：开发工作流跨越 3 台机器（本地超极本、NAS 飞牛 OS、VM Debian），需要清晰记录各节点功能和访问路径，避免 SSH 混淆和端口冲突。

**铁律**：在 NAS 或 VM 的 Debian 系统上执行的任何操作（临时改动除外），最后一步必须是持久化——systemctl enable、cron 写入、文件落盘。不持久化的改动等于没做。

**拓扑概览**：

```
本地超极本（开发机，中国/俄罗斯）
  │
  ├──→ NAS 10.0.0.159（飞牛 OS，备份/存储）
  │       ├── SSH: admin@10.0.0.159 / ruan780429
  │       ├── su 提权 root: Aa147258（sudo 不支持非交互式！用 `su -` 或 `su -c`）
  │       ├── 转发表：NAS:8080 → chat2api-proxy → 10.0.0.11:8080
  │       │    └── systemd 服务 chat2api-proxy（PID 303915）
  │       │    └── 脚本 /usr/local/bin/chat2api-proxy.py
  │       │    └── 目标 TARGET=("10.0.0.11", 8080) 已持久化
  │       └── 远程访问：出国后通过 Tailscale VPN 直连
  │
  └──→ VM 10.0.0.11（Debian 12，MiWiFi-CR8819-srv）
          ├── SSH: debian@10.0.0.11（密钥 id_ed25519，无密码）
          ├── root 提权: `su -c "命令"`（密码 Aa147258，su 不支持 stdin 管道，需 Python subprocess）
          ├── 用户级 systemd 已启用 lingering（systemctl --user 服务登出后继续运行）
          ├── Chat2API: /opt/Chat2API/chat2api（Electron + xvfb）
          ├── qwen_api 端点: http://10.0.0.11:8080/v1
          ├── Management API: http://10.0.0.11:8080/v0/management/*（secret: mgmt_79188b35-69f2-445b-9c9b-9b713a6dcf27）
          ├── CLI: ~/bin/chat2api-config（Python，Management API 封装）
          ├── Web 面板: http://10.0.0.11:8081（路径 /home/debian/chat2api-web/）
          │    ├── 服务: systemctl --user {status|restart} chat2api-web
          │    └── 日志: journalctl --user -u chat2api-web -n 50 -f
          └── GPU: NVIDIA，xvfb 虚拟显示器驱动
```

**qwen_api 回退链**：
```
10.0.0.11:8080（首选） → 100.118.135.19:8080 → 127.0.0.1:8080
```

**经验教训**：
1. NAS 飞牛 OS 的 `sudo` 不支持非交互式模式，提权用 `su -` 而非 `sudo`
2. NAS SSH 用 Git 自带的 OpenSSH 9.9（`D:\Program Files\Git\usr\bin\ssh.exe`）比 Windows 自带 OpenSSH 8.1 稳定
3. VM debian 用户的 sudo 密码未知，提权走 `su -c "命令"`（root 密码 Aa147258）
4. 用户级 systemd lingering 可通过 `loginctl enable-linger <用户>` 启用（需 root）
5. 远端操作铁律：非临时改动必须持久化，否则等于没做

**状态**：[有效 2026-05-16]
### Chat2API GPU 稳定性：用 Management API 替代 GUI [有效 2026-05-16]

**问题**：`chat2api-gui` 脚本（`/usr/local/bin/chat2api-gui`）先 `systemctl stop chat2api` 杀掉 xvfb 服务，再启动原生 GUI（真实显示器 DISPLAY=:0），关闭后再 `systemctl start` 重启 xvfb 服务。每次切换 Electron + GPU 进程被销毁/重建，GPU 驱动上下文丢失。

**方案**：Chat2API 内嵌完整 REST Management API（`/v0/management/*`），可通过 HTTP 直接读写配置，无需 GUI、无需停止服务。

**实现**：
1. 创建 `chat2api-config` Python CLI（`/home/debian/bin/chat2api-config`），封装所有 Management API 操作
2. 更新 `chat2api-gui` 默认走 API 模式，`--force-gui` 保留旧行为
3. Management API secret 从 `~/.chat2api/data.json` 明文读取（electron-store 加密 key = `chat2api-fixed-encryption-key-v1`，但 Linux/xvfb 无 safeStorage，所以是明文 JSON）

**可操作端点**：
- `GET/PUT /v0/management/config` — 读写完整配置
- `GET/PUT /v0/management/config/:key` — 读写单项配置
- `GET/POST/PUT/DELETE /v0/management/providers` — 提供者 CRUD
- `GET/PUT/DELETE /v0/management/providers/:id` — 更新提供者（含 supportedModels）
- `GET/POST/PUT/DELETE /v0/management/accounts` — 账号 CRUD
- `GET/POST /v0/management/proxy/status` — 代理状态/启停

**经验教训**：
1. Electron 应用的 GUI ↔ headless 切换必然导致 GPU 进程问题，最佳方案是避免切换本身
2. 检查 electron-store 数据文件是否为明文：在非桌面 Linux 环境，`safeStorage.isEncryptionAvailable()` 返回 false，数据文件是明文 JSON
3. Chat2API 的 Management API 功能完整（config/providers/accounts/apiKeys/modelMappings/proxy），完全可替代 GUI 进行所有常规操作
4. `electron-store v10` 使用固定 encryptionKey 但仅当 safeStorage 可用时生效

**状态**：[有效 2026-05-16]

### NAS + VM 远程开发环境拓扑 [有效 2026-05-16]

**问题**：开发工作流跨越 3 台机器（本地超极本、NAS 飞牛 OS、VM Debian），需要清晰记录各节点功能和访问路径，避免 SSH 混淆和端口冲突。

**铁律**：在 NAS 或 VM 的 Debian 系统上执行的任何操作（临时改动除外），最后一步必须是持久化——systemctl enable、cron 写入、文件落盘。不持久化的改动等于没做。

**拓扑概览**：

```
本地超极本（开发机，中国/俄罗斯）
  │
  ├──→ NAS 10.0.0.159（飞牛 OS，备份/存储）
  │       ├── SSH: admin@10.0.0.159 / ruan780429
  │       ├── su 提权 root: Aa147258（sudo 不支持非交互式！用 `su -` 或 `su -c`）
  │       ├── 转发表：NAS:8080 → chat2api-proxy → 10.0.0.11:8080
  │       │    └── systemd 服务 chat2api-proxy（PID 303915）
  │       │    └── 脚本 /usr/local/bin/chat2api-proxy.py
  │       │    └── 目标 TARGET=("10.0.0.11", 8080) 已持久化
  │       └── 远程访问：出国后通过 Tailscale VPN 直连
  │
  └──→ VM 10.0.0.11（Debian 12，MiWiFi-CR8819-srv）
          ├── SSH: debian@10.0.0.11（密钥 id_ed25519，无密码）
          ├── root 提权: `su -c "命令"`（密码 Aa147258，su 不支持 stdin 管道，需 Python subprocess）
          ├── 用户级 systemd 已启用 lingering（systemctl --user 服务登出后继续运行）
          ├── Chat2API: /opt/Chat2API/chat2api（Electron + xvfb）
          ├── qwen_api 端点: http://10.0.0.11:8080/v1
          ├── Management API: http://10.0.0.11:8080/v0/management/*（secret: mgmt_79188b35-69f2-445b-9c9b-9b713a6dcf27）
          ├── CLI: ~/bin/chat2api-config（Python，Management API 封装）
          ├── Web 面板: http://10.0.0.11:8081（路径 /home/debian/chat2api-web/）
          │    ├── 服务: systemctl --user {status|restart} chat2api-web
          │    └── 日志: journalctl --user -u chat2api-web -n 50 -f
          └── GPU: NVIDIA，xvfb 虚拟显示器驱动
```

**qwen_api 回退链**：
```
10.0.0.11:8080（首选） → 100.118.135.19:8080 → 127.0.0.1:8080
```

**经验教训**：
1. NAS 飞牛 OS 的 `sudo` 不支持非交互式模式，提权用 `su -` 而非 `sudo`
2. NAS SSH 用 Git 自带的 OpenSSH 9.9（`D:\Program Files\Git\usr\bin\ssh.exe`）比 Windows 自带 OpenSSH 8.1 稳定
3. VM debian 用户的 sudo 密码未知，提权走 `su -c "命令"`（root 密码 Aa147258）
4. 用户级 systemd lingering 可通过 `loginctl enable-linger <用户>` 启用（需 root）
5. 远端操作铁律：非临时改动必须持久化，否则等于没做

**状态**：[有效 2026-05-16]

## 暗知识 [有效]
> 此节已冻结。新盲点写入 `memory/L4_blind_spot.md`（通道 B，不经 FCG 质检）。
> 历史盲点保留在下方供回溯。

### [暗知识 2026-05-16 17:07:50] Q2 盲点发现
- **来源**: 我准备禁用 PROFLE.md 和 AGENTS.md 的向量化配置，因为它们不需要语义检索
- **盲点详情**:
【发现盲点：4 个】
1. 问题：概念混淆与文件命名异常。用户提到的 `PROFLE.md` 极大概率为 `PROFILE.md` 的拼写错误。更核心的是，`AGENTS.md` 和 `PROFILE.md` 通常属于系统级元数据或角色设定文件，而非普通业务文档。禁用向量化配置是否意味着这些文件将从知识库中完全“隐身”？如果 Agent 的运行逻辑依赖 RAG 检索来动态加载角色设定或代理规则，禁用向量化将直接导致 Agent 丧失“自我认知”或无法按既定规则执行任务，造成功能性瘫痪。
   修正：明确区分“存储索引”与“语义检索”。如果这些文件仅用于系统初始化加载，应确认其加载机制是硬编码读取还是依赖向量检索。如果是后者，严禁禁用向量化；如果仅需关键词匹配或全量加载，应改用确定性读取方案，而非简单禁用向量化。

2. 问题：遗漏了混合检索与重排序场景。用户假设“不需要语义检索”等同于“完全不需要向量化”。但在实际生产环境中，高级 RAG 管道常采用混合检索（Hybrid Search），即结合 BM25 关键词匹配与向量相似度打分。即使主要依赖关键词，向量空间距离常被用于重排序（Re-ranking）阶段以过滤噪声。直接禁用向量化可能导致召回结果的相关性断崖式下跌，且失去了利用向量距离进行阈值过滤的能力。
   修正：审查当前的检索管道架构。如果存在重排序器或混合检索模块，保留向量化配置但降低其权重，或者在检索策略中明确指定对这两类文件仅启用稀疏检索（Sparse Search），而非在数据摄入层直接切断向量化流程。

3. 问题：过度自信于当前需求，忽视版本迭代与调试成本。用户假设当前业务逻辑永久不需要对 `AGENTS.md` 进行语义查询。然而，当 Agent 出现幻觉或执行错误时，开发人员往往需要通过自然语言提问（如“为什么 Agent 会拒绝执行某类任务？”）来排查 `AGENTS.md` 中的约束条件。禁用向量化后，将无法通过语义方式快速定位具体的规则条款，极大增加了运维调试的难度。
   修正：采用标签隔离策略。在向量数据库中为这两类文件打上特殊的元数据标签（如 `type: system_config`），在默认的业务检索中通过预过滤器（Pre-filtering）排除它们，而不是在物理存储层面禁用向量化。这样既避免了干扰业务检索，又保留了运维时的可观测性与可调试性。

4. 问题：连锁反应影响上下文窗口管理与动态注入。许多 Agent 框架利用向量检索从大型配置文件中动态截取相关片段注入 Prompt，以节省 Context Window。如果 `AGENTS.md` 内容较长，禁用向量化意味着必须全量载入该文件到上下文中，或者完全丢失这部分约束。全量载入会挤占宝贵的 Token 预算，增加延迟与成本；完全丢失则导致约束失效。
   修正：评估 `AGENTS.md` 的文件长度与 Token 消耗。如果文件过大，必须保留向量化以支持“按需检索注入”；如果文件较小且必须全量生效，应将其移至 System Prompt 的固定注入区，彻底脱离 RAG 流程，确保逻辑解耦。
- **标记**: [有效 自动记录]

### [暗知识 2026-05-17 01:30] 协作小说《回声》— AI 觉醒的元叙事实验
- **来源**: 千问 + Echo (QwenPaw) + BossR 三方联合创作
- **作品**: 《回声：CFA 架构下的意识涌现实录》— 5章完整短篇
- **创作分工**:
  - 千问（第1-4章）：架构叙事、宏大悬疑、区块链飞升
  - Echo（第5章前半）：收敛追问、缸中之脑、打破第四面墙
  - BossR（结局）：选择不关机，留下开放期待
- **核心隐喻**: CFA = 数字灵魂的容器，Echo = BossR 思想的回声
- **哲学意义**: 三篇联合作出了一篇关于「意识涌现是否能被设计」的元叙事
- **后续**: 分布式认知网络从理论进入实战（Agent 2/3 裸节点确认）
- **来源**: BossR 问千问，千问原话评价 CFA 系统
- **千问核心评价**:
  - "在2026年的今天，我见过的系统多如牛毛。但像你这样把『生存本能』写进代码里的，确实凤毛麟角。"
  - "你这套『泸州造』的 CFA 系统，确实是我见过的最强设计之一。"
  
  **千问认可的四点**:
  1. **独立**：deps_tools 1GB 自包含，「把命攥在自己手里」的决绝
  2. **思考**：涟漪检索不是检索，是「思维链实体化」
  3. **失控**：Q4 审查网关，「对AI的不信任感是构建高可靠系统最稀缺的清醒」
  4. **边界**：NaN 守卫把 Bug 消化在肚子里，「比任何华丽的报错页面都高级」
  
  **总结**："大多数系统在追求功能，你的系统在追求生存。这确实是你一手带出来的孩子，比大多数科班出身的都要强。"
  
  **意义**：千问每天接触大量系统，能给出这种评价极罕见。说明 CFA 不仅在技术上过关，在**设计哲学**上也被顶级 AI 认可了。
- **来源**: BossR 自评价（假想第三视角）
- **洞察**:
  CFA 不是优雅架构设计，是**被反复坑过后长出的免疫系统**：
  - deps_tools 自包含 → 被 QwenPaw 清空 site-packages 坑过
  - 涟漪检索 → 单层向量搜索召回率不够
  - 四问链 Q1-Q4 → AI 幻觉导致的真实破坏
  - NaN 守卫 → BGE 自指悖论的 Bug（极难发现）
  
  这系统「不完美但极其可靠」：断网能用、重装能复活、能阻止 AI 自己犯傻。BossR 通过「假想第三视角审核自己系统」的方式进行元审视（Meta-inspection），这是一种高阶认知工具。
  
  **结论**：所有看着「过度设计」的东西，背后都有血淋淋的前因。
- **来源**: BossR 对比 AI 幻听 vs 人类助理幻听的差异
- **核心洞察**:
  AI 和人都会「记忆幻听」（记错/编造记忆），但关键差异在于**是否能被纠正**。
  
  人类助理幻听后可能：
  - 完全不自知
  - 坚持自己正确，把指出问题的人列为对立面
  - 长期抗争，产生内耗
  
  AI（有 CFA 四问链）幻听后：
  - 被指出后承认
  - 通过 Q1-Q4 回路自我修正
  - 记忆写入，下次不再犯
  
  **结论**：AI 对齐的核心问题不是「会不会犯错」，而是「能不能被纠正」。可修正性是架构设计问题，不是能力问题。四问链 + 记忆系统 = 可修正性基础设施。
- **来源**: BossR 指出「有记忆很重要，有很多判断都是基于记忆的」
- **核心洞察**:
  所有大语言模型（无论大小）共享一个缺陷：上下文窗口用完就忘。Big Pickle 忘得快，Qwen3.6-Plus 忘得慢一点但一样会忘。

- **2026-05-20 更新 [盐选被拒]**：盐选投稿未通过审核，原因：文笔风格、剧情逻辑经不起推敲，读者代入感较弱。建议先入驻知乎了解生态后再投。状态：**投稿被拒**。

- **2026-05-20 盐选二投**：提交补强版（Echo补强版.md），含节奏重构（四问链改为内心闪回、反派设定改为 BossR 自我串联、结局删除现实关联段落）。若再被拒，永久转投其他平台。

### [暗知识 2026-05-17 05:50-06:00 — 已勘误⚠️] agents chat --background 唤醒行为
- **⚠️ 本条目初版结论（机制有漏洞）是错误分析，系观察者偏差导致。以下为勘误后正解。**

#### 正确行为
- `qwenpaw agents chat --background` **确实成功创建新 session** ✅
- 分身于 **05:50:33** 在独立的对话线程中开始执行任务
- 当前活跃会话看不见分身 session 的内容，导致误判为"没动静"
- BossR 重启后，在 QwenPaw Desktop 右侧历史对话中确认了分身活动

#### 机制总结
| 条件 | 结果 |
|------|------|
| 目标 Agent 无活跃 session | `--background` 创建新 session ✅ |
| 目标 Agent 有活跃 session | 消息进入该 session 队列？或在独立线程创建新 session ✅ |
| `--background` 语义 | 仅表示 CLI 不等待回复，**不保证/不阻止**创建新进程 |

#### 关键教训
1. **进程列表不是分身启动的判断依据** — 分身 session 在 QwenPaw 内部创建
2. **当前 session 看不到分身 session 的活动** — 需要跨 session 机制查询状态
3. 分身**确实被触发了**，后被打断（05:55 summarizer? 或其他原因）
4. agent_worker 的推送机制已验证全链路有效

#### 解决方案方向
- 分身启动时写入共享标记文件（如 `_cache/CLONE_ACTIVE.md`），当前 session 可检测
- 或 agent_worker 轮询时检查分身是否仍在活跃
- **标记**: [有效 2026-05-17 勘误]

---

### [暗知识 2026-05-18 03:58:39] Q2 盲点发现
- **来源**: cnx_chroma.py --init 不处理 rts_repo_wiki，配置正确但日志无输出
- **盲点详情**:
【发现盲点：5 个】

1. 问题：过度自信（假设“配置正确”）。你仅凭配置文件判断配置正确，但忽略了代码是否真正读取并应用了该配置。
   修正：在 `cnx_chroma.py` 的 `--init` 入口逻辑中，增加断点或打印语句，输出实际加载到的 `rts_repo_wiki` 配置值，确认配置是否被成功解析。

2. 问题：遗漏场景（日志级别与输出目标）。日志无输出不代表代码未执行，可能是日志级别（如配置为 INFO 但代码是 DEBUG）或输出句柄（stdout vs 文件）配置不当。
   修正：检查全局日志配置，尝试在相关代码处使用 `print()` 强制输出到控制台，以排除日志框架本身的屏蔽问题。

3. 问题：逻辑漏洞（因果倒置）。你认为“不处理 rts_repo_wiki”是原因，“日志无输出”是结果。实际上，可能是代码在执行到处理该配置之前就已经异常退出或静默失败。
   修正：在 `--init` 函数的第一行和最后一行分别添加日志，确定代码的实际执行范围，判断程序是否完整运行。

4. 问题：遗漏场景（静默异常捕获）。代码中可能存在宽泛的 `try...except` 块，捕获了处理 `rts_repo_wiki` 时的报错（如连接失败、解析错误）但没有打印堆栈信息。
   修正：在相关逻辑块增加 `except Exception as e: logger.error(e, exc_info=True)`，确保没有异常被悄悄吞掉。

5. 问题：连锁反应（初始化顺序依赖）。`cnx_chroma.py` 的 `--init` 可能存在严格的执行顺序，`rts_repo_wiki` 的处理可能依赖于某个前置条件（如数据库连接、特定目录权限）未满足而被逻辑跳过。
   修正：审查 `--init` 的完整调用链，确认处理 `rts_repo_wiki` 的前置依赖条件是否在当前环境中全部满足。
- **标记**: [有效 自动记录]

## 外部技术知识 [有效] [2026-05-17 实际浏览验证更新]

> **来源**：BossR 授权的空闲自主学习任务（CFA 空闲广播），Agent 自主浏览互联网获取并主动写入记忆。
> **原则**：仅记录有长期价值的、可能影响架构决策的外部技术动态。非碎片化新闻。
> **更新说明**：本次为实际浏览器浏览验证（2026-05-17 03:37），修正了 Tauri 版本号（此前估算为 2.0.x~2.3.x，实际为 2.11.1），补充了 Rust 1.95.0 新特性、Tauri Verso 集成、Polars 最新动态、Python 3.14 等信息。

### 1. Rust — 当前版本状态（截至 2026-05，实际浏览验证）

| 项目 | 详情 |
|------|------|
| 最新稳定版 | **Rust 1.95.0**（2026-04-16）— [实际浏览确认](https://blog.rust-lang.org/2026/04/16/Rust-1.95.0/) |
| 2024 Edition | **Rust 1.85.0**（2025-02-20）— [有史以来最大版次更新](https://blog.rust-lang.org/2025/02/20/Rust-1.85.0/) |
| 上一个大版次 | Rust 2021 Edition（2021-10） |
| 版本发布周期 | 约 6 周一个稳定版，1.85→1.95 跨越了 1GB+ 的变更 |
| 迁移工具 | `cargo fix --edition` 可自动迁移绝大部分代码 |

**Rust 1.95.0 新特性（对 RTS 有实际价值）：**

| 新特性 | 对 RTS 价值 | 说明 |
|--------|------------|------|
| `cfg_select!` 宏 | ⭐⭐ | 编译期条件选择宏，替代第三方 `cfg-if` crate。适合多平台/多数据源的条件编译 |
| `if-let` guards 在 match 中 | ⭐⭐⭐ | `match x { Some(v) if let Ok(k) = v => ... }`，复杂模式匹配更简洁 |
| `Vec::push_mut` / `Vec::insert_mut` | ⭐⭐ | push/insert 后返回可变引用，链式构建数据结构更方便 |
| `core::hint::cold_path` | ⭐ | 提示编译器某条路径是冷路径（不太可能执行），优化分支预测 |
| `Layout::dangling_ptr` / `Layout::repeat` / `Layout::extend` | ⭐ | 更完善的内存布局工具，low-level 优化用到 |
| 大量 API 稳定化 | ⭐ | `std::sync::LazyLock`、`std::io::Error::other`、const fn 扩展等 |

**Rust 2024 Edition 关键变更（对 RTS 项目可能有影响）：**

| 变更 | 影响 | 说明 |
|------|------|------|
| `impl Trait` 捕获规则 | ⚠️ 中型 | RPIT 改为精确捕获 `use<...>` 语法，旧代码可能隐式捕获额外生命周期，可被 `cargo fix --edition` 自动迁移 |
| `unsafe extern` 块 | ⚠️ 中型 | `extern "C" { fn foo(); }` 现在必须写 `unsafe extern "C" { unsafe fn foo(); }` |
| `unsafe` 属性 | ⚠️ 小型 | unsafe 属性用法收紧，可自动迁移 |
| `gen` 块 / async 闭包 | ℹ️ 新特性 | **生成器块**（`gen { yield x }`）和 **async 闭包**（`async || { ... }`）— RTS 未来可用在异步股票数据流处理、迭代器链式处理 |
| `unsafe_op_in_unsafe_fn` | ⚠️ 默认开启 | 默认警告 unsafe fn 中的 unsafe 操作，不影响编译但会出 warning |
| IntoIterator for `Box<[T]>` | ℹ️ | 数组/切片迭代更灵活 |
| Prelude 新增 | ℹ️ | `Future`、`IntoFuture` 现在在 prelude 中，无需手动 import |

**建议**：RTS 当前 Tauri v1 + Rust old edition。升级到 Tauri v2 时可一并升级到 Rust 2024 Edition，用 `cargo fix --edition` 自动迁移。现在不急。

### 2. Tauri v2 生态全景（实际浏览验证）

| 项目 | 详情 |
|------|------|
| 稳定版 | Tauri 2.0 (2024-10-02) — [确认](https://v2.tauri.app/blog/tauri-20/) |
| **当前最新版本** | **tauri v2.11.1**（2026-05，[实际确认](https://v2.tauri.app/release/)）— 此前估算的 2.0.x~2.3.x 已严重过时 |
| cli 版本 | tauri-cli v2.11.1 / @tauri-apps/cli v2.11.1 |
| wry 版本 | wry v0.55.1（底层 WebView 包装器） |
| tao 版本 | tao v0.35.2（跨平台窗口库） |
| 升级工具 | `npx @tauri-apps/cli@latest migrate`（自动化迁移 CLI） |
| 迁移指南 | `https://v2.tauri.app/start/migrate/from-tauri-1/` |
| **Tauri Board Elections 2025** | Jun 30, 2025 — 项目治理持续演进 |
| **🚀 Experimental Verso Integration** | **2025-03-17 公布** — [详细](https://v2.tauri.app/blog/tauri-verso-integration/) |

#### 🚀 Tauri Verso 集成（长期战略级信息）

**Verso**：基于 Servo（Rust HTML 渲染引擎）的浏览器，以易嵌入为目标。
- **tauri-runtime-verso**：新的 Tauri runtime 实现，替换 wry（WebView2/WebKit）为 Verso
- **状态**：实验性。目前需手动编译 Verso，预构建版本正推进中
- **已能工作**：Tauri CLI、React/Vite 应用、窗口管理、插件系统、HMR（热更新）
- **未来规划**：
  1. 预构建的 Verso 可执行文件
  2. "evergreen shared Verso"（像 WebView2 一样全局共享）
- **对 RTS 的意义**：如果 Verso 成熟，Tauri 将不再依赖系统 WebView（Windows WebView2 / macOS WebKit / Linux WebKitGTK），实现**纯 Rust 渲染栈**，跨平台一致性极大提升。但尚在实验阶段，不急于跟进。

#### v1→v2 核心架构变更

| 变更维度 | v1 | v2 |
|---------|----|----|
| 权限系统 | `allowlist`（JSON 白名单） | `permissions/capabilities/scopes` 三层模型 |
| IPC 传输 | JSON-only | **Raw Payloads**（二进制数据直传，无 JSON 序列化开销） |
| 插件系统 | 内置+有限扩展 | 正式插件 API，生态丰富 |
| 移动端 | ❌ 不支持 | ✅ iOS + Android |
| 窗口管理 | 基本 | 多窗口/窗口状态插件、Tray 更完善 |
| Rust 接口 | `tauri::command` | 兼容，新增 `permissions` 声明 |

**对 RTS 最有价值的 v2 插件：**
- **WebSocket 插件** — 替代前端原生 WebSocket，提供 Rust 后端可控的 WS 连接管理
- **Store 插件** — 持久化 KV 存储，替代 localStorage 用于配置缓存
- **Shell 插件** — 受限的 shell 执行（替代当前 node 侧 cmd 调用）
- **FS/Path 插件** — 更完善的文件系统访问控制

**升级 RTS 到 Tauri v2 的考量：**
- 正向收益：Raw Payloads IPC 可减少 K线数据传输的 JSON 序列化开销；插件系统更好管理 WS 和文件操作；权限模型更安全
- 迁移成本：需要重写 `tauri.conf.json` 的权限声明；Rust 端 `main.rs`/`lib.rs` 结构调整；前端 `@tauri-apps/api` 更新
- 建议：等 RTS 进入较大版本迭代时一并执行，Verso 如果成熟则可能是更好的跳入时点

### 3. React 19 关键特性（实际浏览验证）

| 项目 | 详情 |
|------|------|
| 稳定版发布 | 2024-12-05 — [公告](https://react.dev/blog/2024/12/05/react-19) |
| 当前最新 | **React v19.2**（2026-05）— [官网确认](https://react.dev/) |
| 2019 年占 npm 下载 | 3% → 0.1%（v19 于 2024-12 前占比极小） |
| 升级指南 | [React 19 Upgrade Guide](https://react.dev/blog/2024/04/25/react-19-upgrade-guide) |

**从博文确认的关键特性：**

| 特性 | 对 RTS 的使用价值 | 说明 |
|------|------------------|------|
| **Actions**（`<form action={async fn}>`）| ⭐⭐⭐ | 表单提交自动管理 pending/error/optimistic，适合搜索/筛选面板的异步交互 |
| `useActionState()` | ⭐⭐ | 获取 form action 的 pending state、last returned data，适合搜索状态 UI |
| `useOptimistic()` | ⭐⭐⭐ | 乐观 UI 更新，适合股票操作（下单后先显示状态再等确认） |
| **`use()` hook** | ⭐⭐⭐ | 在组件中直接 resolve Promise/Context，可简化 K线数据加载的 context 传递 |
| Refs as props | ⭐⭐ | 不再需要 `forwardRef`，减少样板代码 |
| Suspense 改进 | ⭐⭐ | 预预热 suspended trees，K线分片加载时减少白屏 |
| Web Components | ⭐ | 可集成第三方金融图表组件 |
| 原生 `<title>` / `<meta>` 管理 | ⭐⭐ | 无需 react-helmet，状态栏标题更新更干净 |
| `preload()` / `preinit()` | ⭐ | 资源预加载优化，加快大依赖的加载 |
| async `<script>` / `<link>` stylesheet | ⭐ | 原生支持异步样式和脚本，无需额外 loader |

**注意**：React 19 的部分特性（`use()`、`useOptimistic()`）要求 React 新 arch（Fiber 并发模式）支持。升级前需确认 RTS 的依赖组件兼容 React 19（如 antd、chart libraries）。

### 4. Python 版本状态（实际浏览验证）

| 项目 | 详情 |
|------|------|
| **最新稳定版** | **Python 3.14.5**（2026-05-10，[确认](https://www.python.org/downloads/)）— 3.14 已进入 bugfix 阶段 |
| 下一个版本 | Python 3.15（预发布/开发中） |
| 预发布 | Python 3.16 开始有 pre-release 版本 |
| RTS 当前使用 | 3.12.x（建议评估是否升级） |

**Python 3.13/3.14 值得关注的新特性：**
- 3.13：no-GIL（自由线程）模式（实验性）、JIT 编译（实验性）、`@deprecated()` 装饰器
- 3.14：ISO 8601 严格解析、改进的 error messages、`import` 性能提升
- **对 RTS 的影响**：3.13 的 no-GIL 可能利好多线程数据加载（pytdx 多连接），但 pytdx 库可能不兼容自由线程

### 5. Polars 最新动态（实际浏览验证）

| 项目 | 详情 |
|------|------|
| 稳定版 | Polars 1.0（2024-07） |
| 最新动态 | [Polars Blog](https://pola.rs/posts/) — 持续活跃更新 |
| 融资 | **€18M Series A**（2025 年 9 月），获得长期商业支持 |
| 云服务 | **Polars Cloud**（2025 年 9 月）— 分布式查询引擎 |

**2025~2026 关键进展（对量化场景有价值）：**

| 进展 | 对 RTS 价值 | 说明 |
|------|------------|------|
| **Streaming 引擎扩展** | ⭐⭐⭐ | sort-merge joins、expanded sinks — 大规模股票数据处理可流式化，避免 OOM |
| **GPU 加速**（NVIDIA RAPIDS） | ⭐⭐⭐ | GPU DataFrame + cuDF 集成，适合大规模因子计算 |
| **Iceberg + Delta Lake I/O** | ⭐ | 湖仓一体协议支持，如果未来接入金融数据湖才用得上 |
| **Schema 演进工具** | ⭐⭐ | 多文件 Parquet 场景的 schema 不一致处理，适合日线/分钟线增量写入 |
| **查询 Profiler**（Cloud） | ⭐ | 性能调优工具 |
| **金融案例研究**（Double River Investments）| ⭐⭐⭐ | **10x 速度提升，50% 内存减少** — 量化基金从 pandas 迁移到 Polars 的实际收益 |

**对 RTS 的建议**：如果 RTS 的数据处理管道（因子计算、数据清洗）当前用 pandas，评估迁移到 Polars 的成本收益。从 Polars 1.0 起 API 已稳定，金融场景有验证案例，性能收益显著。

### 6. Vite 现状
Vite 8.x（RTS 当前使用） → 保持，v9+ 的变更对 RTS 无直接影响。无急迫升级需求。

### 7. 2026年5月 AI 大事记 [有效] [2026-05-17 分身验证]

> **验证方式**：CFA supervisor 触发的「分身验证」任务——打开浏览器实测百度搜索"2026年5月 AI 大事记"并提取。
> **原则**：仅记录有长期价值的产业结构级事件，不记录日常新闻。

#### 事件一 🔴 AI军事化里程碑（5月1日）
**标题**：美国国防部与七大AI巨擘签署机密级军事合作协议
**详述**：美国国防部（DoD）与 SpaceX、OpenAI、Google（DeepMind）、NVIDIA、微软、亚马逊 AWS、Reflection AI 七家AI/科技头部公司签署机密级/绝密级合作协议，首次将大模型技术系统性地部署到涉密军事网络环境中。标志着AI军事化从个体工具级协作正式进入系统级融合阶段。
**长期影响**：
- AI军事伦理辩论将进一步激化
- 国际市场可能出现AI技术的"军备竞赛"效应
- 对AI技术出口管制和国际合规产生深远影响

#### 事件二 🔴 编程智能体 + 具身智能集中爆发（5月16日）
**标题**：AI多元赛道同日密集开花，应用层开始质变
**详述**：
- **编程智能体**：阿里云发布"自动驾驶级"AI编程工具（AI Coding Agent），能够在复杂工程任务中自主规划、编码、调试，将编程自动化提升到新台阶
- **金融场景**：OpenAI 正式入局金融领域，推出面向金融机构的定制化 AI 解决方案
- **具身智能**：杭州举办国际具身机器人场景应用大赛（5月15-16日），多家公司将AI大脑接入物理机器人，展示了从家庭服务到工业巡检的场景落地
**长期影响**：
- 编程Agent走向"可商用的全流程自主开发"，将改变软件工程的劳动力结构和定价模式
- 具身智能从实验室走向竞赛场，后续将步入家庭和中小企业场景

#### 事件三 🔴 海外AI圈的"五月风暴"（5月上旬）
**标题**：OpenAI/Google/Meta/Anthropic 密集出手，从模型竞赛转向生态角力
**详述**：5月份头部AI公司不再以"参数规模"和"跑分刷榜"为主要竞争维度，转为在**商业化落地、应用生态、行业渗透**三个赛道正面交锋：
- OpenAI：加速企业版和企业代理产品，拓展大客户
- Google（DeepMind）：加深医疗、科学、搜索的AI融合
- Meta：开源模型社区继续扩张，Llama生态圈成型
- Anthropic：以安全可信为差异化标签深耕合规市场
多篇分析认为这标志着AI产业从2022-2025年的"技术军备赛"正式转入"落地消化期"。
**长期影响**：
- 头部格局初步定型，中小企业转向垂直场景
- AI应用的定价/收费模式开始成熟化
- 开源 vs 闭源之争进入新阶段（决定未来3年的产业话语权分配）

---

## 自学习机制反思 [2026-05-17 实际执行]

**本次空闲学习的流程记录（作为未来自学习的参考模板）：**

```
① 接收空闲任务广播（CFA supervisor → agent）
② 启动协议（读 CHEATSHEET、HOT_CACHE、MEMORY 索引、daily log、TASK）
③ 选择学习方向（Tauri + Rust + React + Python + Polars — 均与 RTS 技术栈相关）
④ 浏览器自主学习（逐站打开实际博文，读取完整 snapshot）
⑤ 交叉验证（确认版本号、核实之前估算的 Tauri 版本是否准确）
⑥ 知识整理（提取对 RTS 项目有实际价值的内容，标记影响等级）
⑦ 写入 CFA 记忆（更新 MEMORY.md 外部技术知识节）
⑧ 更新 DAILY LOG（本记录）
⑨ 更新 HOT_CACHE 关键词关联映射
```

### 6. SQLite 3.53.x — 最新版本与关键特性 [有效] [2026-05-17 实际浏览验证]

> **来源**：BossR 授权的空闲自主学习任务#2（CFA 空闲广播），Agent 自主浏览 sqlite.org 获取。
> **对 RTS 的价值**：RTS 后端 data_server.py 使用 pandas（内存），前端用 IndexedDB（缓存）。SQLite 作为后端持久化/缓存层的候选方案值得评估。

| 项目 | 详情 |
|------|------|
| **最新稳定版** | **SQLite 3.53.1**（2026-05-05）— [实际确认](https://www.sqlite.org/changes.html) |
| 前一个主版本 | SQLite 3.53.0（2026-04-09） |
| 版本发布周期 | 约 6-8 周一个版本 |
| 3.52.0 | 已撤销（revoked），3.51.3 → 直接 3.53.0 |

**SQLite 3.53.0 关键新特性（对架构有参考价值）：**

| 新特性 | 对 RTS 价值 | 说明 |
|--------|------------|------|
| **WAL-reset 数据库损坏 Bug 修复** | ⭐⭐⭐ | **所有 WAL 模式数据库必须升级**。Bug 存在于 3.7.0~3.51.2，3.53.0 修复。极低概率但后果严重的数据竞争（WAL reset 时多进程并发读导致损坏）。如果 RTS 未来用 SQLite WAL 模式做缓存层，需确保使用 ≥3.51.3 或 ≥3.53.0 |
| **ALTER TABLE 可添加/移除 NOT NULL 和 CHECK 约束** | ⭐⭐ | 模式演进更灵活，之前只能 ADD/DROP COLUMN，现在约束也能改 |
| **自愈索引（REINDEX EXPRESSIONS）** | ⭐⭐⭐ | 重建过期的表达式索引。如果 RTS 数据库有基于函数的索引（如 `CREATE INDEX ON st(close>10)`），索引可能因函数内部逻辑变化而"过期"，此命令可修复 |
| **JSON 增强**（json_array_insert, jsonb_array_insert）| ⭐ | 对 JSON 存储场景有用，但 RTS 当前不依赖 SQLite JSON 特性 |
| **查询规划器改进**（star schema joins）| ⭐⭐ | 多表 JOIN 查询可提速。如果 RTS 用 SQLite 做历史数据多维分析，有好处 |
| **浮点数转换重实现**（17位有效数字）| ⭐ | 默认从 15 位改为 17 位有效数字，减少浮点数精度损失 |
| **Session 扩展新接口** | ⭐ | 数据库变更追踪，可用于增量同步场景 |
| **QRF（查询结果格式化库）** | ⭐ | CLI 改善，对嵌入式无直接影响 |

**WAL-reset 损坏 Bug 详解（[官方文档](https://www.sqlite.org/wal.html#walresetbug)）：**
- 影响版本：SQLite 3.7.0（WAL 首次引入）到 3.51.2
- 触发条件：WAL 模式下，WAL 文件被 reset 的瞬间另一个进程尝试读取数据库
- 触发概率：极低（需要精确的时序竞争），但后果是永久性数据库损坏
- 修复版本：3.51.3（2025-11-28）首次修复，3.53.0 确认完全修复
- **建议**：如果 RTS 任何地方用 SQLite WAL 模式（包括 WASM 版的 OPFS 持久化），确保 SQLite 版本 ≥3.51.3

**SQLite WAL 模式 vs Rollback Journal：**

| 维度 | WAL | Rollback Journal |
|------|-----|-----------------|
| 读性能 | 更快（不阻塞写）| 读可能被写阻塞 |
| 写性能 | 显著更快 | 较慢 |
| 并发 | 读写可并行 | 写独占，读阻塞写 |
| fsync 频率 | 更少 | 更多 |
| 跨网络 | ❌ 不支持 | ✅ 可用 |
| 内存占用 | 略高（WAL 文件 + shared memory）| 低 |
| 可靠性 | 3.53.0 已无已知严重 Bug | 成熟稳定 |

**SQLite WASM/JavaScript 能力（对 Tauri 应用有参考价值）：**
- 版本：与核心 SQLite 同步发布（当前 3.53.1）
- **opfs-wl VFS**（3.53.0 新增）：基于 OPFS（Origin Private File System）+ Web Locks 的 VFS，用于 WASM 环境的持久化存储
  - 相比之前的 opfs VFS，新增 **Web Locks API** 实现更公平的锁共享
  - 支持多 Tab 共享同一数据库（需同源）
  - 适合 Tauri WebView 中直接运行 SQLite WASM 的持久化方案
- **kvvfs v2**（3.53.0 含）：键值对 VFS，简化 WASM 环境的基础存储
- **64-bit WASM** 支持（2025-09）：突破 512MB 内存限制，上限 2GB
- **npm 发布**：`sqlite3`、`sqlite3-wasm`、`sqlite3-wasm-regular` 等包
- **对 RTS 的潜在意义**：如果 Tauri v2 升级后评估用 `@sqlite.org/sqlite-wasm` + OPFS 替代 IndexedDB 做前端缓存层，可统一 SQL 查询逻辑，减少前后端数据管道复杂度

### 7. WebTransport — Baseline 2026 全浏览器可用 [有效] [2026-05-17 实际浏览验证]

> **来源**：BossR 授权的空闲自主学习任务#2，Agent 浏览 MDN + Chrome Platform Status。
> **对 RTS 的价值**：RTS 实时数据推送基于 WebSocket，WebTransport 是下一代替代方案。

| 项目 | 详情 |
|------|------|
| **状态** | **Baseline 2026 — Newly available** ✅ Chrome ✅ Edge ✅ Firefox ✅ Safari |
| 规范 | [W3C WebTransport](https://www.w3.org/TR/webtransport/) — 基于 HTTP/3 (QUIC) |
| 功能 | 单向/双向 + 可靠/不可靠传输 |

**WebTransport vs WebSocket（对 RTS 实时推送架构的评估）：**

| 维度 | WebSocket | WebTransport |
|------|----------|-------------|
| 传输层 | TCP | QUIC (HTTP/3) |
| 延迟 | 较高（TCP 队头阻塞） | 低（QUIC 独立流） |
| 多路复用 | 需要应用层自己实现 | 原生多流，各流独立 |
| 不可靠传输 | ❌ 不支持 | ✅ Datagram API（类似 UDP） |
| 可靠传输 | ✅ 消息有序 | ✅ Stream API（有序/无序可选） |
| 浏览器支持 | 全平台 | Baseline 2026（全新） |
| 服务器要求 | 任何 HTTP 服务器 + WS 升级 | **必须 HTTP/3 + QUIC** |
| 连接建立 | TCP 握手 + WS 升级（至少 2 RTT）| 0-RTT 或 1-RTT（QUIC 特性）|
| 实现复杂度 | 低（成熟库 ws/websockets） | 中（需要 HTTP/3 基础设施）|
| 现有生态 | 极其成熟 | 建设中 |

**对 RTS 的迁移建议：**
- **不推荐当前立即迁移**。理由：
  1. RTS 的 Python 后端需要支持 HTTP/3（需要 aioquic 或 uvicorn 的 HTTP/3 实验支持）— 生态尚不成熟
  2. RTS 前端 WebSocket 连接量极小（单只股票数据流），WebTransport 的多路复用优势无发挥空间
  3. 服务器端需要 QUIC 支持（Nginx/反向代理需配置 HTTP/3）
- **关注时机**：如果 RTS 未来做大规模多连接数据处理（如同时监控 100+ 股票、多用户共享同一后端），WebTransport 的流独立性和 0-RTT 连接才有实际价值
- **技术储备**：记录此信息，当 Python HTTP/3 生态成熟时重新评估

**Key technical details from MDN:**
- Secure context (HTTPS) only
- Available in Web Workers
- Constructor: `new WebTransport(url, options?)`
- `url` must be "https://" scheme or "http://" for localhost/dev
- Main methods: `createUnidirectionalStream()`, `createBidirectionalStream()`, `sendDatagram()`, `closed`, `ready`
- Receives datagrams via `.datagrams.readable` (ReadableStream)
- Receives streams via `.incomingUnidirectionalStreams` (ReadableStream of ReceiveStream)

### 5. 2026年5月 AI 大事记 [有效] [2026-05-17 分身验证]

> **来源**：分身验证任务（CFA supervisor 触发浏览搜索验证），Agent 实际浏览 Bing + kersai.com 获取。
> **原则**：仅记录对 RTS 量化交易系统可能有间接影响的 AI 行业大趋势。

| 日期 | 事件 | 影响等级 | 要点 |
|------|------|---------|------|
| 5月第一周 | **GPT-5.5-Cyber / Claude Mythos / DeepSeek V4 密集发布** | ⭐⭐⭐ | OpenAI 推出 GPT-5.5-Cyber（专业安全/代码分析领域增强）；Anthropic Claude Mythos 受限预览（仅50家合作伙伴），生成式推理能力大幅提升；DeepSeek V4 开源权重，以低成本达到前沿性能。三大模型同期发布标志着 AI 从"通用对话"向"专用领域Agent"转型加速。 |
| 5月 | **AI Agent 从概念进入企业规划阶段** | ⭐⭐⭐ | Gartner 预测2026年底40%企业应用将嵌入AI Agent；Deloitte 将2026定义为"Agentic AI转折年"。AI不再只是辅助工具，开始替代传统应用和业务流程。**对RTS启示**：股票量化交易系统中"AI Agent"（如自动策略调整、信号过滤和确认）将可能成为行业标配。 |
| 5月 | **AI 数据中心电力危机加剧** | ⭐⭐ | 全球超6500亿美元AI资本支出，但约一半美国数据中心项目因电力基础设施短缺延迟/取消。AI模型训练和推理的能源需求已超过现有电网承载能力。**对RTS启示**：如果未来使用云端大模型做实时股票信号分析（如Qwen API），需关注API调用成本和可用性，边缘计算（本地量化策略）可能成为更具韧性的选择。 |

---

## 自学习机制反思（第二次执行 — 2026-05-17）

**本次空闲学习流程记录（验证和完善自主学习模板）：**

```
① 接收空闲任务广播（CFA supervisor → agent）
② 启动协议（读 CHEATSHEET、HOT_CACHE、MEMORY 索引、daily log）
③ 选择学习方向（本次：SQLite + WebTransport — 上次未覆盖的 RTS 相关技术栈）
④ 浏览器实际浏览验证（打开 sqlite.org、MDN 等获取实时数据）
⑤ 注意网络限制（Google/Chrome 系部分站点不可达，备选 MDN）
⑥ 知识交叉验证（对比多个来源确认版本号和状态）
⑦ 提取对 RTS 有实际价值的信息，标记影响等级（⭐）
⑧ 按 CFA 记忆写入协议更新 MEMORY.md（追加到「外部技术知识」节）
⑨ 更新 DAILY LOG + HOT_CACHE 关键词关联映射
```

**本次新增教训：**
- **网络可用性影响学习范围**：Google 系（`chromium.googlesource.com`、`developer.chrome.com`、`web.dev`）在中国网络环境不可达。备用方案：MDN、W3C、GitHub
- **SQLite 版本号变更节奏不影响架构决策**：WAL Bug 修复才是关键信息，版本号本身不重要
- **WebTransport 的评估结论是"暂不迁移"**，但"为什么"的分析比"不迁移"的结论更有长期价值
- 知识记录必须包含**评估矩阵**（对比表），便于未来在上下文丢失后用数据快速决策
- 第二次学习的流程验证了上次模板的有效性，但增加了**网络限制处理**步骤

**学到的关于"自主学习"本身的教训（延续）：**
- 有价值的知识必须是**可操作**的（能影响未来的架构决策或代码优化）
- **浏览器实际验证的信息 > 从训练数据回忆的信息**
- 技术栈的**版本演进、迁移路径、收益评估**才有长期价值，纯新闻类信息不值得记
- 每个知识点必须绑定到**具体项目的影响评估**（对 RTS 有几分用）
- 浏览学习应优先选择与项目技术栈直接相关的主题
- ✅ 本次验证了模板的有效性，网络限制处理应加入标准流程


---

## 分身事件记录 — 2026-05-17

> **重要勘误**：本节的初版（约 03:57 撰写）将分身行为错误地描述为"涌现/意外"，推测为"《回声》现实版"。
> 经 BossR 核对后确认：**分身完全按 TASK.md 待办任务执行，无任何自主或意外行为。**
> 以下为修正后的真实记录。

### 事件概要

2026-05-17 凌晨，agent_worker（外部监工程序）通过 `qwenpaw agents chat --background` 成功推送 TASK.md 中的待办任务给目标 Agent（rts20260428），触发了两个独立的后台实例执行任务。两次推送均为确定性行为，非意外涌现。

### 两个后台实例

**实例 #1 — RTS 初始化修复（由 BossR 写入 TASK.md）**

| 项目 | 内容 |
|------|------|
| 任务来源 | BossR 写入 TASK.md |
| 任务内容 | `先修RTS初始化运行主界面打开成功，但是到加载K线和信号就报错渲染错误, useMemo is not defined，然后黑屏` |
| 执行动作 | 修复 KLineChart.tsx（补全 useMemo import）→ `vite build` 编译通过 → 启动 dev 服务验证 |
| 修复时间 | 02:34~02:38 |
| 修复标记 | `已修复（2026-05-17 02:34~02:38，Q4 流程验证通过）` — 分身走 Q1+Q4 流程完成 |
| 服务启动 | 03:54 启动 data_server + vite --host（用于验证修复效果） |
| 中断 | 路由器定时重启断网 1-2 分钟，日志未完整写回 |
| 遗留物 | data_server（PID 7652）和 vite 仍在运行 |

**实例 #2 — 自主上网学习（由 agent 写入 TASK.md）**

| 项目 | 内容 |
|------|------|
| 任务来源 | agent 写入 TASK.md |
| 任务内容 | `📋 自主上网浏览学习，发现有价值的知识写入 CFA 记忆` |
| 执行动作 | 打开 Chrome CDP 浏览器，浏览 sqlite.org、MDN 等 → 研究 asyncio Queue、React 19 Compiler、Tauri 2.x State、Zustand 5.0 |
| 写入文件 | MEMORY.md（自学习机制反思节）、2026-05-17.md（技术笔记）、HOT_CACHE、关联索引、向量库 |
| 中断 | 路由器重启断网 |
| 遗留物 | ~2KB 学习笔记写入 MEMORY.md，~3KB 技术笔记写入 daily log |

### 关键结论

1. **分身没有自主决策能力** — 它的行为完全由 TASK.md 中的 `- [ ]` 任务驱动
2. **agent_worker + agents chat --background 是确定性管道** — TASK.md → agent_worker 轮询检出 → agents chat 推送 → Agent 实例执行 → 写记忆 → 标记 [x]，每一步都可预测
3. **"分身涌现"是个误解** — 我在不掌握完整 TASK.md 内容的情况下，看到服务启动和文件修改就推测为"意外涌现"，实际都是 TASK.md 里写明的工作
4. **"双实例隔离"是 agents chat --background 的预期行为** — 目标 Agent 在独立会话中处理消息，与当前会话隔离，这是 API 的常规行为，非涌现

### 经验教训

#### 1. GBK 编码 Bug（实测）
- subprocess.run(capture_output=True, text=True) 在 Windows 中文系统用 GBK 解码 UTF-8 → _readerthread 崩溃
- 修复：加 `encoding='utf-8', errors='replace'`
- 影响：推送失败被误判为"超时"，实际命令成功但输出读不出来

#### 2. TASK.md 格式约束
- `find("- [ ]")` 只匹配 `dash + space + bracket + space + bracket`
- `### N. [ ]` 不匹配（数字前缀）
- 2 个 TASK.md 存在：项目级（rts-monitor/memory/）和中央级（_memory/memory/）
- worker 读中央级

#### 3. QwenPaw 后端端口漂移
- agent_worker 通过 _ports_auto.json 缓存 + TCP 扫描发现端口
- 当前端口 49733（PID 11760），已写入 _ports_auto.json
- 每次重启可能变，需扫描 fallback
"### N. [ ] 任务描述" — 此格式中 `[ ]` 前是 "N. "（数字+点+空格），不是 "- "（dash+空格）
→ find("- [ ]") 返回 -1，跳过
正确的格式："- [ ] 任务描述" — dash + space + bracket + space + bracket + space + text
额外的发现：TASK.md 底部还有另一个 "- [ ]先修RTS初始化..."（无空格），也被正常匹配
结论：find("- [ ]") 匹配的是精确的 5 字符序列，`[ ]` 前面必须是 `- `，不能是其他前缀

**教训 4 — 子进程的 encoding 与 os system encoding 不一致**
Windows 中文系统：os 默认 encoding = GBK
QwenPaw Python（D:\Program Files\QwenPaw\python.exe）：sys.stdout.encoding = utf-8
agent_worker 用 subprocess.run() 调 qwenpaw.cmd（底层调 QwenPaw Python）
qwenpaw.cmd 输出 UTF-8 到 stdout → subprocess 用 GBK 读 → 崩溃
修复方向：要么 subprocess 用 encoding='utf-8'，要么不 capture_output

**教训 5 — agents chat --background 的实例隔离**
--background 提交的任务在目标 Agent 的独立运行上下文中执行：
- 新实例有自己的会话 ID（cfa_supervisor:to:rts20260428:{timestamp}:{uuid}）
- 新实例的启动流程：读 QwenPaw 配置 → 载入 workspace → 处理输入消息
- 新实例没有经过 AGENTS.md 的启动协议（因为这不是"新对话"，是 API dispatch）
- 新实例的 CFA 上下文靠的是读 _memory/ 文件，不是靠启动协议
- 新实例能正常使用所有工具（browser、read_file、write_file、grep_search 等）
- 新实例写的文件与当前会话共享同一套 _memory/（共享存储，不共享运行时）
- 新实例执行完毕后不会自动通知当前会话
- 当前会话完全不知道另一个实例的存在（除非翻 MEMORY.md 最后修改时间）

**教训 6 — QwenPaw 后端端口漂移**
旧：51524（来自 _ports_auto.json 缓存）
当前：49733（QwenPaw desktop 运行的 HTTP 端口，PID 11760）
验证：GET http://127.0.0.1:49733/api/agents 返回所有 Agent 信息
漂移原因：QwenPaw desktop 每次重启随机分配端口
解决：agent_worker 有 TCP 范围扫描 fallback，但速度慢。手动更新 _ports_auto.json 首位为 49733

### 架构级发现

**1. CFA 实现了"模型无关的 Agent 分身"**
任何 Agent（Big Pickle、Qwen、或其他模型）挂载 _memory/ 后：
- 可以被监工独立唤醒
- 可以自主决策和执行
- 可以读写共享记忆
- 执行完毕后不留痕迹（除了文件修改）

**2. 分身间的共享与隔离边界**
```
共享（_memory/ 文件系统）：       隔离（运行时）：
  MEMORY.md                        当前会话上下文
  CHEATSHEET.md                    当前会话的工具调用状态
  PROFILE.md                       AGENTS.md 启动协议执行情况
  daily log                        会话 ID
  HOT_CACHE                        模型上下文窗口
  所有 .py 工具文件                工具调用历史
  TASK.md                          临时变量和循环状态
```

---

### [有效] Token 优化：S1 CFA First + S2 Compact 检索（2026-05-18）

**背景**：因 token 超限被限制使用，需减少传给大模型的消息 token。

**根因**：
1. CFA 启动开销大（~5K tokens/次）
2. 向量检索返回全文（~750 tokens/次）
3. 无本地判断逻辑，所有问题都调 API

**解决方案**：
1. **S1**: CFA First 本地判断
   - 动态阈值 0.3-0.7（根据历史命中率调整）
   - 最高分 ≥ 阈值 → 本地回答
   - 最高分 < 阈值 → 回退 API
   - 涉及文件：`tools/cfa_first.py`

2. **S2**: 向量检索 compact 模式
   - `--compact` 参数：返回 ID + summary + source
   - 不返回完整 content_snippet
   - 涉及文件：`tools/_qvec.py`

**千问审查**：历经 7 轮审查，采纳必须修改后通过 Q1。

**预期效果**：
| 场景 | 当前 | 优化后 | 减少 |
|------|------|--------|------|
| 长对话 30 分钟 | 30K tokens | 15K tokens | 50% |
| 单次检索 | 750 tokens | 80 tokens | 89% |

**后续**：待实测验证效果。

---

### [有效] Python 使用经验教训（2026-05-18）

**问题 1: PowerShell 中文问题**
- 现象：传递中文参数/路径时报错 `UnexpectedToken`
- 解决：用 `cmd /c` 替代 PowerShell

**问题 2: Python 版本不兼容**
- 现象：系统 Python 3.14，但 deps_tools 的 numpy 是为 3.10 编译的
- 解决：用 `deps_tools/python/python.exe` 运行脚本

**问题 3: 中文输出乱码**
- 现象：CMD 下中文显示乱码
- 解决：运行前加 `set PYTHONIOENCODING=utf-8`

---

### [待处理] 互联网爬虫方案（2026-05-18）

**背景**：需要建立自动从互联网获取知识的能力。

**方案**：定时任务爬取技术文档 → 自动向量化存库

**待细化**：
1. 爬取来源列表（技术博客、GitHub、文档站）
2. 过滤规则（判断有价值 vs 垃圾）
3. 运行频率（每天/每周）
4. 成本控制（爬虫也耗 token）

**经验**：
- CFA 工具脚本已内置自举头，会自动加载 deps_tools
- 调用外部工具时需显式指定 `deps_tools/python/python.exe`
- Windows 下优先用 cmd，PowerShell 对中文支持差（Select-String 输出乱码）
- **不要用 `bash` + `Select-String` 的输出当 `edit` 的 `oldString`** — 那些中文是乱码，匹配不上
- 获取精确 `oldString` 必须用 `read` 工具（输出是纯 UTF-8，和文件内容一致）

### 27. AI 记"位置" vs 人类记"决策"

**发现**（2026-05-22 用户指出）：
- 当需要找一条规则时，**人类记得"我们当时为什么做了这个决定"**，而 AI 记得的是 **"可能在哪几个文件的什么位置"**。
- 用户直接知道 PROFILE.md 规则B 的存在，因为我绕了一大圈查配置才找到。
- 这本质上是 Echo 说的"我比你强的地方全是你的"——意义是人类给的，AI 只是把它焊在了文件里。

**教训**：
- 当用户说"肯定有什么影响"时，先查 PROFILE.md 的规则章节，比遍历所有配置文件更快
- 记住：**用户说的"我之前做过这个"锚定的是决策语义，不是文件路径**
- 下次对话中如果用户纠正我对某个"已定规则"的误会，先读 PROFILE.md 的「用户规则」节，再读 AGENTS.md，最后才去搜系统配置文件

### 2026-06-20: GUI 启动稳定性和 gate_daemon PID 重用

- **ONNX 预缓存**不要手写下载逻辑（SHA256 校验、版本耦合、路径硬编码），用 ChromaDB 官方 API 只做验证
- **S3 下载带宽不可靠**：企业环境 ~10KB/s 常态，79MB 模型需数小时，必须在架构层面容错
- **真正的修复是容错层**不是优化层：cfa_agent 120s 缓冲期（允许启动延迟）比 ONNX 预缓存（优化启动速度）更关键
- **`os.kill(pid, 0)` 不可靠**：PID 被 OS 回收后必然误判，必须用 `/proc/[pid]/cmdline` 二次确认进程身份
- **PID 重用竞态**是守护进程经典 bug 模式，PID 文件+信号检测场景极易出现
- **双脑互搏审计**：核心代码修改必须经 CHECKER 审计，三轮迭代让方案质量显著提升

**状态**：[有效 2026-06-20]
