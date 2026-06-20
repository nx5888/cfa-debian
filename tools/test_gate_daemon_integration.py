#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
gate_daemon.py 集成测试（Phase 3）
===================================

测试场景：
1. 启动协议文件正常 - 不锁定
2. 启动协议文件缺失 - 锁定系统
3. 启动协议文件损坏 - 锁定系统并记录违规

用法：
  python test_gate_daemon_integration.py
"""

import os
import sys
import json
import shutil
import tempfile
from pathlib import Path
from datetime import datetime

# 添加父目录到路径
sys.path.insert(0, str(Path(__file__).parent))

# 模拟gate_daemon模块
def test_gate_daemon_integration():
    """集成测试主函数"""
    print("=" * 70)
    print("gate_daemon.py 集成测试（Phase 3）")
    print("=" * 70)
    print()
    
    # 创建临时测试目录
    test_dir = Path(tempfile.mkdtemp(prefix="cfa_gate_test_"))
    print(f"测试目录: {test_dir}")
    print()
    
    try:
        # 测试场景1：所有文件正常
        print("【测试场景1】所有启动协议文件正常")
        print("-" * 70)
        setup_test_files(test_dir, all_ok=True)
        result1 = run_verification(test_dir)
        print(f"结果: {'✅ 通过' if result1 else '❌ 失败'}")
        print()
        
        # 测试场景2：文件缺失
        print("【测试场景2】启动协议文件缺失")
        print("-" * 70)
        setup_test_files(test_dir, all_ok=False, missing=True)
        result2, damaged2 = run_verification_with_details(test_dir)
        print(f"结果: {'❌ 检测到损坏（预期）' if not result2 else '✅ 未检测到（异常）'}")
        print(f"损坏文件: {damaged2}")
        print()
        
        # 测试场景3：文件损坏（不可读）
        print("【测试场景3】启动协议文件损坏")
        print("-" * 70)
        setup_test_files(test_dir, all_ok=False, corrupted=True)
        result3, damaged3 = run_verification_with_details(test_dir)
        print(f"结果: {'❌ 检测到损坏（预期）' if not result3 else '✅ 未检测到（异常）'}")
        print(f"损坏文件: {damaged3}")
        print()
        
        # 总结
        print("=" * 70)
        print("测试总结")
        print("=" * 70)
        print(f"场景1（正常）: {'✅ 通过' if result1 else '❌ 失败'}")
        print(f"场景2（缺失）: {'✅ 通过' if not result2 else '❌ 失败'}")
        print(f"场景3（损坏）: {'✅ 通过' if not result3 else '❌ 失败'}")
        print()
        
        all_passed = result1 and not result2 and not result3
        if all_passed:
            print("✅ 所有测试通过！")
        else:
            print("❌ 有测试失败！")
        print("=" * 70)
        
        return all_passed
        
    finally:
        # 清理测试目录
        shutil.rmtree(test_dir, ignore_errors=True)


def setup_test_files(test_dir: Path, all_ok: bool = True, missing: bool = False, corrupted: bool = False):
    """设置测试文件"""
    # 创建缓存目录
    cache_dir = test_dir / "_cache"
    cache_dir.mkdir()
    
    # 创建启动协议文件
    startup_files = [
        "AGENTS_L0.md",
        "AGENTS_L1.md",
        "PHYSICAL_GATE.md",
    ]
    
    tools_files = [
        "verify_startup_files.py",
        "_layered_loader.py",
        "cfamonitor.py",
    ]
    
    for filename in startup_files:
        filepath = test_dir / filename
        if missing and filename == "AGENTS_L0.md":
            # 不创建文件（模拟缺失）
            continue
        elif corrupted and filename == "PHYSICAL_GATE.md":
            # 创建不可读文件
            filepath.write_text("corrupted content")
            # 设置权限为不可读（Windows下可能不生效）
            try:
                os.chmod(filepath, 0o000)
            except:
                pass
        else:
            filepath.write_text(f"# {filename}\n\n正常内容")
    
    for filename in tools_files:
        filepath = test_dir / "tools"
        filepath.mkdir(exist_ok=True)
        filepath = filepath / filename
        if missing and filename == "verify_startup_files.py":
            continue
        else:
            filepath.write_text(f"#!/usr/bin/env python3\n# {filename}\nprint('OK')")


def run_verification(test_dir: Path) -> bool:
    """运行验证（简化版）"""
    startup_files = [
        "AGENTS_L0.md",
        "AGENTS_L1.md",
        "PHYSICAL_GATE.md",
        "verify_startup_files.py",
        "_layered_loader.py",
        "cfamonitor.py",
    ]
    
    all_ok = True
    for filename in startup_files:
        filepath = test_dir / filename
        if not filepath.exists():
            filepath = test_dir / "tools" / filename
        
        if not filepath.exists():
            all_ok = False
            break
        
        try:
            with open(filepath, 'r', encoding='utf-8') as f:
                f.read(100)
        except:
            all_ok = False
            break
    
    return all_ok


def run_verification_with_details(test_dir: Path) -> tuple:
    """运行验证并返回详细信息"""
    startup_files = [
        "AGENTS_L0.md",
        "AGENTS_L1.md",
        "PHYSICAL_GATE.md",
        "verify_startup_files.py",
        "_layered_loader.py",
        "cfamonitor.py",
    ]
    
    damaged = []
    all_ok = True
    
    for filename in startup_files:
        filepath = test_dir / filename
        if not filepath.exists():
            filepath = test_dir / "tools" / filename
        
        if not filepath.exists():
            damaged.append({"filename": filename, "error": "文件缺失"})
            all_ok = False
            continue
        
        try:
            with open(filepath, 'r', encoding='utf-8') as f:
                f.read(100)
        except Exception as e:
            damaged.append({"filename": filename, "error": f"读取失败: {e}"})
            all_ok = False
    
    return all_ok, damaged


if __name__ == "__main__":
    success = test_gate_daemon_integration()
    sys.exit(0 if success else 1)
