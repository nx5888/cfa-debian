# -*- coding: utf-8 -*-
"""第33轮送审：v9.15 → Qwen3.7-Max（3 Must-Fix 全修 + 16 集成测试通过）"""
import sys, os
sys.path.insert(0, r'D:\_memory_\skills\qwen_api')
from qwen_audit import send_to_audit

result = send_to_audit(
    scheme_file=r'D:\_memory_\knowledge_base\analyses\CFA门控体系断裂修复-真实代码送审-v9.15-20260615.md',
    output_file=r'D:\_memory_\knowledge_base\analyses\CFA门控体系断裂修复-千问三问审计报告v33-20260615-Qwen3.7-Max.md'
)
print("DONE, length:", len(result))
