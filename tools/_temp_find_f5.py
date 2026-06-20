# -*- coding: utf-8 -*-
import sys
with open(r'D:\_memory_\knowledge_base\analyses\CFA门控体系断裂分析与修复方案-20260615-思雅.md', 'r', encoding='utf-8') as f:
    t = f.read()
idx = t.find('修复 F5')
print(f'F5 at: {idx}')
end = t.find('### 修复 F6', idx)
if end < 0:
    end = t.find('### 修复 F', idx + 10)
if end < 0:
    end = idx + 3000
f5_section = t[idx:end]
# print line numbers
lines = f5_section.split('\n')
for i, l in enumerate(lines):
    if any(kw in l for kw in ['_TRUNCATE', 'st_size', 'seek', 'r+', 'stat', '截断', 'files']):
        print(f'  L{idx+i}: {l.strip()[:120]}')
