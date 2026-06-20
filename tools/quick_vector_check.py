#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""快速查看向量库内容"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
exec(open(Path(__file__).parent.parent / "deps_tools" / "_bootstrap.py", encoding='utf-8').read())

from _chroma_concurrent import get_chroma_client

client = get_chroma_client()
cols = client.get_client().list_collections()

print("\n" + "=" * 60)
print("向量库统计")
print("=" * 60)

total = 0
for c in cols:
    count = c.count()
    total += count
    print(f"  {c.name}: {count} 条")

print("=" * 60)
print(f"总计: {total} 条\n")

# 查看每个集合的示例
for c in cols:
    print(f"\n【{c.name}】示例（前3条）:")
    sample = c.get(limit=3, include=["metadatas", "documents"])
    for i, (meta, doc) in enumerate(zip(sample["metadatas"], sample["documents"])):
        source = meta.get("source", "unknown")
        title = meta.get("title", "")[:50]
        print(f"  {i+1}. [{source}] {title}")
        print(f"     {doc[:100]}...")
