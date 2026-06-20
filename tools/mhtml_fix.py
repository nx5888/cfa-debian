#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""MHTML转PDF - 提取iframe内容合并"""
import re
from pathlib import Path
from email import policy
from email.parser import Parser

mhtml_path = Path(r"D:\CFA 配置中心 v2.1.mhtml")
output_html = Path(r"D:\CFA 配置中心 v2.1_full.html")

# 解析MHTML
msg = Parser(policy=policy.default).parse(mhtml_path.open(encoding='utf-8', errors='replace'))

parts = []
if msg.is_multipart():
    for part in msg.walk():
        if part.get_content_type() == 'text/html':
            payload = part.get_payload(decode=True)
            if payload:
                html = payload.decode('utf-8', errors='replace')
                location = part.get('Content-Location', '')
                parts.append({'location': location, 'html': html})
                print("[OK] 提取: " + location[:80])

if len(parts) < 2:
    print("[ERROR] 内容不足")
    exit(1)

# 主HTML
main = parts[0]['html']
# iframe内容
frame = parts[1]['html']

# 替换iframe标签为实际内容
main = re.sub(r'<iframe[^>]*>.*?</iframe>', frame, main, flags=re.DOTALL)

# 保存
output_html.write_text(main, encoding='utf-8')
print("[OK] 完整HTML: " + str(output_html))
print("[SIZE] " + str(round(output_html.stat().st_size / 1024, 1)) + " KB")
