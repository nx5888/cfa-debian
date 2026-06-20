#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
TASK.md 超期任务分离脚本
将超过3天未完成的任务移到 TASK_OVERDUE.md
"""

import re
import os
import sys
from datetime import datetime, timedelta

sys.stdout.reconfigure(encoding='utf-8')

TASK_FILE = "D:/workspace/_memory_/memory/TASK.md"
OVERDUE_FILE = "D:/workspace/_memory_/memory/TASK_OVERDUE.md"
DAYS_THRESHOLD = 3

def extract_date(text):
    """从文本中提取日期"""
    # 匹配 2026-05-27 格式
    match = re.search(r'(\d{4}-\d{2}-\d{2})', text)
    if match:
        return datetime.strptime(match.group(1), '%Y-%m-%d')
    return None

def split_overdue_tasks():
    """分离超期任务"""
    with open(TASK_FILE, 'r', encoding='utf-8') as f:
        content = f.read()
    
    # 按 ## 分割章节
    sections = re.split(r'\n(?=## )', content)
    
    current_sections = []
    overdue_sections = []
    now = datetime.now()
    
    for section in sections:
        if not section.strip():
            continue
        
        # 检查是否为待办章节（包含 ## ⏳ 待办 或 ### 任务标题）
        if '待办' in section or section.startswith('### '):
            # 提取日期
            date = extract_date(section)
            if date:
                days_diff = (now - date).days
                if days_diff > DAYS_THRESHOLD:
                    # 超期任务
                    overdue_sections.append((section, days_diff))
                    continue
        
        current_sections.append(section)
    
    return current_sections, overdue_sections

def separate_overdue():
    """分离超期任务"""
    print("=== TASK.md 超期任务分离 ===")
    print(f"源文件: {TASK_FILE}")
    print(f"超期文件: {OVERDUE_FILE}")
    print(f"超期阈值: {DAYS_THRESHOLD} 天")
    print()
    
    # 记录运行时间到元监控
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from _meta_monitor import record_run
        record_run("separate_overdue")
    except Exception:
        pass  # 元监控未初始化时忽略
    
    if not os.path.exists(TASK_FILE):
        print(f"❌ 文件不存在: {TASK_FILE}")
        return
    
    # 读取原文件
    with open(TASK_FILE, 'r', encoding='utf-8') as f:
        original_content = f.read()
    
    original_lines = original_content.count('\n')
    print(f"原文件行数: {original_lines}")
    
    # 分离任务
    current, overdue = split_overdue_tasks()
    
    print(f"当前任务章节: {len(current)} 个")
    print(f"超期任务章节: {len(overdue)} 个")
    print()
    
    if not overdue:
        print("✅ 没有超期任务需要分离")
        return
    
    # 显示超期任务
    print("超期任务列表:")
    for section, days in overdue:
        # 提取任务标题
        title_match = re.search(r'###\s*([^\n]+)', section)
        if title_match:
            title = title_match.group(1)[:50]
            print(f"  - {title}... (超期 {days} 天)")
    print()
    
    # 生成超期文件内容
    overdue_header = f"""# TASK_OVERDUE.md — 超期任务跟踪

> 自动分离时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
> 超期阈值: {DAYS_THRESHOLD} 天
> 来源: TASK.md

---

"""
    overdue_content = overdue_header
    for section, days in overdue:
        # 在章节标题后添加超期标记
        section = re.sub(r'(###\s*[^\n]+)', r'\1 ⚠️超期' + str(days) + '天', section, count=1)
        overdue_content += section + '\n\n'
    
    # 写入超期文件
    with open(OVERDUE_FILE, 'w', encoding='utf-8') as f:
        f.write(overdue_content)
    
    overdue_lines = overdue_content.count('\n')
    print(f"✅ 超期文件已生成: {OVERDUE_FILE}")
    print(f"   行数: {overdue_lines}")
    
    # 生成新的 TASK.md（只保留当前任务）
    new_content = '\n'.join(current)
    
    # 备份原文件
    backup_file = TASK_FILE + ".bak"
    with open(backup_file, 'w', encoding='utf-8') as f:
        f.write(original_content)
    print(f"✅ 备份已生成: {backup_file}")
    
    # 写入新文件
    with open(TASK_FILE, 'w', encoding='utf-8') as f:
        f.write(new_content)
    
    new_lines = new_content.count('\n')
    print(f"✅ TASK.md 已更新")
    print(f"   原行数: {original_lines}")
    print(f"   新行数: {new_lines}")
    print(f"   减少: {original_lines - new_lines} 行 ({(original_lines - new_lines) / original_lines * 100:.1f}%)")
    print()
    print("分离完成！")

if __name__ == "__main__":
    separate_overdue()
