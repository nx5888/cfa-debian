"""测试路径解析"""
import sys
from pathlib import Path

PROJECT_DIR = Path("D:\\workspace\\RTS-reference\\rts-monitor")

paths = [
    "project://.qoder/repowiki/zh/content",
    "project://开发文档.md",
]

for p in paths:
    if p.startswith("project://"):
        result = PROJECT_DIR / p[len("project://"):]
        print(f"{p}")
        print(f"  -> {result}")
        print(f"  -> exists: {result.exists()}")
        print(f"  -> is_dir: {result.is_dir()}")
        print()