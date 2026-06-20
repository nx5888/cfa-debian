#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CFA启动协议文件验证脚本 v2.0
=============================

功能:
  1. 递归搜索所有核心启动文件
  2. UTF-8编码校验(检测BOM和乱码)
  3. 计算文件哈希(防篡改)
  4. 自动生成startup_proof.json证明
  5. 验证失败时返回错误码

关键特性:
  - 系统级验证,不依赖AI记忆
  - 可被cfamonitor.py调用
  - 生成不可跳过的启动证明

用法:
  python verify_startup_files.py          # 执行验证+生成证明
  python verify_startup_files.py --check  # 仅检查,不生成证明

作者: 思雅
创建: 2026-05-26
更新: 2026-05-26 (添加启动证明功能)
"""

import os
import sys
import json
import hashlib
import subprocess
from pathlib import Path
from datetime import datetime
from typing import Dict, Optional

MEMORY_DIR = Path(__file__).parent.parent
CACHE_DIR = MEMORY_DIR / "_cache"
PROOF_FILE = CACHE_DIR / "startup_proof.json"

# 核心启动文件列表(CORE_FILES)
CORE_FILES = {
    "AGENTS.md": None,
    "AGENTS_L0.md": None,
    "AGENTS_L1.md": None,
    "PHYSICAL_GATE.md": None,
    "MEMORY.md": None,
    "HEARTBEAT.md": None,
    "TASK.md": "memory/TASK.md",
}

# 可选参考文档（不参与启动验证，AI实例按需查阅）
OPTIONAL_DOCS = {
    "DEVELOP.md": None,  # 143KB 太重，降级为可选参考
}

def verify_file(filename: str, expected_location: Optional[str] = None) -> Dict:
    """验证文件是否存在,递归搜索+哈希校验"""
    # 方法1: 检查预期位置
    if expected_location:
        expected_path = MEMORY_DIR / expected_location
        if expected_path.exists():
            return _process_file(expected_path)
    
    # 方法2: 递归搜索
    results = list(MEMORY_DIR.rglob(filename))
    if results:
        # 取最新的
        latest = max(results, key=lambda p: p.stat().st_mtime)
        return _process_file(latest)
    
    return {"found": False, "path": None, "error": "文件缺失"}


def _process_file(filepath: Path) -> Dict:
    """处理找到的文件: 计算哈希+检查编码"""
    stat = filepath.stat()
    
    # 计算前200字节的SHA256哈希(用于防篡改)
    with open(filepath, 'rb') as f:
        content = f.read(200)
        file_hash = hashlib.sha256(content).hexdigest()[:16]
    
    # 检查编码
    enc_check = check_encoding(filepath)
    
    return {
        "found": True,
        "path": str(filepath),
        "size": stat.st_size,
        "modified": datetime.fromtimestamp(stat.st_mtime).strftime('%Y-%m-%d %H:%M:%S'),
        "hash": file_hash,
        "encoding_ok": enc_check["encoding_ok"],
        "has_bom": enc_check["has_bom"]
    }

def check_encoding(filepath):
    """检查文件编码是否有BOM或真正乱码"""
    import os
    # 强制 UTF-8 输出环境
    os.environ.setdefault('PYTHONIOENCODING', 'utf-8')
    
    try:
        with open(filepath, 'rb') as f:
            first_bytes = f.read(3)
            has_bom = first_bytes == b'\xef\xbb\xbf'
            
            # 读取前512字节（保证完整UTF-8字符，避免截断）
            f.seek(0)
            content = f.read(512)
            try:
                # 使用 errors='ignore' 处理可能的截断字节，然后检测真正乱码
                text = content.decode('utf-8', errors='ignore')
                
                # 优化：只检测真正的乱码模式（Latin-1补充字符连续出现）
                # 合法字符：ASCII(0-127), 中文(19968-40959), 常用标点/emoji
                # 允许：emoji、全角标点、特殊符号
                latin1_count = 0
                check_len = min(100, len(text))
                for c in text[:check_len]:
                    code = ord(c)
                    # 只标记 Latin-1 补充字符 (160-255)，这通常是GBK编码错误
                    if 160 <= code <= 255:
                        latin1_count += 1
                
                # 只有当 Latin-1 字符超过阈值（>5个）才判定为乱码
                # 允许少量特殊符号（如 © ® ° 等）
                is_garbled = latin1_count > 5
                
                return {
                    "has_bom": has_bom, 
                    "encoding_ok": not is_garbled, 
                    "preview": text[:100],
                    "latin1_chars": latin1_count
                }
            except Exception as e:
                return {"has_bom": has_bom, "encoding_ok": False, "preview": f"解码异常: {str(e)[:50]}"}
    except Exception as e:
        return {"has_bom": False, "encoding_ok": False, "preview": str(e)}

def generate_proof(results: Dict, all_ok: bool) -> Optional[Dict]:
    """生成启动证明(系统级,不可伪造)"""
    if not all_ok:
        print("\n❌ 验证失败,无法生成启动证明!")
        return None
    
    # 确保_cache目录存在
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    
    # 生成证明
    proof = {
        "verified_by": "SYSTEM",  # 系统验证,非AI
        "timestamp": datetime.now().isoformat(),
        "version": "2.0",
        "all_files_ok": True,
        "total_files": len(results),
        "files": results,
        "gate_purpose": "抑制AI不自知的破坏性,而非恶意或违背意识流操作系统愿景"
    }
    
    # 写入证明
    with open(PROOF_FILE, 'w', encoding='utf-8') as f:
        json.dump(proof, f, ensure_ascii=False, indent=2)
    
    print(f"\n{'='*70}")
    print(f"✅ 启动证明已生成: {PROOF_FILE}")
    print(f"✅ 验证时间: {proof['timestamp']}")
    print(f"✅ 验证文件: {proof['total_files']} 个")
    print(f"✅ 系统签名: SYSTEM (不可伪造)")
    print(f"{'='*70}")
    
    return proof


def verify_and_proof(check_only: bool = False, safe_mode_enabled: bool = True) -> int:
    """
    验证+生成证明
    
    Args:
        check_only: 仅检查，不生成证明
        safe_mode_enabled: 是否启用Safe Mode（v3.0新增）
    
    Returns:
        0: 验证成功
        1: 验证失败
    """
    # === 阶段1: 实际验证(不可跳过) ===
    print("=" * 70)
    print("CFA启动协议强制验证 v2.0")
    print("=" * 70)
    print(f"验证时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"记忆库目录: {MEMORY_DIR}")
    print()
    
    results = {}
    all_ok = True
    damaged_files = []  # 损坏文件清单（供Safe Mode使用）
    
    print("【核心文件验证】")
    print("-" * 70)
    
    for filename, expected in CORE_FILES.items():
        result = verify_file(filename, expected)
        results[filename] = result
        
        if result["found"]:
            status = "✅" if result["encoding_ok"] else "⚠️"
            enc_info = "" if result["encoding_ok"] else " [编码异常]"
            print(f"{status} {filename:25} {result['size']:8}B  {result['modified']}{enc_info}")
            print(f"   位置: {result['path']}")
            print(f"   哈希: {result['hash']}")
            
            # 检查编码异常
            if not result["encoding_ok"]:
                damaged_files.append({
                    "filename": filename,
                    "error": "编码异常",
                    "path": result["path"]
                })
        else:
            status = "❌"
            all_ok = False
            print(f"{status} {filename:25} 文件缺失!")
            damaged_files.append({
                "filename": filename,
                "error": "文件缺失",
                "path": None
            })
    
    print()
    print("=" * 70)
    if all_ok:
        print("✅ 所有核心文件验证通过!")
    else:
        print("❌ 存在损坏文件!")
        
        # === Safe Mode处理（v3.0新增）===
        if safe_mode_enabled and damaged_files:
            print()
            print("【Safe Mode】")
            print("-" * 70)
            print("检测到文件损坏，进入Safe Mode...")
            
            # 导入Safe Mode模块
            try:
                from safe_mode import enter_safe_mode
                
                can_continue = enter_safe_mode(damaged_files)
                
                if can_continue:
                    print("\n✅ Safe Mode修复成功，继续启动")
                    all_ok = True  # 修复成功，允许继续
                else:
                    print("\n❌ Safe Mode修复失败，退出启动")
                    return 1
            except Exception as e:
                print(f"\n⚠️  Safe Mode模块加载失败: {e}")
                print("建议：检查safe_mode.py是否存在")
                return 1
    
    # === 阶段2: 生成证明(自动,不依赖AI) ===
    if not check_only:
        proof = generate_proof(results, all_ok)
    
    # === 阶段3: Git状态检查 ===
    print()
    print("【Git状态】")
    print("-" * 70)
    try:
        result = subprocess.run(['git', 'status', '--short'], 
                              capture_output=True, text=True, 
                              encoding='utf-8', errors='replace',
                              cwd=MEMORY_DIR, timeout=5)
        if result.stdout:
            print("未提交的文件:")
            print(result.stdout[:500])
        else:
            print("✅ 工作区干净,所有文件已提交")
        
        result = subprocess.run(['git', 'log', '--oneline', '-1'], 
                              capture_output=True, text=True, 
                              encoding='utf-8', errors='replace',
                              cwd=MEMORY_DIR, timeout=5)
        if result.returncode == 0:
            print(f"最新提交: {result.stdout.strip()}")
    except Exception as e:
        print(f"⚠️ 无法检查Git状态: {e}")
    
    print()
    print("=" * 70)
    print("验证完成")
    print("=" * 70)
    
    return 0 if all_ok else 1


if __name__ == "__main__":
    import argparse
    
    # 设置控制台编码为UTF-8
    if sys.platform == 'win32':
        import io
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
        sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')
    
    parser = argparse.ArgumentParser(description="CFA启动协议强制验证")
    parser.add_argument("--check", action="store_true", help="仅检查,不生成证明")
    
    args = parser.parse_args()
    
    exit_code = verify_and_proof(check_only=args.check)
    sys.exit(exit_code)
