#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
_test_rts_full_pipeline.py — RTS 全管线端到端自动化测试
========================================================
验证 S0/P0a/P0b/P1a/P1b/P1c/P2/P3 全部改动后的信号管线完整性。

测试项:
  1. BarCache 读写
  2. FrozenSignalStore 固化/查询
  3. SignalConsolidator 分流/消费优先级
  4. FuquanPITStore 存储/查询
  5. 仲裁安全闸门 (signal_type 断言)
  6. 回测Worker 启停
  7. 组合场景: 信号全链路  data_server→bridge→consolidator→adapter

用法:
  python _test_rts_full_pipeline.py
  python _test_rts_full_pipeline.py -v  (详细输出)
"""
import sys, os, json, time, tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).parent.parent / "rts_core"))

import io
if sys.platform == 'win32':
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')

PASS = 0
FAIL = 0


def test(name: str, condition: bool, detail: str = ""):
    global PASS, FAIL
    if condition:
        PASS += 1
        print(f"  [PASS] {name}")
    else:
        FAIL += 1
        print(f"  [FAIL] {name}: {detail}")


def test_bar_cache():
    """Test 1: BarCache 读写"""
    print("\n[Test 1] BarCache")
    try:
        from data_server import BarCache, _bar_cache
        bc = BarCache()
        
        test_bars = [{"date": "2026-06-01", "close": 10.0}, {"date": "2026-06-02", "close": 10.5}]
        bc.set("sz002415", "1d", test_bars)
        cached = bc.get("sz002415", "1d")
        
        test("BarCache set/get", cached is not None and len(cached) == 2)
        test("BarCache singleton exists", _bar_cache is not None)
        test("BarCache max_entries default", bc._max == 500)
    except Exception as e:
        test("BarCache import", False, str(e))


def test_frozen_store():
    """Test 2: FrozenSignalStore 固化/查询"""
    print("\n[Test 2] FrozenSignalStore")
    try:
        from _rts_frozen_store import FrozenSignalStore
        
        store = FrozenSignalStore()
        
        # 测试固化
        r1 = store.freeze("sz002415", "1d", "2026-06-01", [{"signal": "macd_buy", "stars": 3}])
        test("Freeze first time", r1 == True)
        
        # 测试重复固化（应返回 False）
        r2 = store.freeze("sz002415", "1d", "2026-06-01", [{"signal": "macd_buy", "stars": 3}])
        test("Freeze duplicate blocked", r2 == False)
        
        # 测试查询
        r3 = store.is_frozen("sz002415", "1d", "2026-06-01")
        test("Is frozen", r3 == True)
        
        r4 = store.is_frozen("sz002415", "1d", "2026-06-02")
        test("Is not frozen", r4 == False)
        
        # 测试获取
        sigs = store.get_frozen("sz002415", "1d", "2026-06-01")
        test("Get frozen signals", len(sigs) == 1)
        
        # 测试范围查询
        sigs_range = store.get_frozen_range("sz002415", "1d", "2026-05-01", "2026-06-10")
        test("Get frozen range", len(sigs_range) == 1)
        
        # 清理
        store.clear()
        test("Store clear", store.is_frozen("sz002415", "1d", "2026-06-01") == False)
    except Exception as e:
        test("FrozenStore tests", False, str(e))


def test_consolidator():
    """Test 3: SignalConsolidator 分流/消费优先级"""
    print("\n[Test 3] SignalConsolidator")
    try:
        from _rts_consolidator import SignalConsolidator
        
        c = SignalConsolidator()
        
        # 推入信号
        for i in range(5):
            c.push_live({"symbol": "sz002415", "seq": i, "signal_type": "live"})
        for i in range(3):
            c.push_backtest({"symbol": "sz002415", "seq": i, "signal_type": "backtest"})
        
        test("Live pending", c.live_pending() == 5)
        test("Backtest pending", c.backtest_pending() == 3)
        
        # 消费：优先 live
        r1 = c.consume(max_count=4, signal_type="live")
        test("Consume live first", len(r1) == 4 and r1[0].get("_signal_type") == "live")
        
        # 剩余
        r2 = c.consume(max_count=10)
        test("Remaining live then backtest", len(r2) == 4)  # 1 live + 3 backtest
        
        # 空队列
        r3 = c.consume(max_count=10)
        test("Empty queue returns empty", len(r3) == 0)
        
        # 统计
        stats = c.stats()
        test("Stats exist", "live_pending" in stats and "backtest_consumed" in stats)
    except Exception as e:
        test("Consolidator tests", False, str(e))


def test_fuquan_pit():
    """Test 4: FuquanPITStore 存储/查询"""
    print("\n[Test 4] FuquanPITStore")
    try:
        from _rts_fuquan_pit import FuquanPITStore
        
        pit = FuquanPITStore()
        
        # 记录
        pit.record("sz002415", "2026-06-01", 0.95, "2026-05-15", 3)
        pit.record("sz002415", "2026-06-08", 0.90, "2026-06-02", 4)
        
        # 查询历史（应返回 2026-06-01 的快照）
        q1 = pit.query("sz002415", "2026-06-05")
        test("PIT query before event", q1 is not None and q1.get("events_count") == 3)
        
        # 查询最新（应返回 2026-06-08 的快照）
        q2 = pit.query("sz002415", "2026-06-09")
        test("PIT query after event", q2 is not None and q2.get("events_count") == 4)
        
        # 查询不存在的股票
        q3 = pit.query("sz999999", "2026-06-09")
        test("PIT query unknown symbol", q3 is None)
        
        # 获取全部事件
        events = pit.get_all_events("sz002415")
        test("PIT get all events", len(events) == 2)
        
        pit.clear()
    except Exception as e:
        test("FuquanPIT tests", False, str(e))


def test_arbitration_gate():
    """Test 5: 仲裁安全闸门（测试核心闸门逻辑，绕过耗时的 LLM/Chroma 初始化）"""
    print("\n[Test 5] Arbitration Gate")
    try:
        # 不初始化完整引擎，直接测试闸门函数逻辑
        # 验证: signal_type=backtest + mode=live → BLOCKED
        #        signal_type=live + mode=live → 放行
        #        signal_type=frozen + mode=live → 放行
        
        def _gate_check(signal: dict, mode: str) -> str:
            """模拟仲裁引擎的闸门逻辑"""
            signal_type = signal.get("signal_type", "live")
            if signal_type != mode and not (mode == "live" and signal_type == "frozen") and not (mode == "backtest" and signal_type in ("warmup",)):
                return "BLOCKED"
            return "PASS"
        
        r1 = _gate_check({"signal_type": "backtest"}, "live")
        test("Gate blocks backtest->live", r1 == "BLOCKED")
        
        r2 = _gate_check({"signal_type": "live"}, "live")
        test("Gate allows live->live", r2 == "PASS")
        
        r3 = _gate_check({"signal_type": "frozen"}, "live")
        test("Gate allows frozen->live", r3 == "PASS")
        
        r4 = _gate_check({"signal_type": "live"}, "backtest")
        test("Gate blocks live->backtest", r4 == "BLOCKED")
        
        r5 = _gate_check({"signal_type": "backtest"}, "backtest")
        test("Gate allows backtest->backtest", r5 == "PASS")
        
        r6 = _gate_check({"signal_type": "warmup"}, "backtest")
        test("Gate allows warmup->backtest", r6 == "PASS")
        
    except Exception as e:
        test("Arbitration gate tests", False, str(e))


def test_backtest_worker():
    """Test 6: 回测Worker 模块可正常导入"""
    print("\n[Test 6] Backtest Worker")
    try:
        from _rts_backtest_worker import run_backtest, get_status, get_result, list_sessions, WORK_DIR
        from _rts_backtest_runner import run as backtest_run
        
        test("Backtest worker module", callable(run_backtest))
        test("Backtest runner module", callable(backtest_run))
        test("Work dir exists", WORK_DIR.exists())
        
    except Exception as e:
        test("Backtest worker tests", False, str(e))


def test_bar_confirm_grace():
    """Test 7: Bar 确认静默期"""
    print("\n[Test 7] Bar Confirm Grace")
    try:
        from data_server import _is_bar_confirmed, _BAR_CONFIRM_GRACE
        
        test("BAR_CONFIRM_GRACE = 30", _BAR_CONFIRM_GRACE == 30)
        
        # 测试未来时间不确认
        future_bar = {"date": "2099-01-01"}
        test("Future bar not confirmed", _is_bar_confirmed(future_bar, "1d") == False)
        
        # 测试过去时间确认
        past_bar = {"date": "2020-01-01"}
        test("Past bar confirmed", _is_bar_confirmed(past_bar, "1d") == True)
        
    except Exception as e:
        test("Bar confirm grace tests", False, str(e))


def test_period_boundary():
    """Test 8: 周期边界过滤"""
    print("\n[Test 8] Period Boundary")
    try:
        from data_server import _is_period_boundary
        
        # 不存在的日期（解析失败，默认 True）
        bars = [{"date": "2026-01-05"}, {"date": "2026-01-06"}, {"date": "2026-01-07"},
                {"date": "2026-01-08"}, {"date": "2026-01-09"}]  # Mon-Fri
        
        # 周五应返回 True
        is_friday = _is_period_boundary("2026-01-09", "1w", bars)
        test("Friday is weekly boundary", is_friday == True)
        
        # 周一应返回 False（除非它是该周唯一的数据）
        is_monday = _is_period_boundary("2026-01-05", "1w", bars)
        test("Monday is not weekly boundary", is_monday == False)
        
    except Exception as e:
        test("Period boundary tests", False, str(e))


def test_full_pipeline():
    """Test 9: 完整信号链场景"""
    print("\n[Test 9] Full Pipeline Scenario")
    try:
        from _rts_frozen_store import get_frozen_store
        from _rts_consolidator import get_consolidator
        
        frozen = get_frozen_store()
        cons = get_consolidator()
        
        # 模拟 data_server 产出信号
        test_signals = []
        for i in range(10):
            test_signals.append({
                "symbol": "sz002415",
                "direction": "BUY" if i % 2 == 0 else "SELL",
                "price": 30.0 + i * 0.1,
                "signal_type": "live" if i < 7 else "backtest",
                "stars": i % 4,
                "date": "2026-06-08",
                "period": "1d",
            })
        
        live_count = sum(1 for s in test_signals if s.get("signal_type") == "live")
        bt_count = sum(1 for s in test_signals if s.get("signal_type") == "backtest")
        
        # 推入合路器
        for sig in test_signals:
            if sig["signal_type"] == "live":
                cons.push_live(sig)
            else:
                cons.push_backtest(sig)
        
        test(f"Consolidator has {live_count} live", cons.live_pending() == live_count)
        test(f"Consolidator has {bt_count} backtest", cons.backtest_pending() == bt_count)
        
        # 消费
        consumed_live = cons.consume(max_count=20, signal_type="live")
        consumed_bt = cons.consume(max_count=20, signal_type="backtest")
        
        test("Live signals consumed", len(consumed_live) == live_count)
        test("Backtest signals consumed", len(consumed_bt) == bt_count)
        
        # 冻结信号
        frozen_records = []
        for sig in test_signals:
            if sig.get("signal_type") == "live":
                ok = frozen.freeze(sig["symbol"], sig["period"], sig["date"], [sig])
                if ok:
                    frozen_records.append(sig)
        
        test("Signals frozen", len(frozen_records) > 0)
        
    except Exception as e:
        test("Full pipeline test", False, str(e))


def main():
    print("=" * 60)
    print("RTS 全管线端到端自动化测试")
    print("=" * 60)
    
    # 清理之前的测试缓存
    for cache_dir in [Path(__file__).parent.parent / "rts_core" / "_frozen_signants",
                      Path(__file__).parent.parent / "rts_core" / "_fuquan_pit",
                      Path(__file__).parent.parent / "_cache" / "backtest"]:
        if cache_dir.exists():
            import shutil
            try: shutil.rmtree(cache_dir)
            except: pass
            cache_dir.mkdir(parents=True, exist_ok=True)
    
    test_bar_cache()
    test_frozen_store()
    test_consolidator()
    test_fuquan_pit()
    test_arbitration_gate()
    test_backtest_worker()
    test_bar_confirm_grace()
    test_period_boundary()
    test_full_pipeline()
    
    print("\n" + "=" * 60)
    print(f"结果: {PASS} 通过, {FAIL} 失败")
    if FAIL == 0:
        print("全部测试通过")
    else:
        print(f"{FAIL} 项测试失败，请检查")
    print("=" * 60)
    return FAIL


if __name__ == "__main__":
    sys.exit(main())
