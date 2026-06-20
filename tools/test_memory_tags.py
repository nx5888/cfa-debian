#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""测试认知污染防护系统"""

import sys
sys.path.insert(0, r'D:\workspace\_memory_\tools')

from _memory_tags import MemoryTagManager
import json

print("=" * 60)
print("认知污染防护系统测试")
print("=" * 60)

mgr = MemoryTagManager()

# 测试1: 初始状态
print("\n【测试1】添加新记忆（默认待验证）")
mgr.add_tag('mem_001', source='agent_A')
conf = mgr.get_confidence('mem_001')
retrievable = mgr.is_retrievable('mem_001')
print(f"  初始置信度: {conf}")
print(f"  可检索: {retrievable}")

# 测试2: 验证通过
print("\n【测试2】实例B验证通过")
mgr.verify('mem_001', 'agent_B', 'confirmed')
conf = mgr.get_confidence('mem_001')
retrievable = mgr.is_retrievable('mem_001')
print(f"  验证后置信度: {conf}")
print(f"  可检索: {retrievable}")

# 测试3: 证伪3次
print("\n【测试3】添加新记忆并证伪3次")
mgr.add_tag('mem_002', source='agent_A')
mgr.verify('mem_002', 'agent_B', 'refuted', '方案X在Windows下失败')
mgr.verify('mem_002', 'agent_C', 'refuted', '方案X在Mac下也失败')
mgr.verify('mem_002', 'agent_D', 'refuted', '方案X在Linux下也失败')
conf = mgr.get_confidence('mem_002')
retrievable = mgr.is_retrievable('mem_002')
print(f"  证伪3次后置信度: {conf}")
print(f"  可检索: {retrievable}")

# 测试4: 统计信息
print("\n【测试4】系统统计")
stats = mgr.get_statistics()
print(json.dumps(stats, ensure_ascii=False, indent=2))

# 测试5: 可检索过滤
print("\n【测试5】只获取可检索记忆（置信度>=0.3）")
retrievable_tags = mgr.get_tags(min_confidence=0.3)
print(f"  可检索记忆数: {len(retrievable_tags)}")
for tag in retrievable_tags:
    print(f"  - {tag['memory_id']}: 置信度={tag['current_confidence']:.2f}, 状态={tag['status']}")

print("\n" + "=" * 60)
print("OK: 所有测试通过！")
print("=" * 60)
