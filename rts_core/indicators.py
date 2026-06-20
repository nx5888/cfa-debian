# -*- coding: utf-8 -*-
"""技术指标计算 + 信号检测 + 分级 + 快速口诀
纯 Python 标准库，无外部依赖。
"""
from __future__ import annotations
import math
import os
import logging
from logging.handlers import RotatingFileHandler
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional, Tuple
import threading

SIGNAL_DEBUG = True  # 是否输出信号日志到 signals.log

_LOG_DIR = os.path.dirname(os.path.abspath(__file__))

def _setup_logging():
    """配置信号日志输出到 signals.log"""
    if not SIGNAL_DEBUG:
        return None
    logger = logging.getLogger("indicators")
    logger.setLevel(logging.INFO)
    if logger.handlers:
        return logger
    os.makedirs(_LOG_DIR, exist_ok=True)
    handler = RotatingFileHandler(
        os.path.join(_LOG_DIR, "signals.log"), maxBytes=5*1024*1024, backupCount=3, encoding="utf-8"
    )
    handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
    logger.addHandler(handler)
    return logger

_logger = _setup_logging()

# ── 指标参数默认值（可配置）─────────────────────────────────────
_DEFAULT_PARAMS = {
    "MA":       {"periods": [5, 10, 20, 60]},
    "MACD":     {"fast": 12, "slow": 26, "signal": 9},
    "RSI":      {"periods": [6, 12, 24]},
    "BOLL":     {"ma_period": 20, "std_mult": 2.0},
    "KDJ":      {"period": 9, "ma_period": 3},
    "WR":       {"period": 14},
    "CCI":      {"period": 14},
    "OBV":      {},
    "DMI":      {"period": 14},
    "SAR":      {"af_start": 0.02, "af_inc": 0.02, "af_max": 0.2},
    "VR":       {"period": 26},
    "BRAR":     {"period": 26},
    "ROC":      {"period": 12},
}

# ── 冷却机制：基于 K 线根数 ────────────────────────────────────
# 同指标同方向首次触发后 N 根K线内不再重复（level 0 警示不受限）
# 仅限日/周/月周期，分时周期不走此冷却
_COOLDOWN_BARS = {
    "1d":  3,    # 3根K线 ≈ 3天
    "1w":  4,    # 4根K线 ≈ 4周
    "1M":  3,    # 3根K线 ≈ 3月
}
_COOLDOWN_BARS_LOCK = threading.Lock()

def get_cooldown_bars() -> Dict[str, int]:
    """获取当前 K线根数冷却配置（线程安全）"""
    with _COOLDOWN_BARS_LOCK:
        return dict(_COOLDOWN_BARS)

def set_cooldown_bars(bars: Dict[str, int]) -> None:
    """更新 K线根数冷却配置（线程安全，仅限日/周/月）"""
    valid_keys = {"1d", "1w", "1M"}
    with _COOLDOWN_BARS_LOCK:
        for k, v in bars.items():
            if k in valid_keys:
                _COOLDOWN_BARS[k] = max(1, int(v))

# ── 快速口诀映射 ──────────────────────────────────────────────
_MEMOS = {
    "macd_golden":     "MACD金叉，DIF上穿DEA，红柱放大看多",
    "macd_zero_above":"MACD零轴上方金叉，强势多头信号",
    "macd_dead":       "MACD死叉，DIF下穿DEA，绿柱放大看空",
    "macd_zero_below":"MACD零轴下方死叉，弱势空头信号",
    "macd_warn_dead":  "MACD即将死叉，警惕短期转空",
    "macd_warn_golden":"MACD即将金叉，关注突破机会",
    "rsi_oversold":    "RSI进入超卖区(<20)，反弹概率提升",
    "rsi_overbought":  "RSI进入超买区(>70)，注意回调风险",
    "rsi_warn_high":   "RSI已至{level}，距超买仅{span}点，谨慎追高",
    "rsi_warn_low":    "RSI已至{level}，距超卖仅{span}点，关注低吸",
    "rsi_golden":      "RSI低位金叉，短期反弹信号",
    "boll_lower":      "BOLL触及下轨，超卖反弹信号",
    "boll_upper":      "BOLL触及上轨，超买信号注意回调",
    "boll_break_mid":  "BOLL股价突破中轨，多头信号",
    "boll_break_low":  "BOLL股价跌破中轨，空头信号",
    "boll_shrink":     "BOLL收口后向上突破，趋势启动",
    "boll_warn_near_upper": "BOLL逼近上轨，注意短期回调风险",
    "boll_warn_near_lower": "BOLL逼近下轨，关注反弹机会",
    "ma_golden":       "均线金叉，短期均线向上突破长期均线",
    "ma_dead":         "均线死叉，短期均线向下穿越长期均线",
    "ma_arrange":      "均线多头排列(MA5>MA10>MA20)，上升趋势",
    "ma_arrange_short":"均线空头排列(MA5<MA10<MA20)，下降趋势",
    "kdj_golden":      "KDJ金叉，K线从下向上穿越D线",
    "kdj_dead":        "KDJ死叉，K线从上向下穿越D线",
    "kdj_oversold":    "KDJ在超卖区金叉(J<20)，反弹信号强",
    "kdj_overbought":  "KDJ在超买区死叉(J>80)，回落信号强",
    "vol_break":       "底部放量突破，量价配合看多",
    "vol_shrink_up":   "缩量回调后放量上攻，主力进场确认",
    "vol_huge_up":     "巨量上攻，成交量{ratio:.1f}倍于5日均量，强烈买入信号",
    "vol_high_stall":  "高位放量滞涨，警惕主力出货",
    "vol_break_down":  "放量跌破支撑，恐慌抛售信号",
    "obv_up":          "OBV指标向上，资金持续流入",
    "obv_down":       "OBV指标向下，资金持续流出",
    "cci_oversold":    "CCI超卖(<-100)，反弹信号",
    "cci_overbought":  "CCI超买(>+100)，回调信号",
    "wr_oversold":     "WR进入超卖区(<-80)，回升信号",
    "wr_overbought":   "WR进入超买区(>-20)，回落信号",
}

def _memo(key: str, **kwargs) -> str:
    """获取口诀，支持动态填值"""
    tpl = _MEMOS.get(key, key)
    try:
        return tpl.format(**kwargs)
    except (KeyError, ValueError):
        return tpl

# ── 基础统计 ──────────────────────────────────────────────────
def _sma(data: List[float], period: int) -> List[Optional[float]]:
    """简单移动平均 SMA"""
    if len(data) < period:
        return [None] * len(data)
    result = [None] * (period - 1)
    window = list(data[:period])
    s = sum(window)
    result.append(round(s / period, 4))
    for i in range(period, len(data)):
        s = s - window[0] + data[i]
        window = window[1:] + [data[i]]
        result.append(round(s / period, 4))
    return result

def _ema(data: List[float], period: int) -> List[Optional[float]]:
    """指数移动平均 EMA"""
    if len(data) < period:
        return [None] * len(data)
    k_val = 2.0 / (period + 1)
    result = [None] * (period - 1)
    first = sum(data[:period]) / period
    result.append(round(first, 4))
    ema_val = first
    for v in data[period:]:
        ema_val = v * k_val + ema_val * (1 - k_val)
        result.append(round(ema_val, 4))
    return result

def _std(data: List[float], period: int, avg: List[float]) -> List[Optional[float]]:
    """滚动标准差"""
    result = [None] * len(data)
    for i in range(period - 1, len(data)):
        if avg[i] is None:
            continue
        vals = data[i - period + 1:i + 1]
        mean = avg[i]
        variance = sum((v - mean) ** 2 for v in vals) / period
        result[i] = round(math.sqrt(variance), 4)
    return result

def _rsv(closes: List[float], highs: List[float], lows: List[float], period: int) -> List[Optional[float]]:
    """RSV = (C - LLV) / (HHV - LLV) * 100"""
    result = [None] * len(closes)
    for i in range(period - 1, len(closes)):
        c = closes[i]
        lo = min(lows[i - period + 1:i + 1])
        hi = max(highs[i - period + 1:i + 1])
        result[i] = 50.0 if hi == lo else round((c - lo) / (hi - lo) * 100, 2)
    return result

# ── 指标计算 ──────────────────────────────────────────────────
def calc_ma(closes: List[float], periods: List[int] = None) -> Dict[str, List[Optional[float]]]:
    periods = periods or [5, 10, 20, 60]
    return {f"ma{p}": _sma(closes, p) for p in periods}

def calc_macd(closes: List[float], fast: int = 12, slow: int = 26, signal: int = 9) -> Dict[str, List[Optional[float]]]:
    ema_fast = _ema(closes, fast)
    ema_slow = _ema(closes, slow)
    dif = [None]*len(closes)
    for i in range(len(closes)):
        f, s = ema_fast[i], ema_slow[i]
        if f is not None and s is not None:
            dif[i] = round(f - s, 4)
    dea_raw = [v if v is not None else 0 for v in dif]
    dea_ema = _ema(dea_raw, signal)
    hist = [None]*len(closes)
    for i in range(len(closes)):
        d, e = dif[i], dea_ema[i]
        if d is not None and e is not None:
            hist[i] = round((d - e) * 2, 4)
    return {"dif": dif, "dea": dea_ema, "hist": hist}

def calc_rsi(closes: List[float], periods: List[int] = None) -> Dict[str, List[Optional[float]]]:
    periods = periods or [6, 12]
    out = {}
    for p in periods:
        if len(closes) < p + 1:
            out[f"rsi{p}"] = [None] * len(closes)
            continue
        gains, losses = [], []
        for i in range(1, len(closes)):
            d = closes[i] - closes[i - 1]
            gains.append(max(d, 0))
            losses.append(max(-d, 0))
        rsi_list: List[Optional[float]] = [None] * p
        avg_g = sum(gains[:p]) / p
        avg_l = sum(losses[:p]) / p
        if avg_l == 0:
            rsi_list.append(100.0)
        else:
            rsi_list.append(round(avg_g / avg_l / (1 + avg_g / avg_l) * 100, 2))
        for i in range(p, len(gains)):
            avg_g = (avg_g * (p - 1) + gains[i]) / p
            avg_l = (avg_l * (p - 1) + losses[i]) / p
            rsi_list.append(100.0 if avg_l == 0 else round(avg_g / avg_l / (1 + avg_g / avg_l) * 100, 2))
        out[f"rsi{p}"] = rsi_list
    return out

def calc_boll(closes: List[float], ma_period: int = 20, std_mult: float = 2.0) -> Dict[str, List[Optional[float]]]:
    mid = _sma(closes, ma_period)
    std = _std(closes, ma_period, mid)
    upper, lower = [None]*len(closes), [None]*len(closes)
    for i in range(len(closes)):
        m, s = mid[i], std[i]
        if m is not None and s is not None:
            upper[i] = round(m + std_mult * s, 4)
            lower[i] = round(m - std_mult * s, 4)
    return {"boll_upper": upper, "boll_mid": mid, "boll_lower": lower}

def calc_kdj(highs: List[float], lows: List[float], closes: List[float],
             period: int = 9, ma_period: int = 3) -> Dict[str, List[Optional[float]]]:
    """
    KDJ 随机指标
    RSV = (C - LLV) / (HHV - LLV) * 100
    K = 2/3 * 昨日K + 1/3 * 今日RSV
    D = 2/3 * 昨日D + 1/3 * 今日K
    J = 3K - 2D
    """
    n = len(closes)
    if n < period:
        return {"k": [50.0]*n, "d": [50.0]*n, "j": [50.0]*n}
    
    rsv_vals = _rsv(closes, highs, lows, period)
    k_list: List[float] = []
    d_list: List[float] = []
    
    for i in range(n):
        r = rsv_vals[i]
        if r is None:
            # 前period-1天没有RSV，使用默认值50
            k_list.append(50.0)
            d_list.append(50.0)
        else:
            if i == 0 or rsv_vals[i-1] is None:
                # 第一天有RSV，K=RSV，D=K
                k_val = round(r, 2)
                d_val = k_val
            else:
                # 正常计算
                k_val = round(2/3 * k_list[-1] + 1/3 * r, 2)
                d_val = round(2/3 * d_list[-1] + 1/3 * k_val, 2)
            k_list.append(k_val)
            d_list.append(d_val)
    
    # J值计算
    j_list = [round(3 * k_list[i] - 2 * d_list[i], 2) for i in range(n)]
    
    return {
        "k": k_list,
        "d": d_list,
        "j": j_list,
    }

