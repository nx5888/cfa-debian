#!/usr/bin/env python3
"""
智能筛选tools目录核心代码文件，自动添加到向量化配置
过滤掉：测试文件、调试脚本、备份、缓存、日志、构建产物
"""

import json
from pathlib import Path
import re

TOOLS_DIR = Path("D:/workspace/_memory_/tools")
CONFIG_FILE = Path("D:/workspace/_memory_/_vectorize_config.json")

# 不应该向量化的文件模式（只排除明显的非代码文件）
EXCLUDE_PATTERNS = [
    r'.*\.log$',            # 日志文件
    r'.*\.txt$',            # 文本结果
    r'.*\.spec$',           # PyInstaller spec
    r'.*\.bat$',            # 批处理
    r'.*\.ps1$',            # PowerShell
    r'.*\.vbs$',            # VBScript
    r'.*\.sh$',             # Shell脚本
    r'.*\.png$',            # 图片
    r'.*\.lic$',            # 许可证文件
    r'.*\.md$',             # Markdown文档（单独处理）
]

# 应该排除的目录
EXCLUDE_DIRS = [
    '__pycache__',
    'build',
    'dist',
    '.keys',
    'config',
    'logs',
    'chat2api_web',
    'backup_gui_20260522_185233',
    'backup_gui_20260524_184759',
    'backup_gui_20周五2205_185224',
]

def should_exclude(filename: str) -> bool:
    """判断文件是否应该排除"""
    for pattern in EXCLUDE_PATTERNS:
        if re.match(pattern, filename):
            return True
    return False

def should_include(filename: str) -> bool:
    """判断文件是否应该包含（核心代码）"""
    # 只包含.py文件
    if not filename.endswith('.py'):
        return False
    
    # 排除测试/调试等
    if should_exclude(filename):
        return False
    
    # 特殊保留：即使以_开头也可能是核心模块
    # 例如：_gui_server.py, _lazy_sync.py, _fcg_engine.py
    return True

def scan_tools_dir() -> list:
    """扫描tools目录，返回核心文件列表"""
    core_files = []
    
    for file_path in TOOLS_DIR.iterdir():
        # 跳过目录
        if file_path.is_dir():
            if file_path.name not in EXCLUDE_DIRS:
                # 如果是未知目录，也跳过（保守策略）
                continue
            continue
        
        # 检查文件
        if should_include(file_path.name):
            # 生成id：使用文件名（不含扩展名）
            file_id = file_path.stem
            
            core_files.append({
                "path": str(file_path).replace('\\', '/'),
                "id": file_id,
                "enabled": True,
                "type": "file",
                "added_by": "auto_scan_tools",
                "description": f"核心代码: {file_path.name}",
                "parser": "markdown" if file_path.name.endswith('.md') else "section_h2",
                "priority": "medium",
                "min_section_length": 50,
                "max_section_length": 800,
                "skip_sections": []
            })
    
    return core_files

def merge_to_config(new_sources: list):
    """合并到现有配置"""
    # 读取现有配置
    with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
        config = json.load(f)
    
    existing_sources = config.get("sources", [])
    
    # 去重：已存在的路径跳过
    existing_paths = {s.get("path") for s in existing_sources}
    
    added_count = 0
    for source in new_sources:
        if source["path"] not in existing_paths:
            existing_sources.append(source)
            added_count += 1
    
    # 更新配置
    config["sources"] = existing_sources
    
    # 保存
    with open(CONFIG_FILE, 'w', encoding='utf-8') as f:
        json.dump(config, f, ensure_ascii=False, indent=2)
    
    return added_count, len(existing_sources)

def main():
    print("=" * 60)
    print("🔍 智能扫描tools目录核心代码文件")
    print("=" * 60)
    
    # 扫描
    core_files = scan_tools_dir()
    print(f"\n✅ 找到 {len(core_files)} 个核心代码文件\n")
    
    # 显示前20个
    print("文件列表（前20个）:")
    for i, f in enumerate(core_files[:20], 1):
        path = Path(f["path"])
        size_kb = path.stat().st_size / 1024 if path.exists() else 0
        print(f"  {i:2d}. {path.name:<40s} {size_kb:>8.1f} KB")
    
    if len(core_files) > 20:
        print(f"  ... 还有 {len(core_files) - 20} 个文件")
    
    # 询问是否添加
    print(f"\n{'=' * 60}")
    response = input(f"是否将这 {len(core_files)} 个文件添加到向量化配置？(y/n): ")
    
    if response.lower() == 'y':
        added, total = merge_to_config(core_files)
        print(f"\n✅ 成功添加 {added} 个文件")
        print(f"📊 配置总源数: {total}")
        print(f"\n💡 提示: 重启GUI服务后生效")
    else:
        print("\n❌ 已取消")

if __name__ == "__main__":
    main()
