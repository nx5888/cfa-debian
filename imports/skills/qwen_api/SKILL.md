---
name: qwen_api
description: "Direct HTTP API access to Qwen models (Qwen3.5-Plus, Qwen3-Max, etc.) via OpenAI-compatible endpoint at http://127.0.0.1:8080/v1. Use for quick AI consultation — low threshold, high frequency, automatic triggers."
metadata:
  builtin_skill_version: "2.0"
  qwenpaw:
    emoji: "🤖"
---

# 🚀 Qwen API 直调技能 v2

## 核心原则

**不用想，默认就调。** 调了大概率有用，不调大概率漏东西。

消除调用前的心理摩擦 — 不需要判断"这事值不值得问千问"，默认值就是值得。

---

## 触发机制（频谱触发）

### ⚡ L0 — 强制触发（无需判断，看到就调）

以下场景**必须**触发 qwen_api，不允许自己硬扛：

| 触发场景 | 原因 | 推荐模型 |
|----------|------|---------|
| 用户说"问千问"、"问AI"、"让千问看看" | 显式指令 | Qwen3-Max-Thinking |
| 读到了不认识的技术术语/缩写 | 避免瞎猜 | Qwen3.5-Plus |
| 看到了没见过的错误/异常信息 | 错误分析 | Qwen3-Max-Thinking |
| 任何报错信息（哪怕能看懂） | 交叉验证根因 | Qwen3.5-Plus / -d |
| 用户问"为什么"系统这样表现 | 深挖根因 | Qwen3-Max-Thinking |
| **每次准备改代码之前**（不再有例外） | 方案审查 | qwen.py -s |
| 每次写完代码后（超过5行） | 快速审查 | qwen.py -c |
| 涉及 **删除** 任何代码 | 确认无副作用 | Qwen3-Max-Thinking / -s |
| 用户表达不满/系统有异常表现 | 排查盲点 | Qwen3-Max-Thinking |
| 涉及多文件改动 | 避免遗漏关联 | Qwen3-Max-Thinking / -s |

### 🔄 L1 — 常规触发（主动询问千问意见）

以下场景应触发，除非有明确理由不调：

| 触发场景 | 推荐调用方式 |
|----------|-------------|
| 设计任何数据流/状态管理方案 | `qwen.py -s "方案描述"` |
| 选择技术方案（A vs B） | `qwen.py "对比A和B的优缺点"` |
| 性能优化建议 | `qwen.py "如何优化..."` |
| 回答用户任何技术问题前 | `qwen.py "用户问XX，我的回答思路是...有什么要补充的？"` |
| 重构逻辑时 | `qwen.py -s "重构方案"` |
| 不确定 API 行为/参数含义 | `qwen.py "XX参数在XXX中的含义"` |
| 配置项修改 | `qwen.py "改这个配置会影响什么？"` |
| **连续对话每5轮检查一次** | `qwen.py "当前讨论到XX，有没有遗漏的点？"` |

### 💡 L2 — 建议触发（能调则调）

| 触发场景 | 说明 |
|----------|------|
| 代码 review | `qwen.py -c "代码全文"` |
| 复杂逻辑实现前 | `qwen.py "我要实现XX，设计方案..."` |
| Debug 复杂问题时 | `qwen.py -d "错误信息+上下文"` |
| 编写正则/复杂表达式 | `qwen.py "这个正则的问题"` |
| 涉及线程/并发/异步 | `qwen.py "这个并发方案有没有问题？"` |
| 文件操作/IO 密集逻辑 | `qwen.py "IO方案的隐患"` |

### 📋 L3 — 深度触发（必须用 Thinking 模型）

| 触发场景 | 说明 |
|----------|------|
| 架构级决策 | `qwen.py "整个系统需要..."` |
| 多因素排查（日志+代码+配置） | `qwen.py "汇总所有线索"` |
| 风险评估 | `qwen.py "这个改动可能影响..."` |
| 大重构/重写 | `qwen.py "重构计划"` |

---

## 调用方式（三种方式，按场景选）

### 方式一：Python 脚本（推荐）

```bash
cd skills/qwen_api
python qwen.py "你的问题"                    # 默认模型 Qwen3.5-Plus
python qwen.py -m Qwen3-Max-Thinking "复杂问题"  # 深度思考
python qwen.py -c "代码"                      # 代码审查
python qwen.py -s "方案"                      # 方案审查
python qwen.py -d "错误信息+上下文"            # Debug 模式
```

