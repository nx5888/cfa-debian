# 中央记忆库 — 启动清单 <!-- L0_CHECK -->

> **每次会话第一件事**：执行项目 AGENTS.md 的「启动协议 — Phase 0 + Phase 0.5 + Phase 1」（容错检查 + CFA 认知灌输 + 完整性/初始化/依赖/TASK.md，<10s）。
> 本文件（CHEATSHEET.md）是中央记忆库的 L0 索引，按需在 Phase 2（首次工作命令）时读取。
> **迁移指南**：拷贝 `_memory/` 到新项目后，重写所有 `[项目特定]` 章节即可。

---

## 🧠 记忆映射表（通用规则）

对话中发现任何新信息，按此表自动分流写入，**不等用户说"记住这个"**：

| 遇到什么信息 | 写入哪个文件（相对 `../_memory/`） | 示例内容 |
|------------|------------|---------|
| 新项目路径、工作目录 | CHEATSHEET.md（项目）+ PROFILE.md（本地环境） | `D:\workspace\xxx\` |
| NAS、服务器、硬件设备 | PROFILE.md（本地环境/设备） | `\\NAS\share\` |
| 开发工具、语言版本 | CHEATSHEET.md（项目或配置） | Python 3.12、Node 版本 |
| 用户个人背景、习惯、偏好 | PROFILE.md（用户资料） | 职业经历、工作习惯 |
| 架构决策、Bug根因、教训 | MEMORY.md（经验教训 [有效]） | 黑屏根因、pytdx线程安全 |
| 构建命令、配置技巧 | CHEATSHEET.md（构建命令/配置） | build_data_server.bat |
| 用户反馈、评价、不满 | PROFILE.md（行为画像） | 对广播链的评价 |
| GitHub token / NAS 密码 / API key | `skills/fndepot/vault.py`（加密凭据库） | AES-GCM 加密，禁止明文 |
| fpk 打包 / FnDepot 应用源 | `skills/fndepot/SKILL.md` | 打包 → 推送 GitHub FnDepot 仓库 |

**操作流程**：识别类型 → 读目标文件当前内容 → 追加/更新 → 再继续回答问题。
**核心铁律**：信息出现即记录，先写再回答。**不执行补缺直接硬答 = 违规**。

#### ⚡ 歧义处理优先级
当一条信息匹配多个目标时：

| 优先级 | 规则 | 说明 |
|--------|------|------|
| 1 | **有明确唯一匹配** → 直接写入 | 如"新项目路径"只去 CHEATSHEET+PROFILE |
| 2 | **跨 L1/L2/L3 但方向清晰** → 写入所有匹配文件 | 如修改构建命令同时影响 CHEATSHEET(配置) 和 MEMORY(教训) |
| 3 | **跨类歧义（L1↔L2、配置↔教训等）** → **暂存 L4 日志** | 写入当日 daily log `memory/YYYY-MM-DD.md`，标记 `[歧义待归类]`，由 consolidat 二次判断 |
| 4 | **完全无法归类** → 暂存 L4 日志 | 同上 |

**判断方法**：3 秒自问"这条信息最像映射表中的哪一类？"→ 有明确答案走 1/2，犹豫走 3。

---

## 🔧 工作空间清单（[项目特定] — 迁移时重写）

### 主要项目
| 项目 | 路径 | 说明 |
|------|------|------|
| RTS Reference | `D:\workspace\RTS-reference\rts-monitor` | 股票量化交易系统（当前主要维护） |
| RTS 历史存档 | `D:\workspace\rts-monitor_Dev\` | RTS 历史版本备份，含旧版 data_server.py、完整项目备份 |
| GDZ_gj | `D:\workspace\GDZ_gj\` | 另一个开发项目 |
| Chat2API | `D:\workspace\Chat2API-main\dist\build-output\` | Portable 版源码构建输出 |

### 工具
| 工具 | 路径 | 说明 |
|------|------|------|
| Umi-OCR | `D:\workspace\Umi-OCR-main\Umi-OCR-dev\` | 离线 OCR，Agent 截图文字识别 |
| Python（含第三方优化版 pytdx） | `D:\Python312\` | **开发/构建都只能用这个 python**，QwenPaw 自带的 3.10 无 pytdx |

### NAS
| 设备 | 路径 | 用途 |
|------|------|------|
| NAS 共享 | `\\NX5888-NAS\` | 备份开发工作区、存放历史源码 |
| NAS 工作区备份 | `\\NX5888-NAS\program\qwenpaw\data\workspaces` | 项目备份目标路径 |

---

## ⚙️ 构建命令 / 配置（[项目特定] — 迁移时重写）

> ⚠️ **【强提示】Windows 中文路径/输出问题**：PowerShell 对中文有问题，**用 cmd 替代**

### ⚡ 双端构建（都要跑！）
```bash
# Python 后端改了 → 跑这个
build_data_server.bat

