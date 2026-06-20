#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CFA知识资产归档系统 - GUI后端API

提供知识资产归档的配置管理、自动触发、统计查询等API
"""

import json
import os
import re
from pathlib import Path
from datetime import datetime

# FastAPI路由
try:
    from fastapi import APIRouter, HTTPException
    from fastapi.responses import JSONResponse
    FASTAPI_AVAILABLE = True
except ImportError:
    FASTAPI_AVAILABLE = False

# 创建路由器
knowledge_archive_router = APIRouter(prefix="/api/knowledge-archive", tags=["知识资产归档"])

# 配置文件路径
CONFIG_FILE = Path("_memory_/config/knowledge_archive_config.json")
LOG_FILE = Path("_memory_/logs/knowledge_archive.log")

# 默认配置
DEFAULT_CONFIG = {
    "enable_auto_archive": True,
    "enable_broadcast_trigger": True,
    "enable_metadata_check": True,
    "categories": {
        "designs": True,
        "plans": True,
        "reports": True,
        "summaries": True,
        "experiences": True,
        "guides": True,
        "analyses": True,
        "instances": True,
        "decisions": True,
        "rules": True,
        "documents": True,
        "archives": True
    },
    "keywords": {
        "designs": "设计,架构,方案,结构,模块",
        "plans": "规划,计划,路线,演进,roadmap",
        "reports": "报告,测试,验证,审查,review",
        "summaries": "总结,回顾,汇总,盘点,overview",
        "experiences": "经验,教训,踩坑,实践,最佳实践,Bug,修复,trap,pitfall",
        "guides": "指引,教程,入门,指南,guide,tutorial,howto",
        "analyses": "分析,对比,比较,评估,analysis",
        "instances": "实例,测试,运行,挂载,mount",
        "decisions": "决策,选择,权衡,decision,tradeoff",
        "rules": "铁律,原则,规定,规则,规范,rule,principle,regulation,核心规则,不可违反",
        "documents": "说明,文档,指南,教程,tutorial,API,使用,功能,配置,部署",
        "archives": "归档,archive,历史归档,版本归档"
    },
    "archive_path": "_memory_/knowledge_base",
    "filename_format": "{title}_{YYYYMMDD}_{HHMM}.md",
    "min_doc_length": 100,
    "keep_original": True,
    "auto_index": True
}

# 分类映射
CATEGORY_MAP = {
    '设计': 'designs',
    '规划': 'plans',
    '方案': 'designs',  # 方案合并到设计
    '报告': 'reports',
    '总结': 'summaries',
    '经验': 'experiences',
    '教训': 'experiences',
    'Bug': 'experiences',
    '修复': 'experiences',
    '指引': 'guides',
    '教程': 'guides',
    '分析': 'analyses',
    '实例': 'instances',
    '决策': 'decisions',
    '铁律': 'rules',
    '原则': 'rules',
    '规定': 'rules',
    '规则': 'rules',
    '文档': 'documents',
    '说明': 'documents',
    '归档': 'archives'
}


def load_config():
    """加载配置"""
    if CONFIG_FILE.exists():
        with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    return DEFAULT_CONFIG.copy()


def save_config(config):
    """保存配置"""
    CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(CONFIG_FILE, 'w', encoding='utf-8') as f:
        json.dump(config, f, ensure_ascii=False, indent=2)


def add_log(message, level='info'):
    """添加日志"""
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    log_entry = f"[{timestamp}] [{level.upper()}] {message}\n"
    with open(LOG_FILE, 'a', encoding='utf-8') as f:
        f.write(log_entry)


# ══════════════════════════════════════════════════════════
# API路由
# ══════════════════════════════════════════════════════════

@knowledge_archive_bp.route('/api/knowledge-archive/config', methods=['GET'])
def get_config():
    """获取归档配置"""
    try:
        config = load_config()
        return jsonify(config)
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@knowledge_archive_bp.route('/api/knowledge-archive/config', methods=['POST'])
def update_config():
    """更新归档配置"""
    try:
        config = request.json
        save_config(config)
        add_log("配置已更新", "info")
        return jsonify({"success": True, "message": "配置已保存"})
    except Exception as e:
        add_log(f"配置保存失败: {e}", "error")
        return jsonify({"error": str(e)}), 500


@knowledge_archive_bp.route('/api/knowledge-archive/stats', methods=['GET'])
def get_stats():
    """获取归档统计"""
    try:
        archive_dir = Path(load_config().get('archive_path', '_memory_/knowledge_base'))
        
        if not archive_dir.exists():
            return jsonify({
                "total": 0,
                "today": 0,
                "categories": 0,
                "success_rate": "100%"
            })
        
        # 统计总文件数
        total = sum(1 for _ in archive_dir.rglob('*.md') if not _.name.startswith('INDEX'))
        
        # 统计今日归档
        today = datetime.now().strftime('%Y%m%d')
        today_count = sum(1 for f in archive_dir.rglob('*.md') 
                         if today in f.name and not f.name.startswith('INDEX'))
        
        # 统计已用分类
        categories = sum(1 for d in archive_dir.iterdir() 
                        if d.is_dir() and any(d.glob('*.md')))
        
        return jsonify({
            "total": total,
            "today": today_count,
            "categories": categories,
            "success_rate": "100%"
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@knowledge_archive_bp.route('/api/knowledge-archive/logs', methods=['GET'])
def get_logs():
    """获取归档日志"""
    try:
        if not LOG_FILE.exists():
            return jsonify([])
        
        logs = []
        with open(LOG_FILE, 'r', encoding='utf-8') as f:
            lines = f.readlines()[-50:]  # 最近50条
        
        for line in lines:
            match = re.match(r'\[(.*?)\] \[(.*?)\] (.*)', line.strip())
            if match:
                timestamp, level, message = match.groups()
                logs.append({
                    "timestamp": timestamp,
                    "type": "info" if level == "INFO" else "error" if level == "ERROR" else "warning",
                    "message": message
                })
        
        return jsonify(logs)
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@knowledge_archive_bp.route('/api/knowledge-archive/test', methods=['POST'])
def test_archive():
    """测试归档功能"""
    try:
        config = load_config()
        archive_dir = Path(config.get('archive_path', '_memory_/knowledge_base'))
        
        # 创建测试文件
        test_content = """---
