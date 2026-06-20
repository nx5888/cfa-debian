# -*- coding: utf-8 -*-
"""
CFA-RTS V6 第3轮千问三问送审脚本
直接调用DeepSeek V4 Pro API，不使用PowerShell长命令
"""

import sys
import os

# 依赖自举：使用CFA嵌入式Python
PYTHON_PATH = r"D:\workspace\_memory_\deps_tools\python\python.exe"

print("=" * 60)
print("CFA-RTS V6 第3轮千问三问送审")
print("=" * 60)
print()

# 读取送审prompt
prompt_file = r"D:\workspace\_memory_\audit_prompt_v3.txt"
output_file = r"D:\workspace\_memory_\千问三问审计_CFA-RTS_V6_第3轮.txt"

print(f"读取送审prompt: {prompt_file}")
with open(prompt_file, 'r', encoding='utf-8') as f:
    prompt_content = f.read()

print(f"Prompt长度: {len(prompt_content)} 字符")
print()

# 导入requests
try:
    import requests
except ImportError:
    print("❌ 缺少requests模块，正在安装...")
    os.system(f'"{PYTHON_PATH}" -m pip install requests -q')
    import requests

# API配置
API_URL = "http://127.0.0.1:8080/v1/chat/completions"
API_KEY = "sk-QpaJZdctziX4dRI7hndzrSH11zgwfjX0tuvIzTDs2hGocmO3"

print("正在调用DeepSeek V4 Pro API...")
print(f"端点: {API_URL}")
print(f"模型: deepseek-v4-pro")
print()

try:
    # 调用API
    response = requests.post(
        API_URL,
        json={
            'model': 'deepseek-v4-pro',
            'messages': [
                {
                    'role': 'system',
                    'content': '你是量化交易系统架构师和技术审计专家。请严格按Q1/Q2/Q3三步审计CFA-RTS V6信号验证仲裁层方案v2.1。这是第3轮送审，已修正第2轮指出的3个严重问题（signal_id生成、信号状态机、TTL硬超时）。必须验证修正是否充分，找出其他潜在风险。'
                },
                {
                    'role': 'user',
                    'content': prompt_content
                }
            ],
            'max_tokens': 8000,
            'temperature': 0.1
        },
        headers={
            'Authorization': f'Bearer {API_KEY}',
            'Content-Type': 'application/json'
        },
        timeout=180  # 3分钟超时
    )
    
    response.raise_for_status()
    data = response.json()
    
    # 提取审计结果
    if 'choices' not in data or len(data['choices']) == 0:
        print(f"❌ API返回异常: {data}")
        sys.exit(1)
    
    audit_result = data['choices'][0]['message']['content']
    
    print(f"✅ API响应成功，结果长度: {len(audit_result)} 字符")
    print()
    
    # 保存到文件
    print(f"保存审计结果到: {output_file}")
    with open(output_file, 'w', encoding='utf-8') as f:
        f.write(audit_result)
    
    print()
    print("=" * 60)
    print("✅ 第3轮审计完成！")
    print(f"结果文件: {output_file}")
    print("=" * 60)
    
except requests.exceptions.Timeout:
    print("❌ API调用超时（180秒）")
    sys.exit(1)
except requests.exceptions.RequestException as e:
    print(f"❌ API调用失败: {e}")
    sys.exit(1)
except Exception as e:
    print(f"❌ 未知错误: {e}")
    sys.exit(1)
