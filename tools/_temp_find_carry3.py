# -*- coding: utf-8 -*-
with open(r'D:\_memory_\knowledge_base\analyses\CFA门控体系断裂分析与修复方案-20260615-思雅.md', 'r', encoding='utf-8') as f:
    t = f.read()
idx = t.find('_MAX_CARRY_SIZE')
if idx >= 0:
    print(f'_MAX_CARRY_SIZE found at {idx}')
else:
    print('_MAX_CARRY_SIZE NOT found')
    
idx2 = t.find('整个块无换行')
if idx2 >= 0:
    end = t.find('continue', idx2)
    print(t[idx2:end+10])
