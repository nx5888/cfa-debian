# -*- coding: utf-8 -*-
with open(r'D:\_memory_\knowledge_base\analyses\CFA门控体系断裂分析与修复方案-20260615-思雅.md', 'r', encoding='utf-8') as f:
    t = f.read()
idx = t.find('return result[:limit]')
if idx >= 0:
    # Print surrounding context (500 chars before)
    start = max(0, idx-500)
    with open(r'D:\_memory_\tools\_temp_return_ctx.txt', 'w', encoding='utf-8') as out:
        out.write(t[start:idx+50])
    print(f'Wrote context')
