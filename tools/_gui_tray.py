#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
_gui_tray.py - CFA GUI 系统托盘
=================================
Windows系统托盘图标,提供:
- 右键菜单(打开Dashboard/重启服务/退出)
- 状态提示(运行中/已停止)
- 双击打开Dashboard

用法:
  python _gui_tray.py              # 启动系统托盘
"""

import os
import sys
import subprocess
import threading
import webbrowser
from pathlib import Path

try:
    import pystray
    from PIL import Image, ImageDraw
    PYSTRAY_AVAILABLE = True
except ImportError:
    print("❌ 错误: 未安装pystray,请先安装依赖:")
    print("   pip install pystray Pillow")
    sys.exit(1)

# ── 配置 ───────────────────────────────────────────────────
GUI_PORT = 8899
GUI_URL = f"http://localhost:{GUI_PORT}"
SERVER_SCRIPT = Path(__file__).parent / "_gui_server.py"

# 全局变量
server_process = None
tray_icon = None

# ── 图标生成 ──────────────────────────────────────────────
def create_icon():
    """创建系统托盘图标(64x64)"""
    # 创建图像
    image = Image.new('RGB', (64, 64), color=(102, 126, 234))  # 紫色背景
    draw = ImageDraw.Draw(image)
    
    # 绘制"CFA"文字
    draw.text((8, 15), "CFA", fill='white', font_size=24)
    
    # 绘制小圆点(表示运行状态)
    draw.ellipse((50, 50, 60, 60), fill='#28a745')  # 绿色圆点
    
    return image

# ── 服务管理 ──────────────────────────────────────────────
def start_server():
    """启动FastAPI服务"""
    global server_process
    
    if server_process and server_process.poll() is None:
        print("⚠️  服务已在运行中")
        return
    
    try:
        print(f"🚀 启动CFA GUI服务(端口{GUI_PORT})...")
        
        # 启动子进程
        server_process = subprocess.Popen(
            [sys.executable, str(SERVER_SCRIPT), "--port", str(GUI_PORT)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            creationflags=subprocess.CREATE_NO_WINDOW,
            encoding='utf-8', errors='replace',
        )
        
        print(f"✅ 服务已启动, PID: {server_process.pid}")
        
    except Exception as e:
        print(f"❌ 服务启动失败: {e}")

def stop_server():
    """停止FastAPI服务"""
    global server_process
    
    if server_process:
        print(f"🛑 停止服务(PID: {server_process.pid})...")
        server_process.terminate()
        server_process.wait(timeout=5)
        print("✅ 服务已停止")
        server_process = None

def restart_server():
    """重启服务"""
    print("🔄 重启服务...")
    stop_server()
    start_server()

# ── 菜单操作 ──────────────────────────────────────────────
def open_dashboard():
    """打开Dashboard"""
    print(f"🌐 打开Dashboard: {GUI_URL}")
    webbrowser.open(GUI_URL)

def on_open(icon, item):
    open_dashboard()

def on_restart(icon, item):
    restart_server()

def on_exit(icon, item):
    """退出系统托盘"""
    print("👋 退出CFA GUI...")
    stop_server()
    
    # 停止托盘
    if tray_icon:
        tray_icon.stop()
    
    sys.exit(0)

# ── 托盘菜单 ──────────────────────────────────────────────
def create_menu():
    """创建右键菜单"""
    return pystray.Menu(
        pystray.MenuItem(
            "🌐 打开Dashboard",
            on_open,
            default=True  # 默认选项
        ),
        pystray.MenuItem(
            "🔄 重启服务",
            on_restart
        ),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem(
            "❌ 退出",
            on_exit
        )
    )

# ── 主函数 ────────────────────────────────────────────────
def main():
    global tray_icon
    
    print("=" * 50)
    print("  CFA GUI 系统托盘 v1.0")
    print("=" * 50)
    print()
    
    # 先启动服务
    start_server()
    
    # 等待服务启动
    import time
    time.sleep(2)
    
    # 创建托盘图标
    icon_image = create_icon()
    
    tray_icon = pystray.Icon(
        "cfa_gui",
        icon_image,
        "CFA GUI v1.0",
        create_menu()
    )
    
    # 双击打开Dashboard
    tray_icon.default_action = on_open
    
    print("✅ 系统托盘已启动")
    print(f"📍 服务地址: {GUI_URL}")
    print("💡 右键点击托盘图标查看菜单")
    print("💡 双击托盘图标打开Dashboard")
    print()
    
    # 运行托盘(阻塞)
    tray_icon.run()

if __name__ == "__main__":
    main()
