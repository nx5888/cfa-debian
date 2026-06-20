# README 完整参考（重型模型扩展）

> 对应精简版 `README.md`，Flash/免费额度用户无需读此文件。

## 关键文件（完整版）

| 文件 | 作用 |
|------|------|
| `PHYSICAL_GATE.md` | 核心文件位置闸门——操作前必查 |
| `tools/_gui_server.py` | GUI 服务（FastAPI:8899） |
| `tools/_cfa_write.py` | 中文文件写入器（黄金副本 + 预检 + 符号验证） |
| `tools/_agent_html_guard.py` | agent.html 黄金副本自愈 |
| `tools/_enforcement_monitor.py` | 7道闸门（G-E1~G-E7） |
| `config/wild_architect.json` | 执行模式（AUTONOMOUS / MANDATORY_GATE） |

## 系统现状

| 项目 | 状态 |
|------|------|
| 模型链 | Qwen3.7-Max 优先 → DeepSeek V4 Pro fallback |
| 对话寿命 | 盘古接管：出生记录 + 300s年龄检查 + 超3天告警 |
| 上下文移交 | 已上线：CONTEXT_HANDOFF.md + API 查询 |
| 代码验证 | 已上线：AST导入/符号/下游断裂三级连锁 |
| 闸门 | G-E1~G-E7 全线运行 |
| 盘古控制台 | 11 TAB + 黄金副本自愈 + 视觉回归闭环 |
| 端口 | GUI:8899 · ZMQ:5555/5556/5558 |

## 目录速览

```
_memory_/
├── tools/           ← 核心脚本
├── buffer/          ← 对话移交/任务进度/CONVERSATION_BIRTH
├── knowledge_base/  ← 知识资产（实时数量 GET /api/status/counts）
├── config/          ← 系统配置
├── vector_db/       ← ChromaDB 向量库
├── deps_tools/      ← 自包含 Python 3.10.11
├── rts_core/        ← RTS 量化管线
├── skills/          ← 技能模块
├── _cache/          ← 运行时缓存/黄金副本/测试截图
└── logs/            ← 日志
```

## 更新日志

| 日期 | 内容 |
|------|------|
| 2026-06-10 | 对话寿命管理移交盘古、上下文手递交桥上线、符号级代码验证系统、GUI双目录合并、Flash分级启动优化 |
| 2026-06-05 | 模型链切 Qwen3.7-Max、G-E7知识归档、agent.html自愈体系、11TAB视觉回归闭环 |
