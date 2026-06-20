import json
# Reset state
with open(r'D:\workspace\_memory\tools\agent_state.json', 'w') as f:
    json.dump({'status': 'idle', 'next_task': '', 'last_error': '', 'last_pushed_hash': ''}, f, indent=2)
# Restore TASK.md [ ]
with open(r'D:\workspace\_memory\memory\TASK.md', 'r', encoding='utf-8') as f:
    content = f.read()
count = content.count('[x] 修复热修复引入的 getMemoryKey is not defined 运行时错误')
content = content.replace('[x] 修复热修复引入的 getMemoryKey is not defined 运行时错误', '[ ] 修复热修复引入的 getMemoryKey is not defined 运行时错误', 1)
with open(r'D:\workspace\_memory\memory\TASK.md', 'w', encoding='utf-8') as f:
    f.write(content)
print('READY')
