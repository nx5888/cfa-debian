# -*- coding: utf-8 -*-
"""TDXQuant Bridge — 通达信官方量化接口封装

作为 data_server.py 的补充数据源，提供 pytdx 无法覆盖的能力：
  - K线含 Amount（成交额）和复权因子
  - 前复权/后复权 K线
  - 586+ 板块列表 + 成分股
  - 28字段市场快照（均价、涨幅历史等）

架构：pytdx 主数据源（直连券商服务器，零依赖）
      TDXQuant 补充数据源（需通达信客户端运行，仅 Windows）
"""

import os, sys, json, logging, threading, subprocess, time
from datetime import datetime

log = logging.getLogger(__name__)

# ── 配置 ────────────────────────────────────────────────────
# 配置文件：~/.rts/tdx_path.json（与 Rust 端共用）
_TDX_CONFIG_FILE = os.path.join(os.path.expanduser("~"), ".rts", "tdx_path.json")

def _load_tdxquant_home():
    """从配置文件读取通达信客户端路径，取所在目录作为 TDXQUANT_HOME。
    配置文件格式：{"path": "D:\\new_tdx_mock\\TdxW.exe"}
    失败则回退到默认路径。
    """
    default = r"D:\new_tdx_mock"
    try:
        if os.path.exists(_TDX_CONFIG_FILE):
            with open(_TDX_CONFIG_FILE, 'r', encoding='utf-8') as f:
                cfg = json.load(f)
            p = cfg.get("path", "")
            if p and os.path.exists(p):
                home = os.path.dirname(p)
                log.info("[TDXQuant] 使用配置文件路径: %s", home)
                return home
            else:
                log.warning("[TDXQuant] 配置文件中的路径无效: %s，使用默认路径", p)
    except Exception as e:
        log.warning("[TDXQuant] 读取配置文件失败: %s，使用默认路径", e)
    log.info("[TDXQuant] 使用默认路径: %s", default)
    return default

TDXQUANT_HOME = _load_tdxquant_home()
TDXQUANT_PYPLUGINS = os.path.join(TDXQUANT_HOME, "PYPlugins")

# tqcenter.py 类名
_TQ_CLASS_NAME = "tq"

# ── 内部状态 ────────────────────────────────────────────────
_tq = None           # tdxdata 类引用
_initialized = False
_init_lock = threading.Lock()
_init_error = ""

def _ensure_path():
    """确保 tqcenter.py 在 sys.path 中"""
    user_dir = os.path.join(TDXQUANT_PYPLUGINS, "user")
    if os.path.isfile(os.path.join(user_dir, "tqcenter.py")):
        if user_dir not in sys.path:
            sys.path.insert(0, user_dir)
        return True
    return False


def initialize():
    """初始化 TDXQuant 连接（线程安全，幂等）

    Returns:
        bool: 是否初始化成功
    """
    global _tq, _initialized, _init_error

    with _init_lock:
        if _initialized and _tq is not None:
            return True

        try:
            if not _ensure_path():
                _init_error = f"tqcenter.py not found in {TDXQUANT_PYPLUGINS}"
                log.warning("TDXQuant init failed: %s", _init_error)
                return False

            # 先检查 DLL 是否存在
            dll_path = os.path.join(TDXQUANT_HOME, "PYPlugins", "TPythClient.dll")
            if not os.path.isfile(dll_path):
                _init_error = f"TPythClient.dll not found at {dll_path}"
                log.warning("TDXQuant init failed: %s", _init_error)
                return False

            # 延迟 import，避免在没有通达信时启动报错
            from tqcenter import tq
            _tq = tq
            
            # tq.initialize() 是类方法，会设置 cls._connection_path（类属性）
            # 不能用 tq._connection_path = xxx + tq._auto_initialize()
            # 因为 _auto_initialize 里读的是 cls._connection_path（类属性），实例属性无效
            user_dir = os.path.join(TDXQUANT_PYPLUGINS, "user")
            dll_path = os.path.join(TDXQUANT_HOME, "PYPlugins", "TPythClient.dll")
            try:
                tq.initialize(user_dir, dll_path)
            except Exception as e:
                _init_error = f"tq.initialize failed: {e}"
                _initialized = False
                log.warning("TDXQuant init failed: %s (path=%s, dll=%s)",
                          e, user_dir, dll_path)
                return False
            
            # 检查初始化是否真正成功
            if not tq._initialized or tq.run_id < 0:
                _init_error = f"init not confirmed (initialized={tq._initialized}, run_id={tq.run_id})"
                _initialized = False
                log.warning("TDXQuant init failed: %s", _init_error)
                return False

            _initialized = True
            _init_error = ""
            log.info("TDXQuant initialized OK, path=%s, run_id=%d", user_dir, tq.run_id)
            return True

        except Exception as e:
            _init_error = str(e)
            _initialized = False
            log.warning("TDXQuant init failed: %s", e)
            return False


