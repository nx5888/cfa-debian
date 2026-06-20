#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
TASK.md 多位置同步脚本

功能：
  - 检测 TASK.md 的多个副本
  - 同步最新版本到所有位置
  - 更新 HOT_CACHE.md 中的待办任务章节
  - 触发向量化更新

使用方式：
  python _sync_tasks.py              # 同步 TASK.md
  python _sync_tasks.py --update-hot-cache  # 同时更新热缓存
  python _sync_tasks.py --dry-run    # 预览不执行

作者: 思源
创建: 2026-05-20
"""

import os
import re
import json
import shutil
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Optional

WORKSPACE = Path(__file__).parent.parent
TASK_FILES = [
    WORKSPACE / 'memory' / 'TASK.md',  # _memory/memory/TASK.md
    # 项目级 TASK.md（根据实际情况添加）
    # WORKSPACE.parent / 'rts-monitor_Dev' / 'memory' / 'TASK.md',
]

HOT_CACHE = WORKSPACE / '_cache' / 'HOT_CACHE.md'


def find_latest_task_md() -> Optional[Path]:
    """找到最新版本的 TASK.md"""
    latest = None
    latest_mtime = 0
    
    for task_file in TASK_FILES:
        if task_file.exists():
            mtime = task_file.stat().st_mtime
            if mtime > latest_mtime:
                latest_mtime = mtime
                latest = task_file
    
    return latest


def sync_all_tasks(dry_run: bool = False):
    """同步 TASK.md 到所有位置"""
    latest = find_latest_task_md()
    
    if not latest:
        print("[ERROR] 未找到 TASK.md 文件")
        return False
    
    print(f"[OK] 最新版本: {latest}")
    print(f"[OK] 修改时间: {datetime.fromtimestamp(latest.stat().st_mtime).isoformat()}")
    
    # 同步到其他位置
    for task_file in TASK_FILES:
        if task_file == latest:
            continue
        
        if not task_file.parent.exists():
            print(f"[SKIP] 目录不存在: {task_file.parent}")
            continue
        
        if dry_run:
            print(f"[DRY RUN] 将同步到: {task_file}")
            continue
        
        # 备份旧版本
        if task_file.exists():
            backup = task_file.with_suffix(f'.bak.{datetime.now().strftime("%Y%m%d_%H%M")}')
            shutil.copy2(task_file, backup)
            print(f"[BACKUP] 已备份: {backup}")
        
        # 同步
        shutil.copy2(latest, task_file)
        print(f"[SYNC] 已同步: {task_file}")
    
    return True


def extract_tasks(content: str) -> Dict:
    """提取待办和已完成任务"""
    pending = []
    completed = []
    
    for line in content.split('\n'):
        # 匹配未完成待办：- [ ] 或 - [ ] 
        if re.match(r'- \[ \]', line):
            task = line.strip()
            # 提取任务内容
            match = re.search(r'- \[ \]\s+(.+?)(?:\s*—\s*(.+))?$', line)
            if match:
                pending.append({
                    'task': match.group(1).strip(),
                    'note': match.group(2).strip() if match.group(2) else ''
                })
        
        # 匹配已完成任务：- [x]
        elif re.match(r'- \[x\]', line, re.IGNORECASE):
            task = line.strip()
            # 提取任务内容和时间
            match = re.search(r'- \[x\]\s+(.+?)(?:\s*\[\s*(\d{4}-\d{2}-\d{2})\s*\])?$', line)
            if match:
                completed.append({
                    'task': match.group(1).strip(),
                    'date': match.group(2) if match.group(2) else ''
                })
    
    return {
        'pending': pending[:10],  # 最多 10 条
        'completed': completed[:5]  # 最近 5 条
    }


def update_hot_cache(tasks: Dict, dry_run: bool = False):
    """更新 HOT_CACHE.md 中的待办任务章节"""
    if not HOT_CACHE.exists():
        print(f"[ERROR] HOT_CACHE.md 不存在: {HOT_CACHE}")
        return False
    
    content = HOT_CACHE.read_text(encoding='utf-8')
    
    # 找到"当前任务状态"章节
    pattern = r'(## 当前任务状态\n.*?)(?=\n---\n)'
    match = re.search(pattern, content, re.DOTALL)
    
    if not match:
        print("[ERROR] 未找到'当前任务状态'章节")
        return False
    
    # 生成新章节
    now = datetime.now().strftime('%Y-%m-%d')
    
    new_section = f"""## 当前任务状态

### 待办任务自动加载机制（{now} 新增）

**触发时机**：
- 会话启动时（Phase 1）
- 用户查询"待办"、"任务"、"todo"
- FCG 循环完成后（广播链第⑥步）

**加载流程**：
1. 读取 `memory/TASK.md`（直接文件读取）
2. 提取未完成待办（grep `- [ ]` 标记）
3. 提取最近完成待办（grep `- [x]` 标记，最近 5 条）
4. 写入本章节（自动更新）
5. 触发向量化（`_auto_index.py --sync`）

**当前待办**：
_（自动更新，最后更新：{now}）_

| 状态 | 任务 | 优先级 | 备注 |
|------|------|--------|------|
"""
    
    # 添加待办任务
    for task in tasks['pending']:
        new_section += f"| ⏳ | {task['task']} | - | {task['note']} |\n"
    
    if not tasks['pending']:
        new_section += "| ✅ | 无待办任务 | - | - |\n"
    
    new_section += f"""
**最近完成**：

| 完成时间 | 任务 |
|----------|------|
"""
    
    # 添加已完成任务
    for task in tasks['completed']:
        date = task['date'] if task['date'] else now
        new_section += f"| {date} | {task['task']} |\n"
    
    new_section += f"""
