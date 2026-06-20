# -*- coding: utf-8 -*-
"""
RTS 路由处理器模块
将 data_server.py 的 do_GET/do_POST 拆分为独立路由处理器

职责：
  - 每个路由对应一个独立函数
  - GET 签名：(handler, path, qs) -> None
  - POST 签名：(handler, path, data) -> None
  - 便于测试和维护

路由表：
  - ROUTE_TABLE（GET，31 条）：搜索/健康/行情/K线/指标/扫描/资金流/日志等
  - POST_ROUTE_TABLE（POST，10 条）：TDX服务器管理/共振计算/冷却设置/AI动作等

设计原则：
  - 使用 `from data_server import XXX` 懒导入避免循环引用
  - handler.send_json() 发送 JSON 响应
  - 未匹配路由由调用方返回 404
"""

import json
import time
import urllib.parse
from typing import Dict, List, Any, Optional
from datetime import datetime


def handle_search(handler, path: str, qs: Dict[str, List[str]]) -> None:
    """股票搜索处理器"""
    from data_server import api_search
    q = qs.get("q", [""])[0]
    limit = int(qs.get("limit", ["20"])[0])
    results = api_search(q, limit)
    handler.send_json(json.dumps(results, ensure_ascii=False))


def handle_health(handler, path: str, qs: Dict[str, List[str]]) -> None:
    """健康检查处理器"""
    from data_server import TDX_SERVERS, _tdx_idx, _server_list_json, get_scan_list
    cur = TDX_SERVERS[_tdx_idx] if TDX_SERVERS else ("none", 0)
    handler.send_json(json.dumps({
        "status": "ok",
        "scan_stocks": len(get_scan_list()),
        "tdx_servers": _server_list_json(),
        "current_server": {"host": cur[0], "port": cur[1], "index": _tdx_idx}
    }, ensure_ascii=False))


def handle_time(handler, path: str, qs: Dict[str, List[str]]) -> None:
    """服务器时间处理器"""
    now = datetime.now()
    handler.send_json(json.dumps({
        "server_time": now.strftime("%Y-%m-%d %H:%M:%S"),
        "timestamp": int(now.timestamp()),
        "date": now.strftime("%Y-%m-%d"),
        "time": now.strftime("%H:%M:%S"),
        "weekday": now.strftime("%A")
    }, ensure_ascii=False))


def handle_quotes(handler, path: str, qs: Dict[str, List[str]]) -> None:
    """实时行情处理器"""
    from data_server import api_quotes
    syms = [s.strip() for s in qs.get("symbols", [""])[0].split(",") if s.strip()]
    handler.send_json(json.dumps(api_quotes(syms), ensure_ascii=False))


def handle_kline(handler, path: str, qs: Dict[str, List[str]]) -> None:
    """K 线数据处理器"""
    from data_server import api_kline
    sym = qs.get("symbol", [""])[0]
    period = qs.get("period", ["1d"])[0]
    count = int(qs.get("count", ["500"])[0])
    fuquan_raw = qs.get("fuquan", ["1"])[0]
    fuquan = fuquan_raw == "1" or fuquan_raw.lower() == "true"
    data = api_kline(sym, period, count, fuquan)
    handler.send_json(json.dumps(data, ensure_ascii=False))


def handle_intraday(handler, path: str, qs: Dict[str, List[str]]) -> None:
    """分钟 K 线处理器"""
    from data_server import api_intraday
    sym = qs.get("symbol", [""])[0]
    period = qs.get("period", ["5m"])[0]
    count = int(qs.get("count", ["500"])[0])
    data = api_intraday(sym, period, count)
    handler.send_json(json.dumps(data, ensure_ascii=False))


def handle_cooldown_bars(handler, path: str, qs: Dict[str, List[str]]) -> None:
    """冷却周期查询处理器"""
    from data_server import get_cooldown_bars
    handler.send_json(json.dumps(get_cooldown_bars(), ensure_ascii=False))


def handle_indicators(handler, path: str, qs: Dict[str, List[str]]) -> None:
    """技术指标处理器"""
    from data_server import (
        api_kline, api_intraday, api_quotes,
        calc_all_indicators, detect_signals, calc_money_flow,
        _DEFAULT_PARAMS, _enrich_signals_with_name,
        log_data, log_screen
    )
    sym = qs.get("symbol", [""])[0]
    period = qs.get("period", ["1d"])[0]
    count = int(qs.get("count", ["500"])[0])
    fuquan_raw = qs.get("fuquan", ["1"])[0]
    fuquan = fuquan_raw == "1" or fuquan_raw.lower() == "true"
    
    # 获取 K 线数据
    if period in ("1d", "1w", "1M"):
        bars = api_kline(sym, period, count, fuquan)
    else:
        bars = api_intraday(sym, period, count)
        if isinstance(bars, dict):
            bars = bars.get("bars", [])
    
    if not bars or not isinstance(bars, list):
        handler.send_json(json.dumps({"bars": [], "indicators": {}, "signals": [], "error": "no data"}, ensure_ascii=False))
        return
    
    # 解析参数
    params = _DEFAULT_PARAMS
    pjson = qs.get("params_json", [""])[0]
    if pjson:
        try:
            params = json.loads(urllib.parse.unquote(pjson))
        except json.JSONDecodeError as e:
            log_screen.warning("[JSON解析] 失败: %s", e)
    
    # 计算指标和信号
    ind_result = calc_all_indicators(bars, params)
    mf_data = None
    if period == "1d":
        quotes = api_quotes([sym])
        if quotes and isinstance(quotes, list) and len(quotes) > 0:
            mf_data = calc_money_flow(quotes[0])
    signals = detect_signals(bars, params, period, money_flow=mf_data, symbol=sym)
    _enrich_signals_with_name(signals, sym)
    log_data.info("/indicators %s %s: %d bars + %d signals", sym, period, len(bars), len(signals))
    handler.send_json(json.dumps({
        "bars": bars,
        "indicators": ind_result,
        "signals": signals,
    }, ensure_ascii=False))


