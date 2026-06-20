# -*- coding: utf-8 -*-
with open(r'D:\_memory_\knowledge_base\analyses\CFA门控体系断裂分析与修复方案-20260615-思雅.md', 'r', encoding='utf-8') as f:
    t = f.read()
idx = t.find('_carry_start = _chunk_start')
if idx >= 0:
    start = max(0, idx-200)
    end = min(len(t), idx+80)
    print(f'Position {idx}')
    print(t[start:end])
else:
    print('Not found')
