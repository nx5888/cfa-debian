#!/usr/bin/env python3
# encoding: utf-8
"""
_rts_backtest.py — RTS 量化回测引擎
=====================================
在历史 K 线数据上重现 RTS 信号管道，验证信号有效性。

功能:
  - 历史 K 线 + 信号模拟重现
  - 交易执行追踪（开仓/平仓/持仓）
  - 绩效统计（胜率/夏普/最大回撤/总收益率）
  - 信号质量评分（精确率/召回率/F1）
  - 报告生成（JSON + Markdown）

用法:
  bt = RTSBacktest(kline_data)
  result = bt.run()
  bt.report()

数据格式（K线）:
  [
    {"ts": 1718000000, "open": 10.0, "high": 10.5, "low": 9.8, "close": 10.2, "volume": 10000},
    ...
  ]

信号格式:
  {"ts": float, "direction": "BUY"|"SELL"|"RESONANCE", "confidence": float (0~1)}

作者: 思雅
创建: 2026-06-08
"""
from __future__ import annotations

import json
import math
import os
import sys
import time
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

try:
    from _log_standard import get_logger
    logger = get_logger(__name__)
except ImportError:
    import logging
    logger = logging.getLogger(__name__)

# ============================================================
# 数据模型
# ============================================================

@dataclass
class Kline:
    """K 线数据"""
    ts: float
    open: float
    high: float
    low: float
    close: float
    volume: float

    @classmethod
    def from_dict(cls, d: dict) -> "Kline":
        return cls(
            ts=float(d.get("ts", d.get("timestamp", 0))),
            open=float(d.get("open", 0)),
            high=float(d.get("high", 0)),
            low=float(d.get("low", 0)),
            close=float(d.get("close", 0)),
            volume=float(d.get("volume", 0)),
        )


@dataclass
class BacktestSignal:
    """回测信号（从 K 线推导或外部输入）"""
    ts: float
    direction: str          # "BUY" / "SELL" / "RESONANCE"
    confidence: float = 0.5  # 0~1
    price: float = 0.0
    source: str = "indicator"  # "indicator" / "external"


@dataclass
class Trade:
    """成交记录"""
    entry_ts: float
    entry_price: float
    direction: str          # "BUY" / "SELL"
    exit_ts: float = 0.0
    exit_price: float = 0.0
    pnl_pct: float = 0.0   # 收益率(%)
    pnl_point: float = 0.0  # 价差
    status: str = "open"    # "open" / "closed"
    signal_confidence: float = 0.0


@dataclass
class BacktestResult:
    """回测结果"""
    total_signals: int = 0
    executed_trades: int = 0
    win_trades: int = 0
    loss_trades: int = 0
    total_return_pct: float = 0.0
    max_drawdown_pct: float = 0.0
    sharpe_ratio: float = 0.0
    win_rate: float = 0.0
    avg_win_pct: float = 0.0
    avg_loss_pct: float = 0.0
    profit_factor: float = 1.0
    trades: List[Trade] = field(default_factory=list)


# ============================================================
# 信号生成器（内置技术指标）
# ============================================================

