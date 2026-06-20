#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""直接使用本地deepseek发起千问三问Q1验证（简化版）"""

from urllib.request import Request, urlopen
import json, os, sys

# API配置
API_HOST = "127.0.0.1"
API_PORT = "8080"
API_KEY = "sk-QpaJZdctziX4dRI7hndzrSH11zgwfjX0tuvIzTDs2hGocmO3"

# 方案内容
question = """为CFA数字盘古设计黑客攻防系统，防御5大AI特有风险：

1. 提示词注入攻击 - 输入过滤+意图识别+权限验证
2. 知识投毒攻击 - SHA256校验+物理闸门+来源追溯  
3. 模型劫持攻击 - 多模型交叉验证+行为基线监控
4. 越权操作 - HMAC加密凭证+权限分级
5. 数据泄露 - 网络监控+敏感数据标记

方案还包含蜜罐系统和AI红蓝对抗。

请审查方案合理性。"""

# 系统提示词
system_prompt = """你是一个架构评审专家。用户将提出一个变更方案。
请严格审查以下维度：
1. 方案完整性：有没有缺失步骤？
2. 边界情况：极端输入/并发/错误处理？
3. 兼容性：是否破坏现有功能？
4. 资源消耗：性能/内存/磁盘影响？
5. 安全性：权限/数据泄露风险？

如果方案通过，回复格式：
【通过】
理由：...
建议：...

如果方案有问题，回复格式：
【否决】
风险：...
必须修改：...
建议方案：..."""

# 调用API
url = "http://{}:{}/v1/chat/completions".format(API_HOST, API_PORT)
body = json.dumps({
    "model": "deepseek-v4-flash",
    "messages": [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": "审查方案：" + question}
    ],
    "max_tokens": 2000,
    "temperature": 0.3
}).encode('utf-8')

req = Request(url, data=body, headers={
    "Content-Type": "application/json",
    "Authorization": "Bearer " + API_KEY
})

print("=" * 60)
print("千问三问 Q1: 方案审计")
print("=" * 60)
print("\n提交方案...")

try:
    resp = urlopen(req, timeout=60)
    data = json.loads(resp.read())
    text = data['choices'][0]['message']['content']
    
    passed = "【通过】" in text
    
    print("\n结果:")
    print("  通过: {}".format(passed))
    print("  阶段: Q1")
    
    print("\n" + "=" * 60)
    print("详细评审:")
    print("=" * 60)
    # 处理可能的emoji
    print(text.encode('gbk', 'ignore').decode('gbk'))
    
    # 写入Q1_PLAN.md
    cache_dir = os.path.join(os.path.dirname(__file__), '_cache')
    os.makedirs(cache_dir, exist_ok=True)
    q1_file = os.path.join(cache_dir, 'Q1_PLAN.md')
    
    with open(q1_file, 'w', encoding='utf-8') as f:
        f.write("# Q1_PLAN.md - 方案审计\n\n")
        f.write("## 方案原文\n{}\n\n".format(question[:200]))
        f.write("## 千问审查结果\n{}\n\n".format("通过" if passed else "否决"))
        f.write("## 审查详情\n{}\n".format(text))
    
    print("\n" + "=" * 60)
    print("已保存到: {}".format(q1_file))
    
except Exception as e:
    print("\n[FAIL] 失败: {}".format(str(e)))
    sys.exit(1)
