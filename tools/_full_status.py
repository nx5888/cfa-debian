# -*- coding: utf-8 -*-
import urllib.request, json, sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

# 状态
r = urllib.request.urlopen('http://localhost:8899/api/config/architect-mode/status', timeout=3)
d = json.loads(r.read())
s = d['status']
mg = s['config']['mandatory_gate']['enabled']
print(f"[模式] active={s['active']}, MG={mg}, emergency={s['config']['emergency_disabled']}")

# 闸门状态
r = urllib.request.urlopen('http://localhost:8899/api/gates/verify', timeout=3)
d = json.loads(r.read())
gates = d.get('gates', {})
passed = [g for g,v in gates.items() if v.get('passed')]
failed = [g for g,v in gates.items() if not v.get('passed')]
print(f"[闸门] 已通过: {passed or '无'}")
print(f"[闸门] 未通过: {failed or '无'}")

# 待审批
r = urllib.request.urlopen('http://localhost:8899/api/approve/pending', timeout=3)
d = json.loads(r.read())
print(f"[待审批] {d.get('count', 0)} 条")
