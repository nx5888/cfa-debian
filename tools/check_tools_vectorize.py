import json
from pathlib import Path

config_file = Path("D:/workspace/_memory_/_vectorize_config.json")
with open(config_file, 'r', encoding='utf-8') as f:
    config = json.load(f)

sources = config.get("sources", [])

# 检查tools目录相关
tools_sources = [s for s in sources if "_memory_\\tools" in s.get("path", "") or "_memory_/tools" in s.get("path", "")]

print(f"总配置源: {len(sources)}")
print(f"tools目录相关源: {len(tools_sources)}")

if tools_sources:
    print("\ntools目录源列表:")
    for s in tools_sources[:20]:
        print(f"  {s.get('path')}")
