#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""验证CFA产品介绍最终版"""
import os

file_path = r"D:\workspace\_memory_\knowledge_base\documents\CFA产品完整介绍_最终版.md"

with open(file_path, 'r', encoding='utf-8') as f:
    lines = f.readlines()
    
print(f"✅ 总行数: {len(lines)}")
print(f"✅ 文件大小: {os.path.getsize(file_path) / 1024:.1f} KB")

# 检查关键章节
content = ''.join(lines)
sections = [
    "RTS 股票量化系统",
    "AI Tools 独门绝技",
    "数字盘古身份与守护进程",
    "五层安全防御体系",
    "蜜罐系统",
    "红蓝对抗",
    "CFA（Cognitive Fabric Agent）完整产品介绍"
]

print("\n📋 关键章节检查:")
for section in sections:
    if section in content:
        print(f"  ✅ {section}")
    else:
        print(f"  ❌ {section} (缺失)")

# 检查是否有重复内容
print(f"\n🔍 检查重复标题...")
if "CFA完整产品介绍" in content and "CFA产品完整介绍" in content:
    print("  ⚠️  可能存在重复标题")
else:
    print("  ✅ 无明显重复")
