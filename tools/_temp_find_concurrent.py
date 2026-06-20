# -*- coding: utf-8 -*-
with open(r'D:\_memory_\knowledge_base\analyses\CFA门控体系断裂分析与修复方案-20260615-思雅.md', 'r', encoding='utf-8') as f:
    t = f.read()
idx = t.find('test_concurrent_read_write')
print(f'Found at {idx}')
# Find the enclosing test method
start = t[:idx].rfind('    def ')
end = t.find('\n    def ', idx)
if end < 0:
    end = t.find('\nclass ', idx)
print(t[start:end][:2000])
