# -*- coding: utf-8 -*-
import sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
with open(r'D:\_memory_\knowledge_base\analyses\CFA门控体系断裂分析与修复方案-20260615-思雅.md', 'r', encoding='utf-8') as f:
    lines = f.readlines()
in_code = False
buf = []
block_num = 0
for line in lines:
    if line.startswith('```python'):
        in_code = True
        buf = []
        block_num += 1
        continue
    elif line.startswith('```') and in_code:
        in_code = False
        if block_num == 6:
            print('Block 6 content:')
            print(''.join(buf)[:300])
        continue
    if in_code and block_num == 6:
        buf.append(line)