def handle_screen(handler, path: str, qs: Dict[str, List[str]]) -> None:
    """股票筛选处理器"""
    from data_server import api_screen
    filters = {
        "change_pct_min": float(qs.get("change_min", ["-10"])[0]),
        "change_pct_max": float(qs.get("change_max", ["10"])[0]),
        "volume_ratio_min": float(qs.get("vol_ratio", ["0.5"])[0]),
        "volume_increase": qs.get("vol_increase", ["true"])[0].lower() in ("true", "1"),
        "amount_min": float(qs.get("amount_min", ["0"])[0]),
        "price_min": float(qs.get("price_min", ["0"])[0]),
        "price_max": float(qs.get("price_max", ["10000"])[0]),
        "amplitude_min": float(qs.get("amplitude_min", ["0"])[0]),
        "turnover_min": float(qs.get("turnover_min", ["0"])[0]),
        "turnover_max": float(qs.get("turnover_max", ["100"])[0]),
        "enabled_change": qs.get("enabled_change", ["false"])[0].lower() in ("true", "1"),
        "enabled_vol_ratio": qs.get("enabled_vol_ratio", ["false"])[0].lower() in ("true", "1"),
        "enabled_vol_inc": qs.get("enabled_vol_inc", ["false"])[0].lower() in ("true", "1"),
        "enabled_amount": qs.get("enabled_amount", ["false"])[0].lower() in ("true", "1"),
        "enabled_price": qs.get("enabled_price", ["false"])[0].lower() in ("true", "1"),
        "enabled_amplitude": qs.get("enabled_amplitude", ["false"])[0].lower() in ("true", "1"),
        "enabled_turnover": qs.get("enabled_turnover", ["false"])[0].lower() in ("true", "1"),
    }
    results = api_screen(filters)
    handler.send_json(json.dumps({"total": len(results), "stocks": results}, ensure_ascii=False))


def handle_tdx_servers(handler, path: str, qs: Dict[str, List[str]]) -> None:
    """TDX 服务器列表处理器"""
    from data_server import TDX_SERVERS, _tdx_idx, _server_list_json
    handler.send_json(json.dumps({
        "servers": _server_list_json(),
        "current_index": _tdx_idx,
        "count": len(TDX_SERVERS)
    }, ensure_ascii=False))


def handle_datasource_status(handler, path: str, qs: Dict[str, List[str]]) -> None:
    """数据源状态处理器"""
    from data_server import DATA_SOURCE, _pytdx_healthy, _fuquan_active, TDX_SERVERS, _tdx_idx
    pytdx_ok = _pytdx_healthy
    current_server = TDX_SERVERS[_tdx_idx] if TDX_SERVERS and _tdx_idx < len(TDX_SERVERS) else None
    handler.send_json(json.dumps({
        "data_source": DATA_SOURCE,
        "pytdx_available": pytdx_ok,
        "fuquan_active": _fuquan_active,
        "pytdx_current_server": current_server,
    }, ensure_ascii=False))


def handle_ai_tools(handler, path: str, qs: Dict[str, List[str]]) -> None:
    """AI 工具发现处理器"""
    from data_server import PORT
    tools = {
        "agent": "rts20260428",
        "description": "RTS-monitor 桌面程序 AI 操作接口",
        "base_url": f"http://127.0.0.1:{PORT}",
        "ws_url": f"ws://127.0.0.1:{PORT + 1}",
        "tools": [
            {"type": "backend", "name": "get_status", "endpoint": "GET /health"},
            {"type": "backend", "name": "get_server_time", "endpoint": "GET /time"},
            {"type": "backend", "name": "get_kline", "endpoint": "GET /kline?symbol=<code>&period=<1d>"},
            {"type": "backend", "name": "get_indicators", "endpoint": "GET /indicators?symbol=<code>&period=<5m>"},
            {"type": "backend", "name": "search_stock", "endpoint": "GET /search?q=<keyword>&limit=10"},
            {"type": "frontend", "name": "switch_stock", "params": {"symbol": {"type": "string", "required": True}}},
            {"type": "frontend", "name": "switch_period", "params": {"period": {"type": "string", "required": True}}},
        ]
    }
    handler.send_json(json.dumps(tools, ensure_ascii=False))


def handle_ai_state(handler, path: str, qs: Dict[str, List[str]]) -> None:
    """AI 前端状态快照处理器"""
    from data_server import _frontend_state
    handler.send_json(json.dumps(_frontend_state, ensure_ascii=False))


