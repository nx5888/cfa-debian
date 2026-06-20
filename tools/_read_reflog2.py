# -*- coding: utf-8 -*-
lines = open(r'D:\_memory_\.git\logs\HEAD', 'r', encoding='utf-8', errors='replace').readlines()
# Show entries from 2026-06-14 onwards with full text, filter interesting ones
for l in lines:
    if 'filter' in l.lower() or 'reset' in l.lower() or 'rebase' in l.lower() or 'clone' in l.lower() or 'filter-branch' in l.lower() or 'gc' in l.lower() or 'prune' in l.lower():
        print(l.rstrip()[:250])
