# -*- coding: utf-8 -*-
import urllib.request, json, sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

data = json.dumps({"action": "允许", "request_id": "66600951", "reason": "测试"}).encode('utf-8')
req = urllib.request.Request(
    "http://localhost:8899/api/approve/text",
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
print(f"success: {d.get('success')}")
print(f"message: {d.get('message')}")
print(f"gates_passed: {d.get('gates_passed')}")
