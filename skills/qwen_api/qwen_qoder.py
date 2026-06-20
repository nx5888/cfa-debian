#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
qwen_qoder.py — CFA Agent专用qwen_api调用脚本

只走本地127.0.0.1:8080，不fallback其他服务器
API Key: sk-QpaJZdctziX4dRI7hndzrSH11zgwfjX0tuvIzTDs2hGocmO3

用法：
  python qwen_qoder.py "问题"
  python qwen_qoder.py -s "方案审查"
  python qwen_qoder.py -c "代码审查"
  python qwen_qoder.py -m deepseek-v4-pro "问题"
"""

import json, sys, os, requests

# 安全输出
sys.stdout.reconfigure(encoding='utf-8', errors='replace')

# 本地API配置
API_HOST = "127.0.0.1"
API_PORT = "8080"
API_KEY = "sk-QpaJZdctziX4dRI7hndzrSH11zgwfjX0tuvIzTDs2hGocmO3"

SYSTEM_PROMPTS = {
    "default": "你是一个有经验的软件工程师。请提供直接、简洁、有深度的回答。",
    "coder": "你是一个代码审查专家。仔细审查代码，找bug/性能/安全/边界问题，按严重程度排序。",
    "scheme": "你是一个架构评审专家。仔细审查方案，找盲点/风险/边界情况/资源消耗/可维护性问题。",
    "debug": "你是一个调试专家。分析错误信息和上下文，推断根因和修复方案。",
}


def call_qwen(text, mode="default", system_prompt=None, model="deepseek-v4-pro"):
    """调用qwen API"""
    url = f"http://{API_HOST}:{API_PORT}/v1/chat/completions"
    
    sp = system_prompt or SYSTEM_PROMPTS.get(mode, SYSTEM_PROMPTS["default"])
    
    messages = [
        {"role": "system", "content": sp},
        {"role": "user", "content": text}
    ]
    
    body = {
        "model": model,
        "messages": messages,
        "temperature": 0.1,
        "max_tokens": 8000
    }
    
    try:
        print(f"[调试] 正在调用API: {url}", file=sys.stderr)
        print(f"[调试] 模型: {model}", file=sys.stderr)
        
        resp = requests.post(url, json=body, headers={
            "Authorization": f"Bearer {API_KEY}",
            "Content-Type": "application/json"
        }, timeout=120)
        
        print(f"[调试] 响应状态码: {resp.status_code}", file=sys.stderr)
        
        data = resp.json()
        
        # 提取回复
        if 'choices' in data and len(data['choices']) > 0:
            return data['choices'][0]['message']['content']
        else:
            return f"[API返回异常] {data}"
            
    except requests.exceptions.RequestException as e:
        return f"[请求错误] {str(e)}"
    except Exception as e:
        return f"[未知错误] {str(e)}"


def main():
    import argparse
    parser = argparse.ArgumentParser(description="Qwen API调用 (CFA Agent专用)")
    parser.add_argument("text", nargs="*", help="文本")
    parser.add_argument("-s", "--scheme", action="store_true", help="方案审查模式")
    parser.add_argument("-c", "--code", action="store_true", help="代码审查模式")
    parser.add_argument("-d", "--debug", action="store_true", help="Debug模式")
    parser.add_argument("-m", "--model", type=str, default="deepseek-v4-pro", help="指定模型")
    args = parser.parse_args()

    if not args.text:
        parser.print_help()
        return

    text = " ".join(args.text)
    
    mode = "default"
    if args.scheme:
        mode = "scheme"
    elif args.code:
        mode = "coder"
    elif args.debug:
        mode = "debug"

    result = call_qwen(text, mode=mode, model=args.model)
    print(result)


if __name__ == "__main__":
    main()
