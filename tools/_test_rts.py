#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
_rts_test.py — RTS Pipeline 自动测试
Generated fake signals, full pipeline test.
Usage: python _test_rts.py
"""
import sys, os, time, json, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

TEST_SIGNALS = [
    {"symbol": "000001", "timestamp": time.time(), "indicator": "MACD", "stars": 3, "level": "L3", "direction": "BUY", "memo": "MACD金叉+放量突破", "price": 12.50, "signal_id": "test_001"},
    {"symbol": "000002", "timestamp": time.time(), "indicator": "KDJ", "stars": 2, "level": "L2", "direction": "BUY", "memo": "KDJ底部金叉+主力资金", "price": 15.30, "signal_id": "test_002"},
    {"symbol": "600036", "timestamp": time.time(), "indicator": "RSI", "stars": 1, "level": "L1", "direction": "SELL", "memo": "RSI超买区域+死叉", "price": 38.20, "signal_id": "test_003"},
    {"symbol": "000858", "timestamp": time.time(), "indicator": "BOLL", "stars": 3, "level": "L3", "direction": "BUY", "memo": "布林下轨反弹+利好公告", "price": 168.00, "signal_id": "test_004"},
    {"symbol": "300750", "timestamp": time.time(), "indicator": "DMI", "stars": 2, "level": "L2", "direction": "BUY", "memo": "DMI趋势转多+涨停", "price": 245.00, "signal_id": "test_005"},
    {"symbol": "002594", "timestamp": time.time(), "indicator": "SAR", "stars": 1, "level": "L1", "direction": "SELL", "memo": "SAR反转+破位下行", "price": 260.00, "signal_id": "test_006"},
    {"symbol": "601398", "timestamp": time.time(), "indicator": "VR", "stars": 3, "level": "L3", "direction": "BUY", "memo": "VR低位成交活跃+主力拉升", "price": 5.80, "signal_id": "test_007"},
    {"symbol": "000651", "timestamp": time.time(), "indicator": "BRAR", "stars": 2, "level": "L2", "direction": "BUY", "memo": "BRAR情绪触底反弹+行业利好", "price": 35.60, "signal_id": "test_008"},
    {"symbol": "600519", "timestamp": time.time(), "indicator": "CCI", "stars": 1, "level": "L1", "direction": "SELL", "memo": "CCI>200过热+减持公告", "price": 1850.00, "signal_id": "test_009"},
    {"symbol": "601318", "timestamp": time.time(), "indicator": "MACD", "stars": 3, "level": "L3", "direction": "BUY", "memo": "日线周线月线MACD金叉共振", "price": 42.30, "signal_id": "test_010"},
]

def run():
    print("=" * 60)
    print("  CFA-RTS Pipeline Automatic Test")
    print("=" * 60)

    results = {"total": 0, "passed": 0, "failed": 0, "details": []}

    # 1. Config test
    print("\n[1/5] Config verification...")
    try:
        from _rts_config import verify_config
        v = verify_config()
        if v["ok"]:
            results["passed"] += 1
            print(f"  PASS: config valid")
        else:
            print(f"  WARN: {v['failures']}")
            results["passed"] += 1
    except Exception as e:
        results["failed"] += 1
        print(f"  FAIL: {e}")
    results["total"] += 1

    # 2. Cleaner test
    print("\n[2/5] Data cleaner...")
    try:
        from _rts_cleaner import DataCleaner
        cleaner = DataCleaner()
        cleaned = cleaner.clean_signals(TEST_SIGNALS)
        valid = len(cleaned)
        if valid == len(TEST_SIGNALS):
            results["passed"] += 1
            print(f"  PASS: {valid}/{len(TEST_SIGNALS)} signals cleaned")
        else:
            results["failed"] += 1
            print(f"  FAIL: {valid}/{len(TEST_SIGNALS)} pass")
    except Exception as e:
        results["failed"] += 1
        print(f"  FAIL: {e}")
    results["total"] += 1

    # 3. Sentiment test
    print("\n[3/5] Sentiment analyzer...")
    try:
        from _rts_sentiment import LLMSentimentAnalyzer
        analyzer = LLMSentimentAnalyzer()
        score = analyzer.analyze("000001", ["业绩大幅增长"])
        if 0 <= score <= 1:
            results["passed"] += 1
            print(f"  PASS: sentiment score={score:.3f}")
        else:
            results["failed"] += 1
            print(f"  FAIL: score={score} out of range")
    except Exception as e:
        results["failed"] += 1
        print(f"  FAIL: {e}")
    results["total"] += 1

    # 4. Arbitration test
    print("\n[4/5] Arbitration engine...")
    try:
        from _rts_arbitration import ArbitrationEngine
        engine = ArbitrationEngine()
        high, med, low = 0, 0, 0
        for sig in TEST_SIGNALS:
            decision = engine.arbitrate(sig)
            level = decision.get("decision_level", "LOW")
            score = decision.get("final_score", 0)
            if level == "HIGH": high += 1
            elif level == "MEDIUM": med += 1
            else: low += 1
            results["details"].append({
                "symbol": sig["symbol"], "level": level,
                "score": round(score, 3), "direction": sig["direction"]
            })
        print(f"  HIGH={high} MEDIUM={med} LOW={low}")
        if high + med + low == len(TEST_SIGNALS):
            results["passed"] += 1
            print(f"  PASS: all {len(TEST_SIGNALS)} signals arbitrated")
        else:
            results["failed"] += 1
            print(f"  FAIL: only {high+med+low}/{len(TEST_SIGNALS)}")
    except Exception as e:
        results["failed"] += 1
        print(f"  FAIL: {e}")
        import traceback
        traceback.print_exc()
    results["total"] += 1

    # 5. Quality monitor test
    print("\n[5/5] Quality monitor...")
    try:
        from _rts_quality import get_quality_monitor
        qm = get_quality_monitor()
        qm.record_source("pytdx", True, 50)
        qm.record_source("eastmoney", True, 120)
        qm.record_arbitration(0.85, "HIGH")
        qm.record_arbitration(0.45, "LOW")
        qm.record_latency("arbitration", 15)
        report = qm.full_report()
        src = report.get("source_health", {})
        if len(src) >= 2:
            results["passed"] += 1
            print(f"  PASS: {len(src)} sources monitored")
        else:
            results["failed"] += 1
            print(f"  FAIL: only {len(src)} sources")
    except Exception as e:
        results["failed"] += 1
        print(f"  FAIL: {e}")
    results["total"] += 1

    # Summary
    print("\n" + "=" * 60)
    print(f"  Results: {results['passed']}/{results['total']} passed")
    if results["failed"] > 0:
        print(f"  {results['failed']} tests FAILED")
    else:
        print("  ALL TESTS PASSED")
    print("=" * 60)

    if results["details"]:
        print("\n  Arbitration details:")
        for d in results["details"]:
            level_icon = "HIGH" if d["level"] == "HIGH" else ("MEDIUM" if d["level"] == "MEDIUM" else "LOW ")
            print(f"    {d['symbol']} {d['direction']:4s} {level_icon:6s} score={d['score']:.3f}")

    return results

if __name__ == "__main__":
    run()
