#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
修复CFA产品介绍 - 用Python正确合并所有部分
"""
import os
import glob

base_dir = r"D:\workspace\_memory_\knowledge_base\documents"

# 查找所有相关备份文件
print("🔍 查找可用文件...")

# 检查是否有git历史或备份
files_to_check = [
    "CFA完整产品介绍_20260603_1800.md",
    "CFA产品完整介绍_最终版.md", 
    "CFA盘古与安全防御体系_20260603_1830.md",
    "CFA_RTS量化与AI_Tools独门绝技_20260603_1845.md"
]

for f in files_to_check:
    path = os.path.join(base_dir, f)
    if os.path.exists(path):
        size = os.path.getsize(path)
        # 检查前100字符是否乱码
        with open(path, 'r', encoding='utf-8') as fp:
            preview = fp.read(100)
        
        # 简单判断：如果包含太多替换字符，说明损坏
        if '\ufffd' in preview or '锛' in preview:
            print(f"  ❌ {f} ({size/1024:.1f}KB) - 编码损坏")
        else:
            print(f"  ✅ {f} ({size/1024:.1f}KB) - 可用")
    else:
        print(f"  ⚠️  {f} - 不存在")

print("\n💡 建议：从补充文档的原始内容重新生成")