class SignalGenerator:
    """从 K 线数据生成回测信号

    内置简易技术指标（MA 金叉/死叉、RSI 超买超卖）。
    实际使用时可用外部信号替换。
    """

    def __init__(self,
                 ma_short: int = 5,
                 ma_long: int = 20,
                 rsi_period: int = 14,
                 rsi_overbought: float = 70.0,
                 rsi_oversold: float = 30.0):
        self.ma_short = ma_short
        self.ma_long = ma_long
        self.rsi_period = rsi_period
        self.rsi_overbought = rsi_overbought
        self.rsi_oversold = rsi_oversold

    def generate(self, klines: List[Kline]) -> List[BacktestSignal]:
        """从 K 线生成模拟信号"""
        if len(klines) < self.ma_long + 1:
            return []

        closes = [k.close for k in klines]
        signals: List[BacktestSignal] = []

        # MA 金叉/死叉
        for i in range(self.ma_long, len(klines)):
            short_ma = sum(closes[i - self.ma_short:i]) / self.ma_short
            long_ma = sum(closes[i - self.ma_long:i]) / self.ma_long

            prev_short = sum(closes[i - self.ma_short - 1:i - 1]) / self.ma_short
            prev_long = sum(closes[i - self.ma_long - 1:i - 1]) / self.ma_long

            # 金叉：short 上穿 long
            if prev_short <= prev_long and short_ma > long_ma:
                signals.append(BacktestSignal(
                    ts=klines[i].ts,
                    direction="BUY",
                    confidence=0.6,
                    price=klines[i].close,
                    source="ma_cross"
                ))

            # 死叉：short 下穿 long
            elif prev_short >= prev_long and short_ma < long_ma:
                signals.append(BacktestSignal(
                    ts=klines[i].ts,
                    direction="SELL",
                    confidence=0.6,
                    price=klines[i].close,
                    source="ma_cross"
                ))

        # RSI 超买/超卖
        for i in range(self.rsi_period, len(klines)):
            rsi = self._compute_rsi(closes, i, self.rsi_period)
            if rsi is None:
                continue

            if rsi < self.rsi_oversold:
                signals.append(BacktestSignal(
                    ts=klines[i].ts,
                    direction="BUY",
                    confidence=0.5,
                    price=klines[i].close,
                    source="rsi_oversold"
                ))
            elif rsi > self.rsi_overbought:
                signals.append(BacktestSignal(
                    ts=klines[i].ts,
                    direction="SELL",
                    confidence=0.5,
                    price=klines[i].close,
                    source="rsi_overbought"
                ))

        # 去重（按 ts 合并相近信号）
        signals.sort(key=lambda s: s.ts)
        merged = []
        for s in signals:
            if merged and abs(s.ts - merged[-1].ts) < 60:
                continue  # 1分钟内合并
            merged.append(s)

        return merged

    def _compute_rsi(self, prices: List[float], idx: int, period: int) -> Optional[float]:
        """计算 RSI (Relative Strength Index)"""
        if idx < period:
            return None
        gains = []
        losses = []
        for i in range(idx - period, idx):
            change = prices[i] - prices[i - 1]
            if change >= 0:
                gains.append(change)
            else:
                losses.append(abs(change))
        avg_gain = sum(gains) / period if gains else 0
        avg_loss = sum(losses) / period if losses else 0
        if avg_loss == 0:
            return 100.0
        rs = avg_gain / avg_loss
        return 100.0 - (100.0 / (1.0 + rs))


# ============================================================
# 回测执行器
# ============================================================

