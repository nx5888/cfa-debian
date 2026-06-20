#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""验证审批悬浮窗修复效果 - 依赖自举版本"""
import sys
import urllib.request

print("=" * 60)
print("验证审批悬浮窗修复效果")
print("=" * 60)

# 验证1: JS文件内容
print("\n【验证1】JS文件内容检查")
try:
    r = urllib.request.urlopen('http://localhost:8899/approval-notify.js?v=3', timeout=5)
    content = r.read().decode('utf-8')
    print(f"✅ JS文件请求成功，长度: {len(content)} 字符")
    
    checks = {
        '位置top:80px': 'top: 80px' in content,
        'mousedown事件': 'mousedown' in content,
        'mousemove事件': 'mousemove' in content,
        'preventDefault': 'preventDefault' in content,
        'getBoundingClientRect': 'getBoundingClientRect' in content
    }
    
    for name, result in checks.items():
        status = "✅" if result else "❌"
        print(f"  {status} {name}: {result}")
        
except Exception as e:
    print(f"❌ JS文件请求失败: {e}")
    sys.exit(1)

# 验证2: index.html引用
print("\n【验证2】index.html引用检查")
try:
    r2 = urllib.request.urlopen('http://localhost:8899/', timeout=5)
    html = r2.read().decode('utf-8')
    
    v3_ref = 'approval-notify.js?v=3' in html
    print(f"  {'✅' if v3_ref else '❌'} v=3版本引用: {v3_ref}")
    
except Exception as e:
    print(f"❌ HTML请求失败: {e}")

# 验证3: GUI健康检查
print("\n【验证3】GUI健康检查")
try:
    r3 = urllib.request.urlopen('http://localhost:8899/api/health', timeout=5)
    health = r3.read().decode('utf-8')
    print(f"✅ GUI健康检查通过: {health[:100]}")
except Exception as e:
    print(f"❌ GUI健康检查失败: {e}")

print("\n" + "=" * 60)
print("验证完成")
print("=" * 60)
