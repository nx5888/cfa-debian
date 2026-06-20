#!/bin/bash
# check_chat2api_state.sh  —  检查 VM 上 chat2api 状态
cat > /tmp/vm_check.sh << 'SCRIPT'
set -e
echo "=== hostname ==="
hostname
echo "=== dpkg ==="
dpkg -l chat2api 2>/dev/null || echo "not installed via dpkg"
echo "=== find chat2api binary ==="
which chat2api 2>/dev/null
find / -name "chat2api*" -maxdepth 3 -type f 2>/dev/null | head -10
echo "=== /opt/chat2api ==="
ls -la /opt/chat2api/ 2>/dev/null || echo "no /opt/chat2api"
echo "=== systemd ==="
systemctl list-units --all --type=service 2>/dev/null | grep -i chat2api
echo "=== desktop files ==="
cat /usr/share/applications/*chat2api*.desktop 2>/dev/null
echo "=== processes ==="
ps aux | grep chat2api | grep -v grep
echo "=== XDG session ==="
echo "$XDG_SESSION_TYPE"
SCRIPT
chmod +x /tmp/vm_check.sh
sudo -u admin scp -o StrictHostKeyChecking=no /tmp/vm_check.sh admin@10.0.0.11:/tmp/
ssh -o StrictHostKeyChecking=no admin@10.0.0.11 "bash /tmp/vm_check.sh"
