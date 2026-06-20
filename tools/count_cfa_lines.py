#!/usr/bin/env python3
"""
CFA 代码量统计脚本

统计范围：
- Python代码（.py）
- 前端代码（.js, .html, .css）
- 配置文档（.md, .json）
- 排除依赖库（deps_tools/_site/, osquery/, backups/）

作者：CFA Agent
时间：2026-06-03
"""

import os
from pathlib import Path
from typing import Dict, List

# 配置
MEMORY_DIR = Path(r"D:\workspace\_memory_")
EXCLUDE_DIRS = [
    'deps_tools/_site',
    'deps_tools/python/Lib',
    'osquery',
    'backups',
    '.backup',
    'node_modules',
    '.git'
]

def count_lines(file_path: Path) -> int:
    """统计文件行数（处理编码错误）"""
    try:
        with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
            return len(f.readlines())
    except Exception:
        return 0

def should_exclude(dir_path: Path) -> bool:
    """判断是否应该排除该目录"""
    dir_str = str(dir_path)
    for exclude in EXCLUDE_DIRS:
        if exclude in dir_str:
            return True
    return False

def count_by_extension(base_dir: Path, extensions: List[str]) -> Dict[str, int]:
    """按扩展名统计代码量"""
    stats = {}
    
    for ext in extensions:
        total_lines = 0
        file_count = 0
        
        for root, dirs, files in os.walk(base_dir):
            # 排除指定目录
            dirs[:] = [d for d in dirs if not should_exclude(Path(root) / d)]
            
            for file in files:
                if file.endswith(ext):
                    file_path = Path(root) / file
                    lines = count_lines(file_path)
                    total_lines += lines
                    file_count += 1
        
        stats[ext] = {
            'files': file_count,
            'lines': total_lines
        }
    
    return stats

def main():
    print("=" * 80)
    print("CFA 代码量统计报告")
    print("=" * 80)
    print(f"\n统计目录: {MEMORY_DIR}")
    print(f"排除目录: {', '.join(EXCLUDE_DIRS)}")
    print()
    
    # 1. Python代码
    print("=" * 80)
    print("1. Python 代码")
    print("=" * 80)
    py_stats = count_by_extension(MEMORY_DIR, ['.py'])
    py_lines = py_stats['.py']['lines']
    py_files = py_stats['.py']['files']
    print(f"   文件数: {py_files}")
    print(f"   总行数: {py_lines:,}")
    print()
    
    # 2. 前端代码
    print("=" * 80)
    print("2. 前端代码")
    print("=" * 80)
    frontend_stats = count_by_extension(MEMORY_DIR, ['.js', '.html', '.css'])
    
    js_lines = frontend_stats['.js']['lines']
    js_files = frontend_stats['.js']['files']
    print(f"   JavaScript:")
    print(f"      文件数: {js_files}")
    print(f"      行数: {js_lines:,}")
    
    html_lines = frontend_stats['.html']['lines']
    html_files = frontend_stats['.html']['files']
    print(f"   HTML:")
    print(f"      文件数: {html_files}")
    print(f"      行数: {html_lines:,}")
    
    css_lines = frontend_stats['.css']['lines']
    css_files = frontend_stats['.css']['files']
    print(f"   CSS:")
    print(f"      文件数: {css_files}")
    print(f"      行数: {css_lines:,}")
    
    frontend_total = js_lines + html_lines + css_lines
    print(f"\n   前端代码总计: {frontend_total:,} 行")
    print()
    
    # 3. 配置文档
    print("=" * 80)
    print("3. 配置文档")
    print("=" * 80)
    config_stats = count_by_extension(MEMORY_DIR, ['.md', '.json'])
    
    md_lines = config_stats['.md']['lines']
    md_files = config_stats['.md']['files']
    print(f"   Markdown:")
    print(f"      文件数: {md_files}")
    print(f"      行数: {md_lines:,}")
    
    json_lines = config_stats['.json']['lines']
    json_files = config_stats['.json']['files']
    print(f"   JSON:")
    print(f"      文件数: {json_files}")
    print(f"      行数: {json_lines:,}")
    
    config_total = md_lines + json_lines
    print(f"\n   配置文档总计: {config_total:,} 行")
    print()
    
    # 4. 汇总
    print("=" * 80)
    print("4. 总计")
    print("=" * 80)
    
    grand_total = py_lines + frontend_total + config_total
    
    print(f"\n   Python代码:     {py_lines:>10,} 行 ({py_lines/grand_total*100:.1f}%)")
    print(f"   前端代码:       {frontend_total:>10,} 行 ({frontend_total/grand_total*100:.1f}%)")
    print(f"   配置文档:       {config_total:>10,} 行 ({config_total/grand_total*100:.1f}%)")
    print(f"   {'─' * 40}")
    print(f"   总计:           {grand_total:>10,} 行")
    print()
    
    # 5. 详细分类
    print("=" * 80)
    print("5. 详细分类统计")
    print("=" * 80)
    
    # 统计tools目录
    tools_dir = MEMORY_DIR / 'tools'
    if tools_dir.exists():
        tools_stats = count_by_extension(tools_dir, ['.py'])
        tools_lines = tools_stats['.py']['lines']
        print(f"\n   tools/ 目录:    {tools_lines:>10,} 行")
    
    # 统计knowledge_base目录
    kb_dir = MEMORY_DIR / 'knowledge_base'
    if kb_dir.exists():
        kb_stats = count_by_extension(kb_dir, ['.md'])
        kb_lines = kb_stats['.md']['lines']
        print(f"   knowledge_base/: {kb_lines:>10,} 行")
    
    # 统计memory目录
    mem_dir = MEMORY_DIR / 'memory'
    if mem_dir.exists():
        mem_stats = count_by_extension(mem_dir, ['.md'])
        mem_lines = mem_stats['.md']['lines']
        print(f"   memory/ 目录:   {mem_lines:>10,} 行")
    
    # 统计cfa-docs目录
    docs_dir = MEMORY_DIR / 'cfa-docs'
    if docs_dir.exists():
        docs_stats = count_by_extension(docs_dir, ['.md'])
        docs_lines = docs_stats['.md']['lines']
        print(f"   cfa-docs/ 目录:  {docs_lines:>10,} 行")
    
    print()
    print("=" * 80)
    print("统计完成")
    print("=" * 80)

if __name__ == "__main__":
    main()
