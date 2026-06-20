---
name: tauri_ai_tools
description: "将任意 Tauri 桌面应用的前端组件和后端功能注册为 AI Agent 可调用的 Tools/Actions，形成感知→决策→操作→确认的完整闭环。提供 Python 后端模板（/api/ai/tools、/api/ai/state、/api/ai/action 端点）和 React 前端 Hook（useAiAction、useStateSync），三步完成接入。"
metadata:
  builtin_skill_version: "1.0"
  qwenpaw:
    emoji: "🔧"
    requires:
      - browser_use
      - python_backend
---

# Tauri AI Tools — 让 AI Agent 直接操作 Tauri 桌面应用

> 将任意 Tauri 桌面应用的前端组件和后端功能注册为 AI Agent 可调用的 Tools/Actions，
> 形成 **感知 → 决策 → 操作 → 确认** 的完整闭环。
> 无需浏览器鼠标模拟。

## 架构总览

```
AI Agent                           Tauri App
    │                                   │
    ├─ GET /api/ai/tools  ←──────────  后端 HTTP（工具发现）
    ├─ GET /api/ai/state  ←──────────  后端缓存（前端每 N 秒上报状态）
    ├─ GET/POST 其他 API  ←───────→   后端 HTTP（后端直接操作）
    │                                   │
    └─ POST /api/ai/action ────────→   后端
                                           │
                                      WS broadcast
                                           │
                                      React 前端执行   ← 前端 UI 操作
```

### 三个核心端点

| 端点 | 作用 | 方向 |
|------|------|------|
| `GET /api/ai/tools` | AI 发现所有可用工具（含参数 schema） | AI → 后端 |
| `GET /api/ai/state` | AI 读取前端当前状态快照（定期上报） | AI ← 后端缓存 |
| `POST /api/ai/action` | AI 发送指令操作前端界面 | AI → 后端 → WS → 前端 |

---

## 接入步骤

### 第一步：后端添加 AI 端点

在 HTTP 服务（Python / Rust / 任意语言）中实现三个端点：

#### 1.1 `GET /api/ai/tools` — 工具发现

返回固定格式的 JSON，包含 backend 和 frontend 两类工具的完整清单：

```json
{
  "agent": "<agent-id>",
  "description": "应用描述",
  "base_url": "http://127.0.0.1:<PORT>",
  "ws_url": "ws://127.0.0.1:<WS_PORT>",
  "notes": [
    "backend：AI 直接调用对应 HTTP 端点",
    "frontend：AI 通过 POST /api/ai/action 广播 → WS → React 前端执行"
  ],
  "tools": [
    {"type": "backend", "name": "get_status",
     "description": "获取系统状态",
     "endpoint": "GET /health"},
    {"type": "frontend", "name": "switch_stock",
     "description": "切换当前页面显示的股票",
     "params": {"symbol": {"type": "string", "required": true}}}
  ]
}
```

**关键约定：**
- `type: "backend"` — AI 直接 HTTP 调用
- `type: "frontend"` — AI 通过 `POST /api/ai/action` 间接调用

#### 1.2 `GET /api/ai/state` — 前端状态快照

```python
# Python HTTP handler 示例
elif path == "/api/ai/state":
    self.send_json(json.dumps(_frontend_state, ensure_ascii=False))
```

`_frontend_state` 由前端通过 WS 定期上报（见第二步），后端仅做缓存转发。

#### 1.3 `POST /api/ai/action` — 执行前端操作

接收 `{"action": "<name>", "params": {...}}`，通过 WS 广播到所有前端客户端：

```python
elif path == "/api/ai/action":
    content_length = int(self.headers.get('Content-Length', 0))
    body = json.loads(self.rfile.read(content_length))
    action = body.get("action", "")
    params = body.get("params", {})
    
    # 广播到所有 WS 客户端
    broadcaster.broadcast_event("AI_ACTION", {
        "action": action,
        "params": params,
    })
    
    # 更新状态快照中的最近操作
    _frontend_state["lastAction"] = action
    _frontend_state["lastActionParams"] = str(params)
    
    self.send_json(json.dumps({"success": True, "action": action}))
```

---

### 第二步：前端 WS 监听 + 状态上报

#### 2.1 建立 WS 连接工具函数（`api.ts` / 你的网络层）

```typescript
// ── WebSocket 连接管理 ──
let wsInstance: WebSocket | null = null;
let wsHandler: WsMessageHandler | null = null;

export type WsMessageHandler = (msg: any) => void;

export function connectWebSocket(onMessage: WsMessageHandler): () => void {
  wsHandler = onMessage;
  // ... 建立连接、重连逻辑
  wsInstance = new WebSocket('ws://127.0.0.1:<WS_PORT>');
  wsInstance.onmessage = (event) => {
    const data = JSON.parse(event.data);
    if (wsHandler) wsHandler(data);
  };
  // ... 省略重连/关闭逻辑
}

/** 通过现有 WS 发送消息给后端 */
export function sendWsMessage(cmd: string, payload?: Record<string, any>): boolean {
  if (wsInstance && wsInstance.readyState === WebSocket.OPEN) {
    wsInstance.send(JSON.stringify({ cmd, ...(payload || {}) }));
    return true;
  }
  return false;
}
```

