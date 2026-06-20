---
name: rts_agent_server
description: "持仓监控智能体 — 独立 HTTP 服务（端口 8877）+ WebSocket（端口 8878）+ 后台线程实时盯盘。Tauri AI Tools 协议实现：/api/ai/tools, /api/ai/state, /api/ai/action。"
---

# 持仓监控智能体（position_monitor）

## 架构

```
独立部署（无需挂载 data_server）
├── HTTP 8877 — Tauri AI Tools 三端点
│   ├── GET  /api/ai/tools     → 能力发现
│   ├── GET  /api/ai/state     → 当前状态
│   ├── POST /api/ai/action    → 执行操作
│   └── GET  /health           → 健康检查
├── WS 8878 — 实时报价推送（RFC 6455）
│   └── 新连接立即推送当前报价
└── 后台线程 — 5秒轮询 quotes API → WS广播 + 阈值检查 + 通知
```

## 基础命令

```bash
# 启动
python rts_agent_server.py

# 启动（指定端口和 data_server）
set AGENT_PORT=8877
set DATA_SERVER=http://127.0.0.1:8765
python rts_agent_server.py
```

## Tauri AI Tools 用法

### 发现能力
```bash
curl http://127.0.0.1:8877/api/ai/tools
```

### 查询状态
```bash
curl http://127.0.0.1:8877/api/ai/state
```

### 执行操作

**添加持仓：**
```bash
curl -X POST http://127.0.0.1:8877/api/ai/action \
  -H "Content-Type: application/json" \
  -d '{"action":"add_position","params":{"symbol":"sz002415","name":"海康威视","buy_price":33.66,"qty":100,"cost":33.797,"stop_loss":32.0,"take_profit":36.0}}'
```

**查看持仓：**
```bash
curl http://127.0.0.1:8877/api/ai/action \
  -H "Content-Type: application/json" \
  -d '{"action":"list_positions","params":{}}'
```

**设置告警：**
```bash
curl -X POST http://127.0.0.1:8877/api/ai/action \
  -H "Content-Type: application/json" \
  -d '{"action":"set_alert","params":{"symbol":"sz002415","direction":"up","price":34.5}}'
```

**清仓：**
```bash
curl -X POST http://127.0.0.1:8877/api/ai/action \
  -H "Content-Type: application/json" \
  -d '{"action":"remove_position","params":{"symbol":"sz002415"}}'
```

### WebSocket 订阅
```bash
# 任何 WebSocket 客户端连 8878
wscat -c ws://127.0.0.1:8878
```

WS 消息格式：
```json
{"type": "quote", "data": {"sz002415": {"price": 33.62, "change_pct": -0.52}}}
```

## 触发规则

| 事件 | 通知方式 |
|------|---------|
| 止盈触发 | `qwenpaw channels send` → 主 Agent |
| 止损触发 | `qwenpaw channels send` → 主 Agent |
| 价格告警 | `qwenpaw channels send` → 主 Agent |

## 数据持久化

- `agent_positions.json` — 持仓记录
- `agent_alerts.json` — 告警规则
- 同目录下，启动时自动加载，操作时自动保存

## 扩展指南

新增工具两步走：
1. `_AI_TOOLS` 中添加 `tools` 定义
2. `_handle_action()` 中添加对应分支

## 未来规划

- [ ] 多 Agent 共享 WS 集群
- [ ] 缓存到 `_memory/` 跨 Agent 共享记忆
- [ ] 接入第二大脑做智能止盈止损建议
- [ ] 通过 Tauri AI Tools 协议注册到主系统
