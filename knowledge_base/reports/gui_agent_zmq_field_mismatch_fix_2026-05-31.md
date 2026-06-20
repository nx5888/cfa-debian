# GUI Agent通信字段名不匹配 + REQ Socket状态机损坏修复

**日期**: 2026-05-31  
**修复人**: 思雅 (CFA Agent)  
**状态**: 已修复  
**影响范围**: GUI Agent控制中心全部数据为空、模块卡在"加载中"

---

## 问题现象

| 页面 | 现象 | 严重程度 |
|------|------|----------|
| `/api/agent/status` | `{"connected":true,"status":"error","error":"Operation cannot be accomplished in current state"}` | 高 |
| `/api/agent/full-status` | 404 Not Found | 高 |
| `agent.html` | Agent未连接，所有运行数据`--`，模块状态停在"加载中..." | 中 |
| `/` 根页面 | 正常 | - |
| `config.html` | 正常 | - |

---

## 根因分析

### Bug 1: ZeroMQ通信字段名不匹配（致命）

**GUI客户端**（`_gui_server.py` L235）:
```python
request = {"action": action, **kwargs}  # 发送 "action" 字段
```

**Agent服务端**（`cfa_agent.py` L1011）:
```python
request_type = request.get("type", "unknown")  # 读取 "type" 字段
```

结果：所有请求的 `request_type` 都是 `"unknown"`，Agent返回 `{"error": "Unknown request type: unknown"}`。

### Bug 2: REQ Socket状态机损坏（级联）

```
GUI发送请求 → send_json() → 等待recv_json()
                              ↓ 10秒超时
                         asyncio.TimeoutError
                              ↓
                    REQ socket卡在RECV状态
                              ↓
                    下次send_json()抛异常:
                    "Operation cannot be accomplished in current state"
```

ZMQ REQ socket有严格的send→recv→send→recv状态机。超时后不调用`recv`就无法再次`send`。

### Bug 3: 前端字段名与后端API不匹配（次要）

| 前端期望 | 后端实际 | 位置 |
|----------|----------|------|
| `d.authority?.mode` | `d.authority?.authority` | agent.html L333 |
| `d.event_bus?.total_events` | `d.event_bus?.total_received` | agent.html L338 |

### Bug 4: `/api/agent/full-status` 404

路由代码存在于源码（L1204），但运行的服务器是旧版本。重启后自动修复。

---

## 修复方案

### 修复1: 字段名双兼容（防回归）

**GUI客户端**（`_gui_server.py`）:
```python
# 发送双字段，type优先
request = {"action": action, "type": action, **kwargs}
```

**Agent服务端**（`cfa_agent.py`）:
```python
# 接受双字段，type优先
request_type = request.get("type") or request.get("action", "unknown")
```

**关键**：`**kwargs`展开会覆盖同名键，所以`approve_text`的`action`字段（允许/拒绝）不会被`"action": "approve_text"`覆盖。

### 修复2: REQ Socket自愈机制

```python
async def query(self, action, **kwargs):
    try:
        ...
    except asyncio.TimeoutError:
        await self._reconnect_req_socket()  # 超时后重建
        return {"error": "查询超时"}
    except Exception as e:
        await self._reconnect_req_socket()  # 异常后重建
        return {"error": str(e)}

async def _reconnect_req_socket(self):
    """重建REQ socket（修复超时后状态机错乱）"""
    if self.req_socket:
        self.req_socket.close()
    if self.context:
        self.req_socket = self.context.socket(zmq.REQ)
        self.req_socket.setsockopt(zmq.LINGER, 1000)
        self.req_socket.connect(self._rep_addr)
```

### 修复3: 前端字段对齐

```javascript
// 修复前
const mode = d.mode || d.authority?.mode || 'autonomous';
const evts = d.event_bus?.total_events || d.event_bus?.processed || 0;

// 修复后
const mode = d.mode || d.authority?.authority || 'autonomous';
const evts = d.event_bus?.total_received || d.event_bus?.total_processed || 0;
```

---

## 经验教训

### 1. ZMQ REQ/REP模式的致命陷阱

REQ socket的状态机是**同步交替**的：send→recv→send→recv。如果recv超时或失败，socket就卡在错误状态。

**正确做法**：
- 每次超时/异常后必须**close旧socket + 创建新socket + 重新connect**
- 或改用DEALER socket（无状态机限制）
- 或设置`zmq.RCVTIMEO`和`zmq.SNDTIMEO`（但不能解决状态机问题）

**错误做法**：
- 捕获异常后直接重试send（会报"Operation cannot be accomplished in current state"）
- 忽略超时继续下一次请求

### 2. 客户端/服务端字段名约定

当客户端和服务端由不同AI会话开发时，字段名极易不一致。

**防御措施**：
- 双端同时接受新旧字段名（`get("type") or get("action")`）
- 客户端发送双字段（冗余但安全）
- 添加单元测试验证字段映射

### 3. 前端字段名与后端API对齐检查清单

开发新功能时必须检查：
- [ ] 后端API返回的JSON字段名
- [ ] 前端JS读取的字段名
- [ ] 嵌套对象的完整路径（如`authority.authority`不是`authority.mode`）
- [ ] 数组/计数器的命名（`total_received`不是`total_events`）

---

## 修改文件清单

| 文件 | 修改内容 |
|------|----------|
| `_gui_server.py` L228-270 | query方法添加`type`字段 + `_reconnect_req_socket()`自愈 |
| `cfa_agent.py` L1009-1013 | `_handle_request`双字段兼容 |
| `agent.html` L333/338 | 字段名对齐 |
| `start_gui.bat` | ZMQ ping检测用`type`字段 + 添加`RCVTIMEO`超时 |

---

## 相关文档

- DEVELOP.md §3.15: Windows GBK终端emoji编码错误
- `_gui_server.py` AgentClient类（L174-280）
- `cfa_agent.py` _handle_request方法（L1009-1270）
- ZeroMQ文档: https://zguide.zeromq.org/docs/chapter1/#Request-Reply-Pattern
