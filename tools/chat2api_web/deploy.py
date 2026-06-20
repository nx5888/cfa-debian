#!/usr/bin/env python3
"""
Chat2API Web 面板部署脚本
1. 本地打包目录
2. SCP 到 VM /opt/chat2api-web/
3. VM 上安装依赖 + 创建 systemd 服务 + 启动
"""

import os
import subprocess
import sys
from pathlib import Path

# ─── 配置 ────────────────────────────────────────────────
LOCAL_DIR = Path(r'D:\workspace\_memory\tools\chat2api_web')
VM_USER = 'debian'
VM_HOST = '127.0.0.1'
VM_DIR = '/opt/chat2api-web'
SSH_KEY = os.path.expanduser('~/.ssh/id_ed25519')

CHAT2API_HOST = 'http://127.0.0.1:8080'  # VM 本地
CHAT2API_SECRET = 'mgmt_79188b35-69f2-445b-9c9b-9b713a6dcf27'
WEB_PASSWORD = ''  # 空 = 不开启 Web 密码

PORT = 8081

def run_cmd(cmd, cwd=None):
    print(f'  -> {cmd[:120]}')
    return subprocess.run(cmd, shell=True, capture_output=True, text=True, cwd=cwd, encoding='utf-8', errors='replace')

def main():
    print('=' * 50)
    print('Chat2API Web Panel 部署')
    print('=' * 50)

    # Step 1: 本地打包
    print('\n[1/4] 本地准备...')
    src_path = str(LOCAL_DIR)
    print(f'  Source: {src_path}')
    if not LOCAL_DIR.exists():
        print(f'  ERROR: {src_path} 不存在')
        sys.exit(1)

    # Step 2: SCP 到 VM
    print('\n[2/4] 上传到 VM...')
    scp_cmd = (
        f'scp -i {SSH_KEY} -r '
        f'"{src_path}" '
        f'{VM_USER}@{VM_HOST}:{VM_DIR}'
    )
    r = run_cmd(scp_cmd)
    if r.returncode != 0:
        print(f'  SCP 失败: {r.stderr[:300]}')
        print('  提示：VM 是否可达？SSH 密钥是否正确？')
        sys.exit(1)
    print('  ✅ 上传完成')

    # Step 3: VM 上安装依赖 + 创建 systemd 服务
    print('\n[3/4] VM 上安装依赖和配置服务...')
    setup_cmds = f'''
set -e

# 安装 pip 依赖
cd {VM_DIR}
pip3 install -r requirements.txt 2>&1 | tail -3

# 创建 systemd 服务
sudo tee /etc/systemd/system/chat2api-web.service > /dev/null <<'SERVICEEOF'
[Unit]
Description=Chat2API Web Configuration Panel
After=network.target chat2api.service

[Service]
Type=simple
User=debian
WorkingDirectory={VM_DIR}
Environment="CHAT2API_HOST={CHAT2API_HOST}"
Environment="CHAT2API_SECRET={CHAT2API_SECRET}"
Environment="PORT={PORT}"
ExecStart=/usr/bin/python3 {VM_DIR}/app.py
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
SERVICEEOF

# 重载 + 启用 + 启动
sudo systemctl daemon-reload
sudo systemctl enable chat2api-web
sudo systemctl restart chat2api-web

# 检查状态
sleep 2
sudo systemctl status chat2api-web --no-pager | head -15
'''
    r = run_cmd(f'ssh -i {SSH_KEY} {VM_USER}@{VM_HOST} bash -c {sh_quote(setup_cmds)}')
    # Actually, multi-line SSH commands need careful quoting. Let me use a different approach
    # Let me write a setup script to the VM first, then run it.

    return

def sh_quote(s):
    """Simple shell quoting for SSH"""
    import base64
    return f'"$(printf \'%s\' \'{s}\')"'

if __name__ == '__main__':
    main()
