import zmq
import json
import os

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

ctx = zmq.Context()
req = ctx.socket(zmq.REQ)
req.connect('tcp://127.0.0.1:5555')

# 手动触发修复
req.send_json({'action': 'auto_repair_alerts'})
resp = req.recv_json()

with open(os.path.join(BASE_DIR, '_cache', 'repair_result.txt'), 'w', encoding='utf-8') as f:
    f.write("Repair Result:\n")
    f.write(json.dumps(resp.get('repair', {}), indent=2, ensure_ascii=False))
    f.write("\n")

print("Written to repair_result.txt")
