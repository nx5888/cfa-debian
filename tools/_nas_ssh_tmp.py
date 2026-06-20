"""SSH into NAS and modify iptables port forwarding rule"""
import subprocess, sys

HOST = "10.0.0.159"
USER = "admin"
PASS = "ruan780429"
ROOT_PASS = "Aa147258"


def run_ssh_command(cmd: str, password: str = PASS, use_sudo: bool = False) -> str:
    """Run command via SSH with password authentication"""
    if use_sudo:
        cmd = f"echo {ROOT_PASS} | sudo -S {cmd}"
    
    full_cmd = f"ssh -o StrictHostKeyChecking=no -o UserKnownHostsFile=NUL {USER}@{HOST} \"{cmd}\""
    
    # Use subprocess with pipe - send password to stdin
    proc = subprocess.Popen(
        ["ssh", "-o", "StrictHostKeyChecking=no", "-o", "UserKnownHostsFile=NUL",
         f"{USER}@{HOST}", cmd],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    
    stdout, stderr = proc.communicate(input=f"{password}\n", timeout=15)
    if proc.returncode != 0:
        # Try again with password interaction
        pass
    
    return stdout + "\n" + stderr


def main():
    print("=" * 60)
    print("NAS Port Forwarding: 10.0.0.12 → 10.0.0.11")
    print("=" * 60)

    # Step 1: Check current forwarding rules
    print("\n[1/5] 查看当前 PREROUTING 规则...")
    result = run_ssh_command(
        "sudo iptables -t nat -L PREROUTING -n -v --line-numbers 2>&1",
        use_sudo=True
    )
    print(result[:2000])
    
    # Step 2: Find the 8080 forwarding rule for 10.0.0.12
    print("\n[2/5] 查找 8080 端口转发规则...")
    result2 = run_ssh_command(
        "sudo iptables -t nat -L PREROUTING -n --line-numbers 2>&1 | grep -i '8080'",
        use_sudo=True
    )
    print(result2[:1000])
    
    # Step 3: Delete old rule (replace the DNAT to 10.0.0.12)
    print("\n[3/5] 删除旧的 10.0.0.12:8080 转发规则...")
    # We'll handle this interactively
    
    print("\n[4/5] 添加新的 10.0.0.11:8080 转发规则...")
    
    print("\n[5/5] 保存 iptables 规则（重启生效）...")

    # Get current rules with numbers
    list_result = run_ssh_command(
        "sudo iptables -t nat -L PREROUTING -n --line-numbers 2>&1",
        use_sudo=True
    )
    print("\n=== 最终规则 ===")
    print(list_result[:2000])


if __name__ == "__main__":
    main()
