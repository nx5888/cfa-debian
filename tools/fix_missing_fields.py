#!/usr/bin/env python3
"""修复向量化配置中缺少id字段的源"""

import json
from pathlib import Path

config_file = Path("D:/workspace/_memory_/_vectorize_config.json")

with open(config_file, 'r', encoding='utf-8') as f:
    config = json.load(f)

sources = config.get("sources", [])

fixed_count = 0
for source in sources:
    # 如果缺少id字段，从path生成
    if not source.get("id"):
        path = source.get("path", "")
        if path:
            # 提取文件名（不含扩展名）作为id
            file_name = Path(path).stem
            source["id"] = file_name
            fixed_count += 1
    
    # 如果缺少其他字段，添加默认值
    if "parser" not in source:
        source["parser"] = "section_h2"
    if "priority" not in source:
        source["priority"] = "medium"
    if "min_section_length" not in source:
        source["min_section_length"] = 50
    if "max_section_length" not in source:
        source["max_section_length"] = 800
    if "skip_sections" not in source:
        source["skip_sections"] = []

# 保存修复后的配置
with open(config_file, 'w', encoding='utf-8') as f:
    json.dump(config, f, ensure_ascii=False, indent=2)

print(f"✅ 修复了 {fixed_count} 个缺少id字段的源")
print(f"📊 总源数: {len(sources)}")