def handle_not_found(handler, path: str, qs: Dict[str, List[str]]) -> None:
    """404 处理器"""
    handler.send_response(404)
    handler.end_headers()


def handle_indicators_incremental(handler, path: str, qs: Dict[str, List[str]]) -> None:
    """增量指标计算处理器"""
    from data_server import (
        _DEFAULT_PARAMS, api_kline, api_intraday,
        calc_all_indicators, calc_indicators_incremental, detect_signals,
        _enrich_signals_with_name, _get_indicator_state, _set_indicator_state,
        _save_state, _INDICATOR_SAVE_EXECUTOR,
        log_data, log_screen, get_broadcaster, log_ws
    )
    sym = qs.get("symbol", [""])[0]
    period = qs.get("period", ["1d"])[0]
    last_date = qs.get("last_date", [""])[0]
    count = int(qs.get("count", ["10"])[0])
    mode = qs.get("mode", [""])[0]
    fuquan_raw = qs.get("fuquan", ["1"])[0]
    fuquan = fuquan_raw == "1" or fuquan_raw.lower() == "true"

    # 解析参数
    params = _DEFAULT_PARAMS
    pjson = qs.get("params_json", [""])[0]
    if pjson:
        try:
            params = json.loads(urllib.parse.unquote(pjson))
        except json.JSONDecodeError as e:
            log_screen.warning("[JSON解析] 失败: %s", e)

    # 获取K线数据
    if period in ("1d", "1w", "1M"):
        bars = api_kline(sym, period, 500, fuquan)
    else:
        bars = api_intraday(sym, period, 500)
        if isinstance(bars, dict):
            bars = bars.get("bars", [])

    if not bars or not isinstance(bars, list):
        handler.send_json(json.dumps({
            "mode": "error",
            "bars": [],
            "indicators": {},
            "signals": [],
            "state": None,
            "error": "no data"
        }, ensure_ascii=False))
        return

    # 强制全量模式或首次请求
    if mode == "full" or not last_date:
        ind_result = calc_all_indicators(bars, params)
        signals = detect_signals(bars, params, period, money_flow=None, symbol=sym, inc_output_count=3)
        _enrich_signals_with_name(signals, sym)

        state = _get_indicator_state(sym, period)
        state.last_bar_time = bars[-1]["date"] if bars else ""
        state.last_close = bars[-1]["close"] if bars else 0.0
        state.bars_count = len(bars)
        _set_indicator_state(sym, period, state)

        _INDICATOR_SAVE_EXECUTOR.submit(_save_state, state)

        log_data.info("/indicators/incremental %s %s: FULL mode, %d bars", sym, period, len(bars))
        handler.send_json(json.dumps({
            "mode": "full",
            "bars": bars,
            "indicators": ind_result,
            "signals": signals,
            "state": state.to_dict(),
        }, ensure_ascii=False))
    else:
        new_bars = [b for b in bars if b["date"] > last_date]

        if not new_bars:
            state = _get_indicator_state(sym, period)
            handler.send_json(json.dumps({
                "mode": "incremental",
                "bars": [],
                "indicators": [],
                "signals": [],
                "state": state.to_dict(),
            }, ensure_ascii=False))
            return

        state = _get_indicator_state(sym, period)
        new_indicators, updated_state = calc_indicators_incremental(new_bars, state, params)

        required_bars = bars[-200:] if len(bars) > 200 else bars
        new_signals = detect_signals(required_bars, params, period, money_flow=None, symbol=sym, inc_output_count=3)
        _enrich_signals_with_name(new_signals, sym)

        _set_indicator_state(sym, period, updated_state)
        _INDICATOR_SAVE_EXECUTOR.submit(_save_state, updated_state)

        log_data.info("/indicators/incremental %s %s: INCREMENTAL mode, %d new bars, %d new signals",
                      sym, period, len(new_bars), len(new_signals))

        if new_signals:
            try:
                broadcaster = get_broadcaster()
                broadcaster.broadcast_resonance(sym, new_signals)
                log_ws.info("WS incremental broadcast: %s (%d signals)", sym, len(new_signals))
            except Exception as e:
                log_ws.warning("WS incremental broadcast failed: %s", e)

        handler.send_json(json.dumps({
            "mode": "incremental",
            "bars": new_bars,
            "indicators": new_indicators,
            "signals": new_signals,
            "state": updated_state.to_dict(),
        }, ensure_ascii=False))


def handle_indicators_mode(handler, path: str, qs: Dict[str, List[str]]) -> None:
    """增量模式查询/设置处理器"""
    from data_server import (
        _get_indicator_state, _set_indicator_state,
        _INDICATOR_STATES, _get_state_key, _get_state_path, log_screen
    )
    import os
    sym = qs.get("symbol", [""])[0]
    period = qs.get("period", ["1d"])[0]
    set_mode = qs.get("set", [""])[0]

    state = _get_indicator_state(sym, period)
    current_mode = "full" if state.bars_count == 0 else "incremental"

    if set_mode in ("full", "incremental"):
        if set_mode == "full":
            _INDICATOR_STATES.pop(_get_state_key(sym, period), None)
            try:
                os.remove(_get_state_path(sym, period))
            except FileNotFoundError:
                pass
            except OSError as e:
                log_screen.warning("[状态管理] 删除状态文件失败 %s: %s", _get_state_path(sym, period), e)
            current_mode = "full"
        else:
            current_mode = "incremental"

    handler.send_json(json.dumps({
        "symbol": sym,
        "period": period,
        "mode": current_mode,
        "bars_count": state.bars_count,
        "last_bar_time": state.last_bar_time,
    }, ensure_ascii=False))