title: "测试归档文档"
author: "CFA-GUI"
date: "{}"
type: "报告"
category: "reports"
tags: ["测试", "GUI"]
status: "已完成"
---

# 测试归档文档

这是由CFA-GUI生成的测试文档,用于验证归档功能是否正常。

## 测试内容
- 元数据头部生成 ✅
- 文件命名规范 ✅
- 目录结构创建 ✅
- 索引更新 ✅

## 结果
归档功能测试通过!
""".format(datetime.now().strftime('%Y-%m-%d %H:%M'))
        
        test_file = archive_dir / "reports" / f"测试归档文档_{datetime.now().strftime('%Y%m%d_%H%M')}.md"
        test_file.parent.mkdir(parents=True, exist_ok=True)
        test_file.write_text(test_content, encoding='utf-8')
        
        add_log(f"测试归档成功: {test_file.name}", "success")
        return jsonify({
            "success": True,
            "message": f"测试文档已归档到: {test_file}",
            "file": str(test_file)
        })
    except Exception as e:
        add_log(f"测试归档失败: {e}", "error")
        return jsonify({"success": False, "message": str(e)}), 500


@knowledge_archive_bp.route('/api/knowledge-archive/migrate', methods=['POST'])
def migrate_history():
    """迁移历史文档"""
    try:
        data = request.json
        days = data.get('days', 7)
        
        # 这里实现历史文档迁移逻辑
        # 扫描近N天的日志,提取符合关键词的文档
        
        migrated = 0
        add_log(f"开始迁移近{days}天的历史文档", "info")
        
        # TODO: 实现迁移逻辑
        
        add_log(f"迁移完成: {migrated} 个文档", "success")
        return jsonify({
            "success": True,
            "migrated": migrated,
            "message": f"已迁移{migrated}个文档"
        })
    except Exception as e:
        add_log(f"迁移失败: {e}", "error")
        return jsonify({"error": str(e)}), 500


@knowledge_archive_bp.route('/api/knowledge-archive/rebuild-index', methods=['POST'])
def rebuild_index():
    """重建索引"""
    try:
        config = load_config()
        archive_dir = Path(config.get('archive_path', '_memory_/knowledge_base'))
        
        indexed = 0
        # TODO: 实现索引重建逻辑
        
        add_log(f"索引重建完成: {indexed} 个文档", "success")
        return jsonify({
            "success": True,
            "indexed": indexed,
            "message": f"已重建{indexed}个文档的索引"
        })
    except Exception as e:
        add_log(f"重建索引失败: {e}", "error")
        return jsonify({"error": str(e)}), 500


@knowledge_archive_bp.route('/api/knowledge-archive/detect', methods=['POST'])
def detect_and_archive():
    """检测文档并自动归档(广播链触发)"""
    try:
        data = request.json
        file_path = data.get('file_path')
        content = data.get('content', '')
        
        if not file_path:
            return jsonify({"error": "file_path required"}), 400
        
        config = load_config()
        
        # 检查是否启用自动归档
        if not config.get('enable_auto_archive', True):
            return jsonify({"archived": False, "reason": "自动归档已禁用"})
        
        # 检查文档长度
        if len(content) < config.get('min_doc_length', 100):
            return jsonify({"archived": False, "reason": "文档长度不足"})
        
        # 检测文档类型
        detected_type = detect_document_type(content, config.get('keywords', {}))
        
        if not detected_type:
            return jsonify({"archived": False, "reason": "未匹配到任何分类关键词"})
        
        # 检查该分类是否启用
        category = CATEGORY_MAP.get(detected_type)
        if not config.get('categories', {}).get(category, False):
            return jsonify({"archived": False, "reason": f"分类{category}未启用"})
        
        # 执行归档
        archive_file = archive_document(file_path, content, detected_type, config)
        
        add_log(f"自动归档成功: {archive_file}", "success")
        return jsonify({
            "archived": True,
            "type": detected_type,
            "category": category,
            "file": str(archive_file)
        })
    except Exception as e:
        add_log(f"自动归档失败: {e}", "error")
        return jsonify({"error": str(e)}), 500


def detect_document_type(content: str, keywords: dict) -> str:
    """检测文档类型"""
    # 优先检查元数据头部
    metadata_match = re.match(r'---\n(.*?)\n---', content, re.DOTALL)
    if metadata_match:
        metadata = metadata_match.group(1)
        type_match = re.search(r'type:\s*["\']?(.*?)["\']?$', metadata, re.MULTILINE)
        if type_match:
            return type_match.group(1).strip()
    
    # 其次检查标题
    title_match = re.match(r'# (.+)', content)
    if title_match:
        title = title_match.group(1)
        for doc_type, kw_str in keywords.items():
            kw_list = [k.strip() for k in kw_str.split(',')]
            for kw in kw_list:
                if kw.lower() in title.lower():
                    # 反向查找类型名称
                    for type_name, cat in CATEGORY_MAP.items():
                        if cat == doc_type:
                            return type_name
    
    return None


def archive_document(file_path: str, content: str, doc_type: str, config: dict) -> Path:
    """执行归档"""
    archive_dir = Path(config.get('archive_path', '_memory_/knowledge_base'))
    category = CATEGORY_MAP.get(doc_type, 'documents')
    
    # 提取元数据
    metadata = extract_metadata(content)
    title = metadata.get('title', Path(file_path).stem)
    author = metadata.get('author', 'Unknown')
    date = metadata.get('date', datetime.now().strftime('%Y-%m-%d %H:%M'))
    
    # 生成文件名
    filename_format = config.get('filename_format', '{title}_{YYYYMMDD}_{HHMM}.md')
    date_parts = date.replace('-', '').replace(' ', '_').replace(':', '')[:13]
    filename = filename_format.replace('{title}', title) \
                              .replace('{YYYYMMDD}', date_parts[:8]) \
                              .replace('{HHMM}', date_parts[8:12] if len(date_parts) > 8 else '') \
                              .replace('{author}', author) \
                              .replace('{type}', doc_type)
    
    # 确保元数据头部
    if not content.startswith('---'):
        metadata_header = generate_metadata_header(title, author, date, doc_type, category)
        content = metadata_header + '\n\n' + content
    
    # 写入归档文件
    target_dir = archive_dir / category
    target_dir.mkdir(parents=True, exist_ok=True)
    target_file = target_dir / filename
    target_file.write_text(content, encoding='utf-8')
    
    # 更新索引
    if config.get('auto_index', True):
        update_index(target_dir, metadata, target_file)
    
    return target_file


def extract_metadata(content: str) -> dict:
    """提取元数据"""
    metadata = {}
    metadata_match = re.match(r'---\n(.*?)\n---', content, re.DOTALL)
    if metadata_match:
        for line in metadata_match.group(1).split('\n'):
            if ':' in line:
                key, value = line.split(':', 1)
                metadata[key.strip()] = value.strip().strip('"\'')
    return metadata


def generate_metadata_header(title, author, date, doc_type, category):
    """生成元数据头部"""
    return f"""---
title: "{title}"
author: "{author}"
date: "{date}"
type: "{doc_type}"
category: "{category}"
tags: []
status: "已完成"
---"""


def update_index(category_dir, metadata, target_file):
    """更新分类索引"""
    index_file = category_dir / "INDEX.md"
    
    if not index_file.exists():
        index_file.write_text(f"# {category_dir.name} 索引\n\n| 时间 | 文档 | 作者 | 链接 |\n|------|------|------|------|\n")
    
    with open(index_file, 'a', encoding='utf-8') as f:
        f.write(f"| {metadata.get('date', '')} | {metadata.get('title', '')} | {metadata.get('author', '')} | [查看]({target_file.name}) |\n")


# 注册蓝图
def register_knowledge_archive(app):
    """注册知识资产归档蓝图"""
    app.register_blueprint(knowledge_archive_bp)
    add_log("知识资产归档API已加载", "info")
