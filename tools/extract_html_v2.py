#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从transcript提取HTML文件 - 智能版本"""
import json
import re
from pathlib import Path

TRANSCRIPT = r'C:\Users\Administrator\.qoder\cache\projects\workspace-d8c8ca1c\conversation-history\00b58501\00b58501.jsonl'
OUTPUT_DIR = Path(r'd:\workspace\_memory_\tools\dist\gui')

# 要恢复的文件列表
TARGET_FILES = [
    'memory.html',
    'config.html', 
    'tab-vector.html',
    'tab-fcg.html',
    'tab-license.html',
    'tab-advanced.html',
    'tab-skills.html',
    'tab-qwen.html',
    'tab-architecture.html',
    'tab-search.html',
    'tab-behavior.html'
]

def extract_files():
    with open(TRANSCRIPT, 'r', encoding='utf-8') as f:
        lines = f.readlines()
    
    print(f"Transcript共 {len(lines)} 行")
    
    # 搜索每个目标文件
    for target in TARGET_FILES:
        print(f"\n搜索: {target}")
        
        # 找到包含该文件名的行
        for i, line in enumerate(lines):
            if target in line and ('create_file' in line or 'file_content' in line):
                print(f"  找到行 {i}")
                
                # 解析JSON
                try:
                    msg = json.loads(line)
                    content_items = msg.get('message', {}).get('content', [])
                    
                    # 查找tool_use
                    for item in content_items:
                        if isinstance(item, dict) and item.get('type') == 'tool_use':
                            tool_input = item.get('input', {})
                            file_path = tool_input.get('file_path', '')
                            
                            if target in file_path:
                                file_content = tool_input.get('file_content', '')
                                output_path = OUTPUT_DIR / target
                                
                                output_path.write_text(file_content, encoding='utf-8')
                                print(f"  ✅ 已保存: {target} ({len(file_content)} 字符)")
                                break
                except:
                    continue

if __name__ == '__main__':
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    extract_files()
