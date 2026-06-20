# -*- coding: utf-8 -*-
"""Replace standalone CFA with full name in the audit document."""
import re

path = r'D:\_memory_\knowledge_base\analyses\CFA门控体系断裂分析与修复方案-20260615-思雅.md'
with open(path, 'r', encoding='utf-8') as f:
    content = f.read()

# Count standalone CFA (not part of longer identifiers, not in Chinese compounds)
# Pattern: CFA not preceded/followed by alphanumeric/underscore/Chinese chars
# And not in code fence blocks
lines = content.split('\n')
in_code_block = False
changes = 0
new_lines = []

for line in lines:
    # Toggle code block state
    stripped = line.strip()
    if stripped.startswith('```'):
        in_code_block = not in_code_block
        new_lines.append(line)
        continue

    # In code block: keep unchanged
    if in_code_block:
        new_lines.append(line)
        continue

    # In table row or blockquote: keep unchanged (tables contain code references)
    if stripped.startswith('|') or stripped.startswith('>'):
        new_lines.append(line)
        continue

    # In prose: replace standalone CFA
    # Negative lookbehind: not preceded by / _ or Chinese char that forms compound
    # Negative lookahead: not followed by _ (like CFA_CACHE) or Chinese char (like CFA门控)
    new_line = re.sub(
        r'(?<![a-zA-Z_\u4e00-\u9fff/])CFA(?![a-zA-Z_\u4e00-\u9fff])',
        'CFA意识流操作系统',
        line
    )
    if new_line != line:
        changes += 1
    new_lines.append(new_line)

result = '\n'.join(new_lines)
with open(path, 'w', encoding='utf-8') as f:
    f.write(result)

# Count
standalone_cfa = len(re.findall(r'(?<![a-zA-Z_\u4e00-\u9fff/])CFA意识流操作系统(?![a-zA-Z_\u4e00-\u9fff/])', result))
print(f'Lines changed: {changes}')
print(f'Total CFA意识流操作系统 instances: {standalone_cfa}')
print('Done')
