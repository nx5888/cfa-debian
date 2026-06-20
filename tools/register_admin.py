#!/usr/bin/env python3
"""Register CFA-Agent-Startup task with admin privileges"""

import subprocess
import sys
import os
from pathlib import Path

def get_python_exe():
    """Get current Python executable path"""
    return Path(sys.executable).resolve()

def register_task():
    """Register Windows scheduled task"""
    python_exe = get_python_exe()
    agent_script = Path(__file__).parent / "cfa_agent.py"
    
    if not agent_script.exists():
        print(f"ERROR: Agent script not found: {agent_script}")
        return False
    
    cmd = [
        'schtasks', '/Create',
        '/TN', 'CFA-Agent-Startup',
        '/TR', f'"{python_exe}" "{agent_script}"',
        '/SC', 'ONLOGON',
        '/RL', 'HIGHEST',
        '/F',
        '/NP',
    ]
    
    print("=" * 60)
    print("Register CFA-Agent-Startup Task")
    print("=" * 60)
    print(f"Python: {python_exe}")
    print(f"Script: {agent_script}")
    print(f"Command: {' '.join(cmd)}")
    print()
    
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding='utf-8'
        )
        
        print("Return Code:", result.returncode)
        print("STDOUT:")
        print(result.stdout)
        print("STDERR:")
        print(result.stderr)
        
        if result.returncode == 0:
            print("\nSUCCESS: Task registered")
            return True
        else:
            print(f"\nFAILED: Return code {result.returncode}")
            return False
    except Exception as e:
        print(f"\nEXCEPTION: {e}")
        return False

def verify_task():
    """Verify task exists"""
    print("\n" + "=" * 60)
    print("Verify Task")
    print("=" * 60)
    
    result = subprocess.run(
        ['schtasks', '/Query', '/TN', 'CFA-Agent-Startup'],
        capture_output=True,
        text=True,
        encoding='utf-8'
    )
    
    print("Return Code:", result.returncode)
    print("Output:")
    print(result.stdout if result.stdout else result.stderr)
    
    if result.returncode == 0:
        print("\nVERIFIED: Task exists")
        return True
    else:
        print("\nNOT FOUND: Task does not exist")
        return False

if __name__ == "__main__":
    # Check if running as admin
    import ctypes
    try:
        is_admin = bool(ctypes.windll.shell32.IsUserAnAdmin())
        print(f"Admin Privileges: {'YES' if is_admin else 'NO'}")
        if not is_admin:
            print("\nWARNING: Not running as administrator!")
            print("This script requires admin privileges to create scheduled tasks.\n")
    except:
        print("Admin check failed (may not be Windows)")
    
    # Register task
    success = register_task()
    
    # Verify task
    if success:
        verify_task()
    
    # Save result to file
    result_file = Path(__file__).parent / "task_register_result.txt"
    with open(result_file, 'w', encoding='utf-8') as f:
        f.write(f"Registration: {'SUCCESS' if success else 'FAILED'}\n")
        f.write(f"Run as Admin: {'YES' if is_admin else 'NO'}\n")
    
    print(f"\nResult saved to: {result_file}")
    
    sys.exit(0 if success else 1)
