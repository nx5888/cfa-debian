#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""详细调试千问API调用链"""

import sys, os, json
os.environ['QWEN_API_HOST'] = '127.0.0.1'
os.environ['QWEN_API_KEY'] = 'sk-pUaCtoMsnrSKLNa2Wlc4HKUw6wZ1WT0pnNct87M3FrSBXrQh'
os.environ['QWEN_FALLBACK_HOSTS'] = ''

sys.path.insert(0, 'tools')
from _qapi_config import get_api_hosts, MODEL_CHAIN, validate_response
from urllib.request import Request, urlopen

ALL_HOSTS = get_api_hosts()

print("API Hosts:", ALL_HOSTS)
print("Models:", MODEL_CHAIN.get("default"))
print()

messages = [
    {"role": "system", "content": "你是测试助手"},
    {"role": "user", "content": "说你好"}
]

for host, port, key in ALL_HOSTS:
    for model in MODEL_CHAIN.get("default"):
        print("测试 {}:{} / {}".format(host, port, model))
        url = "http://{}:{}/v1/chat/completions".format(host, port)
        body = json.dumps({
            "model": model,
            "messages": messages,
            "max_tokens": 50,
            "temperature": 0.3,
        }, ensure_ascii=False).encode('utf-8')
        
        req = Request(url, data=body, headers={
            "Content-Type": "application/json",
            "Authorization": "Bearer " + key
        })
        
        try:
            resp = urlopen(req, timeout=10)
            data = json.loads(resp.read().decode('utf-8'))
            text = data['choices'][0]['message']['content'].strip()
            
            print("  返回:", text[:100])
            print("  验证:", validate_response(text))
            
            if validate_response(text):
                print("  [OK] 成功！")
                sys.exit(0)
            else:
                print("  [FAIL] 验证失败，跳过")
                
        except Exception as e:
            print("  [FAIL] 异常:", str(e)[:80])
            continue

print("\n全部失败！")
