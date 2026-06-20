"""调试：直接运行 --init 前的配置检查"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent / "deps_tools"))

_deps = Path(__file__).parent.parent / "deps_tools" / "_bootstrap.py"
if _deps.exists():
    exec(open(_deps, encoding='utf-8').read())

import json
BASE_DIR = Path(__file__).parent.parent
CONFIG_FILE = BASE_DIR / "_vectorize_config.json"

with open(CONFIG_FILE, "r", encoding="utf-8") as f:
    cfg = json.load(f)
sources = cfg.get("sources", [])

# 找出 rts_repo_wiki
for src in sources:
    if "repo_wiki" in src.get("id", ""):
        print(f"找到: {src.get('id')}")
        print(f"  enabled: {src.get('enabled')}")
        print(f"  path: {src.get('path')}")
        print(f"  parser: {src.get('parser')}")