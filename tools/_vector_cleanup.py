#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
_vector_cleanup.py — 向量库定向清理工具
========================================
清除量化相关的过期/测试向量，保留CFA核心知识。
"""

from pathlib import Path

VECTOR_DB = Path(__file__).resolve().parent.parent / "vector_db"

QUANT_PATTERNS = [
    "rts_", "arbitration", "signal_", "quant", "trade",
    "BUY", "SELL", "stock", "股票", "量化", "行情",
    "import:root",  # 旧导入格式
]


def get_client():
    """复用 cnx_chroma 全局单例，避免 'Chroma already exists with different settings'"""
    from cnx_chroma import get_client as _original
    return _original()


def scan_quant_vectors(collection_name: str = "cfa_memory") -> list:
    """扫描量化相关向量（分页获取，避免 ChromaDB limit 截断）"""
    client = get_client()
    coll = client.get_or_create_collection(name=collection_name)
    
    quant_ids = []
    offset = 0
    while True:
        batch = coll.get(limit=10000, offset=offset, include=['metadatas', 'documents'])
        ids = batch.get('ids', [])
        if not ids:
            break
        metas = batch.get('metadatas', []) or []
        docs = batch.get('documents', []) or []
        for vid, meta, doc in zip(ids, metas, docs):
            if not meta:
                continue
            text = (str(doc) + str(meta)).lower()
            if any(p.lower() in text for p in QUANT_PATTERNS):
                quant_ids.append({
                    'id': vid,
                    'source': meta.get('source', '?'),
                    'preview': str(doc)[:80]
                })
        offset += len(ids)
        if len(ids) < 10000:
            break
    
    return quant_ids


def cleanup_quant_vectors(collection_name: str = "cfa_memory", dry_run: bool = True) -> dict:
    """清理量化相关向量（保护RTS生产数据：forget_level=0 且 protected=True 的不删除）"""
    client = get_client()
    coll = client.get_or_create_collection(name=collection_name)
    
    quant_ids = scan_quant_vectors(collection_name)
    # Filter: skip protected RTS production data
    ids_to_remove = []
    skipped = 0
    for q in quant_ids:
        pid = q.get('id', '')
        # Get metadata for this specific ID to check protection
        try:
            entry = coll.get(ids=[pid], include=['metadatas'])
            if entry and entry.get('metadatas') and len(entry['metadatas']) > 0:
                meta = entry['metadatas'][0] or {}
                if meta.get('protected') or meta.get('category') == 'rts_production':
                    skipped += 1
                    continue
        except Exception:
            pass
        ids_to_remove.append(pid)
    
    if not dry_run and ids_to_remove:
        coll.delete(ids=ids_to_remove)
    
    return {
        'total_vectors': coll.count(),
        'quant_vectors': len(quant_ids),
        'protected_skipped': skipped,
        'removed': 0 if dry_run else len(ids_to_remove),
        'dry_run': dry_run,
        'samples': quant_ids[:5]
    }


def count_rts_collection() -> dict:
    """统计 rts_memory 合集向量数（不扫描内容）"""
    client = get_client()
    try:
        coll = client.get_collection("rts_memory")
        cnt = coll.count()
        return {"collection": "rts_memory", "count": cnt, "exists": True}
    except Exception:
        return {"collection": "rts_memory", "count": 0, "exists": False}


def clear_rts_collection(dry_run: bool = True) -> dict:
    """清空整个 rts_memory 合集（删除重建）"""
    client = get_client()
    cnt = 0
    try:
        coll = client.get_collection("rts_memory")
        cnt = coll.count()
        if not dry_run:
            client.delete_collection("rts_memory")
            client.get_or_create_collection("rts_memory")
    except Exception:
        pass
    return {
        "collection": "rts_memory",
        "removed": 0 if dry_run else cnt,
        "dry_run": dry_run
    }


if __name__ == "__main__":
    import json, sys
    dry = '--commit' not in sys.argv
    if '--rts' in sys.argv:
        result = clear_rts_collection(dry_run=dry)
    else:
        result = cleanup_quant_vectors(dry_run=dry)
    result["rts_stats"] = count_rts_collection()
    print(json.dumps(result, ensure_ascii=False, indent=2))
