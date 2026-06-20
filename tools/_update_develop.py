#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
DEVELOP.md 自动更新脚本

功能：
  - 检测功能性任务完成（代码/配置/架构变更）
  - 自动更新对应的 DEVELOP.md 文档
  - 追加变更记录章节
  - 更新版本号/统计数字

触发时机：
  - FCG 循环第⑧步自动触发
  - 用户手动执行
  - Git commit hook（可选）

使用方式：
  python _update_develop.py --task "添加了向量化配置" --type feature
  python _update_develop.py --scan  # 扫描最近变更自动更新
  python _update_develop.py --dry-run  # 预览不执行

作者: 思源
创建: 2026-05-21
"""

import os
import re
import json
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

WORKSPACE = Path(__file__).parent.parent
DEVELOP_FILES = [
    WORKSPACE / 'DEVELOP.md',  # _memory/DEVELOP.md
    # 项目级 DEVELOP.md（根据实际情况添加）
    # WORKSPACE.parent / 'rts-monitor_Dev' / 'DEVELOP.md',
]


def _cleanup_old_backups(develop_file: Path, keep: int = 5):
    """清理旧备份文件，仅保留最近N个"""
    parent = develop_file.parent
    prefix = develop_file.stem  # "DEVELOP"
    
    # 查找所有备份文件
    backups = []
    for f in parent.iterdir():
        if f.name.startswith(f'{prefix}.bak.') and f.suffix == develop_file.suffix:
            backups.append(f)
    
    # 按修改时间排序
    backups.sort(key=lambda x: x.stat().st_mtime, reverse=True)
    
    # 删除旧备份
    if len(backups) > keep:
        for old_backup in backups[keep:]:
            old_backup.unlink()
            print(f"[CLEANUP] 删除旧备份: {old_backup.name}")


def detect_recent_changes() -> List[Dict]:
    """检测最近的功能性变更"""
    changes = []
    
    # 方法 1: Git log（如果有 Git 仓库）
    try:
        result = subprocess.run(
            ['git', 'log', '--oneline', '-10', '--since=1 day ago'],
            cwd=str(WORKSPACE),
            capture_output=True,
            text=True,
            timeout=10,
            encoding='utf-8', errors='replace'
        )
        
        if result.returncode == 0 and result.stdout.strip():
            for line in result.stdout.strip().split('\n'):
                changes.append({
                    'type': 'git_commit',
                    'message': line,
                    'time': datetime.now().isoformat()
                })
    except:
        pass
    
    # 方法 2: 文件修改时间
    for develop_file in DEVELOP_FILES:
        if develop_file.exists():
            mtime = develop_file.stat().st_mtime
            modified_time = datetime.fromtimestamp(mtime)
            
            # 检查最近 1 小时内的修改
            if (datetime.now() - modified_time).total_seconds() < 3600:
                changes.append({
                    'type': 'file_modify',
                    'file': str(develop_file),
                    'time': modified_time.isoformat()
                })
    
    return changes


def update_develop_md(
    task_description: str,
    change_type: str = 'feature',
    dry_run: bool = False
) -> bool:
    """
    更新 DEVELOP.md
    
    Args:
        task_description: 任务描述
        change_type: 变更类型 (feature/fix/refactor/config)
        dry_run: 预览模式
    """
    develop_file = DEVELOP_FILES[0]  # 默认更新 CFA 系统 DEVELOP.md
    
    if not develop_file.exists():
        print(f"[ERROR] DEVELOP.md 不存在: {develop_file}")
        return False
    
    content = develop_file.read_text(encoding='utf-8')
    
    # 查找变更记录章节
    pattern = r'(## [变更记录|更新日志|Change Log|更新历史].*?)(?=\n## |\Z)'
    match = re.search(pattern, content, re.DOTALL | re.IGNORECASE)
    
    now = datetime.now()
    date_str = now.strftime('%Y-%m-%d %H:%M')
    
    # 变更类型映射
    type_icons = {
        'feature': '✨',
        'fix': '🐛',
        'refactor': '♻️',
        'config': '⚙️',
        'docs': '📝'
    }
    icon = type_icons.get(change_type, '📌')
    
    # 生成新记录
    new_entry = f"""
