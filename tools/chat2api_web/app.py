#!/usr/bin/env python3
"""
Chat2API Web 配置面板 — 纯 stdlib + requests（系统预装）
无 Flask、无 pip、零外部依赖。

用法：
  python3 app.py              # 启动服务
  python3 app.py --port 8081  # 指定端口

部署目录：/home/debian/chat2api-web/
面板地址：http://127.0.0.1:8080/chat
"""

import http.server
import hashlib
import json
import os
import re
import sys
import urllib.parse
from pathlib import Path

import requests


# ─── 配置（环境变量覆盖） ──────────────────────────────
CHAT2API_HOST = os.environ.get('CHAT2API_HOST', 'http://127.0.0.1:8080')
CHAT2API_SECRET = os.environ.get('CHAT2API_SECRET', 'mgmt_79188b35-69f2-445b-9c9b-9b713a6dcf27')
PORT = int(os.environ.get('PORT', 8081))
WEB_PASSWORD = os.environ.get('WEB_PASSWORD', 'chat2api_web_2026')

# 无状态 token（重启后仍然有效）
_AUTH_SALT = '_c2w_auth_2026'
_AUTH_TOKEN = hashlib.sha256((WEB_PASSWORD + _AUTH_SALT).encode()).hexdigest()[:16]
_BEARER_PREFIX = 'Bearer '


def _validate_token(headers):
    """检查 Authorization Bearer token"""
    auth = headers.get('Authorization', '')
    if auth.startswith(_BEARER_PREFIX):
        token = auth[len(_BEARER_PREFIX):]
        return token == _AUTH_TOKEN
    return False


def _unauthorized():
    body = json.dumps({'error': '未授权，请先登录'}, ensure_ascii=False)
    return (401, {'Content-Type': 'application/json; charset=utf-8'}, body.encode('utf-8'))

# 文件路径
BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / 'static'
TEMPLATES_DIR = BASE_DIR / 'templates'

MIME_TYPES = {
    '.html': 'text/html; charset=utf-8',
    '.css': 'text/css; charset=utf-8',
    '.js': 'application/javascript; charset=utf-8',
    '.json': 'application/json',
    '.png': 'image/png',
    '.ico': 'image/x-icon',
    '.svg': 'image/svg+xml',
}


def _proxy(method, path, body=None):
    """代理请求到 Chat2API Management API"""
    url = f'{CHAT2API_HOST}/v0/management{path}'
    headers = {
        'Authorization': f'Bearer {CHAT2API_SECRET}',
        'Content-Type': 'application/json',
        'Accept': 'application/json',
    }
    try:
        resp = requests.request(method, url, headers=headers,
                                json=body, timeout=15)
        try:
            data = resp.json()
        except Exception:
            data = {'raw': resp.text}
        return data, resp.status_code
    except requests.exceptions.ConnectionError:
        return {'error': f'无法连接 Chat2API ({CHAT2API_HOST})'}, 502
    except requests.exceptions.Timeout:
        return {'error': 'Chat2API 请求超时'}, 504
    except Exception as e:
        return {'error': str(e)}, 500


def _api_status():
    """自检：Chat2API 连通性（通过 Management API 检查）"""
    url = f'{CHAT2API_HOST}/v0/management/proxy/status'
    headers = {
        'Authorization': f'Bearer {CHAT2API_SECRET}',
        'Accept': 'application/json',
    }
    try:
        resp = requests.get(url, headers=headers, timeout=5)
        if resp.status_code == 200:
            return {'connected': True, 'host': CHAT2API_HOST}
        return {'connected': False, 'host': CHAT2API_HOST,
                'error': f'HTTP {resp.status_code}'}
    except Exception as e:
        return {'connected': False, 'host': CHAT2API_HOST, 'error': str(e)}


def _json_response(data, status=200):
    """返回 JSON 响应"""
    body = json.dumps(data, ensure_ascii=False, indent=2)
    body_bytes = body.encode('utf-8')
    return (status, {'Content-Type': 'application/json; charset=utf-8'}, body_bytes)


