#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
test_api.py - CFA GUI API自动化测试
====================================
测试所有24个API端点,生成测试报告

用法:
  python test_api.py              # 运行所有测试
  python test_api.py --verbose    # 详细输出
"""

import requests
import time
import json
from datetime import datetime
from typing import Dict, List

# 配置
BASE_URL = "http://localhost:8899"
TIMEOUT = 5  # 秒

# 测试结果
test_results = {
    "total": 0,
    "passed": 0,
    "failed": 0,
    "errors": [],
    "performance": []
}

def test_endpoint(method: str, endpoint: str, expected_status: int = 200, data: Dict = None, params: Dict = None, name: str = "") -> bool:
    """测试单个API端点"""
    test_results["total"] += 1
    url = f"{BASE_URL}{endpoint}"
    
    try:
        start_time = time.time()
        
        if method == "GET":
            response = requests.get(url, params=params, timeout=TIMEOUT)
        elif method == "POST":
            response = requests.post(url, json=data, timeout=TIMEOUT)
        elif method == "DELETE":
            response = requests.delete(url, timeout=TIMEOUT)
        else:
            raise ValueError(f"不支持的HTTP方法: {method}")
        
        elapsed = (time.time() - start_time) * 1000  # 毫秒
        test_results["performance"].append({"endpoint": endpoint, "time_ms": elapsed})
        
        # 检查状态码
        if response.status_code == expected_status:
            test_results["passed"] += 1
            print(f"  ✅ {name or endpoint} ({elapsed:.0f}ms)")
            return True
        else:
            test_results["failed"] += 1
            error_msg = f"❌ {name or endpoint}: 期望{expected_status}, 实际{response.status_code}"
            test_results["errors"].append(error_msg)
            print(f"  {error_msg}")
            return False
            
    except requests.exceptions.ConnectionError:
        test_results["failed"] += 1
        error_msg = f"❌ {name or endpoint}: 连接失败(服务未启动?)"
        test_results["errors"].append(error_msg)
        print(f"  {error_msg}")
        return False
    except Exception as e:
        test_results["failed"] += 1
        error_msg = f"❌ {name or endpoint}: {str(e)}"
        test_results["errors"].append(error_msg)
        print(f"  {error_msg}")
        return False

def run_tests(verbose: bool = False):
    """运行所有测试"""
    print("=" * 70)
    print("CFA GUI API自动化测试")
    print("=" * 70)
    print(f"测试时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"目标服务: {BASE_URL}")
    print("=" * 70)
    print()
    
    # 1. 系统状态端点(7个)
    print("📊 1. 系统状态端点 (7个)")
    test_endpoint("GET", "/api/health", name="健康检查")
    test_endpoint("GET", "/api/status/memory", name="记忆状态")
    test_endpoint("GET", "/api/status/vector", name="向量库状态")
    test_endpoint("GET", "/api/status/cache", name="缓存状态")
    test_endpoint("GET", "/api/status/license", name="授权状态")
    test_endpoint("GET", "/api/status/fcg", name="FCG状态")
    # WebSocket测试(仅检查端点存在)
    test_endpoint("GET", "/docs", name="API文档")
    print()
    
    # 2. 记忆浏览端点(4个)
    print("📚 2. 记忆浏览端点 (4个)")
    test_endpoint("GET", "/api/memory/list", name="记忆文件列表")
    test_endpoint("GET", "/api/memory/detail/MEMORY.md", name="记忆文件详情")
    test_endpoint("GET", "/api/memory/content/MEMORY.md", name="记忆文件内容")
    test_endpoint("GET", "/api/memory/search", params={"q": "CFA"}, name="全文搜索")
    print()
    
    # 3. FCG Monitor端点(4个)
    print("🔄 3. FCG Monitor端点 (4个)")
    test_endpoint("GET", "/api/fcg/status", name="FCG状态(详细)")
    test_endpoint("GET", "/api/fcg/history", name="FCG历史")
    test_endpoint("POST", "/api/fcg/trigger", name="FCG触发")
    test_endpoint("GET", "/api/fcg/metrics", name="FCG性能指标")
    print()
    
    # 4. License Manager端点(4个)
    print("🔑 4. License Manager端点 (4个)")
    test_endpoint("GET", "/api/license/status", name="授权状态(详细)")
    test_endpoint("GET", "/api/license/hardware_id", name="硬件指纹")
    test_endpoint("POST", "/api/license/activate", name="激活许可证")
    test_endpoint("POST", "/api/license/verify", name="验证许可证")
    print()
    
    # 5. VectorDB Admin端点(5个)
    print("🗄️ 5. VectorDB Admin端点 (5个)")
    test_endpoint("GET", "/api/vector/stats", name="向量库统计")
    test_endpoint("POST", "/api/vector/index", name="手动索引")
    test_endpoint("POST", "/api/vector/optimize", name="优化向量库")
    test_endpoint("DELETE", "/api/vector/clear", name="清空向量库")
    test_endpoint("GET", "/api/vector/sample", name="随机抽样")
    print()
    
    # 打印测试报告
    print("=" * 70)
    print("📊 测试报告")
    print("=" * 70)
    print(f"总测试数: {test_results['total']}")
    print(f"✅ 通过: {test_results['passed']}")
    print(f"❌ 失败: {test_results['failed']}")
    print(f"通过率: {(test_results['passed']/test_results['total']*100):.1f}%")
    print()
    
    # 性能统计
    if test_results["performance"]:
        times = [p["time_ms"] for p in test_results["performance"]]
        print("⏱️  性能统计:")
        print(f"  最快: {min(times):.0f}ms")
        print(f"  最慢: {max(times):.0f}ms")
        print(f"  平均: {sum(times)/len(times):.0f}ms")
        print()
    
    # 错误详情
    if test_results["errors"]:
        print("❌ 错误详情:")
        for error in test_results["errors"]:
            print(f"  {error}")
        print()
    
    # 保存报告
    report = {
        "timestamp": datetime.now().isoformat(),
        "base_url": BASE_URL,
        "total": test_results["total"],
        "passed": test_results["passed"],
        "failed": test_results["failed"],
        "pass_rate": f"{(test_results['passed']/test_results['total']*100):.1f}%",
        "avg_response_time_ms": f"{sum(p['time_ms'] for p in test_results['performance'])/len(test_results['performance']):.0f}" if test_results["performance"] else "N/A",
        "errors": test_results["errors"]
    }
    
    report_file = "api_test_report.json"
    with open(report_file, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)
    
    print(f"📄 测试报告已保存到: {report_file}")
    print("=" * 70)
    
    # 返回是否全部通过
    return test_results["failed"] == 0

if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="CFA GUI API自动化测试")
    parser.add_argument("--verbose", action="store_true", help="详细输出")
    
    args = parser.parse_args()
    
    success = run_tests(verbose=args.verbose)
    
    # 退出码
    exit(0 if success else 1)
