#!/usr/bin/env python3
# encoding: utf-8
"""
verify_sovereignty.py — CFA Agent 主权验证里程碑验收脚本
=========================================================
5项验收标准:
  1. Agent抛异常 -> CFA核心决策链50ms内隔离继续响应
  2. write_intent审计日志: 不可篡改 (链式哈希完整)
  3. 事件风暴注入1000条/秒 -> 总线不拥塞，高优先级不丢失，有丢弃摘要
  4. 基线学习: 快速学习模式 -> 指纹采集 + 影子验证器评分
  5. 质量报告: generate_quality_report() 格式完整

用法:
  deps_tools/python/python.exe verify_sovereignty.py

作者: 思雅
创建: 2026-05-31
"""

import os
import sys
import time
import json
import stat
import random
import threading
from pathlib import Path

# ═══ CFA 依赖自举 ═══
_mydir = os.path.dirname(os.path.abspath(__file__))
_boot = os.path.join(_mydir, '..', 'deps_tools', '_bootstrap.py')
if os.path.exists(_boot):
    exec(open(_boot, encoding='utf-8').read())
# ══════════════════════════════════════════════════════════════════════

# 添加tools目录到path
sys.path.insert(0, _mydir)

PASS_COUNT = 0
FAIL_COUNT = 0

def check(name, condition, detail=""):
    global PASS_COUNT, FAIL_COUNT
    if condition:
        PASS_COUNT += 1
        print(f"  [PASS] {name}")
        if detail:
            print(f"         {detail}")
    else:
        FAIL_COUNT += 1
        print(f"  [FAIL] {name}")
        if detail:
            print(f"         {detail}")
    return condition


# ============================================================
# Test 1: 50ms故障隔离测试
# ============================================================
def test_fault_isolation():
    print("\n" + "=" * 60)
    print("Test 1: 50ms Fault Isolation")
    print("=" * 60)
    
    from _fault_isolation import FaultIsolator, IsolationResult
    
    isolator = FaultIsolator(timeout_ms=50)
    
    # 1a: 正常函数应快速完成
    def fast_func():
        return 42
    
    r = isolator.execute(fast_func)
    check("1.1 Fast func completes", r.success and r.result == 42,
          f"elapsed={r.elapsed_ms:.1f}ms")
    
    # 1b: 慢函数应被50ms隔离
    def slow_func():
        time.sleep(1.0)
        return "should not reach"
    
    t0 = time.perf_counter()
    r = isolator.execute(slow_func)
    elapsed = (time.perf_counter() - t0) * 1000
    
    check("1.2 Slow func isolated within 50ms", 
          r.isolated and elapsed < 100,
          f"isolated={r.isolated}, elapsed={elapsed:.1f}ms")
    
    # 1c: 异常函数应被隔离
    def error_func():
        raise RuntimeError("injected fault")
    
    r = isolator.execute(error_func)
    check("1.3 Error func isolated", 
          r.isolated and "RuntimeError" in (r.error or ""),
          f"error={r.error}")
    
    # 1d: 隔离后CFA核心继续响应（主线程不阻塞）
    results = []
    def cfa_core_response():
        """模拟CFA核心响应"""
        results.append(time.perf_counter())
        return "core OK"
    
    # 同时发起慢函数和核心响应
    t0 = time.perf_counter()
    r_slow = isolator.execute(slow_func)
    r_core = isolator.execute(cfa_core_response)
    core_elapsed = (time.perf_counter() - t0) * 1000
    
    check("1.4 CFA core continues after isolation",
          r_core.success and r_core.result == "core OK",
          f"core_elapsed={core_elapsed:.1f}ms")
    
    # 统计
    stats = isolator.get_stats()
    check("1.5 Isolation stats tracked",
          stats["total_calls"] >= 4 and stats["total_timeout"] >= 2,
          f"calls={stats['total_calls']}, timeouts={stats['total_timeout']}")
    
    isolator.shutdown()
    return PASS_COUNT


