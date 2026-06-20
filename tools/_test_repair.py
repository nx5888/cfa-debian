import zmq
import json
import time

ctx = zmq.Context()
req = ctx.socket(zmq.REQ)
req.connect('tcp://127.0.0.1:5555')

# 触发自动修复
req.send_json({'action': 'auto_repair_alerts'})
resp = req.recv_json()

print("Repair result:")
print(json.dumps(resp.get('repair', {}), indent=2, ensure_ascii=False))

time.sleep(2)

# 检查修复后状态
req.send_json({'action': 'get_watchdog_status', 'auto_repair': False})
resp = req.recv_json()

print("\nCurrent alerts:")
for alert in resp.get('alerts', []):
    print(f"  {alert}")

print(f"\nAlert count: {resp.get('alert_count', 0)}")
