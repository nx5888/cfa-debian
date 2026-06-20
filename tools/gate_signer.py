#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
gate_signer.py - CFA闸门状态签名工具
=====================================
功能：
1. 框架用私钥对闸门状态签名
2. Agent验证签名，无法伪造状态

用法：
  python gate_signer.py --sign '{"gate": "redline", "enabled": true}'    # 签名（框架调用）
  python gate_signer.py --verify '{"gate": "redline", "enabled": true, "signature": "xxx"}'  # 验签（Agent调用）
"""
import sys
import os
import json
import hashlib
import hmac
from datetime import datetime

# 密钥（框架持有，Agent不知道）
SECRET_KEY = os.environ.get("CFA_GATE_SECRET", "BossR_Gate_2026_Secret_Key")

def sign_state(state_dict: dict) -> str:
    """对闸门状态签名"""
    # 添加时间戳
    state_dict["timestamp"] = datetime.now().isoformat()
    
    # 序列化
    message = json.dumps(state_dict, sort_keys=True, ensure_ascii=False)
    
    # HMAC-SHA256签名
    signature = hmac.new(
        SECRET_KEY.encode('utf-8'),
        message.encode('utf-8'),
        hashlib.sha256
    ).hexdigest()
    
    state_dict["signature"] = signature
    return json.dumps(state_dict, ensure_ascii=False, indent=2)

def verify_state(signed_state: dict) -> bool:
    """验证闸门状态签名"""
    try:
        # 提取签名
        signature = signed_state.pop("signature", None)
        if not signature:
            return False
        
        # 重新计算签名
        message = json.dumps(signed_state, sort_keys=True, ensure_ascii=False)
        expected = hmac.new(
            SECRET_KEY.encode('utf-8'),
            message.encode('utf-8'),
            hashlib.sha256
        ).hexdigest()
        
        return hmac.compare_digest(signature, expected)
    except Exception:
        return False

if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="CFA闸门状态签名")
    parser.add_argument("--sign", type=str, help="签名状态（JSON字符串）")
    parser.add_argument("--verify", type=str, help="验证签名（JSON字符串）")
    
    args = parser.parse_args()
    
    if args.sign:
        state = json.loads(args.sign)
        print(sign_state(state))
    elif args.verify:
        state = json.loads(args.verify)
        ok = verify_state(state)
        print(json.dumps({"valid": ok}, ensure_ascii=False))
    else:
        parser.print_help()
