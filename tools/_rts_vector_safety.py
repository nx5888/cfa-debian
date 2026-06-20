"""
_rts_vector_safety.py — RTS向量数据安全保护模块
P2实施：回收站机制 + 存量回填 + 容量熔断 + ID隔离
"""
import time, logging, json
from typing import List, Dict, Optional
from pathlib import Path

logger = logging.getLogger("CFA-RTS-VectorSafety")

# 回收站配置
RECYCLE_COLLECTION = "rts_recycle_bin"
RECYCLE_MAX_SIZE = 100000      # 回收站最大条目数
RECYCLE_TTL_DAYS = 7           # 回收站保留天数
RECYCLE_MELTDOWN_RATIO = 0.8   # 80%触发告警

# 保护元数据
PROTECTED_META = {
    "protected": True,
    "forget_level": 0,
    "category": "rts_production",
    "env": "production"
}

def get_chroma():
    """复用 cnx_chroma 全局单例，避免 'Chroma already exists with different settings'"""
    from cnx_chroma import get_client as _cnx_get_client
    return _cnx_get_client()


def create_recycle_bin() -> dict:
    """创建/初始化回收站集合"""
    client = get_chroma()
    try:
        coll = client.get_or_create_collection(name=RECYCLE_COLLECTION)
        return {"ok": True, "collection": RECYCLE_COLLECTION, "count": coll.count()}
    except Exception as e:
        return {"ok": False, "error": str(e)}


def check_recycle_health() -> dict:
    """检查回收站容量健康状态"""
    client = get_chroma()
    try:
        coll = client.get_or_create_collection(name=RECYCLE_COLLECTION)
        count = coll.count()
        ratio = count / RECYCLE_MAX_SIZE if RECYCLE_MAX_SIZE > 0 else 0
        status = "healthy"
        if ratio >= 0.95:
            status = "meltdown"
        elif ratio >= RECYCLE_MELTDOWN_RATIO:
            status = "warning"
        return {"ok": True, "count": count, "max": RECYCLE_MAX_SIZE, "ratio": round(ratio, 3), "status": status}
    except Exception as e:
        return {"ok": False, "error": str(e)}


def move_to_recycle_bin(ids: List[str], source_collection: str = "cfa_memory", reason: str = "manual_cleanup") -> dict:
    """将向量移入回收站（软删除），带容量熔断"""
    client = get_chroma()
    health = check_recycle_health()
    if health.get("status") == "meltdown":
        return {"ok": False, "error": "回收站容量熔断(>=95%)，拒绝写入", "health": health}
    
    try:
        src = client.get_or_create_collection(name=source_collection)
        dst = client.get_or_create_collection(name=RECYCLE_COLLECTION)
        
        # 获取要移动的向量数据
        data = src.get(ids=ids, include=['embeddings', 'metadatas', 'documents'])
        if not data or not data.get('ids'):
            return {"ok": False, "error": "未找到指定向量", "ids": ids[:5]}
        
        # 生成回收站ID（避免冲突）
        ts = int(time.time() * 1000)
        recycle_ids = [f"recycle_{original_id}_{ts}" for original_id in data['ids']]
        
        # 添加回收元数据
        recycle_metas = []
        for i, meta in enumerate(data.get('metadatas', [{}] * len(data['ids']))):
            rm = dict(meta or {})
            rm.update({
                "recycled_at": time.time(),
                "recycled_from": source_collection,
                "recycled_reason": reason,
                "original_id": data['ids'][i],
                "forget_level": 4  # L4: 候选删除
            })
            recycle_metas.append(rm)
        
        # 写入回收站
        dst.add(
            ids=recycle_ids,
            embeddings=data.get('embeddings', []),
            metadatas=recycle_metas,
            documents=data.get('documents', [])
        )
        
        # 从源集合删除
        src.delete(ids=ids)
        
        new_count = dst.count()
        logger.info(f"回收站: {len(ids)}条移入 (total={new_count})")
        return {
            "ok": True, 
            "moved": len(ids),
            "recycle_count": new_count,
            "recycle_ids": recycle_ids[:5],
            "health": check_recycle_health()
        }
    except Exception as e:
        logger.error(f"回收站写入失败: {e}")
        return {"ok": False, "error": str(e)}


def restore_from_recycle(original_ids: List[str], target_collection: str = "cfa_memory") -> dict:
    """从回收站恢复向量"""
    client = get_chroma()
    try:
        recycle = client.get_or_create_collection(name=RECYCLE_COLLECTION)
        target = client.get_or_create_collection(name=target_collection)
        
        # 查找回收站中匹配original_id的条目
        all_data = recycle.get(limit=RECYCLE_MAX_SIZE, include=['metadatas', 'embeddings', 'documents'])
        restored = 0
        restore_ids = []
        
        for i, meta in enumerate(all_data.get('metadatas', [])):
            if not meta:
                continue
            if meta.get('original_id') in original_ids:
                rid = all_data['ids'][i]
                restore_ids.append(rid)
                
                # 恢复原始元数据（去除回收标记）
                restored_meta = {k: v for k, v in meta.items() 
                               if k not in ('recycled_at', 'recycled_from', 'recycled_reason', 'original_id')}
                restored_meta['forget_level'] = 0
                restored_meta['restored_at'] = time.time()
                
                # 使用原始ID恢复（带时间戳避免冲突）
                ts = int(time.time() * 1000)
                new_id = f"restore_{meta.get('original_id', rid)}_{ts}"
                
                target.add(
                    ids=[new_id],
                    embeddings=[all_data['embeddings'][i]] if all_data.get('embeddings') else None,
                    metadatas=[restored_meta],
                    documents=[all_data['documents'][i]] if all_data.get('documents') else None
                )
                restored += 1
        
        if restore_ids:
            recycle.delete(ids=restore_ids)
        
        return {"ok": True, "restored": restored, "recycle_remaining": recycle.count()}
    except Exception as e:
        return {"ok": False, "error": str(e)}


