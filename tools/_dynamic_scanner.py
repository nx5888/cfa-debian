#!/usr/bin/env python3
# encoding: utf-8
"""
_dynamic_scanner.py - CFA动态向量化源扫描引擎
==============================================

功能：
  1. 扫描目录，发现所有可向量化文件
  2. 智能分类（记忆/文档/技能/配置/代码）
  3. 支持多层级中文目录
  4. 并行扫描优化（大目录加速）

用法：
  from _dynamic_scanner import DynamicSourceScanner
  
  scanner = DynamicSourceScanner()
  files = scanner.scan_directory(Path("D:\\知识库"))
  categories = scanner.classify_sources(files)
"""

import os
import sys
from pathlib import Path
from typing import Dict, List, Optional
from concurrent.futures import ThreadPoolExecutor

# ═══ CFA 依赖自举 ═══
_deps = os.path.join(os.path.dirname(__file__), '..', 'deps_tools', '_bootstrap.py')
if os.path.exists(_deps):
    exec(open(_deps, encoding='utf-8').read())


class DynamicSourceScanner:
    """动态向量化源扫描器"""
    
    def __init__(self):
        # 支持的文件类型
        self.supported_extensions = {
            '.md': 'markdown',
            '.txt': 'text',
            '.py': 'code',
            '.js': 'code',
            '.ts': 'code',
            '.json': 'json',
            '.yaml': 'yaml',
            '.yml': 'yaml',
        }
        
        # 排除目录
        self.exclude_patterns = [
            'node_modules',
            '.git',
            '__pycache__',
            '.cache',
            'dist',
            'build',
            '.DS_Store',
            'Thumbs.db',
            '.backup',
            'backups',
            '_cache',
            '_archive',
        ]
    
    def scan_directory(self, dir_path: Path, recursive: bool = True) -> List[Dict]:
        """
        扫描目录，发现所有可向量化文件
        
        Args:
            dir_path: 目录路径
            recursive: 是否递归扫描子目录
            
        Returns:
            文件列表 [{"path": ..., "type": ..., "size": ...}]
        """
        if not dir_path.exists():
            return []
        
        if not dir_path.is_dir():
            return []
        
        files = []
        
        # 选择扫描迭代器
        if recursive:
            iterator = dir_path.rglob('*')
        else:
            iterator = dir_path.glob('*')
        
        # 扫描所有文件
        for file_path in iterator:
            # 跳过目录
            if not file_path.is_file():
                continue
            
            # 跳过排除目录
            if any(pat in file_path.parts for pat in self.exclude_patterns):
                continue
            
            # 检查文件扩展名
            suffix = file_path.suffix.lower()
            if suffix not in self.supported_extensions:
                continue
            
            try:
                stat = file_path.stat()
                files.append({
                    "path": str(file_path),
                    "relative_path": str(file_path.relative_to(dir_path)),
                    "type": self.supported_extensions[suffix],
                    "size": stat.st_size,
                    "mtime": stat.st_mtime,
                    "extension": suffix,
                })
            except Exception as e:
                # 跳过无法访问的文件
                continue
        
        return files
    
    def scan_directory_parallel(self, dir_path: Path, recursive: bool = True, max_workers: int = 4) -> List[Dict]:
        """
        并行扫描目录（优化大目录性能）
        
        Args:
            dir_path: 目录路径
            recursive: 是否递归
            max_workers: 最大线程数
            
        Returns:
            文件列表
        """
        if not dir_path.exists() or not dir_path.is_dir():
            return []
        
        def scan_single_file(file_path: Path) -> Optional[Dict]:
            """扫描单个文件"""
            try:
                # 跳过排除目录
                if any(pat in file_path.parts for pat in self.exclude_patterns):
                    return None
                
                # 检查扩展名
                suffix = file_path.suffix.lower()
                if suffix not in self.supported_extensions:
                    return None
                
                stat = file_path.stat()
                return {
                    "path": str(file_path),
                    "relative_path": str(file_path.relative_to(dir_path)),
                    "type": self.supported_extensions[suffix],
                    "size": stat.st_size,
                    "mtime": stat.st_mtime,
                    "extension": suffix,
                }
            except Exception:
                return None
        
        files = []
        
        # 收集所有文件路径
        if recursive:
            all_paths = [f for f in dir_path.rglob('*') if f.is_file()]
        else:
            all_paths = [f for f in dir_path.glob('*') if f.is_file()]
        
        # 并行处理
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            futures = [executor.submit(scan_single_file, f) for f in all_paths]
            for future in futures:
                result = future.result()
                if result:
                    files.append(result)
        
        return files
    
    def classify_sources(self, files: List[Dict]) -> Dict[str, List[Dict]]:
        """
        智能分类扫描到的文件
        
        分类规则：
        - memory: 记忆类 (MEMORY*, LEARNINGS*)
        - docs: 文档类 (DEVELOP, ARCHITECTURE)
        - skills: 技能类 (skills/*/SKILL.md)
        - config: 配置类 (*.json, *.yaml)
        - code: 代码类 (*.py, *.js)
        - other: 其他
        """
        categories = {
            "memory": [],
            "docs": [],
            "skills": [],
            "config": [],
            "code": [],
            "other": []
        }
        
        for file in files:
            path = file["path"].lower()
            relative = file["relative_path"].lower()
            
            # 记忆类
            if any(kw in path for kw in ['memory', 'learnings', '记忆', '经验']):
                categories["memory"].append(file)
            # 文档类
            elif any(kw in path for kw in ['develop', 'architecture', '设计', '架构', '文档']):
                categories["docs"].append(file)
            # 技能类
            elif 'skill' in path or '技能' in path:
                categories["skills"].append(file)
            # 配置类
            elif file["type"] in ["json", "yaml"]:
                categories["config"].append(file)
            # 代码类
            elif file["type"] == "code":
                categories["code"].append(file)
            # 其他
            else:
                categories["other"].append(file)
        
        return categories
    
    def get_parser_for_type(self, file_type: str) -> str:
        """根据文件类型获取解析器"""
        parser_map = {
            "markdown": "section_h2",
            "text": "text_block",
            "code": "code_block",
            "json": "json_doc",
            "yaml": "yaml_doc",
        }
        return parser_map.get(file_type, "text_block")
    
    def generate_source_config(self, file: Dict, base_dir: Path = None) -> Dict:
        """
        生成向量化源配置
        
        Args:
            file: 文件信息
            base_dir: 基础目录（用于生成相对路径）
            
        Returns:
            源配置字典
        """
        relative_path = file["relative_path"]
        file_type = file["type"]
        
        # 生成源ID
        source_id = f"dynamic:{relative_path}"
        
        # 获取目录名作为标签
        dir_name = os.path.dirname(relative_path) or "root"
        source_tag = f"import:{dir_name}"
        
        # 生成配置
        config = {
            "id": source_id,
            "path": file["path"],
            "enabled": True,
            "parser": self.get_parser_for_type(file_type),
            "source_tag": source_tag,
            "description": f"动态导入: {relative_path}",
            "imported_at": None,  # 调用者填充
            "file_size": file["size"],
            "file_type": file_type,
        }
        
        return config


