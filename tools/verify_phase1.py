#!/usr/bin/env python3
"""CFA Agent Phase 1 Verification - Python version (no PowerShell issues)"""

import subprocess
import sys
import time
import json
from pathlib import Path

def run_cmd(cmd, shell=True):
    """Run command and return output"""
    try:
        result = subprocess.run(
            cmd,
            shell=shell,
            capture_output=True,
            text=True,
            encoding='gbk',
            timeout=10
        )
        return result.returncode, result.stdout, result.stderr
    except Exception as e:
        return -1, "", str(e)

def check_task():
    """Check scheduled task"""
    print("[1/6] Checking scheduled task...")
    rc, out, err = run_cmd('schtasks /Query /TN "CFA-Agent-Startup" /V /FO LIST')
    if rc == 0 and "TaskName" in out:
        print("  PASS: Scheduled task registered")
        return True
    else:
        print("  FAIL: Task not found")
        print("  Fix: Run as Administrator -> python register_agent_task.py")
        return False

def check_process(keyword, name):
    """Check if process is running"""
    rc, out, err = run_cmd(f'wmic process where "name=\'python.exe\'" get CommandLine,ProcessId | findstr "{keyword}"')
    if rc == 0 and keyword in out:
        # Extract PID
        parts = out.strip().split()
        pid = parts[-1] if parts else "?"
        print(f"  PASS: {name} running (PID: {pid})")
        return True
    else:
        print(f"  WARN: {name} not running")
        return False

def check_agent_log():
    """Check agent log file"""
    print("[4/6] Checking Agent log...")
    log_file = Path("C:/Temp/cfa/cfa_agent.log")
    if log_file.exists():
        lines = log_file.read_text(encoding='utf-8').splitlines()[-5:]
        print("  PASS: Log file exists")
        print("  Last 5 lines:")
        for line in lines:
            print(f"    {line}")
        return True
    else:
        print("  WARN: Log file not found")
        return False

def check_api(url, label):
    """Check API endpoint"""
    try:
        import requests
        r = requests.get(url, timeout=5)
        if r.status_code == 200:
            data = r.json()
            print(f"  PASS: {label}")
            print(f"    Response: {json.dumps(data, indent=2)[:200]}")
            return True, data
        else:
            print(f"  WARN: {label} returned {r.status_code}")
            return False, None
    except Exception as e:
        print(f"  WARN: {label} failed: {e}")
        return False, None

def main():
    print("=" * 50)
    print("CFA Agent Phase 1 Verification")
    print("=" * 50)
    print()
    
    # 1. Check scheduled task
    check_task()
    print()
    
    # 2. Check Agent process
    print("[2/6] Checking Agent process...")
    check_process("cfa_agent", "Agent")
    print()
    
    # 3. Check subprocesses
    print("[3/6] Checking subprocesses...")
    check_process("gate_daemon", "gate_daemon")
    check_process("_lazy_sync", "_lazy_sync")
    print()
    
    # 4. Check log
    check_agent_log()
    print()
    
    # 5. Check GUI connection
    print("[5/6] Checking GUI to Agent connection...")
    success, data = check_api("http://127.0.0.1:8899/api/agent/status", "Agent API")
    print()
    
    # 6. Check subprocess status via API
    print("[6/6] Checking subprocess status (API)...")
    if success and data and "subprocesses" in data:
        for name, status in data["subprocesses"].items():
            if status.get("running"):
                print(f"  PASS: {name} running (PID: {status.get('pid', '?')})")
            else:
                print(f"  WARN: {name} not running")
    else:
        print("  WARN: Cannot get subprocess status")
    
    print()
    print("=" * 50)
    print("Verification Summary")
    print("=" * 50)
    print()
    print("Acceptance Criteria:")
    print("  1. Agent auto-starts after boot (scheduled task)")
    print("  2. Agent continues running after GUI closes")
    print("  3. GUI reconnects seamlessly to Agent")
    print("  4. MG gate approval forwarded via GUI to Agent")
    print()
    print("Manual Verification Steps:")
    print("  1. Close GUI process")
    print("  2. Run: curl http://127.0.0.1:8899/api/agent/status")
    print("  3. Confirm Agent still running")
    print("  4. Reopen GUI")
    print("  5. Refresh page, confirm state restored seamlessly")

if __name__ == "__main__":
    main()
