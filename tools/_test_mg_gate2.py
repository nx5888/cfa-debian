# -*- coding: utf-8 -*-
"""MG闸门扩展测试 - 覆盖所有模式切换操作"""
import urllib.request
import json
import sys
import io

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')

BASE = "http://localhost:8899"

def api(method, path, data=None):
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

def get(path): return api("GET", path)
def post(path, data): return api("POST", path, data)

def reset_gates():
    import importlib.util, pathlib
    spec = importlib.util.spec_from_file_location("gc", pathlib.Path(__file__).parent / "_gate_checker.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.GateChecker().reset_gates()

def approve_latest():
    """审批最新待审批请求，返回request_id"""
    # 获取待审批列表
    code, body = get("/api/approve/pending")
    if code != 200 or not body.get("pending"):
        return None
    rid = body["pending"][-1]["request_id"]
    code, body = post("/api/approve/text", {"action": "允许", "request_id": rid, "reason": "测试"})
    if code == 200 and body.get("success"):
        return rid
    return None

passed = 0
failed = 0

def check(name, condition, detail=""):
    global passed, failed
    if condition:
        passed += 1
        print(f"  ✓ {name}")
    else:
        failed += 1
        print(f"  ✗ {name} — {detail}")

print("=" * 60)
print("MG闸门扩展测试 — 覆盖所有模式切换操作")
print("=" * 60)

# ============================================================
# 准备：确保MG模式 + 闸门重置
# ============================================================
print("\n[准备] 重置闸门，确认MG模式")
reset_gates()
code, body = get("/api/config/architect-mode/status")
s = body.get("status", {})
check("服务器可达", code == 200)
check("MG已启用", s.get("config", {}).get("mandatory_gate", {}).get("enabled") == True)
check("野生模式未激活", s.get("active") == False, f"active={s.get('active')}")

# ============================================================
# T1: activate → 被拦截
# ============================================================
print("\n[T1] POST activate → 拦截 + 审批 + 重试")
code, body = post("/api/config/architect-mode", {
    "action": "activate", "task_type": "development", "reason": "测试"
})
check("403拦截", code == 403, f"HTTP {code}")
check("approval_required=True", body.get("approval_required") == True)
rid = body.get("request_id")
print(f"  请求ID: {rid}")

# 审批
reset_gates()  # 不清除pending，只重置gate passed状态
approved = approve_latest()
check("审批成功", approved is not None, "approve_latest returned None")

# 重试
code, body = post("/api/config/architect-mode", {
    "action": "activate", "task_type": "development", "reason": "测试"
})
check("重试成功 AUTONOMOUS", code == 200 and body.get("mode") == "AUTONOMOUS",
      f"HTTP {code}, mode={body.get('mode')}")

# ============================================================
# T2: emergency_disable → 野生模式下不拦截
# ============================================================
print("\n[T2] POST emergency_disable (野生模式下) → 不拦截")
code, body = post("/api/config/architect-mode", {
    "action": "emergency_disable", "reason": "测试"
})
check("200成功", code == 200, f"HTTP {code}")
check("emergency_disabled=True", body.get("emergency_disabled") == True)
check("mode=MANDATORY_GATE", body.get("mode") == "MANDATORY_GATE")

# ============================================================
# T3: reset_emergency → MG模式下被拦截
# ============================================================
print("\n[T3] POST reset_emergency → MG模式拦截 + 审批")
reset_gates()
code, body = post("/api/config/architect-mode", {
    "action": "reset_emergency", "reason": "测试"
})
check("403拦截", code == 403, f"HTTP {code}")
rid = body.get("request_id")
print(f"  请求ID: {rid}")

# 审批
approved = approve_latest()
check("审批成功", approved is not None)

# 重试
code, body = post("/api/config/architect-mode", {
    "action": "reset_emergency", "reason": "测试"
})
check("重试成功", code == 200 and body.get("emergency_disabled") == False,
      f"HTTP {code}, emergency={body.get('emergency_disabled')}")

# ============================================================
# T4: activate (emergency已清除) → 又被拦截（闸门已重置）
# ============================================================
print("\n[T4] POST activate → 再次拦截 + 审批")
reset_gates()
code, body = post("/api/config/architect-mode", {
    "action": "activate", "task_type": "diagnosis", "reason": "测试"
})
check("403拦截", code == 403, f"HTTP {code}")

# 审批
approved = approve_latest()
check("审批成功", approved is not None)

# 重试
code, body = post("/api/config/architect-mode", {
    "action": "activate", "task_type": "diagnosis", "reason": "测试"
})
check("重试成功 AUTONOMOUS", code == 200 and body.get("mode") == "AUTONOMOUS",
      f"HTTP {code}, mode={body.get('mode')}")
check("message包含diagnosis", "diagnosis" in str(body.get("message", "")),
      f"message={body.get('message')}")

# ============================================================
# T5: deactivate → 野生模式下不拦截
# ============================================================
print("\n[T5] POST deactivate → 不拦截 (AUTONOMOUS模式)")
code, body = post("/api/config/architect-mode", {
    "action": "deactivate", "reason": "测试"
})
check("200成功", code == 200, f"HTTP {code}")
check("mode=MANDATORY_GATE", body.get("mode") == "MANDATORY_GATE")
check("active=False", body.get("active") == False)

# ============================================================
# T6: 拒绝审批 → 操作取消
# ============================================================
print("\n[T6] POST activate → 拦截 + 拒绝审批")
reset_gates()
code, body = post("/api/config/architect-mode", {
    "action": "activate", "task_type": "development", "reason": "测试"
})
check("403拦截", code == 403)
rid = body.get("request_id")

# 拒绝
code, body = post("/api/approve/text", {"action": "拒绝", "request_id": rid, "reason": "测试"})
check("拒绝成功", code == 200 and body.get("success") == True, f"HTTP {code}")

# 确认仍为MG模式
code, body = get("/api/config/architect-mode/status")
check("仍为MG模式", body.get("status", {}).get("active") == False)

# ============================================================
# T7: 其他POST端点豁免验证
# ============================================================
print("\n[T7] 豁免路径验证")
code, body = post("/api/config/search", {"max_results": 20})
check("/api/config/search 豁免", code == 200, f"HTTP {code}")

code, body = post("/api/config/advanced", {"concurrency": 4})
check("/api/config/advanced 豁免", code == 200, f"HTTP {code}")

code, body = get("/api/gates/verify")
check("GET /api/gates/verify 豁免", code == 200, f"HTTP {code}")

# ============================================================
# 汇总
# ============================================================
print("\n" + "=" * 60)
total = passed + failed
print(f"测试完成: {passed}/{total} 通过, {failed} 失败")
if failed == 0:
    print("ALL TESTS PASSED ✓")
else:
    print(f"FAILED: {failed} tests")
print("=" * 60)
