# -*- coding: utf-8 -*-
"""Extract F0 code block from the document"""
with open(r'D:\_memory_\knowledge_base\analyses\CFA门控体系断裂分析与修复方案-20260615-思雅.md', 'r', encoding='utf-8') as f:
    content = f.read()
idx = content.find('def read_records_readonly')
if idx >= 0:
    start = content.rfind('```python', 0, idx)
    end = content.find('```', start + 3)
    print(content[start:end+3])
else:
    print('F0 not found')
