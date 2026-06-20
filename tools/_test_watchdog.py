import zmq
import json
import os

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

ctx = zmq.Context()
req = ctx.socket(zmq.REQ)
req.connect('tcp://127.0.0.1:5555')

req.send_json({'action': 'get_watchdog_status', 'auto_repair': False})
resp = req.recv_json()

# 写入文件避免编码问题
with open(os.path.join(BASE_DIR, '_cache', 'watchdog_status.json'), 'w', encoding='utf-8') as f:
    json.dump(resp, f, indent=2, ensure_ascii=False)

print("Status written to watchdog_status.json")
print(f"Keys: {list(resp.keys())}")
