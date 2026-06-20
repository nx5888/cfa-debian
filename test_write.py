#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import os
try:
    base_dir = r"D:\workspace\_memory_\knowledge_base\documents"
    output_file = os.path.join(base_dir, "CFA产品完整介绍_20260603_最终版.md")
    
    content = "# CFA（Cognitive Fabric Agent）完整产品介绍\n\n测试成功！\n"
    
    with open(output_file, 'w', encoding='utf-8') as f:
        f.write(content)
    
    print(f"✅ 文件已生成: {output_file}")
    print(f"   大小: {os.path.getsize(output_file)} bytes")
except Exception as e:
    print(f"❌ 错误: {e}")
