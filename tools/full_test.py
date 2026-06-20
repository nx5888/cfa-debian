#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""CFA GUI完整测试脚本"""
import requests
import sys

BASE = 'http://127.0.0.1:8899'

def test(name, url):
    try:
        r = requests.get(url, timeout=5)
        status = '✅' if r.status_code == 200 else '❌'
        print(f"{status} {name}: {r.status_code} ({len(r.content)}字节)")
        return r.status_code == 200
    except Exception as e:
        print(f"❌ {name}: {str(e)}")
        return False

print("=" * 60)
print("CFA GUI 完整测试")
print("=" * 60)

results = []

# 1. 前端页面
print("\n📄 前端页面:")
results.append(test("主页", f"{BASE}/"))
results.append(test("memory.html", f"{BASE}/memory.html"))
results.append(test("config.html", f"{BASE}/config.html"))
results.append(test("tab-vector", f"{BASE}/tab-vector.html"))
results.append(test("tab-fcg", f"{BASE}/tab-fcg.html"))
results.append(test("tab-license", f"{BASE}/tab-license.html"))
results.append(test("tab-advanced", f"{BASE}/tab-advanced.html"))
results.append(test("tab-skills", f"{BASE}/tab-skills.html"))
results.append(test("tab-qwen", f"{BASE}/tab-qwen.html"))
results.append(test("tab-architecture", f"{BASE}/tab-architecture.html"))
results.append(test("tab-search", f"{BASE}/tab-search.html"))
results.append(test("tab-behavior", f"{BASE}/tab-behavior.html"))

# 2. API端点
print("\n🔌 API端点:")
results.append(test("健康检查", f"{BASE}/api/health"))
results.append(test("记忆状态", f"{BASE}/api/status/memory"))
results.append(test("向量状态", f"{BASE}/api/status/vector"))
results.append(test("缓存状态", f"{BASE}/api/status/cache"))
results.append(test("许可证状态", f"{BASE}/api/status/license"))
results.append(test("FCG状态", f"{BASE}/api/status/fcg"))
results.append(test("记忆列表", f"{BASE}/api/memory/list"))
results.append(test("配置基础", f"{BASE}/api/config/basic"))
results.append(test("配置模板", f"{BASE}/api/config/templates"))

# 3. 总结
success = sum(results)
total = len(results)
print(f"\n{'=' * 60}")
print(f"测试完成: {success}/{total} 通过")
print(f"{'=' * 60}")

if success == total:
    print("\n🎉 所有测试通过!")
    sys.exit(0)
else:
    print(f"\n⚠️  {total - success} 个测试失败")
    sys.exit(1)