*自动加载机制详见 MEMORY.md #22 任务跟踪机制*

_（见项目级 `memory/TASK.md` 获取完整清单）_

*最后更新：{now}（自动更新）*
"""
    
    if dry_run:
        print("[DRY RUN] 将更新 HOT_CACHE.md 待办任务章节")
        print(f"[DRY RUN] 待办任务: {len(tasks['pending'])} 条")
        print(f"[DRY RUN] 已完成: {len(tasks['completed'])} 条")
        return True
    
    # 替换章节
    new_content = content[:match.start()] + new_section + content[match.end():]
    
    # 备份
    backup = HOT_CACHE.with_suffix(f'.bak.{now.replace("-", "")}_{datetime.now().strftime("%H%M")}')
    shutil.copy2(HOT_CACHE, backup)
    print(f"[BACKUP] 已备份 HOT_CACHE.md: {backup}")
    
    # 写入
    HOT_CACHE.write_text(new_content, encoding='utf-8')
    print(f"[OK] 已更新 HOT_CACHE.md")
    
    return True


def trigger_vectorize(dry_run: bool = False):
    """触发向量化更新"""
    auto_index = WORKSPACE / 'tools' / '_auto_index.py'
    
    if not auto_index.exists():
        print(f"[WARN] _auto_index.py 不存在，跳过向量化")
        return False
    
    if dry_run:
        print("[DRY RUN] 将触发向量化更新")
        return True
    
    # 执行向量化
    import subprocess
    result = subprocess.run(
        ['python', str(auto_index), '--sync'],
        cwd=str(WORKSPACE),
        capture_output=True,
        text=True,
        encoding='utf-8',
        errors='replace'
    )
    
    if result.returncode == 0:
        print(f"[OK] 向量化更新成功")
        return True
    else:
        print(f"[ERROR] 向量化更新失败: {result.stderr}")
        return False


def trigger_update_develop(task_description: str, dry_run: bool = False):
    """触发 DEVELOP.md 更新"""
    update_script = WORKSPACE / 'tools' / '_update_develop.py'
    
    if not update_script.exists():
        print(f"[WARN] _update_develop.py 不存在，跳过 DEVELOP.md 更新")
        return False
    
    if dry_run:
        print(f"[DRY RUN] 将更新 DEVELOP.md: {task_description}")
        return True
    
    # 执行更新
    import subprocess
    result = subprocess.run(
        ['python', str(update_script), '--task', task_description, '--type', 'feature'],
        cwd=str(WORKSPACE),
        capture_output=True,
        text=True,
        encoding='utf-8',
        errors='replace'
    )
    
    if result.returncode == 0:
        print(f"[OK] DEVELOP.md 更新成功")
        return True
    else:
        print(f"[ERROR] DEVELOP.md 更新失败: {result.stderr}")
        return False


def check_gates(operation: str, op_type: str, dry_run: bool = False) -> bool:
    """检查 Q1-Q4 闸门"""
    gate_checker = WORKSPACE / 'tools' / '_gate_checker.py'
    
    if not gate_checker.exists():
        print(f"[WARN] _gate_checker.py 不存在，跳过闸门检查")
        return True
    
    if dry_run:
        print(f"[DRY RUN] 将检查闸门: {operation} ({op_type})")
        return True
    
    # 执行闸门检查
    import subprocess
    result = subprocess.run(
        ['python', str(gate_checker), '--check', '--operation', operation, '--type', op_type],
        cwd=str(WORKSPACE),
        capture_output=True,
        text=True,
        encoding='utf-8',
        errors='replace'
    )
    
    # 检查输出
    if '可执行: ✅ 是' in result.stdout:
        print(f"[OK] 闸门检查通过: {operation}")
        return True
    else:
        print(f"[ERROR] 闸门检查未通过: {operation}")
        print(result.stdout)
        return False


def main():
    import argparse
    
    parser = argparse.ArgumentParser(description='TASK.md 多位置同步脚本')
    parser.add_argument('--update-hot-cache', action='store_true', help='同时更新热缓存')
    parser.add_argument('--vectorize', action='store_true', help='触发向量化更新')
    parser.add_argument('--update-develop', type=str, help='更新 DEVELOP.md（任务描述）')
    parser.add_argument('--dry-run', action='store_true', help='预览不执行')
    
    args = parser.parse_args()
    
    print("\n=== TASK.md 同步脚本 ===\n")
    
    # 1. 同步 TASK.md
    print("[1/4] 同步 TASK.md...")
    sync_success = sync_all_tasks(dry_run=args.dry_run)
    
    if not sync_success:
        print("[ERROR] TASK.md 同步失败")
        return
    
    # 2. 更新热缓存
    if args.update_hot_cache:
        print("\n[2/4] 更新热缓存...")
        
        latest = find_latest_task_md()
        if latest:
            content = latest.read_text(encoding='utf-8')
            tasks = extract_tasks(content)
            
            update_success = update_hot_cache(tasks, dry_run=args.dry_run)
            if not update_success:
                print("[WARN] 热缓存更新失败")
    
    # 3. 触发向量化
    if args.vectorize or args.update_hot_cache:
        print("\n[3/4] 触发向量化更新...")
        trigger_vectorize(dry_run=args.dry_run)
    
    # 4. 更新 DEVELOP.md
    if args.update_develop:
        print("\n[4/4] 更新 DEVELOP.md...")
        trigger_update_develop(args.update_develop, dry_run=args.dry_run)
    
    print("\n[OK] 同步完成\n")


if __name__ == '__main__':
    main()
