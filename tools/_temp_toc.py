# -*- coding: utf-8 -*-
import sys
sys.stdout = open(sys.stdout.fileno(), mode='w', encoding='utf-8', closefd=False)
with open(r'D:\_memory_\knowledge_base\analyses\CFA门控体系断裂分析与修复方案-20260615-思雅.md', 'r', encoding='utf-8') as f:
    lines = f.readlines()
for i, ln in enumerate(lines, 1):
    s = ln.strip()
    if s.startswith('## '):
        print(f'{i:4d}: {s[:80]}')
    elif s.startswith('### '):
        print(f'{i:4d}:   {s[:77]}')
