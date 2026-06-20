# -*- coding: utf-8 -*-
import urllib.request, json, sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

data = json.dumps({"action": "activate", "task_type": "development", "reason": "测试"}).encode('utf-8')
req = urllib.request.Request(
    "http://localhost:8899/api/config/architect-mode",
    data=data,
    headers={"Content-Type": "application/json"}
)

try:
    r = urllib.request.urlopen(req, timeout=5)
    code = r.status
    body = r.read().decode()
except urllib.error.HTTPError as e:
    code = e.code
    body = e.read().decode()

d = json.loads(body)
print(f"HTTP {code}")
print(f"approval_required: {d.get('approval_required')}")
print(f"request_id: {d.get('request_id')}")
print(f"mode: {d.get('mode')}")
print(f"message:\n{d.get('message')}")
