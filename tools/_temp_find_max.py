# -*- coding: utf-8 -*-
with open(r'D:\_memory_\knowledge_base\analyses\CFA门控体系断裂分析与修复方案-20260615-思雅.md', 'r', encoding='utf-8') as f:
    lines = f.readlines()
for i, l in enumerate(lines, 1):
    if '_MAX_LINE_LENGTH' in l:
        print(f'{i}: {repr(l)}')
    if '_MAX_CARRY' in l:
        print(f'{i}: {repr(l)}')
