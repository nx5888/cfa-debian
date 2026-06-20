#!/usr/bin/env python3
"""core.py — 通用智能体框架

功能：
  1. HTTP 服务（Tauri AI Tools 三端点）
  2. WebSocket 实时推送
  3. 行业插件自动发现与加载
  4. 后台监控线程管理
  5. 可配置通知

使用：python -m agent_server
"""

import json
import os
import sys
import time
import struct
import hashlib
import base64
import threading
import socket
import select
import subprocess
import importlib
import pkgutil
from http.server import HTTPServer, BaseHTTPRequestHandler
from socketserver import ThreadingMixIn
from typing import Any, Callable, Dict, List, Optional

from agent_server.industry.interface import IndustryPlugin, PluginError


# ═══════════════════════════════════════════════════════════════
#  配置
# ═══════════════════════════════════════════════════════════════

def _load_config() -> dict:
    """加载 config.json，支持环境变量覆盖"""
    base_dir = os.path.dirname(os.path.abspath(__file__))
    cfg_path = os.environ.get("AGENT_CONFIG",
                              os.path.join(base_dir, "config.json"))
    cfg = {
        "agent_id": "agent_server",
        "description": "通用智能体框架",
        "http_port": 8877,
        "ws_port": 8878,
        "monitor_interval": 5,
        "data_dir": os.path.join(base_dir, "data"),
        "notification": {"type": "log"},
        "data_server": "http://127.0.0.1:8765",
        "plugins": {},
    }
    if os.path.exists(cfg_path):
        with open(cfg_path, "r", encoding="utf-8") as f:
            cfg.update(json.load(f))
    # 环境变量覆盖
    for env_key, cfg_key in [
        ("AGENT_HTTP_PORT", "http_port"),
        ("AGENT_WS_PORT", "ws_port"),
        ("AGENT_DATA_DIR", "data_dir"),
        ("DATA_SERVER", "data_server"),
    ]:
        if env_key in os.environ:
            cfg[cfg_key] = int(os.environ[env_key]) if cfg_key.endswith("_port") else os.environ[env_key]
    # 确保 data_dir 是绝对路径
    if not os.path.isabs(cfg["data_dir"]):
        cfg["data_dir"] = os.path.join(base_dir, cfg["data_dir"])
    return cfg


# ═══════════════════════════════════════════════════════════════
#  通知
# ═══════════════════════════════════════════════════════════════

def _make_notify_func(cfg: dict) -> Callable[[str], None]:
    """根据配置创建通知函数"""
    ncfg = cfg.get("notification", {})
    ntype = ncfg.get("type", "log")
    _last_notify = [""]  # 闭包记录最后通知内容（防重复）

    if ntype == "qwenpaw_channels_send":
        channel = ncfg.get("channel", "qq")
        session = ncfg.get("target_session", "")
        user = ncfg.get("target_user", "")
        agent_id = ncfg.get("agent_id", "agent_server")

        def _notify(msg: str):
            # 去重：相同消息 60 秒内不重复推
            nonlocal _last_notify
            if msg == _last_notify[0]:
                return
            _last_notify[0] = msg
            try:
                args = ["qwenpaw", "channels", "send",
                        "--channel", channel, "--text", msg]
                if session:
                    args += ["--session", session]
                subprocess.run(args, capture_output=True, timeout=10, encoding='utf-8', errors='replace')
            except Exception as e:
                print(f"[通知] 推送失败: {e}")

    elif ntype == "qwenpaw_agent_chat":
        """直接推给目标 Agent（不走外部通道，不碰 QwenPaw 内部文件）"""
        to_agent = ncfg.get("to_agent", "rts20260428")
        from_agent = ncfg.get("from_agent", "agent_server")

        def _notify(msg: str):
            nonlocal _last_notify
            if msg == _last_notify[0]:
                return
            _last_notify[0] = msg
            try:
                args = ["qwenpaw", "agents", "chat",
                        "--from-agent", from_agent,
                        "--to-agent", to_agent,
                        "--text", msg]
                subprocess.run(args, capture_output=True, timeout=30, encoding='utf-8', errors='replace')
            except Exception as e:
                print(f"[通知] 推送给 {to_agent} 失败: {e}")

    else:  # log
        log_path = ncfg.get("log_file", "")

        def _notify(msg: str):
            nonlocal _last_notify
            if msg == _last_notify[0]:
                return
            _last_notify[0] = msg
            ts = time.strftime("%Y-%m-%d %H:%M:%S")
            line = f"[{ts}] {msg}"
            print(line)
            if log_path:
                try:
                    with open(log_path, "a", encoding="utf-8") as f:
                        f.write(line + "\n")
                except OSError:
                    pass

    return _notify


