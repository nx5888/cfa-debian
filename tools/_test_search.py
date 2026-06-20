"""测试向量库：通过metadata搜索目标文件（无需下载embedding模型）"""
import sys
sys.path.insert(0, r'D:\workspace\_memory_\deps_tools\_site')

from chromadb import PersistentClient

client = PersistentClient(path=r'D:\workspace\_memory_\vector_db')

print("=" * 60)
print("向量库Collections:")
for col in client.list_collections():
    print(f"  {col.name}: {col.count()} vectors")

# 在所有collection中搜索目标文件的metadata
target_keywords = ['强制闸门', '审批验证指南', '20260528_2145', 'force_gate']

for col_name in ['documents', 'cfa_memory']:
    col = client.get_or_create_collection(name=col_name)
    print(f"\n{'=' * 60}")
    print(f"[{col_name}] 搜索目标文件 (共 {col.count()} 条)")
    print("=" * 60)
    
    # 获取所有metadata（不需要embedding）
    all_data = col.get(include=['metadatas'])
    
    found = []
    for id_, meta in zip(all_data['ids'], all_data['metadatas']):
        if meta is None:
            continue
        meta_str = str(meta)
        for kw in target_keywords:
            if kw in meta_str:
                source = meta.get('source', meta.get('file', meta.get('path', '?')))
                found.append((id_, source, meta))
                break
    
    if found:
        print(f"  找到 {len(found)} 条匹配:")
        for i, (id_, source, meta) in enumerate(found):
            print(f"\n  [{i+1}] ID: {id_[:50]}")
            print(f"      Source: {source}")
            # 显示所有metadata字段
            for k, v in meta.items():
                if k != 'source' and k != 'file' and k != 'path':
                    val_str = str(v)[:80]
                    print(f"      {k}: {val_str}")
    else:
        print(f"  未找到匹配文件")
    
    # 额外：显示所有不同的source文件（只看文件名）
    print(f"\n  --- [{col_name}] 所有source文件 ---")
    sources = set()
    for meta in all_data['metadatas']:
        if meta:
            s = meta.get('source', meta.get('file', ''))
            if s:
                # 只取文件名
                name = s.split('\\')[-1] if '\\' in s else s.split('/')[-1]
                sources.add(name)
    
    for s in sorted(sources):
        if '审批' in s or '闸门' in s or 'gate' in s.lower() or '20260528' in s:
            print(f"  >>> {s}")  # 高亮匹配
        elif len(sources) <= 50:
            print(f"      {s}")
    
    if len(sources) > 50:
        print(f"  ... 共 {len(sources)} 个不同文件")
