"""调试：打印所有配置源"""
import sys
import json
from pathlib import Path

BASE_DIR = Path("D:\\workspace\\_memory")
CONFIG_FILE = BASE_DIR / "_vectorize_config.json"
PROJECT_DIR = Path("D:\\workspace\\RTS-reference\\rts-monitor")

def resolve_source_path(cfg_entry):
    p = cfg_entry.get("path", "")
    if p.startswith("project://"):
        return PROJECT_DIR / p[len("project://"):]
    return BASE_DIR / p

with open(CONFIG_FILE, "r", encoding="utf-8") as f:
    cfg = json.load(f)
sources = cfg.get("sources", [])

print(f"共加载 {len(sources)} 个源:")
for i, src in enumerate(sources):
    pid = src.get("id")
    penabled = src.get("enabled")
    pparser = src.get("parser")
    ppath = src.get("path")
    resolved = resolve_source_path(src)
    exists = resolved.exists() if resolved else False
    is_dir = resolved.is_dir() if resolved else False
    print(f"  {i+1}. {pid} | enabled={penabled} | parser={pparser}")
    print(f"      path: {ppath}")
    print(f"      resolved: {resolved}")
    print(f"      exists={exists}, is_dir={is_dir}")