# RTS Debug - 调试、日志分析、故障排除

> 调试和问题诊断技能

## 调试日志端点

```bash
# 获取最近 20 条日志
curl "http://127.0.0.1:8765/log/tail?count=20"

# 只显示 WARNING 及以上
curl "http://127.0.0.1:8765/log/tail?level=WARNING"

# 搜索包含 "error" 的日志
curl "http://127.0.0.1:8765/log/tail?search=error&count=50"
```

## 日志模块

| 模块 | 说明 |
|------|------|
| rts.http | HTTP 请求 |
| rts.tdx | Pytdx 连接 |
| rts.tdxquant | TDXQuant |
| rts.data | 数据处理 |
| rts.signal | 信号系统 |
| rts.screen | 选股器 |

## 前端调试

1. 打开 App.tsx 标题栏右侧的 **Bug 图标** 按钮
2. 显示调试日志面板

## 常见问题

### Q: 启动后显示"无数据"？
1. 检查端口 8765 是否被占用
2. 检查防火墙
3. 查看 debug.log

### Q: 选股返回 0 条？
1. 非交易时间，无成交量
2. 条件太严格
3. 搜索缓存未构建完成

### Q: 行情不刷新？
1. 检查网络
2. 切换服务器
3. 查看 Pytdx 连接状态

### Q: 信号没有声音？
1. 检查系统音量
2. 检查浏览器自动播放权限

### Q: K线图不显示？
1. 检查 Python 后端
2. 查看调试日志
3. 手动运行 data_server.py

## 健康检查

```bash
# 服务器状态
curl "http://127.0.0.1:8765/health"

# Pytdx 连接
curl "http://127.0.0.1:8765/tdx/ping"

# 网络检测
curl "http://127.0.0.1:8765/net/check"
```