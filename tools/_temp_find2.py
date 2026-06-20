# -*- coding: utf-8 -*-
import sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
with open(r'D:\_memory_\knowledge_base\analyses\CFA门控体系断裂分析与修复方案-20260615-思雅.md', 'r', encoding='utf-8') as f:
    content = f.read()
idx = content.find('if _chunk_start > 0:')
if idx >= 0:
    print('Found at byte', idx)
    # show surrounding context
    start = content.rfind('\n', 0, idx) - 10
    end = content.find('\n', idx) + 1
    print('Context:', repr(content[max(0,start):end]))
else:
    print('NOT FOUND')
    # search for f.readline
    idx2 = content.find('readline()')
    if idx2 >= 0:
        start2 = content.rfind('\n', 0, idx2)
        end2 = content.find('\n', idx2)
        print('readline() context:', repr(content[start2:end2+1]))
    else:
        print('readline() also not found')
