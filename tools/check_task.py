import subprocess
import sys

print("=" * 50)
print("Check CFA-Agent-Startup Task")
print("=" * 50)

# Check if task exists
result = subprocess.run(
    ['schtasks', '/Query', '/TN', 'CFA-Agent-Startup', '/V', '/FO', 'LIST'],
    capture_output=True,
    text=True,
    encoding='gbk'  # Windows schtasks uses GBK
)

print(f"Return Code: {result.returncode}")
print(f"STDOUT:\n{result.stdout}")
print(f"STDERR:\n{result.stderr}")

if result.returncode == 0:
    print("\nPASS: Task registered")
else:
    print("\nFAIL: Task not found")
    print("\nTo register, run as Administrator in this directory:")
    print("  python register_agent_task.py")
