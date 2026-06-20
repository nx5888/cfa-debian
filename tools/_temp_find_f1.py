# -*- coding: utf-8 -*-
with open(r'D:\_memory_\knowledge_base\analyses\CFA门控体系断裂分析与修复方案-20260615-思雅.md', 'r', encoding='utf-8') as f:
    t = f.read()
idx = t.find('verify_ai_verification')
start = t.find('```python', t.rfind('```', 0, idx))
end = t.find('```', start + 3)
print(f'F1 code block from {start} to {end}')
print(t[start:end])