def _static_response(path, status=200):
    """返回静态文件"""
    ext = Path(path).suffix.lower()
    content_type = MIME_TYPES.get(ext, 'application/octet-stream')

    # Try templates/ first for .html
    if ext == '.html':
        file_path = TEMPLATES_DIR / path
    else:
        file_path = STATIC_DIR / path

    if not file_path.exists() or not file_path.is_file():
        return _not_found()

    data = file_path.read_bytes()
    return (status, {'Content-Type': content_type}, data)


def _not_found(msg='Not Found'):
    body = json.dumps({'error': msg}, ensure_ascii=False)
    return (404, {'Content-Type': 'application/json; charset=utf-8'}, body.encode('utf-8'))


def _bad_request(msg):
    body = json.dumps({'error': msg}, ensure_ascii=False)
    return (400, {'Content-Type': 'application/json; charset=utf-8'}, body.encode('utf-8'))


class Chat2APIHandler(http.server.BaseHTTPRequestHandler):
    """HTTP 请求处理器"""

    def log_message(self, fmt, *args):
        """自定义日志格式"""
        sys.stderr.write(f'[Chat2API-WEB] {self.address_string()} - {fmt % args}\n')

    def _read_body(self):
        """读取请求体（JSON）"""
        length = int(self.headers.get('Content-Length', 0))
        if length == 0:
            return None
        raw = self.rfile.read(length)
        if not raw:
            return None
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            return None

    def _route(self, method):
        """路由分发"""
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path.rstrip('/') or '/'
        query = urllib.parse.parse_qs(parsed.query)

        # OPTIONS — CORS 预检
        if method == 'OPTIONS':
            self._send_response(204, {
                'Access-Control-Allow-Origin': '*',
                'Access-Control-Allow-Methods': 'GET, POST, PUT, DELETE, OPTIONS',
                'Access-Control-Allow-Headers': 'Content-Type, Authorization',
            }, b'')
            return

        # GET / — 页面
        if path == '/' and method == 'GET':
            status, headers, body = _static_response('index.html')
            self._send_response(status, headers, body)
            return

        # GET /static/* — 静态资源
        if path.startswith('/static/'):
            rel_path = path[len('/static/'):]
            status, headers, body = _static_response(rel_path)
            self._send_response(status, headers, body)
            return

        # POST /api/login — 登录
        if path == '/api/login' and method == 'POST':
            body_data = self._read_body()
            password = (body_data or {}).get('password', '')
            if password == WEB_PASSWORD:
                data = {'token': _AUTH_TOKEN, 'message': '登录成功'}
                status, headers, body = _json_response(data)
            else:
                status, headers, body = _unauthorized()
            self._send_response(status, headers, body)
            return

        # GET /api/check-auth — 鉴权检查（前端启动时用）
        if path == '/api/check-auth' and method == 'GET':
            if _validate_token(self.headers):
                status, headers, body = _json_response({'authenticated': True})
            else:
                status, headers, body = _unauthorized()
            self._send_response(status, headers, body)
            return

        # ── 以下所有 API 需要鉴权 ──
        if path.startswith('/api/'):
            if not _validate_token(self.headers):
                status, headers, body = _unauthorized()
                self._send_response(status, headers, body)
                return

        # GET /api/status — 自检
        if path == '/api/status' and method == 'GET':
            data = _api_status()
            status, headers, body = _json_response(data)
            self._send_response(status, headers, body)
            return

        # GET /api/providers — 提供者列表
        if path == '/api/providers' and method == 'GET':
            data, code = _proxy('GET', '/providers')
            status, headers, body = _json_response(data, code)
            self._send_response(status, headers, body)
            return

        # GET/PUT /api/providers/<id>
        m = re.match(r'^/api/providers/([^/]+)$', path)
        if m:
            pid = m.group(1)
            if method == 'GET':
                data, code = _proxy('GET', f'/providers/{pid}')
                status, headers, body = _json_response(data, code)
                self._send_response(status, headers, body)
                return
            elif method == 'PUT':
                body_data = self._read_body()
                data, code = _proxy('PUT', f'/providers/{pid}', body_data)
                status, headers, body = _json_response(data, code)
                self._send_response(status, headers, body)
                return

        # GET /api/accounts — 账号列表
        if path == '/api/accounts' and method == 'GET':
            data, code = _proxy('GET', '/accounts')
            status, headers, body = _json_response(data, code)
            self._send_response(status, headers, body)
            return

        # GET /api/accounts/<id> — 账号详情
        m = re.match(r'^/api/accounts/([^/]+)$', path)
        if m:
            aid = m.group(1)
            if method == 'GET':
                data, code = _proxy('GET', f'/accounts/{aid}')
                status, headers, body = _json_response(data, code)
                self._send_response(status, headers, body)
                return

        # POST /api/proxy/<action>
        m = re.match(r'^/api/proxy/(status|start|stop|restart)$', path)
        if m:
            action = m.group(1)
            if method == 'POST':
                if action == 'status':
                    data, code = _proxy('GET', '/proxy/status')
                else:
                    data, code = _proxy('POST', f'/proxy/{action}')
                status, headers, body = _json_response(data, code)
                self._send_response(status, headers, body)
                return
            elif method == 'GET' and action == 'status':
                data, code = _proxy('GET', '/proxy/status')
                status, headers, body = _json_response(data, code)
                self._send_response(status, headers, body)
                return

        # GET/PUT /api/config — 配置
        if path == '/api/config' and method == 'GET':
            data, code = _proxy('GET', '/config')
            status, headers, body = _json_response(data, code)
            self._send_response(status, headers, body)
            return

        # PUT /api/config/<key> — 修改单项配置
        m = re.match(r'^/api/config/([^/]+)$', path)
        if m and method == 'PUT':
            key = m.group(1)
            body_data = self._read_body()
            if body_data and 'value' in body_data:
                data, code = _proxy('PUT', f'/config/{key}', body_data)
            else:
                data, code = {'error': '请求体需要包含 "value" 字段'}, 400
            status, headers, body = _json_response(data, code)
            self._send_response(status, headers, body)
            return

        # GET /api/stats — 统计
        if path == '/api/stats' and method == 'GET':
            data, code = _proxy('GET', '/statistics')
            status, headers, body = _json_response(data, code)
            self._send_response(status, headers, body)
            return

        # 未匹配 → 404
        self._send_response(*_not_found())

    def _send_response(self, status, headers, body):
        self.send_response(status)
        for k, v in headers.items():
            self.send_header(k, v)
        self.send_header('Content-Length', str(len(body)))
        # CORS for local dev
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, PUT, POST, DELETE, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type, Authorization')
        self.end_headers()
        self.wfile.write(body)

    # HTTP method dispatchers
    def do_GET(self):
        self._route('GET')

    def do_PUT(self):
        self._route('PUT')

    def do_POST(self):
        self._route('POST')

    def do_OPTIONS(self):
        """CORS preflight"""
        self._send_response(204, {
            'Access-Control-Allow-Origin': '*',
            'Access-Control-Allow-Methods': 'GET, PUT, POST, DELETE, OPTIONS',
            'Access-Control-Allow-Headers': 'Content-Type, Authorization',
        }, b'')


def main():
    import argparse
    parser = argparse.ArgumentParser(description='Chat2API Web Configuration Panel')
    parser.add_argument('--port', type=int, default=PORT, help=f'Listen port (default: {PORT})')
    parser.add_argument('--host', default='0.0.0.0', help='Bind address (default: 0.0.0.0)')
    args = parser.parse_args()

    server = http.server.HTTPServer((args.host, args.port), Chat2APIHandler)
    print(f'Chat2API Web Panel → http://{args.host}:{args.port}')
    print(f'  Management API: {CHAT2API_HOST}')
    print(f'  Auth: {"enabled" if CHAT2API_SECRET else "DISABLED (no secret!)"}')
    print(f'  Press Ctrl+C to stop')

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print('\nShutting down...')
        server.server_close()


if __name__ == '__main__':
    main()
