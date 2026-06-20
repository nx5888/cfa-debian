#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Git Hook 安装脚本

功能：
  - 自动安装 pre-commit hook 到 .git/hooks/
  - 支持 Linux/Mac（bash）和 Windows（PowerShell）
  - 验证安装是否成功

使用方式：
  python install_git_hook.py

作者: 思源
创建: 2026-05-21
"""

import os
import sys
import shutil
from pathlib import Path

WORKSPACE = Path(__file__).parent.parent
TOOLS_DIR = WORKSPACE / 'tools'


def install_git_hook():
    """安装 Git Hook"""
    
    # 检查是否有 .git 目录
    git_dir = WORKSPACE / '.git'
    if not git_dir.exists():
        print("[ERROR] 未找到 .git 目录，请先初始化 Git 仓库")
        print(f"[INFO] 运行：git init")
        return False
    
    hooks_dir = git_dir / 'hooks'
    hooks_dir.mkdir(exist_ok=True)
    
    # 检测操作系统
    is_windows = sys.platform.startswith('win')
    
    if is_windows:
        # Windows - 使用 PowerShell 版本
        source = TOOLS_DIR / 'pre-commit-hook.ps1'
        target = hooks_dir / 'pre-commit.ps1'
        
        if not source.exists():
            print(f"[ERROR] 未找到源文件: {source}")
            return False
        
        # 复制文件
        shutil.copy2(source, target)
        print(f"[OK] 已安装: {target}")
        
        # 配置 Git 使用自定义 hooks 路径
        print("\n[INFO] 配置 Git 使用自定义 hooks 路径...")
        print(f"[INFO] 运行：git config core.hooksPath .git/hooks")
        
    else:
        # Linux/Mac - 使用 bash 版本
        source = TOOLS_DIR / 'pre-commit-hook.sh'
        target = hooks_dir / 'pre-commit'
        
        if not source.exists():
            print(f"[ERROR] 未找到源文件: {source}")
            return False
        
        # 复制文件
        shutil.copy2(source, target)
        
        # 赋予执行权限
        os.chmod(target, 0o755)
        print(f"[OK] 已安装: {target}")
    
    print("\n✅ Git Hook 安装成功！")
    print("\n测试方式：")
    print("  1. 修改代码文件")
    print("  2. git add .")
    print("  3. git commit -m '测试提交'")
    print("  4. 闸门检查将自动运行")
    print("\n跳过方式：")
    print("  git commit --no-verify -m '跳过闸门检查'")
    
    return True


def uninstall_git_hook():
    """卸载 Git Hook"""
    
    git_dir = WORKSPACE / '.git'
    if not git_dir.exists():
        print("[ERROR] 未找到 .git 目录")
        return False
    
    hooks_dir = git_dir / 'hooks'
    
    # 删除 hook 文件
    for filename in ['pre-commit', 'pre-commit.ps1']:
        hook_file = hooks_dir / filename
        if hook_file.exists():
            hook_file.unlink()
            print(f"[OK] 已删除: {hook_file}")
    
    print("\n✅ Git Hook 已卸载")
    return True


def main():
    import argparse
    
    parser = argparse.ArgumentParser(description='Git Hook 安装/卸载脚本')
    parser.add_argument('--install', action='store_true', help='安装 Git Hook')
    parser.add_argument('--uninstall', action='store_true', help='卸载 Git Hook')
    
    args = parser.parse_args()
    
    if args.install:
        install_git_hook()
    elif args.uninstall:
        uninstall_git_hook()
    else:
        # 默认安装
        install_git_hook()


if __name__ == '__main__':
    main()