# 前端/Rust 改了 → 跑这个
build_tauri.bat
```
**⚠️ 修改 Python 后端只跑 `build_tauri.bat` 不生效。反之亦然。两端的改动需要分别打包。**

### 开发调试
```bash
# 前端开发调试（Vite 热更新）
npm run dev

# TypeScript 类型检查
npx tsc --noEmit

# Tauri 构建（含前端编译 + Rust 编译）
npx tauri build --no-bundle
```

### 后端诊断
```bash
# 健康检查
curl http://127.0.0.1:8765/health

# 日志（20条）
curl http://127.0.0.1:8765/log/tail?count=20

# 日志（仅警告+错误）
curl "http://127.0.0.1:8765/log/tail?count=50&level=WARNING"

# 搜索缓存状态
curl http://127.0.0.1:8765/refresh_names_progress

# 搜索测试
curl -s --get --data-urlencode "q=贵州" --data-urlencode "limit=3" "http://127.0.0.1:8765/search"

# 生成 search_cache.json（首次冷启动用）
python gen_search_cache.py

# K线数据
curl "http://127.0.0.1:8765/kline?symbol=sz002415&period=1d&count=100"

# 搜索
curl "http://127.0.0.1:8765/search?q=海康"
```

**⚠️ 路由路径是 `/xxx` 不是 `/api/xxx`**。路由定义在 `data_server.py` 的 `do_GET()` 和 `do_POST()` 中。

### 后端单独运行
```bash
python data_server.py
```

### 关键文件（[项目特定] — 迁移时重写）
| 文件 | 说明 |
|------|------|
| `data_server.py` | Python 后端 |
| `src/App.tsx` | 前端主组件 |
| `src/components/chart/KLineChart.tsx` | K线图表组件 |
| `src/lib/api.ts` | API 通信（含 WebSocket） |
| `src/stores/stockStore.ts` | Zustand 状态管理 |

---

---

## 🤖 QwenPaw 端口速查（2026-05-15 更新）

> ⚠️ **QwenPaw 每次重启端口会漂移**，不保证固定端口。监工脚本通过 FALLBACK_PORTS 列表自动扫描发现活动端口。

| 项目 | 值 | 说明 |
|------|-----|------|
| ✅ QwenPaw 后端 API 当前端口 | **127.0.0.1:49755** | `qwenpaw app --host 127.0.0.1 --port 49755` |
| ❌ 旧端口 62424 | 已失效 | QwenPaw 重启后端口漂移 |
| ❌ 旧端口 52804 | 已失效 | 此端口无任何进程监听，监工脚本已修正 |
| ❌ 旧端口 59669 | 已失效 | QwenPaw 重启后端口漂移 |
| 🔧 监工脚本 | `_memory/tools/qwenpaw.py` | 通过端口扫描自动发现活跃端口 |
| 🚫 `OLLAMA_HOST` | **对 QwenPaw 无效** | QwenPaw 不是 Ollama，绑定额用 `--host` 参数 |

### QwenPaw 当前进程结构
| PID | 组件 | 端口 | 命令 |
|-----|------|------|------|
| 11976 | backend | 62424 | `python -m qwenpaw app --host 127.0.0.1 --port 49755` |
| 8852 | desktop | — | `python -u -m qwenpaw desktop --log-level info` |

> ⚠️ 杀进程时勿用 `taskkill /f /im python.exe`（会杀 QwenPaw + Agent 自身），改用端口杀。

### [已确认] 62424 端口 API 可用
- ✅ `GET /api/agents` → 返回完整 JSON，rts20260428 在线
- ✅ `GET /api/models` → 返回 provider 列表，OpenCode 可用

---

## 🔴 禁忌（绝不再犯）

### 1. 🔴 忘记 Python 3.12 路径
开发/构建必须用 `D:\Python312\python.exe`。QwenPaw 自带的 Python 3.10 **没有 pytdx**。

### 2. 🔴 pytdx 是第三方优化版
不是官方 pip 版。源码：https://github.com/oneweek20169902/pytdx。位置：`D:\Python312\Lib\site-packages\pytdx`

### 3. 🔴 改代码前不备份
**铁律**：改任何文件前先 copy 到 `.bak.{YYYYMMDD_HHMM}`。特别核心文件：`data_server.py`、`App.tsx`。

### 4. 🔴 同个坑掉两次
查 MEMORY.md 的「经验教训」章节。特别是：
- **pytdx 不是线程安全的** — 所有操作必须持锁
- **前端 ms 后端 s 的单位转换** — 全链路每环节验证
- **搜索端点被误删过三次** — 需要结构级保护（独立 if 提前 return）

### 5. 🔴 覆盖备份文件
永远不要直接覆盖备份。必须先问用户"这是最终版本吗？确认覆盖？"

### 6. 🔴 跳过 qwen_api 技能
需要 AI 分析/设计/写代码时，**必须先用 qwen_api 技能**（`http://127.0.0.1:8080/v1`），秒级响应。不要自己硬扛或开浏览器版。

