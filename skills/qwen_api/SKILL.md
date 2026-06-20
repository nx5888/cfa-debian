---
name: qwen_api
description: "🚀 千问API直调v3（多主机fallback + 跨系统迁移） — `python qwen.py` 零门槛高频触发"
metadata:
  builtin_skill_version: "3.0"
  qwenpaw:
    emoji: "🤖"
---

# 🚀 千问 API 直调技能 v3（2026-05-16）

## 架构

### 统一配置（消除重复）

**所有脚本统一从 `_qapi_config.py` 读取 API 地址和模型链**，一处修改处处生效。

| 文件 | 配置来源 | 状态 |
|------|---------|------|
| `qwen.py` | `from _qapi_config import ...` | ✅ 2026-06-01 已统一 |
| `_qwen_harness.py` | `from _qapi_config import ...` | ✅ 2026-06-01 已统一 |
| `qwen.js` | 硬编码，需手动同步 | ⚠️ 已同步 |

### 多主机 Fallback 链（跨系统迁移）

| 优先级 | 主机 | 端口 | API Key | 说明 |
|--------|------|------|---------|------|
| ① | 10.0.0.11 | 8080 | `sk-Pt4v9...` | VM 直连，模型最全（deepseek/Kimi/GLM/Qwen全系） |
| ② | 100.118.135.19 | 8080 | `sk-Pt4v9...` | Tailscale 虚拟网 fallback |

### 模型链（2026-06-19 v5 — 盘古首选 deepseek-v4-pro/v4-flash）

> **原则**：盘古首选 deepseek-v4-pro(1s) → deepseek-v4-flash(2s) 快速可靠，Qwen3.7-Max 兜底强推理。

| 模式 | 模型链（按优先级） |
|------|--------|
| `default` | deepseek-v4-pro → deepseek-v4-flash → Qwen3.7-Max → Qwen3.6 → GLM-5.1 |
| `fast` | deepseek-v4-pro → deepseek-v4-flash → Qwen3.7-Max → Qwen3.5-Flash → Qwen3.6 |
| `coder` | deepseek-v4-pro → deepseek-v4-flash → Qwen3.7-Max → Qwen3-Coder → Qwen3.6 |
| `scheme` | deepseek-v4-pro → deepseek-v4-flash → Qwen3.7-Max → Qwen3.6 → GLM-5.1 |
| `debug` | deepseek-v4-pro → deepseek-v4-flash-think → deepseek-v4-flash-search → Qwen3.7-Max → Qwen3-Max-Thinking-Preview |
| `thinking` | deepseek-v4-pro → deepseek-v4-flash-think → deepseek-v4-pro-think → Qwen3.7-Max → Qwen3-Max-Thinking-Preview → deepseek-v4-pro-think-search |
| `search` | deepseek-v4-flash-search → deepseek-v4-pro-search → deepseek-v4-flash-think-search → deepseek-v4-pro-think-search |

> **注**：Kimi-K2.6/MiMo 全系/GLM-5-Turbo/GLM-4.7 当前不可用，已从链中移除。

## 标准调用

```bash
cd /d D:\workspace\_memory\skills\qwen_api
python qwen.py "你的问题"
python qwen.py -s "方案审查"          # 方案审查
python qwen.py -c "代码审查"          # 代码审查
python qwen.py -d "报错分析"          # Debug
python qwen.py -m Qwen3-Max-Thinking "复杂分析"  # 指定模型
python qwen.py --list                  # 查看可用模型
```

> ⚠️ **跨目录调用**：
> `python D:\workspace\_memory\skills\qwen_api\qwen.py "问题"`

## ⛩️ 强制触发规则（来自 AGENTS.md 千问调用规则）

| 场景 | 操作 |
|------|------|
| **改代码前** | `python qwen.py -s "方案"` |
| **改代码后（>5行）** | `python qwen.py -c "代码"` |
| **报错/异常** | `python qwen.py -d "错误"` |
| **看不懂的术语** | `python qwen.py "XX是什么意思"` |
| **用户问"为什么"** | `python qwen.py -m Qwen3-Max-Thinking "..."` |
| **删除代码** | `python qwen.py -s "删除XX的风险"` |
| **多文件改动** | `python qwen.py -m Qwen3-Max-Thinking "方案"` |
| **任何技术问题先问** | `python qwen.py "用户问XX，我的回答思路是..."` |

**超时/不可用时**：脚本自动 fallback 到下一台主机，全部不可用则返回错误提示。

## 共享配置模块

```
_memory/tools/_qapi_config.py  ← 所有脚本统一引用
```

环境变量覆盖：

| 变量 | 说明 | 默认值 |
|------|------|--------|
| `QWEN_API_HOST` | 主 API 主机 | `127.0.0.1` |
| `QWEN_API_PORT` | 端口 | `8080` |
| `QWEN_API_KEY` | API Key | `sk-pUaCto...` |
| `QWEN_FALLBACK_HOSTS` | fallback 列表 | `10.0.0.11:8080:sk-...` |

## 涉及文件

| 用途 | 路径 | 配置来源 |
|------|------|---------|
| CLI 主脚本 | `_memory/skills/qwen_api/qwen.py` | `_qapi_config` |
| 千问三问强制工具 | `_memory/tools/_qwen_harness.py` | `_qapi_config` |
| 共享配置（唯一权威） | `_memory/tools/_qapi_config.py` | 自包含 |
| 语言模块 | `_memory/tools/_language_module.py` | `_qapi_config` |
| FCG 审批门 | `_memory/tools/_fcg_gate.py` | `_qapi_config` |
| 涟漪检索 | `_memory/tools/_ripple.py` | `_qapi_config` |
| 自动索引 | `_memory/tools/_auto_index.py` | `_qapi_config` |
| 代码审查 | `_memory/tools/_code_review_gateway.py` | `_qapi_config` |
| JS 版 CLI | `_memory/skills/qwen_api/qwen.js` | 硬编码同步 |
| 旧版 BAT | `_memory/skills/qwen_api/qwen.bat` | 硬编码同步 |
| 文档 | `_memory/skills/qwen_api/SKILL.md` | — |