def handle_indicators_multi(handler, path: str, qs: Dict[str, List[str]]) -> None:
    """多周期共振接口处理器"""
    from data_server import (
        _DEFAULT_PARAMS, api_kline, api_intraday,
        calc_all_indicators, calc_money_flow, detect_signals,
        _enrich_signals_with_name, calc_resonance, api_quotes,
        log_data, log_screen
    )
    sym = qs.get("symbol", [""])[0]
    periods_str = qs.get("periods", ["1d,1w"])[0]
    periods = [p.strip() for p in periods_str.split(",") if p.strip()]
    count = int(qs.get("count", ["500"])[0])
    fuquan_raw = qs.get("fuquan", ["1"])[0]
    fuquan = fuquan_raw == "1" or fuquan_raw.lower() == "true"
    params = _DEFAULT_PARAMS
    pjson = qs.get("params_json", [""])[0]
    if pjson:
        try:
            params = json.loads(urllib.parse.unquote(pjson))
        except json.JSONDecodeError as e:
            log_screen.warning("[JSON解析] 失败: %s", e)

    all_signals: Dict[str, list] = {}
    all_indicators: Dict[str, dict] = {}
    all_bars: Dict[str, list] = {}
    for p in periods:
        try:
            if p in ("1d", "1w", "1M"):
                bars = api_kline(sym, p, count, fuquan)
            else:
                bars = api_intraday(sym, p, count)
                if isinstance(bars, dict):
                    bars = bars.get("bars", [])
            if not bars or not isinstance(bars, list):
                all_signals[p] = []
                all_indicators[p] = {}
                all_bars[p] = []
                continue
            ind_result = calc_all_indicators(bars, params)
            mf_data = None
            if p == "1d":
                quotes = api_quotes([sym])
                if quotes and isinstance(quotes, list) and len(quotes) > 0:
                    mf_data = calc_money_flow(quotes[0])
            sigs = detect_signals(bars, params, p, money_flow=mf_data, symbol=sym)
            _enrich_signals_with_name(sigs, sym)
            all_signals[p] = sigs
            all_indicators[p] = ind_result
            all_bars[p] = bars
        except Exception as e:
            log_data.warning("/indicators_multi %s %s failed: %s", sym, p, e)
            all_signals[p] = []
            all_indicators[p] = {}
            all_bars[p] = []

    cd_same = int(qs.get("cooldown_same", ["5"])[0])
    cd_opp = int(qs.get("cooldown_opp", ["3"])[0])
    resonance = calc_resonance(
        all_signals, cooldown_same=cd_same, cooldown_opp=cd_opp,
        confirm_window=1,
        last_bar_date=all_bars.get("1d", [{}])[-1].get("date", "") if all_bars.get("1d") else ""
    )
    log_data.info("/indicators_multi %s %s: resonance=%d", sym, periods_str, len(resonance))
    handler.send_json(json.dumps({
        "by_period": {
            p: {
                "bars": all_bars.get(p, []),
                "indicators": all_indicators.get(p, {}),
                "signals": all_signals.get(p, []),
            } for p in periods
        },
        "resonance": resonance,
    }, ensure_ascii=False))


def handle_refresh_names(handler, path: str, qs: Dict[str, List[str]]) -> None:
    """触发名称缓存刷新处理器"""
    from data_server import (
        log_data, _SEARCH_CACHE, _SEARCH_CACHE_TIME,
        _SEARCH_NAME_MAP, _SEARCH_BUILDING, _build_cache_async
    )
    old_count = len(_SEARCH_NAME_MAP)
    if _SEARCH_BUILDING:
        handler.send_json(json.dumps({
            "status": "building", "message": "缓存正在构建中",
            "old_count": old_count, "new_count": old_count
        }, ensure_ascii=False))
        return
    _SEARCH_CACHE = []
    _SEARCH_NAME_MAP = {}
    _SEARCH_CACHE_TIME = 0
    _build_cache_async()
    log_data.info("Names refresh triggered: %d stocks cached", old_count)
    handler.send_json(json.dumps({
        "status": "started", "message": "同步已启动",
        "old_count": old_count, "new_count": old_count,
    }, ensure_ascii=False))


def handle_names(handler, path: str, qs: Dict[str, List[str]]) -> None:
    """批量获取股票中文名称处理器"""
    from data_server import _name_map, _SEARCH_NAME_MAP, _batch_fill_names
    sym_str = qs.get("symbols", [""])[0]
    if not sym_str:
        handler.send_json(json.dumps({"names": {}}, ensure_ascii=False))
        return
    symbols = [s.strip() for s in sym_str.split(",") if s.strip()]
    names_map = {}
    missing = []
    for s in symbols:
        if s in _name_map:
            names_map[s] = _name_map[s]
        elif s in _SEARCH_NAME_MAP:
            names_map[s] = _SEARCH_NAME_MAP[s]
        else:
            missing.append(s)
    if missing:
        _batch_fill_names(missing)
        for s in missing:
            names_map[s] = _SEARCH_NAME_MAP.get(s, s.upper())
    handler.send_json(json.dumps({"names": names_map}, ensure_ascii=False))


