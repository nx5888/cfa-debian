#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
恢复被误删的HTML文件
从transcript JSONL中提取所有create_file的HTML内容
"""

import json
import re
from pathlib import Path

TRANSCRIPT = r'C:\Users\Administrator\.qoder\cache\projects\workspace-d8c8ca1c\conversation-history\00b58501\00b58501.jsonl'
OUTPUT_DIR = Path(r'd:\workspace\_memory_\tools\dist\gui')

def extract_html_files():
    """从transcript中提取HTML文件"""
    
    html_files = {}
    current_file = None
    current_content = []
    in_content = False
    
    with open(TRANSCRIPT, 'r', encoding='utf-8') as f:
        for line_num, line in enumerate(f, 1):
            try:
                msg = json.loads(line)
                
                # 查找assistant的tool_calls
                if msg.get('role') == 'assistant':
                    message = msg.get('message', {})
                    content = message.get('content', [])
                    
                    for item in content:
                        if isinstance(item, dict):
                            # 查找create_file工具调用
                            if item.get('type') == 'tool_use':
                                tool_input = item.get('input', {})
                                if tool_input.get('file_path', '').endswith('.html'):
                                    current_file = tool_input['file_path']
                                    current_content = [tool_input.get('file_content', '')]
                                    in_content = True
                                    print(f"找到文件: {current_file}")
                            
                            # 查找tool_result(文件创建结果)
                            elif item.get('type') == 'tool_result':
                                if in_content and current_file:
                                    # 保存文件
                                    filename = Path(current_file).name
                                    output_path = OUTPUT_DIR / filename
                                    
                                    full_content = ''.join(current_content)
                                    output_path.write_text(full_content, encoding='utf-8')
                                    
                                    print(f"✅ 已保存: {filename} ({len(full_content)} 字符)")
                                    
                                    html_files[filename] = full_content
                                    current_file = None
                                    current_content = []
                                    in_content = False
                                    
            except json.JSONDecodeError:
                continue
            except Exception as e:
                continue
    
    return html_files

if __name__ == '__main__':
    print("=" * 60)
    print("从transcript恢复HTML文件")
    print("=" * 60)
    
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    
    files = extract_html_files()
    
    print("\n" + "=" * 60)
    print(f"恢复完成! 共恢复 {len(files)} 个文件")
    print("=" * 60)
    
    for filename, content in files.items():
        print(f"  ✅ {filename}: {len(content)} 字符")