### 7. 🔴🔴🔴 黑屏 / Cannot access 'Oe' before initialization
**根因（反复确认）**：不是代码问题。是**后端双进程冲突**——两个数据服务器同时运行，争夺端口 8765/8766，WebView 初始化环境混乱。

**修复（背下来！）**：
```bash
# 1. 杀所有后端进程
taskkill /f /im rts-data-server.exe 2>nul
taskkill /f /im python.exe 2>nul

# 2. 确认端口释放
netstat -ano | findstr ":8765"

# 3. 只启动一个后端，再开前端
```

**证据**：干净版源码单独跑正常。双后端同时跑必出黑屏 + 随机错误（Oe/De 随机变）。
**不要做**：怀疑 Rolldown TDZ、循环依赖、模块顺序——已经全部排除。

### 8. 🔴🔴🔴 edit 不留验证、不留残余
每次 `edit_file` 后必须 `read_file` 验证。`"Text not found"` 时重读文件再试，**不准猜**。
删代码前必须问：这段是干什么的？删了谁依赖它？

### 9. 🔴🔴🔴 🔴🔴🔴 动手改代码前不问千问 — 最浪费时间的坑
**你觉得自己想清楚了 → 但千问总能补出盲点。** 这是反复证明的事实。
**铁律**：涉及代码修改的方案，改之前先整理好方案 → 用 `qwen_api` 技能让千问审查 → 再动手。

### 10. 🔴 绝不用 `taskkill /f /im python.exe`
会杀掉 QwenPaw！正确方式：
```bash
# 按窗口标题杀（安全）
taskkill /f /fi "WINDOWTITLE eq RTS-Backend" 2>nul

# 或按端口杀（最安全）
netstat -ano | findstr ":8765"
taskkill /f /pid <取到的PID>
```

### 11. 🔴 删文件前先读内容确认用途
脚本工具 / 配置文件必须备份到 `_restore_v93/`。查文件名审查清单（`_backup_copy.py`、`backup.py`、`_restore_v93/*` 等）。

### 12. 🔴 文件操作 10 秒内写 daily log
创建/删除/覆盖/移动非临时文件 → 记录操作类型、原位置、新位置、用途、备份位置。

### 13. 🔴 话题切换先写总结
当前结论写入 daily log + MEMORY.md + TASK.md（任务进行中时）。

