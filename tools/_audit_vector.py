"""全面审核向量库内容分布：静态源 vs 懒同步目录"""
import sys, json
sys.path.insert(0, r'D:\workspace\_memory_\deps_tools\_site')

from chromadb import PersistentClient
from pathlib import Path
from collections import Counter

client = PersistentClient(path=r'D:\workspace\_memory_\vector_db')

print("=" * 70)
print("P1: 向量库实际内容分布")
print("=" * 70)

for col_name in ['documents', 'cfa_memory']:
    col = client.get_collection(col_name)
    data = col.get(include=['metadatas'])
    
    sources = Counter()
    for meta in data['metadatas']:
        if meta:
            src = meta.get('source', meta.get('file', '?'))
            sources[src] += 1
    
    print(f"\n[{col_name}] {col.count()} 条, {len(sources)} 个不同来源:")
    for src, cnt in sorted(sources.items()):
        print(f"  {src}: {cnt}")

# P2: 静态源列表 vs 向量库实际内容对比
print(f"\n{'=' * 70}")
print("P2: 静态源列表 vs 向量库对比")
print("=" * 70)

config = json.load(open(r'D:\workspace\_memory_\_vectorize_config.json', 'r', encoding='utf-8'))
all_sources = [s for s in config.get('sources', []) if s.get('enabled')]
static_sources = [s for s in all_sources if not s.get('id', '').startswith('dynamic:')]
dynamic_sources = [s for s in all_sources if s.get('id', '').startswith('dynamic:')]
watched_sources = [s for s in all_sources if s.get('source_tag') == 'watched:auto']

print(f"\n配置总源: {len(all_sources)}")
print(f"  静态源(原始): {len(static_sources)}")
print(f"  动态源(导入): {len(dynamic_sources)}")
print(f"  监控目录自动发现: {len(watched_sources)}")

# 检查哪些静态源在向量库中有数据
cfa_col = client.get_or_create_collection(name='cfa_memory')
cfa_data = cfa_col.get(include=['metadatas'])
db_sources = set()
for meta in cfa_data['metadatas']:
    if meta:
        db_sources.add(meta.get('source', ''))

doc_col = client.get_or_create_collection(name='documents')
doc_data = doc_col.get(include=['metadatas'])
for meta in doc_data['metadatas']:
    if meta:
        db_sources.add(meta.get('source', ''))

# 检查静态源是否在向量库中
print(f"\n静态源入库检查 (共 {len(static_sources)} 个):")
in_db = 0
not_in_db = 0
for src in static_sources:
    src_id = src.get('id', '')
    if src_id in db_sources:
        in_db += 1
    else:
        not_in_db += 1
        if not_in_db <= 10:
            print(f"  [X] {src_id} -> {src.get('path', '?')[:60]}")

print(f"\n  已入库: {in_db}, 未入库: {not_in_db}")

# 检查目标文件
print(f"\n{'=' * 70}")
print("P3: 目标文件检查")
print("=" * 70)

target = '强制闸门文字审批验证指南_20260528_2145'
# 在配置中?
in_config = any(target in s.get('path', '') for s in all_sources)
print(f"  在向量化配置中: {in_config}")

# 在向量库中?
in_vector = any(target in s for s in db_sources)
print(f"  在向量库中: {in_vector}")

# 在磁盘上?
target_file = Path(r'D:\workspace\_memory_\knowledge_base\experiences') / f'{target}.md'
print(f"  文件存在: {target_file.exists()}")
if target_file.exists():
    print(f"  文件大小: {target_file.stat().st_size} bytes")
