#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CFA并发控制性能基准测试

对比有锁 vs 无锁的性能影响

用法:
  python benchmark.py
"""

import sys
import time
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


def benchmark_append_safe(iterations: int = 100):
    """基准测试：安全追加（有锁）"""
    test_file = MEMORY_DIR / "_benchmark_test.md"
    
    # 清理测试文件
    if test_file.exists():
        test_file.unlink()
    test_file.write_text("# 基准测试\n\n", encoding='utf-8')
    
    start_time = time.time()
    
    for i in range(iterations):
        content = f"## 条目 {i}\n时间: {datetime.now().isoformat()}\n\n"
        _lock_manager.append_safe(test_file, content, timeout=5.0)
    
    elapsed = time.time() - start_time
    
    # 清理
    if test_file.exists():
        test_file.unlink()
    
    return {
        "operation": "append_safe (有锁)",
        "iterations": iterations,
        "total_sec": round(elapsed, 3),
        "avg_ms": round((elapsed / iterations) * 1000, 2)
    }


def benchmark_append_no_lock(iterations: int = 100):
    """基准测试：直接追加（无锁）"""
    test_file = MEMORY_DIR / "_benchmark_test.md"
    
    # 清理测试文件
    if test_file.exists():
        test_file.unlink()
    test_file.write_text("# 基准测试\n\n", encoding='utf-8')
    
    start_time = time.time()
    
    for i in range(iterations):
        content = f"## 条目 {i}\n时间: {datetime.now().isoformat()}\n\n"
        with open(test_file, 'a', encoding='utf-8') as f:
            f.write(content)
    
    elapsed = time.time() - start_time
    
    # 清理
    if test_file.exists():
        test_file.unlink()
    
    return {
        "operation": "append (无锁)",
        "iterations": iterations,
        "total_sec": round(elapsed, 3),
        "avg_ms": round((elapsed / iterations) * 1000, 2)
    }


def benchmark_atomic_update(iterations: int = 50):
    """基准测试：原子更新（有锁）"""
    test_file = MEMORY_DIR / "_benchmark_test.md"
    
    # 清理测试文件
    if test_file.exists():
        test_file.unlink()
    test_file.write_text("# 基准测试\n", encoding='utf-8')
    
    start_time = time.time()
    
    for i in range(iterations):
        def update_fn(content):
            return content + f"\n## 条目 {i}\n"
        
        _lock_manager.atomic_update(test_file, update_fn, timeout=5.0)
    
    elapsed = time.time() - start_time
    
    # 清理
    if test_file.exists():
        test_file.unlink()
    
    return {
        "operation": "atomic_update (有锁)",
        "iterations": iterations,
        "total_sec": round(elapsed, 3),
        "avg_ms": round((elapsed / iterations) * 1000, 2)
    }


def run_benchmark():
    """运行基准测试"""
    print("=" * 70)
    print("CFA并发控制性能基准测试")
    print("=" * 70)
    
    iterations_append = 100
    iterations_update = 50
    
    print(f"\n[测试1] 安全追加（有锁）- {iterations_append}次迭代")
    result1 = benchmark_append_safe(iterations_append)
    print(f"  总耗时: {result1['total_sec']}s")
    print(f"  平均: {result1['avg_ms']}ms/次")
    
    print(f"\n[测试2] 直接追加（无锁）- {iterations_append}次迭代")
    result2 = benchmark_append_no_lock(iterations_append)
    print(f"  总耗时: {result2['total_sec']}s")
    print(f"  平均: {result2['avg_ms']}ms/次")
    
    print(f"\n[测试3] 原子更新（有锁）- {iterations_update}次迭代")
    result3 = benchmark_atomic_update(iterations_update)
    print(f"  总耗时: {result3['total_sec']}s")
    print(f"  平均: {result3['avg_ms']}ms/次")
    
    # 计算性能影响
    print("\n" + "=" * 70)
    print("性能影响分析")
    print("=" * 70)
    
    overhead_append = ((result1['avg_ms'] - result2['avg_ms']) / result2['avg_ms']) * 100
    print(f"\n追加操作性能影响: +{overhead_append:.1f}%")
    print(f"  无锁: {result2['avg_ms']}ms/次")
    print(f"  有锁: {result1['avg_ms']}ms/次")
    
    if overhead_append < 100:
        print(f"  ✅ 性能影响可接受（<100%）")
    else:
        print(f"  ⚠️  性能影响较高（>=100%）")
    
    # 总结
    print("\n" + "=" * 70)
    print("总结")
    print("=" * 70)
    print(f"锁开销: {result1['avg_ms'] - result2['avg_ms']:.2f}ms/次")
    print(f"相对开销: {overhead_append:.1f}%")
    print(f"实际影响: 每次追加增加约{result1['avg_ms'] - result2['avg_ms']:.1f}ms")
    
    return result1, result2, result3


if __name__ == "__main__":
    run_benchmark()
