# -*- coding: utf-8 -*-
with open(r'D:\_memory_\knowledge_base\analyses\CFA门控体系断裂分析与修复方案-20260615-思雅.md', 'r', encoding='utf-8') as f:
    lines = f.readlines()
for i, ln in enumerate(lines, 1):
    if 'def read_records_readonly' in ln:
        print(f'F0 start: line {i}')
    if 'def verify_ai_verification' in ln:
        print(f'F1 start: line {i}')
    if 'def inject_ge7_alert' in ln:
        print(f'F4 start: line {i}')
    if 'Emergency Override' in ln or 'EMERGENCY' in ln:
        print(f'Emergency: line {i}: {ln.rstrip()[:80]}')
    if '## 五、' in ln:
        print(f'Five (priority): line {i}: {ln.rstrip()[:80]}')
    if '## 六、' in ln:
        print(f'Six: line {i}: {ln.rstrip()[:80]}')
    if '## 七、' in ln:
        print(f'Seven: line {i}: {ln.rstrip()[:80]}')
    if '## 八、' in ln:
        print(f'Eight: line {i}: {ln.rstrip()[:80]}')
