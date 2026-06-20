#!/usr/bin/env python3
"""检查 MG 模式状态"""
import requests
import json

BASE_URL = "http://127.0.0.1:8000"

print("=" * 60)
print("CFA 执行模式状态检查")
print("=" * 60)

# 1. 检查当前模式
try:
    r = requests.get(f"{BASE_URL}/api/status")
    status = r.json()
    print(f"\n✅ GUI 服务运行中")
    print(f"   模式: {status.get('mode', '未知')}")
except Exception as e:
    print(f"\n❌ GUI 服务未响应: {e}")

# 2. 检查闸门状态
try:
    r = requests.get(f"{BASE_URL}/api/gates/verify")
    gates = r.json()
    print(f"\n🔒 闸门状态:")
    for gate_id, gate_info in gates.get('gates', {}).items():
        passed = gate_info.get('passed', False)
        required = gate_info.get('required', True)
        status_icon = "✅" if passed else "❌"
        print(f"   {status_icon} {gate_id}: {'通过' if passed else '未通过'} (必需: {'是' if required else '否'})")
except Exception as e:
    print(f"\n❌ 闸门状态获取失败: {e}")

# 3. 检查待审批事项
try:
    r = requests.get(f"{BASE_URL}/api/approve/pending")
    pending = r.json()
    pending_list = pending.get('pending', [])
    print(f"\n📋 待审批事项: {len(pending_list)} 条")
    for item in pending_list:
        print(f"   - {item.get('request_id', '未知')}: {item.get('operation', '未知')} → {item.get('target', '未知')}")
except Exception as e:
    print(f"\n❌ 审批列表获取失败: {e}")

# 4. 检查配置文件
try:
    from pathlib import Path
    config_file = Path(__file__).parent.parent / "config" / "wild_architect.json"
    config = json.loads(config_file.read_text(encoding='utf-8'))
    
    print(f"\n⚙️  配置文件状态:")
    print(f"   野生模式: {'启用' if config.get('enabled') else '关闭'}")
    print(f"   MG 闸门: {'启用' if config.get('mandatory_gate', {}).get('enabled') else '关闭'}")
    print(f"   自动激活: {'是' if config.get('auto_activate') else '否'}")
except Exception as e:
    print(f"\n❌ 配置文件读取失败: {e}")

print("\n" + "=" * 60)
print("结论:")
print("=" * 60)

# 综合判断
config = json.loads(Path(__file__).parent.parent / "config" / "wild_architect.json").read_text(encoding='utf-8')
config = json.loads(config)

if config.get('mandatory_gate', {}).get('enabled'):
    print("✅ MG 模式已启用（配置文件）")
    print("📌 所有高危操作将触发审批流程")
    print("📌 实施质量由闸门保障")
else:
    print("❌ MG 模式未启用")
    print("💡 需要切换到 MG 模式")
