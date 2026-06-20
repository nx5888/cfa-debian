import subprocess
import sys
from pathlib import Path

output_file = Path(__file__).parent / "task_registration_result.txt"

with open(output_file, 'w', encoding='utf-8') as f:
    f.write("=== Task Registration Result ===\n\n")
    
    # Run register_agent_task.py
    script = Path(__file__).parent / "register_agent_task.py"
    result = subprocess.run(
        [sys.executable, str(script)],
        capture_output=True,
        text=True,
        encoding='utf-8'
    )
    
    f.write("1. register_agent_task.py:\n")
    f.write(f"   Return Code: {result.returncode}\n")
    f.write(f"   STDOUT: {result.stdout}\n")
    f.write(f"   STDERR: {result.stderr}\n\n")
    
    # Check if task exists
    result2 = subprocess.run(
        ['schtasks', '/Query', '/TN', 'CFA-Agent-Startup'],
        capture_output=True,
        text=True,
        encoding='gbk'
    )
    
    f.write("2. Task Check:\n")
    f.write(f"   Return Code: {result2.returncode}\n")
    if result2.returncode == 0:
        f.write("   Status: PASS - Task registered\n")
    else:
        f.write(f"   Status: FAIL - Task not found\n")
        f.write(f"   Error: {result2.stderr}\n")

print(f"Results written to: {output_file}")
