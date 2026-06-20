#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
TASK.md 智能任务清理（每日运行）

功能：
1. 检测过期任务（>7天）
2. 智能判断任务类型
3. 自动移到历史任务文件

处理规则：
- 已完成任务（全部 [x]）→ 自动移到 HISTORY
- 验证类超期任务 → 标记为"待确认"
- 长期无进展任务 → 移到 OVERDUE
"""

import re
import os
import sys
import shutil
from datetime import datetime, timedelta

sys.stdout.reconfigure(encoding='utf-8')

# 文件路径
TASK_FILE = "D:/workspace/_memory_/memory/TASK.md"
HISTORY_FILE = "D:/workspace/_memory_/memory/TASK_HISTORY.md"
OVERDUE_FILE = "D:/workspace/_memory_/memory/TASK_OVERDUE.md"
LOG_FILE = "D:/workspace/_memory_/memory/_cache/task_cleanup_log.md"

# 检测规则
RULES = {
    "age_threshold": 7,  # 天
    "verify_keywords": ["验证", "检查", "确认", "核实", "test", "verify", "check"],
    "auto_archive": True,  # 自动归档已完成任务
    "auto_overdue": True,  # 自动分离超期任务
    "auto_archive_verify": True,  # 自动归档验证类超期任务（无需确认）
}

def extract_date(text):
    """从文本中提取日期"""
    match = re.search(r'(\d{4}-\d{2}-\d{2})', text)
    if match:
        return datetime.strptime(match.group(1), '%Y-%m-%d')
    return None

def is_verify_task(text):
    """判断是否为验证类任务"""
    text_lower = text.lower()
    return any(kw in text_lower for kw in RULES["verify_keywords"])

def is_completed(section):
    """检查任务是否全部完成"""
    checkboxes = re.findall(r'\[([ x])\]', section)
    if not checkboxes:
        return False
    return all(c == 'x' for c in checkboxes)

def analyze_task(section):
    """分析任务状态，返回处理建议"""
    result = {
        "section": section,
        "title": "",
        "date": None,
        "age_days": 0,
        "is_verify": False,
        "is_completed": False,
        "action": "keep",  # keep / archive / overdue / confirm
        "reason": ""
    }
    
    # 提取标题
    title_match = re.search(r'###\s*([^\n]+)', section)
    if title_match:
        result["title"] = title_match.group(1)[:60]
    
    # 提取日期
    result["date"] = extract_date(section)
    if result["date"]:
        result["age_days"] = (datetime.now() - result["date"]).days
    
    # 检查类型
    result["is_verify"] = is_verify_task(section)
    result["is_completed"] = is_completed(section)
    
    # 智能判断处理动作
    if result["age_days"] <= RULES["age_threshold"]:
        result["action"] = "keep"
        result["reason"] = "未超期"
    elif result["is_completed"]:
        result["action"] = "archive"
        result["reason"] = "已完成"
    elif result["age_days"] > 30:
        result["action"] = "overdue"
        result["reason"] = "超期30天+"
    elif result["is_verify"] and RULES["auto_archive_verify"]:
        result["action"] = "archive"  # 自动归档验证类超期任务
        result["reason"] = "验证类超期自动归档"
    elif result["is_verify"]:
        result["action"] = "confirm"
        result["reason"] = "验证类超期"
    else:
        result["action"] = "keep"
        result["reason"] = "进行中"
    
    return result

def append_to_file(filepath, content):
    """追加内容到文件"""
    if not os.path.exists(filepath):
        # 创建新文件
        header = f"""# {os.path.basename(filepath)} — 自动归档

> 创建时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}

---

