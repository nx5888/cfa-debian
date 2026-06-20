#!/usr/bin/env python3
# encoding: utf-8
"""
验证问题: AI在服务过程中形成的是什么?应该叫什么?
"""

import subprocess, sys, os

# 配置UTF-8输出
sys.stdout.reconfigure(encoding='utf-8', errors='replace')

# 问题
QUESTION = """
在CFA(意识流操作系统)的语境下,需要准确描述AI的特性:

背景:
- CFA保存的是"人的意识流"(记忆/经验/决策逻辑/思维模式)
- AI没有意识,所以不能说AI有"意识流"
- 但AI在服务过程中确实会形成某种模式(比如知道用户喜欢什么风格、哪些项目要注意什么)

请回答:
1. AI在服务过程中形成的是什么?应该叫什么专业术语?
2. 这个特性和人的"意识流"本质区别是什么?
3. 在面向老板的业务文档中,如何通俗但准确地描述?

要求:
- 避免科幻化表述
- 要落地、务实
- 老板能听懂
- 给出2-3个候选术语并说明优劣
"""

# 调用千问
MEMORY_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
QWEN_PY = os.path.join(MEMORY_DIR, 'skills', 'qwen_api', 'qwen.py')

print("=" * 60)
print("正在向千问提问...")
print("=" * 60)
print()

try:
    result = subprocess.run(
        [sys.executable, QWEN_PY, QUESTION],
        capture_output=True,
        text=True,
        timeout=60,
        encoding='utf-8',
        cwd=os.path.dirname(QWEN_PY)
    )
    
    print("千问的回答:")
    print("=" * 60)
    print(result.stdout)
    
    if result.stderr:
        print("\n错误信息:")
        print(result.stderr)
        
except Exception as e:
    print(f"调用失败: {e}")
    print("\n请手动运行:")
    print(f'python "{QWEN_PY}" "AI在服务过程中形成的是什么?"')
