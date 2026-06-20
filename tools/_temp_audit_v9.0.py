# -*- coding: utf-8 -*-
"""送审 v9.0 — 4 MUST 全部修完"""
import sys
sys.path.insert(0, r'D:\_memory_')
from skills.qwen_api.qwen_audit import send_to_audit

doc_path = r'D:\_memory_\knowledge_base\analyses\CFA门控体系断裂分析与修复方案-20260615-思雅.md'
output_path = r'D:\_memory_\knowledge_base\analyses\CFA门控体系断裂修复-千问三问审计报告v17-20260615-Qwen3.7-Max.md'

# First update version in doc
with open(doc_path, 'r', encoding='utf-8') as f:
    doc = f.read()
doc = doc.replace('v8.9', 'v9.0')
with open(doc_path, 'w', encoding='utf-8') as f:
    f.write(doc)

result = send_to_audit(scheme_file=doc_path, output_file=output_path)

summary_path = r'D:\_memory_\tools\_temp_v17_result.txt'
with open(summary_path, 'w', encoding='utf-8') as f:
    f.write(result[:2000])
print(f'v17 audit completed. Result length: {len(result)}')
