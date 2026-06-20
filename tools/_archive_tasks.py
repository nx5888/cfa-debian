#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
TASK.md 自动归档脚本
将已完成任务移到 TASK_HISTORY.md
"""

import re
import os
import sys
from datetime import datetime

sys.stdout.reconfigure(encoding='utf-8')

TASK_FILE = "D:/workspace/_memory_/memory/TASK.md"
HISTORY_FILE = "D:/workspace/_memory_/memory/TASK_HISTORY.md"

def split_tasks():
    """分离待办和已完成任务"""
    with open(TASK_FILE, 'r', encoding='utf-8') as f:
        content = f.read()
    
    # 找到"已完成"分节标记
    # 常见标记：## ✅ 已完成、## 已完成、## [已完成]
    pattern = r'(##\s*[✅\[\]]*\s*已完成[^\n]*\n)(.*?)(?=\n##\s*[^✅\[\]]|$)'
    
    # 使用更通用的分割方式
    sections = re.split(r'\n(?=## )', content)
    
    pending_sections = []
    completed_sections = []
    
    for section in sections:
        if not section.strip():
            continue
        
        # 检查是否为已完成章节
        if re.match(r'##\s*[✅\[\]]*\s*已完成', section):
            completed_sections.append(section)
        else:
            pending_sections.append(section)
    
    return pending_sections, completed_sections

def archive_completed():
    """归档已完成任务"""
    print("=== TASK.md 自动归档 ===")
    print(f"源文件: {TASK_FILE}")
    print(f"历史文件: {HISTORY_FILE}")
    print()
    
    # 记录运行时间到元监控
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from _meta_monitor import record_run
        record_run("archive_tasks")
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
    pending, completed = split_tasks()
    
    print(f"待办章节: {len(pending)} 个")
    print(f"已完成章节: {len(completed)} 个")
    print()
    
    if not completed:
        print("✅ 没有已完成任务需要归档")
        return
    
    # 生成历史文件内容
    history_header = f"""# TASK_HISTORY.md — 已完成任务归档

> 自动归档时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
> 来源: TASK.md

---

"""
    history_content = history_header + '\n'.join(completed)
    
    # 写入历史文件
    with open(HISTORY_FILE, 'w', encoding='utf-8') as f:
        f.write(history_content)
    
    history_lines = history_content.count('\n')
    print(f"✅ 历史文件已生成: {HISTORY_FILE}")
    print(f"   行数: {history_lines}")
    
    # 生成新的 TASK.md（只保留待办）
    new_content = '\n'.join(pending)
    
    # 如果没有待办内容，保留文件头
    if not new_content.strip():
        new_content = """# TASK.md — 任务状态追踪

## ⏳ 待办（当前）

暂无待办任务。

"""
    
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
    print("归档完成！")

if __name__ == "__main__":
    archive_completed()
