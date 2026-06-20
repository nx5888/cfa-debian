#!/usr/bin/env python3
"""P2验收测试脚本"""
import zmq
import json
import time
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

ctx = zmq.Context()
results = []

print("=" * 60)
print("P2 验收测试")
print("=" * 60)

# 测试1: 事件总线推送
print("\n[1] 事件总线推送 (PULL 5558)...")
push = ctx.socket(zmq.PUSH)
push.connect("tcp://127.0.0.1:5558")
push.send_json({
    "type": "test_event",
    "data": {"msg": "hello from p2_test"},
    "source": "p2_test",
    "priority": 5,
    "timestamp": time.time()
})
print("  -> 事件已推送")
push.close()
time.sleep(1)

# 测试2: 模块注册
print("\n[2] 模块注册...")
push2 = ctx.socket(zmq.PUSH)
push2.connect("tcp://127.0.0.1:5558")
push2.send_json({
    "type": "module_register",
    "data": {
        "name": "p2_test_module",
        "version": "1.0",
        "pid": os.getpid(),
        "shared_knowledge_base": True
    },
    "source": "p2_test",
    "priority": 5,
    "timestamp": time.time()
})
print("  -> 注册请求已发送")
push2.close()
time.sleep(1)

# 测试3: get_status查看P2信息
print("\n[3] Agent状态查询 (含P2模块)...")
req = ctx.socket(zmq.REQ)
req.setsockopt(zmq.RCVTIMEO, 3000)
req.connect("tcp://127.0.0.1:5555")
req.send_json({"type": "get_status", "session_id": "p2_test"})
r = req.recv_json()

# 检查P2模块状态
p2_mods = r.get("phase2_modules", {})
event_bus = r.get("event_bus", {})
reg_mods = r.get("registered_modules", [])

print(f"  event_bus统计: {json.dumps(event_bus, indent=4)}")
print(f"  P2模块状态:")
for mod, ok in p2_mods.items():
    status = "[OK]" if ok else "[FAIL]"
    print(f"    {status} {mod}")

print(f"  已注册模块: {json.dumps(reg_mods, indent=4)}")

# 验证
all_ok = all(p2_mods.values())
results.append(("P2模块全部加载", all_ok))

has_events = event_bus.get("total_received", 0) > 0
results.append(("事件总线收到事件", has_events))

# 测试4: 知识库文件变更（创建临时文件）
print("\n[4] 知识库文件变更测试...")
kb_test_file = os.path.join(os.path.dirname(os.path.abspath(__file__)), 
                             "..", "knowledge_base", "experiences", "_p2_test_temp.txt")
with open(kb_test_file, "w") as f:
    f.write("P2 test file - should trigger file watcher")
print(f"  -> 创建测试文件: {os.path.basename(kb_test_file)}")
time.sleep(4)  # 等watchdog检测+防抖

# 检查日志中是否有knowledge_changed事件
log_file = os.path.join(os.environ.get("TEMP", "C:/Temp"), "cfa", "cfa_agent.log")
has_file_event = False
try:
    with open(log_file, "r", encoding="utf-8") as f:
        for line in f:
            if "knowledge_changed" in line or "_p2_test_temp" in line:
                has_file_event = True
                break
except:
    pass
results.append(("文件变更事件检测", has_file_event))

# 清理测试文件
os.remove(kb_test_file)

# 测试5: 深度绑定拒绝（不共享知识库的模块）
print("\n[5] 深度绑定拒绝测试...")
push3 = ctx.socket(zmq.PUSH)
push3.connect("tcp://127.0.0.1:5558")
push3.send_json({
    "type": "module_register",
    "data": {
        "name": "rogue_module",
        "version": "0.1",
        "pid": 99999,
        "shared_knowledge_base": False
    },
    "source": "p2_test",
    "priority": 5,
    "timestamp": time.time()
})
push3.close()
time.sleep(1)

# 查询是否被拒绝
req2 = ctx.socket(zmq.REQ)
req2.setsockopt(zmq.RCVTIMEO, 3000)
req2.connect("tcp://127.0.0.1:5555")
req2.send_json({"type": "get_status", "session_id": "p2_test"})
r2 = req2.recv_json()
reg_mods2 = r2.get("registered_modules", [])
rogue_found = any(m.get("name") == "rogue_module" for m in reg_mods2)
results.append(("深度绑定拒绝rogue_module", not rogue_found))

# 汇总
print("\n" + "=" * 60)
print("P2 验收结果汇总")
print("=" * 60)
passed = 0
for name, ok in results:
    status = "[PASS]" if ok else "[FAIL]"
    print(f"  {status}: {name}")
    if ok:
        passed += 1

print(f"\n总分: {passed}/{len(results)}")
if passed == len(results):
    print("P2 ALL PASSED!")
else:
    print("Some tests failed")

req.close()
req2.close()
ctx.term()