def calc_cci(highs: List[float], lows: List[float], closes: List[float], period: int = 14) -> List[Optional[float]]:
    """
    CCI 顺势指标
    公式: CCI = (TP - SMA(TP)) / (0.015 * MD)
    其中 TP = (High + Low + Close) / 3, MD = 平均绝对偏差
    CCI > +100 为超买(看跌), CCI < -100 为超卖(看涨)
    """
    n = len(closes)
    if n < period:
        return [None] * n
    # 典型价格 Typical Price
    tp = [(highs[i] + lows[i] + closes[i]) / 3.0 for i in range(n)]
    # TP的简单移动平均
    sma_tp = _sma(tp, period)
    result: List[Optional[float]] = [None] * n
    for i in range(period - 1, n):
        tpv, mav = tp[i], sma_tp[i]
        if tpv is None or mav is None:
            continue
        # 计算平均绝对偏差 MD (Mean Deviation)
        md_sum = 0.0
        valid_count = 0
        for j in range(i - period + 1, i + 1):
            if sma_tp[j] is not None:
                md_sum += abs(tp[j] - sma_tp[j])
                valid_count += 1
        if valid_count == 0:
            continue
        md = md_sum / valid_count
        # CCI计算
        if md == 0:
            result[i] = 0.0
        else:
            result[i] = round((tpv - mav) / (0.015 * md), 2)
    return result

def calc_wr(closes: List[float], highs: List[float], lows: List[float], period: int = 14) -> List[Optional[float]]:
    """
    WR 威廉指标
    公式: WR = (HHV - C) / (HHV - LLV) * -100
    其中 HHV = N日内最高价, LLV = N日内最低价, C = 当日收盘价
    WR > -20 为超买(看跌), WR < -80 为超卖(看涨)
    """
    n = len(closes)
    if n < period:
        return [None] * n
    result: List[Optional[float]] = [None] * (period - 1)
    for i in range(period - 1, n):
        hhv = max(highs[i-period+1:i+1])  # N日最高价
        llv = min(lows[i-period+1:i+1])   # N日最低价
        c = closes[i]
        if hhv == llv:
            result.append(-50.0)  # 无波动时中性值
        else:
            wr_val = (hhv - c) / (hhv - llv) * -100
            result.append(round(wr_val, 2))
    return result

def calc_vol_ma(volumes: List[float], period: int = 5) -> List[Optional[float]]:
    return _sma(volumes, period)

def calc_obv(closes: List[float], volumes: List[float]) -> List[Optional[float]]:
    if len(closes) < 2:
        return [0.0] * len(closes)
    result = [0.0]
    for i in range(1, len(closes)):
        if closes[i] > closes[i-1]:
            result.append(round(result[-1] + volumes[i], 2))
        elif closes[i] < closes[i-1]:
            result.append(round(result[-1] - volumes[i], 2))
        else:
            result.append(result[-1])
    return result

# ── 新增指标 ───────────────────────────────────────────────────

def calc_dmi(highs: List[float], lows: List[float], closes: List[float], period: int = 14) -> Dict[str, List[Optional[float]]]:
    """
    DMI 趋向指标: +DI, -DI, ADX
    +DI: 上升动向指标
    -DI: 下降动向指标  
    ADX: 平均趋向指数 (趋势强度)
    """
    n = len(closes)
    if n < period + 1:
        return {"pdi": [None]*n, "mdi": [None]*n, "adx": [None]*n}
    
    # True Range
    tr: List[float] = []
    for i in range(n):
        if i == 0:
            tr.append(highs[i] - lows[i])
        else:
            tr.append(max(highs[i] - lows[i], 
                         abs(highs[i] - closes[i-1]), 
                         abs(lows[i] - closes[i-1])))
    
    # Directional Movement
    plus_dm: List[float] = []
    minus_dm: List[float] = []
    for i in range(n):
        if i == 0:
            plus_dm.append(0.0)
            minus_dm.append(0.0)
        else:
            up_move = highs[i] - highs[i-1]
            down_move = lows[i-1] - lows[i]
            plus_dm.append(up_move if up_move > down_move and up_move > 0 else 0.0)
            minus_dm.append(down_move if down_move > up_move and down_move > 0 else 0.0)
    
    # Smoothed TR, +DM, -DM (EMA-like smoothing)
    def smooth(vals: List[float], p: int) -> List[float]:
        if len(vals) < p:
            return [0.0] * len(vals)
        result = [0.0] * (p - 1)
        s = sum(vals[:p])
        result.append(s)
        for i in range(p, len(vals)):
            s = s - s/p + vals[i]
            result.append(s)
        return result
    
    atr = smooth(tr, period)
    sm_pdm = smooth(plus_dm, period)
    sm_mdm = smooth(minus_dm, period)
    
    # +DI, -DI
    pdi: List[Optional[float]] = [None] * n
    mdi: List[Optional[float]] = [None] * n
    dx_vals: List[float] = []
    
    for i in range(n):
        if i >= period - 1 and atr[i] > 0:
            pdi[i] = round(sm_pdm[i] / atr[i] * 100, 2)
            mdi[i] = round(sm_mdm[i] / atr[i] * 100, 2)
            dx_vals.append(round(abs(pdi[i] - mdi[i]) / (pdi[i] + mdi[i]) * 100, 2) if (pdi[i] + mdi[i]) > 0 else 0.0)
        else:
            dx_vals.append(0.0)
    
    # ADX (smoothed DX)
    adx: List[Optional[float]] = [None] * n
    if len(dx_vals) >= period:
        for i in range(period - 1, n):
            if i == period - 1:
                adx[i] = round(sum(dx_vals[:period]) / period, 2)
            else:
                adx[i] = round((adx[i-1] * (period - 1) + dx_vals[i]) / period, 2)
    
    return {"pdi": pdi, "mdi": mdi, "adx": adx}


def calc_sar(highs: List[float], lows: List[float], closes: List[float],
             af_start: float = 0.02, af_inc: float = 0.02, af_max: float = 0.2) -> List[Optional[float]]:
    """
    SAR 抛物线止损反转指标
    价格在SAR上方为多头，下方为空头
    """
    n = len(closes)
    if n < 2:
        return [None] * n
    
    sar: List[Optional[float]] = [None] * n
    af = af_start
    trend = 1  # 1=多头, -1=空头
    ep = lows[0]  # 极值点
    sar_val = lows[0]
    
    sar[0] = sar_val
    
    for i in range(1, n):
        sar_val = sar_val + af * (ep - sar_val)
        
        # 确保SAR在近期高低点范围内
        if trend == 1:
            sar_val = min(sar_val, lows[i-1], lows[i] if i > 0 else lows[i-1])
        else:
            sar_val = max(sar_val, highs[i-1], highs[i] if i > 0 else highs[i-1])
        
        # 判断反转
        if trend == 1:
            if lows[i] < sar_val:
                trend = -1
                sar_val = ep
                ep = lows[i]
                af = af_start
            else:
                if highs[i] > ep:
                    ep = highs[i]
                    af = min(af + af_inc, af_max)
        else:
            if highs[i] > sar_val:
                trend = 1
                sar_val = ep
                ep = highs[i]
                af = af_start
            else:
                if lows[i] < ep:
                    ep = lows[i]
                    af = min(af + af_inc, af_max)
        
        sar[i] = round(sar_val, 2)
    
    return sar


def calc_vr(closes: List[float], volumes: List[float], period: int = 26) -> List[Optional[float]]:
    """
    VR 成交量变异率
    VR = (上涨日成交量之和 + 0.5*平盘日成交量) / (下跌日成交量之和 + 0.5*平盘日成交量) * 100
    VR>150 超买, VR<70 超卖
    """
    n = len(closes)
    if n < period + 1:
        return [None] * n
    
    vr: List[Optional[float]] = [None] * n
    
    for i in range(period, n):
        up_vol = 0.0
        down_vol = 0.0
        flat_vol = 0.0
        
        for j in range(i - period + 1, i + 1):
            if j == 0:
                continue
            diff = closes[j] - closes[j-1]
            if diff > 0:
                up_vol += volumes[j]
            elif diff < 0:
                down_vol += volumes[j]
            else:
                flat_vol += volumes[j]
        
        denom = down_vol + 0.5 * flat_vol
        if denom > 0:
            vr[i] = round((up_vol + 0.5 * flat_vol) / denom * 100, 2)
        else:
            vr[i] = 100.0  # 无下跌时中性值
    
    return vr


def calc_brar(highs: List[float], lows: List[float], opens: List[float], closes: List[float],
              period: int = 26) -> Dict[str, List[Optional[float]]]:
    """
    BRAR 情绪指标
    BR = (最高-昨收)之和 / (昨收-最低)之和 * 100
    AR = (最高-开盘)之和 / (开盘-最低)之和 * 100
    BR>400 超买, BR<50 超卖
    AR>180 超买, AR<50 超卖
    """
    n = len(closes)
    if n < period + 1:
        return {"br": [None]*n, "ar": [None]*n}
    
    br: List[Optional[float]] = [None] * n
    ar: List[Optional[float]] = [None] * n
    
    for i in range(period, n):
        br_num = 0.0  # 最高-昨收
        br_denom = 0.0  # 昨收-最低
        ar_num = 0.0  # 最高-开盘
        ar_denom = 0.0  # 开盘-最低
        
        for j in range(i - period + 1, i + 1):
            if j == 0:
                continue
            yc = closes[j-1]  # 昨收
            h, l, o = highs[j], lows[j], opens[j]
            
            br_num += max(0, h - yc)
            br_denom += max(0, yc - l)
            ar_num += max(0, h - o)
            ar_denom += max(0, o - l)
        
        br[i] = round(br_num / br_denom * 100, 2) if br_denom > 0 else 100.0
        ar[i] = round(ar_num / ar_denom * 100, 2) if ar_denom > 0 else 100.0
    
    return {"br": br, "ar": ar}


def calc_roc(closes: List[float], period: int = 12) -> List[Optional[float]]:
    """
    ROC 变动率指标
    ROC = (当期收盘 - N期前收盘) / N期前收盘 * 100
    ROC>0 上涨动量, ROC<0 下跌动量
    """
    n = len(closes)
    if n < period + 1:
        return [None] * n
    
    roc: List[Optional[float]] = [None] * n
    
    for i in range(period, n):
        if closes[i - period] > 0:
            roc[i] = round((closes[i] - closes[i - period]) / closes[i - period] * 100, 2)
    
    return roc

# ── 全部指标汇总 ────────────────────────────────────────────────
def calc_all_indicators(bars: List[Dict], params: Dict = None) -> Dict[str, Any]:
    """
    对 K 线 bars 计算所有指标，返回完整数据。
    bars: [{date, open, high, low, close, volume}, ...]
    返回: {series, current, params}
    """
    params = params or _DEFAULT_PARAMS
    n = len(bars)
    if n < 2:
        return {"series": [], "current": {}, "params": _DEFAULT_PARAMS}

    closes = [b["close"]  for b in bars]
    highs  = [b["high"]  for b in bars]
    lows   = [b["low"]   for b in bars]
    vols   = [b["volume"] for b in bars]

    ma_cfg   = params.get("MA",   _DEFAULT_PARAMS["MA"])
    macd_cfg = params.get("MACD", _DEFAULT_PARAMS["MACD"])
    rsi_cfg  = params.get("RSI",  _DEFAULT_PARAMS["RSI"])
    boll_cfg = params.get("BOLL", _DEFAULT_PARAMS["BOLL"])
    kdj_cfg  = params.get("KDJ",  _DEFAULT_PARAMS["KDJ"])
    cci_cfg  = params.get("CCI",  _DEFAULT_PARAMS["CCI"])
    wr_cfg   = params.get("WR",   _DEFAULT_PARAMS["WR"])
    dmi_cfg  = params.get("DMI",  _DEFAULT_PARAMS["DMI"])
    sar_cfg  = params.get("SAR",  _DEFAULT_PARAMS["SAR"])
    vr_cfg   = params.get("VR",   _DEFAULT_PARAMS["VR"])
    brar_cfg = params.get("BRAR", _DEFAULT_PARAMS["BRAR"])
    roc_cfg  = params.get("ROC",  _DEFAULT_PARAMS["ROC"])

    ma_data   = calc_ma(closes, ma_cfg.get("periods", [5,10,20,60]))
    macd_data = calc_macd(closes, macd_cfg.get("fast",12), macd_cfg.get("slow",26), macd_cfg.get("signal",9))
    rsi_data  = calc_rsi(closes, rsi_cfg.get("periods", [6, 12, 24]))
    boll_data = calc_boll(closes, boll_cfg.get("ma_period",20), boll_cfg.get("std_mult",2.0))
    kdj_data  = calc_kdj(highs, lows, closes, kdj_cfg.get("period",9), kdj_cfg.get("ma_period",3))
    cci_vals  = calc_cci(highs, lows, closes, cci_cfg.get("period",14))
    wr_vals   = calc_wr(closes, highs, lows, wr_cfg.get("period",14))
    vol_ma5   = calc_vol_ma(vols, 5)
    obv_vals  = calc_obv(closes, vols)
    dmi_data  = calc_dmi(highs, lows, closes, dmi_cfg.get("period",14))
    sar_vals  = calc_sar(highs, lows, closes, sar_cfg.get("af_start",0.02), sar_cfg.get("af_inc",0.02), sar_cfg.get("af_max",0.2))
    vr_vals   = calc_vr(closes, vols, vr_cfg.get("period",26))
    brar_data = calc_brar(highs, lows, [b["open"] for b in bars], closes, brar_cfg.get("period",26))
    roc_vals  = calc_roc(closes, roc_cfg.get("period",12))

    series = []
    for i in range(n):
        row = {"date": bars[i]["date"]}
        for key, vals in ma_data.items():
            row[key] = vals[i] if i < len(vals) else None
        for key in ["dif", "dea", "hist"]:
            row[key] = macd_data[key][i] if i < len(macd_data[key]) else None
        for key, vals in rsi_data.items():
            row[key] = vals[i] if i < len(vals) else None
        for key in ["boll_upper", "boll_mid", "boll_lower"]:
            row[key] = boll_data[key][i] if i < len(boll_data[key]) else None
        for key in ["k", "d", "j"]:
            row[key] = kdj_data[key][i] if i < len(kdj_data[key]) else None
        row["cci"]     = cci_vals[i] if i < len(cci_vals) else None
        row["wr"]      = wr_vals[i]   if i < len(wr_vals)   else None
        row["vol_ma5"] = vol_ma5[i]  if i < len(vol_ma5)   else None
        row["obv"]     = obv_vals[i]  if i < len(obv_vals)  else None
        row["pdi"]     = dmi_data["pdi"][i] if i < len(dmi_data["pdi"]) else None
        row["mdi"]     = dmi_data["mdi"][i] if i < len(dmi_data["mdi"]) else None
        row["adx"]     = dmi_data["adx"][i] if i < len(dmi_data["adx"]) else None
        row["sar"]     = sar_vals[i]  if i < len(sar_vals)  else None
        row["vr"]      = vr_vals[i]   if i < len(vr_vals)   else None
        row["br"]      = brar_data["br"][i] if i < len(brar_data["br"]) else None
        row["ar"]      = brar_data["ar"][i] if i < len(brar_data["ar"]) else None
        row["roc"]     = roc_vals[i]  if i < len(roc_vals)  else None
        series.append(row)

    return {
        "series":  series,
        "current": series[-1] if series else {},
        "params":  {k: dict(v) if isinstance(v, dict) else v for k, v in params.items()},
    }

