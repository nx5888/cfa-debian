# -*- coding: utf-8 -*-
lines = open(r'D:\_memory_\.git\logs\HEAD', 'r', encoding='utf-8', errors='replace').readlines()
# Find the filter-branch entry position
for i, l in enumerate(lines):
    if 'filter-branch' in l.lower():
        print(f"filter-branch at line {i}: {l.rstrip()[:200]}")
        # Show 5 entries before and after
        print("--- Before ---")
        for j in range(max(0,i-5), i):
            p = lines[j].strip().split(' ')
            print(f"  {p[3] if len(p)>3 else ''} {p[4] if len(p)>4 else ''} {p[6] if len(p)>6 else ''}")
        print("--- After ---")
        for j in range(i+1, min(len(lines), i+5)):
            p = lines[j].strip().split(' ')
            print(f"  {p[3] if len(p)>3 else ''} {p[4] if len(p)>4 else ''} {p[6] if len(p)>6 else ''}")
        break
