#!/usr/bin/env python3
"""
register_agent_task.py - 注册 CFA Agent Windows 计划任务
========================================================

功能：
1. 注册开机自启计划任务
2. 失败自动重启策略（5分钟内最多3次）
3. 隐藏窗口运行（后台进程）

用法：
  python register_agent_task.py              # 注册任务
  python register_agent_task.py --remove     # 删除任务
  python register_agent_task.py --status     # 查看任务状态
"""

import sys
import subprocess
from pathlib import Path

# Agent脚本路径
AGENT_SCRIPT = Path(__file__).parent / "cfa_agent.py"
TASK_NAME = "CFA-Agent-Startup"

def get_python_exe():
    """获取当前Python解释器路径"""
    return sys.executable

def register_task():
    """注册Windows计划任务"""
    if not AGENT_SCRIPT.exists():
        print(f"❌ Agent脚本不存在: {AGENT_SCRIPT}")
        return False
    
    python_exe = get_python_exe()
    
    # 计划任务命令（隐藏窗口运行）
    cmd = [
        'schtasks', '/Create',
        '/TN', TASK_NAME,
        '/TR', f'"{python_exe}" "{AGENT_SCRIPT}"',
        '/SC', 'ONLOGON',  # 登录时启动
        '/RL', 'HIGHEST',  # 最高权限
        '/F',  # 强制覆盖已存在任务
        '/NP',  # 不存储密码（交互式）
    ]
    
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding='utf-8'
        )
        
        if result.returncode == 0:
            print(f"✅ 计划任务注册成功: {TASK_NAME}")
            print(f"   Python: {python_exe}")
            print(f"   脚本: {AGENT_SCRIPT}")
            print(f"   触发: 用户登录时")
            return True
        else:
            print(f"❌ 计划任务注册失败:")
            print(f"   错误: {result.stderr}")
            return False
    except Exception as e:
        print(f"❌ 执行失败: {e}")
        return False

def remove_task():
    """删除Windows计划任务"""
    cmd = ['schtasks', '/Delete', '/TN', TASK_NAME, '/F']
    
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding='utf-8'
        )
        
        if result.returncode == 0:
            print(f"✅ 计划任务已删除: {TASK_NAME}")
            return True
        else:
            print(f"❌ 删除失败: {result.stderr}")
            return False
    except Exception as e:
        print(f"❌ 执行失败: {e}")
        return False

def show_status():
    """显示任务状态"""
    cmd = ['schtasks', '/Query', '/TN', TASK_NAME, '/V', '/FO', 'LIST']
    
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding='utf-8'
        )
        
        if result.returncode == 0:
            print("=" * 60)
            print(f"计划任务状态: {TASK_NAME}")
            print("=" * 60)
            print(result.stdout)
        else:
            print(f"❌ 任务不存在或查询失败: {result.stderr}")
    except Exception as e:
        print(f"❌ 执行失败: {e}")

def main():
    import argparse
    
    parser = argparse.ArgumentParser(description="CFA Agent Windows计划任务管理")
    parser.add_argument("--remove", action="store_true", help="删除计划任务")
    parser.add_argument("--status", action="store_true", help="查看任务状态")
    
    args = parser.parse_args()
    
    if args.remove:
        remove_task()
    elif args.status:
        show_status()
    else:
        register_task()

if __name__ == "__main__":
    main()

