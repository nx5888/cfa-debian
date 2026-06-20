# -*- coding: utf-8 -*-
"""检查 imports 目录下哪些文档未向量化入库"""
import json
import os
from pathlib import Path

BASE = Path(r'D:\workspace\_memory_')
IMPORTS = BASE / 'imports'
CONFIG = BASE / '_vectorize_config.json'

# 读取配置文件
with open(CONFIG, 'r', encoding='utf-8') as f:
    config = json.load(f)

# 获取已配置的源（enabled=true）
configured_paths = set()
for src in config['sources']:
    if src.get('enabled', False):
        path = src['path']
        # 转换为相对于 imports 的路径
        if path.startswith('imports/'):
            configured_paths.add(path.replace('imports/', ''))
        elif path.startswith('memory_skills://'):
            pass  # skills 目录单独处理
        # 其他路径不在 imports 下

print("=" * 80)
print("已配置的 imports 路径:")
print("=" * 80)
for p in sorted(configured_paths):
    print(f"  ✓ {p}")

print("\n" + "=" * 80)
print("检查 imports 目录下未入库的 Markdown 文件:")
print("=" * 80)

# 遍历 imports 目录
unindexed = []
for md_file in IMPORTS.rglob('*.md'):
    rel_path = md_file.relative_to(IMPORTS)
    rel_str = str(rel_path).replace('\\', '/')
    
    # 检查是否在配置中
    is_configured = False
    for cfg_path in configured_paths:
        # 精确匹配或目录匹配
        if rel_str == cfg_path or rel_str.startswith(cfg_path):
            is_configured = True
            break
    
    if not is_configured:
        # 跳过 .qoder 目录（repowiki 已配置为 CFArepowiki）
        if rel_str.startswith('.qoder/'):
            continue
        # 跳过 skills 目录（已单独配置）
        if rel_str.startswith('skills/'):
            continue
            
        size = md_file.stat().st_size
        unindexed.append((rel_str, size))

if unindexed:
    print(f"\n发现 {len(unindexed)} 个未入库的 Markdown 文件:\n")
    for path, size in sorted(unindexed, key=lambda x: x[0]):
        print(f"  ✗ {path} ({size:,} bytes)")
else:
    print("\n✅ 所有 imports 下的 Markdown 文件都已入库!")

# 特别检查 Echo 目录
print("\n" + "=" * 80)
print("Echo 目录文件检查:")
print("=" * 80)
echo_dir = IMPORTS / 'Echo'
if echo_dir.exists():
    for f in echo_dir.glob('*.md'):
        in_config = any('Echo' in p and f.name in p for p in configured_paths)
        status = "✓ 已入库" if in_config else "✗ 未入库"
        print(f"  {status}: {f.name} ({f.stat().st_size:,} bytes)")

print("\n" + "=" * 80)
print("总结:")
print("=" * 80)
print(f"配置文件版本: {config.get('version', 'N/A')}")
print(f"最后更新: {config.get('last_modified', 'N/A')}")
print(f"已配置源数量: {len([s for s in config['sources'] if s.get('enabled', False)])}")
print(f"未入库文件数: {len(unindexed)}")
