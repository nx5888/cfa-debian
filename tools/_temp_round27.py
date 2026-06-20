# -*- coding: utf-8 -*-
"""第27轮送审：v9.10 → Qwen3.7-Max"""
import sys, os
sys.path.insert(0, r'D:\_memory_\skills\qwen_api')
from qwen_audit import send_to_audit

result = send_to_audit(
    scheme_file=r'D:\_memory_\knowledge_base\analyses\CFA门控体系断裂修复方案-v9.10-20260615-思雅.md',
    output_file=r'D:\_memory_\knowledge_base\analyses\CFA门控体系断裂修复-千问三问审计报告v27-20260615-Qwen3.7-Max.md'
)
print("DONE, length:", len(result))