### 14. 🔴 不要替用户做决定
用户连续 3 次表达同一方向时停止提相反方案。用户最终方案往往更成熟。

---

## 📦 千问 API 调用（qwen_api 技能）

```bash
# 最快方式
python skills\qwen_api\qwen.py "问题"
python skills\qwen_api\qwen.py -s "方案审查"
python skills\qwen_api\qwen.py -c "代码审查"
python skills\qwen_api\qwen.py -d "Debug分析"
```

- 常用模型：Qwen3.5-Plus（日常）、Qwen3-Max-Thinking（复杂设计/排查）
- 端点：`http://127.0.0.1:8080/v1`
- 服务检查：`curl http://127.0.0.1:8080/v1/models`

---

---

## 🛡️ 文件保护机制

关键文件 `_memory/*.md` 有自动保护机制：

### 备份位置
```
D:\workspace\_memory\.backup\
├── CHEATSHEET.md   ← 每次修改自动同步
├── MEMORY.md       ← 每次修改自动同步
└── PROFILE.md      ← 每次修改自动同步
```

### 启动校验
每次会话启动协议第 0 步自动执行：

#### Phase 0: 容错检查（<3s）
**目的**：确保 CFA 系统完整可用，避免启动后才发现缺失文件或依赖问题。

**执行流程**：
```bash
# 1. 快速检查（Phase 1 核心文件）
python _memory_/tools/_startup_check.py --quick

# 2. 检查结果：
#    ✅ Phase 1 通过 → 继续 Phase 1/2/3
#    ❌ Phase 1 失败 → 生成报告 + 修复建议 → 请求用户介入

# 3. 首次工作命令前（完整检查）
python _memory_/tools/_startup_check.py --full

# 4. 发现问题时自动修复
python _memory_/tools/_startup_check.py --fix
```

**检查内容**：
- **Phase 1 核心文件**：MEMORY.md / AGENTS.md / CHEATSHEET.md / TASK.md
- **Phase 2 缓存系统**：HOT_CACHE.md / KEYWORD_INDEX.json / ASSOCIATIVE_INDEX.json
- **Phase 3 向量检索**：_qvec.py / _auto_index.py / cnx_chroma.py / vector_db
- **依赖检查**：deps_tools/_site / chromadb 导入测试
- **闸门检查**：_gate_checker.py / 闸门状态

**容错机制**：
| 问题 | 自动修复 | 需要用户确认 |
|------|----------|------------|
| 缺失核心文件 | ❌ 无法自动创建 | ✅ 需要用户介入 |
| 依赖导入失败 | ⚠️ 提示运行 _ensure.bat | ✅ 需要用户确认 |
| 向量库不存在 | ⚠️ 提示运行 --init | ✅ 需要用户确认 |
| 闸门状态损坏 | ✅ 自动重置 | ❌ |

#### L0_CHECK 标记校验
- 读 CHEATSHEET.md 首行，检查是否包含 `L0_CHECK`（纯 ASCII 标记，避免 GBK/UTF-8 编码问题）
- ❌ 不匹配 → 从 `.backup/` 自动恢复 → 写 daily log 告警

### 写入同步
每次 Agent 更新 `_memory/` 下关键文件后，自动备份到 `.backup/`。
**不需要手动触发**，写入后自动执行。

### 手动检查
```bash
# 跨平台（Python 3+，推荐）
python _memory/_check.py

# 或系统特定
# Windows:  _memory/_check.bat 或 _memory/_check.ps1
# Linux:    python3 _memory/_check.py
```

### 记忆清理
```bash
python _memory/_cleanup.py
# 动作：>14天日志移入 archive/，>30天从 archive 删除
```

### 首次初始化（重装/迁移后）
```bash
# 自动检测系统、创建备份、生成 manifest
python _memory/_init.py
```

### 跨平台兼容说明
| 脚本 | 平台 | 说明 |
|------|------|------|
| `_check.py` | 全平台 | 主校验脚本，无外部依赖 |
| `_init.py` | 全平台 | 系统初始化+OS检测 |
| `_check.ps1` | Windows | PowerShell 封装，调用 _check.py 逻辑 |
| `_check.bat` | Windows | CMD 封装，调用 _check.py 逻辑 |