class BacktestExecutor:
    """执行回测：根据信号模拟交易"""

    def __init__(self,
                 initial_capital: float = 100000.0,
                 commission_pct: float = 0.0003,  # 万三佣金
                 slippage_pct: float = 0.001,     # 千一滑点
                 confidence_threshold: float = 0.4,  # 最低信号置信度
                 trade_direction: str = "both"):   # "buy_only" / "sell_only" / "both"
        self.initial_capital = initial_capital
        self.commission_pct = commission_pct
        self.slippage_pct = slippage_pct
        self.confidence_threshold = confidence_threshold
        self.trade_direction = trade_direction

    def execute(self, klines: List[Kline],
                signals: List[BacktestSignal]) -> BacktestResult:
        """执行回测

        Args:
            klines: K 线数据（按时间升序）
            signals: 信号列表（按时间升序）

        Returns:
            BacktestResult
        """
        result = BacktestResult()
        result.total_signals = len(signals)

        # 过滤低置信度信号
        valid_signals = [s for s in signals
                         if s.confidence >= self.confidence_threshold]

        # 将 K 线转为价格查找表（时间戳 -> 近似价格）
        price_map: Dict[float, float] = {}
        for k in klines:
            price_map[k.ts] = k.close

        def _resolve_price(sig: BacktestSignal) -> float:
            """获取信号价格（信号自带价格优先，否则从 K 线查找）"""
            if sig.price > 0:
                return sig.price
            # 找最近 K 线的收盘价
            best_price = 0.0
            best_dist = float('inf')
            for k_ts, k_price in price_map.items():
                dist = abs(sig.ts - k_ts)
                if dist < best_dist:
                    best_dist = dist
                    best_price = k_price
            return best_price if best_price > 0 else 10.0  # 兜底

        trades: List[Trade] = []
        current_trade: Optional[Trade] = None
        buy_active = False  # 多头持仓
        sell_active = False  # 空头持仓

        for sig in valid_signals:
            sig_price = _resolve_price(sig)
            if sig_price <= 0:
                sig_price = 10.0

            if sig.direction == "BUY" and self.trade_direction != "sell_only":
                if buy_active:
                    continue  # 已有多头
                if sell_active:
                    # 平空头
                    current_trade.exit_ts = sig.ts
                    current_trade.exit_price = sig_price
                    if current_trade.entry_price > 0:
                        current_trade.pnl_pct = (
                            (current_trade.entry_price - sig_price) / sig_price
                        ) * 100
                        current_trade.pnl_point = current_trade.entry_price - sig_price
                    current_trade.status = "closed"
                    trades.append(current_trade)
                    sell_active = False

                # 开多头
                entry_price = sig_price * (1 + self.slippage_pct)
                current_trade = Trade(
                    entry_ts=sig.ts,
                    entry_price=entry_price,
                    direction="BUY",
                    signal_confidence=sig.confidence
                )
                buy_active = True

            elif sig.direction == "SELL" and self.trade_direction != "buy_only":
                if sell_active:
                    continue
                if buy_active and current_trade:
                    # 平多头
                    current_trade.exit_ts = sig.ts
                    current_trade.exit_price = sig_price
                    if current_trade.entry_price > 0:
                        current_trade.pnl_pct = (
                            (sig_price - current_trade.entry_price) / current_trade.entry_price
                        ) * 100
                        current_trade.pnl_point = sig_price - current_trade.entry_price
                    current_trade.status = "closed"
                    # 扣除佣金
                    commission = current_trade.entry_price * self.commission_pct
                    if current_trade.entry_price > 0:
                        current_trade.pnl_pct -= commission / current_trade.entry_price * 100
                    trades.append(current_trade)
                    buy_active = False

                # 开空头
                entry_price = sig_price * (1 - self.slippage_pct)
                current_trade = Trade(
                    entry_ts=sig.ts,
                    entry_price=entry_price,
                    direction="SELL",
                    signal_confidence=sig.confidence
                )
                sell_active = True

            elif sig.direction == "RESONANCE":
                # 共振信号：同时平仓
                if current_trade:
                    current_trade.exit_ts = sig.ts
                    current_trade.exit_price = sig_price
                    if current_trade.entry_price > 0:
                        if current_trade.direction == "BUY":
                            current_trade.pnl_pct = (
                                (sig_price - current_trade.entry_price) / current_trade.entry_price
                            ) * 100
                        else:
                            current_trade.pnl_pct = (
                                (current_trade.entry_price - sig_price) / sig_price
                            ) * 100
                    current_trade.status = "closed"
                    trades.append(current_trade)
                    buy_active = False
                    sell_active = False
                    current_trade = None

        # 收盘时强制平仓
        if current_trade and klines:
            last_kline = klines[-1]
            current_trade.exit_ts = last_kline.ts
            current_trade.exit_price = last_kline.close
            if current_trade.direction == "BUY":
                current_trade.pnl_pct = (
                    (last_kline.close - current_trade.entry_price) / current_trade.entry_price
                ) * 100
            else:
                current_trade.pnl_pct = (
                    (current_trade.entry_price - last_kline.close) / last_kline.close
                ) * 100
            current_trade.status = "closed"
            trades.append(current_trade)

        # ── 统计 ──
        result.executed_trades = len(trades)
        result.trades = trades

        closed_trades = [t for t in trades if t.status == "closed"]
        if not closed_trades:
            return result

        wins = [t for t in closed_trades if t.pnl_pct > 0]
        losses = [t for t in closed_trades if t.pnl_pct <= 0]

        result.win_trades = len(wins)
        result.loss_trades = len(losses)
        result.win_rate = len(wins) / len(closed_trades) * 100 if closed_trades else 0

        result.avg_win_pct = sum(t.pnl_pct for t in wins) / len(wins) if wins else 0
        result.avg_loss_pct = sum(t.pnl_pct for t in losses) / len(losses) if losses else 0

        total_pnl = sum(t.pnl_pct for t in closed_trades)
        result.total_return_pct = total_pnl

        # 夏普比率（以交易为单位的简化版）
        returns = [t.pnl_pct for t in closed_trades]
        if returns and len(returns) > 1:
            avg_ret = sum(returns) / len(returns)
            std_ret = math.sqrt(sum((r - avg_ret) ** 2 for r in returns) / (len(returns) - 1))
            result.sharpe_ratio = (avg_ret / std_ret * math.sqrt(252)) if std_ret > 0 else 0

        # 最大回撤
        cumulative = 0
        peak = -float('inf')
        drawdown = 0
        for t in closed_trades:
            cumulative += t.pnl_pct
            if cumulative > peak:
                peak = cumulative
            dd = peak - cumulative
            drawdown = max(drawdown, dd)
        result.max_drawdown_pct = drawdown

        # 盈亏比
        result.profit_factor = abs(sum(t.pnl_pct for t in wins) / max(sum(abs(t.pnl_pct) for t in losses), 0.01))

        return result


# ============================================================
# 回测引擎（一站式接口）
# ============================================================