if __name__ == "__main__":
    import argparse
    import json
    from datetime import datetime
    
    parser = argparse.ArgumentParser(description="CFA动态向量化源扫描器")
    parser.add_argument("directory", help="要扫描的目录")
    parser.add_argument("--recursive", action="store_true", help="递归扫描")
    parser.add_argument("--parallel", action="store_true", help="并行扫描")
    parser.add_argument("--classify", action="store_true", help="显示分类")
    parser.add_argument("--output", type=str, help="输出JSON文件")
    
    args = parser.parse_args()
    
    dir_path = Path(args.directory)
    if not dir_path.exists():
        print(f"❌ 目录不存在: {dir_path}")
        sys.exit(1)
    
    print(f"🔍 扫描目录: {dir_path}")
    print(f"   递归: {'是' if args.recursive else '否'}")
    print(f"   并行: {'是' if args.parallel else '否'}")
    print()
    
    scanner = DynamicSourceScanner()
    
    # 扫描
    if args.parallel:
        files = scanner.scan_directory_parallel(dir_path, args.recursive)
    else:
        files = scanner.scan_directory(dir_path, args.recursive)
    
    print(f"✅ 发现 {len(files)} 个文件\n")
    
    # 分类
    if args.classify:
        categories = scanner.classify_sources(files)
        print("📂 文件分类:")
        for category, cat_files in categories.items():
            if cat_files:
                print(f"   {category}: {len(cat_files)} 个文件")
        print()
    
    # 统计
    total_size = sum(f["size"] for f in files)
    print(f"📊 统计:")
    print(f"   总文件数: {len(files)}")
    print(f"   总大小: {total_size / 1024 / 1024:.2f} MB")
    print()
    
    # 输出
    if args.output:
        output = {
            "scan_time": datetime.now().isoformat(),
            "directory": str(dir_path),
            "files": files,
            "total_count": len(files),
            "total_size_mb": round(total_size / 1024 / 1024, 2),
        }
        
        if args.classify:
            output["categories"] = {k: len(v) for k, v in categories.items()}
        
        with open(args.output, 'w', encoding='utf-8') as f:
            json.dump(output, f, ensure_ascii=False, indent=2)
        
        print(f"💾 已保存到: {args.output}")
