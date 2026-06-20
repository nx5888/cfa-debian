#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
l4_buffer_manager.py - L4杂物库管理工具
========================================
功能：
1. 迁移低评分文档到L4杂物库
2. 30天无访问自动清理
3. 评分>70分升回主库
4. 更新KEYWORD_INDEX支持L4检索

用法：
  python l4_buffer_manager.py scan        # 扫描可迁移文档
  python l4_buffer_manager.py migrate     # 执行迁移
  python l4_buffer_manager.py cleanup     # 清理过期文档
  python l4_buffer_manager.py promote     # 提升高评分文档
"""
import json
import os
import shutil
from pathlib import Path
from datetime import datetime, timedelta

MEMORY_DIR = Path(__file__).parent.parent
L4_BUFFER = MEMORY_DIR / "L4_BUFFER"
BUFFER_INDEX = MEMORY_DIR / "_cache" / "buffer_index.json"
CONFIG_FILE = MEMORY_DIR / "_vectorize_config.json"

def load_buffer_index():
    """加载杂物库索引"""
    if BUFFER_INDEX.exists():
        with open(BUFFER_INDEX, 'r', encoding='utf-8') as f:
            return json.load(f)
    return {"_meta": {"version": 1}, "collections": {}, "cleanup_policy": {}}

def save_buffer_index(index):
    """保存杂物库索引"""
    BUFFER_INDEX.parent.mkdir(parents=True, exist_ok=True)
    with open(BUFFER_INDEX, 'w', encoding='utf-8') as f:
        json.dump(index, f, ensure_ascii=False, indent=2)

def scan_migratable():
    """扫描可迁移到L4的文档"""
    print("[SCAN] 扫描可迁移文档...")
    
    with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
        config = json.load(f)
    
    migratable = []
    for src in config.get('sources', []):
        if src.get('l4_buffer') and src.get('enabled') == False:
            migratable.append({
                "id": src['id'],
                "path": src.get('l4_buffer_path'),
                "migrated_at": src.get('migrated_at')
            })
    
    print(f"发现 {len(migratable)} 个已迁移文档")
    for m in migratable:
        print(f"  - {m['id']}: {m['path']}")
    
    return migratable

def cleanup_expired():
    """清理过期文档（30天无访问）"""
    print("\n[CLEANUP] 检查过期文档...")
    
    index = load_buffer_index()
    policy = index.get('cleanup_policy', {})
    delete_after = policy.get('delete_after_days', 30)
    
    now = datetime.now()
    expired = []
    
    for col_id, col_data in index.get('collections', {}).items():
        last_accessed = datetime.fromisoformat(col_data.get('last_accessed', now.isoformat()))
        days_since = (now - last_accessed).days
        
        if days_since > delete_after:
            expired.append({
                "id": col_id,
                "days": days_since,
                "path": col_data.get('l4_buffer_path')
            })
    
    if expired:
        print(f"发现 {len(expired)} 个过期文档：")
        for e in expired:
            print(f"  - {e['id']}: {e['days']}天无访问")
            # 删除文件
            file_path = MEMORY_DIR / e['path']
            if file_path.exists():
                if file_path.is_file():
                    file_path.unlink()
                    print(f"    已删除: {file_path}")
                elif file_path.is_dir():
                    shutil.rmtree(file_path)
                    print(f"    已删除目录: {file_path}")
    else:
        print("无过期文档")
    
    return expired

def promote_high_score():
    """提升高评分文档回主库"""
    print("\n[PROMOTE] 检查可提升文档...")
    
    # TODO: 实现四维评分检查
    # 评分>70分的文档升回主库
    print("待实现：四维评分集成")
    
    return []

def main():
    import argparse
    
    parser = argparse.ArgumentParser(description="L4杂物库管理")
    parser.add_argument("action", choices=["scan", "migrate", "cleanup", "promote"],
                       help="操作类型")
    
    args = parser.parse_args()
    
    if args.action == "scan":
        scan_migratable()
    elif args.action == "cleanup":
        cleanup_expired()
    elif args.action == "promote":
        promote_high_score()
    elif args.action == "migrate":
        print("迁移已在配置文件中完成")
        scan_migratable()

if __name__ == "__main__":
    main()

