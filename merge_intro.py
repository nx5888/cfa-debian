#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""合并CFA产品介绍所有部分到最终版"""
import os

base_dir = r"D:\workspace\_memory_\knowledge_base\documents"

# 读取三个文件
files = [
    "CFA完整产品介绍_20260603_1800.md",
    "CFA盘古与安全防御体系_20260603_1830.md", 
    "CFA_RTS量化与AI_Tools独门绝技_20260603_1845.md"
]

output_content = []

for filename in files:
    filepath = os.path.join(base_dir, filename)
    if not os.path.exists(filepath):
        print(f"⚠️  文件不存在: {filename}")
        continue
    
    with open(filepath, 'r', encoding='utf-8') as f:
        content = f.read()
        output_content.append(f"\n\n# === {filename} ===\n\n")
        output_content.append(content)
        print(f"✅ 已读取: {filename} ({len(content)} 字符)")

# 写入最终版
output_path = os.path.join(base_dir, "CFA产品完整介绍_最终版.md")
with open(output_path, 'w', encoding='utf-8') as f:
    f.write(''.join(output_content))

file_size = os.path.getsize(output_path)
with open(output_path, 'r', encoding='utf-8') as f:
    lines = f.readlines()

print(f"\n✅ 最终版已生成:")
print(f"   文件: {output_path}")
print(f"   大小: {file_size / 1024:.1f} KB")
print(f"   行数: {len(lines)}")
