#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
start_gui.py - CFA GUI 启动脚本（Linux 版）
"""
import os
import sys
from pathlib import Path

os.environ.setdefault("CFA_USE_BGE", "1")

_script_dir = Path(__file__).parent
_deps_site = _script_dir.parent / "deps_tools" / "_site"

if str(_deps_site) not in sys.path:
    sys.path.insert(0, str(_deps_site))

sys.path.insert(0, str(_script_dir))
from _gui_server import main

if __name__ == "__main__":
    main()