### {date_str} - {icon} {task_description}
- **类型**: {change_type}
- **时间**: {date_str}
- **详情**: {task_description}
- **影响范围**: 待评估
- **状态**: [已完成]

"""
    
    if match:
        # 插入到变更记录章节开头
        insert_pos = match.start(1) + len(match.group(1))
        new_content = content[:insert_pos] + new_entry + content[insert_pos:]
    else:
        # 如果没有变更记录章节，在文件末尾创建
        new_content = content + f"\n## 变更记录\n\n{new_entry}\n"
    
    if dry_run:
        print(f"[DRY RUN] 将更新 DEVELOP.md")
        print(f"[DRY RUN] 任务: {task_description}")
        print(f"[DRY RUN] 类型: {change_type}")
        print(f"\n新增内容:\n{new_entry}")
        return True
    
    # 备份（仅保疙最近5个）
    backup = develop_file.with_suffix(f'.bak.{now.strftime("%Y%m%d_%H%M")}')
    import shutil
    shutil.copy2(develop_file, backup)
    print(f"[BACKUP] 已备份: {backup}")
    
    # 清理旧备份（保留最近5个）
    _cleanup_old_backups(develop_file, keep=5)
    
    # 写入
    develop_file.write_text(new_content, encoding='utf-8')
    print(f"[OK] 已更新 DEVELOP.md")
    
    return True


def scan_and_update(dry_run: bool = False) -> bool:
    """扫描最近变更并自动更新"""
    changes = detect_recent_changes()
    
    if not changes:
        print("[INFO] 未检测到最近的功能性变更")
        return False
    
    print(f"[OK] 检测到 {len(changes)} 个变更")
    
    for change in changes:
        if change['type'] == 'git_commit':
            task_desc = change['message']
            change_type = 'feature'  # 默认
            
            # 尝试从 commit message 推断类型
            if 'fix' in task_desc.lower():
                change_type = 'fix'
            elif 'refactor' in task_desc.lower():
                change_type = 'refactor'
            elif 'config' in task_desc.lower():
                change_type = 'config'
            
            update_develop_md(task_desc, change_type, dry_run)
        
        elif change['type'] == 'file_modify':
            task_desc = f"文件变更: {Path(change['file']).name}"
            update_develop_md(task_desc, 'update', dry_run)
    
    return True


def trigger_from_fcg(task_description: str, change_type: str = 'feature'):
    """从 FCG 循环触发（自动调用）"""
    print("\n[FCG ⑧] 自动更新 DEVELOP.md...")
    
    success = update_develop_md(task_description, change_type)
    
    if success:
        print(f"[OK] DEVELOP.md 已更新: {task_description}")
    else:
        print(f"[WARN] DEVELOP.md 更新失败")
    
    return success


def main():
    import argparse
    
    parser = argparse.ArgumentParser(description='DEVELOP.md 自动更新脚本')
    parser.add_argument('--task', type=str, help='任务描述')
    parser.add_argument('--type', type=str, default='feature', 
                       choices=['feature', 'fix', 'refactor', 'config', 'docs'],
                       help='变更类型')
    parser.add_argument('--scan', action='store_true', help='扫描最近变更')
    parser.add_argument('--dry-run', action='store_true', help='预览不执行')
    
    args = parser.parse_args()
    
    print("\n=== DEVELOP.md 自动更新脚本 ===\n")
    
    if args.scan:
        scan_and_update(dry_run=args.dry_run)
    elif args.task:
        update_develop_md(args.task, args.type, dry_run=args.dry_run)
    else:
        print("使用方式:")
        print("  python _update_develop.py --task '添加了新功能' --type feature")
        print("  python _update_develop.py --scan")
        print("  python _update_develop.py --dry-run")


if __name__ == '__main__':
    main()
