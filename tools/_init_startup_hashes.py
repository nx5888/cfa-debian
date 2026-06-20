#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
初始化启动协议文件的SHA256哈希
用于Phase 1：将启动文件加入redline_gate保护清单
"""
import os
import hashlib
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
HASH_DIR = BASE_DIR / "_cache" / "redline_hashes"

# 启动协议核心文件
STARTUP_FILES = [
    ("AGENTS_L0.md", BASE_DIR),
    ("AGENTS_L1.md", BASE_DIR),
    ("PHYSICAL_GATE.md", BASE_DIR),
    ("verify_startup_files.py", BASE_DIR / "tools"),
    ("_layered_loader.py", BASE_DIR / "tools"),
    ("cfamonitor.py", BASE_DIR / "tools"),
]

def compute_hash(filepath: Path) -> str:
    """计算文件SHA256哈希"""
    sha256 = hashlib.sha256()
    with open(filepath, 'rb') as f:
        for chunk in iter(lambda: f.read(8192), b''):
            sha256.update(chunk)
    return sha256.hexdigest()

def main():
    print("=" * 60)
    print("CFA 启动协议文件哈希初始化（Phase 1）")
    print("=" * 60)
    
    os.makedirs(HASH_DIR, exist_ok=True)
    
    for filename, file_dir in STARTUP_FILES:
        filepath = file_dir / filename
        
        if not filepath.exists():
            print(f"[SKIP] 文件不存在: {filename}")
            continue
        
        hash_value = compute_hash(filepath)
        hashpath = HASH_DIR / f"{filename}.sha256"
        
        with open(hashpath, 'w', encoding='utf-8') as f:
            f.write(hash_value)
        
        print(f"[OK] 已生成: {filename}")
        print(f"     SHA256: {hash_value}")
    
    print("=" * 60)
    print("[OK] 启动协议文件哈希初始化完成")
    print("=" * 60)

if __name__ == "__main__":
    main()
