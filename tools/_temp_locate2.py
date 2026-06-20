# -*- coding: utf-8 -*-
import sys
with open(r'D:\_memory_\knowledge_base\analyses\CFA门控体系断裂分析与修复方案-20260615-思雅.md', 'r', encoding='utf-8') as f:
    lines = f.readlines()
for i, ln in enumerate(lines, 1):
    if '写入端安全审计' in ln:
        print(f'写入端开始: line {i}')
    if 'test_e2e_gate_flow.bat' in ln:
        print(f'F8 path: line {i}')
    if 'F8 验证逻辑' in ln:
        print(f'F8验证: line {i}')
    if '## 三、check_all' in ln:
        print(f'三、: line {i}')
    if '### 紧急旁路' in ln:
        print(f'紧急旁路: line {i}')
    if '### 修复 F9' in ln or '### 修复 F8' in ln:
        print(f'Fx: line {i}: {ln.rstrip()[:60]}')
    if 'def patrol_gates' in ln:
        print(f'patrol_gates: line {i}')
