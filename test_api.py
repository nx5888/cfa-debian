#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""测试千问API连通性"""

import sys
sys.path.insert(0, 'tools')
from _qapi_config import get_api_hosts, validate_response
from urllib.request import Request, urlopen
import json

print("=" * 60)
print("测试千问API连通性")
print("=" * 60)

hosts = get_api_hosts()
print("\n共{}个API端点：".format(len(hosts)))

for i, (host, port, key) in enumerate(hosts, 1):
    print("\n[{}] {}:{}".format(i, host, port))
    try:
        url = "http://{}:{}/v1/models".format(host, port)
        req = Request(url, headers={"Authorization": "Bearer " + key})
        resp = urlopen(req, timeout=5)
        data = json.loads(resp.read())
        model_count = len(data.get('data', []))
        print("   [OK] 连通！模型数: {}".format(model_count))
        
        # 测试实际调用
        print("   测试调用API...", end=" ")
        chat_url = "http://{}:{}/v1/chat/completions".format(host, port)
        body = json.dumps({
            "model": "deepseek-v4-flash",
            "messages": [{"role": "user", "content": "说一个字"}],
            "max_tokens": 10,
            "temperature": 0.1
        }).encode('utf-8')
        
        req2 = Request(chat_url, data=body, headers={
            "Content-Type": "application/json",
            "Authorization": "Bearer " + key
        })
        resp2 = urlopen(req2, timeout=10)
        result = json.loads(resp2.read())
        text = result['choices'][0]['message']['content']
        if validate_response(text):
            print("[OK] 调用成功！返回: {}".format(text))
        else:
            print("[FAIL] 返回无效: {}".format(text[:50]))
            
    except Exception as e:
        print("   [FAIL] 失败: {}".format(str(e)[:100]))

print("\n" + "=" * 60)