# ═══════════════════════════════════════════════════════════════
#  插件管理
# ═══════════════════════════════════════════════════════════════

def _discover_plugins(cfg: dict, notify_func: Callable) -> List[IndustryPlugin]:
    """扫描 plugins/ 目录，加载所有 IndustryPlugin 实现"""
    plugins: List[IndustryPlugin] = []
    base_dir = os.path.dirname(os.path.abspath(__file__))
    data_dir = cfg.get("data_dir", os.path.join(base_dir, "data"))
    plugin_configs = cfg.get("plugins", {})

    import agent_server.plugins as plugin_pkg
    for importer, modname, ispkg in pkgutil.iter_modules(plugin_pkg.__path__):
        try:
            module = importlib.import_module(f"agent_server.plugins.{modname}")
        except Exception as e:
            print(f"[插件] 加载 {modname} 失败: {e}")
            continue
        for attr_name in dir(module):
            attr = getattr(module, attr_name)
            if (isinstance(attr, type) and issubclass(attr, IndustryPlugin)
                    and attr is not IndustryPlugin):
                try:
                    instance = attr()
                    pcfg = plugin_configs.get(instance.name, {})
                    if pcfg.get("enabled", True) is False:
                        print(f"[插件] {instance.name} 已禁用，跳过")
                        continue
                    pdata_dir = os.path.join(data_dir, instance.name)
                    os.makedirs(pdata_dir, exist_ok=True)
                    instance.init(pcfg, pdata_dir, notify_func)
                    instance.load()
                    plugins.append(instance)
                    print(f"[插件] 已加载: {instance.display_name} ({instance.name})")
                except Exception as e:
                    print(f"[插件] 实例化 {modname}.{attr_name} 失败: {e}")
    return plugins


# ═══════════════════════════════════════════════════════════════
#  HTTP 服务
# ═══════════════════════════════════════════════════════════════

class _ThreadedHTTPServer(ThreadingMixIn, HTTPServer):
    allow_reuse_addr = True
    daemon_threads = True


