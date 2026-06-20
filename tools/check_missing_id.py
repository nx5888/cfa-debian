import json
from pathlib import Path

config_file = Path("D:/workspace/_memory_/_vectorize_config.json")
with open(config_file, 'r', encoding='utf-8') as f:
    config = json.load(f)

sources = config.get("sources", [])
missing_id = [s for s in sources if not s.get("id")]

print(f"总源数: {len(sources)}")
print(f"缺少id字段: {len(missing_id)}")

if missing_id:
    print("\n缺少id的源（前10个）:")
    for i, s in enumerate(missing_id[:10], 1):
        print(f"  {i}. path={s.get('path', '无path')}")
        print(f"     字段: {list(s.keys())}")
