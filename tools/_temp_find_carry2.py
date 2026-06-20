# -*- coding: utf-8 -*-
with open(r'D:\_memory_\knowledge_base\analyses\CFA门控体系断裂分析与修复方案-20260615-思雅.md', 'r', encoding='utf-8') as f:
    t = f.read()
# Find the else branch inside the carry processing
idx = t.find('_carry = b\'\'')  # after carry is cleared
# Find the second else: after _last_nl check
idx2 = t.find('else:', idx)
idx3 = t.find('continue', idx2)
if idx2 >= 0 and idx3 >= 0:
    print(f'else at {idx2}, continue at {idx3}')
    print(t[idx2:idx3+10])