def _mark_disconnected():
    """标记 TDXQuant 连接已断开，下次调用时会重新初始化"""
    global _initialized, _init_error
    _initialized = False
    _init_error = "connection lost"


# ── TDX 进程存活监控 ──────────────────────────────────────────
_tdx_monitor_started = False

def _check_tdx_process_alive():
    """检查通达信客户端进程是否还在运行（仅 Windows）
    
    Returns:
        True = TdxW.exe 正在运行 / 检查失败（保守策略）
        False = TdxW.exe 不在运行
    """
    try:
        result = subprocess.run(
            ['tasklist', '/FI', 'IMAGENAME eq TdxW.exe', '/NH'],
            capture_output=True, text=True,
            creationflags=0x08000000,  # CREATE_NO_WINDOW
            timeout=5,
            encoding='utf-8',
            errors='replace',
        )
        alive = 'TdxW.exe' in result.stdout
        return alive
    except Exception as e:
        log.debug("TDX process check failed: %s", e)
        return True  # 检查失败时保守返回 True，不误报断开

def _tdx_monitor_thread():
    """后台线程：定期检查通达信进程是否存活
    
    当 _initialized=True 但 TdxW.exe 已退出时，主动标记断开，
    解决"关闭通达信后状态长期不更新"的问题。
    """
    while True:
        time.sleep(15)  # 每15秒检查一次
        if _initialized and not _check_tdx_process_alive():
            log.info("[TDXQuant Monitor] TdxW.exe not running, marking disconnected")
            _mark_disconnected()

def start_tdx_monitor():
    """启动 TDX 进程监控后台线程（幂等，仅启动一次）"""
    global _tdx_monitor_started
    if _tdx_monitor_started:
        return
    _tdx_monitor_started = True
    t = threading.Thread(target=_tdx_monitor_thread, daemon=True, name="tdx-monitor")
    t.start()
    log.info("[TDXQuant Monitor] Started (interval=15s)")


def is_available():
    """检查 TDXQuant 是否可用"""
    if _initialized:
        return True
    # 尝试快速初始化
    return initialize()


def get_error():
    """获取初始化错误信息"""
    return _init_error


# ── symbol 格式转换 ─────────────────────────────────────────
# pytdx 内部格式: sh600519, sz000001
# TDXQuant 格式:   600519.SH, 000001.SZ

def symbol_to_tq(internal: str) -> str:
    """pytdx 内部格式 → TDXQuant 格式"""
    s = internal.lower().strip()
    if s.startswith("sh"):
        return s[2:].upper() + ".SH"
    elif s.startswith("sz"):
        return s[2:].upper() + ".SZ"
    elif s.startswith("bj"):
        return s[2:].upper() + ".BJ"
    return internal.upper()

def symbol_from_tq(tq_symbol: str) -> str:
    """TDXQuant 格式 → pytdx 内部格式"""
    s = str(tq_symbol).upper().strip()
    if s.endswith(".SH"):
        return "sh" + s[:-3].lower()
    elif s.endswith(".SZ"):
        return "sz" + s[:-3].lower()
    elif s.endswith(".BJ"):
        return "bj" + s[:-3].lower()
    return s.lower()


# ── 数据获取函数 ────────────────────────────────────────────

def get_kline(symbols, period="1d", count=500, dividend_type="none",
              start_time="", end_time=""):
    """获取 K 线数据（含 Amount + 复权）

    Args:
        symbols: list of pytdx internal format, e.g. ["sh600519", "sz000001"]
        period: "1m", "5m", "15m", "30m", "1h", "1d", "1w", "1mon"
        count: 返回条数，-1 表示用 start_time/end_time
        dividend_type: "none"(不复权), "front"(前复权), "back"(后复权)
        start_time: "20260101" 格式
        end_time: "20260425" 格式

    Returns:
        dict: {symbol: [bar_dict, ...]}  或  {"error": "..."}
    """
    if not is_available():
        return {"error": f"TDXQuant not available: {_init_error}"}

    try:
        tq_symbols = [symbol_to_tq(s) for s in symbols]
        log.info("TDXQuant get_market_data: %s %s count=%d div=%s",
                 tq_symbols, period, count, dividend_type)

        result = _tq.get_market_data(
            stock_list=tq_symbols,
            period=period,
            count=count,
            dividend_type=dividend_type,
            start_time=start_time,
            end_time=end_time,
        )

        if isinstance(result, dict) and result.get("error"):
            return result

        # result 格式: {field_name: DataFrame}
        # DataFrame 的 columns 是股票代码(600519.SH), index 是日期
        if not result or not isinstance(result, dict):
            return {"error": "empty result from TDXQuant"}

        # 转换为统一格式: {symbol: [bar, ...]}
        output = {}
        # 查找 Open 字段获取 index (dates)
        dates = None
        for key, val in result.items():
            if isinstance(val, dict):
                pass
            elif hasattr(val, 'index'):
                dates = [str(d) for d in val.index]
                break

        if dates is None:
            return {"error": "no date index found in TDXQuant result"}

        # 提取每只股票的数据
        for tq_sym in tq_symbols:
            internal_sym = symbol_from_tq(tq_sym)
            bars = []

            for i, dt in enumerate(dates):
                bar = {"date": dt}
                for field_name, df in result.items():
                    if hasattr(df, 'columns') and tq_sym in df.columns:
                        val = df.iloc[i][tq_sym] if i < len(df) else None
                        bar[field_name] = float(val) if val is not None else 0.0
                if bar.get("Close", 0) > 0 or bar.get("close", 0) > 0:
                    bars.append(bar)
            output[internal_sym] = bars

        log.info("TDXQuant kline returned %d symbols", len(output))
        return output

    except Exception as e:
        err_msg = str(e)
        if '初始化' in err_msg or 'initialize' in err_msg.lower() or '连接' in err_msg:
            _mark_disconnected()
        log.warning("TDXQuant get_kline failed: %s", e)
        return {"error": str(e)}


