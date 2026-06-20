import zmq
import json
import os

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # _memory_ 根目录

ctx = zmq.Context()
req = ctx.socket(zmq.REQ)
req.connect('tcp://127.0.0.1:5555')

# 问 Agent 当前状态
req.send_json({'action': 'ask', 'question': '你现在运行多久了？中文映射表里有文档同步和闸门守护进程吗？'})
resp = req.recv_json()

answer = resp.get('answer', 'No answer')

# 写入文件避免编码问题
with open(os.path.join(BASE_DIR, '_cache', 'agent_answer.txt'), 'w', encoding='utf-8') as f:
    f.write(f"Agent 回答：\n{answer}\n\n")
    f.write(f"完整响应：\n{json.dumps(resp, indent=2, ensure_ascii=False)}\n")

print("Answer written to agent_answer.txt")