### CFA 工具清单
| 文件 | 用途 |
|------|------|
| `_memory/_cache/DARK_KNOWLEDGE.md` | L2.5 暗知识层 — 失败的尝试 & 被否决的方案 |
| `_memory/tools/consolidate_weekly.py` | 周度记忆巩固脚本（每周五 9:00 cron 触发） |
| `_memory/tools/qwen_gate.js` | Qwen Gate 物理闸门（编辑前审查） |
| `_memory/memory/consolidate/` | 周度 consolidation 报告输出目录 |
| `_memory/tools/cnx_chroma.py` | CFA 向量库核心组件（BGE中文模型，131条） |
| `_memory/tools/_qvec.py` | MFLOW 2.0 向量搜索（`--ripple`涟漪模式，`--source`过滤） |
| `_memory/tools/_ripple.py` | 涟漪检索专用（两跳+实体提取+关联索引） |
| `_memory/tools/_auto_index.py` | 自动索引钩子（管理 ASSOCIATIVE_INDEX.json） |
| `_memory/_cache/ASSOCIATIVE_INDEX.json` | 关联索引（335个关键词→vid映射，80%覆盖率） |
| `_memory/vector_db/` | ChromaDB 持久化目录（含 `chroma.sqlite3`） |

### 向量搜索命令
```bash
# 快速查询（MFLOW 2.0 标准版）
python _memory/tools/_qvec.py "查询"                  # 基础搜索
python _memory/tools/_qvec.py "查询" --ripple          # 涟漪二跳
python _memory/tools/_qvec.py "查询" --source MEMORY.md # 按源过滤
python _memory/tools/_qvec.py "查询" --json            # JSON 输出

# 涟漪检索（专用版，更多细节）
python _memory/tools/_ripple.py "查询"                 # 标准涟漪
python _memory/tools/_ripple.py "查询" --detail        # 含详细内容
python _memory/tools/_ripple.py "查询" --no-assoc      # 跳过关联索引

# 关联索引管理
python _memory/tools/_auto_index.py --init             # 全量重建
python _memory/tools/_auto_index.py --sync             # 补齐缺失
python _memory/tools/_auto_index.py --stats            # 健康统计
python _memory/tools/_auto_index.py --init --use-llm   # LLM 提取关键词（慢）

# 向量库操作
python _memory/tools/cnx_chroma.py --query "查询"
python _memory/tools/cnx_chroma.py --init
python _memory/tools/cnx_chroma.py --stats
```

### 监工系统命令
```bash
# 双模式唤醒（新）
python _memory/tools/agent_worker.py --wake-mode api --text "任务描述"
python _memory/tools/agent_worker.py --wake-mode gui --text "任务描述"

# 轮询模式（旧）
python _memory/tools/agent_worker.py                    # 前台死循环
python _memory/tools/agent_worker.py --once             # 执行一次待办
```

### qwen_api 调用
```bash
# 主脚本（多主机 fallback，跨系统迁移）
python _memory/skills/qwen_api/qwen.py "问题"                           # 默认
python _memory/skills/qwen_api/qwen.py -s "方案审查"                    # 方案审查
python _memory/skills/qwen_api/qwen.py -c "代码审查"                    # 代码审查
python _memory/skills/qwen_api/qwen.py -d "报错分析"                    # Debug
python _memory/skills/qwen_api/qwen.py -m Qwen3-Max-Thinking "分析"     # 指定模型
python _memory/skills/qwen_api/qwen.py --list                           # 列出可用模型

# 环境变量覆盖（迁移时设置）
set QWEN_API_HOST=127.0.0.1
set QWEN_API_KEY=sk-xxx
set QWEN_FALLBACK_HOSTS=10.0.0.11:8080:sk-yyy

# 共享配置模块（所有脚本统一引用）
# _memory/tools/_qapi_config.py
```

*最后更新：2026-05-16（新增 NAS 备份路径 + Web 面板登录鉴权 + 负载均衡配置）*

---