# ============================================================
# Test 2: 审计日志不可变测试
# ============================================================
def test_immutable_audit():
    print("\n" + "=" * 60)
    print("Test 2: Immutable Audit Log (write_intent)")
    print("=" * 60)
    
    from _write_intent import WriteIntentLog
    
    # 使用临时测试文件
    test_file = Path(__file__).parent.parent / "_cache" / "verify_audit_test.log"
    if test_file.exists():
        try:
            os.chmod(test_file, stat.S_IREAD | stat.S_IWRITE)
            test_file.unlink()
        except:
            pass
    
    log = WriteIntentLog(audit_file=test_file)
    
    # 2a: 写入10条记录
    records_written = []
    for i in range(10):
        r = log.write(f"test_op_{i}", "agent", {"index": i, "data": f"value_{i}"})
        records_written.append(r)
    
    check("2.1 Written 10 records", len(records_written) == 10,
          f"first_hash={records_written[0]['record_hash'][:16]}...")
    
    # 2b: 验证链式哈希完整性
    integrity = log.verify_integrity()
    check("2.2 Chain integrity valid",
          integrity["valid"] and integrity["total_records"] == 10,
          f"records={integrity['total_records']}")
    
    # 2c: 尝试篡改（覆写）
    tamper_result = log.attempt_tamper_test()
    
    overwrite_blocked = "PASS" in tamper_result.get("overwrite", "")
    check("2.3 Overwrite blocked (readonly)",
          overwrite_blocked,
          f"result={tamper_result.get('overwrite', 'N/A')}")
    
    # 2d: 篡改后完整性仍然OK
    final_integrity = tamper_result.get("final_integrity", {})
    check("2.4 Integrity after tamper attempt",
          final_integrity.get("valid", False),
          f"records={final_integrity.get('total_records', 0)}")
    
    # 2e: 读取记录验证数据正确
    all_records = log.read_all()
    check("2.5 Records readable and complete",
          len(all_records) >= 10,
          f"total={len(all_records)}")
    
    # 2f: 验证每条记录的数据哈希
    data_ok = True
    for rec in all_records[:10]:
        expected_hash = log._compute_data_hash(rec.get("data", {}))
        if rec.get("data_hash") != expected_hash:
            data_ok = False
            break
    
    check("2.6 Data hash integrity", data_ok)
    
    # 统计
    stats = log.get_stats()
    check("2.7 Audit stats tracked",
          stats["total"] >= 10,
          f"total={stats['total']}, ops={stats['operations']}")
    
    # 清理
    try:
        os.chmod(test_file, stat.S_IREAD | stat.S_IWRITE)
        test_file.unlink()
    except:
        pass
    
    return PASS_COUNT


# ============================================================
# Test 3: 事件风暴测试
# ============================================================
def test_event_storm():
    print("\n" + "=" * 60)
    print("Test 3: Event Storm (1000 events/sec)")
    print("=" * 60)
    
    from _event_bus import TokenBucket, HIGH_PRIORITY_THRESHOLD, get_storm_report
    
    # 3a: 令牌桶正常限流
    bucket = TokenBucket(max_events_per_min=60)
    
    sent = 0
    dropped = 0
    for i in range(100):
        if bucket.try_acquire("test_event", 5):
            sent += 1
        else:
            dropped += 1
    
    check("3.1 Normal rate limiting works",
          sent > 0 and dropped > 0,
          f"sent={sent}, dropped={dropped}")
    
    # 3b: 高优先级不被丢弃
    bucket2 = TokenBucket(max_events_per_min=10)
    bucket2.tokens = 0  # 清空令牌
    high_sent = 0
    for i in range(20):
        if bucket2.try_acquire("critical_alert", HIGH_PRIORITY_THRESHOLD + 1):
            high_sent += 1
    
    check("3.2 High priority never dropped",
          high_sent == 20,
          f"high_priority_sent={high_sent}/20")
    
    # 3c: 风暴注入 (模拟1000条/秒)
    bucket3 = TokenBucket(max_events_per_min=60)
    
    storm_sent = 0
    storm_dropped = 0
    t0 = time.time()
    
    # 快速注入2000个事件
    for i in range(2000):
        if bucket3.try_acquire(f"storm_event_{i % 10}", 5):
            storm_sent += 1
        else:
            storm_dropped += 1
    
    elapsed = time.time() - t0
    rate = 2000 / max(elapsed, 0.001)
    
    check("3.3 Storm injection handled",
          storm_dropped > storm_sent,  # 大部分应该被丢弃
          f"sent={storm_sent}, dropped={storm_dropped}, rate={rate:.0f}/sec")
    
    # 3d: 风暴统计摘要
    stats = bucket3.get_stats()
    check("3.4 Storm stats tracked",
          stats["total_dropped"] > 0,
          f"total_dropped={stats['total_dropped']}, storm_mode={stats.get('storm_mode')}")
    
    # 3e: 风暴报告可获取
    report = get_storm_report()
    check("3.5 Storm report available",
          "all_stats" in report,
          f"sources={list(report.get('all_stats', {}).keys())}")
    
    # 3f: 统计中记录丢弃类型分布
    check("3.6 Dropped by type tracked",
          len(stats.get("dropped_by_type", {})) > 0,
          f"types={len(stats.get('dropped_by_type', {}))}")
    
    return PASS_COUNT


