#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""查询向量库详情"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
exec(open(Path(__file__).parent.parent / "deps_tools" / "_bootstrap.py", encoding='utf-8').read())

from _chroma_concurrent import get_chroma_client

client = get_chroma_client()
cols = client.get_client().list_collections()

print("=" * 60)
print("向量库集合详情")
print("=" * 60)

total = 0
for c in cols:
    count = c.count()
    total += count
    print(f"  - {c.name}: {count} 条")

print("=" * 60)
print(f"总计: {total} 条")
print("=" * 60)