def get_snapshot(symbol):
    """获取市场快照（28+字段）

    Args:
        symbol: pytdx internal format, e.g. "sh600519"

    Returns:
        dict or {"error": "..."}
    """
    if not is_available():
        return {"error": f"TDXQuant not available: {_init_error}"}

    try:
        tq_sym = symbol_to_tq(symbol)
        result = _tq.get_market_snapshot(stock_code=tq_sym)

        if not result:
            return {"error": "empty snapshot from TDXQuant"}

        log.info("TDXQuant snapshot %s: %d fields", tq_sym, len(result))
        return result

    except Exception as e:
        err_msg = str(e)
        if '初始化' in err_msg or 'initialize' in err_msg.lower() or '连接' in err_msg:
            _mark_disconnected()
        log.warning("TDXQuant get_snapshot failed: %s", e)
        return {"error": str(e)}


def get_sector_list(list_type=0):
    """获取板块列表

    Args:
        list_type: 0=全部, 1=行业, 2=概念, 3=地区

    Returns:
        list of dict or {"error": "..."}
    """
    if not is_available():
        return {"error": f"TDXQuant not available: {_init_error}"}

    try:
        result = _tq.get_sector_list(list_type=list_type)
        if not result:
            return []
        log.info("TDXQuant sector_list: %d sectors", len(result))
        return result

    except Exception as e:
        err_msg = str(e)
        if '初始化' in err_msg or 'initialize' in err_msg.lower() or '连接' in err_msg:
            _mark_disconnected()
        log.warning("TDXQuant get_sector_list failed: %s", e)
        return {"error": str(e)}


def get_sector_stocks(block_code, block_type=0):
    """获取板块成分股

    Args:
        block_code: 板块代码
        block_type: 0=默认, 1=通达信板块, 2=期货板块

    Returns:
        list of dict or {"error": "..."}
    """
    if not is_available():
        return {"error": f"TDXQuant not available: {_init_error}"}

    try:
        result = _tq.get_stock_list_in_sector(
            block_code=block_code,
            block_type=block_type,
        )
        if not result:
            return []
        log.info("TDXQuant sector_stocks %s: %d stocks", block_code, len(result))
        return result

    except Exception as e:
        err_msg = str(e)
        if '初始化' in err_msg or 'initialize' in err_msg.lower() or '连接' in err_msg:
            _mark_disconnected()
        log.warning("TDXQuant get_sector_stocks failed: %s", e)
        return {"error": str(e)}


def get_stock_info(symbol):
    """获取股票基础信息（财务数据）

    Args:
        symbol: pytdx internal format

    Returns:
        dict or {"error": "..."}
    """
    if not is_available():
        return {"error": f"TDXQuant not available: {_init_error}"}

    try:
        tq_sym = symbol_to_tq(symbol)
        result = _tq.get_stock_info(stock_code=tq_sym)
        if not result:
            return {}
        log.info("TDXQuant stock_info %s: %d fields", tq_sym, len(result))
        return result

    except Exception as e:
        err_msg = str(e)
        if '初始化' in err_msg or 'initialize' in err_msg.lower() or '连接' in err_msg:
            _mark_disconnected()
        log.warning("TDXQuant get_stock_info failed: %s", e)
        return {"error": str(e)}


def health_check():
    """健康检查：返回 TDXQuant 连接状态（轻量版，直接读内存状态）

    不触发 initialize 或 snapshot 探测，避免超时阻塞。
    登录检测由 Rust 端 TCP 连接检测负责。

    Returns:
        dict: {
            "available": bool,
            "path": str,
            "error": str or "",
            "pyplugins_exists": bool,
        }
    """
    pyplugins_exists = os.path.isdir(TDXQUANT_PYPLUGINS) and \
                       os.path.isfile(os.path.join(TDXQUANT_PYPLUGINS, "user", "tqcenter.py"))

    return {
        "available": _initialized,
        "path": TDXQUANT_HOME,
        "error": _init_error,
        "pyplugins_exists": pyplugins_exists,
    }
