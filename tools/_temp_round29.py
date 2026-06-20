# -*- coding: utf-8 -*-
"""第29轮送审：v9.11-real-code → Qwen3.7-Max（真实代码，非伪代码）"""
import sys, os
sys.path.insert(0, r'D:\_memory_\skills\qwen_api')
from qwen_audit import send_to_audit

result = send_to_audit(
    scheme_file=r'D:\_memory_\knowledge_base\analyses\CFA门控体系断裂修复-真实代码送审-v9.11-real-code-20260615.md',
    output_file=r'D:\_memory_\knowledge_base\analyses\CFA门控体系断裂修复-千问三问审计报告v29-20260615-Qwen3.7-Max.md'
)
print("DONE, length:", len(result))
