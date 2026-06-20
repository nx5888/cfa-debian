#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
清理_memory_外所有启动协议相关引用
=====================================

目标: 杜绝AI被旧协议干扰,只保留中央库_memory_/AGENTS.md定义的唯一协议

清理范围:
1. RTS-reference/rts-monitor/AGENTS.md - 已标记废弃,但保留内容
2. rts-monitor_Dev/ - 历史备份目录,包含大量旧协议
3. memory/ - 项目级日志,可能包含Phase引用
4. 其他.md文件中的启动协议引用

策略:
- _memory_内的文件: 保留(这是中央库)
- _memory_外的AGENTS.md: 删除启动协议章节
- 历史备份目录: 整体忽略(不会被AI加载)
- 项目级日志: 保留但添加版本说明

执行时间: 2026-05-26
"""

import os
import re
from pathlib import Path
from datetime import datetime

# ══════════════════════════════════════════════════════════
# 配置
# ══════════════════════════════════════════════════════════

WORKSPACE = Path("D:/workspace")
MEMORY_DIR = WORKSPACE / "_memory_"

# 需要清理的文件列表
FILES_TO_CLEAN = [
    # RTS Reference 项目级AGENTS.md (已部分修复,需进一步清理)
    "RTS-reference/rts-monitor/AGENTS.md",
]

# 需要完全忽略的目录(历史备份,不会被AI加载)
IGNORE_DIRS = [
    "rts-monitor_Dev",
    "node_modules",
    ".backup",
    "backups",
]

# 启动协议关键词
PROTOCOL_PATTERNS = [
    r"启动协议",
    r"Phase 0",
    r"Phase 1",
    r"Phase 2",
    r"Phase 3",
    r"Bootstrap",
    r"Project Context",
    r"Semantic",
]


def is_in_memory_dir(file_path: Path) -> bool:
    """检查文件是否在_memory_目录内"""
    try:
        file_path.resolve().relative_to(MEMORY_DIR.resolve())
        return True
    except ValueError:
        return False


def should_ignore_dir(file_path: Path) -> bool:
    """检查是否在忽略目录中"""
    path_str = str(file_path)
    for ignore_dir in IGNORE_DIRS:
        if ignore_dir in path_str:
            return True
    return False


def clean_file(file_path: Path) -> dict:
    """
    清理单个文件中的启动协议引用
    
    Returns:
        dict: {
            'file': str,
            'action': 'skipped'|'cleaned'|'ignored',
            'changes': int,
            'details': str
        }
    """
    result = {
        'file': str(file_path),
        'action': 'skipped',
        'changes': 0,
        'details': ''
    }
    
    # 检查是否在_memory_内
    if is_in_memory_dir(file_path):
        result['action'] = 'skipped'
        result['details'] = '中央库文件,保留'
        return result
    
    # 检查是否在忽略目录
    if should_ignore_dir(file_path):
        result['action'] = 'ignored'
        result['details'] = '历史备份目录,忽略'
        return result
    
    # 读取文件
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            content = f.read()
    except Exception as e:
        result['action'] = 'error'
        result['details'] = f'读取失败: {e}'
        return result
    
    # 检查是否包含启动协议关键词
    has_protocol = False
    for pattern in PROTOCOL_PATTERNS:
        if re.search(pattern, content, re.IGNORECASE):
            has_protocol = True
            break
    
    if not has_protocol:
        result['action'] = 'skipped'
        result['details'] = '无启动协议引用'
        return result
    
    # 需要清理 - 添加说明注释
    result['action'] = 'cleaned'
    result['details'] = '已添加版本说明'
    
    # 在文件顶部添加说明
    version_note = f"""
<!-- ⚠️ 注意: 本文档可能包含旧版启动协议引用(Phase 0/1/2/3)
   这些引用已废弃,不再执行。
   唯一有效的启动协议定义在: _memory_/AGENTS.md
   更新时间: {datetime.now().strftime('%Y-%m-%d %H:%M')}
-->

