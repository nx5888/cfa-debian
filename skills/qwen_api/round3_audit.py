# CFA-RTS V6 第3轮送审脚本
# 使用依赖自举Python，调用本地DeepSeek V4 Pro

import sys
sys.path.insert(0, r'D:\workspace\_memory_\tools')

# 读取prompt
with open(r'D:\workspace\_memory_\audit_prompt_v3.txt', 'r', encoding='utf-8') as f:
    prompt = f.read()

# 导入requests（CFA嵌入式Python已安装）
import requests

# 调用API
resp = requests.post(
    'http://127.0.0.1:8080/v1/chat/completions',
    json={
        'model': 'deepseek-v4-pro',
        'messages': [
            {'role': 'system', 'content': '你是量化交易系统架构师和技术审计专家。请严格按Q1/Q2/Q3三步审计CFA-RTS V6信号验证仲裁层方案v2.1。这是第3轮送审，已修正第2轮指出的3个严重问题（signal_id生成、信号状态机、TTL硬超时）。必须验证修正是否充分，找出其他潜在风险。'},
            {'role': 'user', 'content': prompt}
        ],
        'max_tokens': 8000,
        'temperature': 0.1
    },
    headers={
        'Authorization': 'Bearer sk-QpaJZdctziX4dRI7hndzrSH11zgwfjX0tuvIzTDs2hGocmO3',
        'Content-Type': 'application/json'
    },
    timeout=180
)

data = resp.json()
result = data['choices'][0]['message']['content']

# 保存结果
with open(r'D:\workspace\_memory_\千问三问审计_CFA-RTS_V6_第3轮.txt', 'w', encoding='utf-8') as f:
    f.write(result)

print(f"✅ 第3轮审计完成！结果长度: {len(result)} 字符")
print(f"保存位置: .\\千问三问审计_CFA-RTS_V6_第3轮.txt")
