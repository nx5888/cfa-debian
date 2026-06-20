#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""诊断TAB空白问题"""

import re

# 读取文件
with open(r'd:\workspace\_memory_\tools\dist\gui\config.html', 'r', encoding='utf-8') as f:
    content = f.read()

print("=" * 60)
print("🔍 TAB空白问题诊断报告")
print("=" * 60)

# 1. 检查所有TAB元素
tabs = re.findall(r'<div id="(tab-[^"]+)" class="tab-content">', content)
print(f"\n📊 找到 {len(tabs)} 个TAB内容区:")
for i, tab in enumerate(tabs, 1):
    print(f"  {i}. {tab}")

# 2. 检查所有导航按钮
buttons = re.findall(r"onclick=\"switchTab\('([^']+)', event\)\"", content)
print(f"\n🔘 找到 {len(buttons)} 个导航按钮:")
for i, btn in enumerate(buttons, 1):
    print(f"  {i}. {btn}")

# 3. 检查对应关系
tab_ids = [t.replace('tab-', '') for t in tabs]
print(f"\n🔗 对应关系检查:")
for btn in buttons:
    if btn in tab_ids:
        print(f"  ✅ '{btn}' - 有对应TAB")
    else:
        print(f"  ❌ '{btn}' - 无对应TAB!")

for tab_id in tab_ids:
    if tab_id in buttons:
        print(f"  ✅ '{tab_id}' - 有导航按钮")
    else:
        print(f"  ❌ '{tab_id}' - 无导航按钮!")

# 4. 检查HTML结构完整性
print(f"\n🏗️  HTML结构检查:")
div_opens = len(re.findall(r'<div[^>]*>', content))
div_closes = len(re.findall(r'</div>', content))
print(f"  <div> 开启: {div_opens}")
print(f"  </div> 关闭: {div_closes}")
if div_opens == div_closes:
    print(f"  ✅ div标签平衡")
else:
    print(f"  ❌ div标签不平衡! 差异: {div_opens - div_closes}")

# 5. 检查关键TAB是否存在
print(f"\n🎯 关键TAB检查:")
critical_tabs = ['tab-config-mgmt', 'tab-templates']
for tab in critical_tabs:
    if tab in content:
        pos = content.find(tab)
        # 检查前后500字符
        snippet = content[max(0, pos-100):pos+200]
        print(f"  ✅ 找到 {tab}")
        print(f"     位置: 第{content[:pos].count(chr(10))+1}行")
        # 检查是否有style="display:none"
        if 'style="display:none"' in snippet or "style='display:none'" in snippet:
            print(f"     ⚠️  发现内联display:none!")
        else:
            print(f"     ✅ 无内联display:none")
    else:
        print(f"  ❌ 未找到 {tab}")

# 6. 检查JavaScript函数
print(f"\n📜 JavaScript函数检查:")
functions = ['switchTab', 'loadTabData', 'loadDefaultsSilent']
for func in functions:
    if f'function {func}' in content:
        print(f"  ✅ {func} 函数已定义")
    else:
        print(f"  ❌ {func} 函数未定义!")

# 7. 检查loadTabData中的case分支
print(f"\n🔀 loadTabData case分支:")
cases = re.findall(r"case '([^']+)':", content)
print(f"  找到 {len(cases)} 个case:")
for case in cases:
    print(f"    - {case}")

# 8. 检查config-mgmt和templates的case
print(f"\n🎯 关键case检查:")
if "case 'config-mgmt':" in content:
    print(f"  ✅ config-mgmt case存在")
else:
    print(f"  ❌ config-mgmt case缺失!")

if "case 'templates':" in content:
    print(f"  ✅ templates case存在")
else:
    print(f"  ❌ templates case缺失!")

print("\n" + "=" * 60)
print("诊断完成")
print("=" * 60)