# ============================================================
# Test 4: 基线学习测试
# ============================================================
def test_baseline_learning():
    print("\n" + "=" * 60)
    print("Test 4: Baseline Learning (quick mode)")
    print("=" * 60)
    
    from _baseline_learner import BaselineLearner, ShadowValidator, GOLDEN_BASELINE
    
    # 4a: 影子验证器 — 正常样本应通过
    validator = ShadowValidator()
    
    normal_sample = {
        "cpu_percent": 15,
        "mem_percent": 40,
        "event_rate_per_min": 10,
        "process_count": 80,
        "disk_io_mb_per_min": 5
    }
    
    result = validator.validate(normal_sample)
    check("4.1 Normal sample passes validation",
          result["score"] > 0.8 and not result["is_anomaly"],
          f"score={result['score']}, anomalies={len(result['anomalies'])}")
    
    # 4b: 影子验证器 — 异常样本应被检测
    attack_sample = {
        "cpu_percent": 95,
        "mem_percent": 98,
        "event_rate_per_min": 500,
        "process_count": 400,
        "disk_io_mb_per_min": 300
    }
    
    result = validator.validate(attack_sample)
    check("4.2 Attack sample detected as anomaly",
          result["is_anomaly"] and len(result["anomalies"]) > 0,
          f"score={result['score']}, anomalies={len(result['anomalies'])}")
    
    # 4c: 基线学习器 — 快速学习模式
    learner = BaselineLearner(learning_hours=5/3600.0)  # 5秒
    
    # 模拟正常采样
    for i in range(30):
        sample = {
            "cpu": random.uniform(10, 30),
            "mem": random.uniform(35, 55),
            "events": random.randint(5, 20),
            "procs": random.randint(70, 100),
            "disk_io": random.uniform(3, 8)
        }
        r = learner.record_sample(**sample)
    
    check("4.3 Learning samples recorded",
          learner.total_samples == 30,
          f"samples={learner.total_samples}")
    
    # 4d: 评分曲线
    curve = learner.validator.get_score_curve_summary()
    check("4.4 Score curve generated",
          curve["count"] == 30 and curve["mean"] > 0.5,
          f"count={curve['count']}, mean={curve['mean']}")
    
    # 4e: 模拟攻击+正常双测
    attack_samples = [
        {"cpu_percent": 95, "mem_percent": 95, "event_rate_per_min": 500,
         "process_count": 300, "disk_io_mb_per_min": 200},
        {"cpu_percent": 99, "mem_percent": 98, "event_rate_per_min": 1000,
         "process_count": 500, "disk_io_mb_per_min": 500},
    ]
    normal_samples = [
        {"cpu_percent": 15, "mem_percent": 40, "event_rate_per_min": 10,
         "process_count": 80, "disk_io_mb_per_min": 5},
        {"cpu_percent": 25, "mem_percent": 50, "event_rate_per_min": 15,
         "process_count": 90, "disk_io_mb_per_min": 8},
        {"cpu_percent": 20, "mem_percent": 45, "event_rate_per_min": 12,
         "process_count": 85, "disk_io_mb_per_min": 6},
    ]
    
    sim = learner.run_simulation_test(attack_samples, normal_samples)
    check("4.5 Simulation test - true positive rate",
          sim["true_positive_rate"] >= 0.5,
          f"TPR={sim['true_positive_rate']}")
    
    check("4.6 Simulation test - false positive rate",
          sim["false_positive_rate"] <= 0.5,
          f"FPR={sim['false_positive_rate']}")
    
    # 4f: 学习器状态
    status = learner.get_status()
    check("4.7 Learner status complete",
          status["total_samples"] == 30 and "anomaly_rate" in status,
          f"anomaly_rate={status['anomaly_rate']}")
    
    return PASS_COUNT


