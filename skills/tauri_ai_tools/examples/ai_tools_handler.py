"""
Tauri AI Tools — 可复用的后端端点处理模板
============================================

将此文件直接复制到你的 Python 数据服务项目中，然后在 HTTP 路由中注册：

    from ai_tools_handler import handle_ai_tools, handle_ai_state, handle_ai_action, handle_ws_state_sync

    # HTTP 端点
    elif path == "/api/ai/tools":
        send_json(handle_ai_tools())
    elif path == "/api/ai/state":
        send_json(handle_ai_state())
    elif path == "/api/ai/action":
        body = json.loads(rfile.read(...))
        result = handle_ai_action(body, broadcaster)
        send_json(json.dumps(result))

    # WS 消息处理
    async for msg in websocket:
        data = json.loads(msg)
        handle_ws_state_sync(data, _frontend_state)
"""

import json
import time
from typing import Any, Dict, Optional, Callable

# ════════════════════════════════════════════════════════════════
# 全局状态缓存
# ════════════════════════════════════════════════════════════════
_frontend_state: Dict[str, Any] = {
    "activeView": "",
    "selectedItem": "",
    "status": "",
    "connectionStatus": "disconnected",
    "lastAction": "",
    "lastActionParams": "",
    "dataCount": 0,
    "_updatedAt": 0.0,
}

# ════════════════════════════════════════════════════════════════
# 工具清单 — 按项目实际组件注册
# ════════════════════════════════════════════════════════════════
_AI_TOOLS: Dict[str, Any] = {
    "agent": "your-agent-id",
    "description": "Your Tauri App Description",
    "base_url": "http://127.0.0.1:8765",
    "ws_url": "ws://127.0.0.1:8766",
    "notes": [
        "backend：AI 直接调用对应 HTTP 端点",
        "frontend：AI 通过 POST /api/ai/action 广播 → WS → React 前端执行",
    ],
    "tools": [
        # ── 后端工具（HTTP 端点） ──
        {"type": "backend", "name": "get_status",
         "description": "获取系统状态和基本信息",
         "endpoint": "GET /health"},
        {"type": "backend", "name": "get_frontend_state",
         "description": "获取前端当前状态快照（React 自动上报）",
         "endpoint": "GET /api/ai/state"},

        # ── 前端工具（WS 广播到 React 执行） ──
        # 在此处添加你的所有前端操作
        {"type": "frontend", "name": "example_action",
         "description": "示例操作：修改某个视图",
         "params": {"param1": {"type": "string", "description": "参数说明", "required": True}}},
    ],
}


# ════════════════════════════════════════════════════════════════
# 处理函数
# ════════════════════════════════════════════════════════════════

def handle_ai_tools() -> str:
    """GET /api/ai/tools — 返回 JSON 字符串"""
    return json.dumps(_AI_TOOLS, ensure_ascii=False)


def get_frontend_state() -> Dict[str, Any]:
    """获取当前前端状态快照字典"""
    return _frontend_state


def handle_ai_state() -> str:
    """GET /api/ai/state — 返回 JSON 字符串"""
    return json.dumps(_frontend_state, ensure_ascii=False)


def handle_ai_action(body: dict, broadcast_fn: Callable) -> dict:
    """
    POST /api/ai/action — 处理 AI 操作请求
    
    Args:
        body: 解析后的请求 body，格式 {"action": "...", "params": {...}}
        broadcast_fn: 广播函数，接收 (event_type, data) 参数
        
    Returns:
        响应 dict，含 success/error 信息
    """
    action = body.get("action", "")
    params = body.get("params", {})

    if not action:
        return {"error": "action required"}

    try:
        # 广播 AI_ACTION 事件到所有 WS 客户端
        broadcast_fn("AI_ACTION", {
            "action": action,
            "params": params,
        })

        # 记录最后一次操作
        _frontend_state["lastAction"] = action
        _frontend_state["lastActionParams"] = str(params)
        _frontend_state["connectionStatus"] = "connected"

        return {"success": True, "action": action, "target": "frontend"}

    except Exception as e:
        return {"error": str(e)}


def handle_ws_state_sync(msg: dict) -> bool:
    """
    WS 消息处理：state_sync
    
    在 WS 消息循环中调用：
        async for msg in websocket:
            data = json.loads(msg)
            cmd = data.get("cmd", "")
            if cmd == "state_sync":
                handle_ws_state_sync(data)
            elif cmd == "ping":
                await websocket.send(json.dumps({"type": "pong"}))
    
    Args:
        msg: WS 消息 dict，含 cmd 和 state 字段
        
    Returns:
        True 表示已处理 state_sync，False 表示其他消息
    """
    cmd = msg.get("cmd", "")
    if cmd == "state_sync":
        state = msg.get("state", {})
        _frontend_state.update(state)
        _frontend_state["_updatedAt"] = time.time()
        return True
    if cmd == "ping":
        return True  # pong 由 WS handler 负责
    return False


# ════════════════════════════════════════════════════════════════
# 快速注册：添加到工具清单
# ════════════════════════════════════════════════════════════════

def register_frontend_tool(name: str, description: str, params: dict) -> None:
    """
    动态注册一个前端工具。
    调用此函数前需确保 React 端已实现对应的 handleAIAction case。
    
    Args:
        name: action 名称，如 "open_settings"
        description: 描述
        params: 参数 schema，如 {"show": {"type": "boolean", "required": True}}
    """
    _AI_TOOLS["tools"].append({
        "type": "frontend",
        "name": name,
        "description": description,
        "params": params,
    })


def register_backend_tool(name: str, description: str, endpoint: str) -> None:
    """动态注册一个后端工具"""
    _AI_TOOLS["tools"].append({
        "type": "backend",
        "name": name,
        "description": description,
        "endpoint": endpoint,
    })
