#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""直接使用本地API发起千问三问Q1验证"""

import sys, os, json

# 必须在导入_qapi_config之前设置环境变量
os.environ['QWEN_API_HOST'] = '127.0.0.1'
os.environ['QWEN_API_PORT'] = '8080'
os.environ['QWEN_API_KEY'] = 'sk-QpaJZdctziX4dRI7hndzrSH11zgwfjX0tuvIzTDs2hGocmO3'
os.environ['QWEN_FALLBACK_HOSTS'] = ''  # 禁用fallback

sys.path.insert(0, 'tools')
from _qwen_harness import stage_plan

question = """为CFA数字盘古设计黑客攻防系统，防御5大AI特有风险：

1. 提示词注入攻击 - 输入过滤+意图识别+权限验证
2. 知识投毒攻击 - SHA256校验+物理闸门+来源追溯
3. 模型劫持攻击 - 多模型交叉验证+行为基线监控
4. 越权操作 - HMAC加密凭证+权限分级
5. 数据泄露 - 网络监控+敏感数据标记

方案还包含：
- 蜜罐系统（虚假API端点+虚假凭证+蜜罐文件）
- AI红蓝对抗（自动演练+持续进化）
- 攻击溯源（完整画像+黑名单）

请审查方案合理性。"""

print("=" * 60)
print("千问三问 Q1: 方案审计")
print("=" * 60)
print("\n提交方案...")

result = stage_plan(question)

print("\n结果:")
print("  通过: {}".format(result.get('passed')))
print("  阶段: {}".format(result.get('stage')))
print("\n摘要:")
print(result.get('summary', '')[:500])

if result.get('detail'):
    print("\n" + "=" * 60)
    print("详细评审:")
    print("=" * 60)
    print(result['detail'])

print("\n" + "=" * 60)
