# -*- coding: utf-8 -*-
import sys, os
sys.stdout = open(sys.stdout.fileno(), mode='w', encoding='utf-8', closefd=False)
with open(r'D:\_memory_\knowledge_base\analyses\CFA门控体系断裂分析与修复方案-20260615-思雅.md', 'r', encoding='utf-8') as f:
    t = f.read()
idx = t.find('monotonic clock')
if idx >= 0:
    start = max(0, idx-100)
    print(t[start:idx+500])
else:
    print('NOT FOUND')
