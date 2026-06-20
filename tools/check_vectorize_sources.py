import json
from pathlib import Path

config_file = Path("D:/workspace/_memory_/_vectorize_config.json")
with open(config_file, 'r', encoding='utf-8') as f:
    config = json.load(f)

sources = config.get("sources", [])
enabled = [s for s in sources if s.get("enabled", True)]

print(f"总源数: {len(sources)}")
print(f"启用源: {len(enabled)}")

# 统计不同类型
md_files = [s for s in enabled if s.get("path", "").endswith(".md")]
py_files = [s for s in enabled if s.get("path", "").endswith(".py")]
dirs = [s for s in enabled if Path(s.get("path", "")).is_dir()]

print(f"MD文件: {len(md_files)}")
print(f"PY文件: {len(py_files)}")
print(f"目录: {len(dirs)}")

# 检查最近导入的
imported = [s for s in sources if "imported_at" in s]
print(f"动态导入: {len(imported)}")

if imported:
    print(f"\n最近5个导入:")
    for s in imported[-5:]:
        print(f"  - {s['id']} ({s.get('imported_at', '')})")
