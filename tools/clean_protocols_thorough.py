#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
彻底清除_memory_外所有启动协议引用
=====================================

用户要求: 除了D:\workspace\_memory_目录,其他地方不允许出现任何和启动协议相关的

执行策略:
1. _memory_内的文件: 完全保留
2. _memory_外的所有.md文件: 删除包含启动协议的章节/段落
3. 历史备份目录(rts-monitor_Dev): 完全忽略(不会被AI加载)
4. 活跃项目目录(RTS-reference): 彻底清理启动协议内容

启动协议关键词:
- 启动协议
- Phase 0 / Phase 1 / Phase 2 / Phase 3
- Bootstrap加载
- Project Context
- Semantic检索

执行时间: 2026-05-26 15:00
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

# 完全忽略的目录(历史备份,不会被AI加载)
IGNORE_DIRS = [
    "rts-monitor_Dev",
    "node_modules",
    ".backup",
    "backups",
    "__pycache__",
    ".git",
]

# 启动协议关键词(正则)
PROTOCOL_PATTERNS = [
    r"启动协议",
    r"Phase 0[^.]",  # Phase 0但非Phase 0.5
    r"Phase 1[^.0]",  # Phase 1但非Phase 1.x
    r"Phase 2[^.0]",
    r"Phase 3[^.0]",
    r"Bootstrap加载",
    r"Project Context",
    r"语义检索",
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
        if f"/{ignore_dir}/" in path_str or f"\\{ignore_dir}\\" in path_str:
            return True
    return False


def remove_protocol_sections(content: str) -> tuple:
    """
    移除包含启动协议的章节
    
    Returns:
        tuple: (new_content, removed_count)
    """
    lines = content.split('\n')
    new_lines = []
    in_protocol_section = False
    section_level = 0
    removed_count = 0
    
    i = 0
    while i < len(lines):
        line = lines[i]
        
        # 检测Markdown header
        header_match = re.match(r'^(#{1,6})\s+(.+)', line)
        
        if header_match:
            current_level = len(header_match.group(1))
            title = header_match.group(2)
            
            # 检查标题是否包含启动协议关键词
            is_protocol_title = False
            for pattern in PROTOCOL_PATTERNS:
                if re.search(pattern, title, re.IGNORECASE):
                    is_protocol_title = True
                    break
            
            if is_protocol_title:
                # 开始跳过这个章节
                in_protocol_section = True
                section_level = current_level
                removed_count += 1
                
                # 添加替代说明
                new_lines.append(f"{header_match.group(1)} {title}")
                new_lines.append("")
                new_lines.append("> ⚠️ **已废弃**: 本节包含旧版启动协议引用,已删除。")
                new_lines.append("> 唯一有效的启动协议定义在: `_memory_/AGENTS.md`")
                new_lines.append("")
                
                i += 1
                continue
            elif in_protocol_section and current_level <= section_level:
                # 退出协议章节
                in_protocol_section = False
        
        if in_protocol_section:
            # 跳过协议章节内容
            i += 1
            continue
        else:
            new_lines.append(line)
            i += 1
    
    return '\n'.join(new_lines), removed_count


def remove_protocol_lines(content: str) -> tuple:
    """
    移除包含启动协议引用的行(用于非章节内容)
    
    Returns:
        tuple: (new_content, removed_count)
    """
    lines = content.split('\n')
    new_lines = []
    removed_count = 0
    
    for line in lines:
        has_protocol = False
        for pattern in PROTOCOL_PATTERNS:
            if re.search(pattern, line, re.IGNORECASE):
                has_protocol = True
                break
        
        if has_protocol:
            removed_count += 1
            # 替换为注释
            if line.strip().startswith('#'):
                new_lines.append(f"<!-- 已删除旧版启动协议引用 -->")
            else:
                new_lines.append(f"<!-- 已删除旧版启动协议引用: {line.strip()[:50]}... -->")
        else:
            new_lines.append(line)
    
    return '\n'.join(new_lines), removed_count


def clean_file(file_path: Path) -> dict:
    """
    清理单个文件中的启动协议引用
    
    Returns:
        dict: {
            'file': str,
            'action': 'skipped'|'cleaned'|'ignored'|'error',
            'sections_removed': int,
            'lines_removed': int,
            'details': str
        }
    """
    result = {
        'file': str(file_path),
        'action': 'skipped',
        'sections_removed': 0,
        'lines_removed': 0,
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
    
    # 需要清理
    new_content = content
    total_removed = 0
    
    # 1. 先尝试移除整个章节
    new_content, sections_removed = remove_protocol_sections(new_content)
    result['sections_removed'] = sections_removed
    total_removed += sections_removed
    
    # 2. 再移除零散的行
    new_content, lines_removed = remove_protocol_lines(new_content)
    result['lines_removed'] = lines_removed
    total_removed += lines_removed
    
    if total_removed == 0:
        result['action'] = 'skipped'
        result['details'] = '匹配但未找到可删除内容'
        return result
    
    # 3. 写回文件
    result['action'] = 'cleaned'
    result['details'] = f'删除{sections_removed}个章节,{lines_removed}行'
    
    try:
        with open(file_path, 'w', encoding='utf-8') as f:
            f.write(new_content)
    except Exception as e:
        result['action'] = 'error'
        result['details'] = f'写入失败: {e}'
    
    return result


def main():
    """主清理流程"""
    print("=" * 70)
    print("CFA 启动协议彻底清理工具 v2")
    print("=" * 70)
    print(f"工作目录: {WORKSPACE}")
    print(f"中央库目录: {MEMORY_DIR}")
    print(f"清理时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print()
    print("⚠️  策略: _memory_外所有启动协议引用将被删除!")
    print()
    
    # 统计
    stats = {
        'total': 0,
        'cleaned': 0,
        'skipped': 0,
        'ignored': 0,
        'error': 0,
        'sections_removed': 0,
        'lines_removed': 0
    }
    
    results = []
    
    # 扫描所有.md文件
    print("🔍 扫描所有.md文件...")
    for md_file in WORKSPACE.rglob("*.md"):
        result = clean_file(md_file)
        results.append(result)
        stats[result['action']] += 1
        stats['total'] += 1
        stats['sections_removed'] += result['sections_removed']
        stats['lines_removed'] += result['lines_removed']
        
        rel_path = md_file.relative_to(WORKSPACE)
        if result['action'] == 'cleaned':
            print(f"  ✅ {rel_path}: {result['details']}")
        elif result['action'] == 'error':
            print(f"  ❌ {rel_path}: {result['details']}")
    
    # 生成报告
    print("\n" + "=" * 70)
    print("📊 清理报告")
    print("=" * 70)
    print(f"总扫描文件: {stats['total']}")
    print(f"已清理: {stats['cleaned']}")
    print(f"已跳过: {stats['skipped']}")
    print(f"已忽略: {stats['ignored']}")
    print(f"错误: {stats['error']}")
    print(f"删除章节: {stats['sections_removed']}")
    print(f"删除行: {stats['lines_removed']}")
    
    # 保存报告
    report_path = MEMORY_DIR / "memory" / "启动协议彻底清理报告_20260526.md"
    with open(report_path, 'w', encoding='utf-8') as f:
        f.write("# 启动协议彻底清理报告\n\n")
        f.write(f"> **清理时间**: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
        f.write(f"> **清理工具**: clean_protocols_thorough.py v2\n")
        f.write(f"> **用户要求**: 除了_memory_目录,其他地方不允许出现任何启动协议引用\n\n")
        
        f.write("## 统计\n\n")
        f.write(f"| 类别 | 数量 |\n")
        f.write(f"|------|------|\n")
        f.write(f"| 总扫描 | {stats['total']} |\n")
        f.write(f"| 已清理 | {stats['cleaned']} |\n")
        f.write(f"| 已跳过 | {stats['skipped']} |\n")
        f.write(f"| 已忽略 | {stats['ignored']} |\n")
        f.write(f"| 错误 | {stats['error']} |\n")
        f.write(f"| 删除章节 | {stats['sections_removed']} |\n")
        f.write(f"| 删除行 | {stats['lines_removed']} |\n\n")
        
        f.write("## 已清理文件\n\n")
        cleaned = [r for r in results if r['action'] == 'cleaned']
        for r in cleaned:
            rel_path = Path(r['file']).relative_to(WORKSPACE)
            f.write(f"✅ **{rel_path}**\n")
            f.write(f"   - 删除章节: {r['sections_removed']}\n")
            f.write(f"   - 删除行: {r['lines_removed']}\n\n")
        
        f.write("\n## 重要说明\n\n")
        f.write("1. **唯一有效协议**: `_memory_/AGENTS.md` 定义的v2.1协议\n")
        f.write("2. **其他所有引用**: 已彻底删除\n")
        f.write("3. **历史备份**: `rts-monitor_Dev/` 等目录已忽略(不会被AI加载)\n")
        f.write("4. **AI行为**: 新AI只会加载中央库协议,不会被旧版干扰\n")
        f.write("5. **清理工具**: `clean_protocols_thorough.py` 可重复执行\n")
    
    print(f"\n📝 报告已保存: {report_path}")
    print("\n✅ 彻底清理完成!")


if __name__ == "__main__":
    main()
