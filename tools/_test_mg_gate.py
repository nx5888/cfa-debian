# -*- coding: utf-8 -*-
"""MG模式闸门拦截测试脚本"""
import urllib.request
import json
import sys
import io

# 修复Windows GBK编码问题
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')

BASE = "http://localhost:8899"

def api(method, path, data=None):
    """HTTP请求封装"""
    url = f"{BASE}{path}"
    body = json.dumps(data).encode('utf-8') if data else None
    req = urllib.request.Request(url, data=body, method=method,
                                  headers={'Content-Type': 'application/json'} if body else {})
    try:
        resp = urllib.request.urlopen(req, timeout=5)
        return resp.status, json.loads(resp.read().decode('utf-8'))
    except urllib.error.HTTPError as e:
        raw = e.read().decode('utf-8')
        try:
            return e.code, json.loads(raw)
        except:
            return e.code, {"raw": raw}

def get(path):
    """GET请求"""
    return api("GET", path)

def post(path, data):
    """POST请求"""
    return api("POST", path, data)

def reset_gates():
    """重置闸门状态"""
    import importlib.util, pathlib
    spec = importlib.util.spec_from_file_location("gc", pathlib.Path(__file__).parent / "_gate_checker.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.GateChecker().reset_gates()

print("=" * 60)
print("MG模式闸门拦截 + 审批流程测试")
print("=" * 60)

# T0: 状态检查
print(f"\n[T0] 重置闸门 + 状态检查")
reset_gates()
code, body = get("/api/config/architect-mode/status")
active = body.get("status", {}).get("active", "?")
mg = body.get("status", {}).get("config", {}).get("mandatory_gate", {}).get("enabled", "?")
print(f"\n[T0] 状态检查: active={active}, MG enabled={mg}")
assert active == False, f"期望active=False，实际={active}"
assert mg == True, f"期望MG enabled=True，实际={mg}"
print("  -> MG模式已激活 ✓")

# T1: POST activate → 被MG闸门拦截 (403)
print(f"\n[T1] POST activate → 期望403拦截")
code, body = post("/api/config/architect-mode", {
    "action": "activate", "task_type": "development", "reason": "test MG gate"
})
print(f"  HTTP {code}")
print(f"  approval_required={body.get('approval_required')}")
print(f"  request_id={body.get('request_id')}")
print(f"  mode={body.get('mode')}")
assert code == 403, f"期望403，实际={code}"
assert body.get("approval_required") == True
request_id = body.get("request_id")
print("  -> MG闸门拦截成功 ✓")

# T2: 审批通过 (通过 /api/approve/text)
print(f"\n[T2] 审批通过 request_id={request_id}")
code, body = post("/api/approve/text", {"action": "允许", "request_id": request_id})
print(f"  HTTP {code}: success={body.get('success')}")
print(f"  message={body.get('message')}")
assert code == 200, f"期望200，实际={code}"
assert body.get('success') == True
print("  -> 审批通过 ✓")

# T3: 审批通过后 POST activate → 应成功
print(f"\n[T3] POST activate (审批后) → 期望200")
code, body = post("/api/config/architect-mode", {
    "action": "activate", "task_type": "development", "reason": "approved"
})
print(f"  HTTP {code}: action={body.get('action')}, mode={body.get('mode')}")
assert code == 200, f"期望200，实际={code}"
assert body.get("mode") == "AUTONOMOUS"
print("  -> 激活成功 (AUTONOMOUS) ✓")

# T4: 在野生模式下 deactivate → 不拦截 (当前是AUTONOMOUS)
print(f"\n[T4] POST deactivate (野生模式下) → 期望200")
code, body = post("/api/config/architect-mode", {
    "action": "deactivate", "reason": "back to MG"
})
print(f"  HTTP {code}: action={body.get('action')}, mode={body.get('mode')}")
assert code == 200, f"期望200，实际={code}"
assert body.get("mode") == "MANDATORY_GATE"
print("  -> 回到MG模式 ✓")

# T5: 再次 activate → 又被拦截 (因为审批已消费)
print(f"\n[T5] POST activate (无审批，闸门已重置) → 期望403")
reset_gates()
code, body = post("/api/config/architect-mode", {
    "action": "activate", "task_type": "development", "reason": "no approval"
})
print(f"  HTTP {code}")
print(f"  approval_required={body.get('approval_required')}")
print(f"  request_id={body.get('request_id')}")
assert code == 403, f"期望403，实际={code}"
print("  -> 闸门再次拦截 ✓")

# T6: GET status → 不受拦截
print(f"\n[T6] GET status → 始终豁免")
code, body = get("/api/config/architect-mode/status")
assert code == 200
print(f"  HTTP {code}: active={body.get('status',{}).get('active')}")
print("  -> GET豁免 ✓")

# T7: 其他config保存 → 不受拦截 (豁免)
print(f"\n[T7] POST /api/config/search → 豁免")
code, body = post("/api/config/search", {"max_results": 30})
print(f"  HTTP {code}: success={body.get('success')}")
assert code == 200
print("  -> 配置保存豁免 ✓")

print("\n" + "=" * 60)
print("ALL TESTS PASSED ✓")
print("=" * 60)
