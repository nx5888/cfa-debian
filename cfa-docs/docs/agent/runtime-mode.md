# 🔄 运行模式

## 功能说明

管理盘古的运行模式（RuntimeMode）和紧急控制。

## 核心功能

### 1. 运行模式显示
- **🟢 FULL**: 全功能模式
- **🟡 DEGRADED**: 降级模式
- **🔴 LOCAL_ONLY**: 仅本地模式
- **⚫ LOCKED**: 锁定模式

### 2. 紧急控制
- **🛑 紧急停止**: 立即停止盘古（Emergency Stop）
- **▶️ 恢复运行**: 恢复已停止的盘古（Emergency Resume）

## 运行模式触发条件

| 模式 | 触发条件 |
|------|---------|
| FULL | ZMQ心跳正常 + 健康分≥60 + 缓存命中率≥5% |
| DEGRADED | 连续3次health_score<60 或 cache_hit_rate<5% |
| LOCAL_ONLY | ZMQ断开 + 本地功能可用 |
| LOCKED | ZMQ断开 + 关键功能失效 |

## API接口

```
GET  /api/agent/mode           # 获取当前运行模式
POST /api/agent/emergency-stop # 紧急停止
POST /api/agent/emergency-resume # 恢复运行
```

## 对应源码

- **前端**: `dist/gui/agent.html` (L411-424, L740-760)
- **后端**: `tools/_gui_server.py` (/api/agent/mode, /api/agent/emergency-*)
- **核心逻辑**: `tools/_runtime_mode.py` (RuntimeMode枚举 + RuntimeMonitor类)

## 降级机制

```
健康趋势监控 → 连续3次异常 → 自动降级 → 通知用户 → 记录日志
```
