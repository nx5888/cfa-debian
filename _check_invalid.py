import json
from pathlib import Path

config_file = Path("_vectorize_config.json")
if config_file.exists():
    with open(config_file, 'r', encoding='utf-8') as f:
        config = json.load(f)
    
    sources = config.get("sources", [])
    print(f"总源数: {len(sources)}")
    print(f"已清除次数: {config.get('cleaned_count', 0)}")
    print(f"最后清除时间: {config.get('last_cleaned', '无')}")
    print()
    
    # 检查无效源
    invalid_count = 0
    for src in sources:
        path = Path(src.get("path", ""))
        if not path.exists():
            invalid_count += 1
            if invalid_count <= 10:
                print(f"❌ {src['id']}: {src['path'][:80]}")
    
    print(f"\n无效源数量: {invalid_count}")
else:
    print("配置文件不存在")
