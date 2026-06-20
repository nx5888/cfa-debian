# -*- coding: utf-8 -*-
"""验证方案文档中各代码片段的 AST 编译正确性"""
import ast, json, sys, os

def extract_py_blocks(md_path):
    """从 Markdown 文档中提取 Python 代码块"""
    with open(md_path, 'r', encoding='utf-8') as f:
        lines = f.readlines()
    blocks = []
    in_code = False
    buf = []
    for line in lines:
        if line.startswith('```python'):
            in_code = True
            buf = []
            continue
        elif line.startswith('```') and in_code:
            in_code = False
            code = ''.join(buf)
            if 'def ' in code or 'import ' in code:
                blocks.append(code)
            continue
        if in_code:
            buf.append(line)
    return blocks

md_path = r'D:\_memory_\knowledge_base\analyses\CFA门控体系断裂分析与修复方案-20260615-思雅.md'
blocks = extract_py_blocks(md_path)
print(f'Found {len(blocks)} code blocks with def/import')

passed = 0
failed = 0
for i, code in enumerate(blocks):
    try:
        tree = ast.parse(code)
        # Count functions and classes
        funcs = [n.name for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
        print(f'  Block {i+1}: AST OK — functions: {funcs}')
        passed += 1
    except SyntaxError as e:
        print(f'  Block {i+1}: SYNTAX ERROR — {e}')
        failed += 1

print(f'\nResult: {passed} passed, {failed} failed')