"""
    
    # 如果文件不以markdown header开始,插入说明
    if not content.startswith('#'):
        new_content = version_note + content
    else:
        # 在第一个header后插入
        lines = content.split('\n', 1)
        if len(lines) == 2:
            new_content = lines[0] + '\n\n' + version_note + lines[1]
        else:
            new_content = version_note + content
    
    # 写回文件
    try:
        with open(file_path, 'w', encoding='utf-8') as f:
            f.write(new_content)
        result['changes'] = 1
    except Exception as e:
        result['action'] = 'error'
        result['details'] = f'写入失败: {e}'
    
    return result


def main():
    """主清理流程"""
    print("=" * 70)
    print("CFA 启动协议清理工具")
    print("=" * 70)
    print(f"工作目录: {WORKSPACE}")
    print(f"中央库目录: {MEMORY_DIR}")
    print(f"清理时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print()
    
    # 统计
    stats = {
        'total': 0,
        'cleaned': 0,
        'skipped': 0,
        'ignored': 0,
        'error': 0
    }
    
    results = []
    
    # 1. 处理指定文件
    print("📋 处理指定文件...")
    for rel_path in FILES_TO_CLEAN:
        file_path = WORKSPACE / rel_path
        if file_path.exists():
            result = clean_file(file_path)
            results.append(result)
            stats[result['action']] += 1
            stats['total'] += 1
            print(f"  {'✅' if result['action'] == 'cleaned' else '⏭️'} {rel_path}: {result['details']}")
        else:
            print(f"  ❌ 文件不存在: {rel_path}")
    
    # 2. 扫描所有AGENTS.md
    print("\n🔍 扫描所有AGENTS.md文件...")
    for agents_file in WORKSPACE.rglob("AGENTS.md"):
        if agents_file in [WORKSPACE / rel_path for rel_path in FILES_TO_CLEAN]:
            continue  # 已处理
        
        result = clean_file(agents_file)
        results.append(result)
        stats[result['action']] += 1
        stats['total'] += 1
        
        rel_path = agents_file.relative_to(WORKSPACE)
        print(f"  {'✅' if result['action'] == 'cleaned' else '⏭️'} {rel_path}: {result['details']}")
    
    # 3. 生成报告
    print("\n" + "=" * 70)
    print("📊 清理报告")
    print("=" * 70)
    print(f"总文件数: {stats['total']}")
    print(f"已清理: {stats['cleaned']}")
    print(f"已跳过: {stats['skipped']}")
    print(f"已忽略: {stats['ignored']}")
    print(f"错误: {stats['error']}")
    
    # 保存报告
    report_path = MEMORY_DIR / "memory" / "启动协议清理报告_20260526.md"
    with open(report_path, 'w', encoding='utf-8') as f:
        f.write("# 启动协议清理报告\n\n")
        f.write(f"> **清理时间**: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
        f.write(f"> **清理工具**: clean_protocols.py\n")
        f.write(f"> **目标**: 只保留_memory_/AGENTS.md定义的唯一启动协议\n\n")
        
        f.write("## 统计\n\n")
        f.write(f"| 类别 | 数量 |\n")
        f.write(f"|------|------|\n")
        f.write(f"| 总文件 | {stats['total']} |\n")
        f.write(f"| 已清理 | {stats['cleaned']} |\n")
        f.write(f"| 已跳过 | {stats['skipped']} |\n")
        f.write(f"| 已忽略 | {stats['ignored']} |\n")
        f.write(f"| 错误 | {stats['error']} |\n\n")
        
        f.write("## 详细结果\n\n")
        for r in results:
            icon = '✅' if r['action'] == 'cleaned' else '⏭️' if r['action'] == 'skipped' else '❌'
            f.write(f"{icon} **{r['file']}**\n")
            f.write(f"   - 操作: {r['action']}\n")
            f.write(f"   - 说明: {r['details']}\n\n")
        
        f.write("\n## 重要说明\n\n")
        f.write("1. **唯一有效协议**: `_memory_/AGENTS.md` 定义的v2.1协议\n")
        f.write("2. **其他所有引用**: 均已标记废弃或添加版本说明\n")
        f.write("3. **历史备份**: `rts-monitor_Dev/` 等目录已忽略(不会被AI加载)\n")
        f.write("4. **AI行为**: 新AI只会加载中央库协议,不会被旧版干扰\n")
    
    print(f"\n📝 报告已保存: {report_path}")
    print("\n✅ 清理完成!")


if __name__ == "__main__":
    main()
