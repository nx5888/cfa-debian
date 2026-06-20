# -*- coding: utf-8 -*-
"""重置状态并触发审批请求"""
import urllib.request, json, sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

BASE = "http://localhost:8899"

def post(path, data):
    body = json.dumps(data).encode('utf-8')
    req = urllib.request.Request(BASE + path, data=body, headers={"Content-Type": "application/json"})
    try:
        r = urllib.request.urlopen(req, timeout=5)
        return r.status, json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode())

# 1. Deactivate (回到MG模式)
code, body = post("/api/config/architect-mode", {"action": "deactivate", "reason": "重置"})
print(f"[1] deactivate: HTTP {code}, mode={body.get('mode')}")

# 2. 触发审批
code, body = post("/api/config/architect-mode", {"action": "activate", "task_type": "development", "reason": "测试"})
print(f"[2] activate:   HTTP {code}")
print(f"    approval_required: {body.get('approval_required')}")
print(f"    request_id: {body.get('request_id')}")
print(f"    mode: {body.get('mode')}")
