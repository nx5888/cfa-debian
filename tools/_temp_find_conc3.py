# -*- coding: utf-8 -*-
with open(r'D:\_memory_\knowledge_base\analyses\CFA门控体系断裂分析与修复方案-20260615-思雅.md', 'r', encoding='utf-8') as f:
    lines = f.readlines()
for i, ln in enumerate(lines, 1):
    if 'test_concurrent_read_write' in ln:
        print(f'Found at line {i}')
        for j in range(i, min(i+30, len(lines)+1)):
            print(f'{j}: {lines[j-1].rstrip()}')
        break
