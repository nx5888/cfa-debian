# -*- coding: utf-8 -*-
# ═══════════════════════════════════════════════════════════════════════════
# 强制锁定 Python 内置 asyncio（必须在所有 import 之前执行）
# 解决 websockets.asyncio 遮蔽标准库 asyncio 的问题
# ═══════════════════════════════════════════════════════════════════════════
import sys, os

# 修复 PyInstaller 嵌入式 Python 的 stdlib 路径问题
if getattr(sys, 'frozen', False):
    base_path = os.path.dirname(sys.executable)
    internal_path = os.path.join(base_path, '_internal')
    
    # 添加 base_library.zip（stdlib 的打包形式）
    base_lib = os.path.join(internal_path, 'base_library.zip')
    if base_lib not in sys.path:
        sys.path.insert(0, base_lib)
    
    # 添加 lib-dynload（平台特定模块）
    dynload_path = os.path.join(internal_path, 'python3.12', 'lib-dynload')
    if dynload_path not in sys.path:
        sys.path.insert(0, dynload_path)
    
    # 添加 lib（标准库补充）
    lib_path = os.path.join(internal_path, 'python3.12', 'lib')
    if lib_path not in sys.path:
        sys.path.insert(0, lib_path)

import asyncio as _asyncio_real
sys.modules['asyncio'] = _asyncio_real

# 防止 routes.py 中 from data_server import ... 导致模块重复执行
# （__main__ 和 data_server 两个名字指向同一份全局变量）
if __name__ == '__main__':
    sys.modules['data_server'] = sys.modules['__main__']

"""RTS-monitor Data Server v8.24
All data from Pytdx (通达信协议) — no external API keys needed.

v8.5 changes:
  - 新增 /moneyflow 接口：获取个股资金流向（主力/散户/超大单/大单/中单/小单）
  - 通过 NeoData API 获取，按需调用（非轮询）
v8.4 changes:
  - [TDXQuant已剥离] 原 TDXQuant 补充数据源已移除
  - 新增 /tq/health, /tq/kline, /tq/snapshot, /tq/sectors, /tq/sector_stocks, /tq/stock_info
  - [TDXQuant已剥离] TDXQuant 独有功能已移除
  - 全部数据源仅使用 Pytdx（通达信协议）
v8.3 changes:
  - 新增技术指标计算模块 (indicators.py)：BOLL、MACD、RSI、KDJ、CCI、WR、OBV
  - 新增 /indicators 接口：返回完整指标序列 + 当前值 + 信号
  - /kline 和 /intraday 接口新增 indicators 字段
  - /quotes 接口新增 money_flow 主力资金数据
  - 信号分级：3星(强)/2星(中)/1星(弱)/0星(警示)
  - 快速口诀随信号返回
v8.2 changes:
  - 修复1分钟K线: cat 从 9(日K) 改为 8(真正1分钟K)
  - 修复服务器切换: switch 自动添加服务器到列表，不再报 "server not in list"
v8.1 changes:
  - 增强搜索: 支持 Pytdx get_security_list 全量搜索（不再只搜 universe）
  - 修复分钟K时间戳: api_intraday 统一处理 datetime 格式
  - /search 增加 fuzzy 参数，支持模糊搜索
"""

from typing import Dict, Optional, List, Tuple, Any
import json, sys, os, time, http.server, logging, logging.handlers, urllib.parse, urllib.request, threading, re, subprocess, selectors, sqlite3, collections, socket

# 开发模式下确保当前目录在模块搜索路径中（PyInstaller 打包后不需要）
if not getattr(sys, 'frozen', False):
    _dev_dir = os.path.dirname(os.path.abspath(__file__))
    if _dev_dir not in sys.path:
        sys.path.insert(0, _dev_dir)

from indicators import calc_all_indicators, detect_signals, calc_resonance, calc_money_flow, _DEFAULT_PARAMS, IndicatorState, calc_indicators_incremental, get_cooldown_bars, set_cooldown_bars
from _rts_frozen_store import get_frozen_store
from datetime import datetime, timedelta
from concurrent.futures import ThreadPoolExecutor, as_completed
import atexit
from contextlib import contextmanager
from routes import ROUTE_TABLE

# ── 连接池 ──
from tdx_pool import TdxConnectionPool, PooledConnection

# ── PyInstaller 打包后的第三方库路径 ─────────────────────────────────────────
# 打包后，PyInstaller 已自动处理路径，无需手动添加
if getattr(sys, 'frozen', False) and hasattr(sys, '_MEIPASS'):
    # 冻结模式下 PyInstaller 已管理好导入路径，不再重复添加
    _THIRDPARTY = None
else:
    # 开发模式下，使用项目根目录的 thirdparty_libs
    _THIRDPARTY = os.path.join(os.path.dirname(os.path.abspath(__file__)), "thirdparty_libs")

# 将第三方库添加到 sys.path（优先使用；冻结模式下 _THIRDPARTY 为 None，跳过）
if _THIRDPARTY and os.path.isdir(_THIRDPARTY):
    for _lib in os.listdir(_THIRDPARTY):
        if _lib.endswith('.dist-info') or _lib.endswith('.pth'):
            continue
        _lib_path = os.path.join(_THIRDPARTY, _lib)
        if _lib_path not in sys.path:
            sys.path.insert(0, _lib_path)

# 第三方优化版 pytdx 优先级最高（如果有）
_thirdparty_tdx = os.path.join(os.path.dirname(os.path.abspath(__file__)), "thirdparty_libs", "pytdx")
if os.path.isdir(_thirdparty_tdx):
    if _thirdparty_tdx not in sys.path:
        sys.path.insert(0, _thirdparty_tdx)

# SSL 证书验证绕过（仅限自用软件）
try:
    import ssl
    ssl._create_default_https_context = ssl._create_unverified_context
except Exception:
    pass

sys.stdout.reconfigure(encoding='utf-8')

# 拼音搜索支持
try:
    from pypinyin import lazy_pinyin, Style as _PyStyle
    _HAS_PINYIN = True
except ImportError:
    _HAS_PINYIN = False
    def lazy_pinyin(text, style=None): return []

# selectors 模块用于 WebSocket 事件循环
import selectors

# ═══════════════════════════════════════════════════════════
#  v8.25 增量计算架构 — 区分盘后研发与实盘运行
#  v8.26 新增 K 线可用性时间戳 — 规避未来函数
# ═══════════════════════════════════════════════════════════

# 增量计算状态缓存: {f"{symbol}:{period}": IndicatorState}
_INDICATOR_STATES: Dict[str, IndicatorState] = {}
_INDICATOR_STATES_LOCK = threading.Lock()  # 保护 _INDICATOR_STATES 的 check-then-set 和写操作
_STATE_FILE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "state")

def _is_bar_confirmed(bar: Dict, period: str) -> bool:
    """
    判断 K 线是否已确认（收盘/闭合）
    核心原则：K线在下一周期到来时才确认（滞后一期）
    
    period: 1m/5m/15m/30m/60m/1d/1w/1M
    返回 True 表示这根 K 线已确认，可以用于计算信号
    """
    from datetime import datetime, timedelta
    bar_date = bar.get("date", "")
    if not bar_date:
        return True  # 无时间戳，默认通过
    
    # 解析时间
    try:
        if " " in bar_date:
            bar_dt = datetime.strptime(bar_date, "%Y-%m-%d %H:%M")
        elif "_" in bar_date:
            bar_dt = datetime.strptime(bar_date.replace("_", " "), "%Y%m%d %H%M")
        else:
            bar_dt = datetime.strptime(bar_date, "%Y-%m-%d")
    except (ValueError, TypeError):
        return True  # 解析失败，默认通过
    
    now = datetime.now()
    
    if period in ("1d", "1w", "1M"):
        # 日线/周线/月线：检查是否是当天（加静默期）
        today = now.strftime("%Y-%m-%d")
        bar_day = bar_dt.strftime("%Y-%m-%d")
        if bar_day >= today:
            return False  # 盘中或未来时间，不确认
        # 已收盘的bar加静默期
        if bar_day == (now - timedelta(seconds=_BAR_CONFIRM_GRACE)).strftime("%Y-%m-%d"):
            return (now - bar_dt).total_seconds() >= _BAR_CONFIRM_GRACE
        return True
    else:
        # 分钟线：K线在下一周期到来时自动确认（加静默期）
        # 例如：10:05的K线在10:06:30时才确认（滞后一期 + 静默期）
        time_diff = (now - bar_dt).total_seconds()
        
        intervals = {
            "1m": 60, "5m": 300, "15m": 900, 
            "30m": 1800, "60m": 3600
        }
        min_interval = intervals.get(period, 60)
        
        # 时间差 >= 周期长度 + 静默期 → K线已闭合
        return time_diff >= (min_interval + _BAR_CONFIRM_GRACE)

def _is_period_boundary(bar_date: str, period: str, bars: list) -> bool:
    """判断某日期是否为周线/月线的边界日（仅在该日产生周期信号）
    
    周线: 仅周五(weekday=4)或该周最后一个交易日
    月线: 仅该月最后一个交易日
    """
    from datetime import datetime
    try:
        dt = datetime.strptime(bar_date, "%Y-%m-%d")
    except (ValueError, TypeError):
        return True  # 解析失败默认通过
    
    # 从 bars 中提取该周/月的最大日期
    same_period_dates = []
    for b in bars:
        bd = b.get("date", "")
        if not bd:
            continue
        try:
            bdt = datetime.strptime(bd, "%Y-%m-%d")
            if period == "1w" and bdt.isocalendar()[1] == dt.isocalendar()[1] and bdt.year == dt.year:
                same_period_dates.append(bdt)
            elif period == "1M" and bdt.month == dt.month and bdt.year == dt.year:
                same_period_dates.append(bdt)
        except (ValueError, TypeError):
            pass
    
    if not same_period_dates:
        return dt.weekday() >= 4  # fallback: 周四五
    
    max_date = max(same_period_dates)
    return dt == max_date


def filter_confirmed_bars(bars: List[Dict], period: str) -> List[Dict]:
    """
    过滤出已确认的 K 线
    只返回可以安全用于信号计算的 K 线
    """
    confirmed = [b for b in bars if _is_bar_confirmed(b, period)]
    if confirmed and len(confirmed) < len(bars):
        log_data.debug("filter_confirmed_bars: %d/%d bars confirmed for period=%s", 
                      len(confirmed), len(bars), period)
    return confirmed

def _get_state_path(symbol: str, period: str) -> str:
    """获取状态文件路径"""
    os.makedirs(_STATE_FILE_DIR, exist_ok=True)
    return os.path.join(_STATE_FILE_DIR, f"{symbol.replace('.', '_')}_{period}.json")

def _load_state(symbol: str, period: str) -> Optional[IndicatorState]:
    """从文件加载状态"""
    path = _get_state_path(symbol, period)
    try:
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            return IndicatorState.from_dict(data)
    except Exception as e:
        log_data.warning(f"加载状态失败 {symbol}:{period}: {e}")
    return None