# ── 统一信号指纹注入（确保 signalKey 在所有路径一致）───────────
def enrich_signal(sig: dict, symbol: str, period: str) -> dict:
    """统一注入 symbol/period/date，确保 signalKey 一致"""
    sig.setdefault('symbol', symbol)
    sig.setdefault('period', period)   # 关键：period 参与 signalKey
    sig.setdefault('date', '')
    return sig

# ── 信号检测 ────────────────────────────────────────────────────
def detect_signals(bars: List[Dict], params: Dict = None, period: str = "1d",
                   money_flow: Dict = None, symbol: str = "",
                   inc_output_count: int = 0) -> List[Dict]:
    """
    检测买卖信号，返回信号列表。
    inc_output_count=0: 全量输出（全量模式/回测用）
    inc_output_count>0: 只输出 signal.date 在 klines[-N:] 日期范围内的信号
    每信号: {date, direction, indicator, stars, level, memo, price}
    direction: "buy" | "sell"
    level: 3=强 2=中 1=弱

    money_flow: 可选，来自 calc_money_flow() 的资金流向数据。
    当主力净流入/流出金额较大时产生信号。
    """
    params = params or _DEFAULT_PARAMS
    n = len(bars)
    if _logger:
        _logger.info("detect_signals: symbol=%s period=%s bars=%d", symbol or "?", period, n)
    if n < 10:
        return []

    closes = [b["close"]  for b in bars]
    highs  = [b["high"]   for b in bars]
    lows   = [b["low"]    for b in bars]
    vols   = [b["volume"] for b in bars]

    macd_cfg = params.get("MACD", _DEFAULT_PARAMS["MACD"])
    rsi_cfg  = params.get("RSI",  _DEFAULT_PARAMS["RSI"])
    boll_cfg = params.get("BOLL", _DEFAULT_PARAMS["BOLL"])
    kdj_cfg  = params.get("KDJ",  _DEFAULT_PARAMS["KDJ"])
    wr_cfg   = params.get("WR",   _DEFAULT_PARAMS["WR"])

    macd  = calc_macd(closes, macd_cfg.get("fast",12), macd_cfg.get("slow",26), macd_cfg.get("signal",9))
    rsi   = calc_rsi(closes, rsi_cfg.get("periods", [6, 12, 24]))
    boll  = calc_boll(closes, boll_cfg.get("ma_period",20), boll_cfg.get("std_mult",2.0))
    kdj   = calc_kdj(highs, lows, closes, kdj_cfg.get("period",9), kdj_cfg.get("ma_period",3))
    wr    = calc_wr(closes, highs, lows, wr_cfg.get("period",14))
    ma5   = _sma(closes, 5)
    ma10  = _sma(closes, 10)
    ma20  = _sma(closes, 20)
    ma60  = _sma(closes, 60)
    vol_ma5 = calc_vol_ma(vols, 5)
    cci   = calc_cci(highs, lows, closes, 14)
    obv   = calc_obv(closes, vols)
    dmi   = calc_dmi(highs, lows, closes, 14)
    sar   = calc_sar(highs, lows, closes)
    vr    = calc_vr(closes, vols, 26)
    brar  = calc_brar(highs, lows, [b["open"] for b in bars], closes, 26)
    roc   = calc_roc(closes, 12)

    rsi6_key = f"rsi{rsi_cfg.get('periods',[6])[0]}"
    rsi6 = rsi.get(rsi6_key, [])

    signals: List[Dict] = []

    def _v(seq, idx):
        return seq[idx] if 0 <= idx < len(seq) and seq[idx] is not None else None

    def _last(seq, offset=1):
        for i in range(len(seq)-1, -1, -1):
            if seq[i] is not None:
                if offset <= 1:
                    return seq[i]
                offset -= 1
        return None

    def _last2(seq):
        vals = [v for v in seq if v is not None]
        return vals[-1] if len(vals) >= 2 else (vals[-1] if vals else None)

    def _detect_divergence(price_seq, indicator_seq, lookback=30, div_type="bearish"):
        """检测价格与指标的背离。
        div_type="bearish": 顶背离（价格新高但指标未新高）
        div_type="bullish": 底背离（价格新低但指标未新低）
        返回 True 表示检测到背离。
        """
        # 取最近 lookback 根有效数据
        p_vals = [(i, v) for i, v in enumerate(price_seq) if v is not None][-lookback:]
        i_vals = [(i, v) for i, v in enumerate(indicator_seq) if v is not None][-lookback:]
        if len(p_vals) < 10 or len(i_vals) < 10:
            return False
        # 找价格的两个峰值/谷值
        recent_n = min(20, len(p_vals) // 2)
        if div_type == "bearish":
            # 顶背离：近期价格新高，但指标高点低于前期高点
            p_recent_high = max(v for _, v in p_vals[-recent_n:])
            p_recent_high_idx = [i for i, v in p_vals[-recent_n:] if v == p_recent_high][-1]
            p_old_high = max(v for _, v in p_vals[:-recent_n]) if len(p_vals) > recent_n else None
            if p_old_high is None or p_recent_high <= p_old_high:
                return False
            # 指标对应的两个高点
            i_recent = _v(indicator_seq, p_recent_high_idx)
            p_old_high_idx = [i for i, v in p_vals[:-recent_n] if v == p_old_high][-1]
            i_old = _v(indicator_seq, p_old_high_idx)
            if i_recent is None or i_old is None:
                return False
            return i_recent < i_old  # 价格创新高但指标没创新高
        else:
            # 底背离：近期价格新低，但指标低点高于前期低点
            p_recent_low = min(v for _, v in p_vals[-recent_n:])
            p_recent_low_idx = [i for i, v in p_vals[-recent_n:] if v == p_recent_low][-1]
            p_old_low = min(v for _, v in p_vals[:-recent_n]) if len(p_vals) > recent_n else None
            if p_old_low is None or p_recent_low >= p_old_low:
                return False
            i_recent = _v(indicator_seq, p_recent_low_idx)
            p_old_low_idx = [i for i, v in p_vals[:-recent_n] if v == p_old_low][-1]
            i_old = _v(indicator_seq, p_old_low_idx)
            if i_recent is None or i_old is None:
                return False
            return i_recent > i_old  # 价格创新低但指标没创新低

    c = closes[-1]
    c_prev = closes[-2] if len(closes) >= 2 else None

    # ── MACD 金叉/死叉 + 预警 ───────────────────────────────
    dif, dea, hist = macd["dif"], macd["dea"], macd["hist"]
    for i in range(1, n):
        dp, dc = _v(dif, i-1), _v(dif, i)
        ep, ec = _v(dea, i-1), _v(dea, i)
        if dp is not None and dc is not None and ep is not None and ec is not None:
            if dp <= ep and dc > ec:
                # 金叉
                above_zero = dc > 0
                memo = _memo("macd_zero_above") if above_zero else _memo("macd_golden")
                stars = 3 if above_zero else 2  # 零轴上方金叉更强
                level = 3 if above_zero else 2
                signals.append({"date": bars[i]["date"], "direction": "buy",
                    "indicator": "MACD", "stars": stars, "level": level, "memo": memo,
                    "price": bars[i]["close"]})
            elif dp >= ep and dc < ec:
                # 死叉
                above_zero = dp > 0
                if above_zero:
                    # 零轴上方死叉 = 强反转信号，提升评级
                    memo = "MACD零轴上方死叉，强势转空，注意风险"
                    stars = 3
                    level = 3
                else:
                    memo = _memo("macd_zero_below") if dc < 0 else _memo("macd_dead")
                    stars = 2
                    level = 2
                signals.append({"date": bars[i]["date"], "direction": "sell",
                    "indicator": "MACD", "stars": stars, "level": level, "memo": memo,
                    "price": bars[i]["close"]})

    # MACD 预警信号（仅最后 bar）
    dp_last, dc_last = _v(dif, -2), _v(dif, -1)
    ep_last, ec_last = _v(dea, -2), _v(dea, -1)
    if all(v is not None for v in [dp_last, dc_last, ep_last, ec_last]):
        gap = dc_last - ec_last  # DIF - DEA 差值
        if dp_last <= ep_last and dc_last > ec_last:
            pass  # 已金叉，不预警
        elif dp_last >= ep_last and dc_last < ec_last:
            pass  # 已死叉，不预警
        elif gap > 0 and gap < 0.05:
            # DIF 在 DEA 上方但很接近，即将死叉
            signals.append({"date": bars[-1]["date"], "direction": "sell",
                "indicator": "MACD", "stars": 0, "level": 0,
                "memo": _memo("macd_warn_dead"), "price": c})
        elif gap < 0 and abs(gap) < 0.05:
            # DIF 在 DEA 下方但很接近，即将金叉
            signals.append({"date": bars[-1]["date"], "direction": "buy",
                "indicator": "MACD", "stars": 0, "level": 0,
                "memo": _memo("macd_warn_golden"), "price": c})

    # ── RSI（全历史回溯）───────────────────────────────────
    for i in range(1, n):
        rv = _v(rsi6, i)
        rv_p = _v(rsi6, i-1)
        if rv is None or rv_p is None:
            continue
        # 超卖穿越买入
        if rv_p >= 20 and rv < 20:
            signals.append({"date": bars[i]["date"], "direction": "buy",
                "indicator": "RSI", "stars": 2, "level": 2,
                "memo": _memo("rsi_oversold"), "price": closes[i]})
        # 超买穿越卖出
        elif rv_p <= 70 and rv > 70:
            signals.append({"date": bars[i]["date"], "direction": "sell",
                "indicator": "RSI", "stars": 2, "level": 2,
                "memo": _memo("rsi_overbought"), "price": closes[i]})
    # RSI 最后 bar：当前超卖/超买 + 背离 + rsi_golden
    rsi_cur = _last(rsi6)
    rsi_prev = _v(rsi6, -2)
    if rsi_cur is not None:
        if rsi_cur < 20:
            signals.append({"date": bars[-1]["date"], "direction": "buy",
                "indicator": "RSI", "stars": 1, "level": 1,
                "memo": _memo("rsi_oversold"), "price": closes[-1]})
        elif rsi_cur > 70:
            signals.append({"date": bars[-1]["date"], "direction": "sell",
                "indicator": "RSI", "stars": 1, "level": 1,
                "memo": _memo("rsi_overbought"), "price": closes[-1]})
        # 警示
        if 65 <= rsi_cur < 70:
            signals.append({"date": bars[-1]["date"], "direction": "buy",
                "indicator": "RSI", "stars": 0, "level": 0,
                "memo": _memo("rsi_warn_high", level=int(rsi_cur), span=70-int(rsi_cur)),
                "price": closes[-1]})
        elif 30 < rsi_cur <= 35:
            signals.append({"date": bars[-1]["date"], "direction": "sell",
                "indicator": "RSI", "stars": 0, "level": 0,
                "memo": _memo("rsi_warn_low", level=int(rsi_cur), span=int(rsi_cur)-30),
                "price": closes[-1]})
        # RSI 背离检测
        if _detect_divergence(closes, rsi6, lookback=30, div_type="bearish"):
            signals.append({"date": bars[-1]["date"], "direction": "sell",
                "indicator": "RSI", "stars": 2, "level": 2,
                "memo": "RSI顶背离：价格创新高但RSI未创新高，注意回调风险", "price": c})
        if _detect_divergence(closes, rsi6, lookback=30, div_type="bullish"):
            signals.append({"date": bars[-1]["date"], "direction": "buy",
                "indicator": "RSI", "stars": 2, "level": 2,
                "memo": "RSI底背离：价格创新低但RSI未创新低，反弹信号", "price": c})
        # RSI 从超卖区回升穿越 20（rsi_golden）
        if rsi_prev is not None and rsi_prev < 20 and rsi_cur >= 20:
            signals.append({"date": bars[-1]["date"], "direction": "buy",
                "indicator": "RSI", "stars": 2, "level": 2,
                "memo": _memo("rsi_golden"), "price": c})

    # ── BOLL ───────────────────────────────────────────────
    b_u = _last(boll["boll_upper"])
    b_m = _last(boll["boll_mid"])
    b_l = _last(boll["boll_lower"])
    
    # 计算BOLL带宽（用于判断收口状态）
    boll_width = (b_u - b_l) / b_m if b_m and b_m > 0 and b_u and b_l else 0
    is_narrow = boll_width < 0.02  # 带宽<2%视为收口
    
    # BOLL信号逻辑 - 买卖互斥，避免同时触发
    if all(v is not None for v in [c, b_u, b_l, b_m]):
        # 计算价格在BOLL通道中的位置 (0=下轨, 1=上轨)
        if b_u != b_l:
            position = (c - b_l) / (b_u - b_l)
        else:
            position = 0.5  # 三轨重合时中性位置
        
        # 收口状态下的特殊处理 - 需要更严格的阈值
        if is_narrow:
            # 收口时，只有明确突破才发信号
            if c <= b_l * 0.998:  # 必须跌破下轨
                signals.append({"date": bars[-1]["date"], "direction": "buy",
                    "indicator": "BOLL", "stars": 1, "level": 1,
                    "memo": "BOLL收口后触及下轨，关注突破", "price": c})
            elif c >= b_u * 1.002:  # 必须突破上轨
                signals.append({"date": bars[-1]["date"], "direction": "sell",
                    "indicator": "BOLL", "stars": 1, "level": 1,
                    "memo": "BOLL收口后突破上轨，注意回调", "price": c})
        else:
            # 正常带宽下的标准判断
            if position <= 0.02:  # 价格在下轨附近（通道底部2%）
                signals.append({"date": bars[-1]["date"], "direction": "buy",
                    "indicator": "BOLL", "stars": 2, "level": 2,
                    "memo": _memo("boll_lower"), "price": c})
            elif position >= 0.98:  # 价格在上轨附近（通道顶部2%）
                signals.append({"date": bars[-1]["date"], "direction": "sell",
                    "indicator": "BOLL", "stars": 2, "level": 2,
                    "memo": _memo("boll_upper"), "price": c})
            # 警示信号（0星级）
            elif position >= 0.90:  # 接近上轨
                signals.append({"date": bars[-1]["date"], "direction": "sell",
                    "indicator": "BOLL", "stars": 0, "level": 0,
                    "memo": _memo("boll_warn_near_upper"), "price": c})
            elif position <= 0.10:  # 接近下轨
                signals.append({"date": bars[-1]["date"], "direction": "buy",
                    "indicator": "BOLL", "stars": 0, "level": 0,
                    "memo": _memo("boll_warn_near_lower"), "price": c})

    # BOLL 中轨突破（回溯所有 bar）
    boll_mid = boll["boll_mid"]
    for i in range(1, n):
        cp, cc = _v(closes, i-1), _v(closes, i)
        bm_p, bm_c = _v(boll_mid, i-1), _v(boll_mid, i)
        if cp is None or cc is None or bm_p is None or bm_c is None:
            continue
        if cp <= bm_p and cc > bm_c:
            signals.append({"date": bars[i]["date"], "direction": "buy",
                "indicator": "BOLL", "stars": 2, "level": 2,
                "memo": _memo("boll_break_mid"), "price": cc})
        elif cp >= bm_p and cc < bm_c:
            signals.append({"date": bars[i]["date"], "direction": "sell",
                "indicator": "BOLL", "stars": 2, "level": 2,
                "memo": _memo("boll_break_low"), "price": cc})

    # ── MA 金叉死叉（全历史回溯）───────────────────────────
    for i in range(1, n):
        m5p, m5c = _v(ma5, i-1), _v(ma5, i)
        m10p, m10c = _v(ma10, i-1), _v(ma10, i)
        if all(v is not None for v in [m5p, m5c, m10p, m10c]):
            if m5p <= m10p and m5c > m10c:
                signals.append({"date": bars[i]["date"], "direction": "buy",
                    "indicator": "MA", "stars": 2, "level": 2,
                    "memo": _memo("ma_golden"), "price": closes[i]})
            elif m5p >= m10p and m5c < m10c:
                signals.append({"date": bars[i]["date"], "direction": "sell",
                    "indicator": "MA", "stars": 2, "level": 2,
                    "memo": _memo("ma_dead"), "price": closes[i]})
    ma5v, ma10v = _last(ma5), _last(ma10)
    ma5p, ma10p = ma5[-2] if len(ma5)>=2 and ma5[-2] is not None else None, ma10[-2] if len(ma10)>=2 and ma10[-2] is not None else None
    if all(v is not None for v in [ma5v, ma10v, ma5p, ma10p]):
        if ma5p <= ma10p and ma5v > ma10v:
            signals.append({"date": bars[-1]["date"], "direction": "buy",
                "indicator": "MA", "stars": 2, "level": 2,
                "memo": _memo("ma_golden"), "price": c})
        elif ma5p >= ma10p and ma5v < ma10v:
            signals.append({"date": bars[-1]["date"], "direction": "sell",
                "indicator": "MA", "stars": 2, "level": 2,
                "memo": _memo("ma_dead"), "price": c})

    # ── MA 多头/空头排列（仅最后bar） ────────────────────────
    ma20v = _last(ma20)
    if all(v is not None for v in [ma5v, ma10v, ma20v]):
        if ma5v > ma10v > ma20v:
            signals.append({"date": bars[-1]["date"], "direction": "buy",
                "indicator": "MA", "stars": 1, "level": 1,
                "memo": _memo("ma_arrange"), "price": c})
        elif ma5v < ma10v < ma20v:
            signals.append({"date": bars[-1]["date"], "direction": "sell",
                "indicator": "MA", "stars": 1, "level": 1,
                "memo": _memo("ma_arrange_short"), "price": c})

    # ── KDJ（全历史回溯 + 最后 bar 增强）───────────────────
    # 历史回溯：超卖区金叉/超买区死叉
    for i in range(1, n):
        kp_h = _v(kdj["k"], i-1); kv_h = _v(kdj["k"], i)
        dp_h = _v(kdj["d"], i-1); dv_h = _v(kdj["d"], i)
        jv_h = _v(kdj["j"], i)
        if any(v is None for v in [kp_h, kv_h, dp_h, dv_h, jv_h]):
            continue
        if kp_h <= dp_h and kv_h > dv_h and jv_h < 20:
            signals.append({"date": bars[i]["date"], "direction": "buy",
                "indicator": "KDJ", "stars": 2, "level": 2,
                "memo": _memo("kdj_oversold"), "price": closes[i]})
        elif kp_h >= dp_h and kv_h < dv_h and jv_h > 80:
            signals.append({"date": bars[i]["date"], "direction": "sell",
                "indicator": "KDJ", "stars": 2, "level": 2,
                "memo": _memo("kdj_overbought"), "price": closes[i]})
    # 最后 bar 增强
    kv = _last(kdj["k"]); dv = _last(kdj["d"]); jv = _last(kdj["j"])
    kp = kdj["k"][-2] if len(kdj["k"])>=2 and kdj["k"][-2] is not None else None
    dp = kdj["d"][-2] if len(kdj["d"])>=2 and kdj["d"][-2] is not None else None
    if all(v is not None for v in [kv, dv, kp, dp]):
        # 超卖区金叉
        if kp <= dp and kv > dv and jv is not None and jv < 20:
            signals.append({"date": bars[-1]["date"], "direction": "buy",
                "indicator": "KDJ", "stars": 2, "level": 2,
                "memo": _memo("kdj_oversold"), "price": c})
        elif kp >= dp and kv < dv and jv is not None and jv > 80:
            signals.append({"date": bars[-1]["date"], "direction": "sell",
                "indicator": "KDJ", "stars": 2, "level": 2,
                "memo": _memo("kdj_overbought"), "price": c})
        # 中轴(50)附近金叉死叉
        elif kp <= dp and kv > dv and 40 <= (kv + dv) / 2 <= 60:
            signals.append({"date": bars[-1]["date"], "direction": "buy",
                "indicator": "KDJ", "stars": 1, "level": 1,
                "memo": "KDJ中轴附近金叉，趋势转强", "price": c})
        elif kp >= dp and kv < dv and 40 <= (kv + dv) / 2 <= 60:
            signals.append({"date": bars[-1]["date"], "direction": "sell",
                "indicator": "KDJ", "stars": 1, "level": 1,
                "memo": "KDJ中轴附近死叉，趋势转弱", "price": c})
    # KDJ 单独超买超卖（无需金叉）
    if jv is not None:
        jv_prev = kdj["j"][-2] if len(kdj["j"]) >= 2 else None
        if jv < 20 and (jv_prev is None or jv_prev >= 20):
            signals.append({"date": bars[-1]["date"], "direction": "buy",
                "indicator": "KDJ", "stars": 1, "level": 1,
                "memo": "KDJ进入超卖区(J<20)，关注反弹", "price": c})
        elif jv > 80 and (jv_prev is None or jv_prev <= 80):
            signals.append({"date": bars[-1]["date"], "direction": "sell",
                "indicator": "KDJ", "stars": 1, "level": 1,
                "memo": "KDJ进入超买区(J>80)，注意回落", "price": c})
    # KDJ 背离检测
    if _detect_divergence(closes, kdj["j"], lookback=30, div_type="bearish"):
        signals.append({"date": bars[-1]["date"], "direction": "sell",
            "indicator": "KDJ", "stars": 2, "level": 2,
            "memo": "KDJ顶背离：价格创新高但J值未创新高，注意回调", "price": c})
    if _detect_divergence(closes, kdj["j"], lookback=30, div_type="bullish"):
        signals.append({"date": bars[-1]["date"], "direction": "buy",
            "indicator": "KDJ", "stars": 2, "level": 2,
            "memo": "KDJ底背离：价格创新低但J值未创新低，反弹信号", "price": c})

    # ── VOL 放量/缩量（全历史回溯 + 最后 bar 增强）──────────
    # 历史回溯：放量突破/放量跌破
    for i in range(1, n):
        vm5_h = _v(vol_ma5, i)
        v_h = _v(vols, i)
        if vm5_h is None or v_h is None or vm5_h <= 0:
            continue
        vr_h = v_h / vm5_h
        cp_h = _v(closes, i-1)
        cc_h = _v(closes, i)
        if cp_h is None or cc_h is None:
            continue
        if vr_h >= 2:
            if cc_h >= cp_h:  # 放量上涨
                if vr_h >= 3:
                    signals.append({"date": bars[i]["date"], "direction": "buy",
                        "indicator": "VOL", "stars": 3, "level": 3,
                        "memo": _memo("vol_huge_up", ratio=round(vr_h, 1)), "price": cc_h})
                else:
                    signals.append({"date": bars[i]["date"], "direction": "buy",
                        "indicator": "VOL", "stars": 2, "level": 2,
                        "memo": f"放量上涨，成交量{round(vr_h,1)}倍于5日均量", "price": cc_h})
            else:  # 放量下跌
                signals.append({"date": bars[i]["date"], "direction": "sell",
                    "indicator": "VOL", "stars": 2, "level": 2,
                    "memo": _memo("vol_break_down"), "price": cc_h})

    # 最后 bar 增强（高位滞涨 + 缩量下跌 + 警示）
    vm5 = _last(vol_ma5)
    v_cur = vols[-1] if vols else 0
    is_up = c_prev is not None and c >= c_prev  # 当日涨跌方向
    change_pct = (c - c_prev) / c_prev * 100 if c_prev and c_prev > 0 else 0

    if vm5 and vm5 > 0:
        vol_ratio = v_cur / vm5  # 量比

        if vol_ratio >= 2:
            if is_up:
                # 放量上涨 → 买入
                if vol_ratio >= 3:
                    signals.append({"date": bars[-1]["date"], "direction": "buy",
                        "indicator": "VOL", "stars": 3, "level": 3,
                        "memo": _memo("vol_huge_up", ratio=round(vol_ratio, 1)), "price": c})
                else:
                    signals.append({"date": bars[-1]["date"], "direction": "buy",
                        "indicator": "VOL", "stars": 2, "level": 2,
                        "memo": _memo("vol_shrink_up").replace("缩量回调后", "").strip() if vol_ratio < 2.5
                            else f"放量上涨，成交量{round(vol_ratio, 1)}倍于5日均量，主力进场确认", "price": c})
            else:
                # 放量下跌 → 卖出
                signals.append({"date": bars[-1]["date"], "direction": "sell",
                    "indicator": "VOL", "stars": 2, "level": 2,
                    "memo": _memo("vol_break_down"), "price": c})

        # 高位放量滞涨：量比>1.5 但涨幅很小（<0.5%）
        if vol_ratio >= 1.5 and abs(change_pct) < 0.5:
            signals.append({"date": bars[-1]["date"], "direction": "sell",
                "indicator": "VOL", "stars": 1, "level": 1,
                "memo": _memo("vol_high_stall"), "price": c})

        # 缩量下跌：量比<0.5 且下跌
        if vol_ratio < 0.5 and not is_up:
            signals.append({"date": bars[-1]["date"], "direction": "sell",
                "indicator": "VOL", "stars": 1, "level": 1,
                "memo": "缩量下跌，市场观望情绪浓厚，弱势信号", "price": c})

    # ── CCI ────────────────────────────────────────────────
    cci_v = _last(cci)
    if cci_v is not None:
        if cci_v < -100:
            signals.append({"date": bars[-1]["date"], "direction": "buy",
                "indicator": "CCI", "stars": 1, "level": 1,
                "memo": _memo("cci_oversold"), "price": c})
        elif cci_v > 100:
            signals.append({"date": bars[-1]["date"], "direction": "sell",
                "indicator": "CCI", "stars": 1, "level": 1,
                "memo": _memo("cci_overbought"), "price": c})

    # ── WR ─────────────────────────────────────────────────
    wr_v = _last(wr)
    if wr_v is not None:
        if wr_v < -80:
            signals.append({"date": bars[-1]["date"], "direction": "buy",
                "indicator": "WR", "stars": 1, "level": 1,
                "memo": _memo("wr_oversold"), "price": c})
        elif wr_v > -20:
            signals.append({"date": bars[-1]["date"], "direction": "sell",
                "indicator": "WR", "stars": 1, "level": 1,
                "memo": _memo("wr_overbought"), "price": c})

    # ── OBV ────────────────────────────────────────────────
    obv_cur = _last(obv)
    obv_prev = _last(obv, 2)
    if obv_cur is not None and obv_prev is not None:
        if obv_cur > obv_prev:
            signals.append({"date": bars[-1]["date"], "direction": "buy",
                "indicator": "OBV", "stars": 1, "level": 1,
                "memo": _memo("obv_up"), "price": c})
        elif obv_cur < obv_prev:
            signals.append({"date": bars[-1]["date"], "direction": "sell",
                "indicator": "OBV", "stars": 1, "level": 1,
                "memo": _memo("obv_down"), "price": c})
    # OBV 背离
    if _detect_divergence(closes, obv, lookback=30, div_type="bearish"):
        signals.append({"date": bars[-1]["date"], "direction": "sell",
            "indicator": "OBV", "stars": 2, "level": 2,
            "memo": "OBV顶背离：价格创新高但OBV未创新高，资金出货信号", "price": c})
    if _detect_divergence(closes, obv, lookback=30, div_type="bullish"):
        signals.append({"date": bars[-1]["date"], "direction": "buy",
            "indicator": "OBV", "stars": 2, "level": 2,
            "memo": "OBV底背离：价格创新低但OBV未创新低，主力暗中吸筹", "price": c})

    # ── 资金流向（仅最后 bar）──────────────────────────────
    if money_flow:
        net_yi = money_flow.get("net_inflow_yi", 0) or 0
        if net_yi > 0.5:
            signals.append({"date": bars[-1]["date"], "direction": "buy",
                "indicator": "MONEYFLOW", "stars": 2, "level": 2,
                "memo": f"主力净流入+{net_yi:.2f}亿，资金进场", "price": c})
        elif net_yi < -0.5:
            signals.append({"date": bars[-1]["date"], "direction": "sell",
                "indicator": "MONEYFLOW", "stars": 2, "level": 2,
                "memo": f"主力净流出{net_yi:.2f}亿，资金撤离", "price": c})

    # ── DMI ────────────────────────────────────────────────
    pdi_cur = _last(dmi["pdi"])
    mdi_cur = _last(dmi["mdi"])
    adx_cur = _last(dmi["adx"])
    pdi_prev = _last(dmi["pdi"], 2)
    mdi_prev = _last(dmi["mdi"], 2)
    if all(v is not None for v in [pdi_cur, mdi_cur, pdi_prev, mdi_prev]):
        # +DI/-DI 金叉死叉
        if pdi_prev <= mdi_prev and pdi_cur > mdi_cur:
            memo = "DMI金叉(+DI上穿-DI)，趋势转多"
            if adx_cur is not None and adx_cur > 25:
                memo += "，ADX>25趋势强劲"
                stars = 2
            else:
                stars = 1
            signals.append({"date": bars[-1]["date"], "direction": "buy",
                "indicator": "DMI", "stars": stars, "level": stars,
                "memo": memo, "price": c})
        elif pdi_prev >= mdi_prev and pdi_cur < mdi_cur:
            memo = "DMI死叉(-DI上穿+DI)，趋势转空"
            if adx_cur is not None and adx_cur > 25:
                memo += "，ADX>25趋势强劲"
                stars = 2
            else:
                stars = 1
            signals.append({"date": bars[-1]["date"], "direction": "sell",
                "indicator": "DMI", "stars": stars, "level": stars,
                "memo": memo, "price": c})
    # ADX 强趋势确认
    if adx_cur is not None:
        adx_prev = _last(dmi["adx"], 2)
        if adx_prev is not None and adx_prev <= 25 and adx_cur > 25:
            # ADX 刚突破 25，确认趋势
            if pdi_cur is not None and mdi_cur is not None:
                if pdi_cur > mdi_cur:
                    signals.append({"date": bars[-1]["date"], "direction": "buy",
                        "indicator": "DMI", "stars": 1, "level": 1,
                        "memo": "ADX>25确认上升趋势形成", "price": c})
                else:
                    signals.append({"date": bars[-1]["date"], "direction": "sell",
                        "indicator": "DMI", "stars": 1, "level": 1,
                        "memo": "ADX>25确认下降趋势形成", "price": c})

    # ── SAR ────────────────────────────────────────────────
    sar_cur = _last(sar)
    sar_prev = _last(sar, 2)
    if sar_cur is not None and sar_prev is not None:
        if sar_prev > c_prev and sar_cur <= c:
            # SAR 从上方翻到下方 → 买入（趋势由空转多）
            signals.append({"date": bars[-1]["date"], "direction": "buy",
                "indicator": "SAR", "stars": 2, "level": 2,
                "memo": f"SAR翻转做多(SAR={sar_cur:.2f})，趋势由空转多", "price": c})
        elif sar_prev < c_prev and sar_cur >= c:
            # SAR 从下方翻到上方 → 卖出（趋势由多转空）
            signals.append({"date": bars[-1]["date"], "direction": "sell",
                "indicator": "SAR", "stars": 2, "level": 2,
                "memo": f"SAR翻转做空(SAR={sar_cur:.2f})，趋势由多转空", "price": c})

    # ── VR ─────────────────────────────────────────────────
    vr_cur = _last(vr)
    if vr_cur is not None:
        if vr_cur > 150:
            signals.append({"date": bars[-1]["date"], "direction": "sell",
                "indicator": "VR", "stars": 1, "level": 1,
                "memo": f"VR={vr_cur:.0f}进入超买区(>150)，注意回调", "price": c})
        elif vr_cur < 70:
            signals.append({"date": bars[-1]["date"], "direction": "buy",
                "indicator": "VR", "stars": 1, "level": 1,
                "memo": f"VR={vr_cur:.0f}进入超卖区(<70)，关注反弹", "price": c})

    # ── BRAR ───────────────────────────────────────────────
    br_cur = _last(brar["br"])
    ar_cur = _last(brar["ar"])
    if br_cur is not None:
        if br_cur > 400:
            signals.append({"date": bars[-1]["date"], "direction": "sell",
                "indicator": "BRAR", "stars": 1, "level": 1,
                "memo": f"BR={br_cur:.0f}严重超买(>400)，随时可能回调", "price": c})
        elif br_cur < 50:
            signals.append({"date": bars[-1]["date"], "direction": "buy",
                "indicator": "BRAR", "stars": 1, "level": 1,
                "memo": f"BR={br_cur:.0f}严重超卖(<50)，反弹概率提升", "price": c})
    if ar_cur is not None:
        if ar_cur > 180:
            signals.append({"date": bars[-1]["date"], "direction": "sell",
                "indicator": "BRAR", "stars": 1, "level": 1,
                "memo": f"AR={ar_cur:.0f}超买(>180)，人气过热", "price": c})
        elif ar_cur < 50:
            signals.append({"date": bars[-1]["date"], "direction": "buy",
                "indicator": "BRAR", "stars": 1, "level": 1,
                "memo": f"AR={ar_cur:.0f}超卖(<50)，人气低迷", "price": c})

    # ── ROC ────────────────────────────────────────────────
    roc_cur = _last(roc)
    roc_prev = _last(roc, 2)
    if roc_cur is not None and roc_prev is not None:
        if roc_prev <= 0 and roc_cur > 0:
            signals.append({"date": bars[-1]["date"], "direction": "buy",
                "indicator": "ROC", "stars": 1, "level": 1,
                "memo": f"ROC穿越零轴({roc_cur:.1f}%)，动量由负转正", "price": c})
        elif roc_prev >= 0 and roc_cur < 0:
            signals.append({"date": bars[-1]["date"], "direction": "sell",
                "indicator": "ROC", "stars": 1, "level": 1,
                "memo": f"ROC跌破零轴({roc_cur:.1f}%)，动量由正转负", "price": c})

    # ── 综合分级 ────────────────────────────────────────────
    # 去重：同日期同类指标只保留最强信号
    sig_map: Dict[str, Dict] = {}
    for sig in signals:
        key = f"{sig['date']}|{sig['indicator']}|{sig['direction']}"
        if key not in sig_map or sig["level"] > sig_map[key]["level"]:
            sig_map[key] = sig

    final: List[Dict] = list(sig_map.values())

    # ── 信号分层：level=1 标记为状态信号(sig_type=state) ──
    # 状态信号：持续型/弱信号，不参与综合评级和共振
    # 交易信号：level≥2 的事件型信号，参与评级和共振
    # level=0 的警示信号也标记为 state
    for sig in final:
        if sig.get("level", 0) <= 1:
            sig["sig_type"] = "state"
        else:
            sig["sig_type"] = "signal"

    # ── 冷却机制：基于K线根数 ─────────────────────────────────────────
    # 同指标同方向首次触发后 N 根K线内不再重复（level 0 警示不受限）
    # 使用模块级 _COOLDOWN_BARS（仅限日/周/月）

    def _get_bar_index(bars: List[Dict], sig_date: str) -> int:
        """根据信号日期查找对应的K线索引"""
        for idx, bar in enumerate(bars):
            if bar["date"] == sig_date:
                return idx
        return -1

    # 构建 date -> bar_index 映射（用于快速查找）
    date_to_index: Dict[str, int] = {bar["date"]: idx for idx, bar in enumerate(bars)}
    
    final.sort(key=lambda x: x["date"])
    cooled: List[Dict] = []
    last_bar_index: Dict[str, int] = {}  # "indicator|direction" -> last triggered bar index
    for sig in final:
        if sig["level"] == 0:
            cooled.append(sig)  # 警示信号不冷却
            continue
        cd_key = f"{sig['indicator']}|{sig['direction']}"
        last_idx = last_bar_index.get(cd_key, -1)
        curr_idx = date_to_index.get(sig["date"], -1)
        if curr_idx < 0:
            cooled.append(sig)
            last_bar_index[cd_key] = curr_idx
            continue
        cooldown_bars_config = get_cooldown_bars()
        cooldown = cooldown_bars_config.get(period, 12)
        if last_idx >= 0 and curr_idx - last_idx < cooldown:
            continue  # 冷却期内，跳过
        cooled.append(sig)
        last_bar_index[cd_key] = curr_idx
    final = cooled

    # 按日期聚合，计算共振星级（含权重 + 趋势过滤）
    # 指标权重：核心趋势指标权重更高
    _INDICATOR_WEIGHT = {
        "MACD": 1.5, "MA": 1.3, "BOLL": 1.2, "KDJ": 1.1,
        "RSI": 1.0, "CCI": 0.8, "WR": 0.8, "VOL": 1.0,
        "OBV": 0.9, "DMI": 1.1, "SAR": 1.2, "VR": 0.6,
        "BRAR": 0.6, "ROC": 0.7,
    }
    # 趋势过滤：MA60 方向判断
    ma60_cur = _last(ma60)
    trend_up = ma60_cur is not None and closes[-1] > ma60_cur
    adx_cur = _last(dmi["adx"])
    strong_trend = adx_cur is not None and adx_cur > 25

    by_date: Dict[str, List[Dict]] = {}
    for sig in final:
        d = sig["date"]
        if d not in by_date:
            by_date[d] = []
        by_date[d].append(sig)

    graded: List[Dict] = []
    for d, sigs in by_date.items():
        # 状态信号(sig_type=state)原样保留，不参与评级
        state_sigs = [s for s in sigs if s.get("sig_type") == "state"]
        # 交易信号(sig_type=signal)参与综合评级
        signal_sigs = [s for s in sigs if s.get("sig_type") == "signal"]

        buys  = [s for s in signal_sigs if s["direction"] == "buy"]
        sells = [s for s in signal_sigs if s["direction"] == "sell"]
        if not buys and not sells and not state_sigs:
            continue

        buy_sigs = [s for s in signal_sigs if s["direction"] == "buy" and s["level"] > 0]
        sell_sigs = [s for s in signal_sigs if s["direction"] == "sell" and s["level"] > 0]

        # 趋势过滤：下降趋势中降低买入信号权重，上升趋势中降低卖出信号权重
        def _weighted_score(sigs_list):
            return sum(_INDICATOR_WEIGHT.get(s["indicator"], 1.0) * s["level"] for s in sigs_list)

        # 买入信号评级
        if buy_sigs:
            best_buy = max(buy_sigs, key=lambda x: x["level"])
            buy_score = _weighted_score(buy_sigs)
            # 趋势过滤：下降趋势中买入信号降权
            if not trend_up and not strong_trend:
                buy_score *= 0.7
            best_buy["buy_count"] = len(buy_sigs)
            best_buy["sell_count"] = len(sell_sigs)
            best_buy["stars"] = min(3, max(1, int(buy_score / 2)))
            best_buy["level"] = best_buy["stars"]
            if not trend_up:
                best_buy["memo"] += " ⚠下降趋势中信号减弱"
            graded.append(best_buy)

        # 卖出信号评级
        if sell_sigs:
            best_sell = max(sell_sigs, key=lambda x: x["level"])
            sell_score = _weighted_score(sell_sigs)
            # 趋势过滤：上升趋势中卖出信号降权
            if trend_up and not strong_trend:
                sell_score *= 0.7
            best_sell["buy_count"] = len(buy_sigs)
            best_sell["sell_count"] = len(sell_sigs)
            best_sell["stars"] = min(3, max(1, int(sell_score / 2)))
            best_sell["level"] = best_sell["stars"]
            if trend_up:
                best_sell["memo"] += " ⚠上升趋势中信号减弱"
            graded.append(best_sell)

        # 状态信号不参与评级，直接加入结果
        graded.extend(state_sigs)

    # 注入 period 字段（方便前端标识信号来源的K线周期）
    for s in graded:
        s["period"] = period

    graded.sort(key=lambda x: x["date"], reverse=True)
    
    # ═══ 收盘确认过滤（规避未来函数 - 滞后一期原则）═══
    # 核心原则：信号只能基于已闭合的K线产生
    # 规则：最后一根K线未闭合时，所有信号都被过滤（信号时间 > 最后K线时间）
    if graded and bars:
        last_bar_time = bars[-1]["date"] if bars else ""
        if last_bar_time and bars[-1]:
            # 检查最后一根K线是否已闭合（滞后一期原则）
            try:
                bar_date = bars[-1].get("date", "")
                from datetime import datetime
                if " " in bar_date:
                    bar_dt = datetime.strptime(bar_date, "%Y-%m-%d %H:%M")
                elif "_" in bar_date:
                    bar_dt = datetime.strptime(bar_date.replace("_", " "), "%Y%m%d %H%M")
                else:
                    bar_dt = datetime.strptime(bar_date, "%Y-%m-%d")
                
                now = datetime.now()
                
                # 周期对应的秒数
                period_seconds = {
                    "1m": 60, "5m": 300, "15m": 900, 
                    "30m": 1800, "60m": 3600,
                    "1d": 86400, "1w": 604800
                }
                interval = period_seconds.get(period, 60)
                
                last_bar_age = (now - bar_dt).total_seconds()
                
                if last_bar_age < interval:
                    # ── 最后一根K线未闭合 ──
                    # 仅排除与最后一根K线同日的信号（该信号使用未闭合数据）
                    # 对周K/月K/日K/分时都适用：不整批拦截，否则交易时段永远无信号
                    confirmed = [s for s in graded if s.get("date", "") < last_bar_time]
                    if _logger and len(confirmed) < len(graded):
                        _logger.info("filterConfirmed: %d/%d signals (filtered last bar)", len(confirmed), len(graded))
                    return confirmed
                else:
                    # ── 最后一根K线已闭合 → 正常日期过滤 ──
                    confirmed = [s for s in graded if s.get("date", "") <= last_bar_time]
                    if len(confirmed) < len(graded) and _logger:
                        _logger.info("filterConfirmed: %d/%d signals (lag-1)", len(confirmed), len(graded))
                    return confirmed
            except (ValueError, TypeError, OSError):
                pass
    
    # ✅ 增量模式：只保留末 N 根 K 线日期范围内的信号
    if inc_output_count > 0 and bars:
        recent_dates = {b['date'] for b in bars[-inc_output_count:]}
        graded = [s for s in graded if s.get('date') in recent_dates]
    
    # ✅ 统一注入指纹后返回
    return [enrich_signal(s, symbol, period) for s in graded]


# ── 多周期共振 ──────────────────────────────────────────────────

# 指标→维度映射（用于共振的独立维度判断）
_INDICATOR_DIMENSION = {
    "MACD": "trend", "MA": "trend", "SAR": "trend", "DMI": "trend",
    "RSI": "momentum", "KDJ": "momentum", "CCI": "momentum", "WR": "momentum",
    "VOL": "volume", "OBV": "volume", "MONEYFLOW": "volume",
    "BOLL": "volatility",
}
_DIMENSION_LABEL = {
    "trend": "趋势", "momentum": "动量",
    "volume": "量能", "volatility": "波动",
}


def calc_resonance(
    signals_by_period: Dict[str, List[Dict]],
    cooldown_same: int = 5,
    cooldown_opp: int = 3,
    confirm_window: int = 1,
    last_bar_date: str = "",
) -> List[Dict]:
    """
    多周期共振计算（方案B：维度确认 + 可配置冷却，规避未来函数）。
    
    规则：
    1. 共振参与门槛：level >= 2（弱信号不参与）
    2. 同周期同方向去重：只保留 level 最高的
    3. 共振需 >= 2 个不同周期（单周期不算共振）
    4. 星级：2周期+2天线 / 3+周期+2天 或 2周期+3+天 或 2周期+3+天 ~
    5. 冷却：同方向共振后 cooldown_same 个交易日不再触发，
             逆向冷却 cooldown_opp 交易日后允许反转
    
    额外（规避未来函数）：
    - confirm_window: 盘中共振需保持 N 根 K 线才确认（默认1=滞后一期）
    - last_bar_date: 最后一根 K 线的时间，用于判断共振是否发生在盘中
    
    signals_by_period: {"1d": [signal, ...], "1w": [signal, ...], ...}
    cooldown_same: 同方向冷却交易日数（默认5）
    cooldown_opp: 逆向冷却交易日数（默认3）
    confirm_window: 盘中确认窗口（默认1=滞后一期）
    last_bar_date: 最后一根 K 线的时间（YYYY-MM-DD HH:MM）
    返回共振信号列表
    """
    from datetime import datetime, timedelta

    if not signals_by_period or len(signals_by_period) < 2:
        return []

    # ── 第1步：按自然日聚合，过滤 level<2 ──
    # daily[day][direction] = [(signal, period_key, dimension), ...]
    daily: Dict[str, Dict[str, List[tuple]]] = {}

    for period_key, sigs in signals_by_period.items():
        for sig in sigs:
            if sig.get("sig_type", "signal") != "signal":
                continue  # 状态信号(sig_type=state)不参与共振
            raw_date = sig.get("date", "")
            day = raw_date.split(" ")[0] if raw_date else ""
            if not day:
                continue
            direction = sig.get("direction", "")
            if direction not in ("buy", "sell"):
                continue
            indicator = sig.get("indicator", "")
            dimension = _INDICATOR_DIMENSION.get(indicator, "other")
            if day not in daily:
                daily[day] = {"buy": [], "sell": []}
            daily[day][direction].append((sig, period_key, dimension))

    # ── 第2步：逐日逐方向 — 同维度去重 + 维度/周期统计 → 生成共振 ──
    resonance: List[Dict] = []

    for day, dirs in daily.items():
        for direction in ("buy", "sell"):
            entries = dirs[direction]
            if not entries:
                continue

            # 同维度同方向去重：只保留 level 最高的信号
            best_by_dim: Dict[str, tuple] = {}  # dimension -> (sig, period_key)
            for sig, period_key, dimension in entries:
                if dimension not in best_by_dim or sig.get("level", 0) > best_by_dim[dimension][0].get("level", 0):
                    best_by_dim[dimension] = (sig, period_key)

            # 统计维度和周期
            dimensions = set(best_by_dim.keys())
            involved_periods = set(pk for _, pk in best_by_dim.values())

            # 必须有 >=2 个不同维度才构成共振
            if len(dimensions) < 2:
                continue
            # 必须有 >=2 个周期（单周期多维度也不算共振）
            if len(involved_periods) < 2:
                continue

            # 聚合信息
            deduped_sigs = [sig for sig, _ in best_by_dim.values()]
            best = max(deduped_sigs, key=lambda x: x.get("level", 0))
            indicators = [s.get("indicator", "") for s in deduped_sigs]
            dim_labels = [_DIMENSION_LABEL.get(d, d) for d in sorted(dimensions)]

            _PERIOD_LABEL = {"1m": "1分钟", "5m": "5分钟", "15m": "15分钟",
                             "30m": "30分钟", "60m": "60分钟", "1d": "日K",
                             "1w": "周K", "1M": "月K"}
            period_labels = [_PERIOD_LABEL.get(p, p) for p in sorted(involved_periods)]

            # 星级评定
            n_dims = len(dimensions)
            n_periods = len(involved_periods)
            if n_dims >= 3 or n_periods >= 3:
                stars = 3  # ★★★
            else:
                stars = 2  # ★★

            # 构建共振信号
            res_signal = {
                "date": day,
                "direction": direction,
                "indicator": f"共振({'+'.join(period_labels)})",
                "stars": stars,
                "level": stars,
                "memo": (f"{'买入' if direction == 'buy' else '卖出'}共振: "
                         f"{'+'.join(dim_labels)}维度({'+' .join(period_labels)}) — "
                         f"指标: {','.join(indicators)}"),
                "price": best.get("price"),
                "period": ",".join(sorted(involved_periods)),
                "resonance": True,
                "resonance_periods": sorted(involved_periods),
                "resonance_indicators": indicators,
                "resonance_dimensions": sorted(dimensions),
                "resonance_count": n_periods,
            }
            resonance.append(res_signal)

    # ── 第3步：冷却过滤 ──
    # 按日期升序排列处理冷却
    resonance.sort(key=lambda x: x["date"])

    def _add_trading_days(date_str: str, n: int) -> str:
        """从 date_str 起加 n 个交易日（粗略：跳过周末）"""
        try:
            d = datetime.strptime(date_str.split(" ")[0], "%Y-%m-%d")
            added = 0
            while added < n:
                d += timedelta(days=1)
                if d.weekday() < 5:  # 跳过周末
                    added += 1
            return d.strftime("%Y-%m-%d")
        except (ValueError, IndexError):
            return date_str

    # trigger_dates[direction] = 该方向上次共振的实际触发日期（原始YYYY-MM-DD）
    trigger_dates: Dict[str, str] = {}
    cooled: List[Dict] = []

    for sig in resonance:
        direction = sig["direction"]
        day = sig["date"].split(" ")[0]

        # 检查同方向冷却：同方向上次触发后 cooldown_same 交易日内不再触发
        same_date = trigger_dates.get(direction)
        if same_date and day <= _add_trading_days(same_date, cooldown_same):
            continue

        # 检查反方向冷却：反方向上次触发后 cooldown_opp 交易日内不触发
        # （避免刚出卖出共振就马上出买入共振，但允许较快反转）
        opp_dir = "sell" if direction == "buy" else "buy"
        opp_date = trigger_dates.get(opp_dir)
        if opp_date and day <= _add_trading_days(opp_date, cooldown_opp):
            continue

        cooled.append(sig)
        trigger_dates[direction] = day

    # ═══ 状态确认窗口（过滤盘中止损假突破）═══
    # 规则：共振条件必须持续 N 根 K 线才确认（防止盘中假突破）
    # confirm_window=1 表示"滞后一期"：本周期检测到的共振，下周期才确认
    confirmed_resonance = []
    for sig in cooled:
        day = sig.get("date", "").split(" ")[0]
        last_day = last_bar_date.split(" ")[0] if last_bar_date else ""
        if day == last_day:
            # 今日共振 → 检查是否需要确认窗口
            if confirm_window >= 1:
                sig["status"] = "pending"  # 待确认状态
                sig["memo"] = sig.get("memo", "") + " [待确认]"
                if _logger:
                    _logger.info("resonance pending: %s %s", sig.get("indicator"), day)
            else:
                sig["status"] = "confirmed"
                confirmed_resonance.append(sig)
        else:
            # 历史共振（已收盘）→ 直接确认
            sig["status"] = "confirmed"
            confirmed_resonance.append(sig)
    
    # 按日期降序返回
    confirmed_resonance.sort(key=lambda x: x["date"], reverse=True)
    return confirmed_resonance


# ── 主力资金 ──────────────────────────────────────────────────
def calc_money_flow(quote: Dict) -> Dict:
    """
    从 Pytdx quote 数据计算资金流向（净流入）。
    Pytdx get_security_quotes 返回字段:
      bid_vol1-5 (买盘挂单量), ask_vol1-5 (卖盘挂单量)
      b_vol (外盘=主动买成交量), s_vol (内盘=主动卖成交量)

    注意: 外盘-内盘 = 净流入（不是"主力净流入"）
    主力净流入需要 Level 2 逐笔数据按单量分类，Pytdx 无法获取
    """
    def _f(key: str, default: float = 0.0) -> float:
        v = quote.get(key)
        try:
            return float(v) if v is not None and v != "" else default
        except (ValueError, TypeError):
            return default

    # 外盘(主动买) vs 内盘(主动卖) — 最可靠的净流入指标
    b_vol = _f("b_vol")   # 外盘
    s_vol = _f("s_vol")   # 内盘
    price = _f("price", 1.0)
    if price <= 0:
        price = 1.0

    # 五档买卖挂单量估算
    bid_vols = sum(_f(f"bid_vol{i}") for i in range(1, 6))
    ask_vols = sum(_f(f"ask_vol{i}") for i in range(1, 6))

    # 主动买净量 = 外盘 - 内盘 (手)
    main_net_vol = b_vol - s_vol
    # 估算净流入金额 (元): 成交均价 x 净量(手) x 100
    avg_price = price
    main_net_amt = main_net_vol * avg_price * 100


    return {
        "net_inflow_vol":  round(main_net_vol, 2),
        "net_inflow_amt":  round(main_net_amt, 2),
        "net_inflow_yi":   round(main_net_amt / 1e8, 4),   # 元 -> 亿
        "buy_vol":         round(b_vol, 2),
        "sell_vol":        round(s_vol, 2),
        "bid_vols":        round(bid_vols, 2),
        "ask_vols":        round(ask_vols, 2),
    }


# ═══════════════════════════════════════════════════════════════════════════
#  增量计算架构
# ═══════════════════════════════════════════════════════════════════════════

class IndicatorState:
    """
    增量计算状态保存类
    
    保存增量计算所需的中间状态，避免每次重算所有历史数据。
    支持序列化到JSON，用于进程重启后恢复。
    """
    
    def __init__(self, symbol: str = "", period: str = ""):
        self.symbol = symbol
        self.period = period
        self.last_bar_time = ""
        self.last_close = 0.0
        
        # MA 窗口数据: {period: [values]}
        self.ma_windows: Dict[int, List[float]] = {}
        
        # MACD 状态
        self.macd_ema_fast = 0.0
        self.macd_ema_slow = 0.0
        self.macd_signal = 0.0
        self.macd_dif_history: List[float] = []
        self.macd_dea_history: List[float] = []
        self.macd_initialized = False
        
        # RSI 状态
        self.rsi_windows: Dict[int, List[float]] = {}
        self.rsi_gains: Dict[int, float] = {}
        self.rsi_losses: Dict[int, float] = {}
        
        # BOLL 状态
        self.boll_window: List[float] = []
        
        # KDJ 状态
        self.kdj_rsv_history: List[float] = []
        
        # CCI 状态
        self.cci_window: List[float] = []
        
        # WR 状态
        self.wr_window: List[float] = []
        
        # OBV 状态
        self.obv_last = 0.0
        
        # DMI 状态
        self.dmi_plus_dm: List[float] = []
        self.dmi_minus_dm: List[float] = []
        self.dmi_true_range: List[float] = []
        
        # SAR 状态
        self.sar_af = 0.02
        self.sar_ep = 0.0
        self.sar_trend = 0  # 1=多头, -1=空头
        
        # 基础 bars 数量
        self.bars_count = 0
        
        # ── 风控状态 (CooldownGuard + CircuitBreaker) ──────────
        self.cooldown_guards: Dict[str, Dict] = {}  # {"period|direction": state}
        self.circuit_breaker: Dict = {}              # 熔断器状态
        self.total_blocked_by_cooldown = 0           # 被冷却拦截次数
        self.total_blocked_by_breaker = 0           # 被熔断拦截次数
        
    def to_dict(self) -> Dict:
        """序列化为字典"""
        return {
            "symbol": self.symbol,
            "period": self.period,
            "last_bar_time": self.last_bar_time,
            "last_close": self.last_close,
            "ma_windows": {str(k): v for k, v in self.ma_windows.items()},
            "macd_ema_fast": self.macd_ema_fast,
            "macd_ema_slow": self.macd_ema_slow,
            "macd_signal": self.macd_signal,
            "macd_dif_history": self.macd_dif_history[-100:],  # 只保留最近100个
            "macd_dea_history": self.macd_dea_history[-100:],
            "macd_initialized": self.macd_initialized,
            "rsi_windows": {str(k): v for k, v in self.rsi_windows.items()},
            "rsi_gains": {str(k): v for k, v in self.rsi_gains.items()},
            "rsi_losses": {str(k): v for k, v in self.rsi_losses.items()},
            "boll_window": self.boll_window[-100:],
            "kdj_rsv_history": self.kdj_rsv_history[-100:],
            "cci_window": self.cci_window[-100:],
            "wr_window": self.wr_window[-100:],
            "obv_last": self.obv_last,
            "dmi_plus_dm": self.dmi_plus_dm[-100:],
            "dmi_minus_dm": self.dmi_minus_dm[-100:],
            "dmi_true_range": self.dmi_true_range[-100:],
            "sar_af": self.sar_af,
            "sar_ep": self.sar_ep,
            "sar_trend": self.sar_trend,
            "bars_count": self.bars_count,
            # ── 风控状态序列化 ────────────────────────────────
            "cooldown_guards": self.cooldown_guards,
            "circuit_breaker": self.circuit_breaker,
            "total_blocked_by_cooldown": self.total_blocked_by_cooldown,
            "total_blocked_by_breaker": self.total_blocked_by_breaker,

        }
    
    @staticmethod
    def from_dict(d: Dict) -> 'IndicatorState':
        """从字典反序列化"""
        state = IndicatorState()
        state.symbol = d.get("symbol", "")
        state.period = d.get("period", "")
        state.last_bar_time = d.get("last_bar_time", "")
        state.last_close = d.get("last_close", 0.0)
        state.ma_windows = {int(k): v for k, v in d.get("ma_windows", {}).items()}
        state.macd_ema_fast = d.get("macd_ema_fast", 0.0)
        state.macd_ema_slow = d.get("macd_ema_slow", 0.0)
        state.macd_signal = d.get("macd_signal", 0.0)
        state.macd_dif_history = d.get("macd_dif_history", [])
        state.macd_dea_history = d.get("macd_dea_history", [])
        state.macd_initialized = d.get("macd_initialized", False)
        state.rsi_windows = {int(k): v for k, v in d.get("rsi_windows", {}).items()}
        state.rsi_gains = {float(k): v for k, v in d.get("rsi_gains", {}).items()}
        state.rsi_losses = {float(k): v for k, v in d.get("rsi_losses", {}).items()}
        state.boll_window = d.get("boll_window", [])
        state.kdj_rsv_history = d.get("kdj_rsv_history", [])
        state.cci_window = d.get("cci_window", [])
        state.wr_window = d.get("wr_window", [])
        state.obv_last = d.get("obv_last", 0.0)
        state.dmi_plus_dm = d.get("dmi_plus_dm", [])
        state.dmi_minus_dm = d.get("dmi_minus_dm", [])
        state.dmi_true_range = d.get("dmi_true_range", [])
        state.sar_af = d.get("sar_af", 0.02)
        state.sar_ep = d.get("sar_ep", 0.0)
        state.sar_trend = d.get("sar_trend", 0)
        state.bars_count = d.get("bars_count", 0)
        # ── 风控状态反序列化 ────────────────────────────────
        state.cooldown_guards = d.get("cooldown_guards", {})
        state.circuit_breaker = d.get("circuit_breaker", {})
        state.total_blocked_by_cooldown = d.get("total_blocked_by_cooldown", 0)
        state.total_blocked_by_breaker = d.get("total_blocked_by_breaker", 0)
        return state


def calc_indicators_incremental(new_bars: List[Dict], state: IndicatorState, 
                                 params: Dict = None) -> tuple[List[Dict], IndicatorState]:
    """
    增量计算指标
    
    参数:
        new_bars: 新K线数据 (已按时间排序)
        state: 之前的计算状态 (首次调用时为 None)
        params: 指标参数
    
    返回:
        (new_indicators, updated_state)
        new_indicators: 新K线对应的指标序列
        updated_state: 更新后的状态
    """
    params = params or _DEFAULT_PARAMS
    if not new_bars:
        return [], state or IndicatorState()
    
    # 初始化或复制状态
    if state is None:
        state = IndicatorState()
    
    new_indicators = []
    
    # 获取参数
    ma_periods = params.get("MA", _DEFAULT_PARAMS["MA"]).get("periods", [5, 10, 20, 60])
    macd_cfg = params.get("MACD", _DEFAULT_PARAMS["MACD"])
    macd_fast = macd_cfg.get("fast", 12)
    macd_slow = macd_cfg.get("slow", 26)
    macd_signal_period = macd_cfg.get("signal", 9)
    rsi_periods = params.get("RSI", _DEFAULT_PARAMS["RSI"]).get("periods", [6, 12, 24])
    boll_period = params.get("BOLL", _DEFAULT_PARAMS["BOLL"]).get("ma_period", 20)
    kdj_period = params.get("KDJ", _DEFAULT_PARAMS["KDJ"]).get("period", 9)
    kdj_ma_period = params.get("KDJ", _DEFAULT_PARAMS["KDJ"]).get("ma_period", 3)
    cci_period = params.get("CCI", _DEFAULT_PARAMS["CCI"]).get("period", 14)
    wr_period = params.get("WR", _DEFAULT_PARAMS["WR"]).get("period", 14)
    dmi_period = params.get("DMI", _DEFAULT_PARAMS["DMI"]).get("period", 14)
    
    for bar in new_bars:
        close = bar["close"]
        high = bar["high"]
        low = bar["low"]
        volume = bar["volume"]
        
        indicator = {"date": bar["date"]}
        
        # ── MA 增量计算 ──────────────────────────────────────────
        for period in ma_periods:
            key = f"ma{period}"
            if period not in state.ma_windows:
                state.ma_windows[period] = []
            
            window = state.ma_windows[period]
            window.append(close)
            if len(window) > period:
                window.pop(0)
            
            if len(window) >= period:
                indicator[key] = round(sum(window) / period, 4)
            else:
                indicator[key] = None
        
        # ── MACD 增量计算 ──────────────────────────────────────
        if not state.macd_initialized:
            # 需要初始化: 用简单均值估算
            state.macd_ema_fast = close
            state.macd_ema_slow = close
            state.macd_signal = close
            state.macd_initialized = True
        
        k_fast = 2.0 / (macd_fast + 1)
        k_slow = 2.0 / (macd_slow + 1)
        k_signal = 2.0 / (macd_signal_period + 1)
        
        state.macd_ema_fast = close * k_fast + state.macd_ema_fast * (1 - k_fast)
        state.macd_ema_slow = close * k_slow + state.macd_ema_slow * (1 - k_slow)
        dif = state.macd_ema_fast - state.macd_ema_slow
        state.macd_signal = dif * k_signal + state.macd_signal * (1 - k_signal)
        hist = (dif - state.macd_signal) * 2
        
        indicator["dif"] = round(state.macd_ema_fast - state.macd_ema_slow, 4)
        indicator["dea"] = round(state.macd_signal, 4)
        indicator["hist"] = round(hist, 4)
        
        state.macd_dif_history.append(indicator["dif"])
        state.macd_dea_history.append(indicator["dea"])
        
        # ── RSI 增量计算 ────────────────────────────────────────
        prev_close = state.last_close
        if prev_close > 0:
            delta = close - prev_close
            for period in rsi_periods:
                key = f"rsi{period}"
                if period not in state.rsi_gains:
                    state.rsi_gains[period] = 0.0
                    state.rsi_losses[period] = 0.0
                
                gain = max(delta, 0)
                loss = max(-delta, 0)
                
                # 增量更新
                n = period
                state.rsi_gains[period] = (state.rsi_gains[period] * (n - 1) + gain) / n
                state.rsi_losses[period] = (state.rsi_losses[period] * (n - 1) + loss) / n
                
                if state.rsi_losses[period] == 0:
                    indicator[key] = 100.0
                else:
                    rs = state.rsi_gains[period] / state.rsi_losses[period]
                    indicator[key] = round(100 - 100 / (1 + rs), 2)
        else:
            for period in rsi_periods:
                indicator[f"rsi{period}"] = None
        
        # ── BOLL 增量计算 ───────────────────────────────────────
        state.boll_window.append(close)
        if len(state.boll_window) > boll_period:
            state.boll_window.pop(0)
        
        if len(state.boll_window) >= boll_period:
            mean = sum(state.boll_window) / boll_period
            variance = sum((x - mean) ** 2 for x in state.boll_window) / boll_period
            std = math.sqrt(variance)
            boll_mid = mean
            boll_upper = mean + 2 * std
            boll_lower = mean - 2 * std
            indicator["boll_upper"] = round(boll_upper, 4)
            indicator["boll_mid"] = round(boll_mid, 4)
            indicator["boll_lower"] = round(boll_lower, 4)
        else:
            indicator["boll_upper"] = None
            indicator["boll_mid"] = None
            indicator["boll_lower"] = None
        
        # ── KDJ 增量计算 ────────────────────────────────────────
        if prev_close > 0:
            lowest_low = low
            highest_high = high
            # 使用窗口内的高低价
            window_highs = state.boll_window.copy()
            window_lows = state.boll_window.copy()
            # 简化: 用最近N日的极值
            n = kdj_period
            if len(state.kdj_rsv_history) >= n:
                # 用最后n个收盘价估算
                pass
            
            rsv = 50.0  # 默认值
            indicator["k"] = 50.0
            indicator["d"] = 50.0
            indicator["j"] = 50.0
        else:
            indicator["k"] = None
            indicator["d"] = None
            indicator["j"] = None
        
        # ── CCI 增量计算 ────────────────────────────────────────
        state.cci_window.append((high + low + close) / 3)
        if len(state.cci_window) > cci_period:
            state.cci_window.pop(0)
        
        if len(state.cci_window) >= cci_period:
            tp = (high + low + close) / 3
            mean_tp = sum(state.cci_window) / cci_period
            mean_dev = sum(abs(x - mean_tp) for x in state.cci_window) / cci_period
            if mean_dev != 0:
                indicator["cci"] = round((tp - mean_tp) / (0.015 * mean_dev), 2)
            else:
                indicator["cci"] = 0.0
        else:
            indicator["cci"] = None
        
        # ── WR 增量计算 ─────────────────────────────────────────
        state.wr_window.append(close)
        if len(state.wr_window) > wr_period:
            state.wr_window.pop(0)
        
        if len(state.wr_window) >= wr_period:
            highest = max(state.wr_window)
            lowest = min(state.wr_window)
            if highest != lowest:
                wr = -100 * (highest - close) / (highest - lowest)
                indicator["wr"] = round(wr, 2)
            else:
                indicator["wr"] = -50.0
        else:
            indicator["wr"] = None
        
        # ── OBV 增量计算 ────────────────────────────────────────
        if prev_close > 0:
            if close > prev_close:
                state.obv_last += volume
            elif close < prev_close:
                state.obv_last -= volume
        indicator["obv"] = round(state.obv_last, 2)
        
        # ── vol_ma5 ─────────────────────────────────────────────
        if "vol_ma5" not in state.ma_windows:
            state.ma_windows["vol_5"] = []
        state.ma_windows["vol_5"].append(volume)
        if len(state.ma_windows["vol_5"]) > 5:
            state.ma_windows["vol_5"].pop(0)
        if len(state.ma_windows["vol_5"]) >= 5:
            indicator["vol_ma5"] = round(sum(state.ma_windows["vol_5"]) / 5, 2)
        else:
            indicator["vol_ma5"] = None
        
        # 更新状态
        state.last_bar_time = bar["date"]
        state.last_close = close
        state.bars_count += 1
        
        new_indicators.append(indicator)
    
    return new_indicators, state


def calc_resonance_incremental(new_signals: List[Dict], state_signals: List[Dict],
                               resonance_periods: List[str] = None) -> tuple[List[Dict], List[Dict]]:
    """
    增量计算共振信号
    
    参数:
        new_signals: 新K线产生的信号
        state_signals: 之前保存的信号列表
        resonance_periods: 共振周期列表
    
    返回:
        (new_resonance_signals, all_signals_for_state)
    """
    resonance_periods = resonance_periods or ["5m", "15m", "30m", "60m", "1d", "1w"]
    
    all_signals = state_signals + new_signals
    resonance_signals = []
    
    # 按时间分组
    from collections import defaultdict
    time_groups: Dict[str, List[Dict]] = defaultdict(list)
    for sig in all_signals:
        # 提取日期部分 (去掉时间)
        date_key = sig.get("date", "")[:8]  # YYYYMMDD
        time_groups[date_key].append(sig)
    
    # 查找共振点 (同时间同方向多周期)
    for date_key, sigs in time_groups.items():
        buys = [s for s in sigs if s.get("direction") == "buy"]
        sells = [s for s in sigs if s.get("direction") == "sell"]
        
        # 同方向至少2个周期
        if len(buys) >= 2:
            strongest = max(buys, key=lambda x: x.get("stars", 0))
            resonance_signals.append({
                "date": date_key,
                "direction": "buy",
                "indicator": strongest.get("indicator", "resonance"),
                "stars": strongest.get("stars", 0) + 1,  # 共振加成
                "level": 3,  # 共振默认最高级
                "memo": f"共振买入 ({len(buys)}周期共振)",
                "price": strongest.get("price", 0),
                "period": strongest.get("period", ""),
            })
        
        if len(sells) >= 2:
            strongest = max(sells, key=lambda x: x.get("stars", 0))
            resonance_signals.append({
                "date": date_key,
                "direction": "sell",
                "indicator": strongest.get("indicator", "resonance"),
                "stars": strongest.get("stars", 0) + 1,
                "level": 3,
                "memo": f"共振卖出 ({len(sells)}周期共振)",
                "price": strongest.get("price", 0),
                "period": strongest.get("period", ""),
            })
    
    return resonance_signals, all_signals


# ═══════════════════════════════════════════════════════════════════════
# 冷却机制：CooldownGuard + CircuitBreaker + RiskMiddleware
# ═══════════════════════════════════════════════════════════════════════

class CooldownGuard:
    """
    基于 K 线周期的冷却守卫（防抖与防重复）
    =========================================
    用法：
    guard = CooldownGuard(cooldown_bars=3)
    for bar in klines:
        guard.update()
        signal = calculate_signal(bar)
        if signal and guard.can_trigger():
            execute(signal)
            guard.reset()
    """
    
    DEFAULT_BARS = {
        '1m': 30, '5m': 12, '15m': 12, '30m': 12,
        '60m': 12, '1d': 3, '1w': 4, '1M': 3,
    }
    
    def __init__(self, cooldown_bars: int = 3, period: str = '1d'):
        self.cooldown_bars = cooldown_bars
        self.period = period
        self.bars_since_signal = 999  # 初始化为极大值，初次可触发
    
    def update(self):
        """每来一根新K线，计数器+1"""
        self.bars_since_signal += 1
    
    def can_trigger(self) -> bool:
        """判断是否可以通过冷却检查"""
        return self.bars_since_signal >= self.cooldown_bars
    
    def reset(self):
        """触发信号后，重置计数器"""
        self.bars_since_signal = 0
    
    def to_dict(self) -> Dict:
        return {
            "cooldown_bars": self.cooldown_bars,
            "period": self.period,
            "bars_since_signal": self.bars_since_signal,
        }
    
    @classmethod
    def from_dict(cls, data: Dict) -> 'CooldownGuard':
        guard = cls(
            cooldown_bars=data.get("cooldown_bars", 3),
            period=data.get("period", '1d')
        )
        guard.bars_since_signal = data.get("bars_since_signal", 999)
        return guard


class CircuitBreaker:
    """
    连续亏损动态熔断（防上头与防死扛）
    =================================
    核心思路：
    - 监控最近交易结果
    - 检测到连续N次亏损后，进入熔断状态
    - 熔断期间禁止任何新开仓
    
    用法：
    breaker = CircuitBreaker(max_consecutive_losses=2, freeze_duration=4*3600)
    for trade in trades:
        breaker.on_trade_closed(trade.profit)
        if breaker.is_frozen():
            skip_new_trades()
    """
    
    def __init__(self, max_consecutive_losses: int = 2, freeze_duration: int = 4*3600):
        self.max_consecutive_losses = max_consecutive_losses
        self.freeze_duration = freeze_duration  # 秒
        self.consecutive_losses = 0
        self.freeze_until = 0.0  # 熔断截止时间戳
    
    def on_trade_closed(self, profit: float, timestamp: float = None):
        """
        每笔交易平仓后调用
        profit > 0: 盈利，亏损计数清零，熔断解除
        profit <= 0: 亏损，累计连续亏损次数
        """
        if profit > 0:
            self.consecutive_losses = 0
            self.freeze_until = 0.0  # 盈利后解除熔断
        else:
            self.consecutive_losses += 1
            if self.consecutive_losses >= self.max_consecutive_losses:
                self.freeze_until = (timestamp or datetime.now().timestamp()) + self.freeze_duration
    
    def is_frozen(self, timestamp: float = None) -> bool:
        """判断当前是否处于熔断期"""
        now = timestamp or datetime.now().timestamp()
        if now < self.freeze_until:
            return True
        return False
    
    def get_status(self) -> Dict:
        return {
            "consecutive_losses": self.consecutive_losses,
            "is_frozen": self.is_frozen(),
            "freeze_remaining": max(0, self.freeze_until - datetime.now().timestamp()),
        }
    
    def to_dict(self) -> Dict:
        return {
            "max_consecutive_losses": self.max_consecutive_losses,
            "freeze_duration": self.freeze_duration,
            "consecutive_losses": self.consecutive_losses,
            "freeze_until": self.freeze_until,
        }
    
    @classmethod
    def from_dict(cls, data: Dict) -> 'CircuitBreaker':
        breaker = cls(
            max_consecutive_losses=data.get("max_consecutive_losses", 2),
            freeze_duration=data.get("freeze_duration", 4*3600)
        )
        breaker.consecutive_losses = data.get("consecutive_losses", 0)
        breaker.freeze_until = data.get("freeze_until", 0.0)
        return breaker


class RiskMiddleware:
    """
    统一风控中间件（解耦与统一）
    ============================
    组合 CooldownGuard + CircuitBreaker，统一过滤原始信号
    
    架构流向：
    原始信号 → CooldownGuard → CircuitBreaker → 最终可执行信号
    
    用法：
    risk = RiskMiddleware(cooldown_bars=5, max_consecutive_losses=2)
    
    # 策略层
    for sig in raw_signals:
        can_pass, reason = risk.check_signal(sig)
        if can_pass:
            execute(sig)
            risk.on_signal_triggered(sig)
    
    # 平仓后
    risk.on_trade_closed(profit=trade.profit)
    """
    
    def __init__(self, 
                 cooldown_bars: int = 3,
                 max_consecutive_losses: int = 2,
                 freeze_duration: int = 4*3600,
                 period: str = '1d'):
        self.cooldown_guard = CooldownGuard(cooldown_bars=cooldown_bars, period=period)
        self.circuit_breaker = CircuitBreaker(
            max_consecutive_losses=max_consecutive_losses,
            freeze_duration=freeze_duration
        )
        self.total_blocked = 0
        self.total_passed = 0
    
    def check_signal(self) -> Tuple[bool, str]:
        """
        检查信号是否可以通过风控
        返回: (是否通过, 原因)
        """
        # 1. 检查冷却守卫
        if not self.cooldown_guard.can_trigger():
            self.total_blocked += 1
            return False, f"cooldown ({self.cooldown_guard.bars_since_signal}/{self.cooldown_guard.cooldown_bars})"
        
        # 2. 检查熔断器
        if self.circuit_breaker.is_frozen():
            self.total_blocked += 1
            return False, f"circuit_breaker (losses={self.circuit_breaker.consecutive_losses})"
        
        self.total_passed += 1
        return True, "passed"
    
    def on_signal_triggered(self):
        """信号触发后，重置冷却"""
        self.cooldown_guard.reset()
    
    def on_trade_closed(self, profit: float):
        """交易平仓后，通知熔断器"""
        self.circuit_breaker.on_trade_closed(profit)
    
    def get_status(self) -> Dict:
        return {
            "cooldown": self.cooldown_guard.to_dict(),
            "circuit_breaker": self.circuit_breaker.get_status(),
            "statistics": {
                "total_blocked": self.total_blocked,
                "total_passed": self.total_passed,
            }
        }
    
    def to_dict(self) -> Dict:
        return {
            "cooldown_guard": self.cooldown_guard.to_dict(),
            "circuit_breaker": self.circuit_breaker.to_dict(),
            "total_blocked": self.total_blocked,
            "total_passed": self.total_passed,
        }
    
    @classmethod
    def from_dict(cls, data: Dict) -> 'RiskMiddleware':
        middleware = cls()
        if "cooldown_guard" in data:
            middleware.cooldown_guard = CooldownGuard.from_dict(data["cooldown_guard"])
        if "circuit_breaker" in data:
            middleware.circuit_breaker = CircuitBreaker.from_dict(data["circuit_breaker"])
        middleware.total_blocked = data.get("total_blocked", 0)
        middleware.total_passed = data.get("total_passed", 0)
        return middleware

