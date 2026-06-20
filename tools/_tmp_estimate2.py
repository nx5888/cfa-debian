# -*- coding: utf-8 -*-
"""再估算（清缓存后）"""
import sys, os, hashlib, json
sys.path.insert(0, os.path.join(os.path.dirname(__file__)))
for mod in list(sys.modules.keys()):
    if 'chroma' in mod or 'cnx' in mod:
        del sys.modules[mod]
from cnx_chroma import load_vectorize_config, extract_entries_from_file

cfg = load_vectorize_config()

# DEVELOP.md specific
for s in cfg:
    if s['id'] == 'dynamic:DEVELOP.md':
        entries = extract_entries_from_file(s)
        print("DEVELOP.md: %d entries (min=%s, max=%s)" % (
            len(entries), s.get("min_section_length"), s.get("max_section_length")))
        break

# Total
total = 0
src_cnt = 0
for s in cfg:
    if not s.get("enabled", True):
        continue
    e = extract_entries_from_file(s)
    if e:
        src_cnt += 1
    total += len(e)
print("Total: %d entries from %d sources" % (total, src_cnt))
