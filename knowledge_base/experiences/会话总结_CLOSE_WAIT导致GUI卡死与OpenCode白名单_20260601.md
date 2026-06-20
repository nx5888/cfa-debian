# 会话总结：CLOSE_WAIT 导致 GUI 卡死 + OpenCode 白名单

> **归档时间**: 2026-06-01 17:00
> **重要性**: high
> **标签**: CLOSE_WAIT, GUI卡死, 友军白名单, asyncio, SelectorEventLoop, 盘古重启
> **摘要**: 本轮修复了 OpenCode.exe 误报异常端口告警的问题，并发现盘古 GUI 因 CLOSE_WAIT 连接积累导致 HTTP 僵死的根源

---

## 一、本轮改动

### 1. `baseline_drift` 告警不推送企业微信
- **文件**: `_memory_/tools/cfa_agent.py`
- **改动**: `_push_alert()` 的白名单加 `"baseline_drift"`
- **原因**: 基线偏移属信息性事件，不应通过 AlertOrchestrator 发企业微信

### 2. `OpenCode.exe` 加入感知层友军白名单
- **文件**: `_memory_/tools/_perception.py`
- **改动**: `detect_anomalous_ports()` 的 `friendly_processes` 集合加 `'OpenCode.exe'`
- **原因**: OpenCode 是开发 IDE，其监听端口不应被标记为异常

## 二、盘古重启记录

| 时间 | 事件 |
|------|------|
| 16:41:14 | 原始盘古启动（PID 10540，本会话最底层实例） |
| 16:50:43 | `baseline_drift` 修复 + `_perception` 修改后重启 → 先前的 `Start-Process` 失败（端口占用） |
| 16:54:03 | 手动 `Process.Start` 重启成功（PID 12500），新代码实际生效 |
| 16:59:01 | GUI 因 CLOSE_WAIT 积累卡死，kill 后 Pangu 自动拉起新 GUI（PID 1500） |

**当前进程树**（16:59 起稳定）:
- Pangu 主进程: PID 12500（零 REP 5555/5556/5558）
- GUI: PID 1500（HTTP 8899 ✅ 正常响应）
- 浏览器: msedge PID 12836（WebSocket 6 连接）
- 闸门守护: 由 GUI 自举

## 三、重要发现：CLOSE_WAIT 积累导致 GUI HTTP 僵死

### 现象
- 浏览器 WebSocket 连接正常工作（ESTABLISHED）
- 新 TCP 连接可以完成握手（connect() 成功）
- 但 HTTP 请求发送后服务器**完全不回复**（select 超时）
- 运行 5+ 分钟后，netstat 显示 7+ 个 CLOSE_WAIT 连接
- 重启 GUI 后立即恢复正常

### 根因分析
CLOSE_WAIT 表示远端关闭了连接，但本端 asyncio 事件循环未调用 `close()`。`SelectorEventLoop` 在 Windows 上的 `select()` 模型会因为这些半关闭的 socket 变得不稳定，积累到一定数量后导致事件循环无法正常调度新连接的处理协程。

**触发条件**:
1. 浏览器刷新/重连时，旧的 WebSocket 连接被远端关闭
2. asyncio 事件循环未正确触发 `connection_lost` 回调
3. socket 停留在 CLOSE_WAIT，不被释放
4. 积累到 7+ 个 CLOSE_WAIT 后，select() 行为异常

### 影响范围
- 所有使用 `SelectorEventLoop`（ZMQ 兼容补丁强制使用）的 Windows 部署
- 用户频繁刷新浏览器/重连时触发概率更高
- 约 5-10 分钟积累到故障阈值

### 临时对策
```
netstat -ano | findstr "8899.*CLOSE_WAIT"  # 检查
taskkill /PID <GUI_PID> /F                   # 重启 GUI（Pangu 会自动拉起）
```

### 长期修复方向（待实施）
1. **方案 A**：在 `_gui_server.py` 加 WebSocket 断开保活/重连监控，`manager.disconnect()` 时确保 socket 彻底关闭
2. **方案 B**：放弃 `SelectorEventLoop`，改用 Windows 原生 `ProactorEventLoop` + ZeroMQ 的 `IOCP` 后端（pyzmq ≥25.0 支持）
3. **方案 C**：加定时器扫描 CLOSE_WAIT 连接，强制 `socket.close()`

## 四、告警治理现状

| 告警类型 | 处理方式 | 状态 |
|----------|----------|------|
| `status_update` | 白名单，不推送企业微信 | ✅ |
| `authority_change` | 白名单，不推送企业微信 | ✅ |
| `knowledge_update` | 白名单，不推送企业微信 | ✅ |
| `baseline_drift` | 白名单，不推送企业微信 | ✅ 本轮新增 |
| 异常端口（OpenCode.exe） | 加友军白名单 | ✅ 本轮新增 |
| 异常端口（其他未知进程） | 推送 AlertOrchestrator → 企业微信 | 保持不变 |

## 五、模型链状态

全库 8 个文件使用统一模型链：
- 首选: `deepseek-v4-flash` ✅ 正常工作
- 回退: GLM-5 → Kimi-K2.6 → Qwen3.5-Flash
- 厂商: DeepSeek（8 模型）/ GLM（4）/ Kimi（1）/ MiMo（4）/ Qwen（6）

## 六、经验总结

1. **GUI CLOSE_WAIT 积累是无声杀手**：HTTP 僵死不报错，浏览器 WebSocket 看似正常，只有新 HTTP 请求不响应
2. **盘古重启要杀全家桶**：只杀 GUI 不杀 Pangu 主进程会导致 ZeroMQ 地址冲突
3. **`asyncio.SelectorEventLoop` 在 Windows 上不可靠**：ZMQ 兼容补丁的副作用，长期应换成 ZMQ IOCP
4. **友军白名单要主动维护**：新工具/IDE 加入环境后应立即加白名单
5. **随时落盘**：每个经验/发现应在发生时立即写入 knowledge_base