def handle_refresh_names_progress(handler, path: str, qs: Dict[str, List[str]]) -> None:
    """名称同步进度查询处理器"""
    from data_server import _SEARCH_BUILD_PROGRESS
    handler.send_json(json.dumps(_SEARCH_BUILD_PROGRESS, ensure_ascii=False))


def handle_tdx_scan(handler, path: str, qs: Dict[str, List[str]]) -> None:
    """TDX 服务器扫描处理器"""
    from data_server import api_scan_tdx, TDX_SERVERS, _server_list_json, log_tdx
    timeout = float(qs.get("timeout", ["2.0"])[0])
    max_workers = int(qs.get("max_workers", ["20"])[0])
    log_tdx.info("TDX scan: timeout=%.1fs, workers=%d", timeout, max_workers)
    results = api_scan_tdx(max_workers=max_workers, timeout=timeout)
    for r in results:
        r["in_list"] = (r["ip"], r["port"]) in [(h, p) for h, p in TDX_SERVERS]
    log_tdx.info("TDX scan: %d/%d reachable", len(results), 60 + len(TDX_SERVERS))
    handler.send_json(json.dumps({
        "reachable": len(results),
        "servers": results,
        "best": results[0] if results else None
    }, ensure_ascii=False))


def handle_tdx_ping(handler, path: str, qs: Dict[str, List[str]]) -> None:
    """TDX 连接测试处理器"""
    from data_server import TDX_SERVERS, _tdx_idx, _get_tdx, _tdx_lock
    import time
    tdx = _get_tdx()
    if tdx:
        t0 = time.time()
        try:
            with _tdx_lock:
                tdx.get_security_count(0)
            latency_ms = int((time.time() - t0) * 1000)
            handler.send_json(json.dumps({
                "connected": True,
                "latency_ms": latency_ms,
                "server": TDX_SERVERS[_tdx_idx] if _tdx_idx < len(TDX_SERVERS) else None,
            }, ensure_ascii=False))
        except Exception as e:
            handler.send_json(json.dumps({"connected": False, "error": str(e)}))
    else:
        handler.send_json(json.dumps({"connected": False, "error": "未连接到任何服务器"}))


def handle_tdx_batch_add(handler, path: str, qs: Dict[str, List[str]]) -> None:
    """批量添加 TDX 服务器处理器"""
    from data_server import (
        TDX_SERVERS, _TDX_META, _build_known_set,
        _save_servers, _server_list_json, _tdx_idx, log_tdx
    )
    import json
    body = handler._read_body()
    data = json.loads(body) if body else {}
    servers_to_add = data.get("servers", [])
    max_latency = int(data.get("max_latency", 200))
    added = 0
    builtin_names = _build_known_set()
    for s in servers_to_add:
        ip = s.get("ip", "").strip()
        port = int(s.get("port", 7709))
        latency = s.get("latency_ms", 9999)
        if not ip:
            continue
        if (ip, port) not in TDX_SERVERS and latency <= max_latency:
            TDX_SERVERS.append((ip, port))
            name = builtin_names.get((ip, port), "")
            _TDX_META[(ip, port)] = {'name': name, 'builtin': bool(name)}
            added += 1
    if added > 0:
        _save_servers()
        log_tdx.info("Batch added %d TDX servers (max_latency=%dms)", added, max_latency)
    handler.send_json(json.dumps({
        "added": added,
        "servers": _server_list_json(),
        "current_index": _tdx_idx,
        "count": len(TDX_SERVERS)
    }, ensure_ascii=False))


def handle_ip_location(handler, path: str, qs: Dict[str, List[str]]) -> None:
    """IP 归属地查询处理器"""
    from data_server import _query_ip_location
    ip = qs.get("ip", [""])[0]
    if not ip:
        handler.send_json(json.dumps({"error": "ip required"}))
        return
    location = _query_ip_location(ip)
    handler.send_json(json.dumps({"location": location}, ensure_ascii=False))


def handle_moneyflow(handler, path: str, qs: Dict[str, List[str]]) -> None:
    """资金流向处理器"""
    from data_server import _fetch_money_flow
    sym = qs.get("symbol", [""])[0]
    if not sym:
        handler.send_json(json.dumps({"error": "symbol required", "available": False}))
        return
    result = _fetch_money_flow(sym)
    handler.send_json(json.dumps(result, ensure_ascii=False))


def handle_log_sse(handler, path: str, qs: Dict[str, List[str]]) -> None:
    """SSE 日志流处理器"""
    from data_server import _log_buffer
    import json
    import queue as _queue
    handler.send_response(200)
    handler.send_header("Content-Type", "text/event-stream")
    handler.send_header("Cache-Control", "no-cache")
    handler.send_header("Connection", "keep-alive")
    handler.send_header("Access-Control-Allow-Origin", "*")
    handler.end_headers()
    q = _log_buffer.subscribe()
    try:
        while True:
            entry = q.get(timeout=30)
            if entry is None:
                wfile = f": heartbeat\ndata: {json.dumps({'t': '', 'l': 'DEBUG', 'm': 'system', 'msg': ''})}\n\n"
                try:
                    handler.wfile.write(wfile.encode('utf-8'))
                    handler.wfile.flush()
                except (BrokenPipeError, ConnectionResetError):
                    break
            else:
                data = f"data: {json.dumps(entry, ensure_ascii=False)}\n\n"
                try:
                    handler.wfile.write(data.encode('utf-8'))
                    handler.wfile.flush()
                except (BrokenPipeError, ConnectionResetError):
                    break
    finally:
        _log_buffer.unsubscribe(q)


