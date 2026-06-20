#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CFA启动协议一键修复脚本
==========================

功能：
  1. 自动检测启动协议文件状态
  2. 根据损坏程度选择最佳修复方式
  3. 执行修复并验证结果
  4. 生成修复报告

用法：
  python quick_fix.py              # 交互式修复
  python quick_fix.py --auto       # 自动修复（无需交互）
  python quick_fix.py --check-only # 仅检查，不修复

作者：思雅
创建：2026-05-27
版本：v1.0 (Phase 5)
"""

import os
import sys
import json
import shutil
from pathlib import Path
from datetime import datetime

# 依赖自举
_mydir = os.path.dirname(os.path.abspath(__file__))
_boot = os.path.join(_mydir, '..', 'deps_tools', '_bootstrap.py')
if os.path.exists(_boot):
    exec(open(_boot, encoding='utf-8').read())

# 添加模块路径
sys.path.insert(0, _mydir)

from verify_startup_files import verify_all
from safe_mode import SafeMode
from rescue_mode import RescueMode

MEMORY_DIR = Path(__file__).parent.parent
CACHE_DIR = MEMORY_DIR / "_cache"
BACKUP_DIR = MEMORY_DIR / ".backup"

def print_banner():
    """打印标题"""
    print("=" * 70)
    print("CFA启动协议一键修复工具")
    print("=" * 70)
    print(f"版本: v1.0 (Phase 5)")
    print(f"时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 70)
    print()

def check_startup_files() -> tuple:
    """
    检查启动协议文件状态
    
    Returns:
        tuple: (all_ok, damaged_files, results)
    """
    print("【步骤1】检查启动协议文件")
    print("-" * 70)
    
    results = verify_all()
    damaged = []
    all_ok = True
    
    for filename, result in results.items():
        if not result.get("ok", False):
            damaged.append({
                "filename": filename,
                "error": result.get("error", "验证失败"),
                "path": result.get("path", "")
            })
            all_ok = False
    
    print(f"检查完成: {'✅ 全部通过' if all_ok else f'❌ {len(damaged)} 个文件损坏'}")
    print()
    
    return all_ok, damaged, results

def select_repair_method(damaged: list, auto: bool = False) -> str:
    """
    选择修复方式
    
    Args:
        damaged: 损坏文件列表
        auto: 是否自动模式
    
    Returns:
        str: 修复方法（auto/manual/rollback/pull/exit）
    """
    print("【步骤2】选择修复方式")
    print("-" * 70)
    
    # 分析损坏程度
    damage_level = "light" if len(damaged) <= 2 else "heavy"
    
    print(f"损坏程度: {'轻微（≤2个文件）' if damage_level == 'light' else '严重（>2个文件）'}")
    print()
    
    # 检查可用的修复资源
    backup_available = BACKUP_DIR.exists() and len(list(BACKUP_DIR.glob("*.md"))) > 0
    git_available = False
    
    try:
        import subprocess
        result = subprocess.run(
            ['git', 'rev-parse', '--is-inside-work-tree'],
            capture_output=True,
            text=True,
            encoding='utf-8',
            errors='replace',
            cwd=MEMORY_DIR
        )
        git_available = result.returncode == 0
    except:
        pass
    
    print("可用修复资源:")
    print(f"  本地备份: {'✅ 可用' if backup_available else '❌ 不可用'}")
    print(f"  Git仓库: {'✅ 可用' if git_available else '❌ 不可用'}")
    print()
    
    if auto:
        # 自动模式：选择最优修复方式
        if backup_available:
            method = "auto"
            print("🤖 自动模式: 选择本地备份恢复")
        elif git_available:
            method = "pull"
            print("🤖 自动模式: 选择远程拉取")
        else:
            method = "manual"
            print("🤖 自动模式: 建议手动修复")
    else:
        # 交互模式：让用户选择
        print("请选择修复方式:")
        print("-" * 70)
        print("1. 自动修复（推荐）")
        print("   - 优先使用本地备份")
        print("   - 备份不可用时使用远程拉取")
        print()
        print("2. 手动修复")
        print("   - 显示文件路径，手动编辑")
        print()
        print("3. Git回滚")
        print("   - 回滚到上一个提交")
        print()
        print("4. 远程拉取")
        print("   - 从GitHub拉取最新文件")
        print()
        print("5. 退出（不修复）")
        print()
        
        try:
            choice = input("请选择 [1/2/3/4/5]: ").strip()
        except (EOFError, KeyboardInterrupt):
            choice = "1"
        
        method_map = {
            "1": "auto",
            "2": "manual",
            "3": "rollback",
            "4": "pull",
            "5": "exit"
        }
        
        method = method_map.get(choice, "auto")
    
    print()
    return method, backup_available, git_available

def execute_repair(method: str, damaged: list, backup_available: bool, git_available: bool, auto: bool = False) -> bool:
    """
    执行修复
    
    Args:
        method: 修复方法
        damaged: 损坏文件列表
        backup_available: 备份是否可用
        git_available: Git是否可用
        auto: 是否自动模式
    
    Returns:
        bool: 是否修复成功
    """
    print("【步骤3】执行修复")
    print("-" * 70)
    
    if method == "auto":
        # 自动修复
        if backup_available:
            return execute_local_backup(damaged, auto)
        elif git_available:
            return execute_remote_pull(damaged, auto)
        else:
            print("❌ 没有可用的自动修复资源")
            print("建议使用手动修复或Git回滚")
            return False
    
    elif method == "manual":
        # 手动修复
        return execute_manual_repair(damaged)
    
    elif method == "rollback":
        # Git回滚
        if git_available:
            return execute_git_rollback(damaged)
        else:
            print("❌ Git不可用")
            return False
    
    elif method == "pull":
        # 远程拉取
        return execute_remote_pull(damaged, auto)
    
    elif method == "exit":
        print("❌ 用户选择退出")
        return False
    
    return False

def execute_local_backup(damaged: list, auto: bool = False) -> bool:
    """本地备份恢复"""
    print("\n📦 执行本地备份恢复...")
    
    rescue = RescueMode(damaged)
    
    # 临时覆盖BACKUP_DIR
    import rescue_mode as rm
    original_backup_dir = rm.BACKUP_DIR
    rm.BACKUP_DIR = BACKUP_DIR
    
    try:
        success = rescue.restore_from_local_backup()
        
        if success:
            print("✅ 本地备份恢复成功")
        else:
            print("❌ 本地备份恢复失败")
        
        return success
    finally:
        rm.BACKUP_DIR = original_backup_dir

def execute_remote_pull(damaged: list, auto: bool = False) -> bool:
    """远程拉取"""
    print("\n🌐 执行远程拉取...")
    
    rescue = RescueMode(damaged)
    
    success = rescue.pull_from_remote_repo()
    
    if success:
        print("✅ 远程拉取成功")
    else:
        print("❌ 远程拉取失败")
    
    return success

def execute_manual_repair(damaged: list) -> bool:
    """手动修复"""
    print("\n✏️  手动修复模式")
    print("=" * 70)
    print()
    print("请按照以下步骤修复文件:")
    print()
    
    for i, file_info in enumerate(damaged, 1):
        filename = file_info['filename']
        filepath = file_info.get('path', str(MEMORY_DIR / filename))
        error = file_info.get('error', '未知错误')
        
        print(f"{i}. {filename}")
        print(f"   路径: {filepath}")
        print(f"   错误: {error}")
        print()
        
        # 如果文件存在，显示当前内容的前10行
        if Path(filepath).exists():
            try:
                with open(filepath, 'r', encoding='utf-8') as f:
                    lines = f.readlines()[:10]
                    print(f"   当前内容（前10行）:")
                    for line in lines:
                        print(f"   {line.rstrip()}")
                    print()
            except:
                pass
    
    print("-" * 70)
    print("修复完成后，按Enter继续验证...")
    
    if sys.stdin.isatty():
        try:
            input()
        except (EOFError, KeyboardInterrupt):
            pass
    
    return True

def execute_git_rollback(damaged: list) -> bool:
    """Git回滚"""
    print("\n⏪ 执行Git回滚...")
    
    rescue = RescueMode(damaged)
    success = rescue.rollback_to_previous_version()
    
    if success:
        print("✅ Git回滚成功")
    else:
        print("❌ Git回滚失败")
    
    return success

def verify_repair() -> bool:
    """验证修复结果"""
    print("\n【步骤4】验证修复结果")
    print("-" * 70)
    
    all_ok, damaged, results = check_startup_files()
    
    if all_ok:
        print("✅ 修复验证成功！所有文件恢复正常")
    else:
        print(f"❌ 修复验证失败，仍有 {len(damaged)} 个文件损坏")
        print("建议：尝试其他修复方式或联系技术支持")
    
    return all_ok

def generate_report(success: bool, damaged: list, method: str):
    """生成修复报告"""
    print("\n【修复报告】")
    print("=" * 70)
    print(f"修复时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"损坏文件: {len(damaged)} 个")
    print(f"修复方式: {method}")
    print(f"修复结果: {'✅ 成功' if success else '❌ 失败'}")
    print("=" * 70)
    print()
    
    if not success:
        print("【后续建议】")
        print("-" * 70)
        print("1. 检查本地备份目录是否存在: .backup/")
        print("2. 检查Git仓库是否正常: git status")
        print("3. 导出诊断报告: python rescue_mode.py --export-diagnosis")
        print("4. 联系技术支持并提供诊断报告")
        print()

def main():
    """主函数"""
    import argparse
    
    parser = argparse.ArgumentParser(description="CFA启动协议一键修复工具")
    parser.add_argument("--auto", action="store_true", help="自动修复模式（无需交互）")
    parser.add_argument("--check-only", action="store_true", help="仅检查，不修复")
    
    args = parser.parse_args()
    
    print_banner()
    
    # 步骤1: 检查文件
    all_ok, damaged, results = check_startup_files()
    
    if all_ok:
        print("✅ 启动协议文件正常，无需修复")
        return
    
    if args.check_only:
        print("📋 检查模式: 显示损坏文件列表")
        for file_info in damaged:
            print(f"  ❌ {file_info['filename']}: {file_info['error']}")
        return
    
    # 步骤2: 选择修复方式
    method, backup_available, git_available = select_repair_method(damaged, auto=args.auto)
    
    if method == "exit":
        print("❌ 用户选择退出")
        return
    
    # 步骤3: 执行修复
    success = execute_repair(method, damaged, backup_available, git_available, auto=args.auto)
    
    if not success:
        generate_report(False, damaged, method)
        sys.exit(1)
    
    # 步骤4: 验证修复
    repair_ok = verify_repair()
    
    # 生成报告
    generate_report(repair_ok, damaged, method)
    
    if not repair_ok:
        sys.exit(1)

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\n❌ 用户中断")
        sys.exit(1)
    except Exception as e:
        print(f"\n\n❌ 修复失败: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
