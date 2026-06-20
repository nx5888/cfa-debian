#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
check_pangu.py - 查看盘古状态
===============================
用法：python check_pangu.py
"""
import sys
from pathlib import Path

# 添加依赖路径
_script_dir = Path(__file__).parent
_deps_site = _script_dir.parent / "deps_tools" / "_site"

if _deps_site.exists() and str(_deps_site) not in sys.path:
    sys.path.insert(0, str(_deps_site))

import subprocess
import json

def check_pangu_status():
    """检查盘古状态"""
    print("=" * 60)
    print("数字盘古（Pangu）状态检查")
    print("=" * 60)
    
    # 1. 检查进程
    print("\n【1. 进程状态】")
    result = subprocess.run(
        ['powershell', '-Command', 
         'Get-Process -Name "python" -ErrorAction SilentlyContinue | '
         'Where-Object {$_.CommandLine -like "*cfa_agent*" -or $_.CommandLine -like "*gate_daemon*" -or $_.CommandLine -like "*start_gui*"} | '
         'Select-Object Id, ProcessName, StartTime | Format-Table -AutoSize'],
        capture_output=True,
        text=True,
        encoding='utf-8',
        errors='replace'
    )
    if result.stdout:
        print(result.stdout)
    else:
        print("❌ 未找到盘古进程")
    
    # 2. 检查GUI
    print("\n【2. GUI服务】")
    try:
        import urllib.request
        response = urllib.request.urlopen('http://localhost:8899/api/health', timeout=2)
        if response.status == 200:
            print("✅ GUI服务运行中")
            print("   访问地址: http://localhost:8899")
    except:
        print("❌ GUI服务未响应")
    
    # 3. 检查计划任务
    print("\n【3. 计划任务】")
    result = subprocess.run(
        ['powershell', '-Command', 
         'Get-ScheduledTask -TaskName "CFA_Agent" -ErrorAction SilentlyContinue | '
         'Select-Object TaskName, State | Format-Table -AutoSize'],
        capture_output=True,
        text=True,
        encoding='utf-8',
        errors='replace'
    )
    if result.stdout:
        print(result.stdout)
    else:
        print("⚠️  未找到CFA_Agent计划任务")
    
    # 4. 最近日志
    print("\n【4. 最近日志】")
    log_dir = _script_dir.parent / "logs"
    if log_dir.exists():
        log_files = list(log_dir.glob("*.log"))
        if log_files:
            latest_log = max(log_files, key=lambda x: x.stat().st_mtime)
            print(f"最新日志: {latest_log.name}")
            try:
                with open(latest_log, 'r', encoding='utf-8') as f:
                    lines = f.readlines()
                    print("最后10行:")
                    for line in lines[-10:]:
                        print(f"  {line.strip()}")
            except:
                print("  无法读取日志")
        else:
            print("  无日志文件")
    else:
        print("  日志目录不存在")
    
    print("\n" + "=" * 60)
    print("检查完成")
    print("=" * 60)

if __name__ == "__main__":
    check_pangu_status()
