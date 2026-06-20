#!/bin/bash
# Chat2API Web Panel — VM 部署脚本
# 用法：在 VM 上执行 sudo bash setup.sh
set -euo pipefail

SRC_DIR="/opt/chat2api-web"
SERVICE_NAME="chat2api-web"

echo "=== Chat2API Web Panel 部署 ==="

# 1. 安装 Python 依赖
echo "[1/3] 安装 Python 依赖..."
pip3 install -r "$SRC_DIR/requirements.txt" -q 2>&1 | tail -2

# 2. 创建 systemd 服务
echo "[2/3] 创建 systemd 服务..."
sudo tee "/etc/systemd/system/${SERVICE_NAME}.service" > /dev/null <<SERVICEEOF
[Unit]
Description=Chat2API Web Configuration Panel
After=network.target chat2api.service
Wants=chat2api.service

[Service]
Type=simple
User=debian
WorkingDirectory=${SRC_DIR}
Environment="CHAT2API_HOST=http://127.0.0.1:8080"
Environment="CHAT2API_SECRET=mgmt_79188b35-69f2-445b-9c9b-9b713a6dcf27"
Environment="PORT=8081"
ExecStart=/usr/bin/python3 ${SRC_DIR}/app.py
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
SERVICEEOF

# 3. 启动服务
echo "[3/3] 启动服务..."
sudo systemctl daemon-reload
sudo systemctl enable "${SERVICE_NAME}"
sudo systemctl restart "${SERVICE_NAME}"
sleep 2
sudo systemctl status "${SERVICE_NAME}" --no-pager | head -20

echo ""
echo "=== 部署完成 ==="
echo "面板地址: http://10.0.0.11:8081"
echo "日志查看: sudo journalctl -u ${SERVICE_NAME} -f"
