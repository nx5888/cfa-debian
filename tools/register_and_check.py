import subprocess
import sys
from pathlib import Path

# Run register_agent_task.py and capture output
script = Path(__file__).parent / "register_agent_task.py"
result = subprocess.run(
    [sys.executable, str(script)],
    capture_output=True,
    text=True,
    encoding='utf-8'
)

print("=== register_agent_task.py Output ===")
print("Return Code:", result.returncode)
print("STDOUT:")
print(result.stdout)
print("STDERR:")
print(result.stderr)

# Now check if task exists
result2 = subprocess.run(
    ['schtasks', '/Query', '/TN', 'CFA-Agent-Startup'],
    capture_output=True,
    text=True,
    encoding='gbk'
)

print("\n=== Task Check ===")
print("Return Code:", result2.returncode)
if result2.returncode == 0:
    print("PASS: Task registered successfully")
else:
    print("FAIL: Task not found")
    print("Error:", result2.stderr)
