#!/usr/bin/env python3
"""
知识资产归档系统快速健康检查 (<1.5s)
用于新AI挂载时的Phase 0.55极速自检
"""

import sys
from pathlib import Path

# 强制控制台输出使用UTF-8编码(避免Windows GBK错误)
if sys.stdout.encoding != 'utf-8':
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
if sys.stderr.encoding != 'utf-8':
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')

def quick_check():
    """快速检查(仅验证核心状态)"""
    # 兼容多种执行路径: 从_memory_/或_memory_/tools/执行
    script_dir = Path(__file__).parent
    if script_dir.name == "tools":
        kb_path = script_dir.parent / "knowledge_base"
    else:
        kb_path = script_dir / "knowledge_base"
    
    index_file = kb_path / "INDEX.md"
    
    # 检查1: 目录存在 (0.1s)
    if not kb_path.exists():
        print("[FAIL] knowledge_base/ 不存在")
        return False
    
    # 检查2: 索引存在 (0.1s)
    if not index_file.exists():
        print("[FAIL] INDEX.md 不存在")
        return False
    
    # 检查3: 知识资产数量 (0.5s)
    total = sum(1 for _ in kb_path.rglob("*.md") if _.name != "INDEX.md")
    
    if total == 0:
        print("[WARN] 知识资产库为空")
        return False
    
    # 快速输出(仅一行)
    print(f"[OK] 知识资产: {total}个 | 状态: 健康")
    return True

if __name__ == "__main__":
    success = quick_check()
    sys.exit(0 if success else 1)
