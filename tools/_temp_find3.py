# -*- coding: utf-8 -*-
import sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
with open(r'D:\_memory_\knowledge_base\analyses\CFA门控体系断裂分析与修复方案-20260615-思雅.md', 'r', encoding='utf-8') as f:
    lines = f.readlines()
for i, line in enumerate(lines, 1):
    if 'readline()' in line:
        print(f'L{i}: {repr(line.rstrip())}')
    if 'chunk_start > 0' in line:
        print(f'L{i}: {repr(line.rstrip())}')