class _AgentHandler(BaseHTTPRequestHandler):
    """HTTP 请求处理（Tauri AI Tools 协议 + 健康检查）"""

    # 由 Server 注入
    plugins: List[IndustryPlugin] = []
    cfg: dict = {}

    # ── 工具 ──────────────────────────────────────────────────
    def do_GET(self):
        if self.path == "/api/ai/tools":
            self._handle_tools()
        elif self.path == "/api/ai/state":
            self._handle_state()
        elif self.path == "/health":
            self._send_json(200, {"status": "ok",
                                  "agent_id": self.cfg.get("agent_id"),
                                  "plugins": [p.name for p in self.plugins],
                                  "uptime": time.time() - _start_time})
        else:
            self._send_json(404, {"error": "not_found", "path": self.path})

    def do_POST(self):
        if self.path == "/api/ai/action":
            self._handle_action()
        else:
            self._send_json(404, {"error": "not_found", "path": self.path})

    # ── 处理方法 ──────────────────────────────────────────────
    def _handle_tools(self):
        all_tools = []
        for p in self.plugins:
            all_tools.extend(p.get_tools())
        self._send_json(200, {
            "agent": self.cfg.get("agent_id", "agent_server"),
            "description": self.cfg.get("description", ""),
            "base_url": f"http://127.0.0.1:{self.cfg.get('http_port', 8877)}",
            "tools": all_tools,
        })

    def _handle_state(self):
        states = {}
        for p in self.plugins:
            states[p.name] = p.get_state()
        self._send_json(200, {
            "agent_id": self.cfg.get("agent_id"),
            "plugins": states,
            "uptime": time.time() - _start_time,
        })

    def _handle_action(self):
        try:
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length) if length > 0 else b"{}"
            data = json.loads(body)
        except (json.JSONDecodeError, ValueError, OSError):
            self._send_json(400, {"success": False, "error": "invalid_json"})
            return

        action = data.get("action", "")
        params = data.get("params", {})
        if not action:
            self._send_json(400, {"success": False, "error": "action_required"})
            return

        # 按 action 前缀匹配插件: plugin_name.action_name
        parts = action.split(".", 1)
        if len(parts) == 2:
            pname, act = parts
            for p in self.plugins:
                if p.name == pname:
                    try:
                        result = p.handle_action(act, params)
                        self._send_json(200, result)
                    except PluginError as e:
                        self._send_json(400, {"success": False, "error": str(e)})
                    return
            self._send_json(404, {"success": False, "error": f"plugin '{pname}' not found"})
        else:
            # 无前缀，广播给所有插件，先响应者返回
            for p in self.plugins:
                try:
                    result = p.handle_action(action, params)
                    if result.get("success"):
                        self._send_json(200, result)
                        return
                except PluginError:
                    continue
            self._send_json(404, {"success": False, "error": f"action '{action}' not handled"})

    # ── 辅助 ──────────────────────────────────────────────────
    def _send_json(self, status: int, data: dict):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *args):
        pass  # 静默日志，避免刷屏

    # Suppress those annoying ICMP/connection-reset tracebacks
    def handle_one_request(self):
        try:
            super().handle_one_request()
        except (ConnectionResetError, BrokenPipeError, OSError):
            pass


_start_time = time.time()


# ═══════════════════════════════════════════════════════════════
#  WebSocket 服务
# ═══════════════════════════════════════════════════════════════

_WS_CLIENTS: List[socket.socket] = []
_WS_LOCK = threading.Lock()


def _ws_handshake(client: socket.socket, request: bytes) -> bool:
    """完成 WebSocket 握手"""
    try:
        headers = request.decode("utf-8", errors="replace")
        for line in headers.split("\r\n"):
            if line.lower().startswith("sec-websocket-key:"):
                key = line.split(":", 1)[1].strip()
                GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
                accept = base64.b64encode(
                    hashlib.sha1((key + GUID).encode()).digest()
                ).decode()
                resp = (
                    "HTTP/1.1 101 Switching Protocols\r\n"
                    "Upgrade: websocket\r\n"
                    "Connection: Upgrade\r\n"
                    f"Sec-WebSocket-Accept: {accept}\r\n\r\n"
                )
                client.sendall(resp.encode())
                return True
    except Exception:
        pass
    return False


def _ws_send(client: socket.socket, data: bytes):
    """发送 WebSocket 帧"""
    try:
        frame = bytearray()
        frame.append(0x81)  # FIN + text
        length = len(data)
        if length < 126:
            frame.append(length)
        elif length < 65536:
            frame.append(126)
            frame += struct.pack(">H", length)
        else:
            frame.append(127)
            frame += struct.pack(">Q", length)
        client.sendall(bytes(frame) + data)
    except (OSError, ConnectionResetError, BrokenPipeError):
        with _WS_LOCK:
            if client in _WS_CLIENTS:
                _WS_CLIENTS.remove(client)


def _ws_broadcast(data: dict):
    """向所有 WS 客户端广播 JSON 消息"""
    payload = json.dumps(data, ensure_ascii=False).encode("utf-8")
    with _WS_LOCK:
        dead = []
        for c in _WS_CLIENTS:
            try:
                _ws_send(c, payload)
            except Exception:
                dead.append(c)
        for c in dead:
            try:
                c.close()
            except Exception:
                pass
            _WS_CLIENTS.remove(c)


