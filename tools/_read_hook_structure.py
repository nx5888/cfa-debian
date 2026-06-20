# -*- coding: utf-8 -*-
lines = open(r'D:\_memory_\tools\pre_commit_hook.py', 'r', encoding='utf-8').readlines()
# Show method definitions and key logic
in_class = False
for i, l in enumerate(lines):
    s = l.strip()
    if s.startswith('def ') or s.startswith('class '):
        print(f'{i+1}: {s}')
    elif 'py_compile' in l or 'compile' in l.lower() and 'import' not in l.lower():
        print(f'{i+1}: {l.rstrip()[:150]}')
