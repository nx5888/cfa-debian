# -*- coding: utf-8 -*-
"""送审 v8.9 — 修完 3 MUST"""
import sys
sys.path.insert(0, r'D:\_memory_')
from skills.qwen_api.qwen_audit import send_to_audit

doc_path = r'D:\_memory_\knowledge_base\analyses\CFA门控体系断裂分析与修复方案-20260615-思雅.md'
output_path = r'D:\_memory_\knowledge_base\analyses\CFA门控体系断裂修复-千问三问审计报告v16-20260615-Qwen3.7-Max.md'

result = send_to_audit(scheme_file=doc_path, output_file=output_path)

summary_path = r'D:\_memory_\tools\_temp_v16_summary.txt'
with open(summary_path, 'w', encoding='utf-8') as f:
    f.write(result[:3000])
print(f"v16 audit done. Result length: {len(result)}")
print("Summary saved.")