def _ws_server(host: str, port: int):
    """WebSocket 服务线程"""
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        srv.bind((host, port))
        srv.listen(5)
        srv.settimeout(1.0)
        print(f"[WS] 监听 {host}:{port}")
    except OSError as e:
        print(f"[WS] 绑定失败 {host}:{port} — {e}")
        return

    while True:
        try:
            client, addr = srv.accept()
        except socket.timeout:
            continue
        except OSError:
            break

        # 读取 HTTP 升级请求
        try:
            data = client.recv(4096)
            if _ws_handshake(client, data):
                with _WS_LOCK:
                    _WS_CLIENTS.append(client)
                print(f"[WS] 新连接: {addr[0]}:{addr[1]}")
                # 立即推送当前报价
                _ws_broadcast({"type": "connected",
                               "message": "agent_server ws ready"})
            else:
                client.close()
        except Exception:
            try:
                client.close()
            except Exception:
                pass

    srv.close()


# ═══════════════════════════════════════════════════════════════
#  监控循环
# ═══════════════════════════════════════════════════════════════

def _monitor_loop(plugins: List[IndustryPlugin], interval: float):
    """后台监控线程"""
    while True:
        for p in plugins:
            try:
                result = p.on_monitor_cycle()
                if result is not None:
                    _ws_broadcast({
                        "type": "monitor",
                        "plugin": p.name,
                        "data": result,
                    })
            except Exception as e:
                print(f"[监控] {p.name} 周期异常: {e}")
        time.sleep(interval)


# ═══════════════════════════════════════════════════════════════
#  启动
# ═══════════════════════════════════════════════════════════════

def start():
    """启动智能体框架"""
    cfg = _load_config()
    notify_func = _make_notify_func(cfg)

    print(f"[Agent] {cfg.get('agent_id', 'agent_server')}")
    print(f"[Agent] {cfg.get('description', '')}")

    # 加载插件
    plugins = _discover_plugins(cfg, notify_func)
    if not plugins:
        print("[Agent] ⚠ 未加载任何插件")
    else:
        print(f"[Agent] 已加载 {len(plugins)} 个插件: {[p.name for p in plugins]}")

    # 注入到 HTTP handler
    _AgentHandler.plugins = plugins
    _AgentHandler.cfg = cfg
    # 记录 start_time 到 handler 的作用域
    global _start_time

    # 启动 WS 线程
    ws_thread = threading.Thread(
        target=_ws_server,
        args=("0.0.0.0", cfg.get("ws_port", 8878)),
        daemon=True,
    )
    ws_thread.start()

    # 启动监控线程
    interval = cfg.get("monitor_interval", 5)
    monitor_thread = threading.Thread(
        target=_monitor_loop,
        args=(plugins, interval),
        daemon=True,
    )
    monitor_thread.start()

    # 启动 HTTP 服务
    host = "0.0.0.0"
    port = cfg.get("http_port", 8877)
    server = _ThreadedHTTPServer((host, port), _AgentHandler)
    print(f"[HTTP] 监听 {host}:{port}")
    print(f"[HTTP]  /api/ai/tools   — 能力发现")
    print(f"[HTTP]  /api/ai/state   — 状态查询")
    print(f"[HTTP]  /api/ai/action  — 执行操作")
    print(f"[HTTP]  /health         — 健康检查")
    print(f"[WS]    ws://127.0.0.1:{cfg.get('ws_port', 8878)}  — 实时推送")
    print("[Agent] 已就绪")

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[Agent] 关闭中...")
        for p in plugins:
            try:
                p.save()
            except Exception as e:
                print(f"[插件] {p.name} 保存失败: {e}")
        server.server_close()
        print("[Agent] 已关闭")


if __name__ == "__main__":
    start()