"""
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write(header)
    
    with open(filepath, 'a', encoding='utf-8') as f:
        f.write('\n' + content + '\n')

def smart_cleanup():
    """智能清理任务"""
    print("=" * 60)
    print("  TASK.md 智能任务清理（每日运行）")
    print("=" * 60)
    print(f"源文件: {TASK_FILE}")
    print(f"规则: 超期{RULES['age_threshold']}天 + 智能判断")
    print()
    
    # 记录运行时间到元监控
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from _meta_monitor import record_run
        record_run("detect_stale_tasks")
    except Exception:
        pass  # 元监控未初始化时忽略
    
    if not os.path.exists(TASK_FILE):
        print(f"❌ 文件不存在: {TASK_FILE}")
        return
    
    # 读取原文件
    with open(TASK_FILE, 'r', encoding='utf-8') as f:
        content = f.read()
    
    original_lines = content.count('\n')
    print(f"原文件: {original_lines} 行")
    print()
    
    # 按 ### 分割任务
    sections = re.split(r'\n(?=### )', content)
    
    # 分析每个任务
    results = {"keep": [], "archive": [], "overdue": [], "confirm": []}
    
    for section in sections:
        if not section.strip() or not section.startswith('###'):
            results["keep"].append(section)  # 非任务内容直接保留
            continue
        
        analysis = analyze_task(section)
        analysis["section"] = section  # 保存原始内容
        results[analysis["action"]].append(analysis)
    
    # 统计
    print("检测结果:")
    print(f"  保留: {len(results['keep'])} 个")
    print(f"  归档: {len(results['archive'])} 个（已完成）")
    print(f"  超期: {len(results['overdue'])} 个（30天+）")
    print(f"  待确认: {len(results['confirm'])} 个（验证类超期）")
    print()
    
    # 执行自动处理
    actions_log = []
    
    # 1. 归档已完成任务
    if results["archive"] and RULES["auto_archive"]:
        print("📦 归档已完成任务...")
        for task in results["archive"]:
            append_to_file(HISTORY_FILE, task["section"])
            actions_log.append(f"✅ 归档: {task['title']} ({task['age_days']}天)")
            print(f"   ✅ {task['title']}")
        print()
    
    # 2. 移到超期文件
    if results["overdue"] and RULES["auto_overdue"]:
        print("⚠️ 分离超期任务...")
        for task in results["overdue"]:
            # 添加超期标记
            marked_section = re.sub(
                r'(###\s*[^\n]+)',
                r'\1 ⚠️超期' + str(task['age_days']) + '天',
                task["section"],
                count=1
            )
            append_to_file(OVERDUE_FILE, marked_section)
            actions_log.append(f"⚠️ 超期: {task['title']} ({task['age_days']}天)")
            print(f"   ⚠️ {task['title']}")
        print()
    
    # 3. 生成待确认列表
    if results["confirm"]:
        print("❓ 待确认任务（验证类超期）:")
        for task in results["confirm"]:
            actions_log.append(f"❓ 待确认: {task['title']} ({task['age_days']}天)")
            print(f"   ❓ {task['title']} ({task['age_days']}天)")
        print()
    
    # 生成新的 TASK.md
    new_sections = []
    for item in results["keep"]:
        if isinstance(item, dict):
            new_sections.append(item["section"])
        else:
            new_sections.append(item)
    new_content = '\n'.join(new_sections)
    
    # 备份原文件
    backup_file = TASK_FILE + ".bak"
    shutil.copy2(TASK_FILE, backup_file)
    
    # 写入新文件
    with open(TASK_FILE, 'w', encoding='utf-8') as f:
        f.write(new_content)
    
    new_lines = new_content.count('\n')
    
    # 生成日志
    log_content = f"""# 任务清理日志

> 运行时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
> 原文件: {original_lines} 行
> 新文件: {new_lines} 行
> 减少: {original_lines - new_lines} 行

## 执行动作

"""
    if actions_log:
        for action in actions_log:
            log_content += f"- {action}\n"
    else:
        log_content += "- 无需处理\n"
    
    log_content += f"""
---

## 文件状态

| 文件 | 行数 | 说明 |
|------|------|------|
| TASK.md | {new_lines} | 当前待办 |
| TASK_HISTORY.md | - | 已完成归档 |
| TASK_OVERDUE.md | - | 超期任务 |

"""
    
    os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)
    with open(LOG_FILE, 'w', encoding='utf-8') as f:
        f.write(log_content)
    
    print("=" * 60)
    print("清理完成!")
    print(f"  TASK.md: {original_lines} → {new_lines} 行")
    print(f"  日志: {LOG_FILE}")
    print("=" * 60)

if __name__ == "__main__":
    smart_cleanup()
