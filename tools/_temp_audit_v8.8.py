# -*- coding: utf-8 -*-
"""送审 v8.8 — 最终轮"""
import sys, os
sys.path.insert(0, r'D:\_memory_')
from skills.qwen_api.qwen_audit import send_to_audit

doc_path = r'D:\_memory_\knowledge_base\analyses\CFA门控体系断裂分析与修复方案-20260615-思雅.md'
output_path = r'D:\_memory_\knowledge_base\analyses\CFA门控体系断裂修复-千问三问审计报告v15-20260615-Qwen3.7-Max.md'

result = send_to_audit(
    scheme_file=doc_path,
    output_file=output_path
)

print(f"Done. Result length: {len(result)} chars")
# Save summary
summary_path = r'D:\_memory_\tools\_temp_audit_v15_summary.txt'
with open(summary_path, 'w', encoding='utf-8') as f:
    f.write(result[:5000])
print("Summary saved")
