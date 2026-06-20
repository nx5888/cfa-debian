# -*- coding: utf-8 -*-
"""
_test_sync_performance.py - 增量同步性能测试
==============================================

测试场景：
1. 小规模（143条）- 当前实际规模
2. 中规模（1000条）- 模拟增长
3. 大规模（5000条）- 压力测试
4. 超大规模（10000条）- 极限测试

对比指标：
- 内存占用
- 加载时间
- 处理时间
- 总耗时
"""

import sys
import os
import time
import tracemalloc
from pathlib import Path

# 添加依赖路径
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'deps_tools'))

from _bootstrap import ensure_deps
ensure_deps()

from _auto_index import sync_assoc_index, get_vector_db, load_assoc_index

def test_performance(scale: str, mock_count: int):
    """
    测试不同规模的同步性能
    
    Args:
        scale: 规模名称
        mock_count: 模拟条目数
    """
    print(f"\n{'='*60}")
    print(f"测试规模: {scale} ({mock_count}条)")
    print(f"{'='*60}")
    
    # 启动内存跟踪
    tracemalloc.start()
    start_time = time.time()
    
    try:
        # 执行同步
        sync_assoc_index(use_llm=False, batch_size=500)
        
        # 统计
        elapsed = time.time() - start_time
        current, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        
        print(f"\n✅ 性能指标:")
        print(f"   总耗时: {elapsed:.2f}秒")
        print(f"   当前内存: {current / 1024 / 1024:.2f} MB")
        print(f"   峰值内存: {peak / 1024 / 1024:.2f} MB")
        
        return {
            'scale': scale,
            'count': mock_count,
            'time': elapsed,
            'memory_current_mb': current / 1024 / 1024,
            'memory_peak_mb': peak / 1024 / 1024,
        }
    except Exception as e:
        tracemalloc.stop()
        print(f"\n❌ 测试失败: {e}")
        return None


def main():
    print("=== CFA增量同步性能测试 ===\n")
    
    # 获取实际向量库规模
    _, collection = get_vector_db()
    actual_count = collection.count()
    
    print(f"当前向量库规模: {actual_count}条\n")
    
    # 测试配置
    test_cases = [
        ("小规模(当前)", actual_count),
        ("中规模", 1000),
        ("大规模", 5000),
        ("超大规模", 10000),
    ]
    
    results = []
    
    for scale, count in test_cases:
        # 注意：实际测试只运行当前规模，其他规模需要模拟数据
        if count == actual_count:
            result = test_performance(scale, count)
            if result:
                results.append(result)
        else:
            print(f"\n⚠️ 跳过 {scale} 测试（需要模拟数据）")
            print(f"   提示：可使用 --mock 参数生成测试数据")
    
    # 输出报告
    if results:
        print(f"\n{'='*60}")
        print(f"性能测试报告")
        print(f"{'='*60}")
        print(f"{'规模':<15} {'条目数':<10} {'耗时(s)':<10} {'峰值内存(MB)':<15}")
        print(f"{'-'*60}")
        for r in results:
            print(f"{r['scale']:<15} {r['count']:<10} {r['time']:<10.2f} {r['memory_peak_mb']:<15.2f}")
        
        # 优化建议
        print(f"\n💡 优化建议:")
        if results[0]['time'] < 5:
            print(f"   ✅ 当前规模性能优秀（<5秒）")
        elif results[0]['time'] < 15:
            print(f"   ⚠️ 当前规模性能可接受（5-15秒）")
        else:
            print(f"   ❌ 当前规模性能较差（>15秒），建议优化")
        
        if results[0]['memory_peak_mb'] < 100:
            print(f"   ✅ 内存占用合理（<100MB）")
        elif results[0]['memory_peak_mb'] < 500:
            print(f"   ⚠️ 内存占用较高（100-500MB）")
        else:
            print(f"   ❌ 内存占用过高（>500MB），建议减小batch_size")


if __name__ == "__main__":
    main()