# ============================================================
# Test 5: 质量报告生成
# ============================================================
def test_quality_report():
    print("\n" + "=" * 60)
    print("Test 5: Quality Report Generation")
    print("=" * 60)
    
    from _baseline_learner import BaselineLearner
    
    # 创建学习器并喂入数据
    learner = BaselineLearner(learning_hours=1/3600.0)  # 1秒
    
    for i in range(20):
        learner.record_sample(
            cpu=random.uniform(10, 30),
            mem=random.uniform(35, 55),
            events=random.randint(5, 20),
            procs=random.randint(70, 100),
            disk_io=random.uniform(3, 8)
        )
    
    # 强制结束学习
    learner.learning = False
    learner.learning_end = time.time()
    learner._establish_baseline()
    
    # 生成报告
    report = learner.generate_quality_report()
    
    # 5a: 报告结构完整
    required_keys = [
        "title", "generated_at", "learning_summary", 
        "baseline_metrics", "golden_baseline",
        "shadow_validator", "simulation_test", "verdict"
    ]
    missing = [k for k in required_keys if k not in report]
    check("5.1 Report structure complete",
          len(missing) == 0,
          f"missing_keys={missing}" if missing else f"keys={len(report)}")
    
    # 5b: 学习摘要存在
    ls = report.get("learning_summary", {})
    check("5.2 Learning summary present",
          "total_samples" in ls and "learning_complete" in ls,
          f"samples={ls.get('total_samples')}, complete={ls.get('learning_complete')}")
    
    # 5c: 模拟测试结果存在
    sim = report.get("simulation_test", {})
    check("5.3 Simulation test in report",
          "false_positive_rate" in sim and "true_positive_rate" in sim,
          f"FPR={sim.get('false_positive_rate')}, TPR={sim.get('true_positive_rate')}")
    
    # 5d: 判定结果存在
    verdict = report.get("verdict", {})
    check("5.4 Verdict present",
          "passed" in verdict and "reason" in verdict and "ready_for_p3" in verdict,
          f"passed={verdict.get('passed')}, reason={verdict.get('reason', '')[:60]}")
    
    # 5e: 报告已保存到文件
    from _baseline_learner import REPORT_FILE
    check("5.5 Report saved to file",
          REPORT_FILE.exists(),
          f"path={REPORT_FILE}, size={REPORT_FILE.stat().st_size if REPORT_FILE.exists() else 0}B")
    
    # 5f: 影子验证器评分曲线在报告中
    sv = report.get("shadow_validator", {})
    check("5.6 Score curve in report",
          "score_curve" in sv and sv["score_curve"].get("count", 0) > 0,
          f"curve_count={sv.get('score_curve', {}).get('count', 0)}")
    
    return PASS_COUNT


# ============================================================
# Main
# ============================================================
def main():
    global PASS_COUNT, FAIL_COUNT
    
    print("=" * 60)
    print("CFA Agent Sovereignty Verification")
    print("=" * 60)
    print(f"Time: {time.strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"Python: {sys.version.split()[0]}")
    print()
    
    t0 = time.time()
    
    test_fault_isolation()
    test_immutable_audit()
    test_event_storm()
    test_baseline_learning()
    test_quality_report()
    
    elapsed = time.time() - t0
    
    print("\n" + "=" * 60)
    total = PASS_COUNT + FAIL_COUNT
    print(f"RESULT: {PASS_COUNT}/{total} passed, {FAIL_COUNT} failed ({elapsed:.1f}s)")
    print("=" * 60)
    
    if FAIL_COUNT == 0:
        print("\n[OK] ALL TESTS PASSED - Sovereignty verification complete")
        print("     Ready for P3 (RTS signal integration)")
    else:
        print(f"\n[FAIL] {FAIL_COUNT} test(s) failed - Fix before proceeding to P3")
    
    return FAIL_COUNT == 0


if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)
