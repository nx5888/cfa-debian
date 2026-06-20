#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
test_invalid_sources.py - 测试无效源检测和清除功能
"""
import urllib.request
import json

BASE_URL = "http://localhost:8899"

print("=" * 60)
print("测试无效源检测和清除功能")
print("=" * 60)

# 1. 检测无效源
print("\n📍 步骤1: 检测无效源...")
r = urllib.request.urlopen(f"{BASE_URL}/api/vector/sources/invalid")
data = json.loads(r.read())
print(f"无效源数量: {data['count']}")

if data['count'] > 0:
    print("\n前5个无效源:")
    for i, src in enumerate(data['invalid_sources'][:5]):
        print(f"  {i+1}. ID: {src['id']}")
        print(f"     路径: {src['path']}")
        print()
else:
    print("\n✅ 没有无效源")

# 2. 清除无效源
if data['count'] > 0:
    print(f"\n📍 步骤2: 清除 {data['count']} 个无效源...")
    req = urllib.request.Request(
        f"{BASE_URL}/api/vector/sources/clean-invalid",
        method='POST',
        headers={'Content-Type': 'application/json'},
        data=b'{}'
    )
    r = urllib.request.urlopen(req)
    result = json.loads(r.read())
    print(f"清除结果: {result['message']}")
    print(f"  - 清除数量: {result.get('cleaned_count', 0)}")
    print(f"  - 修复数量: {result.get('fixed_count', 0)}")
    
    # 3. 再次检测
    print("\n📍 步骤3: 再次检测无效源...")
    r = urllib.request.urlopen(f"{BASE_URL}/api/vector/sources/invalid")
    data = json.loads(r.read())
    print(f"剩余无效源数量: {data['count']}")
    
    if data['count'] == 0:
        print("✅ 所有无效源已清除！")
    else:
        print(f"⚠️ 还有 {data['count']} 个无效源")

print("\n" + "=" * 60)
print("测试完成")
print("=" * 60)