def handle_log_poll(handler, path: str, qs: Dict[str, List[str]]) -> None:
    """一次性日志拉取处理器"""
    from data_server import _log_buffer
    since = int(qs.get("since_idx", ["0"])[0])
    lvl = qs.get("level", [""])[0]
    search = qs.get("search", [""])[0]
    entries, total = _log_buffer.get_entries(since_idx=since, level_filter=lvl, search=search)
    handler.send_json(json.dumps({"total": total, "entries": entries}, ensure_ascii=False))


def handle_log_tail(handler, path: str, qs: Dict[str, List[str]]) -> None:
    """日志尾部文本格式处理器（curl 友好）"""
    from data_server import _log_buffer
    count = min(int(qs.get("count", ["50"])[0]), 500)
    lvl = qs.get("level", [""])[0]
    search = qs.get("search", [""])[0]
    entries, total = _log_buffer.get_entries(since_idx=0, level_filter=lvl, search=search)
    tail = entries[-count:]
    lines = []
    for e in tail:
        lines.append(f"[{e['t']}] [{e['l']:5s}] [{e['m']}] {e['msg']}")
    text = "\n".join(lines) + f"\n--- 共 {len(tail)}/{total} 条 ---\n"
    handler.send_response(200)
    handler.send_header("Content-Type", "text/plain; charset=utf-8")
    handler.send_header("Access-Control-Allow-Origin", "*")
    handler.end_headers()
    handler.wfile.write(text.encode("utf-8"))


def handle_webhook_send(handler, path: str, qs: Dict[str, List[str]]) -> None:
    """企业微信推送处理器"""
    from data_server import api_webhook_send
    url = qs.get("url", [""])[0]
    msg = qs.get("msg", [""])[0]
    if not url or not msg:
        handler.send_json(json.dumps({"error": "url and msg required"}))
        return
    result = api_webhook_send(url, msg)
    handler.send_json(json.dumps(result, ensure_ascii=False))


def handle_scan_status(handler, path: str, qs: Dict[str, List[str]]) -> None:
    """扫描状态查询处理器"""
    from data_server import _SCAN_STATUS, _SCAN_STATUS_LOCK
    with _SCAN_STATUS_LOCK:
        status = dict(_SCAN_STATUS)
    handler.send_json(json.dumps(status, ensure_ascii=False))


def handle_api_signals(handler, path: str, qs: Dict[str, List[str]]) -> None:
    """增量信号查询处理器"""
    from data_server import get_incremental_signals
    import time
    try:
        since_sec = float(qs.get("since", ["0"])[0]) / 1000.0
    except (ValueError, TypeError):
        since_sec = 0.0
    signals = get_incremental_signals(since_sec)
    handler.send_json(json.dumps({
        "signals": signals,
        "serverTime": int(time.time() * 1000),
        "count": len(signals),
    }, ensure_ascii=False))


def handle_api_signals_debug(handler, path: str, qs: Dict[str, List[str]]) -> None:
    """信号诊断处理器"""
    from data_server import _SCAN_STATUS, _SCAN_STATUS_LOCK, _signal_history, _signal_dedup_cache
    with _SCAN_STATUS_LOCK:
        status = dict(_SCAN_STATUS)
    status["history_size"] = len(_signal_history)
    status["history_maxlen"] = _signal_history.maxlen
    status["dedup_cache_size"] = _signal_dedup_cache.size()
    handler.send_json(json.dumps(status, ensure_ascii=False))



# ════════════════════════════════════════════════════════════════
# POST 路由处理器（迁移自 data_server.py do_POST）
# ════════════════════════════════════════════════════════════════
# 签名：(handler, path, data) -> None，其中 data 是已解析的 JSON body


def handle_post_tdx_servers(handler, path: str, data: dict) -> None:
    """POST /tdx/servers — 添加 TDX 服务器"""
    from data_server import TDX_SERVERS, _TDX_META, _is_valid_host, _save_servers, _reset_tdx, _server_list_json, log_tdx
    host = data.get("host", "").strip()
    port = int(data.get("port", 7709))
    if not host:
        handler.send_json(json.dumps({"error": "host is required"}))
        return
    if not _is_valid_host(host):
        handler.send_json(json.dumps({"error": "IP 或域名格式不正确"}))
        return
    if port < 1 or port > 65535:
        handler.send_json(json.dumps({"error": "端口范围 1-65535"}))
        return
    if (host, port) in TDX_SERVERS:
        handler.send_json(json.dumps({
            "error": "已存在", "servers": _server_list_json(),
            "current_index": _tdx_idx, "count": len(TDX_SERVERS)
        }, ensure_ascii=False))
        return
    TDX_SERVERS.append((host, port))
    _TDX_META[(host, port)] = {'name': '', 'builtin': False}
    log_tdx.info("TDX server added: %s:%d", host, port)
    _save_servers()
    _reset_tdx()
    handler.send_json(json.dumps({
        "servers": _server_list_json(),
        "current_index": _tdx_idx, "count": len(TDX_SERVERS)
    }, ensure_ascii=False))


