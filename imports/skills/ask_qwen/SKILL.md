---
name: ask_qwen
description: "Use the Qwen (千问) browser page as a powerful LLM consultant. When facing complex coding/design/debugging tasks beyond your capability, open this URL, type the question into the Qwen chat, take a snapshot of the answer, then use that answer to guide your work."
metadata:
  builtin_skill_version: "2.0"
  qwenpaw:
    emoji: "🧠"
    requires:
      - browser_use
---

# Qwen 千问 咨询技能

当你遇到复杂问题（代码编写、方案设计、Bug排查、架构决策等），而你自己能力不足以给出可靠答案时，使用本技能。

**核心流程**：打开千问浏览器 → 输入问题 → 获取答案 → 将答案转化为行动。

## 前提

- **千问浏览器地址**：`https://www.qianwen.com`（Qwen3.5 版本，更精炼、方案规划能力强）
- ~~旧版地址 `https://chat.qwen.ai`（Qwen3.6-Plus，回复过长、方案规划偏弱）不再使用~~
- **登录状态**：千问3.5 使用验证码登录，由**用户手动登录**维护会话。登录成功后浏览器会保持 cookie 状态，后续提问无需重复登录。
- 本技能依赖 `browser_use` 工具
- page_id 统一用 `"qwen"`，避免与其他浏览器操作冲突
- **浏览器模式**：默认使用 **headless 模式**（内置无头浏览器，不弹窗、不占用户屏幕）。用户已登录且 cookie 持久化，无需可见窗口。
  - 如果用户需要重新登录 → 临时使用 `headed=true` 启动可见窗口，让用户手动扫码/验证码登录
  - 登录成功后退出 headed 模式，切回 headless 继续使用
- **发送方式**：千问3.5 支持两种发送方式：
  1. **Enter 键发送**（推荐）：在输入框打字后按 Enter 发送（`action=press_key, key="Enter"`）
  2. **按钮发送**：点击"发送消息"按钮（先用 snapshot 获取 ref）

## 标准操作流程

### Step 0: 启动浏览器（如需）

如果浏览器尚未启动，使用 headless 模式（无窗口，更快）：

```json
{"action": "start", "headed": false}
```

> 仅在用户需要重新登录时使用 `headed=true`（弹出可见窗口让用户扫码）。

### Step 1: 打开/重置千问页面

```json
{"action": "open", "page_id": "qwen", "url": "https://www.qianwen.com"}
```

如果之前已有千问页面打开：
- **想继续上次对话** → 直接使用现有 `page_id="qwen"`
- **想开始新话题** → 先 snapshot 找到"新建对话"按钮并点击，清空上下文

> ⚠️ **经验教训**：
> - 千问页面如果长时间不操作，refs和页面状态可能会失效。如果你发现 type / click 报错显示"strict mode violation"或元素找不到，请**重新 navigate** 到千问 URL 再试。
> - qianwen.com 有会话过期机制，如果发现页面跳转到登录页，通知用户重新登录。

### Step 2: 获取最新 refs（每次必须做）

调用 snapshot 获取当前页面的元素引用：

```json
{"action": "snapshot", "page_id": "qwen"}
```

从结果中找：
- **输入框**：`textbox` 元素，placeholder 为"向千问提问" → 记下它的 `ref`
- **发送方式**：
  - 新页面（qianwen.com Qwen3.5）：snapshot 中有"发送消息"按钮，也可用 **Enter 键** 发送（推荐）
  - ~~旧页面（chat.qwen.ai Qwen3.6-Plus）不再使用~~

> 🎯 **重点**：refs 每次页面刷新/导航都会变，**绝对不能**硬编码 ref。必须先 snapshot 再操作。

### Step 3: 撰写并输入问题

```json
{"action": "type", "page_id": "qwen", "ref": "<输入框的ref>", "text": "<问题>"}
```

**🎯 提问黄金法则**（实战总结）：

| 原则 | 说明 | 好例子 | 差例子 |
|------|------|--------|--------|
| **给上下文** | 附上代码片段、文件路径、行号 | "data_server.py 中 api_kline 函数第120行，count*7+30 导致锁阻塞" | "周K线卡住了" |
| **说清楚目标** | 你想要什么结果 | "让推送和弹窗始终显示中文名" | "修复中文名" |
| **给备选方案** | 提供 2-3 个选项让千问帮你权衡 | "方案A减少请求量，方案B加缓存，哪个更合适？" | "怎么办？" |
| **一次一问** | 复杂任务拆成多个子问题依次问 | 先问中文名根因，再问长周期优化，最后问去重 | "帮我修好所有bug" |

### Step 4: 发送问题

千问3.5 支持两种发送方式：

**方式一（推荐）**：输入问题后按 **Enter 键** 发送：

