# -*- coding: utf-8 -*-
with open(r'D:\_memory_\knowledge_base\analyses\CFA门控体系断裂分析与修复方案-20260615-思雅.md', 'r', encoding='utf-8') as f:
    t = f.read()

# Find the entire F7 test class
start = t.find('class TestReadRecordsReadonly')
if start < 0:
    print("Not found!")
else:
    end = t.find('\nclass ', start + 10)  # next class
    if end < 0:
        end = t.find('\n## ', start)
    print(f"Test class from {start} to {end}")
    print(t[start:end][:3000])
