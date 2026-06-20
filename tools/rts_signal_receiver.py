#!/usr/bin/env python3
# encoding: utf-8
"""
RTS信号接收器 (P3 Day1)
========================
双通道接收: ZeroMQ SUB (tcp://5557) + HTTP增量轮询 (兜底)

与主权验证的衔接:
- ZMQ线程异常不阻塞主循环，指数退避重连(1s→30s封顶)
- 重连失败推 rts_reconnect_failed 事件(优先级3，受三态策略管辖)
- HTTP轮询通过 push_to_agent(priority=8) 注入，天然受令牌桶+三态策略保护
- 双通道去重: LRU(maxlen=2000)，入队前完成，不入审计日志
- 解析失败写 logs/rts_parse_errors.log，不中断接收流程
"""
from __future__ import annotations

import os
import sys
import time
import json
import threading
import logging
import traceback
from collections import OrderedDict
from typing import Optional, Callable, List, Dict, Any
from pathlib import Path

# 确保tools目录在path中
_tools_dir = os.path.dirname(os.path.abspath(__file__))
if _tools_dir not in sys.path:
    sys.path.insert(0, _tools_dir)

from signal_models import RTSSignal, signal_to_dict

logger = logging.getLogger(__name__)

# ============================================================
# 配置
# ============================================================

ZMQ_SUB_ADDRESS = "tcp://127.0.0.1:5557"
ZMQ_SUB_TOPIC = b""  # 订阅所有消息

HTTP_POLL_URL = "http://127.0.0.1:8765/api/signals"
HTTP_POLL_INTERVAL = 5.0  # 秒
HTTP_POLL_TIMEOUT = 3.0   # 秒

RECONNECT_BASE_DELAY = 1.0   # 指数退避起始秒
RECONNECT_MAX_DELAY = 30.0   # 指数退避封顶秒

DEDUP_MAXLEN = 2000
RTS_SIGNAL_PRIORITY = 8       # 高优先级，受三态策略管辖
RECONNECT_EVENT_PRIORITY = 3  # 低优先级

LOG_DIR = os.path.join(os.path.dirname(_tools_dir), "logs")
PARSE_ERROR_LOG = os.path.join(LOG_DIR, "rts_parse_errors.log")


# ============================================================
# LRU去重集合
# ============================================================

class LRUDedup:
    """LRU去重集合，O(1)查询+自动淘汰最旧条目"""

    def __init__(self, maxlen: int = DEDUP_MAXLEN):
        self._cache: OrderedDict = OrderedDict()
        self._maxlen = maxlen
        self._lock = threading.Lock()
        self.dedup_count = 0  # 去重命中计数

    def contains_or_add(self, key: str) -> bool:
        """检查key是否存在。不存在则添加并返回False；已存在返回True。"""
        with self._lock:
            if key in self._cache:
                self.dedup_count += 1
                return True
            self._cache[key] = True
            if len(self._cache) > self._maxlen:
                self._cache.popitem(last=False)
            return False

    @property
    def size(self) -> int:
        with self._lock:
            return len(self._cache)

    def get_stats(self) -> dict:
        with self._lock:
            return {
                "size": len(self._cache),
                "maxlen": self._maxlen,
                "dedup_count": self.dedup_count,
            }


# ============================================================
# 解析错误日志
# ============================================================

def _log_parse_error(raw_data: Any, error: str):
    """写解析错误到独立日志文件"""
    os.makedirs(LOG_DIR, exist_ok=True)
    try:
        with open(PARSE_ERROR_LOG, "a", encoding="utf-8") as f:
            f.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] ERROR: {error}\n")
            f.write(f"  RAW: {json.dumps(raw_data, ensure_ascii=False, default=str)[:500]}\n\n")
    except Exception:
        pass  # 日志写入失败不中断接收


# ============================================================
# RTSSignalReceiver
# ============================================================