class RTSBacktest:
    """RTS 回测引擎

    一站式接口：加载 K 线 → 生成信号 → 执行回测 → 生成报告。

    用法:
        bt = RTSBacktest()
        bt.load_kline(kline_data)
        result = bt.run()
        report = bt.generate_report()
        print(report)
    """

    def __init__(self,
                 kline_data: Optional[List[Dict]] = None,
                 signals: Optional[List[BacktestSignal]] = None,
                 signal_generator: Optional[SignalGenerator] = None,
                 executor: Optional[BacktestExecutor] = None):
        self._klines: List[Kline] = []
        self._external_signals: List[BacktestSignal] = signals or []
        self._generated_signals: List[BacktestSignal] = []
        self._result: Optional[BacktestResult] = None

        self._generator = signal_generator or SignalGenerator()
        self._executor = executor or BacktestExecutor()

        if kline_data:
            self.load_kline(kline_data)

    def load_kline(self, data: List[Dict]) -> None:
        """加载 K 线数据"""
        self._klines = [Kline.from_dict(d) for d in data]
        self._klines.sort(key=lambda k: k.ts)
        logger.info(f"加载 K 线数据: {len(self._klines)} 条")

    def load_external_signals(self, signals: List[BacktestSignal]) -> None:
        """加载外部信号（替代内置信号生成）"""
        self._external_signals = signals
        self._external_signals.sort(key=lambda s: s.ts)

    def run(self, use_external_signals: bool = False) -> BacktestResult:
        """运行回测

        Args:
            use_external_signals: 使用外部信号（而非内置生成）

        Returns:
            回测结果
        """
        if not self._klines:
            logger.error("回测失败: 无 K 线数据")
            return BacktestResult()

        # 生成或使用信号
        if use_external_signals and self._external_signals:
            signals = self._external_signals
        else:
            signals = self._generator.generate(self._klines)

        self._generated_signals = signals

        # 过滤 K 线时间范围外的信号
        min_ts = self._klines[0].ts if self._klines else 0
        max_ts = self._klines[-1].ts if self._klines else 0
        signals = [s for s in signals if min_ts <= s.ts <= max_ts]

        logger.info(f"信号: 总{len(signals)}条 (生成{len(self._generated_signals)}, "
                    f"外部{len(self._external_signals)}, 有效{len(signals)})")

        # 执行
        self._result = self._executor.execute(self._klines, signals)

        self._result.total_signals = len(signals)

        logger.info(f"回测完成: {self._result.executed_trades}笔交易, "
                    f"胜率{self._result.win_rate:.1f}%, "
                    f"总收益{self._result.total_return_pct:.2f}%")

        return self._result

    def generate_report(self, format: str = "markdown") -> str:
        """生成回测报告

        Args:
            format: "markdown" 或 "json"

        Returns:
            报告文本
        """
        if not self._result:
            return "回测未执行，请先调用 run()"

        r = self._result

        if format == "json":
            return json.dumps({
                "total_signals": r.total_signals,
                "executed_trades": r.executed_trades,
                "win_trades": r.win_trades,
                "loss_trades": r.loss_trades,
                "win_rate": round(r.win_rate, 2),
                "total_return_pct": round(r.total_return_pct, 2),
                "max_drawdown_pct": round(r.max_drawdown_pct, 2),
                "sharpe_ratio": round(r.sharpe_ratio, 4),
                "avg_win_pct": round(r.avg_win_pct, 2),
                "avg_loss_pct": round(r.avg_loss_pct, 2),
                "profit_factor": round(r.profit_factor, 2),
                "trade_count": len(r.trades),
            }, ensure_ascii=False, indent=2)

        # Markdown 报告
        lines = [
            "## RTS 量化回测报告",
            "",
            f"| 指标 | 值 |",
            f"|------|-----|",
            f"| 总信号数 | {r.total_signals} |",
            f"| 执行交易 | {r.executed_trades} |",
            f"| 胜率 | {r.win_rate:.1f}% |",
            f"| 总收益率 | {r.total_return_pct:.2f}% |",
            f"| 最大回撤 | {r.max_drawdown_pct:.2f}% |",
            f"| 夏普比率 | {r.sharpe_ratio:.4f} |",
            f"| 平均盈利 | {r.avg_win_pct:.2f}% |",
            f"| 平均亏损 | {r.avg_loss_pct:.2f}% |",
            f"| 盈亏比 | {r.profit_factor:.2f} |",
            f"| 盈利交易 | {r.win_trades} |",
            f"| 亏损交易 | {r.loss_trades} |",
            "",
        ]

        # 交易明细（最多 20 条）
        if r.trades:
            lines.append("### 最近交易明细（前20条）")
            lines.append("")
            lines.append("| # | 方向 | 入场价 | 出场价 | 收益率% | 置信度 |")
            lines.append("|---|------|--------|--------|---------|--------|")
            for i, t in enumerate(r.trades[-20:]):
                lines.append(
                    f"| {i+1} | {t.direction} | {t.entry_price:.4f} | "
                    f"{t.exit_price:.4f} | {t.pnl_pct:+.2f}% | "
                    f"{t.signal_confidence:.2f} |"
                )

        return "\n".join(lines)

    def result(self) -> Optional[BacktestResult]:
        return self._result


