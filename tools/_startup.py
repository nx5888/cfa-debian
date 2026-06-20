"""
_startup.py -- CFA launcher (zero pipe dependency, independent of PowerShell lifecycle)
"""
import os, sys, time, subprocess
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent  # _memory_/
PYTHON = BASE / "deps_tools" / "python" / "python.exe"
PYTHON_W = BASE / "deps_tools" / "python" / "pythonw.exe"  # 无窗口版（守护进程用）
TOOLS = BASE / "tools"
DETACHED = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP | 0x08000000

def _start(script, name, use_w=True):
    """用 pythonw.exe（无窗口）启动子进程"""
    exe = str(PYTHON_W if use_w else PYTHON)
    proc = subprocess.Popen(
        [exe, "-X", "utf8", str(script)],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        creationflags=DETACHED)
    print(f"  [{name}] PID={proc.pid}")

def start_agent():
    print("Starting cfa_agent...")
    _start(TOOLS / "cfa_agent.py", "cfa_agent")

def start_gui():
    print("Starting _gui_server...")
    _start(TOOLS / "_gui_server.py", "_gui_server")

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--agent-only", action="store_true")
    parser.add_argument("--gui-only", action="store_true")
    args = parser.parse_args()
    if args.gui_only:
        start_gui()
    elif args.agent_only:
        start_agent()
    else:
        start_agent()
        time.sleep(6)
        start_gui()
        print("Done. http://localhost:8899")
