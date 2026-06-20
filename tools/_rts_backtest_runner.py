#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
_rts_backtest_runner.py — 回测子进程入口
========================================
被 _rts_backtest_worker.py 启动，在独立进程中执行回测。
"""
import json, sys, os, time
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))
sys.path.insert(0, str(BASE / "rts_core"))

WORK_DIR = BASE / "_cache" / "backtest"
WORK_DIR.mkdir(parents=True, exist_ok=True)


def _write_status(session_id: str, status: dict):
    fp = WORK_DIR / f"{session_id}_status.json"
    fp.write_text(json.dumps(status, ensure_ascii=False), encoding="utf-8")


def _write_result(session_id: str, result: dict):
    fp = WORK_DIR / f"{session_id}_result.json"
    fp.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")


def run(session_id: str):
    # 读配置
    cfg_file = WORK_DIR / f"{session_id}_config.json"
    if not cfg_file.exists():
        _write_status(session_id, {"status": "error", "error": "config not found"})
        return
    
    config = json.loads(cfg_file.read_text(encoding="utf-8"))
    symbols = config.get("symbols", [])
    start_date = config.get("start_date", "2025-01-01")
    end_date = config.get("end_date", "2026-06-09")
    periods = config.get("periods", ["1d"])
    
    _write_status(session_id, {"status": "running", "progress": 0, "session_id": session_id})
    
    try:
        from _rts_backtest import RTSBacktest
        from _rts_fuquan_pit import get_pit_store
        from indicators import calc_all_indicators, detect_signals
        
        pit = get_pit_store()
        all_decisions = []
        total_steps = len(symbols) * len(periods)
        step = 0
        
        # 指标预热周期（MA60 → 至少120根K线）
        warmup_bars = config.get("warmup_bars", 120)
        
        for symbol in symbols:
            for period in periods:
                step += 1
                _write_status(session_id, {
                    "status": "running",
                    "progress": round(step / total_steps * 100),
                    "current": f"{symbol} {period}",
                    "session_id": session_id,
                })
                
                # 获取K线数据（不复权，由回测引擎自行处理）
                from data_server import api_kline
                bars = api_kline(symbol, period, count=800, fuquan=False)
                if not bars:
                    continue
                
                # 用 FuquanPITStore 查询截止到回测日期的复权因子
                # 逐 bar 推进
                decisions = []
                for idx in range(len(bars)):
                    t_bar = bars[idx]
                    t_date = t_bar.get("date", "")
                    if t_date < start_date:
                        continue
                    if t_date > end_date:
                        break
                    
                    # Point-in-Time: 只用截止到 t_date 的数据
                    visible = bars[:idx + 1]
                    
                    # 预热检查: idx < warmup_bars 的信号标记为 warmup
                    is_warmup = idx < warmup_bars
                    
                    # 查询该日已知的复权因子
                    factor = pit.query(symbol, t_date)
                    
                    # 运行回测
                    bt = RTSBacktest(visible)
                    result = bt.run()
                    if result and result.get("decisions"):
                        for d in result["decisions"]:
                            d["_backtest_date"] = t_date
                            d["_fuquan_as_of"] = factor.get("date", t_date) if factor else t_date
                            d["_is_warmup"] = is_warmup
                            d["signal_type"] = "warmup" if is_warmup else "backtest"
                        decisions.extend(result["decisions"])
                
                all_decisions.extend(decisions)
        
        result_data = {
            "status": "completed",
            "session_id": session_id,
            "total_decisions": len(all_decisions),
            "decisions": all_decisions,
            "completed_at": time.time(),
        }
        
        _write_status(session_id, {"status": "completed", "progress": 100, "session_id": session_id})
        _write_result(session_id, result_data)
        
    except Exception as e:
        _write_status(session_id, {"status": "error", "error": str(e), "session_id": session_id})
        raise


def grid_search(symbol: str = "", period: str = "1d", metric: str = "sharpe_ratio") -> dict:
    """参数网格搜索 — 遍历多组策略参数，返回最优组合
    
    Args:
        symbol: 股票代码（留空则用默认）
        period: K线周期
        metric: 优化目标 (sharpe_ratio / win_rate / total_return_pct)
    
    Returns:
        {"best_params": {...}, "best_score": float, "all_results": [...]}
    """
    import json, itertools
    from pathlib import Path
    
    # 参数网格
    param_grid = {
        "ma_short": [3, 5, 8],
        "ma_long": [15, 20, 30],
        "rsi_period": [7, 14, 21],
        "rsi_overbought": [70, 75],
        "rsi_oversold": [25, 30],
    }
    
    keys = list(param_grid.keys())
    values = list(param_grid.values())
    combinations = list(itertools.product(*values))
    results = []
    
    for combo in combinations:
        params = dict(zip(keys, combo))
        try:
            from _rts_backtest import RTSBacktest, SignalGenerator
            
            # 构建模拟K线（用默认数据测试参数有效性）
            import time, math
            mock_bars = []
            base_price = 10.0
            for i in range(200):
                t = time.time() - (200 - i) * 86400
                price = base_price + math.sin(i * 0.3) * 2 + (i % 7 - 3) * 0.1
                mock_bars.append({
                    "ts": t, "open": price, "high": price * 1.02, 
                    "low": price * 0.98, "close": price, "volume": 10000 + i * 10
                })
                base_price = price
            
            # 用当前参数运行回测
            sg = SignalGenerator(**params)
            bt = RTSBacktest(mock_bars, signal_generator=sg)
            result = bt.run()
            
            score = getattr(result, metric, 0) or 0
            results.append({
                "params": params,
                "score": round(score, 4),
                "win_rate": round(result.win_rate, 4),
                "sharpe": round(result.sharpe_ratio, 4),
                "total_return": round(result.total_return_pct, 4),
                "trades": result.executed_trades,
            })
        except Exception as e:
            results.append({"params": params, "error": str(e)})
    
    # 排序取最优
    valid = [r for r in results if "error" not in r]
    if not valid:
        return {"best_params": {}, "best_score": 0, "all_results": results, "error": "all combinations failed"}
    
    valid.sort(key=lambda r: r["score"], reverse=True)
    return {
        "best_params": valid[0]["params"],
        "best_score": valid[0]["score"],
        "best_win_rate": valid[0]["win_rate"],
        "best_sharpe": valid[0]["sharpe"],
        "best_return": valid[0]["total_return"],
        "total_combinations": len(combinations),
        "valid_results": len(valid),
        "all_results": valid[:10],  # Top 10
    }

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: _rts_backtest_runner.py <session_id>")
        sys.exit(1)
    run(sys.argv[1])
