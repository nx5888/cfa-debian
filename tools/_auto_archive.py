#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CFA知识资产离线归档工具
========================

功能:
  1. 离线自动归档（无需 FastAPI 服务）
  2. 检测文档类型（基于关键词匹配）
  3. 生成标准化文件名
  4. 更新 INDEX.md
  5. 支持命令行调用和 Python API

用法:
  # 命令行模式
  python _auto_archive.py --file "path/to/doc.md"
  python _auto_archive.py --content "文档内容" --type experiences
  
  # Python API
  from _auto_archive import auto_archive
  result = auto_archive(content="文档内容", file_path="可选路径")

作者: 思雅
创建: 2026-05-27
"""

import os
import sys
import re
import json
import argparse
from pathlib import Path
from datetime import datetime
from typing import Optional, Dict

# 路径配置
BASE_DIR = Path(__file__).resolve().parent.parent
CONFIG_FILE = BASE_DIR / "tools" / "_memory_" / "config" / "knowledge_archive_config.json"
KNOWLEDGE_BASE = BASE_DIR / "knowledge_base"

# 分类映射
CATEGORY_MAP = {
    '设计': 'designs', '架构': 'designs', '方案': 'designs',
    '规划': 'plans', '计划': 'plans', '路线': 'plans',
    '报告': 'reports', '测试': 'reports', '验证': 'reports', '审查': 'reports',
    '总结': 'summaries', '回顾': 'summaries', '汇总': 'summaries',
    '经验': 'experiences', '教训': 'experiences', '踩坑': 'experiences', 'Bug': 'experiences', '修复': 'experiences',
    '指引': 'guides', '教程': 'guides', '入门': 'guides', '指南': 'guides',
    '分析': 'analyses', '对比': 'analyses', '评估': 'analyses',
    '实例': 'instances', '运行': 'instances', '挂载': 'instances',
    '决策': 'decisions', '选择': 'decisions', '权衡': 'decisions',
    '铁律': 'rules', '原则': 'rules', '规定': 'rules', '规则': 'rules',
    '文档': 'documents', '说明': 'documents',
    '归档': 'archives'
}

# 默认配置
DEFAULT_CONFIG = {
    "enable_auto_archive": True,
    "enable_metadata_check": True,
    "min_doc_length": 100,
    "keep_original": True,
    "auto_index": True
}


def load_config() -> Dict:
    """加载配置"""
    if CONFIG_FILE.exists():
        with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    return DEFAULT_CONFIG


def detect_document_type(content: str) -> Optional[str]:
    """
    检测文档类型
    
    Args:
        content: 文档内容
        
    Returns:
        分类名称（如 'experiences'）或 None
    """
    # 优先检查元数据头部
    # 格式: > **标签**: 标签1, 标签2
    tags_match = re.search(r'>\s*\*\*标签\*\*[:：]\s*(.+)', content)
    if tags_match:
        tags = tags_match.group(1)
        for keyword, category in CATEGORY_MAP.items():
            if keyword in tags:
                return category
    
    # 检查标题中的关键词
    title_match = re.match(r'#\s+(.+)', content)
    if title_match:
        title = title_match.group(1)
        for keyword, category in CATEGORY_MAP.items():
            if keyword in title:
                return category
    
    # 全文关键词匹配（统计频率）
    category_scores = {}
    for keyword, category in CATEGORY_MAP.items():
        count = len(re.findall(keyword, content))
        if count > 0:
            category_scores[category] = category_scores.get(category, 0) + count
    
    if category_scores:
        # 返回得分最高的分类
        return max(category_scores.items(), key=lambda x: x[1])[0]
    
    return None


def generate_filename(title: str, category: str) -> str:
    """
    生成标准化文件名
    
    格式: {标题}_{YYYYMMDD}_{HHMM}.md
    """
    now = datetime.now()
    date_str = now.strftime('%Y%m%d_%H%M')
    
    # 清理标题（移除特殊字符）
    clean_title = re.sub(r'[<>:"/\\|?*\x00-\x1F]', '', title)
    clean_title = clean_title.replace(' ', '_')[:50]  # 限制长度
    
    return f"{clean_title}_{date_str}.md"


def extract_title(content: str) -> str:
    """提取文档标题"""
    title_match = re.match(r'#\s+(.+)', content)
    if title_match:
        return title_match.group(1).strip()
    return "未命名文档"


def archive_document(content: str, file_path: Optional[str] = None, 
                    detected_type: Optional[str] = None, 
                    config: Optional[Dict] = None) -> Dict:
    """
    归档文档
    
    Args:
        content: 文档内容
        file_path: 原始文件路径（可选）
        detected_type: 已检测的类型（可选）
        config: 配置（可选）
        
    Returns:
        归档结果字典
    """
    if config is None:
        config = load_config()
    
    # 检查最小长度
    if len(content) < config.get('min_doc_length', 100):
        return {
            "status": "ok",
            "archived": False,
            "reason": f"文档长度不足（{len(content)} < {config.get('min_doc_length', 100)}）"
        }
    
    # 检测文档类型
    if detected_type is None:
        detected_type = detect_document_type(content)
    
    if not detected_type:
        return {
            "status": "ok",
            "archived": False,
            "reason": "未匹配到任何分类关键词"
        }
    
    # 提取标题
    title = extract_title(content)
    
    # 生成文件名
    filename = generate_filename(title, detected_type)
    
    # 确保目录存在
    category_dir = KNOWLEDGE_BASE / detected_type
    category_dir.mkdir(parents=True, exist_ok=True)
    
    # 写入文件
    archive_file = category_dir / filename
    archive_file.write_text(content, encoding='utf-8')
    
    # 更新 INDEX.md
    if config.get('auto_index', True):
        update_index(detected_type, filename, title)
    
    return {
        "status": "ok",
        "archived": True,
        "type": detected_type,
        "file": str(archive_file),
        "title": title
    }


def update_index(category: str, filename: str, title: str):
    """更新分类的 INDEX.md"""
    index_file = KNOWLEDGE_BASE / category / "INDEX.md"
    
    now = datetime.now().strftime('%Y-%m-%d %H:%M')
    new_entry = f"- [{title}]({filename}) - {now}\n"
    
    if index_file.exists():
        content = index_file.read_text(encoding='utf-8')
        # 在文件末尾添加（在最后一个 --- 之前）
        if '---' in content:
            parts = content.rsplit('---', 1)
            content = parts[0] + new_entry + '---\n' + parts[1]
        else:
            content += '\n' + new_entry
    else:
        content = f"# {category} 索引\n\n---\n\n{new_entry}\n---\n"
    
    index_file.write_text(content, encoding='utf-8')


def auto_archive(content: str, file_path: Optional[str] = None) -> Dict:
    """
    自动归档 API（供 Python 调用）
    
    Args:
        content: 文档内容
        file_path: 原始文件路径（可选）
        
    Returns:
        归档结果字典
    """
    config = load_config()
    
    if not config.get('enable_auto_archive', True):
        return {
            "status": "ok",
            "archived": False,
            "reason": "自动归档已禁用"
        }
    
    return archive_document(content, file_path, config=config)


def auto_scan_and_archive():
    """--auto 模式：扫描 knowledge_base 未索引文件并归档
    
    流程：
    1. 遍历 knowledge_base/ 下所有分类目录
    2. 检查 INDEX.md 是否包含每个 .md 文件
    3. 将缺失的文件补充到 INDEX.md
    4. 扫描 _memory_/ 根目录的孤立文档并尝试归档
    """
    print("=== 知识资产自动巡检 ===")
    print(f"知识库: {KNOWLEDGE_BASE}")
    print()
    
    if not KNOWLEDGE_BASE.exists():
        print(f"❌ 知识库不存在: {KNOWLEDGE_BASE}")
        return
    
    total_fixed = 0
    total_scanned = 0
    
    # 遍历每个分类目录
    for category_dir in sorted(KNOWLEDGE_BASE.iterdir()):
        if not category_dir.is_dir() or category_dir.name.startswith('.'):
            continue
        
        md_files = list(category_dir.glob("*.md"))
        md_files = [f for f in md_files if f.name != "INDEX.md"]
        total_scanned += len(md_files)
        
        if not md_files:
            continue
        
        # 加载 INDEX.md
        index_file = category_dir / "INDEX.md"
        indexed_names = set()
        if index_file.exists():
            index_content = index_file.read_text(encoding='utf-8')
            # 提取已索引的文件名
            for match in re.findall(r'\[([^\]]+)\]\(([^)]+)\)', index_content):
                indexed_names.add(match[1])  # 文件名
        
        # 找出未索引的文件
        missing = []
        for f in md_files:
            if f.name not in indexed_names:
                missing.append(f)
        
        if missing:
            print(f"📁 {category_dir.name}: {len(md_files)} 文件, {len(missing)} 未索引")
            # 补充到 INDEX.md
            for f in missing:
                title = f.stem.replace('_', ' ')
                # 尝试从文件内容提取标题
                try:
                    content = f.read_text(encoding='utf-8')
                    title_match = re.match(r'#\s+(.+)', content)
                    if title_match:
                        title = title_match.group(1).strip()
                except Exception:
                    pass
                
                now_str = datetime.now().strftime('%Y-%m-%d %H:%M')
                entry = f"- [{title}]({f.name}) - {now_str}\n"
                
                if index_file.exists():
                    content = index_file.read_text(encoding='utf-8')
                    if '---' in content:
                        parts = content.rsplit('---', 1)
                        content = parts[0] + entry + '---\n' + parts[1]
                    else:
                        content += '\n' + entry
                    index_file.write_text(content, encoding='utf-8')
                else:
                    header = f"# {category_dir.name} 索引\n\n---\n\n{entry}\n---\n"
                    index_file.write_text(header, encoding='utf-8')
                
                print(f"   ✅ 补索引: {f.name} → {title}")
                total_fixed += 1
        else:
            print(f"📁 {category_dir.name}: {len(md_files)} 文件, 全部已索引")
    
    print()
    print(f"=== 巡检完成 ===")
    print(f"  扫描: {total_scanned} 个文件")
    print(f"  修复: {total_fixed} 个缺失索引")


def main():
    """命令行入口"""
    # 记录运行时间到元监控
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from _meta_monitor import record_run
        record_run("auto_archive")
    except Exception:
        pass  # 元监控未初始化时忽略
    
    parser = argparse.ArgumentParser(description="CFA知识资产离线归档工具")
    parser.add_argument('--file', type=str, help='要归档的文件路径')
    parser.add_argument('--content', type=str, help='文档内容（直接传入）')
    parser.add_argument('--type', type=str, choices=list(CATEGORY_MAP.values()), 
                       help='手动指定分类类型')
    parser.add_argument('--dry-run', action='store_true', 
                       help='仅检测类型，不实际归档')
    parser.add_argument('--auto', action='store_true',
                       help='自动巡检模式：扫描未索引文件并补全')
    
    args = parser.parse_args()
    
    # --auto 模式：自动巡检
    if args.auto:
        auto_scan_and_archive()
        return
    
    # 读取内容
    content = ""
    file_path = args.file
    
    if args.file:
        file = Path(args.file)
        if not file.exists():
            print(f"❌ 文件不存在: {args.file}")
            sys.exit(1)
        content = file.read_text(encoding='utf-8')
    elif args.content:
        content = args.content
    else:
        print("❌ 请提供 --file 或 --content 参数")
        parser.print_help()
        sys.exit(1)
    
    # 检测类型
    detected_type = detect_document_type(content)
    print(f"📋 检测到文档类型: {detected_type or '未匹配'}")
    
    if args.dry_run:
        print("✅ 干运行完成（未实际归档）")
        return
    
    # 执行归档
    result = archive_document(content, file_path, detected_type=args.type)
    
    if result.get('archived'):
        print(f"✅ 归档成功!")
        print(f"   类型: {result['type']}")
        print(f"   文件: {result['file']}")
        print(f"   标题: {result['title']}")
    else:
        print(f"⚠️  归档失败: {result.get('reason', '未知原因')}")


if __name__ == '__main__':
    main()
