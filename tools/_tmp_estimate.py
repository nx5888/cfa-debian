# -*- coding: utf-8 -*-
"""估算所有 enabled 源的总向量条目数（不写入向量库）"""
import sys, os, hashlib
sys.path.insert(0, os.path.join(os.path.dirname(__file__)))
from cnx_chroma import load_vectorize_config, extract_entries_from_file

cfg = load_vectorize_config()
enabled = [s for s in cfg if s.get('enabled', False)]
total_entries = 0
source_count = 0
prefixes = set()
for s in enabled:
    entries = extract_entries_from_file(s)
    if entries:
        source_count += 1
        total_entries += len(entries)
        prefixes.add(hashlib.md5(s['id'].encode()).hexdigest()[:8])

print(f"Enabled sources: {len(enabled)}")
print(f"Sources with entries: {source_count}")
print(f"Total estimated entries: {total_entries}")
print(f"Unique prefixes: {len(prefixes)}")
