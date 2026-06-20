#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CFA并发压力测试 - 模拟3个AI实例同时写入

测试场景：
1. 3个AI实例同时向向量库导入数据
2. 3个AI实例同时追加到MEMORY.md
3. 检测是否有死锁或数据损坏

用法:
  python stress_test.py --workers 3 --iterations 10
"""

import sys
import os
import time
import json
import multiprocessing
from pathlib import Path
from datetime import datetime

# 依赖自举
_mydir = Path(__file__).parent
_boot = _mydir.parent / 'deps_tools' / '_bootstrap.py'
if _boot.exists():
    exec(open(_boot, encoding='utf-8').read())

from _cfa_lock import create_lock_manager

MEMORY_DIR = _mydir.parent
_lock_manager = create_lock_manager(MEMORY_DIR)


def worker_vector_import(worker_id: int, iterations: int, results: dict):
    """工作线程：向量库导入测试"""
    try:
        # 确保在多进程环境中正确导入
        sys.path.insert(0, str(_mydir))
        from cnx_chroma import add_entry, BASE_DIR
        
        success = 0
        failed = 0
        start_time = time.time()
        
        for i in range(iterations):
            try:
                title = f"Worker{worker_id}_Entry{i}_{datetime.now().strftime('%H%M%S')}"
                content = f"并发测试数据 - 工作线程{worker_id}，第{i}次迭代"
                
                # 调用cnx_chroma的add_entry（已加锁保护）
                add_entry(title, content, priority="normal")
                success += 1
            except Exception as e:
                failed += 1
                print(f"  [Worker{worker_id}] 导入失败: {e}")
        
        elapsed = time.time() - start_time
        results[f"worker_{worker_id}_vector"] = {
            "success": success,
            "failed": failed,
            "elapsed_sec": round(elapsed, 2),
            "avg_ms_per_entry": round((elapsed / iterations) * 1000, 2) if iterations > 0 else 0
        }
    except Exception as e:
        print(f"[Worker{worker_id}] 向量导入测试异常: {e}")
        import traceback
        traceback.print_exc()
        results[f"worker_{worker_id}_vector"] = {"error": str(e)}


def worker_memory_append(worker_id: int, iterations: int, results: dict):
    """工作线程：MEMORY.md追加测试"""
    try:
        memory_file = MEMORY_DIR / "MEMORY.md"
        
        success = 0
        failed = 0
        start_time = time.time()
        
        for i in range(iterations):
            try:
                formatted = f"### 并发测试条目\n" \
                           f"**Worker{worker_id}** - 第{i}次迭代\n" \
                           f"时间: {datetime.now().isoformat()}\n\n"
                
                # 使用append_safe（已加锁保护）
                if _lock_manager.append_safe(memory_file, formatted, timeout=10.0):
                    success += 1
                else:
                    failed += 1
            except Exception as e:
                failed += 1
                print(f"  [Worker{worker_id}] 追加失败: {e}")
        
        elapsed = time.time() - start_time
        results[f"worker_{worker_id}_memory"] = {
            "success": success,
            "failed": failed,
            "elapsed_sec": round(elapsed, 2),
            "avg_ms_per_entry": round((elapsed / iterations) * 1000, 2) if iterations > 0 else 0
        }
    except Exception as e:
        print(f"[Worker{worker_id}] 记忆追加测试异常: {e}")
        results[f"worker_{worker_id}_memory"] = {"error": str(e)}


def run_stress_test(workers: int = 3, iterations: int = 10):
    """运行压力测试"""
    print("=" * 70)
    print("CFA并发压力测试")
    print("=" * 70)
    print(f"工作线程数: {workers}")
    print(f"每线程迭代: {iterations}")
    print(f"总操作数: {workers * iterations * 2}（向量导入 + 记忆追加）")
    print("=" * 70)
    
    # 共享结果字典
    manager = multiprocessing.Manager()
    results = manager.dict()
    
    processes = []
    start_time = time.time()
    
    # 启动工作线程
    for i in range(workers):
        # 向量导入进程
        p1 = multiprocessing.Process(
            target=worker_vector_import,
            args=(i, iterations, results)
        )
        p1.start()
        processes.append(p1)
        
        # 记忆追加进程
        p2 = multiprocessing.Process(
            target=worker_memory_append,
            args=(i, iterations, results)
        )
        p2.start()
        processes.append(p2)
    
    # 等待所有进程完成
    for p in processes:
        p.join()
    
    total_elapsed = time.time() - start_time
    
    # 收集结果
    print("\n" + "=" * 70)
    print("测试结果")
    print("=" * 70)
    
    total_success = 0
    total_failed = 0
    
    for key in sorted(results.keys()):
        result = results[key]
        if "error" in result:
            print(f"\n❌ {key}: {result['error']}")
            continue
        
        print(f"\n📊 {key}:")
        print(f"   成功: {result['success']}")
        print(f"   失败: {result['failed']}")
        print(f"   耗时: {result['elapsed_sec']}s")
        print(f"   平均: {result['avg_ms_per_entry']}ms/条")
        
        total_success += result.get('success', 0)
        total_failed += result.get('failed', 0)
    
    # 死锁检测
    print("\n" + "=" * 70)
    print("死锁检测")
    print("=" * 70)
    
    deadlocks = _lock_manager.detect_deadlock(timeout_sec=5.0)
    if deadlocks:
        print(f"❌ 发现{len(deadlocks)}个死锁:")
        for dl in deadlocks:
            print(f"   - {dl['resource']}: 持有{dl['holding_time_sec']}s, PID={dl['pid']}")
    else:
        print("✅ 无死锁")
    
    # 总结
    print("\n" + "=" * 70)
    print("总结")
    print("=" * 70)
    print(f"总成功: {total_success}")
    print(f"总失败: {total_failed}")
    print(f"成功率: {total_success/(total_success+total_failed)*100:.1f}%" if (total_success+total_failed) > 0 else "N/A")
    print(f"总耗时: {round(total_elapsed, 2)}s")
    print(f"吞吐量: {round((total_success+total_failed)/total_elapsed, 1)} 操作/秒" if total_elapsed > 0 else "N/A")
    
    # 判断测试是否通过
    if total_failed == 0 and len(deadlocks) == 0:
        print("\n✅ 测试通过！并发控制正常工作")
        return True
    else:
        print("\n❌ 测试失败！存在并发问题")
        return False


def main():
    import argparse
    
    parser = argparse.ArgumentParser(description="CFA并发压力测试")
    parser.add_argument("--workers", type=int, default=3, help="工作线程数（默认3）")
    parser.add_argument("--iterations", type=int, default=10, help="每线程迭代次数（默认10）")
    
    args = parser.parse_args()
    
    success = run_stress_test(args.workers, args.iterations)
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()
