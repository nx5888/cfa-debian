# -*- coding: utf-8 -*-
"""送审 v8.2（Q1-01安全阀+Q2-01部署协议+Q2-02 OSError保护）到 Qwen3.7-Max 做第八轮审计"""
import sys
sys.path.insert(0, r'D:\_memory_')
from skills.qwen_api.qwen_audit import send_to_audit

result = send_to_audit(
    scheme_file=r'D:\_memory_\knowledge_base\analyses\CFA门控体系断裂分析与修复方案-20260615-思雅.md',
    output_file=r'D:\_memory_\knowledge_base\analyses\CFA门控体系断裂修复-千问三问审计报告v8-20260615-Qwen3.7-Max.md'
)
print('OK: 审计结果已保存')
