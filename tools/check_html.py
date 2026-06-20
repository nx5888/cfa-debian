#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""检查HTML结构"""

from html.parser import HTMLParser

class HTMLValidator(HTMLParser):
    def __init__(self):
        super().__init__()
        self.stack = []
        self.errors = []
    
    def handle_starttag(self, tag, attrs):
        if tag not in ['br', 'hr', 'img', 'input', 'meta', 'link']:
            self.stack.append(tag)
    
    def handle_endtag(self, tag):
        if tag in ['br', 'hr', 'img', 'input', 'meta', 'link']:
            return
        if self.stack and self.stack[-1] == tag:
            self.stack.pop()
        else:
            self.errors.append(f'Unexpected closing tag: {tag}')

# 读取文件
with open(r'd:\workspace\_memory_\tools\dist\gui\config.html', 'r', encoding='utf-8') as f:
    content = f.read()

# 验证
validator = HTMLValidator()
validator.feed(content)

if validator.stack:
    print(f'❌ 未闭合的标签: {validator.stack[-10:]}')
elif validator.errors:
    print(f'❌ 错误: {validator.errors[:5]}')
else:
    print('✅ HTML结构正常')

# 检查TAB元素
import re
tabs = re.findall(r'id="(tab-[^"]+)" class="tab-content"', content)
print(f'\n📊 找到 {len(tabs)} 个TAB:')
for tab in tabs:
    print(f'  - {tab}')

# 检查导航按钮
buttons = re.findall(r"onclick=\"switchTab\('([^']+)'", content)
print(f'\n🔘 找到 {len(buttons)} 个导航按钮:')
for btn in buttons:
    print(f'  - {btn}')

# 检查缺失的对应
tab_ids = [t.replace('tab-', '') for t in tabs]
missing_tabs = set(buttons) - set(tab_ids)
missing_buttons = set(tab_ids) - set(buttons)

if missing_tabs:
    print(f'\n⚠️  有TAB但没有导航按钮: {missing_tabs}')
if missing_buttons:
    print(f'\n⚠️  有导航按钮但没有TAB: {missing_buttons}')
if not missing_tabs and not missing_buttons:
    print('\n✅ TAB和导航按钮完全匹配')
