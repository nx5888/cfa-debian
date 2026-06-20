# 维修记录：ZMQ 通信层加固 — 去 context.term() · 单飞行 · 代际检测 · 心跳防抖

## 日期
2026-06-12

## 涉及文件
- `_memory_/tools/_gui_server.py` — AgentClient 类

## 背景
- GUI 与盘古 Agent 通过 ZMQ REQ/REP 通信（GUI→Agent）
- Agent 端 REP socket 稳定正常
- GUI 端 REQ socket 在压力下频繁崩溃/超时/状态机错乱
- 每次崩溃触发 socket 重建 → 进一步加剧问题

## 问题一：`context.term()` 导致 0xc000012d 堆损坏

### 现象
- 随机出现 `python.exe 0xc000012d`（STATUS_HEAP_CORRUPTION）
- 系统直接蓝屏/黑屏/DWM 崩溃
- 日志无异常记录（C 级崩溃，Python try/except 无法捕获）

### 根因
- `_reset_zmq()` 中调用 `self._sync_ctx.term()` 来重建 ZMQ 上下文
- `zmq.Context.term()` 强制终止 ZMQ I/O 线程（C 线程）
- I/O 线程被突然杀死时，其持有的内存区域未正常清理
- 进程堆从此处于损坏状态 → 后续任意 C 扩展调用都可能崩

```python
# 摧毁链（旧代码）
_reset_zmq():
    self._sync_req.close(linger=0)  # 关 socket
    self._sync_ctx.term()           # 杀 I/O 线程 → 堆损坏
    self._sync_ctx = zmq.Context()  # 新建 context
```

### 修复
- `_reset_zmq()` **只换 socket，不换 context**：
```python
# 安全版
_reset_zmq():
    self._sync_req.close(linger=0)  # 关旧 socket
    self._sync_req = self._sync_ctx.socket(zmq.REQ)  # 从同一 context 重新建
    self._sync_req.setsockopt(...)  # 重新设置参数
    self._sync_req.connect(self._rep_addr)
    self._zmq_gen += 1  # 递增代际
```
- `disconnect()` 中仍保留 `ctx.term()`（只在 shutdown 时调用一次）

### 效果
- `0xc000012d` 消失
- 系统不再蓝屏/黑屏
- ZMQ 重建不再杀 I/O 线程

## 问题二：REQ/REP 状态机错乱 — 单飞行信号量

### 现象
- Agent 返回超时后，后续所有请求立即返回 `Resource temporarily unavailable`
- GUI 需要反复重建 ZMQ socket 才能恢复

### 根因
- REQ socket 的严格状态机：IDLE → send → SENT → recv → IDLE
- 如果 `send_json()` 成功但 `recv_json()` 超时（RCVTIMEO），socket 停在 SENT 状态
- 下一次 `send_json()` 违反状态机 → ZMQError(EFSM 或 EAGAIN)

### 修复
- 引入 `_req_ready = threading.Event()` 单飞行信号量
- 每次 `_query_sync()` 先 `_req_ready.wait(3)` 获取飞行许可
- 请求结束后 `finally: _req_ready.set()` 释放
- 新请求如果已有请求在途，不等 3s 超时直接返回 fallback

### 效果
- 同一时间只有 1 个 ZMQ 请求在途
- 状态机错乱不再发生（不用多线程抢同一个 socket 的 send→recv 序列）

## 问题三：僵尸线程误用重建后 socket — 代际计数器

### 现象
- `_reset_zmq()` 后，旧线程仍在运行，用新 socket 发请求
- 新旧请求的数据交叉错乱，返回错误数据

### 根因
- 线程 A 在 `_query_sync()` 中等待 recv 时超时
- 线程 A 调用 `_reset_zmq()` 重建 socket，递增代际
- 线程 B 进入 `_query_sync()`，拿到新 socket，成功
- 但线程 A 的旧循环继续尝试重试 → 用的是新 socket → 与线程 B 竞争

### 修复
- 引入 `_zmq_gen` 代际计数器，每次 `_reset_zmq()` 递增
- 每个 `_query_sync()` 入口记录 `my_gen = self._zmq_gen`
- 每次进入临界区时检查 `self._zmq_gen != my_gen` → 放弃重试

### 效果
- 重建后的残留旧线程自动退出，不碰新 socket
- 数据隔离

## 问题四：心跳累积 — 防抖

### 现象
- 浏览器每隔 1-2s 发送一次心跳请求
- 每次心跳走 ZMQ 请求 → Agent 端 REP 被高频打扰
- 累积请求导致 CPU 占用上升

### 修复
- 心跳端点 `/api/status/heartbeat` 使用 `_last_heartbeat` 时间戳
- 5s 内重复调用直接返回缓存结果，不发起 ZMQ 请求
- 仅在首次心跳和每 5s 保底时走一次实际 ZMQ

### 效果
- Agent 端 REP 请求频率从 1-2s/次降为 5s/次
- CPU 占用下降
- 心跳仍满足浏览器保活需求

## 整体验证
- ✅ `py_compile` 通过
- ✅ `_code_validation` 通过
- ✅ 多次连续 `_reset_zmq()` 无堆损坏
- ✅ 请求/响应数据无交叉错乱
- ✅ 心跳频率稳定 ≤ 5s/次
