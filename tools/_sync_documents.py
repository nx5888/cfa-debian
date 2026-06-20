#!/usr/bin/env python3
# encoding: utf-8
"""
_sync_documents.py - 独立子进程同步 documents 集合
==================================================
由懒同步调用，作为独立子进程运行，避免：
1. GIL 阻塞 FastAPI 事件循环
2. SQLite 锁争用

用法：
    python _sync_documents.py
"""

import sys
import os
import json
from pathlib import Path
from datetime import datetime

# ═══ CFA 依赖自举 ═══
_deps = os.path.join(os.path.dirname(__file__), '..', 'deps_tools', '_bootstrap.py')
if os.path.exists(_deps):
    exec(open(_deps, encoding='utf-8').read())

# BASE_DIR路径计算
if getattr(sys, 'frozen', False):
    _exe_dir = Path(sys.executable).resolve().parent
    BASE_DIR = _exe_dir.parent.parent.parent
    if not (BASE_DIR / "vector_db").exists():
        BASE_DIR = Path(r"D:\workspace\_memory_")
else:
    BASE_DIR = Path(__file__).parent.parent

CONFIG_FILE = BASE_DIR / "_vectorize_config.json"
# 集合分页熔断：最大 100 轮 × 1000 条/轮 = 10 万条，防 HNSW 损坏死循环
MAX_GET_BATCHES = 100


def log(msg: str):
    """日志输出"""
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    try:
        print(f"[{timestamp}] {msg}")
    except UnicodeEncodeError:
        import re
        clean_msg = re.sub(r'[\U00010000-\U0010ffff]', '', msg)
        print(f"[{timestamp}] {clean_msg}")


def sync_documents_collection():
    """同步 documents 集合（Markdown文件）"""
    try:
        sys.path.insert(0, str(BASE_DIR / 'deps_tools' / '_site'))
        from chromadb import PersistentClient
        
        client = PersistentClient(path=str(BASE_DIR / 'vector_db'))
        collection = client.get_or_create_collection("documents", metadata={"hnsw:space": "cosine"})
        
        # 加载配置
        with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
            config = json.load(f)
        
        enabled_sources = [s for s in config.get("sources", []) if s.get("enabled", True)]
        
        # 获取当前 documents 集合中的所有源（分页加载，防 HNSW 损坏 OOM）
        existing_data = {"metadatas": []}
        _offset = 0
        _batch_size = 1000
        _max_batches = MAX_GET_BATCHES
        _batch_count = 0
        while _batch_count < _max_batches:
            _batch = collection.get(limit=_batch_size, offset=_offset, include=['metadatas'])
            _batch_metas = _batch.get("metadatas", [])
            if not _batch_metas:
                break
            existing_data["metadatas"].extend(_batch_metas)
            _offset += len(_batch_metas)
            _batch_count += 1
            if len(_batch_metas) < _batch_size:
                break
        else:
            log(f"WARN documents 集合分页读取达到熔断上限 {_max_batches} 轮，数据可能不完整")

        existing_sources = set()
        for meta in existing_data.get('metadatas', []):
            if meta:
                existing_sources.add(meta.get('source', ''))
        
        added = 0
        updated = 0
        skipped = 0
        
        for source in enabled_sources:
            source_path = source.get('path', '')
            if not source_path:
                continue
            
            path = Path(source_path)
            if not path.is_absolute():
                path = BASE_DIR / source_path
            
            if not path.exists() or not path.is_file():
                continue
            
            # 只处理 Markdown/txt/json 文件
            if path.suffix.lower() not in ('.md', '.txt', '.json'):
                continue
            
            str_path = str(path)
            file_mtime = path.stat().st_mtime
            
            try:
                with open(path, 'r', encoding='utf-8') as f:
                    content = f.read()
                
                if not content.strip():
                    skipped += 1
                    continue
                
                # 检查是否已存在且未变化
                needs_update = True
                if str_path in existing_sources:
                    for meta in existing_data['metadatas']:
                        if meta and meta.get('source') == str_path:
                            indexed_at = meta.get('indexed_at', '')
                            if indexed_at:
                                try:
                                    indexed_time = datetime.fromisoformat(indexed_at).timestamp()
                                    if file_mtime <= indexed_time:
                                        needs_update = False
                                        skipped += 1
                                except:
                                    pass
                            break
                
                if not needs_update:
                    continue
                
                if str_path in existing_sources:
                    updated += 1
                else:
                    added += 1
                
                # 写入/更新
                collection.upsert(
                    documents=[content[:10000]],
                    metadatas=[{
                        "source": str_path,
                        "indexed_at": datetime.now().isoformat(),
                        "file_size": path.stat().st_size
                    }],
                    ids=[str_path]
                )
                
            except Exception as e:
                log(f'  ⚠️ 处理失败: {path.name}: {e}')
                skipped += 1
        
        log(f'✅ documents 集合更新完成: 新增{added}, 更新{updated}, 跳过{skipped}')
        return added + updated
        
    except Exception as e:
        log(f'❌ documents 集合更新失败: {e}')
        return 0


def main():
    # 记录运行时间到元监控
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from _meta_monitor import record_run
        record_run("sync_documents")
    except Exception:
        pass  # 元监控未初始化时忽略
    
    log("🚀 开始同步 documents 集合...")
    result = sync_documents_collection()
    if result > 0:
        log(f"✅ 完成，处理了 {result} 个文件")
        sys.exit(0)
    else:
        log("ℹ️ 无需更新")
        sys.exit(0)


if __name__ == "__main__":
    main()
