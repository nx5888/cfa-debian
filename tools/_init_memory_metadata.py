#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
为现有记忆文件添加基础元数据

用途：
  - 初始化 forget_level、created_at 等字段
  - 根据文件修改时间设置合理的分数
  
作者: 思源
创建: 2026-05-20
"""

import os
from datetime import datetime
from pathlib import Path

MEMORY_DIR = Path(__file__).parent.parent
MEMORY_SUBDIR = MEMORY_DIR / 'memory'


def add_metadata_to_existing():
    """为现有记忆文件添加元数据"""
    print("🔧 为现有记忆文件添加元数据...\n")
    
    count = 0
    
    for md_file in MEMORY_SUBDIR.glob('*.md'):
        if not md_file.name.startswith('202'):
            continue
        
        try:
            content = md_file.read_text(encoding='utf-8')
            
            # 检查是否已有 front matter
            if content.startswith('---'):
                print(f"  ⏭️ 跳过（已有元数据）: {md_file.name}")
                continue
            
            # 获取文件修改时间
            mtime = datetime.fromtimestamp(md_file.stat().st_mtime)
            days_ago = (datetime.now() - mtime).days
            
            # 根据时间设置初始等级
            if days_ago <= 7:
                forget_level = 0
                importance = 'high'
            elif days_ago <= 30:
                forget_level = 0
                importance = 'medium'
            elif days_ago <= 90:
                forget_level = 1
                importance = 'medium'
            else:
                forget_level = 2
                importance = 'low'
            
            # 构建 front matter
            yaml_block = f"""---
created_at: {mtime.isoformat()}
last_accessed: {mtime.isoformat()}
access_count: {max(1, 10 - days_ago // 7)}
importance: {importance}
tags: daily-log, auto-generated
forget_level: {forget_level}
protected: false
---
"""
            
            # 写入文件头部
            new_content = yaml_block + content
            md_file.write_text(new_content, encoding='utf-8')
            
            count += 1
            print(f"  ✅ {md_file.name}: L{forget_level}, importance={importance}, days_ago={days_ago}")
            
        except Exception as e:
            print(f"  ❌ 失败 {md_file.name}: {e}")
    
    print(f"\n✅ 完成！已处理 {count} 个文件")


if __name__ == '__main__':
    add_metadata_to_existing()
