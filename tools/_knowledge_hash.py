#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
_knowledge_hash.py — 知识文件增量哈希注册表
============================================
类似 Kotaemon 机制：计算文档 MD5，只有实质内容变更才判定为"已更新"。
纯元数据修改不触发重算。G-E7 用此判断归档是否真正发生了变更。
"""

import json, hashlib, time
from pathlib import Path

HASH_FILE = Path(__file__).resolve().parent.parent / "_cache" / "knowledge_hashes.json"
KB_DIR = Path(__file__).resolve().parent.parent / "knowledge_base"


def _load() -> dict:
    try:
        if HASH_FILE.exists():
            return json.loads(HASH_FILE.read_text(encoding="utf-8"))
    except:
        pass
    return {}


def _save(data: dict):
    HASH_FILE.parent.mkdir(parents=True, exist_ok=True)
    # Keep last 500 entries
    if len(data) > 500:
        keys = sorted(data.keys(), key=lambda k: data[k].get("ts", 0))
        data = {k: data[k] for k in keys[-500:]}
    HASH_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def compute_hash(filepath: Path) -> str:
    """计算文件 MD5（只读前 64KB，大文件足够区分）"""
    with open(filepath, "rb") as f:
        return hashlib.md5(f.read(65536)).hexdigest()


def scan_and_diff() -> dict:
    """扫描 knowledge_base 下所有 .md 文件，返回新增/变更的文件列表"""
    registry = _load()
    new_files = []
    changed_files = []
    unchanged_files = []
    
    if not KB_DIR.exists():
        return {"new": [], "changed": [], "unchanged": [], "total": 0}
    
    for fp in KB_DIR.rglob("*.md"):
        rel = fp.relative_to(KB_DIR).as_posix()
        current_hash = compute_hash(fp)
        
        if rel not in registry:
            new_files.append(rel)
            registry[rel] = {"hash": current_hash, "ts": time.time(), "first_seen": time.time()}
        elif registry[rel]["hash"] != current_hash:
            changed_files.append(rel)
            registry[rel] = {"hash": current_hash, "ts": time.time(), "first_seen": registry[rel].get("first_seen", time.time())}
        else:
            unchanged_files.append(rel)
    
    _save(registry)
    return {
        "new": new_files,
        "changed": changed_files,
        "unchanged": len(unchanged_files),
        "total": len(new_files) + len(changed_files) + len(unchanged_files)
    }


def substantive_changes_count() -> int:
    """返回本轮实质变更的文件数（新增+内容变化，不含纯元数据更新）"""
    diff = scan_and_diff()
    return len(diff["new"]) + len(diff["changed"])


if __name__ == "__main__":
    import json as _json
    diff = scan_and_diff()
    diff["new"] = diff["new"][:5]  # 只显示前几个
    diff["changed"] = diff["changed"][:5]
    print(_json.dumps(diff, ensure_ascii=False, indent=2))
    print(f"\n实质变更: {len(diff['new']) + len(diff['changed'])} 个文件")
