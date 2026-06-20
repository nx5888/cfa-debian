#!/usr/bin/env python3
"""rts_agent_server.py — 独立智能体框架

Tauri AI Tools 三端点 + 后台监控 + WebSocket 实时推送 + 主动通知。
第一个Agent：持仓价格监控。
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
import urllib.request
import urllib.error
from http.server import HTTPServer, BaseHTTPRequestHandler
from socketserver import ThreadingMixIn
from typing import Any, Dict, List, Optional, Set

# ── 配置 ──
AGENT_PORT = int(os.environ.get("AGENT_PORT", "8877"))
AGENT_ID = "position_monitor"
DATA_SERVER = os.environ.get("DATA_SERVER", "http://127.0.0.1:8765")
QUOTES_INTERVAL = 5  # 行情推送间隔（秒）

POSITIONS_FILE = os.path.join(os.path.dirname(__file__), "agent_positions.json")
ALERTS_FILE = os.path.join(os.path.dirname(__file__), "agent_alerts.json")

# ── 数据持久化 ──
_positions: List[Dict] = []  # [{symbol, name, buy_price, qty, cost, stop_loss, take_profit}]
_alerts: List[Dict] = []     # [{symbol, direction, price, triggered, created_at, triggered_at}]
_state: Dict[str, Any] = {
    "status": "running",
    "positions_count": 0,
    "alerts_count": 0,
    "last_quote_time": 0,
    "last_quote_prices": {},
    "last_notification": "",
    "uptime": time.time(),
}


def _load_json(path: str, default: list = None) -> list:
    if not os.path.exists(path):
        return default or []
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError):
        return default or []


def _save_json(path: str, data: list):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


# ── 工具定义 ──
_AI_TOOLS = {
    "agent": AGENT_ID,
    "description": "持仓价格监控智能体 — 盯盘、止损止盈、实时通知",
    "base_url": f"http://127.0.0.1:{AGENT_PORT}",
    "tools": [
        {"type": "backend", "name": "add_position",
         "description": "记录买入持仓",
         "params": {
             "symbol": {"type": "string", "required": True, "desc": "股票代码 e.g. sz002415"},
             "name": {"type": "string", "required": True, "desc": "股票名称"},
             "buy_price": {"type": "number", "required": True, "desc": "买入价"},
             "qty": {"type": "integer", "required": True, "desc": "股数"},
             "cost": {"type": "number", "required": False, "desc": "成本价(含手续费)"},
             "stop_loss": {"type": "number", "required": False, "desc": "止损价"},
             "take_profit": {"type": "number", "required": False, "desc": "止盈价"},
         }},
        {"type": "backend", "name": "remove_position",
         "description": "清仓移除记录",
         "params": {"symbol": {"type": "string", "required": True}}},
        {"type": "backend", "name": "list_positions",
         "description": "查看所有持仓", "params": {}},
        {"type": "backend", "name": "set_alert",
         "description": "设置价格告警",
         "params": {
             "symbol": {"type": "string", "required": True},
             "direction": {"type": "string", "required": True, "desc": "up/down"},
             "price": {"type": "number", "required": True},
         }},
        {"type": "backend", "name": "get_status",
         "description": "Agent运行状态", "params": {}},
    ],
}


# ── WebSocket 简单实现（RFC 6455） ──

_WS_CLIENTS: Set[tuple] = set()  # {(conn, addr), ...}
_WS_LOCK = threading.Lock()
_QUOTES_BROADCAST = {}  # 最新报价缓存，供 WS 新连接立即推送


def _ws_handshake_key(headers: str) -> Optional[str]:
    """提取 Sec-WebSocket-Key 并计算 accept"""
    for line in headers.split("\r\n"):
        if line.lower().startswith("sec-websocket-key:"):
            key = line.split(":", 1)[1].strip()
            GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
            accept = base64.b64encode(
                hashlib.sha1((key + GUID).encode()).digest()
            ).decode()
            return accept
    return None


def _ws_encode_frame(data: bytes, opcode: int = 0x1) -> bytes:
    """编码 WebSocket 数据帧"""
    frame = bytearray()
    frame.append(0x80 | opcode)  # FIN + opcode
    length = len(data)
    if length < 126:
        frame.append(length)
    elif length < 65536:
        frame.append(126)
        frame.extend(struct.pack(">H", length))
    else:
        frame.append(127)
        frame.extend(struct.pack(">Q", length))
    frame.extend(data)
    return bytes(frame)


def _ws_decode_frame(data: bytes) -> Optional[bytes]:
    """解码 WebSocket 数据帧（仅处理 text, 无分片）"""
    if len(data) < 2:
        return None
    opcode = data[0] & 0x0F
    masked = data[1] & 0x80
    length = data[1] & 0x7F
    offset = 2
    if length == 126:
        length = struct.unpack(">H", data[2:4])[0]
        offset = 4
    elif length == 127:
        length = struct.unpack(">Q", data[2:10])[0]
        offset = 10
    if masked:
        mask = data[offset:offset + 4]
        offset += 4
        payload = bytes(b ^ mask[i % 4] for i, b in enumerate(data[offset:offset + length]))
    else:
        payload = data[offset:offset + length]
    if opcode == 0x8:  # close
        return b""
    if opcode in (0x1, 0x2):
        return payload
    return None


def _ws_broadcast(message: str):
    """广播消息给所有 WS 客户端"""
    data = _ws_encode_frame(message.encode("utf-8"))
    with _WS_LOCK:
        dead = []
        for conn, addr in _WS_CLIENTS:
            try:
                conn.sendall(data)
            except Exception:
                dead.append((conn, addr))
        for d in dead:
            _WS_CLIENTS.discard(d)


def _ws_handle_client(conn, addr):
    """处理单个 WS 连接"""
    try:
        # 读取 HTTP 升级请求
        req = b""
        while b"\r\n\r\n" not in req:
            chunk = conn.recv(4096)
            if not chunk:
                return
            req += chunk
            if len(req) > 8192:
                return
        headers = req.decode("utf-8", errors="replace")

        # 握手
        accept = _ws_handshake_key(headers)
        if not accept:
            return
        response = (
            "HTTP/1.1 101 Switching Protocols\r\n"
            "Upgrade: websocket\r\n"
            "Connection: Upgrade\r\n"
            f"Sec-WebSocket-Accept: {accept}\r\n"
            "\r\n"
        )
        conn.sendall(response.encode())

        # 注册客户端
        with _WS_LOCK:
            _WS_CLIENTS.add((conn, addr))

        # 立即推送当前报价
        if _QUOTES_BROADCAST:
            try:
                conn.sendall(_ws_encode_frame(
                    json.dumps({"type": "quote", "data": _QUOTES_BROADCAST}).encode()
                ))
            except Exception:
                pass

        # 读取客户端消息（保活）
        while True:
            chunk = conn.recv(4096)
            if not chunk:
                break
            payload = _ws_decode_frame(chunk)
            if payload is None:
                continue
            if payload == b"":  # close frame
                break
            # ping → pong
            if chunk[0] & 0x0F == 0x9:
                conn.sendall(_ws_encode_frame(b"", opcode=0xA))
    except Exception:
        pass
    finally:
        with _WS_LOCK:
            _WS_CLIENTS.discard((conn, addr))
        try:
            conn.close()
        except Exception:
            pass


def _ws_server_loop():
    """WebSocket 服务线程"""
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    ws_port = AGENT_PORT + 1  # WS 端口 = HTTP 端口 + 1
    sock.bind(("0.0.0.0", ws_port))
    sock.listen(16)
    sock.settimeout(1.0)
    print(f"[{AGENT_ID}] WS 端口 {ws_port}")

    while True:
        try:
            conn, addr = sock.accept()
            threading.Thread(target=_ws_handle_client, args=(conn, addr), daemon=True).start()
        except socket.timeout:
            continue
        except Exception:
            time.sleep(0.1)


def _fetch_quotes(symbols: List[str]) -> Dict[str, Dict]:
    """批量查行情，返回 {symbol: {price, change_pct, ...}}"""
    if not symbols:
        return {}
    try:
        codes = ",".join(symbols)
        url = f"{DATA_SERVER}/quotes?symbols={codes}"
        resp = urllib.request.urlopen(url, timeout=5)
        data = json.loads(resp.read().decode())
        result = {}
        for item in data if isinstance(data, list) else []:
            sym = item.get("symbol", "")
            result[sym] = {
                "price": item.get("price", 0),
                "change_pct": item.get("change_pct", 0),
                "high": item.get("high", 0),
                "low": item.get("low", 0),
                "open": item.get("open", 0),
                "last_close": item.get("last_close", 0),
                "timestamp": item.get("timestamp", 0),
            }
        return result
    except Exception as e:
        return {}


def _check_alerts(quotes: Dict[str, Dict]):
    """检查所有告警是否触发"""
    global _state
    for alert in _alerts:
        if alert.get("triggered"):
            continue
        sym = alert["symbol"]
        q = quotes.get(sym)
        if not q:
            continue
        price = q["price"]
        direction = alert["direction"]
        threshold = alert["price"]
        triggered = False
        if direction == "up" and price >= threshold:
            triggered = True
        elif direction == "down" and price <= threshold:
            triggered = True
        if triggered:
            alert["triggered"] = True
            alert["triggered_at"] = time.time()
            msg = (f"🔔 价格告警 {alert.get('symbol','')} "
                   f"触发{direction=='up'and'上方' or '下方'}阈值 {threshold}，当前价 {price}")
            _state["last_notification"] = msg
            _send_notification(msg)
    _save_json(ALERTS_FILE, _alerts)


def _check_positions(quotes: Dict[str, Dict]):
    """检查持仓是否触达止盈止损"""
    global _state
    for pos in _positions:
        sym = pos["symbol"]
        q = quotes.get(sym)
        if not q:
            continue
        price = q["price"]
        sl = pos.get("stop_loss")
        tp = pos.get("take_profit")
        if sl and price <= sl:
            msg = (f"🔴 止损触发 {pos.get('name','')}({sym}) "
                   f"止损价 {sl}，当前价 {price}")
            _state["last_notification"] = msg
            _send_notification(msg)
        if tp and price >= tp:
            msg = (f"🟢 止盈触发 {pos.get('name','')}({sym}) "
                   f"止盈价 {tp}，当前价 {price}")
            _state["last_notification"] = msg
            _send_notification(msg)


def _send_notification(text: str):
    """通过 channels send 推送给主Agent"""
    # 当前主Agent会话信息（硬编码，后续可动态获取）
    cmd = (
        f'qwenpaw channels send'
        f' --agent-id {AGENT_ID}'
        f' --channel qq'
        f' --target-user 76DD826E686B3DF8989D65390DD11F8A'
        f' --target-session qq:76DD826E686B3DF8989D65390DD11F8A'
        f' --text "{text}"'
    )
    try:
        os.system(cmd)
    except Exception:
        pass


def _monitor_loop():
    """后台监控线程：轮询报价 → 广播 WS → 检查告警/持仓"""
    global _QUOTES_BROADCAST
    while True:
        try:
            # 收集所有需要监控的标的
            symbols = set()
            for pos in _positions:
                symbols.add(pos["symbol"])
            for alert in _alerts:
                if not alert.get("triggered"):
                    symbols.add(alert["symbol"])
            if symbols:
                quotes = _fetch_quotes(list(symbols))
                if quotes:
                    _state["last_quote_time"] = time.time()
                    _state["last_quote_prices"] = {s: q["price"] for s, q in quotes.items()}
                    _QUOTES_BROADCAST = quotes
                    # WS 广播
                    _ws_broadcast(json.dumps({"type": "quote", "data": quotes}))
                    _check_positions(quotes)
                    _check_alerts(quotes)
        except Exception:
            pass
        time.sleep(QUOTES_INTERVAL)


# ── HTTP Handler ──
class AgentHandler(BaseHTTPRequestHandler):
    """HTTP 请求处理（含 WebSocket 升级）"""

    def _send_json(self, data, code=200):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_body(self) -> dict:
        length = int(self.headers.get("Content-Length", 0))
        if length == 0:
            return {}
        return json.loads(self.rfile.read(length))

    def do_GET(self):
        if self.path == "/api/ai/tools":
            self._send_json(_AI_TOOLS)
        elif self.path == "/api/ai/state":
            _state["positions_count"] = len(_positions)
            _state["alerts_count"] = len(_alerts)
            self._send_json(_state)
        elif self.path == "/api/ai/positions":
            self._send_json({"positions": _positions})
        elif self.path == "/api/ai/alerts":
            self._send_json({"alerts": _alerts})
        elif self.path == "/health":
            self._send_json({"status": "ok", "agent": AGENT_ID})
        else:
            self._send_json({"error": "not found"}, 404)

    def do_POST(self):
        if self.path == "/api/ai/action":
            body = self._read_body()
            action = body.get("action", "")
            params = body.get("params", {})
            result = _handle_action(action, params)
            self._send_json(result)
        else:
            self._send_json({"error": "not found"}, 404)

    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def log_message(self, format, *args):
        pass  # 安静运行


class ThreadedHTTPServer(ThreadingMixIn, HTTPServer):
    """多线程 HTTP 服务器"""
    allow_reuse_address = True
    daemon_threads = True


# ── Action 处理 ──
def _handle_action(action: str, params: dict) -> dict:
    global _positions, _alerts
    if action == "add_position":
        pos = {
            "symbol": params.get("symbol", ""),
            "name": params.get("name", ""),
            "buy_price": params.get("buy_price", 0),
            "qty": params.get("qty", 0),
            "cost": params.get("cost", params.get("buy_price", 0)),
            "stop_loss": params.get("stop_loss"),
            "take_profit": params.get("take_profit"),
            "created_at": time.time(),
        }
        _positions.append(pos)
        _save_json(POSITIONS_FILE, _positions)
        return {"success": True, "position": pos}
    elif action == "remove_position":
        symbol = params.get("symbol", "")
        _positions = [p for p in _positions if p["symbol"] != symbol]
        _save_json(POSITIONS_FILE, _positions)
        return {"success": True}
    elif action == "list_positions":
        return {"success": True, "positions": _positions}
    elif action == "set_alert":
        alert = {
            "symbol": params.get("symbol", ""),
            "direction": params.get("direction", ""),
            "price": params.get("price", 0),
            "triggered": False,
            "created_at": time.time(),
            "triggered_at": None,
        }
        _alerts.append(alert)
        _save_json(ALERTS_FILE, _alerts)
        return {"success": True, "alert": alert}
    elif action == "get_status":
        _state["positions_count"] = len(_positions)
        _state["alerts_count"] = len(_alerts)
        return {"success": True, "state": _state}
    return {"success": False, "error": f"unknown action: {action}"}


# ── 启动 ──
def main():
    global _positions, _alerts
    _positions = _load_json(POSITIONS_FILE)
    _alerts = _load_json(ALERTS_FILE)

    # 启动监控线程
    monitor = threading.Thread(target=_monitor_loop, daemon=True)
    monitor.start()

    # 启动 WS 线程
    ws_thread = threading.Thread(target=_ws_server_loop, daemon=True)
    ws_thread.start()
    time.sleep(0.1)  # 确保 WS 先启动

    print(f"[{AGENT_ID}] 启动 | HTTP {AGENT_PORT} | WS {AGENT_PORT+1}")
    print(f"[{AGENT_ID}] 持仓 {len(_positions)} 个 | 告警 {len(_alerts)} 个")

    # 启动 HTTP
    server = ThreadedHTTPServer(("0.0.0.0", AGENT_PORT), AgentHandler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print(f"\n[{AGENT_ID}] 停止")
        server.shutdown()


if __name__ == "__main__":
    main()