def backfill_protection(source_collection: str = "cfa_memory", dry_run: bool = True, batch_size: int = 200) -> dict:
    """回填：为已有RTS向量添加protected元数据（批量优化版）"""
    client = get_chroma()
    try:
        coll = client.get_or_create_collection(name=source_collection)
        all_data = coll.get(limit=20000, include=['metadatas'])
        
        # 第一阶段：识别需要保护的向量
        batch_ids = []
        batch_metas = []
        updated = 0
        skipped = 0
        samples = []
        
        for i, (vid, meta) in enumerate(zip(all_data.get('ids', []), all_data.get('metadatas', []))):
            if not vid or not meta:
                continue
            
            # 检查是否为RTS数据
            is_rts = (vid.startswith('rts_sig_') or 
                     (isinstance(meta, dict) and (
                         meta.get('category') == 'rts_production' or
                         'arbitration' in str(meta).lower() or
                         'signal' in str(meta).lower()
                     )))
            
            if not is_rts:
                continue
            
            if meta.get('protected'):
                skipped += 1
                continue
            
            new_meta = dict(meta)
            new_meta.update(PROTECTED_META)
            new_meta['backfilled_at'] = time.time()
            
            batch_ids.append(vid)
            batch_metas.append(new_meta)
            updated += 1
            
            if len(samples) < 5:
                samples.append({"id": vid[:50], "old_meta": {k: str(v)[:30] for k, v in (meta or {}).items() if k in ('symbol', 'direction', 'level')}})
        
        # 第二阶段：批量写入
        if not dry_run and batch_ids:
            for start in range(0, len(batch_ids), batch_size):
                end = min(start + batch_size, len(batch_ids))
                chunk_ids = batch_ids[start:end]
                chunk_metas = batch_metas[start:end]
                coll.update(ids=chunk_ids, metadatas=chunk_metas)
                if (start // batch_size) % 5 == 0:
                    logger.info(f"回填进度: {end}/{len(batch_ids)} ({100*end//len(batch_ids)}%)")
        
        return {
            "ok": True,
            "dry_run": dry_run,
            "total_scanned": len(all_data.get('ids', [])),
            "rts_found": updated + skipped,
            "newly_protected": updated,
            "already_protected": skipped,
            "batch_count": max(1, (updated + batch_size - 1) // batch_size) if not dry_run and updated > 0 else 0,
            "samples": samples
        }
    except Exception as e:
        return {"ok": False, "error": str(e)}


def cleanup_with_protection(dry_run: bool = True) -> dict:
    """安全清理：配合_vector_cleanup，增加保护过滤"""
    from _vector_cleanup import scan_quant_vectors
    client = get_chroma()
    coll = client.get_or_create_collection(name="cfa_memory")
    
    quant_items = scan_quant_vectors()
    ids_to_remove = []
    protected_skipped = 0
    
    for item in quant_items:
        pid = item['id']
        try:
            entry = coll.get(ids=[pid], include=['metadatas'])
            if entry and entry.get('metadatas') and len(entry['metadatas']) > 0:
                meta = entry['metadatas'][0] or {}
                if meta.get('protected') or meta.get('category') == 'rts_production':
                    protected_skipped += 1
                    continue
        except Exception:
            pass
        ids_to_remove.append(pid)
    
    if not dry_run and ids_to_remove:
        # 先移入回收站
        move_to_recycle_bin(ids_to_remove, reason="quant_cleanup")
    
    return {
        "total_vectors": coll.count(),
        "quant_matched": len(quant_items),
        "protected_skipped": protected_skipped,
        "would_remove": len(ids_to_remove),
        "dry_run": dry_run,
        "recycle_health": check_recycle_health()
    }


if __name__ == "__main__":
    import sys
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    dry = "--commit" not in sys.argv
    
    if cmd == "create-recycle":
        print(json.dumps(create_recycle_bin(), ensure_ascii=False, indent=2))
    elif cmd == "health":
        print(json.dumps(check_recycle_health(), ensure_ascii=False, indent=2))
    elif cmd == "backfill":
        print(json.dumps(backfill_protection(dry_run=dry), ensure_ascii=False, indent=2))
    elif cmd == "cleanup":
        print(json.dumps(cleanup_with_protection(dry_run=dry), ensure_ascii=False, indent=2))
    else:
        print(json.dumps({
            "recycle": check_recycle_health(),
            "note": "usage: create-recycle | health | backfill [--commit] | cleanup [--commit]"
        }, ensure_ascii=False, indent=2))
