# -*- coding: utf-8 -*-
import re
with open(r'D:\_memory_\knowledge_base\analyses\CFA门控体系断裂分析与修复方案-20260615-思雅.md', 'r', encoding='utf-8') as f:
    lines = f.readlines()
for i, line in enumerate(lines, 1):
    if 'CFA意识流操作系统' in line:
        print(f'L{i}: {line.strip()[:150]}')
