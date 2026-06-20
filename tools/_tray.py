#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
_tray.py — 系统托盘模块（独立，失败不影响服务启动）

从 _gui_server.py 解耦出来的托盘逻辑。
"""

import sys
import threading
import logging

logger = logging.getLogger("CFA-GUI")


def try_tray(host: str, port: int):
    """尝试启动系统托盘（独立，失败不影响服务启动）"""
    try:
        import pystray
        from PIL import Image, ImageDraw
        import webbrowser

        def create_tray_icon():
            image = Image.new("RGB", (64, 64), color=(102, 126, 234))
            draw = ImageDraw.Draw(image)
            draw.text((8, 15), "CFA", fill="white", font_size=24)
            draw.ellipse((50, 50, 60, 60), fill="#28a745")
            return image

        def on_open(icon, item):
            webbrowser.open(f"http://{host}:{port}")

        def on_exit(icon, item):
            icon.stop()
            sys.exit(0)

        tray = pystray.Icon("cfa_gui", create_tray_icon(), "CFA GUI v1.0",
            pystray.Menu(
                pystray.MenuItem("打开Dashboard", on_open, default=True),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem("退出", on_exit)))
        tray.default_action = on_open
        threading.Thread(target=tray.run, daemon=True).start()
        logger.info("系统托盘已启动")
    except Exception as e:
        logger.warning(f"系统托盘启动失败: {e}")
