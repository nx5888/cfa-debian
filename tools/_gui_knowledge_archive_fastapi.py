#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CFA知识资产归档系统 - FastAPI后端API

提供知识资产归档的配置管理、自动触发、统计查询等API
"""

import json
import os
import re
import sys
from pathlib import Path
from datetime import datetime
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse

# 创建路由器
knowledge_archive_router = APIRouter(prefix="/api/knowledge-archive", tags=["知识资产归档"])

# P4.6: Agent客户端引用（双轨迁移，由_gui_server.py注入）
_agent_client_ref = None

def set_agent_client(client):
    """P4.6: 注入Agent客户端引用，启用双轨转发"""
    global _agent_client_ref
    _agent_client_ref = client

# 路径计算（打包/开发双模式）
def _get_base_dir():
    if getattr(sys, 'frozen', False):
        # 打包后：exe在 tools/dist/CFA-GUI/CFA-GUI.exe
        _exe_dir = Path(sys.executable).resolve().parent
        base = _exe_dir.parent.parent.parent  # _memory_/
        if not (base / "knowledge_base").exists():
            base = Path(r"D:\workspace\_memory_")
        return base
    else:
        return Path(__file__).resolve().parent.parent

BASE_DIR = _get_base_dir()
CONFIG_FILE = BASE_DIR / "tools" / "_memory_" / "config" / "knowledge_archive_config.json"
LOG_FILE = BASE_DIR / "tools" / "_memory_" / "logs" / "knowledge_archive.log"

# 默认配置
DEFAULT_CONFIG = {
    "enable_auto_archive": True,
    "enable_broadcast_trigger": True,
    "enable_metadata_check": True,
    "categories": {
        "designs": True, "plans": True, "reports": True, "summaries": True,
        "experiences": True, "guides": True, "analyses": True, "instances": True,
        "decisions": True, "rules": True, "documents": True, "archives": True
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
    '设计': 'designs', '规划': 'plans', '方案': 'designs',
    '报告': 'reports', '总结': 'summaries',
    '经验': 'experiences', '教训': 'experiences', 'Bug': 'experiences', '修复': 'experiences',
    '指引': 'guides', '教程': 'guides', '分析': 'analyses', '实例': 'instances',
    '决策': 'decisions',
    '铁律': 'rules', '原则': 'rules', '规定': 'rules', '规则': 'rules',
    '文档': 'documents', '说明': 'documents', '归档': 'archives'
}


def load_config():
    """加载配置"""
    if CONFIG_FILE.exists():
        with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    return DEFAULT_CONFIG.copy()


def save_config_data(config):
    """保存配置"""
    CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(CONFIG_FILE, 'w', encoding='utf-8') as f:
        json.dump(config, f, ensure_ascii=False, indent=2)


def detect_document_type(content: str, keywords: dict) -> str:
    """检测文档类型"""
    # 优先检查元数据头部(支持两种格式)
    
    # 格式1: YAML front matter (--- ... ---)
    metadata_match = re.match(r'---\n(.*?)\n---', content, re.DOTALL)
    if metadata_match:
        type_match = re.search(r'type:\s*["\']?(.*?)["\']?$', metadata_match.group(1), re.MULTILINE)
        if type_match:
            doc_type = type_match.group(1).strip()
            if doc_type in CATEGORY_MAP:
                return CATEGORY_MAP[doc_type]
    
    # 格式2: 引用块元数据 (> **标签**: ...)
    tags_match = re.search(r'>\s*\*\*标签\*\*[:：]\s*(.+)', content)
    if tags_match:
        tags = tags_match.group(1)
        # 检查标签中的关键词
        for doc_type, kw_str in keywords.items():
            kw_list = [k.strip() for k in kw_str.split(',')]
            for kw in kw_list:
                if kw.lower() in tags.lower():
                    return doc_type
    
    # 其次检查标题关键词匹配
    title_match = re.search(r'^# (.+)', content, re.MULTILINE)
    if title_match:
        title = title_match.group(1)
        for doc_type, kw_str in keywords.items():
            kw_list = [k.strip() for k in kw_str.split(',')]
            for kw in kw_list:
                if kw.lower() in title.lower():
                    return doc_type
    
    return None


def archive_document(file_path, content: str, doc_type: str, config: dict) -> Path:
    """执行归档"""
    # 使用frozen-aware路径
    base_dir = _get_base_dir()
    archive_path = base_dir / "knowledge_base"
    category_dir = archive_path / doc_type
    category_dir.mkdir(parents=True, exist_ok=True)
    
    # 生成文件名
    title_match = re.search(r'^# (.+)', content, re.MULTILINE)
    title = title_match.group(1) if title_match else "未命名文档"
    title = re.sub(r'[\\/:*?"<>|]', '', title)
    
    now = datetime.now()
    filename = f"{title}_{now.strftime('%Y%m%d_%H%M')}.md"
    filepath = category_dir / filename
    
    # 写入文件
    with open(filepath, 'w', encoding='utf-8') as f:
        f.write(content)
    
    # 记录日志
    log_archive(filepath, doc_type)
    
    return filepath


def log_archive(filepath: Path, doc_type: str):
    """记录归档日志"""
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    log_entry = f"[{timestamp}] 归档: {filepath.name} → {doc_type}/\n"
    
    with open(LOG_FILE, 'a', encoding='utf-8') as f:
        f.write(log_entry)


def register_knowledge_archive(app):
    """注册知识资产归档路由到FastAPI应用"""
    app.include_router(knowledge_archive_router)


# ═══════════════════════════════════════════════════════════
# API端点
# ═══════════════════════════════════════════════════════════

@knowledge_archive_router.get('/config')
async def get_config():
    """获取归档配置"""
    try:
        config = load_config()
        
        # 返回默认配置(供前端恢复默认使用)
        defaults = {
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
            }
        }
        
        return {
            "status": "ok", 
            "config": config,
            "defaults": defaults
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@knowledge_archive_router.post('/config')
async def save_config_endpoint(request: Request):
    """保存归档配置"""
    try:
        data = await request.json()
        save_config_data(data)
        return {"status": "ok", "message": "配置已保存"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@knowledge_archive_router.get('/stats')
async def get_stats():
    """P4.6: 获取归档统计（双轨: Agent优先 → 本地降级）"""
    # 双轨: Agent优先
    if _agent_client_ref and _agent_client_ref.connected:
        try:
            response = await _agent_client_ref.query("get_knowledge_stats")
            if "error" not in response:
                response["_dual_track"] = "agent"
                return response
        except Exception as e:
            pass  # 降级到本地
    
    # 本地降级
    try:
        base_dir = _get_base_dir()
        archive_path = base_dir / "knowledge_base"
        
        stats = {
            "total_files": 0,
            "today_files": 0,
            "categories_covered": 0,
            "month_growth": 0,
            "categories": {}
        }
        
        if archive_path.exists():
            today = datetime.now().strftime("%Y%m%d")
            this_month = datetime.now().strftime("%Y%m")
            
            for category_dir in archive_path.iterdir():
                if category_dir.is_dir() and category_dir.name != "templates":
                    files = list(category_dir.glob("*.md"))
                    stats["categories"][category_dir.name] = len(files)
                    stats["total_files"] += len(files)
                    
                    for f in files:
                        if today in f.name:
                            stats["today_files"] += 1
                        if this_month in f.name:
                            stats["month_growth"] += 1
            
            stats["categories_covered"] = len(stats["categories"])
        
        return {"status": "ok", "stats": stats, "_dual_track": "local"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@knowledge_archive_router.get('/logs')
async def get_logs():
    """获取归档日志"""
    try:
        if LOG_FILE.exists():
            with open(LOG_FILE, 'r', encoding='utf-8') as f:
                lines = f.readlines()
                return {"status": "ok", "logs": lines[-100:]}
        return {"status": "ok", "logs": []}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@knowledge_archive_router.post('/test')
async def test_archive(request: Request):
    """测试归档功能"""
    try:
        data = await request.json()
        content = data.get("content", "# 测试文档\n\n这是一个测试文档")
        
        config = load_config()
        detected_type = detect_document_type(content, config.get('keywords', {}))
        
        if not detected_type:
            return {"status": "ok", "archived": False, "reason": "未匹配到分类"}
        
        archive_file = archive_document(None, content, detected_type, config)
        
        return {
            "status": "ok",
            "archived": True,
            "type": detected_type,
            "file": str(archive_file)
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@knowledge_archive_router.post('/migrate')
async def migrate_history():
    """迁移历史文档"""
    try:
        return {"status": "ok", "message": "迁移功能开发中"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@knowledge_archive_router.post('/rebuild-index')
async def rebuild_index():
    """重建索引"""
    try:
        config = load_config()
        base_dir = _get_base_dir()
        archive_path = base_dir / "knowledge_base"
        
        # 简单重建:统计文件数
        total = sum(1 for _ in archive_path.rglob("*.md"))
        
        return {"status": "ok", "message": f"索引已重建,共{total}个文件"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@knowledge_archive_router.post('/detect')
async def detect_and_archive(request: Request):
    """检测文档并自动归档"""
    try:
        data = await request.json()
        file_path = data.get("file_path")
        content = data.get("content", "")
        
        config = load_config()
        detected_type = detect_document_type(content, config.get('keywords', {}))
        
        if not detected_type:
            return {"status": "ok", "archived": False, "reason": "未匹配到任何分类关键词"}
        
        archive_file = archive_document(file_path, content, detected_type, config)
        
        return {
            "status": "ok",
            "archived": True,
            "type": detected_type,
            "file": str(archive_file)
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@knowledge_archive_router.get("/read")
async def read_knowledge_file(category: str, file: str):
    """读取知识资产文件内容"""
    try:
        # 使用frozen-aware路径
        base_dir = _get_base_dir()
        archive_path = base_dir / "knowledge_base" / category
        file_path = archive_path / file
        
        # 检查文件是否存在（兼容归档用中文分类别名）
        if not file_path.exists():
            _cat_labels = {
                "分析": "analyses", "归档": "archives", "决策": "decisions",
                "设计": "designs", "文档": "documents", "演化记录": "evolution",
                "经验教训": "experiences", "指引": "guides", "实例": "instances",
                "手册": "manuals", "规划": "plans", "报告": "reports",
                "评审": "reviews", "规则": "rules", "总结": "summaries",
            }
            eng_cat = _cat_labels.get(category, category)
            if eng_cat != category:
                file_path = base_dir / "knowledge_base" / eng_cat / file
        
        # 读取文件内容
        content = file_path.read_text(encoding='utf-8')
        
        return {
            "status": "ok",
            "category": category,
            "file": file,
            "content": content
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@knowledge_archive_router.get("/list")
async def list_knowledge_assets():
    """列出所有知识资产(动态扫描)"""
    try:
        base_dir = _get_base_dir()
        archive_path = base_dir / "knowledge_base"
        
        # 调试日志
        import logging
        logger = logging.getLogger("CFA-GUI")
        logger.info(f"🔍 扫描知识库: {archive_path}")
        logger.info(f"   路径存在: {archive_path.exists()}")
        
        if not archive_path.exists():
            logger.warning(f"   ⚠️ 知识库目录不存在!")
            return {"status": "ok", "assets": [], "total": 0}
        
        assets = []
        
        # 扫描所有分类目录
        for category_dir in archive_path.iterdir():
            if not category_dir.is_dir():
                continue
            
            category = category_dir.name
            logger.info(f"   📁 扫描分类: {category}")
            
            # 扫描该分类下的所有MD文件
            for md_file in category_dir.glob("*.md"):
                if md_file.name == "INDEX.md":
                    continue
                try:
                    with open(md_file, 'r', encoding='utf-8', errors='replace') as f:
                        content = f.read(1000)
                    
                    # 提取标题（跳过BOM）
                    title_match = re.search(r'^# (.+)', content, re.MULTILINE)
                    title = title_match.group(1) if title_match else md_file.stem
                    
                    # 提取重要性
                    importance_match = re.search(r'>\s*\*\*重要性\*\*[:：]\s*(.+)', content)
                    importance = importance_match.group(1).strip() if importance_match else 'medium'
                    
                    # 提取标签
                    tags_match = re.search(r'>\s*\*\*标签\*\*[:：]\s*(.+)', content)
                    tags = tags_match.group(1).strip() if tags_match else ''
                    
                    # 提取摘要
                    summary_match = re.search(r'>\s*\*\*摘要\*\*[:：]\s*(.+)', content)
                    summary = summary_match.group(1).strip() if summary_match else ''
                    
                    # 分类中文标签
                    _cat_labels = {
                        "analyses": "分析", "analysis": "分析", "archives": "归档",
                        "cognitive_capsules": "认知胶囊", "decisions": "决策",
                        "designs": "设计", "documents": "文档", "evolution": "演化记录",
                        "experiences": "经验教训", "guides": "指引", "instances": "实例",
                        "manuals": "手册", "plans": "规划", "reports": "报告",
                        "reviews": "评审", "rules": "规则", "summaries": "总结",
                        "audit": "审计", "exports": "导出"
                    }
                    assets.append({
                        "category": category,
                        "label": _cat_labels.get(category, category),
                        "file": md_file.name,
                        "title": title,
                        "importance": importance,
                        "tags": tags,
                        "summary": summary,
                        "modified": md_file.stat().st_mtime
                    })
                except Exception as e:
                    logger.warning(f"      ⚠️ 读取失败: {e}")
                    continue
        
        logger.info(f"   ✅ 共扫描到 {len(assets)} 个知识资产")
        
        # 按修改时间倒序
        assets.sort(key=lambda x: x["modified"], reverse=True)
        
        return {
            "status": "ok",
            "assets": assets,
            "total": len(assets)
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

