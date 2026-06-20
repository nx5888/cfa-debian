#!/usr/bin/env python3
# encoding: utf-8
"""
测试配置保存/加载流程
=====================

验证所有配置API的保存和加载功能
"""

import requests
import json
import time
from pathlib import Path

BASE_URL = "http://127.0.0.1:8899"

def test_config_save_load(section_name, api_endpoint, test_data):
    """测试配置保存和加载"""
    print(f"\n{'='*60}")
    print(f"测试: {section_name}")
    print(f"{'='*60}")
    
    # 1. 保存配置
    print(f"\n1. 保存配置到 {api_endpoint}")
    response = requests.post(f"{BASE_URL}{api_endpoint}", json=test_data)
    
    if response.status_code == 200:
        result = response.json()
        if result.get('success'):
            print(f"   ✅ 保存成功: {result.get('message')}")
        else:
            print(f"   ❌ 保存失败: {result.get('message')}")
            return False
    else:
        print(f"   ❌ HTTP错误: {response.status_code}")
        return False
    
    # 2. 加载配置
    print(f"\n2. 从 {api_endpoint} 加载配置")
    response = requests.get(f"{BASE_URL}{api_endpoint}")
    
    if response.status_code == 200:
        loaded_config = response.json()
        print(f"   ✅ 加载成功")
        
        # 3. 验证配置
        print(f"\n3. 验证配置完整性")
        all_match = True
        for key, expected_value in test_data.items():
            actual_value = loaded_config.get(key)
            if actual_value == expected_value:
                print(f"   ✅ {key}: {actual_value}")
            else:
                print(f"   ❌ {key}: 期望={expected_value}, 实际={actual_value}")
                all_match = False
        
        return all_match
    else:
        print(f"   ❌ HTTP错误: {response.status_code}")
        return False


def main():
    print("="*60)
    print("CFA GUI 配置保存/加载测试")
    print("="*60)
    
    # 测试用例
    test_cases = [
        {
            "name": "向量化配置",
            "endpoint": "/api/config/vector",
            "data": {
                "vectorModel": "test-model-v1",
                "batchSize": 128,
                "vectorThreads": 8,
                "autoIndex": False
            }
        },
        {
            "name": "FCG配置",
            "endpoint": "/api/config/fcg",
            "data": {
                "l1_threshold": 0.8,
                "l2_threshold": 0.6,
                "l3_threshold": 0.4,
                "interval_minutes": 15,
                "auto_forget": False
            }
        },
        {
            "name": "高级配置",
            "endpoint": "/api/config/advanced",
            "data": {
                "port": 9000,
                "debug_mode": True,
                "auto_cleanup": False
            }
        },
        {
            "name": "认知架构配置",
            "endpoint": "/api/config/architecture",
            "data": {
                "retrieval_level": "L2",
                "ripple_count": 3,
                "keyword_count": 20,
                "auto_associate": False
            }
        },
        {
            "name": "千问配置",
            "endpoint": "/api/config/qwen",
            "data": {
                "model": "qwen-max",
                "rpm": 100,
                "api_key": "test-key-12345"
            }
        },
        {
            "name": "检索配置",
            "endpoint": "/api/config/search",
            "data": {
                "topK": 15,
                "similarityThreshold": 0.75,
                "hybridSearch": True
            }
        },
        {
            "name": "AI行为配置",
            "endpoint": "/api/config/ai-behavior",
            "data": {
                "autoProgress": False,
                "initiative": "high"
            }
        },
        {
            "name": "AI Tools配置",
            "endpoint": "/api/config/ai-tools",
            "data": {
                "enabled_tools": ["web_search", "code_executor"],
                "max_concurrent": 5
            }
        },
        {
            "name": "技能管理配置",
            "endpoint": "/api/config/skills",
            "data": {
                "skills": [
                    {"id": "test_skill", "name": "测试技能", "enabled": True}
                ]
            }
        }
    ]
    
    # 执行测试
    results = []
    for test_case in test_cases:
        success = test_config_save_load(
            test_case["name"],
            test_case["endpoint"],
            test_case["data"]
        )
        results.append({
            "name": test_case["name"],
            "success": success
        })
        
        time.sleep(0.5)  # 避免请求过快
    
    # 汇总结果
    print(f"\n{'='*60}")
    print("测试结果汇总")
    print(f"{'='*60}")
    
    passed = sum(1 for r in results if r['success'])
    total = len(results)
    
    for result in results:
        status = "✅ 通过" if result['success'] else "❌ 失败"
        print(f"{status} - {result['name']}")
    
    print(f"\n总计: {passed}/{total} 通过 ({passed/total*100:.1f}%)")
    
    if passed == total:
        print("\n🎉 所有测试通过！配置保存/加载功能正常")
        return 0
    else:
        print(f"\n⚠️  {total - passed} 个测试失败，请检查日志")
        return 1


if __name__ == "__main__":
    try:
        exit_code = main()
        exit(exit_code)
    except requests.exceptions.ConnectionError:
        print("\n❌ 无法连接到GUI服务器，请先启动: python _gui_server.py")
        exit(1)
    except Exception as e:
        print(f"\n❌ 测试失败: {e}")
        import traceback
        traceback.print_exc()
        exit(1)
