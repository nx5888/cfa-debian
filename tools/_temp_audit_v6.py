# -*- coding: utf-8 -*-
"""送审 v8.0（含系统说明+CFA全称消歧）到 Qwen3.7-Max 做第六轮千问三问审计"""
import sys
sys.path.insert(0, r'D:\_memory_')
from skills.qwen_api.qwen_audit import send_to_audit

result = send_to_audit(
    scheme_file=r'D:\_memory_\knowledge_base\analyses\CFA门控体系断裂分析与修复方案-20260615-思雅.md',
    output_file=r'D:\_memory_\knowledge_base\analyses\CFA门控体系断裂修复-千问三问审计报告v6-20260615-Qwen3.7-Max.md'
)
print('OK: 审计结果已保存')
