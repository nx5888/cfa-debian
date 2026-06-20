import requests, sys, codecs

try:
    print("正在调用DeepSeek V4 Pro（第5轮终审）...", file=sys.stderr)
    
    # 读取送审prompt
    with open('D:/workspace/_memory_/audit_prompt_v5.txt', encoding='utf-8') as f:
        prompt = f.read()
    
    resp = requests.post(
        'http://127.0.0.1:8080/v1/chat/completions',
        json={
            'model': 'deepseek-v4-pro',
            'messages': [
                {'role': 'system', 'content': '你是量化交易系统架构师和技术审计专家。请执行第5轮终审，验证v2.3方案对v2.2审计报告中两个基本闭合问题的补充设计规格是否充分。'},
                {'role': 'user', 'content': prompt}
            ],
            'max_tokens': 8000,
            'temperature': 0.1
        },
        headers={'Authorization': 'Bearer sk-QpaJZdctziX4dRI7hndzrSH11zgwfjX0tuvIzTDs2hGocmO3'},
        timeout=180
    )
    
    print(f"API响应状态: {resp.status_code}", file=sys.stderr)
    data = resp.json()
    result = data['choices'][0]['message']['content']
    
    # 用UTF-8-BOM保存，保护中文不被损坏
    with open('D:/workspace/_memory_/千问三问审计_CFA-RTS_V6_v2.3_第5轮终审.txt', 'w', encoding='utf-8-sig') as f:
        f.write(result)
    
    print("✅ 第5轮终审完成！结果已保存到 千问三问审计_CFA-RTS_V6_v2.3_第5轮终审.txt", file=sys.stderr)
    print(result)
    
except Exception as e:
    print(f"❌ 错误: {e}", file=sys.stderr)
    sys.exit(1)
