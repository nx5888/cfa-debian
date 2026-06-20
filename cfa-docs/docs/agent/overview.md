# 📊 系统概览

## 功能说明

agent.html 的首页TAB，提供盘古系统的全局监控视图。

## 核心功能

### 1. 连接状态监控
- **盘古连接状态**: 在线/离线检测
- **运行时间**: Uptime统计
- **运行模式**: Full/Degraded/LocalOnly/Locked
- **事件总数**: 累计事件计数

### 2. 性能监控仪表盘
- **CPU使用率**: 实时+均值
- **内存占用**: 实时+均值
- **线程数**: 当前+峰值
- **采样点**: 窗口统计(60秒)

### 3. Coordinator多AI实例
- 显示所有AI实例状态
- 实例ID、模型、角色
- 健康状态监控

### 4. 模块状态网格
- 核心模块运行状态
- 健康检查指标
- 依赖服务状态

### 5. 日志系统统计
- 日志文件数量
- 日志级别分布
- 最新日志条目

## 数据来源

```
GET /api/pangu/status      # 连接状态
GET /api/performance       # 性能指标
GET /api/coordinator       # AI实例
GET /api/modules           # 模块状态
GET /api/logs/stats        # 日志统计
```

## 对应源码

- **前端**: `dist/gui/agent.html` (L236-320)
- **后端**: `tools/_gui_server.py` (相关API路由)

## 刷新机制

- 自动刷新: 每30秒
- 手动刷新: 点击顶部"刷新"按钮
- 实时状态: WebSocket推送（如启用）
