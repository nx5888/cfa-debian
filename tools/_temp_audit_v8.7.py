# -*- coding: utf-8 -*-
"""送审 v8.7 — 使用正确 API"""
import sys, os
sys.path.insert(0, r'D:\_memory_')
from skills.qwen_api.qwen_audit import send_to_audit

# 方案文件路径
doc_path = r'D:\_memory_\knowledge_base\analyses\CFA门控体系断裂分析与修复方案-20260615-思雅.md'
output_path = r'D:\_memory_\knowledge_base\analyses\CFA门控体系断裂修复-千问三问审计报告v14-20260615-Qwen3.7-Max.md'

# 送审
result = send_to_audit(
    scheme_file=doc_path,
    output_file=output_path
)

# 保存 v14
print("=== AUDIT COMPLETE ===")
print(f"Result length: {len(result)} chars")
print(f"Saved to: v14")

# Print first 2000 chars as summary
print("=== FIRST 2000 CHARS ===")
print(result[:2000])