#### 2.2 前端 WS 监听 AI_ACTION + 状态上报（App.tsx / 主组件）

```typescript
useEffect(() => {
  const unsub = connectWebSocket((msg) => {
    // ── 处理 AI 操作指令 ──
    if (msg.type === 'AI_ACTION') {
      handleAIAction(msg.action, msg.params || {});
    }
  });
  return unsub;
}, []);  // 注意：如果有 stale closure 问题，用 ref 解决

// ── AI Action 处理器 ──
function handleAIAction(action: string, params: Record<string, any>) {
  switch (action) {
    case 'navigate_view':
      // setCurrentView(params.view);
      break;
    case 'toggle_setting':
      // setShowSettings(params.show);
      break;
    // ... 其他操作
    default:
      console.warn('[AI] Unknown action:', action);
  }
}

// ── 前端状态自动上报 → 后端缓存 ──
useEffect(() => {
  const timer = setInterval(() => {
    sendWsMessage('state_sync', {
      state: {
        // 在此列举所有 AI 需要"看到"的状态变量
        view: currentView,
        count: dataCount,
        status: connectionStatus,
      },
    });
  }, 2000);  // 2 秒间隔，平衡实时性和性能
  return () => clearInterval(timer);
}, [currentView, dataCount, connectionStatus, /* ...其他依赖 */]);
```

---

### 第三步：在前端组件中注册 Action

对于前端中每个需要 AI 操作的 UI 组件/状态：

| 组件类型 | Action 注册方式 | 示例 |
|---------|---------------|------|
| **状态变量** (`useState`) | 在 `handleAIAction` 中添加 case 调用 setter | `case 'toggle_dark': setDarkMode(v)` |
| **Zustand store** | 在 case 中调用 store action | `case 'add_item': addItem(params.item)` |
| **打开面板/弹窗** | 在 case 中设置 show state | `case 'open_settings': setShowSettings(true)` |
| **执行复杂操作** | 在 case 中调用业务函数 | `case 'export_data': exportData()` |
| **触发异步操作** | 在 case 中调用 API | `case 'refresh': fetch('/api/refresh')` |

**每个前端状态/操作都不能遗漏**，否则 AI 无法完整操控程序。

---

## 通用代码模板

### Backend (Python) — `ai_tools_handler.py`

```python
"""Tauri AI Tools — 可复用的端点处理"""
import json
import time
from typing import Any, Dict, Optional

# ── 全局状态缓存 ──
_frontend_state: Dict[str, Any] = {
    "activeView": "",
    "lastAction": "",
    "lastActionResult": "",
    "connectionStatus": "connected",
    "_updatedAt": 0,
}

# ── 工具清单（按需扩展）──
_AI_TOOLS = {
    "agent": "agent-id",
    "description": "应用描述",
    "notes": [
        "backend：AI 直接调用对应 HTTP 端点",
        "frontend：AI 通过 POST /api/ai/action 广播 → WS → 前端执行",
    ],
    "tools": [
        # —— 后端工具 ——
        {"type": "backend", "name": "get_status", "description": "系统状态", "endpoint": "GET /health"},
        {"type": "backend", "name": "get_frontend_state", "description": "前端当前状态", "endpoint": "GET /api/ai/state"},
        # —— 前端工具（示例，按实际组件注册） ——
        {"type": "frontend", "name": "example_action", "description": "示例操作", "params": {}},
    ],
}

def handle_ai_tools():
    """GET /api/ai/tools"""
    return json.dumps(_AI_TOOLS, ensure_ascii=False)

def handle_ai_state():
    """GET /api/ai/state"""
    return json.dumps(_frontend_state, ensure_ascii=False)

def handle_ai_action(body: dict, broadcaster) -> dict:
    """POST /api/ai/action"""
    action = body.get("action", "")
    params = body.get("params", {})
    
    if not action:
        return {"error": "action required"}
    
    # 广播到前端
    broadcaster.broadcast_event("AI_ACTION", {"action": action, "params": params})
    
    # 记录最后操作
    _frontend_state["lastAction"] = action
    _frontend_state["lastActionParams"] = str(params)
    
    return {"success": True, "action": action, "target": "frontend"}

def handle_ws_message(msg: dict, _frontend_state: dict):
    """WS 消息分发（供 WS handler 调用）"""
    cmd = msg.get("cmd", "")
    if cmd == "state_sync":
        state = msg.get("state", {})
        _frontend_state.update(state)
        _frontend_state["_updatedAt"] = time.time()
    elif cmd == "ping":
        pass  # 回复 pong（由 WS handler 负责）
```

