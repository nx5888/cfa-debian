#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
_rts_self_test.py — RTS Pipeline 闭环自测
==========================================
Pangu 每 5 分钟触发一次，10 条模拟信号全链路跑。失败三次→告警+自恢复。结果写 WriteIntent。
"""
import sys, os, time, json, logging
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

logger = logging.getLogger("cfa.rts.selftest")

TEST_SIGNALS = [
    {"symbol": "000001", "indicator": "MACD", "stars": 3, "level": "L3", "direction": "BUY", "memo": "MACD金叉突破", "price": 12.5, "signal_id": "selftest_001", "timestamp": time.time()},
    {"symbol": "000002", "indicator": "KDJ",  "stars": 2, "level": "L2", "direction": "BUY", "memo": "KDJ金叉主力", "price": 15.3, "signal_id": "selftest_002", "timestamp": time.time()},
    {"symbol": "600036", "indicator": "RSI",  "stars": 1, "level": "L1", "direction": "SELL","memo": "RSI超买",      "price": 38.2, "signal_id": "selftest_003", "timestamp": time.time()},
    {"symbol": "000858", "indicator": "BOLL", "stars": 3, "level": "L3", "direction": "BUY", "memo": "布林反弹利好",  "price": 168.0,"signal_id": "selftest_004", "timestamp": time.time()},
    {"symbol": "300750", "indicator": "DMI",  "stars": 2, "level": "L2", "direction": "BUY", "memo": "DMI趋势涨停",   "price": 245.0,"signal_id": "selftest_005", "timestamp": time.time()},
    {"symbol": "002594", "indicator": "SAR",  "stars": 1, "level": "L1", "direction": "SELL","memo": "SAR反转破位",   "price": 260.0,"signal_id": "selftest_006", "timestamp": time.time()},
    {"symbol": "601398", "indicator": "VR",   "stars": 3, "level": "L3", "direction": "BUY", "memo": "VR低位主力",   "price": 5.8,  "signal_id": "selftest_007", "timestamp": time.time()},
    {"symbol": "000651", "indicator": "BRAR", "stars": 2, "level": "L2", "direction": "BUY", "memo": "BRAR反弹利好",  "price": 35.6, "signal_id": "selftest_008", "timestamp": time.time()},
    {"symbol": "600519", "indicator": "CCI",  "stars": 1, "level": "L1", "direction": "SELL","memo": "CCI过热减持",   "price": 1850.0,"signal_id":"selftest_009","timestamp": time.time()},
    {"symbol": "601318", "indicator": "MACD", "stars": 3, "level": "L3", "direction": "BUY", "memo": "日周月金叉共振","price": 42.3, "signal_id": "selftest_010", "timestamp": time.time()},
]

EXPECTED = [
    {"symbol": "000001", "min_score": 0.80, "likely": "HIGH"},
    {"symbol": "000002", "min_score": 0.65, "likely": "HIGH"},
    {"symbol": "600036", "max_score": 0.55, "likely": "LOW"},
    {"symbol": "000858", "min_score": 0.65, "likely": "HIGH"},
    {"symbol": "300750", "min_score": 0.55, "likely": "MEDIUM"},
    {"symbol": "002594", "max_score": 0.55, "likely": "LOW"},
    {"symbol": "601398", "min_score": 0.80, "likely": "HIGH"},
    {"symbol": "000651", "min_score": 0.55, "likely": "MEDIUM"},
    {"symbol": "600519", "max_score": 0.55, "likely": "LOW"},
    {"symbol": "601318", "min_score": 0.80, "likely": "HIGH"},
]

_state = {"run_count": 0, "fail_count": 0, "last_run": 0, "last_result": None}

def run_self_test() -> dict:
    import traceback
    result = {"ts": time.time(), "passed": True, "details": [], "errors": []}
    start = time.time()

    # 1. Cleaner
    try:
        from _rts_cleaner import DataCleaner
        c = DataCleaner()
        cleaned = c.clean_signals(TEST_SIGNALS)
        if len(cleaned) < 8:
            result["passed"] = False
            result["errors"].append(f"cleaner only returned {len(cleaned)} signals")
    except Exception as e:
        result["passed"] = False
        result["errors"].append(f"cleaner: {e}")

    # 2. Arbitration
    try:
        from _rts_arbitration import ArbitrationEngine
        engine = ArbitrationEngine()
        for i, sig in enumerate(TEST_SIGNALS):
            decision = engine.arbitrate(sig)
            score = decision.get("final_score", 0)
            level = decision.get("decision_level", "LOW")
            exp = EXPECTED[i]
            check = True
            note = "ok"
            if "min_score" in exp and score < exp["min_score"]:
                check = False
                note = f"score={score:.3f} < min={exp['min_score']}"
            if "max_score" in exp and score > exp["max_score"]:
                check = False
                note = f"score={score:.3f} > max={exp['max_score']}"
            result["details"].append({"symbol": sig["symbol"], "score": round(score, 3), "level": level, "expected": exp["likely"], "check": check, "note": note})
            if not check:
                result["passed"] = False
                result["errors"].append(f"{sig['symbol']}: {note}")
    except Exception as e:
        result["passed"] = False
        result["errors"].append(f"arbitration: {e}")
        traceback.print_exc()

    result["duration_ms"] = round((time.time() - start) * 1000, 1)

    _state["run_count"] += 1
    _state["last_run"] = time.time()
    _state["last_result"] = result
    if not result["passed"]:
        _state["fail_count"] += 1
    else:
        _state["fail_count"] = 0

    # WriteIntent audit
    try:
        from _write_intent import write_intent
        write_intent("rts_self_test", "pangu", {"passed": result["passed"], "errors": result["errors"][:3], "duration_ms": result["duration_ms"]})
    except: pass

    return result

def auto_recover():
    """Self-test failed 3 consecutive times → restart RTS pipeline"""
    if _state["fail_count"] >= 3:
        logger.warning(f"RTS self-test failed {_state['fail_count']} times, attempting recovery")
        try:
            from _rts_pangu_adapter import get_adapter
            adapter = get_adapter()
            adapter._init_modules()
            _state["fail_count"] = 0
            logger.info("RTS modules reinitialized")
            return True
        except Exception as e:
            logger.error(f"RTS recovery failed: {e}")
    return False

def get_self_test_status() -> dict:
    return {"run_count": _state["run_count"], "fail_count": _state["fail_count"], "last_run": _state["last_run"], "last_passed": _state["last_result"]["passed"] if _state["last_result"] else None}

if __name__ == "__main__":
    r = run_self_test()
    print(json.dumps(r, ensure_ascii=False, indent=2))