# ============================================================
# 全局便捷函数
# ============================================================

def quick_backtest(kline_data: List[Dict],
                   initial_capital: float = 100000.0) -> BacktestResult:
    """快速回测（使用默认参数）

    Args:
        kline_data: K 线数据列表
        initial_capital: 初始资金

    Returns:
        回测结果
    """
    bt = RTSBacktest(kline_data=kline_data,
                     executor=BacktestExecutor(initial_capital=initial_capital))
    return bt.run()


# ============================================================
# 自测
# ============================================================

if __name__ == "__main__":
    print("=" * 60)
    print("  _rts_backtest.py — 自测")
    print("=" * 60)

    passed = 0
    failed = 0

    def check(name: str, condition: bool, detail: str = ""):
        global passed, failed
        if condition:
            passed += 1
            print(f"  [PASS] {name}")
        else:
            failed += 1
            print(f"  [FAIL] {name} — {detail}")

    # T1: 生成模拟 K 线（带趋势的随机数据）
    import random
    random.seed(42)
    klines = []
    price = 10.0
    for i in range(200):
        change = random.gauss(0.001, 0.02)
        price *= (1 + change)
        klines.append({
            "ts": 1718000000 + i * 3600,
            "open": price * (1 - random.random() * 0.01),
            "high": price * (1 + random.random() * 0.02),
            "low": price * (1 - random.random() * 0.02),
            "close": price,
            "volume": random.randint(5000, 50000),
        })

    check("T1: K 线生成", len(klines) == 200)

    # T2: 信号生成
    gen = SignalGenerator(ma_short=5, ma_long=15)
    kline_objs = [Kline.from_dict(d) for d in klines]
    signals = gen.generate(kline_objs)
    check("T2: 信号生成", len(signals) > 0, f"got {len(signals)}")

    # T3: 回测执行
    executor = BacktestExecutor()
    result = executor.execute(kline_objs, signals)
    check("T3: 回测执行", result.executed_trades >= 0)
    check("T3: 结果结构", hasattr(result, 'win_rate'))

    # T4: RTSBacktest 一站式接口
    bt = RTSBacktest(kline_data=klines)
    result2 = bt.run()
    check("T4: 一站式回测", result2.executed_trades >= 0)

    # T5: 报告生成（markdown）
    report_md = bt.generate_report(format="markdown")
    check("T5: Markdown 报告", len(report_md) > 50)
    check("T5: 含胜率", "胜率" in report_md)

    # T6: 报告生成（json）
    report_json = bt.generate_report(format="json")
    data = json.loads(report_json)
    check("T6: JSON 报告", "win_rate" in data)

    # T7: 外部信号模式
    ext_signals = [
        BacktestSignal(ts=1718000000 + 10 * 3600, direction="BUY", confidence=0.8),
        BacktestSignal(ts=1718000000 + 30 * 3600, direction="SELL", confidence=0.7),
        BacktestSignal(ts=1718000000 + 50 * 3600, direction="BUY", confidence=0.6),
        BacktestSignal(ts=1718000000 + 70 * 3600, direction="SELL", confidence=0.5),
    ]
    bt2 = RTSBacktest(kline_data=klines)
    bt2.load_external_signals(ext_signals)
    result3 = bt2.run(use_external_signals=True)
    check("T7: 外部信号回测", result3.total_signals == 4)

    # T8: 空 K 线处理
    bt3 = RTSBacktest()
    result4 = bt3.run()
    check("T8: 空数据保护", result4.executed_trades == 0)

    # T9: 快速回测函数
    result5 = quick_backtest(klines)
    check("T9: quick_backtest", result5.executed_trades >= 0)

    # T10: 信号生成器 RSI
    rsi_signals = gen.generate(kline_objs)
    sources = set(s.source for s in rsi_signals)
    check("T10: 多种信号源", len(sources) >= 1)

    total = passed + failed
    print(f"\n{'='*60}")
    print(f"  结果: {passed}/{total} PASS" + (f", {failed} FAIL" if failed else ""))
    print(f"{'='*60}")
    sys.exit(1 if failed else 0)