### VM 环境 — Chat2API Management API（Linux/Debian）

**主机**：`10.0.0.11`（Debian 12, MiWiFi-CR8819-srv）
**Chat2API 部署**：`/opt/Chat2API/chat2api`（Electron 应用）
**运行方式**：systemd 服务（`chat2api.service`）+ xvfb-run 虚拟显示器
**代理端口**：8080（已运行 3天+，7 个提供者，14 个账号全部 active）
**管理 API 地址**：`http://10.0.0.11:8080/v0/management/*`
**管理 API 密钥**：`mgmt_79188b35-69f2-445b-9c9b-9b713a6dcf27`
**数据存储**：`~/.chat2api/data.json`
  - Linux/xvfb 下 `safeStorage.isEncryptionAvailable()` 返回 false
  - 因此 electron-store 的 `encryptionKey` 不生效，数据为**明文 JSON**
  - 可通过 `python3 -c "import json; json.load(open('~/.chat2api/data.json'))"` 直接读取

**Management API 完整端点**（所有端点均需 `Authorization: Bearer <secret>` 头）：
- `GET/PUT /v0/management/config` — 读写完整配置
- `GET/PUT /v0/management/config/:key` — 单项配置读写
- `GET/POST/PUT/DELETE /v0/management/providers` — 提供者 CRUD（含 supportedModels 更新）
- `GET/POST/PUT/DELETE /v0/management/accounts` — 账号 CRUD（credentials 加密存储）
- `GET/POST /v0/management/proxy/status|start|stop|restart` — 代理控制
- `GET/DELETE /v0/management/sessions` — 会话管理
- `GET /v0/management/statistics` — 统计数据
- `GET/PUT/DELETE /v0/management/modelMappings` — 模型映射
- `GET/PUT/DELETE /v0/management/apiKeys` — API 密钥管理
- `GET/PUT /v0/management/toolCalling` — 工具调用配置

**CLI 工具**（安装在 VM 上）：
```bash
# 查看状态
~/bin/chat2api-config status
~/bin/chat2api-config providers
~/bin/chat2api-config accounts

# 修改模型列表（无需重启服务）
~/bin/chat2api-config providers models qwen add Qwen3.5-Plus
~/bin/chat2api-config providers models qwen remove Qwen3-Flash

# 读写配置
~/bin/chat2api-config config get proxyPort
~/bin/chat2api-config proxy restart
```

**SSH 访问**：`ssh -i ~/.ssh/id_ed25519 debian@10.0.0.11`

**方案落地**：后台服务 24/7 稳定运行 + `chat2api-config` CLI（后续可做轻量 Web 配置面板，浏览器访问，无需启动 Electron GUI，避免 GPU 进程中断）

---

### NAS 专用文件夹（agent 备份）

**NAS 路径**：`\\10.0.0.159\Admin file\agent`
**访问方式**：
- 局域网：本地直接存取（SMB/CIFS，Windows 文件管理器）
- 外网：通过 BossR 使用 NAS Web GUI 存取

**用途**：Agent 重要文件的备份存档
- `chat2api_web/2026-05-16_phase1` — chat2api-web 初始版源码
- `chat2api_web/2026-05-16_final` — chat2api-web 带登录鉴权的最终版源码
- 新增/修改的 VM 部署文件，必须同步到此目录备份

---

### Chat2API Web 配置面板

