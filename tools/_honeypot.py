"""
_honeypot.py — 轻量蜜罐系统（零依赖）

在指定端口上监听连接，记录攻击者 IP 和时间，推送告警。

用法:
  from _honeypot import Honeypot
  hp = Honeypot(alert_callback=print)
  hp.start()
  ...
  hp.stop()
"""
import socket
import threading
import time
import logging
import json
from urllib import request as url_request

logger = logging.getLogger('cfa_agent.honeypot')

# 默认蜜罐端口（高位端口，无需管理员权限）
# 低端口（<1024）在 Windows 上需要管理员权限，绑定失败自动降级到高位
DEFAULT_PORTS = [2222, 2223, 23389, 8443, 13306, 11433, 16379]


def _geoip(ip: str) -> dict:
    """IP归属地查询（免费，无需API key）"""
    try:
        if ip in ('127.0.0.1', '::1', 'localhost'):
            return {"ip": ip, "country": "本地", "city": "本机"}
        r = url_request.urlopen(f'http://ip-api.com/json/{ip}?fields=query,country,city,org,isp', timeout=5)
        return json.loads(r.read())
    except Exception:
        return {"ip": ip, "country": "?", "city": "?"}


class HoneypotService(threading.Thread):
    """单个蜜罐端口监听服务"""

    def __init__(self, port: int, alert_callback=None):
        super().__init__(daemon=True)
        self.port = port
        self.alert_callback = alert_callback
        self._running = False
        self._sock = None

    def run(self):
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._sock.settimeout(1.0)
        # 白名单降级：首选端口绑定失败后，仅尝试明确列出的高位端口
        _fallback_ports = [8443, 2222, 2223, 23389, 13306]
        _candidates = [self.port] + [p for p in _fallback_ports if p != self.port]
        _last_error = None
        for _port in _candidates:
            try:
                self._sock.bind(('0.0.0.0', _port))
                self._sock.listen(5)
                self._running = True
                if _port != self.port:
                    logger.info(f"Honeypot fallback: port {self.port}→{_port}")
                logger.info(f"Honeypot listening on port {_port}")
                self.port = _port  # 更新实际绑定端口
                break  # 跳出候选循环，进入 accept 循环
            except OSError as e:
                _last_error = e
                logger.warning(f"Honeypot port {_port} bind failed: {e}")
                continue
        else:
            # for 循环正常结束（未 break）→ 全部端口失败
            logger.error(f"Honeypot ALL ports failed (last error: {_last_error}), "
                         f"giving up on port {self.port}")
            try:
                self._sock.close()
            except Exception:
                pass
            self._sock = None
            return  # 不进 accept 循环

        while self._running:
            try:
                conn, addr = self._sock.accept()
                ip = addr[0]
                logger.warning(f"Honeypot hit on port {self.port} from {ip}")
                if self.alert_callback:
                    geo = _geoip(ip)
                    loc = f"{geo.get('country','?')} {geo.get('city','?')}"
                    self.alert_callback({
                        'type': 'honeypot_hit', 'level': 'WARNING',
                        'msg': f"蜜罐触发: 端口{self.port} 被 {ip}({loc}) 连接",
                        'data': {'ip': ip, 'port': self.port, 'geo': geo}
                    })
                conn.close()
            except socket.timeout:
                continue
            except Exception as e:
                if self._running:
                    logger.error(f"Honeypot port {self.port} error: {e}")

    def stop(self):
        self._running = False
        if self._sock:
            try:
                self._sock.close()
            except Exception:
                pass


class Honeypot:
    """蜜罐管理器（多端口 + 动态 IPC 范围）"""

    def __init__(self, ports: list = None, alert_callback=None,
                 ipc_enabled=False, ipc_range=(49152, 65535),
                 ipc_max=10, ipc_refresh=3600):
        self.ports = ports or DEFAULT_PORTS
        self.alert_callback = alert_callback
        self._services = []
        # IPC 动态端口配置
        self.ipc_enabled = ipc_enabled
        self.ipc_range = ipc_range
        self.ipc_max = ipc_max
        self.ipc_refresh = ipc_refresh
        self._ipc_thread = None

    def _pick_ipc_ports(self) -> list:
        """从 IPC 范围中随机选取一组端口"""
        import random
        low, high = self.ipc_range
        pool = list(range(low, high + 1))
        random.shuffle(pool)
        return sorted(pool[:self.ipc_max])

    def _run_ipc_rotation(self):
        """IPC 端口轮换线程：定期更换高段蜜罐端口"""
        import random
        while True:
            time.sleep(self.ipc_refresh)
            # 停掉旧的 IPC 端口：先 stop + join，再移出列表
            old_ipc = [svc for svc in self._services
                       if svc.port >= self.ipc_range[0]]
            for svc in old_ipc:
                svc.stop()
            for svc in old_ipc:
                svc.join(timeout=5)
                if svc.is_alive():
                    logger.warning(f"Honeypot IPC port {svc.port} thread did not exit within 5s")
            self._services = [svc for svc in self._services
                              if svc.port < self.ipc_range[0]]
            # 启动新的 IPC 端口
            new_ports = self._pick_ipc_ports()
            for port in new_ports:
                svc = HoneypotService(port, alert_callback=self.alert_callback)
                svc.start()
                self._services.append(svc)
            logger.info(f"Honeypot IPC rotation: {len(old_ipc)}->{len(new_ports)} ports")

    def start(self):
        """启动蜜罐：固定端口 + 可选动态 IPC 端口"""
        for port in self.ports:
            svc = HoneypotService(port, alert_callback=self.alert_callback)
            svc.start()
            self._services.append(svc)
        # IPC 动态端口
        if self.ipc_enabled and self.ipc_max > 0:
            for port in self._pick_ipc_ports():
                svc = HoneypotService(port, alert_callback=self.alert_callback)
                svc.start()
                self._services.append(svc)
            # 启动轮换线程（daemon 自动随主线程退出）
            self._ipc_thread = threading.Thread(target=self._run_ipc_rotation, daemon=True)
            self._ipc_thread.start()
            logger.info(f"Honeypot IPC rotation enabled: {self.ipc_max} ports from {self.ipc_range}")
        # 统计真正在监听的端口数
        time.sleep(0.3)
        active = sum(1 for svc in self._services if svc._running)
        total = len(self.ports) + (self.ipc_max if self.ipc_enabled else 0)
        logger.info(f"Honeypot started: {active}/{total} ports listening")

    def stop(self):
        for svc in self._services:
            svc.stop()
        self._services.clear()
        self._ipc_thread = None
        logger.info("Honeypot stopped")

    @property
    def is_running(self) -> bool:
        return any(s.is_alive() for s in self._services)

    @property
    def running(self) -> bool:
        return self.is_running

    def get_status(self) -> dict:
        """返回蜜罐运行状态"""
        active = [svc.port for svc in self._services if svc._running]
        return {
            "total": len(self.ports) + (self.ipc_max if self.ipc_enabled else 0),
            "listening": len(active),
            "ports": sorted(active),
            "static_ports": self.ports,
            "ipc_enabled": self.ipc_enabled,
            "ipc_range": list(self.ipc_range) if self.ipc_enabled else None,
        }


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    hp = Honeypot(ports=[2222, 3333], alert_callback=lambda a: print(f"[ALERT] {a['msg']}"))
    hp.start()
    print("Honeypot running on ports 2222, 3333. Press Ctrl+C to stop.")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        hp.stop()
        print("Stopped.")
