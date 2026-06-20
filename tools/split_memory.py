#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
split_memory.py - 拆分MEMORY.md为4个子文件
============================================
目标：
- MEMORY_CORE.md (300行) - 核心架构决策
- MEMORY_BUGS.md (800行) - Bug库
- MEMORY_LEARNINGS.md (1000行) - 经验教训
- MEMORY_PROJECTS.md (500行) - 项目记忆
"""
import re
from pathlib import Path

MEMORY_FILE = Path(__file__).parent.parent / "MEMORY.md"
OUTPUT_DIR = Path(__file__).parent.parent

def split_memory():
    """拆分MEMORY.md"""
    print("[SPLIT] 开始拆分MEMORY.md...")
    
    content = MEMORY_FILE.read_text(encoding='utf-8')
    lines = content.splitlines()
    
    # 分类存储
    core_lines = []  # 核心架构
    bugs_lines = []  # Bug库
    learnings_lines = []  # 经验教训
    projects_lines = []  # 项目记忆
    
    current_section = None
    current_category = None
    
    # 章节分类规则
    section_map = {
        "记忆系统架构": "core",
        "核心架构决策": "core",
        "经验教训": "learnings",
        "项目知识库": "projects",
        "TDX 数据连接": "projects",
        "AI 操作体系": "core",
        "RTS Reference 项目经验教训": "learnings",
        "[已归档]": "bugs",  # 归档任务视为历史Bug
    }
    
    header_lines = []  # 文件头部（标题+目录）
    in_header = True
    
    for i, line in enumerate(lines):
        # 检测章节标题
        if re.match(r'^#{1,2} ', line):
            in_header = False
            
            # 确定分类
            for keyword, category in section_map.items():
                if keyword in line:
                    current_category = category
                    break
            
            if not current_category:
                current_category = "learnings"  # 默认归为经验教训
        
        # 分流行数
        if in_header:
            header_lines.append(line)
        elif current_category == "core":
            core_lines.append(line)
        elif current_category == "bugs":
            bugs_lines.append(line)
        elif current_category == "learnings":
            learnings_lines.append(line)
        elif current_category == "projects":
            projects_lines.append(line)
    
    # 写入文件
    files = {
        "MEMORY_CORE.md": core_lines,
        "MEMORY_BUGS.md": bugs_lines,
        "MEMORY_LEARNINGS.md": learnings_lines,
        "MEMORY_PROJECTS.md": projects_lines,
    }
    
    for filename, file_lines in files.items():
        output_path = OUTPUT_DIR / filename
        
        # 添加头部
        if filename == "MEMORY_CORE.md":
            # 保留原始头部
            content_out = '\n'.join(header_lines[:10] + file_lines)
        else:
            # 新文件头部
            title = filename.replace('.md', '').replace('_', ' ')
            content_out = f"# {title}\n\n> 从MEMORY.md拆分，{len(file_lines)}行\n\n" + '\n'.join(file_lines)
        
        output_path.write_text(content_out, encoding='utf-8')
        print(f"  [OK] {filename}: {len(file_lines)}行")
    
    # 保留原始MEMORY.md（备份）
    backup_path = MEMORY_FILE.with_suffix('.md.bak.20260523')
    MEMORY_FILE.rename(backup_path)
    print(f"\n  [BACKUP] 原始文件备份: {backup_path.name}")
    
    # 创建新的MEMORY.md（索引）
    new_memory = f"""# Agent 长期记忆（索引） <!-- L0_CHECK -->

> MEMORY.md已拆分为4个子文件，按主题检索更高效

## 📋 文件索引

| 文件 | 行数 | 内容 |
|------|------|------|
| MEMORY_CORE.md | {len(core_lines)}行 | 核心架构决策、记忆系统、AI操作体系 |
| MEMORY_BUGS.md | {len(bugs_lines)}行 | 历史Bug、已归档任务 |
| MEMORY_LEARNINGS.md | {len(learnings_lines)}行 | 经验教训、踩坑记录 |
| MEMORY_PROJECTS.md | {len(projects_lines)}行 | 项目知识、TDX连接、RTS经验 |

## 检索建议

- **架构决策** → 读 MEMORY_CORE.md
- **历史Bug** → 读 MEMORY_BUGS.md
- **经验教训** → 读 MEMORY_LEARNINGS.md
- **项目特定** → 读 MEMORY_PROJECTS.md
"""
    
    MEMORY_FILE.write_text(new_memory, encoding='utf-8')
    print(f"  [OK] MEMORY.md: 已替换为索引文件")
    
    print(f"\n[SPLIT] 完成！总行数: {len(lines)} → 拆分后: {len(core_lines) + len(bugs_lines) + len(learnings_lines) + len(projects_lines)}行")

if __name__ == "__main__":
    split_memory()
