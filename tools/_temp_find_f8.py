# -*- coding: utf-8 -*-
import pathlib
t = pathlib.Path(r'D:\_memory_\knowledge_base\analyses\CFA门控体系断裂分析与修复方案-20260615-思雅.md').read_text(encoding='utf-8')
for pat in ['F8', 'F7', '### 修复']:
    idx = t.find(pat)
    if idx >= 0:
        print(f'{pat}: {idx}')
        print(t[idx:idx+150])
        break