def handle_post_tdx_servers_delete(handler, path: str, data: dict) -> None:
    """POST /tdx/servers/delete — 删除 TDX 服务器"""
    from data_server import TDX_SERVERS, _TDX_META, _adjust_idx_after_remove, _save_servers, _reset_tdx, _server_list_json, log_tdx
    host = data.get("host", "").strip()
    port = int(data.get("port", 7709))
    if len(TDX_SERVERS) <= 1:
        handler.send_json(json.dumps({"error": "至少保留1个服务器"}))
        return
    try:
        idx = TDX_SERVERS.index((host, port))
        TDX_SERVERS.remove((host, port))
        _TDX_META.pop((host, port), None)
        log_tdx.info("TDX server removed: %s:%d (was idx=%d)", host, port, idx)
        _adjust_idx_after_remove(idx)
        _save_servers()
        _reset_tdx()
    except ValueError:
        pass
    handler.send_json(json.dumps({
        "servers": _server_list_json(),
        "current_index": _tdx_idx, "count": len(TDX_SERVERS)
    }, ensure_ascii=False))


def handle_post_tdx_servers_switch(handler, path: str, data: dict) -> None:
    """POST /tdx/servers/switch — 切换 TDX 服务器"""
    from data_server import TDX_SERVERS, _TDX_META, _switch_to_server, _build_known_set, _server_list_json, _tdx_idx, log_tdx
    host = data.get("host", "").strip()
    port = int(data.get("port", 7709))
    force = data.get("force", True)
    if not host:
        handler.send_json(json.dumps({"error": "host is required"}))
        return
    idx = -1
    for i, (h, p) in enumerate(TDX_SERVERS):
        if h == host and p == port:
            idx = i
            break
    if idx < 0:
        TDX_SERVERS.append((host, port))
        idx = len(TDX_SERVERS) - 1
        builtin_names = _build_known_set()
        name = builtin_names.get((host, port), "")
        _TDX_META[(host, port)] = {'name': name, 'builtin': bool(name)}
        log_tdx.info("TDX server auto-added for switch: %s:%d (idx=%d)", host, port, idx)
    ok, error_msg = _switch_to_server(idx, force=force)
    handler.send_json(json.dumps({
        "success": ok,
        "error": error_msg if not ok else "",
        "servers": _server_list_json(),
        "current_index": _tdx_idx,
        "current_server": TDX_SERVERS[_tdx_idx] if TDX_SERVERS and 0 <= _tdx_idx < len(TDX_SERVERS) else None,
        "forced": force
    }, ensure_ascii=False))


def handle_post_datasource_switch(handler, path: str, data: dict) -> None:
    """POST /datasource/switch — 切换数据源（仅接受 pytdx）"""
    from data_server import DATA_SOURCE, _pytdx_healthy
    new_source = data.get("source", "").strip().lower()
    if new_source != "pytdx":
        handler.send_json(json.dumps({"error": "TDXQuant已剥离，仅支持pytdx"}))
        return
    handler.send_json(json.dumps({
        "success": True,
        "data_source": DATA_SOURCE,
        "pytdx_available": _pytdx_healthy,
    }, ensure_ascii=False))


def handle_post_resonance_calc(handler, path: str, data: dict) -> None:
    """POST /resonance/calc — 共振计算"""
    from data_server import calc_resonance, _enrich_signals_with_name, get_broadcaster, log_data, log_ws
    sym = data.get("symbol", "")
    cd_same = int(data.get("cooldown_same", 5))
    cd_opp = int(data.get("cooldown_opp", 3))
    all_signals: Dict[str, list] = {}
    signals_list = data.get("signals", [])
    for sig in signals_list:
        p = sig.get("period", "unknown")
        if p not in all_signals:
            all_signals[p] = []
        all_signals[p].append(sig)
    if not all_signals:
        handler.send_json(json.dumps([]))
        return
    resonance = calc_resonance(
        all_signals,
        cooldown_same=cd_same,
        cooldown_opp=cd_opp,
        confirm_window=1,
        last_bar_date=""
    )
    log_data.debug("/resonance/calc %s: %d signals -> %d resonance", sym,
                  sum(len(v) for v in all_signals.values()), len(resonance))
    _enrich_signals_with_name(resonance, sym)
    if resonance:
        try:
            broadcaster = get_broadcaster()
            broadcaster.broadcast_resonance(sym, resonance)
            log_ws.debug("WS broadcast resonance: %s (%d signals)", sym, len(resonance))
        except Exception as e:
            log_ws.warning("WS broadcast failed: %s", e)
    handler.send_json(json.dumps(resonance))


def handle_post_debug_broadcast_signal(handler, path: str, data: dict) -> None:
    """POST /debug/broadcast-signal — 调试广播信号"""
    from data_server import get_broadcaster, log_ws
    sym = data.get("symbol", "")
    signals = data.get("signals", [])
    if not sym or not signals:
        handler.send_json(json.dumps({"error": "symbol and signals required"}))
        return
    try:
        broadcaster = get_broadcaster()
        broadcaster.broadcast_resonance(sym, signals)
        count = len(signals)
        log_ws.info("[DEBUG] WS broadcast test signal: %s (%d signals)", sym, count)
        handler.send_json(json.dumps({
            "broadcasted": True,
            "symbol": sym,
            "count": count,
            "message_type": "resonance"
        }, ensure_ascii=False))
    except Exception as e:
        log_ws.warning("[DEBUG] WS broadcast failed: %s", e)
        handler.send_json(json.dumps({"error": str(e)}))


