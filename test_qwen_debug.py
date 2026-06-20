#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""调试千问API调用"""

import sys, os, json
os.environ['QWEN_API_HOST'] = '127.0.0.1'
os.environ['QWEN_API_KEY'] = 'sk-pUaCtoMsnrSKLNa2Wlc4HKUw6wZ1WT0pnNct87M3FrSBXrQh'
os.environ['QWEN_FALLBACK_HOSTS'] = ''

sys.path.insert(0, 'tools')
from _qwen_harness import _call_qwen, _MODEL_CHAIN

print("测试 _call_qwen 函数...")
print("MODEL_CHAIN:", _MODEL_CHAIN.get("default"))

messages = [
    {"role": "system", "content": "你是测试助手"},
    {"role": "user", "content": "说你好"}
]

print("\n调用API...")
ok, text = _call_qwen(messages, timeout=15)

if ok:
    print("[OK] 成功！")
    print("返回:", text[:200])
else:
    print("[FAIL] 失败")
    print("错误:", text)
