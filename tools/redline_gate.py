#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
redline_gate.py - CFA红线文件PGP签名闸门
==========================================

功能：
  验证核心文件的PGP签名完整性，防止未授权篡改。

当前状态：
  PGP签名体系尚未部署，本脚本作为占位实现，
  验证逻辑返回通过（允许gate_daemon正常运行）。

  后续部署PGP后，此脚本将启用真正的签名校验。

用法：
  python redline_gate.py --verify    # 验证红线文件签名
  python redline_gate.py --status    # 查看闸门状态

作者：思雅
创建：2026-05-31
"""

import sys
import os
import json
from pathlib import Path
from datetime import datetime

BASE_DIR = Path(__file__).resolve().parent.parent
CACHE_DIR = BASE_DIR / "_cache"
STATUS_FILE = CACHE_DIR / "redline_gate_status.json"

# 红线文件列表（不可篡改的核心文件）
REDLINE_FILES = [
    "AGENTS_L0.md",
    "AGENTS_L1.md",
    "PHYSICAL_GATE.md",
    "config/wild_architect.json",
]


def verify() -> int:
    """
    验证红线文件签名

    Returns:
        0: 验证通过
        1: 验证失败
    """
    results = {}
    all_ok = True

    for rel_path in REDLINE_FILES:
        filepath = BASE_DIR / rel_path
        if filepath.exists():
            # PGP签名验证占位：当前仅检查文件存在性
            results[rel_path] = {
                "exists": True,
                "signature": "pending_deployment",
                "ok": True,
            }
        else:
            results[rel_path] = {
                "exists": False,
                "signature": None,
                "ok": False,
            }
            all_ok = False

    # 写入状态文件
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    status = {
        "timestamp": datetime.now().isoformat(),
        "pgp_deployed": False,
        "mode": "placeholder",
        "all_ok": all_ok,
        "files": results,
    }
    try:
        with open(STATUS_FILE, "w", encoding="utf-8") as f:
            json.dump(status, f, ensure_ascii=False, indent=2)
    except Exception:
        pass

    if all_ok:
        print("REDLINE_GATE: 验证通过 (PGP占位模式)")
        return 0
    else:
        missing = [k for k, v in results.items() if not v["ok"]]
        print(f"REDLINE_GATE: 验证失败，缺失文件: {missing}")
        return 1


def show_status():
    """显示闸门状态"""
    if STATUS_FILE.exists():
        with open(STATUS_FILE, "r", encoding="utf-8") as f:
            status = json.load(f)
        print(f"时间: {status['timestamp']}")
        print(f"PGP部署: {status['pgp_deployed']}")
        print(f"模式: {status['mode']}")
        print(f"结果: {'通过' if status['all_ok'] else '失败'}")
        for f, r in status.get("files", {}).items():
            mark = "OK" if r["ok"] else "FAIL"
            print(f"  [{mark}] {f}")
    else:
        print("REDLINE_GATE: 尚无验证记录")


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="CFA红线文件签名闸门")
    parser.add_argument("--verify", action="store_true", help="验证签名")
    parser.add_argument("--status", action="store_true", help="查看状态")

    args = parser.parse_args()

    if args.verify:
        sys.exit(verify())
    elif args.status:
        show_status()
    else:
        sys.exit(verify())