**面板地址**：`http://10.0.0.11:8081`
**部署路径**：`/home/debian/chat2api-web/`（VM）
**源码备份**：`\\10.0.0.159\Admin file\agent\chat2api_web\`

**登录密码**（默认，可通过环境变量 `WEB_PASSWORD` 修改）：`chat2api_web_2026`
**鉴权方式**：Bearer token 登录（无状态，无 session，重启密码不变）

**后端**：纯 stdlib `http.server` + `requests`，零外部依赖
**前端**：单页 HTML/CSS/JS，深色主题，无构建
**服务管理**：
```bash
ssh debian@10.0.0.11
systemctl --user status chat2api-web
systemctl --user restart chat2api-web
journalctl --user -u chat2api-web -n 50 -f
```

**当前功能**：
- Dashboard 概览（提供者/账号/模型数量、运行状态）
- Provider 管理（列表、启用/禁用、模型增删、展开查看绑定的 accounts 及用量）
- Account 监控（日用量、总请求数、上次使用时间，按 provider 分组）
- 代理控制（启停、状态、统计）
- 负载均衡策略配置（下拉选择 round-robin/weight 等）
- 配置只读查看
- **登录鉴权保护**（所有 API 需 Bearer token）

---

### Chat2API + OpenCode Zen 多密钥负载均衡方案（2026-05-18）

**问题**：OpenCode 原生不支持同一 provider 多 API key 自动均衡。
**方案**：通过 chat2api 作为网关 + 自定义 provider + 多 account + round-robin 实现。

**链路**：
```
OpenCode → opencode.jsonc 自定义 provider → chat2api (10.0.0.11:8080/v1)
  → chat2api 负载均衡 (round-robin)
    → OpenCode Zen 账户1 (key1) → https://opencode.ai/zen/v1/chat/completions
    → OpenCode Zen 账户2 (key2) → https://opencode.ai/zen/v1/chat/completions
    → OpenCode Zen 账户3 (key3) → https://opencode.ai/zen/v1/chat/completions
```

**chat2api 能力确认**：
- `custom.ts` 支持添加任何 OpenAI 兼容 API 端点作为供应商
- `authType: "token"` 提供 apiKey 凭据字段，适配 OpenCode Zen
- `loadbalancer.ts` 实现了三种均衡策略（round-robin / fill-first / failover）
- 每个 provider 下可创建多个 account（各一个 API key）
- Management API 端点：`POST /v0/management/providers` + `POST /v0/management/accounts`

**Step 1 — 添加 OpenCode Zen 为自定义 provider**：
```bash
curl -X POST http://10.0.0.11:8080/v0/management/providers \
  -H "Authorization: Bearer mgmt_79188b35-69f2-445b-9c9b-9b713a6dcf27" \
  -H "Content-Type: application/json" \
  -d '{
    "name": "opencode-zen",
    "authType": "token",
    "apiEndpoint": "https://opencode.ai/zen/v1",
    "headers": {},
    "supportedModels": [
      "deepseek-v4-flash-free", "minimax-m2.5-free", "nemotron-3-super-free",
      "big-pickle", "gpt-5.5", "gpt-5.4", "gpt-5.4-mini",
      "claude-sonnet-4-6", "claude-haiku-4-5",
      "gemini-3.1-pro", "gemini-3-flash",
      "qwen3.5-plus", "qwen3.6-plus", "glm-5.1", "glm-5", "kimi-k2.5", "kimi-k2.6"
    ],
    "credentialFields": [
      {"key": "apiKey", "label": "OpenCode Zen API Key", "type": "password"}
    ]
  }'
```

**Step 2 — 添加多个 OpenCode Zen 账户**：
```bash
curl -X POST http://10.0.0.11:8080/v0/management/accounts \
  -H "Authorization: Bearer mgmt_79188b35-69f2-445b-9c9b-9b713a6dcf27" \
  -H "Content-Type: application/json" \
  -d '{"providerId": "opencode-zen", "name": "zen-key-1", "credentials": {"apiKey": "oc_zen_key_1"}}'
```

**Step 3 — 设 round-robin**：
```bash
curl -X PUT http://10.0.0.11:8080/v0/management/config/loadBalanceStrategy \
  -H "Authorization: Bearer mgmt_79188b35-69f2-445b-9c9b-9b713a6dcf27" \
  -H "Content-Type: application/json" \
  -d '"round-robin"'