### Frontend (React/TypeScript) — `useAiAction.ts`

```typescript
/**
 * Tauri AI Tools — 前端 AI Action Hook
 * 
 * 用法：
 *   const { handleAIAction, lastAction } = useAiAction({
 *     navigateView: (v) => setCurrentView(v),
 *     openSettings: () => setShowSettings(true),
 *     // ... 注册所有操作
 *   });
 * 
 *   // 在 WS handler 中调用
 *   connectWebSocket((msg) => {
 *     if (msg.type === 'AI_ACTION') handleAIAction(msg.action, msg.params);
 *   });
 */

import { useEffect, useRef, useCallback } from 'react';

type ActionHandler = (params: any) => void;
type ActionRegistry = Record<string, ActionHandler>;

export function useAiAction(registry: ActionRegistry) {
  const registryRef = useRef(registry);
  registryRef.current = registry;  // 解决 stale closure

  const handleAIAction = useCallback((action: string, params: any) => {
    const handler = registryRef.current[action];
    if (handler) {
      console.log('[AI] Action:', action, params);
      handler(params);
    } else {
      console.warn('[AI] Unknown action:', action);
    }
  }, []);

  return { handleAIAction };
}

/**
 * 前端状态自动上报 Hook
 * 
 * 用法：
 *   useStateSync(sendWsMessage, {
 *     view: currentView,
 *     count: dataCount,
 *     status: connectionStatus,
 *     // ... AI 需要看到的状态
 *   }, 2000);
 */
export function useStateSync(
  sendFn: (cmd: string, payload?: any) => boolean,
  state: Record<string, any>,
  intervalMs = 2000
) {
  const stateRef = useRef(state);
  stateRef.current = state;

  useEffect(() => {
    const timer = setInterval(() => {
      sendFn('state_sync', { state: stateRef.current });
    }, intervalMs);
    return () => clearInterval(timer);
  }, [sendFn, intervalMs]);
}
```

---

## 最佳实践

### 🔄 感知-操作循环

AI Agent 的典型工作流：

```
1. GET /api/ai/tools     →  了解有哪些能力
2. GET /api/ai/state     →  了解当前界面状态
3. GET /api/xxx/data     →  获取具体业务数据
4. POST /api/ai/action   →  执行操作（切换页面、修改配置等）
5. 等待 2 秒             →  等待状态上报
6. GET /api/ai/state     →  确认操作已生效
7. 回到步骤 3            →  继续
```

### 🧠 避免 Stale Closure

React 的 `useEffect` 闭包会捕获创建时的值。解决方案：

```typescript
// ❌ 错误：stateX 在闭包中冻结
useEffect(() => {
  const handler = () => { console.log(stateX); }; // stateX 是旧值
  ws.onmessage = handler;
}, []);

// ✅ 正确：用 ref 打破闭包
const xRef = useRef(stateX);
xRef.current = stateX;
useEffect(() => {
  const handler = () => { console.log(xRef.current); }; // 永远最新
  ws.onmessage = handler;
}, []);
```

### 🧩 Action 设计原则

- **原子性**：每个 action 只做一件事
- **参数简洁**：params 扁平化，避免嵌套过深
- **命名一致**：`snake_case` 风格，动词开头
- **覆盖完整**：所有用户可操作的点都应注册为 action

### 📊 状态上报策略

| 变量类型 | 上报方式 | 间隔 |
|---------|---------|------|
| 高频变化（K线数据） | 不上报，通过 HTTP API 查询 | — |
| 中频变化（当前页面/股票） | 定期推 | 2 秒 |
| 低频变化（配置/设置） | 变化时额外推 + 定期兜底 | 2 秒 + onChange |

---

## 集成清单

- [ ] 后端实现 `GET /api/ai/tools`
- [ ] 后端实现 `GET /api/ai/state`
- [ ] 后端实现 `POST /api/ai/action`
- [ ] 后端 WS 处理 `state_sync` 命令
- [ ] 前端 `sendWsMessage` 工具函数
- [ ] 前端 WS 监听 `AI_ACTION` 消息
- [ ] 前端 `handleAIAction` 分发器
- [ ] 前端定时状态上报 `useEffect`
- [ ] 所有 UI 组件状态/操作注册为 action
- [ ] 处理 stale closure（用 ref）
- [ ] 构建并测试闭环：感知 → 操作 → 确认

---

## 参考资料

- RTS-monitor 完整实现：`data_server.py`（/api/ai/tools, /api/ai/state, /api/ai/action 端点）
- RTS-monitor 前端实现：`src/App.tsx`（WS AI_ACTION handler + state sync）
- 工具清单文档：`.ai-tools.md`
