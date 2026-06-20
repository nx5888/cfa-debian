import os, sys, json
from enum import Enum
from pathlib import Path
from datetime import datetime

sys.path.insert(0, str(Path(__file__).parent))
from _qapi_config import get_api_hosts


class RuntimeMode(Enum):
    FULL = "full"
    DEGRADED = "degraded"
    LOCAL_ONLY = "local_only"
    LOCKED = "locked"

    @property
    def emoji(self):
        return {
            "full": "🟢",
            "degraded": "🟡",
            "local_only": "🔴",
            "locked": "⚫",
        }[self.value]

    @property
    def label(self):
        return {
            "full": "FULL",
            "degraded": "DEGRADED",
            "local_only": "LOCAL_ONLY",
            "locked": "LOCKED",
        }[self.value]


RUNTIME_CACHE = Path(__file__).parent.parent / "_cache" / "runtime_mode.json"


def _probe_host(host: str, port: str, key: str, timeout: float = 3.0) -> bool:
    """探测一个 API 主机是否可达"""
    import socket
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(timeout)
        r = s.connect_ex((host, int(port)))
        s.close()
        return r == 0
    except Exception:
        return False


def _probe_zmq_heartbeat() -> bool:
    """检测 ZeroMQ 心跳是否存活"""
    hb_path = Path(__file__).parent.parent / "HEARTBEAT.md"
    if not hb_path.exists():
        return False
    try:
        mtime = hb_path.stat().st_mtime
        age = datetime.now().timestamp() - mtime
        return age < 120
    except Exception:
        return False


_HEALTH_HISTORY = Path(__file__).parent.parent / "_cache" / "health_history.json"


class RuntimeMonitor:
    """运行态检测器（被动探测 + 健康趋势感知）"""

    def __init__(self):
        self._last_mode = RuntimeMode.FULL
        self._last_check = 0.0
        self._cache_ttl = 15.0

    def _check_health_trend(self) -> bool:
        """健康趋势检测：连续 3 次 health_score < 60"""
        try:
            if not _HEALTH_HISTORY.exists():
                return False
            history = json.loads(_HEALTH_HISTORY.read_text(encoding="utf-8"))
            if len(history) < 3:
                return False
            recent = history[-3:]
            low_score = all(h.get("health_score", 100) < 60 for h in recent)
            return low_score
        except Exception:
            return False

    def detect(self, force: bool = False) -> RuntimeMode:
        now = datetime.now().timestamp()
        # 优先读缓存（手动设置的模式不自动检测）
        try:
            if RUNTIME_CACHE.exists():
                cached = json.loads(RUNTIME_CACHE.read_text(encoding="utf-8"))
                if cached.get("manual"):
                    rm = RuntimeMode(cached["mode"])
                    self._last_mode = rm
                    self._last_check = now
                    return rm
        except Exception:
            pass
        # 手动模式下不自动重新探测
        if getattr(self, '_manual_mode', False):
            return self._last_mode
        if not force and now - self._last_check < self._cache_ttl:
            return self._last_mode
        self._last_check = now

        if not _probe_zmq_heartbeat():
            self._last_mode = RuntimeMode.LOCKED
            self._save(no_api=False, no_hb=True)
            return self._last_mode

        hosts = get_api_hosts()
        reachable = 0
        local_reachable = False
        for h, p, k in hosts:
            ok = _probe_host(h, p, k)
            if ok:
                reachable += 1
                if h in ("127.0.0.1", "localhost"):
                    local_reachable = True

        total = len(hosts)
        if reachable == total:
            self._last_mode = RuntimeMode.FULL
        elif reachable > 0 and local_reachable:
            self._last_mode = RuntimeMode.DEGRADED
        elif local_reachable:
            self._last_mode = RuntimeMode.LOCAL_ONLY
        else:
            self._last_mode = RuntimeMode.LOCKED

        # 健康趋势覆盖：如果当前 FULL 但健康趋势持续走低，强制降级
        if self._last_mode == RuntimeMode.FULL and self._check_health_trend():
            self._last_mode = RuntimeMode.DEGRADED

        self._save(no_api=(reachable == 0), no_hb=False)
        return self._last_mode

    def _save(self, no_api: bool, no_hb: bool):
        try:
            RUNTIME_CACHE.parent.mkdir(parents=True, exist_ok=True)
            RUNTIME_CACHE.write_text(json.dumps({
                "mode": self._last_mode.value,
                "timestamp": datetime.now().isoformat(),
                "no_api": no_api,
                "no_hb": no_hb,
            }, ensure_ascii=False), encoding="utf-8")
        except Exception:
            pass

    @staticmethod
    def load_cache() -> dict:
        try:
            return json.loads(RUNTIME_CACHE.read_text(encoding="utf-8"))
        except Exception:
            return {"mode": "unknown", "timestamp": ""}


MONITOR = RuntimeMonitor()


def get_mode() -> RuntimeMode:
    return MONITOR.detect()

def set_mode(mode: str) -> bool:
    """手动设置运行模式"""
    try:
        rm = RuntimeMode(mode)
        import json, datetime
        RUNTIME_CACHE.parent.mkdir(parents=True, exist_ok=True)
        data = {"mode": rm.value, "timestamp": datetime.datetime.now().isoformat(), "no_api": False, "no_hb": False, "manual": True}
        RUNTIME_CACHE.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        MONITOR._last_mode = rm
        MONITOR._manual_mode = True
        return True
    except Exception:
        return False