```json
{"action": "press_key", "page_id": "qwen", "key": "Enter"}
```

**方式二**：点击"发送消息"按钮发送（如果 snapshot 中能找到该按钮的 ref）：

```json
{"action": "click", "page_id": "qwen", "ref": "<发送按钮的ref>"}
```

> ⚡ 优先尝试 Enter 键发送（更快，不依赖 ref 变更）。如果 Enter 键无效（例如多行输入模式下），再回退到点击"发送消息"按钮。

### Step 5: 等待并获取答案

千问生成答案需要时间（5-30秒）。策略：

```json
// 等 5 秒后第一次 snapshot
{"action": "snapshot", "page_id": "qwen"}

// 如果还在生成中（停止回答按钮可见），再等几秒
```

从 snapshot 结果中提取千问回复。注意：
- snapshot 输出可能被截断（只显示开头部分）
- 如果回复不完整，等几秒再 snapshot
- 如果有"停止回答"按钮 → 千问还在生成中，继续等
- 完整回复特征：底部有输入框，发送按钮是 disabled 状态

### Step 6: 评估答案并行动

千问的答案**不一定完全准确**，需要你理性判断：

1. ✅ **直接可用**：千问给出了具体的代码修改方案，与你的项目结构匹配 → 照做
2. 🤔 **需要调整**：方案方向正确，但推荐的工具/库不适用（如推 AkShare 但你用 pytdx）→ 取其思路，用自己的工具实现
3. ❌ **不够清晰**：答案太笼统 → 追问（返回 Step 3）
4. 🔄 **可以追问**：千问回答了第一步后，可以继续追问深入

### Step 7: 多轮对话（追问技巧）

如果千问的答案不够完整，或你想深入某个方向：

1. 先 snapshot 获取当前页面最新的 refs（页面状态变了，refs 会更新）
2. 然后 type 你的追问到输入框
3. 点击新的发送按钮

### Step 8: 完成后的清理（可选）

处理完毕后，点击"新建对话"清空历史，为下次咨询腾出上下文空间。

## 注意事项

### ⚠️ 页面维护
- **不要关闭千问页面**，保持 `page_id="qwen"` 活跃
- 如果操作时报错 `Page not found` → 用 `action=open` 重新打开
- 如果报错 `strict mode violation` → 页面状态改变导致 ref 过期，重 snapshot 获取新 refs

### 🧠 提问策略（持续升级中）

以下是从实战中总结的技巧，请在实际使用中持续更新：

1. **先自己分析，再问千问**：不要完全依赖千问。先读代码、定位根因，再问千问要方案。这样千问的答案才有针对性。
2. **千问用于验证和补全**：你自己已经分析出方向，但不确定对不对，或者知道要做什么但不知道怎么实现——这是千问最有价值的使用场景。
3. **给出你的分析结论**：在问题中先说明"我已经定位到根因是xxx"，千问会基于你的分析给出更精准的答案。
4. **让千问对比方案**：有多个选项时，把选项都列出来让千问帮你分析利弊。
5. **长周期任务分批问**：不要一次问4个任务，拆成独立的子问题一个个问，每个问题给足上下文。

### 🔄 恢复流程

| 症状 | 操作 |
|------|------|
| `Page 'qwen' not found` | `{"action": "open", "page_id": "qwen", "url": "https://www.qianwen.com"}` |
| `strict mode violation` | snapshot 获取新 refs，重试操作 |
| 页面空白/URL不对 | navigate 或重新 open |
| 输入框找不到 | 检查页面是否加载完成，可能被弹窗遮挡 |
| snapshot 内容为空 | 可能是反爬检测，尝试 navigate 刷新 |
| 页面跳转到登录页 | 通知用户：千问3.5 会话已过期，请重新登录 www.qianwen.com |

## 典型使用场景

| 场景 | 提问示例 |
|------|---------|
| Python 后端 Bug | "我的 data_server.py 中 long-period K-line 复权导致数据断开，代码在 [行号]，使用 pytdx + threading.Lock。方案A减少count，方案B加缓存，哪个更合适？" |
| 前端 React 问题 | "App.tsx 中 useEffect 在 [行号] 处依赖数组是 [xxx]，导致 [yyy 问题]，应该怎么修复？代码片段：[粘贴]" |
| 信号去重逻辑 | "我需要修复信号去重，现有去重 key 是 symbol+date+indicator+direction+period。问题是 [具体现象]。我的分析是 [你的分析]。" |
| 架构设计 | "我想重构推送架构，把聚合和单条推送到离，现状是 [代码结构]。方案A [描述]，方案B [描述]，哪个好？" |
| 性能优化 | "单线程 HTTP Server 中 _tdx_lock 持有耗时操作导致阻塞，代码在 data_server.py [行号]，怎么优化？" |