def handle_post_watchlist(handler, path: str, data: dict) -> None:
    """POST /watchlist — 更新自选股列表"""
    from data_server import set_scan_list, log_data
    try:
        symbols = data.get("symbols", [])
        names = data.get("names", {})
        scan_items = []
        for sym in symbols:
            scan_items.append({"symbol": sym, "name": names.get(sym, sym)})
        set_scan_list(scan_items)
        handler.send_json(json.dumps({
            "status": "ok",
            "count": len(scan_items),
            "message": f"Scan list updated to {len(scan_items)} stocks"
        }, ensure_ascii=False))
    except Exception as e:
        log_data.error("/watchlist error: %s", e)
        handler.send_json(json.dumps({"status": "error", "message": str(e)}, ensure_ascii=False))


def handle_post_scan_trigger(handler, path: str, data: dict) -> None:
    """POST /scan/trigger — 手动触发全量信号扫描"""
    from data_server import _signal_dedup_cache, _scan_trigger_event, log_data
    _signal_dedup_cache.clear()
    _scan_trigger_event.set()
    handler.send_json(json.dumps({"success": True}))
    log_data.info("[Scanner] Manual trigger via POST /scan/trigger (dedup cleared)")


def handle_post_cooldown_bars(handler, path: str, data: dict) -> None:
    """POST /cooldown/bars — 设置冷却根数"""
    from data_server import set_cooldown_bars, get_cooldown_bars
    try:
        set_cooldown_bars(data)
        handler.send_json(json.dumps({
            "success": True,
            "cooldown_bars": get_cooldown_bars()
        }, ensure_ascii=False))
    except Exception as e:
        handler.send_json(json.dumps({"error": str(e)}))


def handle_post_api_ai_action(handler, path: str, data: dict) -> None:
    """POST /api/ai/action — AI 操作前端界面"""
    from data_server import get_broadcaster, _frontend_state, log_http
    action = data.get("action", "")
    params = data.get("params", {})
    if not action:
        handler.send_json(json.dumps({"error": "action required"}))
        return
    try:
        broadcaster = get_broadcaster()
        broadcaster.broadcast_event("AI_ACTION", {
            "action": action,
            "params": params,
        })
        _frontend_state["lastAction"] = action
        _frontend_state["lastActionParams"] = str(params)
        handler.send_json(json.dumps({"success": True, "action": action, "target": "frontend"}, ensure_ascii=False))
        log_http.info("[AI] Action broadcast: %s params=%s", action, params)
    except Exception as e:
        handler.send_json(json.dumps({"error": str(e)}))
        log_http.error("[AI] Action failed: %s %s", action, e)


POST_ROUTE_TABLE = {
    "/tdx/servers": handle_post_tdx_servers,
    "/tdx/servers/delete": handle_post_tdx_servers_delete,
    "/tdx/servers/switch": handle_post_tdx_servers_switch,
    "/datasource/switch": handle_post_datasource_switch,
    "/resonance/calc": handle_post_resonance_calc,
    "/debug/broadcast-signal": handle_post_debug_broadcast_signal,
    "/watchlist": handle_post_watchlist,
    "/scan/trigger": handle_post_scan_trigger,
    "/cooldown/bars": handle_post_cooldown_bars,
    "/api/ai/action": handle_post_api_ai_action,
}


# ════════════════════════════════════════════════════════════════
# 路由表注册
# ════════════════════════════════════════════════════════════════

ROUTE_TABLE = {
    "/search": handle_search,
    "/health": handle_health,
    "/time": handle_time,
    "/quotes": handle_quotes,
    "/kline": handle_kline,
    "/intraday": handle_intraday,
    "/cooldown/bars": handle_cooldown_bars,
    "/indicators": handle_indicators,
    "/screen": handle_screen,
    "/tdx/servers": handle_tdx_servers,
    "/datasource/status": handle_datasource_status,
    "/api/ai/tools": handle_ai_tools,
    "/api/ai/state": handle_ai_state,
    "/indicators/incremental": handle_indicators_incremental,
    "/indicators/mode": handle_indicators_mode,
    "/indicators_multi": handle_indicators_multi,
    "/refresh_names": handle_refresh_names,
    "/names": handle_names,
    "/refresh_names_progress": handle_refresh_names_progress,
    "/tdx/scan": handle_tdx_scan,
    "/tdx/ping": handle_tdx_ping,
    "/tdx/batch_add": handle_tdx_batch_add,
    "/api/ip_location": handle_ip_location,
    "/moneyflow": handle_moneyflow,
    "/log": handle_log_sse,
    "/log/poll": handle_log_poll,
    "/log/tail": handle_log_tail,
    "/webhook/send": handle_webhook_send,
    "/scan/status": handle_scan_status,
    "/api/signals": handle_api_signals,
    "/api/signals/debug": handle_api_signals_debug,
}