**优势**：
- 单行命令，零摩擦
- 自动解析 JSON 返回纯文本
- 模式预设（-c/-s/-d 带 system prompt）
- 30s 超时保护

### 方式二：curl（需要定制参数时）

```bash
curl -s "http://127.0.0.1:8080/v1/chat/completions" \
  -H "Authorization: Bearer sk-pEEMkj51xU3Yiqbr1CLNNThE13xGQtzc1SRL8FAp9QMUjZDN" \
  -H "Content-Type: application/json" \
  -d '{"model":"Qwen3-Max-Thinking","messages":[{"role":"user","content":"你的问题"}],"max_tokens":4096}'
```

**适合**：需要调 temperature、top_p 等参数时。

### 方式三：并行调用（高频场景）

多个问题可以并行问，节省时间：

```bash
# 同时问两个问题
python qwen.py "问题1" &
python qwen.py "问题2" &
wait
```

---

## 沟通模式（怎么问效果最好）

### 模式 A：审查型
```
python qwen.py -s "我要改XX文件，改动是...，风险点有..."
```
适合：改代码前、设计方案前。

### 模式 B：交叉验证型
```
python qwen.py "我判断这个bug的根因是XX，理由：1...2...3...我的判断对吗？"
```
适合：有初步结论但不确定时。

### 模式 C：补缺型
```
python qwen.py "我要回答用户XX问题，但我缺XX信息，有哪些途径可以补充？"
```
适合：信息不足时（对接记忆系统的检索缺口协议）。

### 模式 D：快速咨询型
```
python qwen.py "XX函数在Python3.12中的行为是什么？"
```
适合：查文档、查行为、查最佳实践。

### 模式 E：思考链型
```
python qwen.py -m Qwen3-Max-Thinking "系统出现XX现象，所有线索：1...2...3...，帮我推理根因"
```
适合：复杂问题排查。

---

## 模型选择指南

| 场景 | 模型 | 原因 |
|------|------|------|
| 日常咨询、简单审查 | `Qwen3.5-Plus` | 平衡速度和质量 |
| 方案审查、架构评审 | `Qwen3-Max-Thinking` | 深度思考链 |
| Debug、Root Cause 分析 | `Qwen3-Max-Thinking` | 需要推理链 |
| 纯代码生成 | `Qwen3-Coder` | 代码专项优化 |
| 快速响应 | `Qwen3-Flash` | 最快响应 |
| 最终审查、风险评估 | `Qwen3-Max` | 最强判断力 |

---

## 融入工作流的推荐姿势

```
收到用户消息
  │
  ├─ 如果涉及代码/方案/决策 → 先用 qwen.py 问方案
  │     └─ 拿到千问反馈 → 结合回答用户
  │
  ├─ 如果涉及报错/异常 → 用 qwen.py -d 分析
  │     └─ 拿根因分析 → 结合回答用户
  │
  ├─ 如果是复杂问题 → 用 qwen.py -m Max-Thinking 咨询
  │     └─ 拿深度分析 → 整理后回答
  │
  └─ 如果只是操作指令 → 直接执行，不需要问
```

**铁律**：任何涉及"判断"、"选择"、"猜测"的步骤，先问千问再行动。不要自己猜。

---

## 配置

- **API 地址**：`http://127.0.0.1:8080/v1`
- **API 密钥**：见 qwen.py 或 MEMORY.md
- **兼容协议**：OpenAI Chat Completions API 标准格式

## 可用模型

| 模型 ID | 说明 |
|---------|------|
| `Qwen3.5-Plus` | **推荐**，精炼、方案规划强 |
| `Qwen3-Max` | 千问最大规模模型 |
| `Qwen3-Max-Thinking` | 带思考链深度推理（推荐复杂分析） |
| `Qwen3-Plus` | 旧版 Plus |
| `Qwen3-Flash` | 快速响应版 |
| `Qwen3-Coder` | 代码专用 |
| `DeepSeek-V3.2` | DeepSeek 模型 |
| `Qwen3` | 基础版 |

## 注意事项

1. API Key 已嵌入 qwen.py，调用时自动带
2. 模型名大小写敏感
3. 默认 `max_tokens=4096`，不够时手动加大
4. `temperature=0.3` 平衡创造性和确定性
5. 响应中的 `reasoning_content` 字段包含模型思考链（仅 Thinking 模型）
6. 需要联网搜索时仍需浏览器版（API 代理不支持搜索）
7. **有事没事都可以调**，API 是本地服务，无额外成本
