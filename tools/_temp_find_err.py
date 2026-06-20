# -*- coding: utf-8 -*-
with open(r'D:\_memory_\knowledge_base\analyses\CFA门控体系断裂分析与修复方案-20260615-思雅.md', 'r', encoding='utf-8') as f:
    t = f.read()
idx = t.find("errors='replace'")
print(f"Position: {idx}")
start = max(0, idx-100)
end = min(len(t), idx+100)
print(t[start:end])