class RTSSignalReceiver:
    """RTS信号接收器 — ZeroMQ SUB + HTTP轮询双通道
    
    Args:
        on_signal: 收到RTSSignal后的回调 (接收RTSSignal对象)
        zmq_address: ZeroMQ PUB端地址
        http_url: HTTP增量轮询URL
        http_interval: HTTP轮询间隔(秒)
        push_func: 事件推送函数 (默认push_to_agent，用于注入背压体系)
    """

    def __init__(
        self,
        on_signal: Optional[Callable[[RTSSignal], None]] = None,
        zmq_address: str = ZMQ_SUB_ADDRESS,
        http_url: str = HTTP_POLL_URL,
        http_interval: float = HTTP_POLL_INTERVAL,
        push_func: Optional[Callable] = None,
    ):
        self.on_signal = on_signal
        self.zmq_address = zmq_address
        self.http_url = http_url
        self.http_interval = http_interval

        # 延迟导入push_to_agent，避免循环依赖
        self._push_func = push_func

        # 去重
        self._dedup = LRUDedup(DEDUP_MAXLEN)

        # 线程控制
        self._running = False
        self._zmq_thread: Optional[threading.Thread] = None
        self._http_thread: Optional[threading.Thread] = None

        # 统计
        self._stats = {
            "zmq_received": 0,
            "zmq_parse_errors": 0,
            "zmq_reconnects": 0,
            "zmq_reconnect_failures": 0,
            "http_received": 0,
            "http_parse_errors": 0,
            "http_poll_count": 0,
            "http_poll_errors": 0,
            "dedup_dropped": 0,
            "signals_delivered": 0,
        }
        self._stats_lock = threading.Lock()

    def _inc_stat(self, key: str, delta: int = 1):
        with self._stats_lock:
            self._stats[key] = self._stats.get(key, 0) + delta

    def _get_push_func(self):
        if self._push_func:
            return self._push_func
        try:
            from _event_bus import push_to_agent
            return push_to_agent
        except ImportError:
            return None

    # ----------------------------------------------------------
    # 信号处理核心
    # ----------------------------------------------------------

    def _process_raw(self, raw: dict, source: str) -> Optional[RTSSignal]:
        """处理原始dict: 去重→解析→回调
        
        Args:
            raw: 原始信号dict
            source: 来源标记 "zmq" 或 "http"
        
        Returns:
            RTSSignal对象(成功) 或 None(去重/解析失败)
        """
        # 1. 去重
        signal_id = raw.get("signal_id", "")
        if not signal_id:
            _log_parse_error(raw, "missing signal_id")
            self._inc_stat(f"{source}_parse_errors")
            return None

        if self._dedup.contains_or_add(signal_id):
            self._inc_stat("dedup_dropped")
            return None  # 已存在，去重丢弃

        # 2. 解析
        try:
            sig = RTSSignal.from_rts_raw(raw)
        except (ValueError, TypeError, KeyError) as e:
            _log_parse_error(raw, f"parse error: {e}")
            self._inc_stat(f"{source}_parse_errors")
            return None

        # 3. 回调
        self._inc_stat("signals_delivered")
        if self.on_signal:
            try:
                self.on_signal(sig)
            except Exception as e:
                logger.error(f"on_signal callback error: {e}")

        return sig

    # ----------------------------------------------------------
    # ZeroMQ SUB 线程
    # ----------------------------------------------------------

    def _zmq_loop(self):
        """ZeroMQ SUB接收循环，断线指数退避重连"""
        try:
            import zmq
        except ImportError:
            logger.error("zmq not available, ZMQ channel disabled")
            return

        context = zmq.Context()
        socket = None
        reconnect_delay = RECONNECT_BASE_DELAY

        while self._running:
            # 连接
            try:
                if socket is None:
                    socket = context.socket(zmq.SUB)
                    socket.setsockopt(zmq.SUBSCRIBE, ZMQ_SUB_TOPIC)
                    socket.setsockopt(zmq.RCVTIMEO, 1000)  # 1秒超时，不阻塞
                    socket.setsockopt(zmq.LINGER, 0)
                    socket.connect(self.zmq_address)
                    self._inc_stat("zmq_reconnects")
                    logger.info(f"ZMQ SUB connected to {self.zmq_address}")
                    reconnect_delay = RECONNECT_BASE_DELAY  # 成功则重置退避
            except Exception as e:
                logger.warning(f"ZMQ connect failed: {e}")
                self._inc_stat("zmq_reconnect_failures")
                # 推重连失败事件
                self._push_reconnect_failed(str(e))
                # 指数退避
                time.sleep(min(reconnect_delay, RECONNECT_MAX_DELAY))
                reconnect_delay = min(reconnect_delay * 2, RECONNECT_MAX_DELAY)
                continue

            # 接收
            try:
                raw_bytes = socket.recv(zmq.NOBLOCK)
                raw_str = raw_bytes.decode("utf-8", errors="replace")
                raw = json.loads(raw_str)

                self._inc_stat("zmq_received")
                sig = self._process_raw(raw, "zmq")
                if sig:
                    self._inc_stat("zmq_delivered")

            except zmq.Again:
                pass  # 超时，正常
            except json.JSONDecodeError as e:
                _decode_err = raw_bytes.decode("utf-8", errors="replace")[:200] if raw_bytes else ""
                _log_parse_error(_decode_err, f"JSON decode: {e}")
                self._inc_stat("zmq_parse_errors")
            except zmq.ZMQError as e:
                logger.warning(f"ZMQ recv error: {e}, reconnecting...")
                self._inc_stat("zmq_reconnect_failures")
                self._push_reconnect_failed(str(e))
                # 关闭旧socket，准备重连
                try:
                    socket.close()
                except Exception:
                    pass
                socket = None
                time.sleep(min(reconnect_delay, RECONNECT_MAX_DELAY))
                reconnect_delay = min(reconnect_delay * 2, RECONNECT_MAX_DELAY)
            except Exception as e:
                logger.error(f"ZMQ unexpected error: {e}")
                self._push_reconnect_failed(str(e))
                time.sleep(1)

        # 清理
        if socket:
            try:
                socket.close()
            except Exception:
                pass
        try:
            context.term()
        except Exception:
            pass

    def _push_reconnect_failed(self, error_msg: str):
        """推送rts_reconnect_failed事件(优先级3，受三态策略管辖)"""
        push = self._get_push_func()
        if push:
            try:
                push(
                    "rts_reconnect_failed",
                    {"error": error_msg, "address": self.zmq_address, "timestamp": time.time()},
                    priority=RECONNECT_EVENT_PRIORITY,
                    source="rts_receiver",
                )
            except Exception:
                pass

    # ----------------------------------------------------------
    # HTTP轮询线程
    # ----------------------------------------------------------

    def _http_loop(self):
        """HTTP增量轮询循环，通过push_to_agent注入(受令牌桶+三态策略保护)
        
        注意: HTTP通道不走on_signal回调，只走push_to_agent。
        ZMQ通道走on_signal回调，不走push_to_agent。
        两条通道互不重叠，避免信号双投递。
        """
        last_signal_id = ""  # 增量轮询游标 (signal_id)
        last_since_ms = 0  # 时间游标，单位毫秒

        while self._running:
            try:
                self._inc_stat("http_poll_count")
                signals = self._http_fetch(last_signal_id, last_since_ms)

                for raw in signals:
                    self._inc_stat("http_received")
                    
                    # 去重 + 解析（不触发on_signal回调）
                    signal_id = raw.get("signal_id", "")
                    if not signal_id:
                        _log_parse_error(raw, "missing signal_id")
                        self._inc_stat("http_parse_errors")
                        continue
                    
                    if self._dedup.contains_or_add(signal_id):
                        self._inc_stat("dedup_dropped")
                        continue
                    
                    try:
                        sig = RTSSignal.from_rts_raw(raw)
                    except (ValueError, TypeError, KeyError) as e:
                        _log_parse_error(raw, f"parse error: {e}")
                        self._inc_stat("http_parse_errors")
                        continue
                    
                    self._inc_stat("http_delivered")
                    # 更新游标: signal_id 与基于 timestamp 的 since
                    try:
                        ts = float(raw.get("timestamp", 0.0))
                    except Exception:
                        ts = 0.0
                    if ts:
                        ms = int(ts * 1000)
                        if ms > last_since_ms:
                            last_since_ms = ms
                    if signal_id and signal_id > last_signal_id:
                        last_signal_id = signal_id

                    # 通过push_to_agent注入(受背压保护)，不走on_signal回调
                    push = self._get_push_func()
                    if push:
                        try:
                            push(
                                "rts_signal",
                                signal_to_dict(sig),
                                priority=RTS_SIGNAL_PRIORITY,
                                source="rts_receiver",
                            )
                        except Exception:
                            pass

            except Exception as e:
                logger.warning(f"HTTP poll error: {e}")
                self._inc_stat("http_poll_errors")

            time.sleep(self.http_interval)

    def _http_fetch(self, after_id: str = "", since_ms: int = 0) -> List[dict]:
        """HTTP GET增量信号
        
        Args:
            after_id: 如果提供，则返回 signal_id 大于该值的信号（向后兼容）
            since_ms: 如果提供，则返回该时间戳之后的增量信号，单位毫秒
        
        Returns:
            信号dict列表
        """
        try:
            import urllib.request
            import urllib.parse

            params = {}
            if since_ms and isinstance(since_ms, int) and since_ms > 0:
                params["since"] = since_ms
            elif after_id:
                params["after"] = after_id

            url = self.http_url
            if params:
                url = f"{url}?{urllib.parse.urlencode(params)}"

            req = urllib.request.Request(url, headers={"Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=HTTP_POLL_TIMEOUT) as resp:
                body = json.loads(resp.read().decode("utf-8"))
                if isinstance(body, list):
                    return body
                if isinstance(body, dict) and "signals" in body:
                    return body["signals"]
                return []
        except Exception as e:
            self._inc_stat("http_poll_errors")
            logger.debug(f"HTTP fetch failed: {e}")
            return []

    # ----------------------------------------------------------
    # 生命周期
    # ----------------------------------------------------------

    def poll_all(self):
        """Poll all available signals from HTTP source (for RTSBridge compatibility)"""
        try:
            return self._http_fetch()
        except Exception:
            return []

    def poll(self):
        """Alias for poll_all"""
        return self.poll_all()

    def start(self):
        """启动双通道接收"""
        if self._running:
            return
        self._running = True

        self._zmq_thread = threading.Thread(
            target=self._zmq_loop, name="rts-zmq", daemon=True
        )
        self._http_thread = threading.Thread(
            target=self._http_loop, name="rts-http", daemon=True
        )
        self._zmq_thread.start()
        self._http_thread.start()
        logger.info("RTSSignalReceiver started (ZMQ + HTTP)")

    def stop(self):
        """停止双通道接收"""
        self._running = False
        if self._zmq_thread:
            self._zmq_thread.join(timeout=5)
        if self._http_thread:
            self._http_thread.join(timeout=5)
        logger.info("RTSSignalReceiver stopped")

    def get_stats(self) -> dict:
        """接收器统计"""
        with self._stats_lock:
            stats = dict(self._stats)
        stats["dedup"] = self._dedup.get_stats()
        stats["running"] = self._running
        return stats


# ============================================================
# Mock Server (用于测试)
# ============================================================

class MockRTSPublisher:
    """Mock RTS信号发布器 (ZeroMQ PUB)"""

    def __init__(self, address: str = "tcp://127.0.0.1:15557"):
        """使用非标准端口避免与真实RTS冲突"""
        self.address = address
        self._socket = None
        self._context = None

    def start(self):
        import zmq
        self._context = zmq.Context()
        self._socket = self._context.socket(zmq.PUB)
        self._socket.bind(self.address)
        time.sleep(0.2)  # 等待绑定

    def publish(self, signal_dict: dict):
        if self._socket:
            msg = json.dumps(signal_dict, ensure_ascii=False).encode("utf-8")
            self._socket.send(msg)

    def stop(self):
        if self._socket:
            self._socket.close()
        if self._context:
            self._context.term()


class MockHTTPServer:
    """Mock HTTP增量轮询服务器"""

    def __init__(self, port: int = 18765):
        self.port = port
        self.signals: List[dict] = []
        self._server = None
        self._thread = None

    def add_signals(self, signals: List[dict]):
        self.signals.extend(signals)

    def start(self):
        import http.server
        import json as json_mod

        signals_ref = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                body = json_mod.dumps({"signals": signals_ref.signals})
                self.wfile.write(body.encode("utf-8"))

            def log_message(self, format, *args):
                pass  # 静默

        self._server = http.server.HTTPServer(("127.0.0.1", self.port), Handler)
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()
        time.sleep(0.2)

    def stop(self):
        if self._server:
            self._server.shutdown()


# ============================================================
# 单元测试
# ============================================================

def _run_tests():
    """RTSSignalReceiver 单元测试"""
    passed = 0
    failed = 0

    def check(name, condition, detail=""):
        nonlocal passed, failed
        if condition:
            passed += 1
            print(f"  [PASS] {name}")
        else:
            failed += 1
            print(f"  [FAIL] {name} — {detail}")

    print("=" * 60)
    print("rts_signal_receiver.py 单元测试")
    print("=" * 60)

    # ------ LRU去重 ------
    print("\n--- LRU去重 ---")
    lru = LRUDedup(maxlen=5)
    check("添加a", lru.contains_or_add("a") == False)
    check("重复a", lru.contains_or_add("a") == True)
    check("添加b-e", not any(lru.contains_or_add(x) for x in "bcde"))
    check("size=5", lru.size == 5)
    # 添加f应淘汰a
    lru.contains_or_add("f")
    check("a被淘汰", lru.contains_or_add("a") == False)
    check("dedup_count>=1", lru.dedup_count >= 1)

    # ------ _process_raw ------
    print("\n--- _process_raw 信号处理 ---")
    received = []
    receiver = RTSSignalReceiver(on_signal=lambda s: received.append(s))

    raw_ok = {
        "signal_id": "T001",
        "timestamp": 1700000000.0,
        "direction": "BUY",
        "symbol": "000001.SZ",
        "price": 15.5,
        "indicators": {"ma_cross": "golden"},
        "timeframe": "1h",
        "raw_confidence": 0.85,
    }
    sig = receiver._process_raw(raw_ok, "zmq")
    check("正常信号", sig is not None and sig.signal_id == "T001")
    check("回调触发", len(received) == 1)

    # 重复信号→去重
    sig2 = receiver._process_raw(raw_ok, "http")
    check("去重丢弃", sig2 is None)

    # 缺失signal_id
    raw_no_id = {"direction": "BUY", "symbol": "X"}
    sig3 = receiver._process_raw(raw_no_id, "zmq")
    check("缺signal_id→None", sig3 is None)

    # 非法direction
    raw_bad = {**raw_ok, "signal_id": "T002", "direction": "INVALID"}
    sig4 = receiver._process_raw(raw_bad, "zmq")
    check("非法direction→None", sig4 is None)

    # 统计
    stats = receiver.get_stats()
    check("signals_delivered=1", stats["signals_delivered"] == 1)
    check("dedup_dropped>=1", stats["dedup_dropped"] >= 1)
    check("zmq_parse_errors>=1", stats["zmq_parse_errors"] >= 1)

    # ------ ZeroMQ通道测试 ------
    print("\n--- ZeroMQ通道 (Mock PUB) ---")
    zmq_test_addr = "tcp://127.0.0.1:15557"
    zmq_received = []

    try:
        mock_pub = MockRTSPublisher(zmq_test_addr)
        mock_pub.start()

        zmq_receiver = RTSSignalReceiver(
            on_signal=lambda s: zmq_received.append(s),
            zmq_address=zmq_test_addr,
            http_interval=999,  # 禁用HTTP
        )
        zmq_receiver.start()
        time.sleep(0.5)  # 等待连接

        # 发送3条信号
        for i in range(3):
            mock_pub.publish({
                "signal_id": f"ZMQ{i:03d}",
                "timestamp": time.time(),
                "direction": "BUY",
                "symbol": f"00000{i}.SZ",
                "price": 10.0 + i,
                "indicators": {},
                "timeframe": "1h",
                "raw_confidence": 0.7 + i * 0.05,
            })
            time.sleep(0.1)

        time.sleep(1.0)  # 等待接收

        zmq_receiver.stop()
        mock_pub.stop()

        check(f"ZMQ接收>=2条 (got {len(zmq_received)})", len(zmq_received) >= 2)
        zstats = zmq_receiver.get_stats()
        check(f"ZMQ统计有记录 (recv={zstats['zmq_received']})", zstats["zmq_received"] >= 1)

    except ImportError:
        check("ZMQ不可用(跳过)", True)
    except Exception as e:
        check(f"ZMQ测试异常: {e}", False, traceback.format_exc())

    # ------ HTTP通道测试 ------
    print("\n--- HTTP通道 (Mock Server) ---")
    http_received = []
    http_port = 18765

    try:
        mock_http = MockHTTPServer(port=http_port)
        mock_http.add_signals([
            {
                "signal_id": "HTTP001",
                "timestamp": time.time(),
                "direction": "SELL",
                "symbol": "600000.SH",
                "price": 12.0,
                "indicators": {"rsi": "overbought"},
                "timeframe": "4h",
                "raw_confidence": 0.65,
            },
            {
                "signal_id": "HTTP002",
                "timestamp": time.time(),
                "direction": "BUY",
                "symbol": "000001.SZ",
                "price": 16.0,
                "indicators": {},
                "timeframe": "1h",
                "raw_confidence": 0.8,
            },
        ])
        mock_http.start()

        # 自定义push_func收集事件
        pushed_events = []
        def mock_push(etype, data=None, priority=5, source=None, **kw):
            pushed_events.append({"type": etype, "data": data, "priority": priority})
            return True

        http_receiver = RTSSignalReceiver(
            on_signal=lambda s: http_received.append(s),
            zmq_address="tcp://127.0.0.1:19999",  # 不存在的ZMQ
            http_url=f"http://127.0.0.1:{http_port}/api/signals/incremental",
            http_interval=0.5,
            push_func=mock_push,
        )
        http_receiver.start()
        time.sleep(2.0)  # 等至少2轮轮询
        http_receiver.stop()
        mock_http.stop()

        check(f"HTTP on_signal未触发 (got {len(http_received)})", len(http_received) == 0)

        # push_to_agent被调用（HTTP通道只走push，不走回调）
        rts_pushes = [e for e in pushed_events if e["type"] == "rts_signal"]
        check(f"push_to_agent调用 (n={len(rts_pushes)})", len(rts_pushes) >= 2)
        if rts_pushes:
            check("push优先级=8", rts_pushes[0]["priority"] == RTS_SIGNAL_PRIORITY)

        hstats = http_receiver.get_stats()
        check(f"HTTP统计 (poll={hstats['http_poll_count']})", hstats["http_poll_count"] >= 1)

    except Exception as e:
        check(f"HTTP测试异常: {e}", False, traceback.format_exc())

    # ------ 双通道去重 ------
    print("\n--- 双通道去重 ---")
    dedup_received = []
    dedup_receiver = RTSSignalReceiver(on_signal=lambda s: dedup_received.append(s))

    same_signal = {
        "signal_id": "DEDUP001",
        "timestamp": time.time(),
        "direction": "RESONANCE",
        "symbol": "000001.SZ",
        "price": 15.0,
        "indicators": {},
        "timeframe": "1d",
        "raw_confidence": 0.9,
    }
    # 模拟ZMQ和HTTP同时推送相同signal_id
    r1 = dedup_receiver._process_raw(same_signal, "zmq")
    r2 = dedup_receiver._process_raw(same_signal, "http")
    check("首次接收成功", r1 is not None)
    check("重复去重丢弃", r2 is None)
    check("回调只触发一次", len(dedup_received) == 1)

    # ------ 解析错误日志 ------
    print("\n--- 解析错误日志 ---")
    # 清除旧日志
    if os.path.exists(PARSE_ERROR_LOG):
        try:
            os.remove(PARSE_ERROR_LOG)
        except Exception:
            pass

    err_receiver = RTSSignalReceiver()
    # 非法信号
    err_receiver._process_raw({"signal_id": "E1", "direction": "BAD"}, "zmq")
    err_receiver._process_raw({"no_id": True}, "http")
    time.sleep(0.1)

    log_exists = os.path.exists(PARSE_ERROR_LOG)
    check("错误日志已创建", log_exists)
    if log_exists:
        with open(PARSE_ERROR_LOG, "r", encoding="utf-8") as f:
            content = f.read()
        check("日志有内容", len(content) > 0)
        check("日志含ERROR", "ERROR" in content)

    # ------ rts_reconnect_failed事件 ------
    print("\n--- rts_reconnect_failed事件 ---")
    reconnect_events = []
    def mock_push_reconnect(etype, data=None, priority=5, source=None, **kw):
        reconnect_events.append({"type": etype, "priority": priority, "data": data})
        return True

    rcv = RTSSignalReceiver(push_func=mock_push_reconnect)
    rcv._push_reconnect_failed("test error")
    check("事件已推送", len(reconnect_events) == 1)
    if reconnect_events:
        check("事件类型正确", reconnect_events[0]["type"] == "rts_reconnect_failed")
        check("优先级=3", reconnect_events[0]["priority"] == RECONNECT_EVENT_PRIORITY)

    # ------ 汇总 ------
    total = passed + failed
    print(f"\n{'=' * 60}")
    print(f"结果: {passed}/{total} PASS" + (f", {failed} FAIL" if failed else ""))
    print("=" * 60)
    return failed == 0


if __name__ == "__main__":
    sys.exit(0 if _run_tests() else 1)