def _save_state(state: IndicatorState) -> bool:
    """保存状态到文件"""
    path = _get_state_path(state.symbol, state.period)
    try:
        os.makedirs(_STATE_FILE_DIR, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(state.to_dict(), f, ensure_ascii=False, indent=2)
        return True
    except Exception as e:
        log_data.warning(f"保存状态失败 {state.symbol}:{state.period}: {e}")
        return False

def _get_state_key(symbol: str, period: str) -> str:
    """获取状态缓存的key"""
    return f"{symbol}:{period}"

def _get_indicator_state(symbol: str, period: str) -> IndicatorState:
    """获取或创建指标状态（线程安全）
    
    读路径依赖 CPython GIL 保证 dict.get 的原子性，
    check-then-set 复合操作用 _INDICATOR_STATES_LOCK 保护。
    """
    key = _get_state_key(symbol, period)
    # 读路径：无锁（CPython GIL 保证 dict.get 原子安全）
    state = _INDICATOR_STATES.get(key)
    if state is not None:
        return state
    # check-then-set：加锁保护并发写入同一 key
    with _INDICATOR_STATES_LOCK:
        if key not in _INDICATOR_STATES:
            state = _load_state(symbol, period)
            if state is None:
                state = IndicatorState(symbol=symbol, period=period)
            _INDICATOR_STATES[key] = state
        return _INDICATOR_STATES[key]


def _set_indicator_state(symbol: str, period: str, state: IndicatorState) -> None:
    """原子更新状态缓存 — 所有外部写入统一通过此函数"""
    key = _get_state_key(symbol, period)
    with _INDICATOR_STATES_LOCK:
        _INDICATOR_STATES[key] = state


# 状态保存线程池 — 复用线程，避免高频创建 daemon thread
_INDICATOR_SAVE_EXECUTOR = ThreadPoolExecutor(
    max_workers=2, thread_name_prefix="state-save"
)
atexit.register(_INDICATOR_SAVE_EXECUTOR.shutdown, wait=False)

# ═══════════════════════════════════════════════════════════
#  v8.24 全局调试日志系统 — 环形缓冲区 + SSE 实时推送 + 文件持久化
# ═══════════════════════════════════════════════════════════

class DebugLogBuffer(logging.Handler):
    """线程安全的环形日志缓冲区，所有模块的日志都汇入此处"""
    MAX_ENTRIES = 5000  # 保留最近5000条日志
    
    def __init__(self):
        super().__init__()
        self._lock = threading.Lock()
        self._entries = []  # [(timestamp, level, module, message), ...]
        self._subscribers = []  # SSE 监听器队列: [queue.Queue, ...]
        self._log_file = os.path.join(os.path.dirname(os.path.abspath(__file__)), "debug.log")
    
    def emit(self, record):
        try:
            msg = self.format(record)
            ts = datetime.now().strftime("%H:%M:%S")
            lvl = record.levelname
            mod = record.name or ""
            entry = {"t": ts, "l": lvl, "m": mod, "msg": record.getMessage()}
            with self._lock:
                self._entries.append(entry)
                if len(self._entries) > self.MAX_ENTRIES:
                    self._entries.pop(0)
                # 通知 SSE 订阅者
                for q in self._subscribers[:]:
                    try:
                        q.put_nowait(entry)
                    except queue.Full:
                        # 队列已满，跳过（避免阻塞）
                        pass
                    except Exception as e:
                        log_debug.warning("[LogBuffer] SSE 推送失败: %s", e)
        except Exception as e:
            log_debug.error("[LogBuffer] emit 失败: %s", e, exc_info=True)
    
    def get_entries(self, since_idx=0, level_filter=None, search=""):
        """获取缓冲区中的日志条目（支持过滤和搜索）"""
        with self._lock:
            entries = list(self._entries[since_idx:])
        if level_filter:
            lf = level_filter.upper()
            entries = [e for e in entries if e["l"] == lf]
        if search:
            sk = search.lower()
            entries = [e for e in entries if sk in e["msg"].lower() or sk in e["m"].lower()]
        return entries, len(self._entries)
    
    def subscribe(self):
        """返回一个队列用于 SSE 推送（新订阅者从最新位置开始）"""
        import queue
        q = queue.Queue(maxsize=2000)
        with self._lock:
            # 先发送最近的几条给新订阅者
            for e in self._entries[-20:]:
                try:
                    q.put_nowait(e)
                except queue.Full:
                    # 队列已满，停止发送历史
                    break
            self._subscribers.append(q)
        return q
    
    def unsubscribe(self, q):
        with self._lock:
            if q in self._subscribers:
                self._subscribers.remove(q)

# 全局日志缓冲区实例
_log_buffer = DebugLogBuffer()

# 配置根 logger — DEBUG 级别，输出到 stdout + 缓冲区 + 文件
_root_logger = logging.getLogger("")
_root_logger.setLevel(logging.DEBUG)

# 1. stdout handler (INFO 级别，控制台不刷屏)
_stdout_h = logging.StreamHandler(sys.stdout)
_stdout_h.setLevel(logging.INFO)
_stdout_h.setFormatter(logging.Formatter("%(asctime)s [%(levelname)-5s] %(name)s: %(message)s", datefmt="%H:%M:%S"))
_root_logger.addHandler(_stdout_h)

# 2. 缓冲区 handler (DEBUG 级别，捕获全部细节)
_buf_h = _log_buffer
_buf_h.setLevel(logging.DEBUG)
_buf_h.setFormatter(logging.Formatter("%(asctime)s|%(levelname)s|%(name)s|%(message)s", datefmt="%H:%M:%S"))
_root_logger.addHandler(_buf_h)

# 3. 文件 handler (DEBUG 级别，持久化到 debug.log)
try:
    _log_dir = os.path.dirname(os.path.abspath(__file__))
    _log_path = os.path.join(_log_dir, "debug.log")
    _file_h = logging.handlers.RotatingFileHandler(
        _log_path, maxBytes=2*1024*1024, backupCount=3, encoding='utf-8'
    )
    _file_h.setLevel(logging.DEBUG)
    _fmt = "%(asctime)s [%(levelname)s] %(name)s: %(message)s"
    _datefmt = "%Y-%m-%d %H:%M:%S"
    _file_h.setFormatter(logging.Formatter(_fmt, datefmt=_datefmt))
    _root_logger.addHandler(_file_h)
except Exception:
    pass  # 文件打开失败不影响主流程

log = logging.getLogger(__name__)
log.info("Debug log system initialized: buffer(%d) + stdout + file", _log_buffer.MAX_ENTRIES)

# ── 功能子 logger（模块级开关可独立控制）──────────────────────
log_http    = logging.getLogger("rts.http")        # HTTP 请求/响应
log_tdx     = logging.getLogger("rts.tdx")         # Pytdx 连接/心跳/切换
log_data    = logging.getLogger("rts.data")         # 行情/K线/指标数据
log_signal  = logging.getLogger("rts.signal")       # 信号/筛选/共振
log_screen  = logging.getLogger("rts.screen")       # 选股
log_ip      = logging.getLogger("rts.ip")           # IP 定位
log_ws      = logging.getLogger("rts.ws")          # WebSocket 实时推送

PORT = 8765

# ── 数据源配置 ──────────────────────────────────────────────────
# TDXQuant 已剥离，仅保留 Pytdx
DATA_SOURCE = "pytdx"

# ── Pytdx 服务器管理 ──────────────────────────────────────────────
TDX_SERVERS = [("60.191.117.167", 7709)]
_TDX_META = {}  # {(host, port): {"name": str, "builtin": bool}}  — 保留 name/builtin 元数据
_tdx = None
_tdx_lock = threading.Lock()
_tdx_idx = 0  # 当前使用哪个服务器
_pytdx_healthy = False  # 心跳缓存：由 _datasource_health_thread 定期更新
_fuquan_active = True   # 前复权生效标志：由 _apply_qianfuquan 成功/失败动态更新

# ── 连接池（v9.6+）─────────────────────────────────────────────────
_tdx_pool = None              # TdxConnectionPool 实例，启动时初始化
_tdx_pool_conn = None         # 当前用作全局 _tdx 的池连接（用于归还跟踪）
_tdx_conn_local = threading.local()  # 线程局部存储：current_api, current_pool_conn


from contextlib import contextmanager

@contextmanager
def tdx_connection():
    """
    上下文管理器：HTTP 请求入口包裹，提供连接生命周期管理。

    - 从池获取一个连接，存入线程局部存储
    - 请求内所有 `_get_tdx()` 调用自动使用该连接
    - 请求结束后自动归还（或僵尸检测后丢弃）
    - 连接池不可用时静默降级（`_get_tdx()` 走原有逻辑）

    用法:
        def do_GET(self):
            with tdx_connection():
                ...  # 内部 _get_tdx() 自动使用池连接
    """
    conn = None
    if _tdx_pool is not None and _tdx_pool.healthy:
        conn = _tdx_pool.acquire(timeout=5.0)
        if conn is not None:
            _tdx_conn_local.current_pool_conn = conn
            _tdx_conn_local.current_api = conn.api
    try:
        yield
    finally:
        if conn is not None:
            _tdx_conn_local.current_pool_conn = None
            _tdx_conn_local.current_api = None
            # 归还前做僵尸检测（在 release 内部）
            _tdx_pool.release(conn)

# 服务器列表持久化文件
SERVER_FILE = os.path.join(os.path.dirname(__file__), "tdx_servers.json")

def _build_known_set():
    """从 _KNOWN_STOCK_IPS 构建 name 查找字典 {(ip, port): name}"""
    names = {}
    for item in _KNOWN_STOCK_IPS:
        key = (item["ip"], item["port"])
        names[key] = item.get("name", "")
    return names

def _is_valid_host(host):
    """基本 IP/域名格式校验"""
    if not host or len(host) > 64:
        return False
    # IPv4
    import re
    if re.match(r'^\d{1,3}(\.\d{1,3}){3}$', host):
        parts = host.split('.')
        return all(0 <= int(p) <= 255 for p in parts)
    # 域名
    if re.match(r'^[a-zA-Z0-9]([a-zA-Z0-9\-]*[a-zA-Z0-9])?(\.[a-zA-Z0-9]([a-zA-Z0-9\-]*[a-zA-Z0-9])?)+$', host):
        return True
    return False

def _load_servers():
    """从 JSON 文件加载服务器列表，合并内置 IP，保留 name/builtin 元数据，恢复数据源设置"""
    global TDX_SERVERS, _tdx_idx, _TDX_META, DATA_SOURCE
    _TDX_META = {}
    if os.path.exists(SERVER_FILE):
        try:
            with open(SERVER_FILE, 'r', encoding='utf-8') as f:
                data = json.load(f)
                saved_servers = data.get('servers', [])
                if saved_servers:
                    TDX_SERVERS = [(s['host'], s['port']) for s in saved_servers]
                    # 保留元数据（name + builtin）
                    for s in saved_servers:
                        key = (s['host'], s['port'])
                        _TDX_META[key] = {
                            'name': s.get('name', ''),
                            'builtin': s.get('builtin', False)
                        }
                    _tdx_idx = data.get('current_index', 0)
                    log_tdx.info("Loaded %d servers from %s, current_idx=%d",
                             len(TDX_SERVERS), SERVER_FILE, _tdx_idx)
                # 恢复数据源设置
                saved_ds = data.get('data_source', '')
                if saved_ds == 'pytdx':
                    DATA_SOURCE = saved_ds
                    log_tdx.info("Restored data_source from config: %s", DATA_SOURCE)
        except Exception as e:
            log_tdx.warning("Failed to load servers: %s", e)

    # 关键：补充内置 IP，确保不丢失；同步更新元数据
    existing = set(TDX_SERVERS)
    builtin_names = _build_known_set()
    added = 0
    for item in _KNOWN_STOCK_IPS:
        key = (item["ip"], item["port"])
        if key not in existing:
            TDX_SERVERS.append(key)
            existing.add(key)
            added += 1
        # 无论是否已存在，均用 _KNOWN_STOCK_IPS 的 name 更新元数据
        name = builtin_names.get(key, "")
        if name:
            _TDX_META[key] = {'name': name, 'builtin': True}
        elif key not in _TDX_META:
            _TDX_META[key] = {'name': '', 'builtin': False}

    if added > 0:
        log_tdx.info("Merged %d builtin IPs into server list (total: %d)", added, len(TDX_SERVERS))
        _save_servers()  # 持久化合并后的完整列表

    # 修复越界
    if TDX_SERVERS and _tdx_idx >= len(TDX_SERVERS):
        log_tdx.warning("current_index %d >= servers %d, resetting to 0", _tdx_idx, len(TDX_SERVERS))
        _tdx_idx = 0
        _save_servers()

def _save_servers():
    """保存服务器列表、当前索引和数据源设置到 JSON 文件（含名称和来源标记）"""
    try:
        server_list = _server_list_json()
        data = {
            'servers': server_list,
            'current_index': _tdx_idx,
            'data_source': DATA_SOURCE,
            'saved_at': datetime.now().isoformat()
        }
        with open(SERVER_FILE, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception as e:
        log_tdx.warning("Failed to save servers: %s", e)

def _server_list_json():
    """生成服务器列表 JSON（含 name + builtin 标记）
    优先使用 _TDX_META 中的持久化元数据，fallback 到 _KNOWN_STOCK_IPS
    """
    builtin_names = _build_known_set()
    result = []
    for h, p in TDX_SERVERS:
        meta = _TDX_META.get((h, p))
        if meta:
            name = meta.get('name', '')
            builtin = meta.get('builtin', False)
        else:
            name = builtin_names.get((h, p), "")
            builtin = bool(name)
            # 回写元数据，确保下次能命中
            _TDX_META[(h, p)] = {'name': name, 'builtin': builtin}
        result.append({
            'host': h, 'port': p,
            'name': name,
            'builtin': builtin,
        })
    return result

def _get_tdx(force_refresh=False):
    """获取或重连 Pytdx 连接，自动尝试下一个服务器
    
    优先顺序（v9.6+）:
      0. 线程局部连接（tdx_connection() 上下文内的池连接）→ 返回
      1. 全局 _tdx 存活 → 返回（最快路径）
      2. 连接池可用 → pool.acquire() → 设置 _tdx → 返回
      3. 原有并发探测/顺序重试
    
    force_refresh: 强制重新连接（忽略当前连接状态）
    """
    global _tdx, _tdx_idx, _pytdx_healthy
    
    # ═══════════════════════════════════════════════════════════
    # 路径0：线程局部连接（HTTP 请求上下文内的池连接）
    # ═══════════════════════════════════════════════════════════
    local_api = getattr(_tdx_conn_local, 'current_api', None)
    if local_api is not None and not force_refresh:
        return local_api
    
    # ═══════════════════════════════════════════════════════════
    # 路径1：快速路径 — 直接返回现有全局连接
    # ═══════════════════════════════════════════════════════════
    with _tdx_lock:
        if _tdx is not None and not force_refresh:
            return _tdx
    
    # ═══════════════════════════════════════════════════════════
    # 路径2：从连接池获取（替换全局 _tdx）
    # ═══════════════════════════════════════════════════════════
    if _tdx_pool is not None and _tdx_pool.healthy:
        conn = _tdx_pool.acquire(timeout=5.0)
        if conn is not None:
            global _tdx_pool_conn
            with _tdx_lock:
                # 另一个线程可能已经设置了 _tdx
                if _tdx is not None and not force_refresh:
                    _tdx_pool.release(conn)
                    return _tdx
                # 归还旧的池连接（如果有）
                if _tdx_pool_conn is not None:
                    _tdx_pool_conn.mark_dead()
                    _tdx_pool.release(_tdx_pool_conn)
                    _tdx_pool_conn = None
                # 记录新的池连接
                _tdx_pool_conn = conn
                _tdx = conn.api
            _pytdx_healthy = True
            log_tdx.info("✓ Pool acquire OK (global): %s:%d (latency=%.0fms)",
                         conn.host, conn.port, conn.latency_ms)
            return _tdx
    
    # ═══════════════════════════════════════════════════════════
    # 路径3：保底重连（连接池不可用或获取失败时）
    # ═══════════════════════════════════════════════════════════
    log_tdx.info("Path 3: Pool fallback - triggering probe...")
    if _tdx_pool is not None:
        try:
            _tdx_pool.probe()
            if _tdx_pool.healthy:
                conn = _tdx_pool.acquire(timeout=5.0)
                if conn is not None:
                    with _tdx_lock:
                        if _tdx is not None and not force_refresh:
                            _tdx_pool.release(conn)
                            return _tdx
                        if _tdx_pool_conn is not None:
                            _tdx_pool_conn.mark_dead()
                            _tdx_pool.release(_tdx_pool_conn)
                        _tdx_pool_conn = conn
                        _tdx = conn.api
                    _pytdx_healthy = True
                    log_tdx.info("Pool fallback OK: %s:%d (latency=%.0fms)",
                                 conn.host, conn.port, conn.latency_ms)
                    return _tdx
        except Exception as e:
            log_tdx.warning("Pool fallback failed: %s", e)

    log_tdx.error("All connection paths failed")
    return None


def _reset_tdx():
    global _tdx, _pytdx_healthy, _fuquan_active, _tdx_pool_conn
    
    # 清除线程局部连接（标记DEAD，tdx_connection() 的 finally 块自动 discard）
    local_conn = getattr(_tdx_conn_local, 'current_pool_conn', None)
    if local_conn is not None:
        local_conn.mark_dead()
        _tdx_conn_local.current_pool_conn = None
        _tdx_conn_local.current_api = None
    
    # 归还/丢弃全局池连接
    if _tdx_pool_conn is not None:
        _tdx_pool_conn.mark_dead()
        _tdx_pool.release(_tdx_pool_conn)
        _tdx_pool_conn = None
    
    with _tdx_lock:
        if _tdx:
            try:
                _tdx.disconnect()
            except Exception as e:
                log_tdx.warning("[断开连接] 异常: %s", e)
            _tdx = None
    _pytdx_healthy = False
    _fuquan_active = False

# ── 数据源健康检查（后台线程）───────────────────────────────────────
_ds_health_started = False



def _datasource_health_thread():
    """后台线程：定期检查 Pytdx 数据源健康状态"""
    global _pytdx_healthy, _fuquan_active
    # 首次等15秒给初始化留时间
    time.sleep(15)
    consecutive_failures = 0       # 连续失败计数
    while True:
        time.sleep(10)
        try:
            # ── 优先使用连接池健康检查 ──
            if _tdx_pool is not None:
                _tdx_pool.health_check()
                pool_healthy = _tdx_pool.healthy
                _pytdx_healthy = pool_healthy

                consecutive_failures = 0 if pool_healthy else (consecutive_failures + 1)

                # 连续失败 → 复权状态降级
                if consecutive_failures >= 1:
                    _fuquan_active = False
                else:
                    _fuquan_active = True  # 恢复

                # 如果池中有效连接不足，pool.health_check() 内部已触发补充探测
            else:
                # ── 池未初始化，沿用旧逻辑（安全 fallback）──
                healthy = False
                with _tdx_lock:
                    tdx_obj = _tdx
                    if tdx_obj is not None:
                        try:
                            count = tdx_obj.get_security_count(0)
                            healthy = count is not None and 1000 <= count <= 50000
                            if healthy:
                                _pytdx_healthy = True
                            else:
                                log_tdx.warning("[Health] Pytdx heartbeat: suspicious count=%s, marking unhealthy", count)
                                _pytdx_healthy = False
                        except Exception as e:
                            log_tdx.warning("[Health] Pytdx heartbeat failed: %s, marking unhealthy", e, exc_info=True)
                            _pytdx_healthy = False
                    else:
                        _pytdx_healthy = False

                consecutive_failures = 0 if healthy else (consecutive_failures + 1)
                _fuquan_active = consecutive_failures < 1

        except Exception as e:
            log_tdx.debug("[Health] Check error: %s", e)

def _start_datasource_health_check():
    """启动数据源健康检查后台线程（幂等，仅启动一次）"""
    global _ds_health_started
    if _ds_health_started:
        return
    _ds_health_started = True
    t = threading.Thread(target=_datasource_health_thread, daemon=True, name="ds-health")
    t.start()
    log_tdx.info("[Health] Datasource health check started (interval=30s)")

def _adjust_idx_after_remove(removed_idx):
    """删除服务器后调整 _tdx_idx，防止越界"""
    global _tdx_idx
    if _tdx_idx >= len(TDX_SERVERS):
        _tdx_idx = 0
    elif removed_idx < _tdx_idx:
        _tdx_idx -= 1

def _switch_to_server(idx, force=False):
    """切换到指定服务器，返回 (success, error_msg)
    
    force: 强制切换（即使当前连接正常，也会尝试连接新服务器）
    """
    global _tdx, _tdx_idx
    if idx < 0 or idx >= len(TDX_SERVERS):
        return False, f"无效索引: {idx}"
    h, p = TDX_SERVERS[idx]
    
    # 短暂加锁：检查当前连接
    with _tdx_lock:
        if _tdx is not None and not force:
            try:
                count = _tdx.get_security_count(0)
                if count is not None and 1000 <= count <= 50000:
                    log_tdx.info("Current TDX server %s:%d is healthy (count=%d), skip switch", h, p, count)
                    return True, "当前连接正常"
            except Exception as e:
                log_tdx.warning("当前连接异常: %s，继续切换", e)
        
        # 断开当前连接
        if _tdx:
            try:
                _tdx.disconnect()
            except Exception as e:
                log_tdx.warning("[切换服务器] 断开连接异常: %s", e)
            _tdx = None
    
    # 连接到新服务器（不加锁，避免长时间持锁）
    from pytdx.hq import TdxHq_API
    try:
        api = TdxHq_API(heartbeat=True, auto_retry=True)
        log_tdx.info("正在连接 %s:%d ...", h, p)
        conn_result = api.connect(h, p)
        # connect() 失败时可能返回 False 而不抛异常
        if not conn_result:
            error_msg = f"连接返回失败"
            log_tdx.warning("Connect to %s:%d returned False", h, p)
            # 即使失败也设置索引（允许用户重试）
            with _tdx_lock:
                _tdx_idx = idx
            return False, error_msg
        
        # 验证新连接返回的数据是否合理
        count = api.get_security_count(0)
        if count is None or count < 1000 or count > 50000:
            error_msg = f"服务器返回异常数据: count={count}"
            log_tdx.warning("Switched to %s:%d but got suspicious count %s, force=%s", h, p, count, force)
            # 如果是强制模式（如 auto-failover），仍然使用该服务器但**不持久化**
            # 这样重启后不会回到一个无数据的 IP
            if force:
                log_tdx.info("Force mode: using server despite suspicious count, will NOT persist")
                with _tdx_lock:
                    _tdx = api
                    _tdx_idx = idx
                # 故意不调 _save_servers()，防止持久化连接失败的 IP
                return True, f"已切换（数据异常，未持久化），count={count}"
            else:
                try:
                    api.disconnect()
                except Exception as e:
                    log_tdx.warning("[切换失败] 断开异常连接: %s", e)
                # 设置索引以便用户重试（不持久化）
                with _tdx_lock:
                    _tdx_idx = idx
                return False, error_msg
        
        # 连接成功且数据合理 → 持久化当前服务器索引
        with _tdx_lock:
            _tdx = api
            _tdx_idx = idx
        _save_servers()
        log_tdx.info("Switched to TDX server: %s:%d (count=%d)", h, p, count)
        return True, f"切换成功，证券数量={count}"
    except Exception as e:
        error_msg = f"连接失败: {e}"
        log_tdx.error("Switch to %s:%d failed: %s", h, p, e)
        with _tdx_lock:
            _tdx = None
            _tdx_idx = idx  # 设置索引以便用户重试
        return False, error_msg

# ── symbol 格式 ──────────────────────────────────────────────────
def _parse_symbol(internal):
    """内部 sh600519 → (market, code)"""
    s = internal.lower()
    if s.startswith("sz") or s[2:].startswith(("00", "30", "002", "003", "300")):
        return 0, s[2:]  # 深交所
    if s.startswith("sh") or s[2:].startswith(("60", "68", "600", "601", "688")):
        return 1, s[2:]  # 上交所
    if s.startswith("bj") or s[2:].startswith(("8", "43", "83", "87")):
        return 47, s[2:]  # 北交所
    code = s[2:] if len(s) > 2 else s
    if code.startswith(("00", "30", "002", "003", "300")): return 0, code
    if code.startswith(("60", "68", "600", "601", "688")): return 1, code
    if code.startswith(("8", "43", "83", "87", "88")): return 47, code
    return 0, code

def _market_code_to_symbol(market: int, code: str) -> str:
    """(market, code) → 内部 symbol
    注意: 北交所(8/43/83/87/88开头)在 pytdx 中归入深交所 market=0，
    需按代码前缀判断而非仅按市场编号。
    """
    if code.startswith(("8", "43", "83", "87", "88")):
        return "bj" + code
    if market == 1:   return "sh" + code
    elif market == 0: return "sz" + code
    else: return code

# ── 动态扫描列表（由前端 watchlist 设定，可热更新）─────────────
_SCAN_LIST = []          # 格式: [{"symbol": "sh600519", "name": "贵州茅台"}, ...]
_SCAN_LIST_LOCK = threading.Lock()
_SCAN_LIST_FILE = os.path.join(os.path.dirname(__file__), "_scan_list.json")
_DEFAULT_SCAN_LIST = [
    {"symbol": "sz002415", "name": "海康威视"},
    {"symbol": "sh600519", "name": "贵州茅台"},
]

def _load_scan_list_from_disk() -> list[dict]:
    """从磁盘加载持久化的扫描列表"""
    try:
        if os.path.exists(_SCAN_LIST_FILE):
            with open(_SCAN_LIST_FILE, 'r', encoding='utf-8') as f:
                data = json.load(f)
            if isinstance(data, list) and len(data) > 0:
                log_data.info("Loaded scan list from disk: %d stocks", len(data))
                return data
    except Exception as e:
        log_data.warning("Failed to load scan list from disk: %s", e)
    return []

def _save_scan_list_to_disk(symbols_with_names: list[dict]) -> None:
    """持久化扫描列表到磁盘"""
    try:
        with open(_SCAN_LIST_FILE, 'w', encoding='utf-8') as f:
            json.dump(symbols_with_names, f, ensure_ascii=False, indent=2)
    except Exception as e:
        log_data.warning("Failed to save scan list to disk: %s", e)

def set_scan_list(symbols_with_names: list[dict]) -> None:
    """替换扫描列表（线程安全），由前端 /watchlist POST 调用"""
    global _SCAN_LIST
    with _SCAN_LIST_LOCK:
        _SCAN_LIST = list(symbols_with_names)
    # 同时更新 name 缓存
    new_map = {item["symbol"]: item["name"] for item in symbols_with_names if item.get("name")}
    _name_map.update(new_map)
    _SEARCH_NAME_MAP.update(new_map)
    # 持久化到磁盘（重启后恢复）
    _save_scan_list_to_disk(symbols_with_names)
    log_data.info("Scan list updated: %d stocks", len(symbols_with_names))

def get_scan_list() -> list[dict]:
    """获取当前扫描列表的快照（线程安全）"""
    with _SCAN_LIST_LOCK:
        return list(_SCAN_LIST)

# 快速 name 查询索引（on-demand 填充）
_name_map: dict[str, str] = {}
# 全市场名称缓存（由搜索缓存动态更新）
_SEARCH_NAME_MAP: dict[str, str] = {}

def _batch_fill_names(missing_symbols):
    """对缓存未命中的股票，按市场批量遍历 get_security_list 填充名称缓存
    
    遍历每个所需股票所在市场的全部页面，一次调用解决所有缺失名称，
    比逐个 _get_stock_name 遍历第一页快得多。
    """
    if not missing_symbols:
        return
    # 按市场分组
    market_codes = {}  # market -> set of codes
    for sym in missing_symbols:
        try:
            m, c = _parse_symbol(sym)
            market_codes.setdefault(m, set()).add(c)
        except Exception as e:
            log_debug.warning("[批量获取名称] 解析股票代码失败 %s: %s", sym, e)
    if not market_codes:
        return
    api = _get_tdx()
    if api is None:
        return
    for market, codes in market_codes.items():
        page = 0
        found_codes = set()
        while page <= 200:
            try:
                with _tdx_lock:
                    rows = api.get_security_list(market, page * 100)
            except Exception as e:
                log_data.debug("_batch_fill_names market=%d page=%d failed: %s", market, page, e)
                break
            if not rows:
                break
            for r in rows:
                code = str(r.get("code", "")).strip()
                name = str(r.get("name", "")).strip()
                if code in codes and name and name not in ("", "N/A", "停牌"):
                    sym = _market_code_to_symbol(market, code)
                    if sym:
                        _SEARCH_NAME_MAP[sym] = name
                    found_codes.add(code)
            # 如果这个市场的所有目标都找到了，提前退出
            if found_codes >= codes:
                break
            if len(rows) < 100:
                break
            page += 1
    log_data.info("_batch_fill_names: filled %d/%d missing names", 
                  sum(1 for s in missing_symbols if s in _SEARCH_NAME_MAP), len(missing_symbols))

def _get_stock_name(symbol):
    """查询股票中文名：名称缓存 → 实时pytdx查询 → fallback代码"""
    # 1. 先查名称缓存
    if symbol in _name_map:
        return _name_map[symbol]
    # 2. 再查全市场缓存
    if symbol in _SEARCH_NAME_MAP:
        return _SEARCH_NAME_MAP[symbol]
    # 3. 缓存未命中，尝试通过 pytdx 实时获取该股票名称
    try:
        m, c = _parse_symbol(symbol)
        api = _get_tdx()
        if api is not None:
            with _tdx_lock:
                rows = api.get_security_list(m, 0)  # 尝试从列表第一页找到该股票
            if rows:
                for r in rows:
                    if str(r.get("code", "")).strip() == c:
                        name = str(r.get("name", "")).strip()
                        if name and name not in ("", "N/A", "停牌"):
                            _SEARCH_NAME_MAP[symbol] = name  # 写入缓存
                            return name
    except Exception as _e:
        log_data.debug("_get_stock_name realtime fallback failed for %s: %s", symbol, _e)
    # 4. 返回代码作为 fallback
    return symbol.upper()


def _enrich_signals_with_name(signals, symbol):
    """为每个信号注入 stock name 字段 + signal_type 标签"""
    if not signals or not symbol:
        return signals
    name = _get_stock_name(symbol)
    from datetime import date
    today_str = date.today().isoformat()
    for s in signals:
        if isinstance(s, dict):
            if not s.get("name"):
                s["name"] = name
            # signal_type 标签: 当前交易日的信号标记为live, 历史为frozen
            sig_date = s.get("date", "")
            s["signal_type"] = "live" if sig_date == today_str else "frozen"
            # 兼容旧字段
            s["live_status"] = "实时" if sig_date == today_str else "回测"
    return signals


# ── Pytdx API ────────────────────────────────────────────────────
_TDX_CAT = {"1m": 8, "5m": 0, "15m": 1, "30m": 2, "60m": 3, "1d": 4, "1w": 5, "1M": 6}
_DAILY_CAT = {"1d": 4, "1w": 5, "1M": 6, "1m": 8, "5m": 0, "15m": 1, "30m": 2, "60m": 3}

def api_quotes(symbols):
    """实时行情 — 仅 Pytdx（TDXQuant 已剥离）"""
    if not symbols: return []
    # 预先批量填充缺失的名称（避免循环内逐个慢查）
    _missing_names = [s for s in symbols if s not in _name_map and s not in _SEARCH_NAME_MAP]
    if _missing_names:
        _batch_fill_names(_missing_names)
    api = _get_tdx()
    if api is None: return []
    tdx_params = []
    for sym in symbols:
        m, c = _parse_symbol(sym)
        tdx_params.append((m, c))
    try:
        with _tdx_lock:
            rows = api.get_security_quotes(tdx_params)
        if not rows: return []
        # 预先批量填充缺失的名称
        _missing = [s for s in symbols if s not in _name_map and s not in _SEARCH_NAME_MAP]
        if _missing:
            _batch_fill_names(_missing)
        results = []
        now_ms = int(datetime.now().timestamp() * 1000)
        for r in rows:
            code = r.get("code", "")
            market = r.get("market", 0)
            internal = ("sh" if market == 1 else "sz") + code if code else ""
            price = float(r.get("price", 0) or 0)
            last_close = float(r.get("last_close", 0) or 0)
            change = price - last_close if last_close > 0 else 0.0
            change_pct = (change / last_close * 100) if last_close > 0 else 0.0
            open_ = float(r.get("open", 0) or 0)
            high = float(r.get("high", 0) or 0)
            low = float(r.get("low", 0) or 0)
            vol = float(r.get("vol", 0) or 0)
            amount = float(r.get("amount", 0) or 0)
            amplitude = abs(high - low) / price * 100 if price > 0 else 0.0
            turnover = vol / 1e8 if price > 0 else 0.0
            found = _SEARCH_NAME_MAP.get(internal or code, _name_map.get(internal or code, (internal or code).upper()))
            mf = calc_money_flow(r)
            results.append({
                "symbol": internal or code,
                "name": found,
                "price": price,
                "last_close": last_close,
                "open": open_,
                "high": high,
                "low": low,
                "close": price,
                "volume": vol,
                "amount": amount,
                "change": round(change, 2),
                "change_pct": round(change_pct, 2),
                "amplitude": round(amplitude / 100, 4),
                "turnover_rate": round(turnover, 4),
                "bid1": float(r.get("bid1", 0) or 0),
                "bid2": float(r.get("bid2", 0) or 0),
                "bid3": float(r.get("bid3", 0) or 0),
                "bid4": float(r.get("bid4", 0) or 0),
                "bid5": float(r.get("bid5", 0) or 0),
                "ask1": float(r.get("ask1", 0) or 0),
                "ask2": float(r.get("ask2", 0) or 0),
                "ask3": float(r.get("ask3", 0) or 0),
                "ask4": float(r.get("ask4", 0) or 0),
                "ask5": float(r.get("ask5", 0) or 0),
                "bid_vol1": float(r.get("bid_vol1", 0) or 0),
                "bid_vol2": float(r.get("bid_vol2", 0) or 0),
                "bid_vol3": float(r.get("bid_vol3", 0) or 0),
                "bid_vol4": float(r.get("bid_vol4", 0) or 0),
                "bid_vol5": float(r.get("bid_vol5", 0) or 0),
                "ask_vol1": float(r.get("ask_vol1", 0) or 0),
                "ask_vol2": float(r.get("ask_vol2", 0) or 0),
                "ask_vol3": float(r.get("ask_vol3", 0) or 0),
                "ask_vol4": float(r.get("ask_vol4", 0) or 0),
                "ask_vol5": float(r.get("ask_vol5", 0) or 0),
                "timestamp": now_ms,
                "money_flow": mf,
            })
        return results
    except Exception as e:
        log_tdx.warning("Pytdx quotes failed: %s", e)
        return []

def _parse_datetime(dt: str, is_daily: bool) -> str:
    """
    统一 datetime 解析，兼容所有 Pytdx 返回格式：
      "2026-04-22 15:00:00"  → "2026-04-22" (日K) / "2026-04-22 15:00" (分钟K)
      "20260422 09:55"       → 同上
      "20260422"             → "2026-04-22"
      "2026-04-22 09:55"     → 同上（直接截取）
    """
    if not dt:
        return ""
    s = str(dt).strip()
    # "20260422 09:55" 或 "20260422 09:55:00"
    if re.match(r'^\d{8}', s):
        if len(s) >= 13:  # "20260422 09:55" 或更长
            date_part = f"{s[0:4]}-{s[4:6]}-{s[6:8]}"
            time_part = s[9:14]  # "09:55"
            if is_daily:
                return date_part
            return f"{date_part} {time_part}"
        else:  # "20260422"
            return f"{s[0:4]}-{s[4:6]}-{s[6:8]}"
    # "2026-04-22 15:00:00" 或 "2026-04-22 09:55"
    if re.match(r'^\d{4}-\d{2}-\d{2}', s):
        if is_daily:
            return s[0:10]
        # 分钟K：截取 "yyyy-MM-dd HH:mm"
        # 如果包含完整时间 "yyyy-MM-dd HH:MM:SS" → 取前16
        return s[:16]
    return s

# ── Pytdx 前复权计算 ──────────────────────────────────────────────
# 缓存：避免每笔 K 线请求都重复拉取 xdxr 数据
_xdxr_cache = {}            # {(market, code): (events_list, timestamp)}
_XDXR_CACHE_TTL = 3600      # 缓存有效期 1 小时
_XDXR_LOCK = threading.Lock()

def _fetch_xdxr_info(market, code):
    """获取并缓存指定股票的除权除息信息（仅 category=1 除权除息事件）"""
    key = (market, code)
    now = time.time()
    with _XDXR_LOCK:
        if key in _xdxr_cache and now - _xdxr_cache[key][1] < _XDXR_CACHE_TTL:
            return _xdxr_cache[key][0]

    api = _get_tdx()
    if api is None:
        return []

    try:
        with _tdx_lock:
            raw = api.get_xdxr_info(market, code)
    except Exception as e:
        log_tdx.debug("get_xdxr_info market=%d code=%s failed: %s", market, code, e)
        return []

    if not raw:
        return []

    events = []
    for r in raw:
        if r.get("category") != 1:
            continue
        date_str = f"{r['year']:04d}-{r['month']:02d}-{r['day']:02d}"
        fenhong = float(r.get("fenhong", 0) or 0)
        songzhuangu = float(r.get("songzhuangu", 0) or 0)
        peigu = float(r.get("peigu", 0) or 0)
        peigujia = float(r.get("peigujia", 0) or 0)
        # 过滤无实际除权因子的记录
        if abs(fenhong) < 0.0001 and abs(songzhuangu) < 0.0001 and abs(peigu) < 0.0001:
            continue
        events.append({
            "date": date_str,
            "fenhong": fenhong / 10.0,        # 每股现金红利
            "songzhuangu": songzhuangu / 10.0,  # 每股送转
            "peigu": peigu / 10.0,               # 每股配股
            "peigujia": peigujia,                 # 配股价（元/股）
        })

    with _XDXR_LOCK:
        _xdxr_cache[key] = (events, time.time())
    log_tdx.info("Cached %d xdxr events for market=%d code=%s", len(events), market, code)
    return events


def _apply_qianfuquan(symbol, bars):
    """利用 pytdx get_xdxr_info() 除权除息因子对原始 K 线做前复权调整
    
    原理：
      每个除权除息事件都会产生一个价格断层（除权价 < 前收盘价）。
      前复权将事件之前的所有价格按比例调低，使得序列连续。
      调整因子 = 除权价 / 前收盘价，累积作用于所有更早的价格。
    
    Args:
        symbol: 内部格式 "sh600519"
        bars: [{date, open, high, low, close, volume}, ...] 按日期升序
    Returns:
        前复权调整后的 bars（失败则返回原始 bars）
    """
    global _fuquan_active
    if not bars:
        return bars
    
    market, code = _parse_symbol(symbol)
    
    try:
        # 1. 获取除权除息记录（带缓存）
        events = _fetch_xdxr_info(market, code)
        if not events:
            return bars  # 无复权事件

        # 从旧到新排序，用于顺序遍历查找匹配的事件日期
        events.sort(key=lambda x: x["date"])

        # 3. 对每个事件计算调整因子（需要当日除权价/前一日收盘价）
        #    从最新事件向最旧遍历，累积因子
        #    因子 = 除权价 / 前收盘
        #      = (前收盘 - 每股红利 + 配股比例*配股价) / ((1+送转比例+配股比例) * 前收盘)
        #
        #    前复权原理：事件之前的所有价格乘以该因子（因子 < 1 表示价格调低）
        #    从新到旧累积：一个bar的最终因子 = 它之后所有事件因子的乘积

        # 计算每个事件的因子，并确认有对应的前收盘价
        event_factors = []  # [(date, factor), ...] 从旧到新
        for evt in events:
            evt_date = evt["date"]
            # 找事件前一日收盘价：在 bars 中找到小于事件日期的最后一个 bar
            prev_close = None
            for b in reversed(bars):
                if b["date"] < evt_date:
                    prev_close = b["close"]
                    break
            if prev_close is None or prev_close <= 0:
                log_tdx.debug("_apply_qianfuquan %s: no prev_close for %s, skip", symbol, evt_date)
                continue

            denom = 1 + evt["songzhuangu"] + evt["peigu"]
            if denom <= 0:
                continue
            # 除权价 = (前收盘 - 每股红利 + 配股比例*配股价) / (1 + 送转比例 + 配股比例)
            ex_price = (prev_close - evt["fenhong"] + evt["peigu"] * evt["peigujia"]) / denom
            factor = ex_price / prev_close
            if factor <= 0 or factor >= 0.9999:
                continue  # 忽略极小调整
            event_factors.append((evt_date, factor))

        if not event_factors:
            return bars

        # 4. 对每个 bar 计算累积因子
        factor_by_date = {}  # date → 该 bar 应使用的累积因子
        cumulative = 1.0
        for evt_date, factor in reversed(event_factors):
            cumulative *= factor
            factor_by_date[evt_date] = cumulative

        latest_event_date = max(f for f, _ in event_factors)

        # 5. 应用因子
        adjusted = []
        for b in bars:
            bd = b["date"]
            factor = 1.0
            if bd < latest_event_date:
                for evt_date, _ in event_factors:
                    if bd < evt_date:
                        factor = factor_by_date[evt_date]
                        break
            adjusted.append({
                "date": bd,
                "open": round(b["open"] * factor, 2),
                "high": round(b["high"] * factor, 2),
                "low": round(b["low"] * factor, 2),
                "close": round(b["close"] * factor, 2),
                "volume": b["volume"],
            })

        log_tdx.info("Pytdx kline %s qianfuquan applied: %d events, latest_factor=%.6f",
                     symbol, len(event_factors), cumulative)
        _fuquan_active = True  # 复权计算成功
        return adjusted

    except Exception as e:
        log_tdx.warning("[Fuquan] %s qianfuquan calculation failed: %s", symbol, e)
        _fuquan_active = False  # 复权失效
        return bars  # 返回原始未复权K线，前端通过 fuquan_active 感知降级


def _resample_to_ohlc_pandas(daily_bars, period="1w"):
    """用 pandas 将前复权日线重采样为周K/月K
    
    参数 daily_bars 是已前复权的日K线 [{date,open,high,low,close,volume}, ...]（升序）
    返回同格式的周K/月K线（升序）
    """
    import pandas as pd
    if not daily_bars:
        return []
    df = pd.DataFrame(daily_bars)
    df["date"] = pd.to_datetime(df["date"])
    df.set_index("date", inplace=True)
    rule = "W-FRI" if period == "1w" else "ME"  # W-FRI: 周K按周五收盘, ME: 月K月末（新版pandas用ME替代M）
    ohlc_dict = {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"}
    resampled = df.resample(rule).agg(ohlc_dict).dropna()
    result = []
    for idx, row in resampled.iterrows():
        result.append({
            "date": idx.strftime("%Y-%m-%d"),
            "open": round(float(row["open"]), 2),
            "high": round(float(row["high"]), 2),
            "low": round(float(row["low"]), 2),
            "close": round(float(row["close"]), 2),
            "volume": int(float(row["volume"])),
        })
    return result


# ═══ K线缓存层（内存 + SQLite）══════════════════════════════════
_KLINE_CACHE_DB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "kline_cache.db")


class KlineCache:
    """日K线缓存：内存 L1 + SQLite 持久化
    
    缓存的是 fuquan-adjusted 后的日K线（api_kline 返回的最终结果）。
    周K/月K 通过重采样从缓存读取，零网络开销。
    """
    
    def __init__(self, db_path=None, max_stocks=800):
        self._mem: dict = {}
        self._mem_lock = threading.Lock()
        self._access: list = []   # LRU 访问顺序 tracking
        self._max_stocks = max_stocks
        
        path = db_path or _KLINE_CACHE_DB
        self._conn = sqlite3.connect(path, check_same_thread=False, timeout=10)
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA synchronous=OFF")
        self._conn.execute("""
            CREATE TABLE IF NOT EXISTS kline_daily (
                symbol TEXT NOT NULL,
                date TEXT NOT NULL,
                open REAL, high REAL, low REAL, close REAL, volume REAL,
                cached_at TEXT NOT NULL DEFAULT (datetime('now')),
                PRIMARY KEY (symbol, date)
            )
        """)
        self._conn.execute("CREATE INDEX IF NOT EXISTS idx_kd_symbol ON kline_daily(symbol)")
        self._conn.commit()
        log_tdx.info("[KlineCache] Initialized: %s (max_stocks=%d)", path, max_stocks)
    
    # ── 读取 ──
    
    def get_daily(self, symbol, count=500):
        """获取 fuquan-adjusted 日K线 [{date,open,high,low,close,volume}, ...] 升序"""
        key = (symbol, "1d")
        
        # L1: 内存（数据已按日期升序 oldest-first 存储）
        with self._mem_lock:
            bars = self._mem.get(key)
            if bars is not None and len(bars) >= count:
                self._touch(symbol)
                return bars[-count:]  # oldest-first，取末尾 count 条（最新）
        
        # L2: SQLite（查询最新 count 条，再反转成 oldest-first）
        cursor = self._conn.execute(
            "SELECT date, open, high, low, close, volume FROM kline_daily"
            " WHERE symbol=? ORDER BY date DESC LIMIT ?",
            (symbol, count)
        )
        rows = cursor.fetchall()
        if len(rows) >= count:
            bars = []
            for r in rows:  # ORDER BY date DESC → newest-first
                bars.append({"date": r[0], "open": r[1], "high": r[2],
                             "low": r[3], "close": r[4], "volume": r[5]})
            bars.reverse()  # newest-first → oldest-first（升序，统一兼容）
            with self._mem_lock:
                self._mem[key] = bars
                self._touch(symbol)
                self._evict()
            log_tdx.debug("[KlineCache] SQLite HIT %s: %d bars", symbol, len(bars))
            return bars
        
        return None  # 缓存未命中
    
    def get_latest_date(self, symbol):
        """获取缓存中该股票最新的日期，None 表示无缓存"""
        cursor = self._conn.execute(
            "SELECT MAX(date) FROM kline_daily WHERE symbol=?", (symbol,)
        )
        row = cursor.fetchone()
        return row[0] if row and row[0] else None
    
    def cached_count(self, symbol):
        """缓存中该股票的总日线条数"""
        cursor = self._conn.execute(
            "SELECT COUNT(*) FROM kline_daily WHERE symbol=?", (symbol,)
        )
        return cursor.fetchone()[0]
    
    def needs_refresh(self, symbol):
        """缓存是否过时需要刷新"""
        latest = self.get_latest_date(symbol)
        if latest is None:
            return True
        return latest < datetime.now().strftime("%Y-%m-%d")
    
    # ── 写入 ──
    
    def set_daily(self, symbol, bars):
        """写入 fuquan-adjusted 日K线（覆盖该股票全部缓存）"""
        key = (symbol, "1d")
        
        with self._mem_lock:
            self._mem[key] = bars
            self._touch(symbol)
            self._evict()
        
        now = datetime.now().isoformat()
        # 先删后插（批量替换）
        self._conn.execute("DELETE FROM kline_daily WHERE symbol=?", (symbol,))
        self._conn.executemany(
            "INSERT INTO kline_daily (symbol, date, open, high, low, close, volume, cached_at)"
            " VALUES (?,?,?,?,?,?,?,?)",
            [(symbol, b["date"], b["open"], b["high"], b["low"], b["close"], b["volume"], now)
             for b in bars]
        )
        self._conn.commit()
        log_tdx.debug("[KlineCache] SET %s: %d bars", symbol, len(bars))
    
    # ── 内存管理 ──
    
    def _touch(self, symbol):
        if symbol in self._access:
            self._access.remove(symbol)
        self._access.append(symbol)
    
    def _evict(self):
        """内存超过上限时淘汰最久未访问的"""
        if len(self._access) > self._max_stocks:
            evict = len(self._access) - self._max_stocks
            for s in self._access[:evict]:
                self._mem.pop((s, "1d"), None)
            self._access = self._access[evict:]
    
    def close(self):
        self._conn.close()


# 全局缓存实例
_kline_cache = KlineCache()


# ── 交易时段判断 ──────────────────────────────────────

def _is_trading_time():
    """判断当前是否为 A 股交易时段
    
    交易时段：
      上午: 09:30 - 11:30
      下午: 13:00 - 15:00
    周末/节假日：简单跳过（周六日）
    """
    now = datetime.now()
    if now.weekday() >= 5:  # 周六/日
        return False
    t = now.hour * 60 + now.minute
    if 9 * 60 + 30 <= t <= 11 * 60 + 30:
        return True
    if 13 * 60 <= t <= 15 * 60:
        return True
    return False


# ── 分钟K线缓存 ──────────────────────────────────────

class IntradayCache:
    """分钟K线缓存：内存 LRU + TTL
    
    盘中 TTL=10s，盘后 TTL=120s，避免共振轮询重复拉取 TDX。
    缓存的是 _apply_qianfuquan 后的最终结果。
    """
    
    def __init__(self, max_stocks=200, ttl_trading=10, ttl_non_trading=120):
        self._cache: dict = {}      # {(symbol, period): (timestamp, bars)}
        self._lock = threading.Lock()
        self._max = max_stocks
        self._ttl_trading = ttl_trading
        self._ttl_non_trading = ttl_non_trading
    
    def _ttl(self):
        return self._ttl_trading if _is_trading_time() else self._ttl_non_trading
    
    def get(self, symbol, period, count):
        with self._lock:
            entry = self._cache.get((symbol, period))
            if entry:
                ts, bars = entry
                if time.time() - ts < self._ttl():
                    return bars[-count:] if bars and len(bars) > count else bars
        return None
    
    def set(self, symbol, period, bars):
        with self._lock:
            self._cache[(symbol, period)] = (time.time(), bars)
            if len(self._cache) > self._max:
                oldest = min(self._cache.keys(), key=lambda k: self._cache[k][0])
                del self._cache[oldest]


_intraday_cache = IntradayCache()


class BarCache:
    """K线缓存：按(symbol, period)缓存最近500根K线，避免每15秒重复拉取TDX
    
    刷新策略：每次扫描时取缓存的bars，从 data_server 的 _signal_history 判断是否需要增量。
    缓存在进程重启时清除（非持久化）。
    """
    def __init__(self, max_entries=500):
        self._cache: dict = {}
        self._lock = threading.Lock()
        self._max = max_entries
    
    def get(self, symbol, period):
        with self._lock:
            entry = self._cache.get((symbol, period))
            if entry:
                return entry["bars"]
        return None
    
    def set(self, symbol, period, bars):
        with self._lock:
            self._cache[(symbol, period)] = {"bars": bars, "ts": time.time()}
            if len(self._cache) > self._max:
                oldest = min(self._cache.keys(), key=lambda k: self._cache[k]["ts"])
                del self._cache[oldest]
    
    def clear(self):
        with self._lock:
            self._cache.clear()


_bar_cache = BarCache()


# ── 后台信号扫描 ──────────────────────────────────────

_SCAN_PERIODS = ["1m", "5m", "15m", "30m", "60m", "1d", "1w", "1M"]

# Bar 确认静默期（秒）：K线闭合后等待该时长才确认，避免竞态
_BAR_CONFIRM_GRACE = 30

# 共振默认参数（代码可维护性优先，不支持运行时热更；如需热加载请接入配置中心）
_RESONANCE_COOLDOWN_SAME = 5    # 同方向冷却交易日数
_RESONANCE_COOLDOWN_OPP = 3     # 反向冷却交易日数
_RESONANCE_CONFIRM_WINDOW = 1   # 确认窗口K线根数


def _get_active_periods(is_trading: bool) -> list:
    """根据交易时段返回活跃扫描周期
    盘中(交易时段): 高频周期(1m/5m/15m/30m/60m)
    盘后(非交易时段): 仅日线, 无新bar时频率降低由外部控制
    """
    if is_trading:
        return ["1m", "5m", "15m", "30m", "60m"]
    return ["1d"]


class _TtlSet:
    """简单 TTL 去重集合（线程安全）"""
    def __init__(self, maxsize=50000, ttl=300):
        self._data: Dict[str, float] = {}
        self._lock = threading.Lock()
        self._max = maxsize
        self._ttl = ttl
    
    def contains(self, key):
        with self._lock:
            expiry = self._data.get(key)
            if expiry is None:
                return False
            if time.time() < expiry:
                return True
            del self._data[key]
            return False
    
    def add(self, key):
        with self._lock:
            self._data[key] = time.time() + self._ttl
            if len(self._data) > self._max:
                now = time.time()
                expired = [k for k, v in self._data.items() if v < now]
                for k in expired:
                    del self._data[k]
                while len(self._data) > self._max:
                    oldest = min(self._data.keys(), key=lambda k: self._data[k])
                    del self._data[oldest]

    def size(self):
        with self._lock:
            return len(self._data)

    def clear(self):
        """清空所有缓存（手动触发全量扫描时使用）"""
        with self._lock:
            self._data.clear()


_signal_dedup_cache = _TtlSet(maxsize=50000, ttl=300)

# ── 信号时间序缓冲区（供增量轮询 /api/signals 使用） ──
_signal_history = collections.deque(maxlen=100000)
_signal_history_lock = threading.Lock()

def push_signal_to_history(signal_data: dict) -> None:
    """将信号写入时间序缓冲区（由扫描线程调用）"""
    now_ts = time.time()
    # Ensure stable signal_id exists for downstream incremental queries
    sd = dict(signal_data)
    if not sd.get("signal_id"):
        try:
            key = _make_signal_key(sd)
            sid = f"sig_{int(now_ts*1000)}_{abs(hash(key))%100000}"
        except Exception:
            sid = f"sig_{int(now_ts*1000)}"
        sd["signal_id"] = sid
    entry = {**sd, "timestamp": now_ts}
    with _signal_history_lock:
        _signal_history.append(entry)

def get_incremental_signals(since_ts: float) -> list[dict]:
    """返回 since_ts 之后的增量信号（保留 timestamp 供前端推进 sinceRef）"""
    with _signal_history_lock:
        return [
            dict(s)
            for s in _signal_history
            if s["timestamp"] > since_ts
        ]

# 扫描状态追踪（供 /scan/status 端点查询）
_SCAN_STATUS = {
    "is_running": False,
    "stocks_count": 0,
    "periods": [],
    "last_cycle_start": None,
    "last_cycle_duration": None,
    "last_cycle_signals": 0,
    "last_cycle_stocks": 0,
    "is_trading_time": False,
    "dedup_cache_size": 0,
}
_SCAN_STATUS_LOCK = threading.Lock()
_scan_trigger_event = threading.Event()


def _make_signal_key(signal: dict) -> str:
    """生成与前端 signalKey 一致的唯一键"""
    symbol = signal.get("symbol", "")
    date = signal.get("date", "")
    indicator = signal.get("indicator", "unknown")
    direction = signal.get("direction", "")
    period = signal.get("period", "")
    return f"{symbol}|{date}|{indicator}|{direction}|{period}"


def _background_signal_scanner():
    """后台全量信号扫描线程"""
    log_tdx.info("[Scanner] Background signal scanner started")
    log_tdx.info("[Scanner] SCAN_PERIODS=%s", _SCAN_PERIODS)
    log_tdx.info("[Scanner] signal_history maxlen=%d", _signal_history.maxlen)
    from indicators import _DEFAULT_PARAMS
    params = _DEFAULT_PARAMS
    
    while True:
        try:
            # 获取当前扫描列表的快照（线程安全）
            scan_list = get_scan_list()
            
            is_trading = _is_trading_time()
            active_periods = _get_active_periods(is_trading)
            with _SCAN_STATUS_LOCK:
                _SCAN_STATUS["is_trading_time"] = is_trading
                _SCAN_STATUS["stocks_count"] = len(scan_list)
                _SCAN_STATUS["periods"] = list(active_periods)
                _SCAN_STATUS["dedup_cache_size"] = _signal_dedup_cache.size()
            
            # 没有需要扫描的股票则跳过本轮
            if not scan_list:
                with _SCAN_STATUS_LOCK:
                    _SCAN_STATUS["is_running"] = False
                _scan_trigger_event.wait(timeout=5)
                continue
            
            with _SCAN_STATUS_LOCK:
                _SCAN_STATUS["is_running"] = True
                _SCAN_STATUS["last_cycle_start"] = time.strftime("%Y-%m-%d %H:%M:%S")
            
            cycle_start = time.time()
            total_signals = 0
            stocks_scanned = 0
            
            for item in scan_list:
                symbol = item["symbol"]
                _symbol_signals = {}
                for period in active_periods:
                    try:
                        bars = _bar_cache.get(symbol, period)
                        if bars is None:
                            if period in ("1d", "1w", "1M"):
                                bars = api_kline(symbol, period, count=500, fuquan=True)
                            else:
                                bars = api_intraday(symbol, period, count=500)
                            if bars:
                                _bar_cache.set(symbol, period, bars)
                        if not bars:
                            continue
                        
                        signals = detect_signals(bars, params, period, money_flow=None, symbol=symbol, inc_output_count=3)
                        if not signals:
                            continue
                        _symbol_signals[period] = signals
                        
                        new_signals = []
                        for sig in signals:
                            sig.setdefault("symbol", symbol)
                            sig.setdefault("period", period)
                            key = _make_signal_key(sig)
                            if not _signal_dedup_cache.contains(key):
                                _signal_dedup_cache.add(key)
                                new_signals.append(sig)
                        
                        if not new_signals:
                            continue
                        
                        enriched = _enrich_signals_with_name(new_signals, symbol)
                        total_signals += len(enriched)
                        stocks_scanned += 1
                        
                        # 写入时间序缓冲区（供前端增量轮询）
                        for sig in enriched:
                            push_signal_to_history(sig)
                        
                        # 广播轻量系统事件（前端仅收到通知，不承载信号数据）
                        broadcaster = get_broadcaster()
                        broadcaster.broadcast_event("SIGNAL_DETECTED")
                        
                    except Exception as e:
                        log_tdx.debug("[Scanner] %s %s: %s", symbol, period, e)
            
                # ── 跨周期共振 ──
                if len(_symbol_signals) >= 2:
                    try:
                        # _symbol_signals 在此初始化,生命周期仅限于当前symbol的一次扫描迭代
                        # 下个symbol迭代重新创建,不存在跨symbol/跨批次残留
                        # last_bar_date 用于 calc_resonance 内 confirm_window 逻辑
                        # 从信号中取最大日期（数据驱动,保证回测确定性）
                        _valid_dates = [_s["date"] for _sigs in _symbol_signals.values()
                                        for _s in _sigs if isinstance(_s.get("date"), str) and len(_s["date"]) == 10]
                        if not _valid_dates:
                            continue
                        _last_bar_date = max(_valid_dates)
                        # 按period排序保证 _rsp[0] 确定性（流水线: calc_resonance冷却→dedup→enrich→push）
                        _sorted_sigs = dict(sorted(_symbol_signals.items()))
                        _resonance_list = calc_resonance(
                            _sorted_sigs,
                            cooldown_same=_RESONANCE_COOLDOWN_SAME,
                            cooldown_opp=_RESONANCE_COOLDOWN_OPP,
                            confirm_window=_RESONANCE_CONFIRM_WINDOW,
                            last_bar_date=_last_bar_date
                        )
                        for _rs in _resonance_list:
                            _rs["symbol"] = symbol
                            _rsp = _rs.get("resonance_periods") or []
                            if _rsp:
                                _rs["period"] = _rsp[0]
                            _rk = _make_signal_key(_rs)
                            if not _signal_dedup_cache.contains(_rk):
                                _signal_dedup_cache.add(_rk)
                                _re = _enrich_signals_with_name([_rs], symbol)
                                for _e in _re:
                                    push_signal_to_history(_e)
                                    total_signals += 1
                    except Exception as e:
                        log_tdx.warning("[Scanner] Resonance %s: %s", symbol, e, exc_info=True)
            
            elapsed = time.time() - cycle_start
            
            with _SCAN_STATUS_LOCK:
                _SCAN_STATUS["is_running"] = False
                _SCAN_STATUS["last_cycle_duration"] = round(elapsed, 1)
                _SCAN_STATUS["last_cycle_signals"] = total_signals
                _SCAN_STATUS["last_cycle_stocks"] = stocks_scanned
                _SCAN_STATUS["dedup_cache_size"] = _signal_dedup_cache.size()
            
            if total_signals > 0:
                log_tdx.info("[Scanner] Cycle done: %d stocks, %d signals, %.1fs",
                             len(scan_list), total_signals, elapsed)
            
            # 交易时段每10秒轮询，非交易时段30秒
            base_interval = 15 if is_trading else 30
            sleep_time = max(1, base_interval - elapsed)
            _scan_trigger_event.wait(timeout=sleep_time)
            _scan_trigger_event.clear()
            
        except Exception as e:
            with _SCAN_STATUS_LOCK:
                _SCAN_STATUS["is_running"] = False
            
            log_tdx.warning("[Scanner] Error: %s", e)
            error_sleep = 15 if _is_trading_time() else 30
            _scan_trigger_event.wait(timeout=error_sleep)
            _scan_trigger_event.clear()


def _long_period_scanner():
    """长周期(1d/1w/1M)独立扫描线程 — 每5分钟一次，不拥堵主扫描器"""
    log_tdx.info("[LongScanner] Long-period scanner started (1d/1w/1M, interval=300s)")
    from indicators import _DEFAULT_PARAMS
    params = _DEFAULT_PARAMS
    long_periods = ["1d", "1w", "1M"]
    
    while True:
        try:
            time.sleep(300)  # 5分钟
            scan_list = get_scan_list()
            if not scan_list:
                continue
            
            for item in scan_list:
                symbol = item["symbol"]
                for period in long_periods:
                    try:
                        bars = _bar_cache.get(symbol, period)
                        if bars is None:
                            bars = api_kline(symbol, period, count=500, fuquan=True)
                            if bars:
                                _bar_cache.set(symbol, period, bars)
                        if not bars:
                            continue
                        
                        signals = detect_signals(bars, params, period, money_flow=None, symbol=symbol, inc_output_count=1)
                        if not signals:
                            continue
                        
                        # 周/月信号边界过滤：只保留边界日（周五/月末交易日）的信号
                        if period in ("1w", "1M"):
                            filtered = []
                            for sig in signals:
                                sig_date = sig.get("date", "")
                                if _is_period_boundary(sig_date, period, bars):
                                    filtered.append(sig)
                            signals = filtered
                            if not signals:
                                continue
                        
                        new_signals = []
                        for sig in signals:
                            sig.setdefault("symbol", symbol)
                            sig.setdefault("period", period)
                            key = _make_signal_key(sig)
                            if not _signal_dedup_cache.contains(key):
                                _signal_dedup_cache.add(key)
                                new_signals.append(sig)
                        
                        if not new_signals:
                            continue
                        
                        enriched = _enrich_signals_with_name(new_signals, symbol)
                        for sig in enriched:
                            push_signal_to_history(sig)
                        
                        broadcaster = get_broadcaster()
                        broadcaster.broadcast_event("SIGNAL_DETECTED")
                        
                    except Exception:
                        pass  # 单标的单周期失败不影响其他
            
        except Exception as e:
            log_tdx.warning("[LongScanner] Error: %s", e)
            time.sleep(60)


def _fetch_daily_from_pytdx(symbol, count):
    """从 pytdx 获取日K线（cat=4 + 自算前复权），返回 fuquan-adjusted bars
    
    注意：实测大多数 pytdx 服务器的 cat=9（内置前复权）与 cat=4 返回相同数据，
    并不真正执行复权。因此统一使用 cat=4 原始数据 + 自算复权，确保结果与服务器无关。
    """
    market, code = _parse_symbol(symbol)
    api = _get_tdx()
    if api is None:
        return []
    
    def _paginate(cat, need):
        """分页获取：单次最多 800 条。返回 oldest-first（升序）"""
        pages = []  # 列表的列表，pages[0]=最新页面，pages[-1]=最旧页面
        offset = 0
        while offset < need:
            page = min(800, need - offset)
            with _tdx_lock:
                batch = api.get_security_bars(cat, market, code, offset, page)
            if batch is None:
                break
            pages.append(list(batch))
            offset += page
            if len(batch) < page:
                break
        if not pages:
            return None
        
        # 反转页面顺序：最旧页面在前，得到全局 oldest-first
        collected = []
        for p in reversed(pages):
            collected.extend(p)
        return collected
    
    # 统一走 cat=4（原始数据）+ 自算前复权
    raw = _paginate(4, count)
    if raw is None:
        log_tdx.info("Pytdx daily %s cat=4 failed", symbol)
        return []
    
    result = []
    for d in raw:  # oldest-first（升序）
        dt = _parse_datetime(d.get("datetime", ""), is_daily=True)
        vol = float(d.get("vol", 0))
        result.append({
            "date": dt, "open": float(d.get("open", 0)),
            "high": float(d.get("high", 0)), "low": float(d.get("low", 0)),
            "close": float(d.get("close", 0)), "volume": vol,
        })
    
    # 自算前复权（_apply_qianfuquan 要求 oldest-first 输入）
    result = _apply_qianfuquan(symbol, result)
    log_tdx.info("Pytdx daily %s (cat=4+fuquan): %d bars", symbol, len(result))
    return result


def api_kline(symbol, period="1d", count=500, fuquan=True):
    """日K/周K/月K — Pytdx 自算前复权（带缓存）
    
    fuquan=True:  返回前复权数据（cat=9 优先，cat=4+自算复权兜底）
    fuquan=False: 返回原始数据（cat=4，不复权）
    """
    
    # ═══ 长周期（周K/月K）：从日线缓存取 + pandas 重采样 ═══
    if period in ("1w", "1M"):
        mult = 5 if period == "1w" else 22
        daily_needed = count * mult + 30  # 重采样需要的日线条数
        
        # 取日线（fuquan 参数传递下去决定是否复权）
        daily_bars = _fetch_daily_internal(symbol, daily_needed, fuquan)
        if not daily_bars:
            return []
        # 重采样
        result = _resample_to_ohlc_pandas(daily_bars, period)
        if len(result) > count:
            result = result[-count:]
        log_tdx.info("Kline %s %s (daily+resample): %d bars", symbol, period, len(result))
        return result
    
    # ═══ 日K ═══
    if period == "1d":
        bars = _fetch_daily_internal(symbol, count, fuquan)
        return bars
    
    # ═══ 未知周期 ═══
    return []


def _fetch_daily_internal(symbol, count, fuquan=True):
    """内部函数：获取日K线（统一缓存，支持 fuquan 开关）
    
    fuquan=True:  前复权数据（cat=9 优先，cat=4+自算复权兜底），带缓存
    fuquan=False: 原始数据（cat=4，不复权），不带缓存（不复权不缓存）
    """
    if fuquan:
        # 缓存命中 → 直接返回
        cached = _kline_cache.get_daily(symbol, count)
        if cached is not None:
            log_tdx.debug("Kline %s 1d (cache HIT): %d bars", symbol, len(cached))
            return cached
        
        # 缓存未命中 → 网络取，写入缓存
        log_tdx.info("Kline %s 1d cache MISS, fetching from pytdx", symbol)
        bars = _fetch_daily_from_pytdx(symbol, count)
        if bars:
            _kline_cache.set_daily(symbol, bars)
        return bars
    
    # fuquan=False: 原始数据，不从缓存取
    log_tdx.debug("Kline %s 1d (fuquan=off, raw)", symbol)
    return _fetch_raw_daily(symbol, count)


def _fetch_raw_daily(symbol, count):
    """获取原始日K线（cat=4，不复权）
    
    返回 oldest-first（升序），不写缓存
    """
    market, code = _parse_symbol(symbol)
    api = _get_tdx()
    if api is None:
        return []
    
    def _paginate_raw(cat, need):
        pages = []
        offset = 0
        while offset < need:
            page = min(800, need - offset)
            with _tdx_lock:
                batch = api.get_security_bars(cat, market, code, offset, page)
            if batch is None:
                break
            pages.append(list(batch))
            offset += page
            if len(batch) < page:
                break
        if not pages:
            return []
        collected = []
        for p in reversed(pages):
            collected.extend(p)
        return collected
    
    raw = _paginate_raw(4, count)
    if not raw:
        return []
    
    result = []
    for d in raw:
        dt = _parse_datetime(d.get("datetime", ""), is_daily=True)
        vol = float(d.get("vol", 0))
        result.append({
            "date": dt,
            "open": float(d.get("open", 0)),
            "high": float(d.get("high", 0)),
            "low": float(d.get("low", 0)),
            "close": float(d.get("close", 0)),
            "volume": vol,
        })
    
    log_tdx.info("Pytdx daily %s (cat=4, raw): %d bars (oldest-first)", symbol, len(result))
    return result


def api_intraday(symbol, period="5m", count=500):
    """分钟K线 — Pytdx 自算前复权"""
    
    # ═══ 主路径：Pytdx 原始分钟K线 + 自算前复权 ═══
    cat = _TDX_CAT.get(period, 0)
    market, code = _parse_symbol(symbol)
    api = _get_tdx()
    if api is not None:
        try:
            with _tdx_lock:
                data = api.get_security_bars(cat, market, code, 0, count)
            result = []
            now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
            for d in data:
                dt = _parse_datetime(d.get("datetime", ""), is_daily=False)
                if dt > now_str:
                    continue
                vol = float(d.get("vol", 0))
                result.append({
                    "date": dt,
                    "open": float(d.get("open", 0)),
                    "high": float(d.get("high", 0)),
                    "low": float(d.get("low", 0)),
                    "close": float(d.get("close", 0)),
                    "volume": vol,
                })
            result = _apply_qianfuquan(symbol, result)
            log_tdx.info("Pytdx intraday %s %s fuquan: %d bars", symbol, period, len(result))
            return result
        except Exception as e:
            log_tdx.warning("Pytdx intraday %s %s failed (TDXQuant stripped): %s", symbol, period, e)
            _reset_tdx()
    return []

# ── 搜索缓存全局变量 ──────────────────────────────────
_SEARCH_CACHE = []          # [symbol, name, market, pinyin]
_SEARCH_CACHE_TTL = 300     # 5分钟内有效
_SEARCH_CACHE_TIME = 0
_SEARCH_BUILDING = False    # 防止并发重复构建
_SEARCH_BUILD_THREAD = None # 后台构建线程
_SEARCH_BUILD_PROGRESS = {"building": False, "current_market": "", "current_page": 0, "count": 0, "done": False}
# 持久化搜索缓存文件（与 tdx_servers.json 同目录，打包后位于 _internal/）
_SEARCH_CACHE_FILE = os.path.join(os.path.dirname(__file__), "search_cache.json")

# Frozen signal store for confirmed bars
_FROZEN_STORE = get_frozen_store()

def _load_search_cache_from_disk():
    """启动时优先从磁盘加载搜索缓存，避免 pytdx 不可用时搜索空窗"""
    global _SEARCH_CACHE, _SEARCH_CACHE_TIME
    try:
        if not os.path.exists(_SEARCH_CACHE_FILE):
            return False
        try:
            with open(_SEARCH_CACHE_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
        except UnicodeDecodeError:
            with open(_SEARCH_CACHE_FILE, "r", encoding="gbk", errors="replace") as f:
                data = json.load(f)
        cache = data.get("cache", [])
        if cache:
            _SEARCH_CACHE = cache
            _SEARCH_CACHE_TIME = data.get("time", 0)
            log_screen.info("Loaded search cache from disk: %d stocks", len(cache))
            return True
    except Exception as e:
        log_screen.warning("Failed to load disk search cache: %s", e)
    return False

def _build_cache_async():
    """后台线程：延迟构建搜索缓存，不阻塞搜索请求"""
    global _SEARCH_CACHE, _SEARCH_CACHE_TTL, _SEARCH_CACHE_TIME, _SEARCH_BUILDING, _SEARCH_BUILD_PROGRESS
    if _SEARCH_BUILDING:
        return
    _SEARCH_BUILDING = True
    _SEARCH_BUILD_PROGRESS = {"building": True, "current_market": "", "current_page": 0, "count": 0, "done": False}
    import threading
    def _bg():
        global _SEARCH_CACHE, _SEARCH_CACHE_TIME, _SEARCH_BUILDING, _SEARCH_BUILD_PROGRESS
        api = _get_tdx()
        if api is None:
            log_screen.warning("Pytdx unavailable for search cache")
            _SEARCH_BUILDING = False
            _SEARCH_BUILD_PROGRESS = {"building": False, "current_market": "", "current_page": 0, "count": 0, "done": False}
            return
        cache = []
        _seen_syms = set()
        # pytdx 市场编号: 0=深交所(含北交所8开头), 1=上交所
        # 注意: 北交所股票在 pytdx 中归入深交所(market=0)，无独立市场编号
        # 港股通(47)不含A股，无需遍历
        MARKETS = [(0, "深交所·北交所"), (1, "上交所")]
        TOTAL_MARKETS = len(MARKETS)
        try:
            for mkt_idx, (market, mkt_name) in enumerate(MARKETS):
                page = 0
                while True:
                    try:
                        with _tdx_lock:
                            rows = api.get_security_list(market, page * 100)
                    except Exception as e:
                        log_screen.warning("get_security_list market=%d page=%d failed: %s", market, page, e)
                        break
                    if not rows:
                        break
                    for r in rows:
                        code = str(r.get("code", "")).strip()
                        name = str(r.get("name", "")).strip()
                        if code and name and name not in ("", "N/A", "停牌"):
                            # 只保留 A 股代码（过滤基金/债券/指数等）
                            is_a_share = (
                                code.startswith(("00", "30", "002", "003", "300"))  # 深市 A 股
                                or code.startswith(("60", "68", "600", "601", "688"))  # 沪市 A 股
                                or code.startswith(("8", "43", "83", "87", "88"))  # 北交所
                            )
                            if not is_a_share:
                                continue
                            sym = _market_code_to_symbol(market, code)
                            # 去重（pytdx 分页可能出现跨页重复）
                            if sym in _seen_syms:
                                continue
                            _seen_syms.add(sym)
                            piny = ""
                            if _HAS_PINYIN:
                                try:
                                    piny = ''.join(lazy_pinyin(name, style=_PyStyle.FIRST_LETTER)).upper()
                                except Exception:
                                    pass
                            cache.append([sym, name, market, piny])
                    # 更新进度
                    _SEARCH_BUILD_PROGRESS = {
                        "building": True,
                        "current_market": mkt_name,
                        "current_page": page + 1,
                        "count": len(cache),
                        "done": False,
                        "progress": int((mkt_idx + (page + 1) / max(page + 2, 1)) / TOTAL_MARKETS * 100),
                    }
                    if len(rows) < 100:
                        break
                    page += 1
                    if page > 200:
                        break
            _SEARCH_CACHE = cache
            _SEARCH_CACHE_TIME = time.time()
            # 持久化到磁盘文件，下次启动无需等待 pytdx
            try:
                with open(_SEARCH_CACHE_FILE, "w", encoding="utf-8") as f:
                    json.dump({"cache": cache, "time": _SEARCH_CACHE_TIME}, f, ensure_ascii=False)
                log_screen.info("Search cache saved to disk: %d stocks", len(cache))
            except Exception as e:
                log_screen.warning("Failed to save search cache: %s", e)
            # 同步更新全市场名称缓存（合并，保留 watchlist 预填充）
            global _SEARCH_NAME_MAP
            _SEARCH_NAME_MAP = {**_SEARCH_NAME_MAP, **{entry[0]: entry[1] for entry in cache}}
            log_screen.info("Search cache built: %d stocks, name map updated", len(cache))
            _SEARCH_BUILD_PROGRESS = {"building": False, "current_market": "", "current_page": 0, "count": len(cache), "done": True}
        except Exception as e:
            log_screen.warning("Search cache build error: %s", e)
            _SEARCH_BUILD_PROGRESS = {"building": False, "current_market": "", "current_page": 0, "count": len(cache), "done": False}
        finally:
            _SEARCH_BUILDING = False
    t = threading.Thread(target=_bg, daemon=True)
    t.start()
    _SEARCH_BUILD_THREAD = t

def api_search(keyword: str, limit: int = 20) -> list:
    """搜索股票：支持拼音首字母搜索 + 评分排行"""
    scan_list = get_scan_list()
    if not keyword:
        return scan_list[:limit]
    q = keyword.strip().lower()
    q_up = q.upper()
    q_is_alpha = all('a' <= c <= 'z' for c in q)

    scored = {}  # symbol -> (symbol, name, score, market)

    # 1. 扫描列表（watchlist）优先匹配（+50 权重）
    for item in scan_list:
        sym = item["symbol"]
        sym_low = sym.lower()
        name = item["name"]
        name_low = name.lower()
        score = 0

        if sym_low == q:
            score = 1000
        elif sym_low[2:] == q:
            score = 950
        elif sym_low.startswith(q):
            score = 800
        elif q in sym_low:
            score = 500

        if name_low == q:
            score = max(score, 900)
        elif name_low.startswith(q):
            score = max(score, 700)
        elif q in name_low:
            score = max(score, 400)

        # 拼音首字母匹配（watchlist 实时计算）
        if q_is_alpha and score < 400:
            try:
                initials = ''.join(lazy_pinyin(name, style=_PyStyle.FIRST_LETTER)).upper()
                if initials == q_up:
                    score = max(score, 850)
                elif initials.startswith(q_up):
                    score = max(score, 650)
                elif q_up in initials:
                    score = max(score, 350)
            except Exception:
                pass

        if score > 0:
            scored[sym] = (sym, name, score + 50, "watchlist")

    # 2. 首次搜索触发后台缓存构建
    if not _SEARCH_CACHE and not _SEARCH_BUILDING:
        _build_cache_async()

    # 3. 全量缓存模糊搜索 + 拼音搜索
    if _SEARCH_CACHE:
        for entry in _SEARCH_CACHE:
            sym, name, market = entry[0], entry[1], entry[2]
            pinyin = entry[3].upper() if len(entry) >= 4 and entry[3] else ""
            sym_low = sym.lower()
            name_low = name.lower()
            code_only = sym_low[2:]
            score = 0

            # 符号匹配
            if sym_low == q:
                score = 1000
            elif code_only == q:
                score = 950
            elif code_only.startswith(q):
                score = 800
            elif sym_low.startswith(q):
                score = 750
            elif q in sym_low or q in code_only:
                score = 500

            # 名称匹配
            if name_low == q:
                score = max(score, 900)
            elif name_low.startswith(q):
                score = max(score, 700)
            elif q in name_low:
                score = max(score, 400)

            # 拼音首字母匹配
            if pinyin:
                if pinyin == q_up:
                    score = max(score, 850)
                elif pinyin.startswith(q_up):
                    score = max(score, 650)
                elif q_up in pinyin:
                    score = max(score, 350)

            if score > 0:
                if sym not in scored or score > scored[sym][2]:
                    scored[sym] = (sym, name, score, "tdx")

    # 4. 按分数降序排序输出
    sorted_results = sorted(scored.values(), key=lambda x: -x[2])
    return [
        {"symbol": s, "name": n, "market": m}
        for s, n, _, m in sorted_results[:limit]
    ]

# ── TDX 服务器完整列表 ───────────────────────────────────────────
_KNOWN_STOCK_IPS = [
    {'ip': '106.120.74.86',   'port': 7711, 'name': '北京行情主站1'},
    {'ip': '113.105.73.88',   'port': 7709, 'name': '深圳行情主站'},
    {'ip': '113.105.73.88',   'port': 7711, 'name': '深圳行情主站'},
    {'ip': '114.80.80.222',   'port': 7711, 'name': '上海行情主站'},
    {'ip': '117.184.140.156', 'port': 7711, 'name': '移动行情主站'},
    {'ip': '119.147.171.206', 'port': 443,  'name': '广州行情主站'},
    {'ip': '119.147.171.206', 'port': 80,   'name': '广州行情主站'},
    {'ip': '218.108.50.178',  'port': 7711, 'name': '杭州行情主站'},
    {'ip': '221.194.181.176', 'port': 7711, 'name': '北京行情主站2'},
    {'ip': '106.120.74.86',   'port': 7709, 'name': ''},
    {'ip': '112.95.140.74',   'port': 7709, 'name': ''},
    {'ip': '112.95.140.92',   'port': 7709, 'name': ''},
    {'ip': '112.95.140.93',   'port': 7709, 'name': ''},
    {'ip': '114.67.61.70',    'port': 7709, 'name': ''},
    {'ip': '114.80.149.19',   'port': 7709, 'name': ''},
    {'ip': '114.80.149.22',   'port': 7709, 'name': ''},
    {'ip': '114.80.149.84',   'port': 7709, 'name': ''},
    {'ip': '114.80.80.222',   'port': 7709, 'name': ''},
    {'ip': '115.238.56.198',  'port': 7709, 'name': ''},
    {'ip': '115.238.90.165',  'port': 7709, 'name': ''},
    {'ip': '117.184.140.156', 'port': 7709, 'name': ''},
    {'ip': '119.147.164.60',  'port': 7709, 'name': ''},
    {'ip': '119.147.171.206', 'port': 7709, 'name': ''},
    {'ip': '119.29.51.30',    'port': 7709, 'name': ''},
    {'ip': '121.14.104.70',   'port': 7709, 'name': ''},
    {'ip': '121.14.104.72',   'port': 7709, 'name': ''},
    {'ip': '121.14.110.194',  'port': 7709, 'name': ''},
    {'ip': '121.14.2.7',      'port': 7709, 'name': ''},
    {'ip': '123.125.108.23',  'port': 7709, 'name': ''},
    {'ip': '123.125.108.24',  'port': 7709, 'name': ''},
    {'ip': '124.160.88.183',  'port': 7709, 'name': ''},
    {'ip': '180.153.18.17',   'port': 7709, 'name': ''},
    {'ip': '180.153.18.170',  'port': 7709, 'name': ''},
    {'ip': '180.153.18.171',  'port': 7709, 'name': ''},
    {'ip': '180.153.39.51',   'port': 7709, 'name': ''},
    {'ip': '218.108.47.69',   'port': 7709, 'name': ''},
    {'ip': '218.108.50.178',  'port': 7709, 'name': ''},
    {'ip': '218.108.98.244',  'port': 7709, 'name': ''},
    {'ip': '218.75.126.9',    'port': 7709, 'name': ''},
    {'ip': '218.9.148.108',   'port': 7709, 'name': ''},
    {'ip': '221.194.181.176', 'port': 7709, 'name': ''},
    {'ip': '59.173.18.69',    'port': 7709, 'name': ''},
    {'ip': '60.12.136.250',   'port': 7709, 'name': ''},
    {'ip': '60.191.117.167',  'port': 7709, 'name': ''},
    {'ip': '60.28.29.69',     'port': 7709, 'name': ''},
    {'ip': '61.135.142.73',   'port': 7709, 'name': ''},
    {'ip': '61.135.142.88',   'port': 7709, 'name': ''},
    {'ip': '61.152.107.168',  'port': 7721, 'name': ''},
    {'ip': '61.152.249.56',   'port': 7709, 'name': ''},
    {'ip': '61.153.144.179',  'port': 7709, 'name': ''},
    {'ip': '61.153.209.138',  'port': 7709, 'name': ''},
    {'ip': '61.153.209.139',  'port': 7709, 'name': ''},
    {'ip': 'hq.cjis.cn',      'port': 7709, 'name': '中信建投'},
    {'ip': 'hq1.daton.com.cn','port': 7709, 'name': '大通证券'},
    {'ip': 'jstdx.gtjas.com', 'port': 7709, 'name': '国泰君安江苏'},
    {'ip': 'shtdx.gtjas.com', 'port': 7709, 'name': '国泰君安上海'},
    {'ip': 'sztdx.gtjas.com', 'port': 7709, 'name': '国泰君安深圳'},
    {'ip': '113.105.142.162', 'port': 7721, 'name': ''},
    {'ip': '23.129.245.199',  'port': 7721, 'name': ''},
    # ── 2026 新增：通达信官方 + 券商主站 + 防屏蔽 ──
    {'ip': 'hq2.cjis.cn',     'port': 7709, 'name': '通达信网通'},
    {'ip': 'hq3.cjis.cn',     'port': 7709, 'name': '通达信联通'},
    {'ip': 'tdx.cjis.cn',     'port': 7709, 'name': '通达信总部'},
    {'ip': '58.251.33.227',   'port': 443,  'name': '防屏蔽端口1'},
    {'ip': '61.144.233.88',   'port': 443,  'name': '防屏蔽端口2'},
    {'ip': '119.147.86.168',  'port': 443,  'name': '决策家深圳电信'},
    {'ip': '61.152.107.168',  'port': 7709, 'name': '决策家上海电信'},
    {'ip': '219.143.206.35',  'port': 443,  'name': '决策家北京电信'},
    {'ip': '125.71.28.133',   'port': 443,  'name': '决策家成都电信'},
    {'ip': '180.168.131.163', 'port': 443,  'name': '决策家上海'},
    {'ip': '183.63.74.131',   'port': 443,  'name': '决策家广州电信'},
    {'ip': '121.14.110.222',  'port': 7709, 'name': '招商深圳'},
    {'ip': '121.14.62.150',   'port': 7709, 'name': '招商广州'},
    {'ip': '210.51.186.198',  'port': 7709, 'name': '招商北京'},
    {'ip': '61.135.142.71',   'port': 7709, 'name': '招商北京4'},
    {'ip': '221.236.13.218',  'port': 7709, 'name': '招商成都'},
    {'ip': '222.73.49.2',     'port': 7709, 'name': '招商上海'},
    {'ip': '59.173.18.69',    'port': 7709, 'name': '招商武汉'},
    {'ip': '221.231.138.245', 'port': 7709, 'name': '招商南京'},
    {'ip': '125.211.218.99',  'port': 7709, 'name': '招商哈尔滨'},
    {'ip': '218.66.102.27',   'port': 7709, 'name': '招商福州'},
    {'ip': '202.109.73.2',    'port': 7709, 'name': '光大证券上海'},
    {'ip': '59.42.250.1',     'port': 7709, 'name': '广发证券广州'},
    {'ip': '121.36.81.195',   'port': 7709, 'name': '天风证券'},
    {'ip': '112.74.214.43',   'port': 7709, 'name': '平安证券深圳'},
    {'ip': '60.12.136.250',   'port': 7721, 'name': '天津证券'},
    {'ip': '124.160.88.183',  'port': 7709, 'name': '天津主站'},
]



# ── 股票筛选 ──────────────────────────────────────────────────────
def api_screen(filters=None):
    """智能选股筛选
    
    filters: {
        "change_pct_min": 3,      # 涨幅下限 %
        "change_pct_max": 5,      # 涨幅上限 %
        "volume_ratio_min": 1,    # 量比下限
        "volume_increase": True,   # 成交量放大（今日>昨日）
        "amount_min": 0.5,        # 成交额下限（亿）
        "price_min": 5,           # 股价下限（元）
        "price_max": 100,         # 股价上限（元）
        "amplitude_min": 2,       # 振幅下限（%）
        "turnover_min": 1,        # 换手率下限（%）
        "turnover_max": 15,       # 换手率上限（%）
    }
    
    返回: [{"symbol": "sh600519", "name": "贵州茅台", "change_pct": 3.5, 
           "volume_ratio": 1.8, "amount_yi": 12.5, "reason": "量价齐升"}, ...]
    """
    if filters is None:
        filters = {}
    
    change_min = filters.get("change_pct_min", -10)
    change_max = filters.get("change_pct_max", 10)
    vol_ratio_min = filters.get("volume_ratio_min", 0.5)
    volume_increase = filters.get("volume_increase", True)
    amount_min_yi = filters.get("amount_min", 0.0)  # 亿
    price_min = filters.get("price_min", 0)
    price_max = filters.get("price_max", 10000)
    amplitude_min = filters.get("amplitude_min", 0)
    turnover_min = filters.get("turnover_min", 0)
    turnover_max = filters.get("turnover_max", 100)
    enabled_change = filters.get("enabled_change", False)
    enabled_vol_ratio = filters.get("enabled_vol_ratio", False)
    enabled_vol_inc = filters.get("enabled_vol_inc", False)
    enabled_amount = filters.get("enabled_amount", False)
    enabled_price = filters.get("enabled_price", False)
    enabled_amplitude = filters.get("enabled_amplitude", False)
    enabled_turnover = filters.get("enabled_turnover", False)
    
    log_screen.info("Screening stocks: change=%.1f~%.1f%%, vol_ratio>%.1f, amount>%.1f亿, enabled: chg=%s vol=%s vinc=%s amt=%s",
             change_min, change_max, vol_ratio_min, amount_min_yi,
             enabled_change, enabled_vol_ratio, enabled_vol_inc, enabled_amount)
    
    # 第一步：获取全市场股票列表（使用搜索缓存）
    if not _SEARCH_CACHE and not _SEARCH_BUILDING:
        _build_cache_async()
        # 同步等待缓存构建完成（最多10秒）
        for _ in range(600):  # 最多等60秒
            if _SEARCH_CACHE:
                break
            time.sleep(0.1)
    
    if not _SEARCH_CACHE:
        log_screen.warning("Search cache not ready, using universe only")
        all_symbols = [item["symbol"] for item in get_scan_list()]
    else:
        # 只筛选A股（排除指数 sh000xxx, sz399xxx）
        all_symbols = [
            sym for entry in _SEARCH_CACHE
            if not ((sym := entry[0]).startswith("sh000") or sym.startswith("sz399") or sym.startswith("sh0000"))
            and not entry[1].endswith("指数")
        ]
    
    log_screen.info("Screening %d A-share stocks...", len(all_symbols))
    
    # 第二步：批量获取实时行情（分批，每批500只）
    BATCH_SIZE = 500
    all_quotes = []
    for i in range(0, min(len(all_symbols), 3000), BATCH_SIZE):  # 最多扫描3000只
        batch = all_symbols[i:i+BATCH_SIZE]
        quotes = api_quotes(batch)
        all_quotes.extend(quotes)
        if i % 1000 == 0:
            log_data.info("Fetched %d/%d quotes...", len(all_quotes), min(len(all_symbols), 3000))
    
    # 第三步：粗筛 - 涨跌幅 + 成交额
    candidates = []
    for q in all_quotes:
        pct = q.get("change_pct", 0)
        # Pytdx 可能不返回 change_pct，需手动计算
        if pct == 0 and q.get("last_close", 0) > 0:
            pct = round((q.get("price", 0) - q.get("last_close", 0)) / q.get("last_close", 0) * 100, 2)
        
        # DEBUG: 记录异常数据（涨幅绝对值>5%或价格为0）
        if abs(pct) > 5 or q.get("price", 0) <= 0:
            log_screen.warning("[DEBUG] symbol=%s price=%s last_close=%s change_pct=%s",
                       q.get("symbol"), q.get("price"), q.get("last_close"), pct)
        
        amount_yi = q.get("amount", 0) / 1e8  # 成交额（亿）
        
        # 排除无效数据
        if q.get("price", 0) <= 0:
            continue
        # 非交易时间可能无成交量，仅当启用了需要成交量的筛选时才排除
        if q.get("volume", 0) <= 0 and (enabled_vol_ratio or enabled_vol_inc):
            continue
        
        # 涨跌幅筛选
        if enabled_change and not (change_min <= pct <= change_max):
            continue
        
        # 成交额筛选
        if enabled_amount and amount_yi < amount_min_yi:
            continue
        
        # 股价范围筛选
        if enabled_price and not (price_min <= q.get("price", 0) <= price_max):
            continue
        
        # 振幅筛选
        amp_pct = q.get("amplitude", 0) * 100  # 转为百分比
        if enabled_amplitude and amp_pct < amplitude_min:
            continue
        
        # 换手率筛选
        turnover_pct = q.get("turnover_rate", 0) * 100  # 转为百分比
        if enabled_turnover and not (turnover_min <= turnover_pct <= turnover_max):
            continue
        
        candidates.append(q)
    
    log_screen.info("After quick filter: %d candidates", len(candidates))
    
    # 第四步：精筛 - 获取日K计算量比和成交量放大
    results = []
    for q in candidates[:100]:  # 最多精筛100只
        sym = q.get("symbol", "")
        try:
            # 获取最近6天K线（今天+过去5天）
            klines = api_kline(sym, "1d", 6)
            if len(klines) < 2:
                continue
            
            today_vol = klines[-1].get("volume", 0)
            yesterday_vol = klines[-2].get("volume", 0) if len(klines) >= 2 else 0
            
            # 计算量比和成交量放大
            has_vol_data = today_vol > 0
            vol_ratio = 1.0
            vol_increasing = True
            
            if has_vol_data:
                # 计算量比：今日成交量 / 过去5日平均成交量
                if len(klines) >= 6:
                    avg_vol = sum(k.get("volume", 0) for k in klines[-6:-1]) / 5
                else:
                    avg_vol = yesterday_vol if yesterday_vol > 0 else today_vol
                vol_ratio = today_vol / avg_vol if avg_vol > 0 else 1.0
                vol_increasing = today_vol > yesterday_vol * 1.1 if yesterday_vol > 0 else True
            
            # 量比筛选（仅当有成交量数据时才生效）
            if enabled_vol_ratio and has_vol_data and vol_ratio < vol_ratio_min:
                continue
            
            # 成交量放大筛选（仅当有成交量数据时才生效）
            if enabled_vol_inc and volume_increase and has_vol_data and not vol_increasing:
                continue
            
            # 如果启用了量比或放量筛选但没有成交量数据，跳过
            if (enabled_vol_ratio or enabled_vol_inc) and not has_vol_data:
                continue
            
            # 组装结果 - 包含详细匹配条件
            actual_change = round(q.get("change_pct", 0), 2)
            if actual_change == 0 and q.get("last_close", 0) > 0:
                actual_change = round((q.get("price", 0) - q.get("last_close", 0)) / q.get("last_close", 0) * 100, 2)
            actual_vol_ratio = round(vol_ratio, 2) if has_vol_data else 0
            actual_amount_yi = round(q.get("amount", 0) / 1e8, 2)
            actual_amplitude = round(q.get("amplitude", 0) * 100, 2)
            actual_turnover = round(q.get("turnover_rate", 0) * 100, 2)
            
            # 判断具体符合哪些条件
            matched = {}
            if enabled_change:
                matched["change_pct"] = change_min <= actual_change <= change_max
            if enabled_vol_ratio and has_vol_data:
                matched["vol_ratio"] = actual_vol_ratio >= vol_ratio_min
            if enabled_vol_inc and has_vol_data and volume_increase:
                matched["vol_increase"] = vol_increasing
            if enabled_amount:
                matched["amount"] = actual_amount_yi >= amount_min_yi
            if enabled_price:
                matched["price"] = price_min <= q.get("price", 0) <= price_max
            if enabled_amplitude:
                matched["amplitude"] = actual_amplitude >= amplitude_min
            if enabled_turnover:
                matched["turnover"] = turnover_min <= actual_turnover <= turnover_max
            
            result = {
                "symbol": sym,
                "name": q.get("name", ""),
                "price": q.get("price", 0),
                "change_pct": actual_change,
                "volume_ratio": actual_vol_ratio,
                "amount_yi": actual_amount_yi,
                "turnover_est": round(today_vol / 1e4, 0) if has_vol_data else 0,
                "reason": _build_reason(actual_change, vol_ratio, vol_increasing, matched) if has_vol_data else "非交易时间",
                "matched_conditions": matched,
                "actual_values": {
                    "change_pct": actual_change,
                    "vol_ratio": actual_vol_ratio,
                    "amount_yi": actual_amount_yi,
                    "amplitude_pct": actual_amplitude,
                    "turnover_pct": actual_turnover
                }
            }
            results.append(result)
            
        except Exception as e:
            log_screen.debug("Screen %s failed: %s", sym, e)
            continue
    
    # 按成交额排序
    results.sort(key=lambda x: x.get("amount_yi", 0), reverse=True)
    
    # 数据校验：检查是否所有股票的 change_pct 相同（异常数据检测）
    if len(results) > 5:
        pcts = set(r.get("change_pct", 0) for r in results)
        if len(pcts) == 1:
            log_screen.warning("[SCREEN] 数据异常：所有 %d 只股票的涨幅均为 %.2f%%，可能行情数据有问题", len(results), list(pcts)[0])
    
    log_screen.info("Screening done: %d stocks matched", len(results))
    return results[:50]  # 最多返回50只

def _build_reason(pct, vol_ratio, vol_increasing, matched=None):
    """构建筛选原因说明 - 显示具体符合的条件"""
    reasons = []
    
    # 如果有详细的匹配条件，使用它们
    if matched:
        if matched.get("change_pct"):
            reasons.append(f"涨幅{pct:.1f}%")
        if matched.get("vol_ratio"):
            reasons.append(f"量比{vol_ratio:.1f}")
        if matched.get("vol_increase"):
            reasons.append("放量")
        if matched.get("amount"):
            reasons.append("成交额达标")
        if matched.get("price"):
            reasons.append("股价达标")
        if matched.get("amplitude"):
            reasons.append("振幅达标")
        if matched.get("turnover"):
            reasons.append("换手达标")
    else:
        # 兼容旧逻辑
        if pct >= 3:
            reasons.append(f"涨幅{pct:.1f}%")
        if vol_ratio >= 1.5:
            reasons.append(f"量比{vol_ratio:.1f}")
        elif vol_ratio >= 1:
            reasons.append("放量")
        if vol_increasing:
            reasons.append("量增")
    
    return "，".join(reasons) if reasons else "符合条件"


def _scan_one(ip, port, name="", timeout=2.0):
    """使用 TCP socket 检测服务器端口是否可达（不依赖 pytdx，避免扫描超时）"""
    try:
        import socket
        t0 = time.time()
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(timeout)
        result = sock.connect_ex((ip, port))
        sock.close()
        latency_ms = int((time.time() - t0) * 1000)
        
        if result == 0:
            # 端口可达，只用延迟判断状态（不触发 pytdx 连接，避免扫描超时）
            if latency_ms < 500:
                return {"ip": ip, "port": port, "name": name,
                        "latency_ms": latency_ms, "status": "ok"}
            else:
                return {"ip": ip, "port": port, "name": name,
                        "latency_ms": latency_ms, "status": "slow"}
        else:
            return {"ip": ip, "port": port, "name": name,
                    "latency_ms": 9999, "status": "unreachable"}
    except Exception:
        return None

def api_scan_tdx(max_workers=20, timeout=2.0):
    all_ips, seen = [], set()
    for item in _KNOWN_STOCK_IPS:
        key = (item["ip"], item["port"])
        if key not in seen:
            seen.add(key)
            all_ips.append(item)
    for h, p in TDX_SERVERS:
        key = (h, p)
        if key not in seen:
            seen.add(key)
            all_ips.append({"ip": h, "port": p, "name": "in-use"})
    results = []
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futures = {
            pool.submit(_scan_one, s["ip"], s["port"], s.get("name", ""), timeout): s
            for s in all_ips
        }
        for fut in as_completed(futures):
            try:
                r = fut.result()
                if r: results.append(r)
            except Exception:
                pass
    results.sort(key=lambda x: x["latency_ms"])
    return results

# ── HTTP Handler ─────────────────────────────────────────────────

_IP_LOCATION_CACHE: dict[str, str] = {}

def _query_ip_location(ip: str) -> str:
    """查询IP归属地（通过 pconline 接口，带缓存）"""
    if ip in ('127.0.0.1', '0.0.0.0') or ip.startswith('192.168.') or ip.startswith('10.'):
        return '本地网络'
    # 缓存命中
    if ip in _IP_LOCATION_CACHE:
        return _IP_LOCATION_CACHE[ip]
    try:
        import urllib.request
        url = f"http://whois.pconline.com.cn/ipJson.jsp?ip={ip}&json=true"
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=5) as resp:
            data = json.loads(resp.read().decode('gbk'))
            pro = data.get('pro', '')
            city = data.get('city', '')
            if pro and city:
                result = f"{pro}{city}" if pro != city else pro
            else:
                result = pro or city or ''
            _IP_LOCATION_CACHE[ip] = result
            return result
    except Exception as e:
        # 403 时缓存空结果避免反复请求
        _IP_LOCATION_CACHE[ip] = ''
        log_ip.debug("IP location query failed for %s: %s", ip, e)
        return ''


# ── NeoData 资金流向（主力/散户/大单/小单） ──────────────────────────
_NEODATA_ENDPOINT = "https://copilot.tencent.com/agenttool/v1/neodata"
_NEODATA_TOKEN_FILE = os.path.join(os.path.dirname(__file__), ".neodata_token")
_neodata_token_cache = None
_neodata_token_mtime = 0

# 导入 Token 加密模块
from token_crypto import token_crypto

# 首次启动时自动从明文迁移到加密存储
token_crypto.migrate_from_plaintext()


def _read_neodata_token():
    """读取并缓存 NeoData token（使用加密存储）"""
    global _neodata_token_cache, _neodata_token_mtime
    try:
        mtime = os.path.getmtime(_NEODATA_TOKEN_FILE)
        if _neodata_token_cache and mtime == _neodata_token_mtime:
            return _neodata_token_cache
        
        # 使用加密模块读取
        token = token_crypto.load_token()
        if token:
            _neodata_token_cache = token
            _neodata_token_mtime = mtime
        return _neodata_token_cache
    except Exception:
        return None


def _parse_money_number(text: str) -> float:
    """解析 NeoData 返回的资金数字（可能是带逗号的整数，也可能是负数）"""
    cleaned = text.replace(',', '').replace('，', '')
    try:
        return float(cleaned)
    except ValueError:
        return 0.0


def _fetch_money_flow(symbol: str) -> dict:
    """获取个股资金流向（主力/散户/大中小单分类）

    通过 NeoData API 查询，解析返回文本提取结构化数据。
    symbol 格式：pytdx 格式 (sh600519) 或 TDXQuant 格式 (600519.SH)
    """
    # 格式转换
    ts_code = symbol
    if '.' not in symbol:
        m = re.match(r'^(sh|sz)(\d{6})$', symbol)
        if m:
            ts_code = f"{m.group(2).upper()}.{m.group(1).upper()}"
    query = f"{ts_code} 今日资金流向 主力净流入 散户净流入 超大单 大单 中单 小单"

    token = _read_neodata_token()
    if not token:
        return {"error": "NeoData token not found", "available": False}

    try:
        import urllib.request
        payload = json.dumps({
            "query": query,
            "channel": "neodata",
            "sub_channel": "workbuddy",
        }).encode()
        req = urllib.request.Request(
            _NEODATA_ENDPOINT,
            data=payload,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {token}",
            },
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            result = json.loads(resp.read().decode())

        # 提取 apiRecall 中的资金流向文本
        api_data = result.get("data", {}).get("apiData", {})
        recalls = api_data.get("apiRecall", [])
        content = ""
        for item in recalls:
            if "资金流向" in item.get("type", ""):
                content = item.get("content", "")
                break

        if not content:
            return {"error": "no money flow data in response", "available": False}

        # ★ debug：打印 NeoData 返回的原始文本，方便排查解析问题
        log_data.info("NeoData money flow raw content for %s: %s", symbol, content)

        # 正则解析各字段（兼容全角/半角冒号、空格等格式）
        # ★ 注意：必须加边界或负向断言，防止"主力流入"误匹配"主力净流入"
        def extract(pattern):
            m = re.search(pattern, content)
            val = _parse_money_number(m.group(1)) if m else None
            return val

        # 主力：优先用流入-流出计算净流入；若只有净流入字段则直接使用
        # 用 (?<!\d) 防止数字后紧接匹配，用边界防止"净流入"被误匹配
        main_in     = extract(r'(?<!净)主力流入[：:\s]*([\d,\-]+)\s*元')
        main_out    = extract(r'(?<!净)主力流出[：:\s]*([\d,\-]+)\s*元')
        main_net_direct = extract(r'主力净流入[：:\s]*([\d,\-]+)\s*元')
        main_net    = (main_net_direct if main_net_direct is not None
                       else (main_in or 0) - (main_out or 0))
        main_in_pct  = extract(r'(?<!净)主力流入[\s\S]*?占比[：:]\s*([\d.\-]+)\s*%')
        main_out_pct = extract(r'(?<!净)主力流出[\s\S]*?占比[：:]\s*([\d.\-]+)\s*%')

        # 散户：同样逻辑
        retail_in     = extract(r'(?<!净)散户流入[：:\s]*([\d,\-]+)\s*元')
        retail_out    = extract(r'(?<!净)散户流出[：:\s]*([\d,\-]+)\s*元')
        retail_net_direct = extract(r'散户净流入[：:\s]*([\d,\-]+)\s*元')
        retail_net    = (retail_net_direct if retail_net_direct is not None
                          else (retail_in or 0) - (retail_out or 0))
        retail_in_pct  = extract(r'(?<!净)散户流入[\s\S]*?占比[：:]\s*([\d.\-]+)\s*%')
        retail_out_pct = extract(r'(?<!净)散户流出[\s\S]*?占比[：:]\s*([\d.\-]+)\s*%')

        # 大中小单
        elg_in  = extract(r'超大单流入[：:\s]*([\d,\-]+)\s*元')
        elg_out = extract(r'超大单流出[：:\s]*([\d,\-]+)\s*元')
        lg_in   = extract(r'(?<!超)大单流入[：:\s]*([\d,\-]+)\s*元')
        lg_out  = extract(r'(?<!超)大单流出[：:\s]*([\d,\-]+)\s*元')
        md_in   = extract(r'中单流入[：:\s]*([\d,\-]+)\s*元')
        md_out  = extract(r'中单流出[：:\s]*([\d,\-]+)\s*元')
        sm_in   = extract(r'小单流入[：:\s]*([\d,\-]+)\s*元')
        sm_out  = extract(r'小单流出[：:\s]*([\d,\-]+)\s*元')

        md_net = (md_in or 0) - (md_out or 0)
        sm_net = (sm_in or 0) - (sm_out or 0)

        # ★ debug：打印每个字段的解析结果
        log_data.info(
            "Money flow parse result for %s: main_in=%.0f main_out=%.0f main_net=%.0f | "
            "retail_in=%.0f retail_out=%.0f retail_net=%.0f | "
            "elg_in=%.0f lg_in=%.0f md_net=%.0f sm_net=%.0f",
            symbol,
            main_in or 0, main_out or 0, main_net,
            retail_in or 0, retail_out or 0, retail_net,
            elg_in or 0, lg_in or 0, md_net, sm_net,
        )

        return {
            "available": True,
            "symbol": ts_code,
            "main_net": main_net,        # 主力净流入 (元)
            "main_in": main_in,          # 主力流入 (元)
            "main_out": main_out,        # 主力流出 (元)
            "main_in_pct": main_in_pct,  # 主力流入占比 (%)
            "main_out_pct": main_out_pct,# 主力流出占比 (%)
            "retail_net": retail_net,    # 散户净流入 (元)
            "retail_in": retail_in,      # 散户流入 (元)
            "retail_out": retail_out,    # 散户流出 (元)
            "retail_in_pct": retail_in_pct,
            "retail_out_pct": retail_out_pct,
            "elg_in": elg_in,            # 超大单流入 (元)
            "lg_in": lg_in,              # 大单流入 (元)
            "md_net": md_net,            # 中单净流入 (元)
            "sm_net": sm_net,            # 小单净流入 (元)
        }
    except Exception as e:
        log_data.error("NeoData money flow query failed for %s: %s", symbol, e)
        return {"error": str(e), "available": False}

# ── 企业微信Webhook推送 ─────────────────────────────────────────────
def api_webhook_send(webhook_url: str, msg: str) -> dict:
    """推送消息到企业微信webhook"""
    if not webhook_url:
        return {"error": "webhook url empty"}
    
    # 构造消息体（文本类型）
    payload = {
        "msgtype": "text",
        "text": {
            "content": msg
        }
    }
    
    try:
        data = json.dumps(payload).encode('utf-8')
        req = urllib.request.Request(
            webhook_url,
            data=data,
            headers={"Content-Type": "application/json"}
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            result = json.loads(resp.read().decode('utf-8'))
            if result.get("errcode") == 0:
                log_data.info("✅ Webhook推送成功")
                return {"status": "ok"}
            else:
                log_data.warning("⚠️ Webhook推送失败: %s", result)
                return {"error": result}
    except Exception as e:
        log_data.error("Webhook推送异常: %s", e)
        return {"error": str(e)}

class Handler(http.server.BaseHTTPRequestHandler):
    def handle(self):
        """重写 handle()，包裹 tdx_connection() 上下文管理器。
        所有 do_GET / do_POST / do_OPTIONS 内部 _get_tdx() 自动使用池连接。
        """
        with tdx_connection():
            super().handle()

    def log_message(self, fmt, *args): pass

    def send_json(self, data):
        try:
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(data.encode("utf-8") if isinstance(data, str) else data)
        except BrokenPipeError:
            # 客户端断开连接，正常情况
            pass
        except ConnectionResetError:
            # 连接被重置，正常情况
            pass
        except Exception as e:
            log_http.error("[HTTP] 发送响应失败: %s", e)

    def _read_body(self):
        length = int(self.headers.get('Content-Length', 0))
        return self.rfile.read(length) if length > 0 else b''

    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_GET(self):
        try:
            parsed = urllib.parse.urlparse(self.path)
            path, qs = parsed.path, urllib.parse.parse_qs(parsed.query)
            # DEBUG: 记录每个 HTTP 请求（便于调试面板追踪）
            qs_summary = {k: v[0] for k, v in list(qs.items())[:5]}  # 只取前5个参数避免刷屏
            log_http.debug("GET %s %s", path, qs_summary)
        except Exception:
            return

        try:
            # ── 计时开始（用于性能监控）──
            _t0 = time.time()

            # 使用路由表分发（优先匹配）
            handler = ROUTE_TABLE.get(path)
            if handler:
                handler(self, path, qs)
                return
            
            # ── 路由表未匹配 → 404 ──
            self.send_response(404)
            self.end_headers()
        except Exception as e:
            log_http.error("GET error %s: %s", path, e)

    def do_POST(self):
        try:
            parsed = urllib.parse.urlparse(self.path)
            path, qs = parsed.path, urllib.parse.parse_qs(parsed.query)
        except Exception:
            return

        try:
            _t0 = time.time()
            body = self._read_body()
            data = json.loads(body) if body else {}
            log_http.debug("POST %s keys=%s", path, list(data.keys())[:8])

            # 使用 POST 路由表分发
            from routes import POST_ROUTE_TABLE
            handler_fn = POST_ROUTE_TABLE.get(path)
            if handler_fn:
                handler_fn(self, path, data)
                return

            # ── 路由表未匹配 → 404 ──
            self.send_response(404)
            self.end_headers()
            # DEBUG: 请求耗时
            _ms = (time.time() - _t0) * 1000
            if _ms > 500:
                log_http.warning("SLOW POST %s %.0fms", path, _ms)
            elif _ms > 100:
                log_http.debug("POST %s done %.0fms", path, _ms)
        except Exception as e:
            log_http.error("POST error %s: %s", path, e)

# ═══════════════════════════════════════════════════════════════════════════
#  v8.26 WebSocket 实时信号推送
# ═══════════════════════════════════════════════════════════════════════════
import asyncio  # 现在引用的是已被锁定到 sys.modules 的标准库 asyncio
import copy
from typing import Set, Dict, Any, Optional

# 尝试导入 websockets
try:
    import websockets as ws_lib
    _WS_AVAILABLE = True
except ImportError:
    ws_lib = None
    _WS_AVAILABLE = False

log_ws = logging.getLogger("rts.ws")
if not _WS_AVAILABLE:
    log_ws.warning("websockets module not available, WebSocket disabled")

class SignalBroadcaster:
    """WebSocket 信号广播器 - 单例模式"""
    _instance = None
    _lock = threading.Lock()
    
    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._initialized = False
        return cls._instance
    
    def __init__(self):
        if self._initialized:
            return
        self._initialized = True
        # 类型注解: websockets 不可用时用 Any
        self._clients: Set = set()
        self._server = None
        self._task = None
        self._ws_port = PORT + 1  # WebSocket 端口 = HTTP 端口 + 1
        self._latest_signals: Dict[str, List[Dict]] = {}  # 最新信号缓存 {symbol: signals}
        self._pending_signals: List[Dict] = []  # 待广播的新信号
        self._lock = threading.Lock()
        self._enabled = _WS_AVAILABLE
        self._loop = None  # 主事件循环引用，由 _start_server 设置
        log_ws.info("SignalBroadcaster initialized, WS port=%d, enabled=%s", self._ws_port, self._enabled)
    
    async def _ws_handler(self, websocket):
        """WebSocket 连接处理（带完整异常捕获）- websockets 16.0 签名"""
        client_id = id(websocket)
        try:
            with self._lock:
                self._clients.add(websocket)
            log_ws.info("WS client connected: %s (total=%d)", client_id, len(self._clients))
            
            # 发送当前缓存的最新信号
            with self._lock:
                for symbol, signals in self._latest_signals.items():
                    try:
                        await websocket.send(json.dumps({
                            "type": "snapshot",
                            "symbol": symbol,
                            "signals": signals,
                            "count": len(signals),
                        }, ensure_ascii=False))
                    except Exception as e:
                        log_ws.warning("WS snapshot send failed for %s: %s", symbol, e)
            
            # 消息处理循环
            async for msg in websocket:
                try:
                    data = json.loads(msg)
                    cmd = data.get("cmd", "")
                    
                    if cmd == "subscribe":
                        symbols = data.get("symbols", [])
                        log_ws.debug("WS subscribe: %s", symbols)
                        await websocket.send(json.dumps({
                            "type": "subscribed",
                            "symbols": symbols,
                        }, ensure_ascii=False))
                    elif cmd == "ping":
                        await websocket.send(json.dumps({"type": "pong"}, ensure_ascii=False))
                    elif cmd == "state_sync":
                        state = data.get("state", {})
                        _frontend_state.update(state)
                        # 自动补全时间戳
                        _frontend_state["_updatedAt"] = time.time()
                except json.JSONDecodeError:
                    pass
                except Exception as e:
                    log_ws.error("WS message handler error: %s", e)
        except ws_lib.ConnectionClosed:
            log_ws.info("WS client connection closed")
        except AttributeError as e:
            if "ConnectionClosed" in str(e):
                log_ws.info("WS client connection closed (v16 compat)")
            else:
                log_ws.warning("WS handler AttributeError: %s", e)
        except Exception as e:
            import traceback
            log_ws.error("WS handler fatal error (1011): %s\n%s", e, traceback.format_exc())
        finally:
            with self._lock:
                self._clients.discard(websocket)
            log_ws.info("WS client disconnected: %s (total=%d)", client_id, len(self._clients))
    
    async def _start_server(self):
        """启动 WebSocket 服务器"""
        from websockets.http11 import Response as _WSResponse
        try:
            self._loop = asyncio.get_running_loop()  # 保存主事件循环引用（用于 run_coroutine_threadsafe）
            # ── v16 签名: process_request(connection, request) → Response|None ──
            # 1) 返回 None     → 放行，继续 WebSocket 握手
            # 2) 返回 Response → 拒绝请求，发送 HTTP 响应后关闭连接（优雅路径，不报 ERROR）
            async def _safe_process_request(connection, request):
                """拦截非 WebSocket 请求，优雅拒绝避免 'opening handshake failed' 日志"""
                try:
                    remote = connection.remote_address
                    origin = request.headers.get("Origin", "N/A")
                    log_ws.debug("WS handshake from %s path=%s origin=%s",
                                 remote, request.path, origin)
                    # 检查 Upgrade / Connection 头是否为 WebSocket 升级请求
                    upgrade = ",".join(request.headers.get_all("Upgrade") or [])
                    conn_hdr = ",".join(request.headers.get_all("Connection") or [])
                    is_ws = "websocket" in upgrade.lower() and "upgrade" in conn_hdr.lower()
                    if not is_ws:
                        log_ws.info("Non-WS request from %s (path=%s) → 426 Upgrade Required",
                                    remote, request.path)
                        return _WSResponse(426, "Upgrade Required",
                                           {"Upgrade": "websocket", "Connection": "Upgrade"},
                                           b"WebSocket upgrade is required.\n")
                    return None  # 放行
                except Exception as e:
                    # 即使解析异常也不允许放行，否则走 accept() 会触发 ERROR 日志
                    log_ws.warning("ProcessRequest error from %s: %s",
                                   getattr(connection, 'remote_address', '?'), e)
                    return _WSResponse(400, "Bad Request",
                                       {"Connection": "close"},
                                       b"Invalid request.\n")
            
            async with ws_lib.serve(
                self._ws_handler,
                "127.0.0.1",
                self._ws_port,
                origins=None,
                max_size=5_000_000,
                process_request=_safe_process_request,
            ):
                log_ws.info("WebSocket server started on ws://127.0.0.1:%d", self._ws_port)
                await asyncio.Future()  # 永远运行
        except Exception as e:
            log_ws.error("WebSocket server error: %s", e, exc_info=True)
    
    def start(self):
        """在后台线程中启动 WebSocket 服务器"""
        if not _WS_AVAILABLE:
            log_ws.info("WebSocket server disabled (websockets module not available)")
            return
        
        def run_loop():
            try:
                # 直接使用标准库 asyncio（已在文件顶部用别名导入）
                log_ws.info("WS: asyncio file=%s", getattr(asyncio, '__file__', 'N/A'))
                log_ws.info("WS: hasattr new_event_loop=%s", hasattr(asyncio, 'new_event_loop'))
                
                try:
                    loop = asyncio.new_event_loop()
                except (AttributeError, TypeError) as e:
                    log_ws.info("WS: new_event_loop failed: %s", e)
                    try:
                        loop = asyncio.get_event_loop()
                    except (AttributeError, RuntimeError) as e2:
                        log_ws.info("WS: get_event_loop failed: %s", e2)
                        sel = selectors.SelectSelector()
                        if hasattr(asyncio, 'SelectorEventLoop'):
                            loop = asyncio.SelectorEventLoop(sel)
                            log_ws.info("WS: Created SelectorEventLoop")
                        elif hasattr(asyncio, 'ProactorEventLoop'):
                            loop = asyncio.ProactorEventLoop()
                            log_ws.info("WS: Created ProactorEventLoop")
                        else:
                            log_ws.error("WS: No event loop available")
                            raise RuntimeError("Cannot create event loop")
                asyncio.set_event_loop(loop)
                try:
                    loop.run_until_complete(self._start_server())
                finally:
                    loop.close()
            except Exception as e:
                log_ws.error("WebSocket loop error: %s", e)
            except Exception as e:
                log_ws.error("WebSocket loop error: %s", e)
        
        thread = threading.Thread(target=run_loop, daemon=True, name="ws-server")
        thread.start()
        log_ws.info("WebSocket server thread started")
    
    def update_signals(self, symbol: str, signals: List[Dict]):
        """更新某只股票的信号并广播给所有客户端"""
        with self._lock:
            # 更新缓存
            self._latest_signals[symbol] = copy.deepcopy(signals)
            
            # 添加到待广播队列
            for sig in signals:
                self._pending_signals.append({
                    "type": "signal",
                    "symbol": symbol,
                    "signal": sig,
                    "timestamp": time.time(),
                })
    
    def broadcast_resonance(self, symbol: str, resonance_signals: List[Dict]):
        """广播共振信号"""
        if not resonance_signals:
            return
        
        with self._lock:
            # 更新缓存（限制每个 symbol 最多 200 条）
            if symbol not in self._latest_signals:
                self._latest_signals[symbol] = []
            existing = self._latest_signals[symbol]
            existing.extend(copy.deepcopy(resonance_signals))
            if len(existing) > 200:
                self._latest_signals[symbol] = existing[-200:]
        
        # ── 在主事件循环中执行广播（asyncio.run_coroutine_threadsafe 是线程安全的） ──
        async def _do_broadcast():
            """在 WS 主事件循环中执行实际的 client.send()"""
            with self._lock:
                clients = list(self._clients)
            if not clients:
                return
            msg = json.dumps({
                "type": "resonance",
                "symbol": symbol,
                "signals": resonance_signals,
                "count": len(resonance_signals),
                "timestamp": time.time(),
            }, ensure_ascii=False)
            
            disconnected = set()
            for client in clients:
                try:
                    await client.send(msg)
                except Exception:
                    disconnected.add(client)
            
            # 清理断开的客户端
            if disconnected:
                with self._lock:
                    for client in disconnected:
                        self._clients.discard(client)
        
        if self._loop is not None and self._loop.is_running():
            asyncio.run_coroutine_threadsafe(_do_broadcast(), self._loop)

    def broadcast_event(self, event_type: str, data: dict = None):
        """广播轻量系统事件（不承载信号数据，仅用于触发前端补偿）"""
        async def _do_broadcast():
            with self._lock:
                clients = list(self._clients)
            if not clients:
                return
            msg = json.dumps({
                "type": event_type,
                **(data or {}),
                "timestamp": time.time(),
            }, ensure_ascii=False)
            disconnected = set()
            for client in clients:
                try:
                    await client.send(msg)
                except Exception:
                    disconnected.add(client)
            if disconnected:
                with self._lock:
                    for client in disconnected:
                        self._clients.discard(client)
        
        if self._loop is not None and self._loop.is_running():
            asyncio.run_coroutine_threadsafe(_do_broadcast(), self._loop)

# 全局广播器实例
_broadcaster: Optional[Any] = None
_frontend_state: dict = {
    "activeSymbol": "",
    "selectedPeriod": "15m",
    "backendMode": "incremental",
    "fuquanEnabled": True,
    "resonancePeriods": ["1m","5m","15m","30m","60m","1d","1w","1M"],
    "cooldownSame": 5,
    "cooldownOpp": 3,
    "webhookUrl": "",
    "signalLogCount": 0,
    "connectionStatus": "connected",
    "serverName": "",
    "lastAction": "",
    "lastActionResult": "",
}  # AI 可见的前端状态快照，由前端 WS 上报

def get_broadcaster():
    """获取广播器实例"""
    global _broadcaster
    if _broadcaster is None:
        _broadcaster = SignalBroadcaster()
        _broadcaster.start()
    return _broadcaster

# ── 启动 ────────────────────────────────────────────────────────
if __name__ == "__main__":
    _load_servers()  # 恢复持久化的服务器列表和当前索引
    
    # 初始化扫描列表：优先从磁盘恢复，其次使用默认列表
    disk_list = _load_scan_list_from_disk()
    if not disk_list:
        log_tdx.info("No persisted scan list found, using default %d stocks", len(_DEFAULT_SCAN_LIST))
        disk_list = _DEFAULT_SCAN_LIST
        _save_scan_list_to_disk(disk_list)
    set_scan_list(disk_list)
    
    log_tdx.info("Starting Data Server on http://127.0.0.1:%d (Pytdx only)", PORT)
    log_tdx.info("SCAN_PERIODS=%s scan_stocks=%d history_maxlen=%d",
                 _SCAN_PERIODS, len(get_scan_list()), _signal_history.maxlen)
    
    # ── 初始化连接池 ────────────────────────────────────────────
    _tdx_pool = TdxConnectionPool(
        servers=TDX_SERVERS,
        max_size=8,           # 最多8个并发连接
        health_interval=30,   # 30秒健康检查
    )
    _tdx_pool.start_health_check()
    log_tdx.info("TDX connection pool initialized (max_size=%d)", _tdx_pool.max_size)
    
    # 启动 WebSocket 实时推送服务
    get_broadcaster()
    if _WS_AVAILABLE:
        log_tdx.info("WebSocket 实时推送已启动 (ws://127.0.0.1:%d)", PORT + 1)

    # 启动数据源健康检查后台线程（Pytdx 心跳，30s 间隔）
    _start_datasource_health_check()
    # 先加载磁盘搜索缓存（即使 pytdx 不可用也能搜索）
    _load_search_cache_from_disk()
    # 后台异步刷新搜索缓存（从 pytdx 拉取最新股票列表）
    _build_cache_async()
    # 启动后立即预热连接池（后台线程，不阻塞 HTTP 服务启动）
    def _warmup_pool():
        """预热连接池：先快速获取任意可用连接，再后台补充到目标数量"""
        try:
            t0 = time.time()
            # Phase 1: 快速获取第一个连接（return_early=True 使得扫到 1 个就停）
            acquired = _tdx_pool.probe(return_early=True)
            elapsed = time.time() - t0
            # 一旦有连接就设置全局 _tdx，让前端请求立即可用
            if acquired > 0 or _tdx_pool.healthy:
                conn = _tdx_pool.acquire(timeout=3.0)
                if conn is not None:
                    global _tdx, _tdx_pool_conn
                    with _tdx_lock:
                        if _tdx_pool_conn is not None:
                            _tdx_pool.release(_tdx_pool_conn)
                        _tdx_pool_conn = conn
                        _tdx = conn.api
                    _pytdx_healthy = True
                    log_tdx.info("✅ Pool warmup OK (%d connections, %.1fs), server ready",
                                 acquired, elapsed)
                else:
                    log_tdx.info("⏳ Warmup partial: %d connections found but acquire failed (%.1fs)",
                                 acquired, elapsed)
                # Phase 2: 后台继续补充到目标连接数（不阻塞）
                if acquired < _tdx_pool.TARGET_POOL_SIZE:
                    threading.Thread(target=lambda: _tdx_pool.probe(return_early=False),
                                     daemon=True, name="pool-fill").start()
            else:
                log_tdx.warning("⚠️ Pool warmup: no connections in %.1fs, will retry on first request", elapsed)
        except Exception as e:
            log_tdx.warning("⚠️ Pool warmup error: %s", e)
    threading.Thread(target=_warmup_pool, daemon=True, name="pool-warmup").start()
    # 后台全量信号扫描线程（daemon 线程，随主进程退出）
    threading.Thread(target=_background_signal_scanner, daemon=True, name="signal-scanner").start()
    # 长周期(1d/1w/1M)独立扫描线程
    threading.Thread(target=_long_period_scanner, daemon=True, name="long-period-scanner").start()
    # ThreadingHTTPServer: 多线程处理，避免单个慢请求（pytdx 超时等）卡死整个服务
    # 带 SO_REUSEADDR + 端口偏移的重启安全绑定
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    bound_port = None
    for port in range(PORT, PORT + 3):
        try:
            sock.bind(('127.0.0.1', port))
            bound_port = port
            break
        except OSError as e:
            log.warning("Port %d bind failed: %s", port, e)
    if bound_port is None:
        log.error("CRITICAL: All ports %d-%d occupied, RTS data server cannot start", PORT, PORT + 2)
        sys.exit(1)
    server = http.server.ThreadingHTTPServer(('127.0.0.1', bound_port), Handler, bind_and_activate=False)
    server.socket.close()
    server.socket = sock
    server.server_address = ('127.0.0.1', bound_port)
    server.server_activate()
    server.timeout = 5
    log.info("Server ready (threaded), PID=%d", os.getpid())
    sys.stdout.flush()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        log.info("Shutting down...")
        if _tdx_pool is not None:
            _tdx_pool.shutdown()
            log_tdx.info("Connection pool shut down")
        server.shutdown()