```

**OpenCode 侧配置**（`~/.config/opencode/opencode.jsonc`）：
```jsonc
{
  "$schema": "https://opencode.ai/config.json",
  "provider": {
    "chat2api": {
      "npm": "@ai-sdk/openai-compatible",
      "name": "Chat2API Gateway",
      "options": { "baseURL": "http://10.0.0.11:8080/v1" },
      "models": { "deepseek-v4-flash-free": {}, "minimax-m2.5-free": {}, "nemotron-3-super-free": {}, "big-pickle": {} }
    }
  }
}
```

**负载均衡策略对比**：
| 策略 | 行为 | 适用场景 |
|------|------|---------|
| `round-robin` | 跨可用账户均匀轮转（默认） | 多 key 均衡负载 |
| `fill-first` | 优先用当前账户直到限额再切换 | 单 key 有日限额 |
| `failover` | 连续 3 次失败标记故障，1min 恢复 | 偶发 key 失效 |

---

## 🧩 CFA 认知织物（[项目特定]）

### 目录结构
| 路径 | 说明 |
|------|------|
| `_memory/` | 中央记忆库根目录 |
| `_memory/tools/` | CFA 工具脚本（_qvec.py, cnx_chroma.py, _ripple.py, _auto_index.py 等） |
| `_memory/deps_tools/` | CFA 独立依赖环境（_site/, models/, _bootstrap.py, _ensure.bat） |
| `_memory/deps_tools/_site/` | 自包含 Python 包（chromadb 1.5.9, sentence-transformers 2.7.0 等） |
| `_memory/deps_tools/models/` | BGE 中文模型（bge-small-zh-v1.5/, 91MB） |
| `_memory/vector_db/` | chromadb 向量库（chroma.sqlite3, 当前 331 条） |
| `_memory/_cache/` | 缓存（关联索引、热缓存、关键词索引等） |

### 关键命令
```bash
# 语义检索
python _memory/tools/_qvec.py "查询内容" --ripple --json

# 向量化重建（新增源后运行）
python _memory/tools/cnx_chroma.py --init

# 更新关联索引
python _memory/tools/_auto_index.py --sync

# 全量测试（10项）
python _memory/tools/_test_full.py

# 快速健康检查（7项）
python _memory/tools/_quick_test.py

# 依赖修复（QwenPaw 重装后）
_memory/deps_tools/_ensure.bat
```

### 关键配置
| 文件 | 说明 |
|------|------|
| `_memory/_vectorize_config.json` | 向量化源配置（30 个源，4 enabled） |
| `_memory/_cache/ASSOCIATIVE_INDEX.json` | 关联索引（关键词→vector_id 映射，388 条） |

### 向量化配置备忘（2026-05-20）
- **启动协议文件 3 个**（MEMORY.md / AGENTS.md / CHEATSHEET.md）: `enabled: false`，不被 `--init` 扫描
- **HOT_CACHE.md**: 不在 `_vectorize_config.json` 的 38 个源中，故意不向量化（高频速查无需语义检索）
- **懒同步**: `_bootstrap.py` 内置，每 10 分钟自动跑 `_auto_index.py --sync`
- **同步标记**: `_cache/.last_sync`（时间戳文件），首次写入后 spawn 后台进程防止并发

### BGE 模型 NaN 备忘
**2026-05-16 已修复**：从 ModelScope 重新下载 `model.safetensors` 消除 NaN。
**备份**：损坏版保留在 `models/bge-small-zh-v1.5/model.safetensors.nan_backup`。
**下次下载命令**：
```python
from modelscope import snapshot_download
snapshot_download('BAAI/bge-small-zh-v1.5', cache_dir='_memory/deps_tools/models')
```

---

### 故障排除指南

#### 检索结果为空或相关性差
- 检查关键词索引与关联映射是否最新
- 确认涟漪工具已启用（`--ripple`）
- 适当降低 `min_score` 或增加 `max_results`

#### 向量库异常
- 校验向量化配置（`_vectorize_config.json`）与模型路径
- 检查分区目录是否存在
- 必要时重建向量库（`cnx_chroma.py --init --reset`）

#### 写入失败或覆盖
- 检查备份协议与写操作日志
- 确认权限与磁盘空间
- 必要时回滚至最近备份（`.backup/` 或 `D:\CFA_bak`）

#### 智能体协作异常
- 核对 agent_worker 的任务分配与技能接口
- 检查 multi_agent_collaboration 的协议一致性
- 确认 rts_agent_server 的可用性

*最后更新：2026-05-18（新增故障排除指南）*
