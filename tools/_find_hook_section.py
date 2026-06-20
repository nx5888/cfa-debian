# -*- coding: utf-8 -*-
lines = open(r'D:\_memory_\DEVELOP.md', 'r', encoding='utf-8').readlines()
for i, l in enumerate(lines):
    if 'hook' in l.lower() or 'git' in l.lower() or 'a.5' in l.lower() or 'pre-commit' in l.lower():
        print(f'{i+1}: {l.rstrip().encode("ascii", "replace").decode()[:150]}')
print('---')
for i, l in enumerate(lines):
    if '###' in l and 'A.' in l:
        print(f'{i+1}: {l.rstrip().encode("ascii", "replace").decode()[:150]}')
