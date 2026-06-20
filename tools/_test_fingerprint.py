#!/usr/bin/env python3
"""测试WMIC硬件指纹采集"""
import subprocess
import hashlib

def wmic_query(class_alias, prop):
    """执行 wmic <alias> get <prop> /format:csv, 返回第一个非空值"""
    try:
        result = subprocess.run(
            ["wmic", class_alias, "get", prop, "/format:csv"],
            capture_output=True, text=False, timeout=10, encoding='utf-8', errors='replace'
        )
        if result.returncode != 0:
            print(f"  ❌ WMIC {class_alias} 返回错误码: {result.returncode}")
            if result.stderr:
                print(f"  错误: {result.stderr.decode('ascii', errors='replace')[:200]}")
            return None
        # wmic 输出是 ASCII/UTF-8，但 \r\r\n 换行
        text = result.stdout.decode('ascii', errors='replace')
        print(f"  📄 WMIC原始输出: {repr(text[:200])}")
        for line in text.splitlines():
            line = line.strip()
            if not line:
                continue
            parts = line.split(',')
            if len(parts) >= 2:
                val = parts[1].strip()
                if val and val != prop:
                    print(f"  ✅ 提取到值: {val}")
                    return val
    except Exception as e:
        print(f"  ❌ 异常: {e}")
        return None
    return None

print("=" * 60)
print("测试WMIC硬件指纹采集")
print("=" * 60)

print("\n[维度1] 主板 UUID (CSPRODUCT)")
uuid = wmic_query("CSPRODUCT", "UUID")

print("\n[维度2] 系统盘序列号 (DISKDRIVE)")
disk_serial = wmic_query("DISKDRIVE", "SerialNumber")

print("\n[维度3] MAC 地址 (NIC)")
mac = wmic_query("NIC", "MACAddress")

print("\n" + "=" * 60)
print("指纹生成")
print("=" * 60)

components = []
if uuid:
    components.append(uuid)
if disk_serial:
    components.append(disk_serial.strip())
if mac:
    components.append(mac)

print(f"\n采集到的组件数: {len(components)}")
for i, comp in enumerate(components, 1):
    print(f"  {i}. {comp}")

if components:
    raw = "|".join(components)
    fp = hashlib.sha256(raw.encode()).hexdigest()
    hardware_id = f"CFA-{fp[:16].upper()}-{fp[16:32].upper()}"
    
    print(f"\n✅ 硬件指纹: {hardware_id}")
else:
    print("\n❌ 所有维度采集失败！")
