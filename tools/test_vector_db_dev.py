#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
测试向量库连接（开发模式）
============================

用法：
  python test_vector_db_dev.py
"""

import os
import sys
from pathlib import Path

# 设置UTF-8编码
os.environ['PYTHONIOENCODING'] = 'utf-8'

# 添加路径
TOOLS_DIR = Path(__file__).parent
MEMORY_DIR = TOOLS_DIR.parent
sys.path.insert(0, str(TOOLS_DIR))

print("=" * 70)
print("向量库连接测试（开发模式）")
print("=" * 70)
print()

# 1. 检查vector_db目录
print("【步骤1】检查vector_db目录")
vector_dir = MEMORY_DIR / "vector_db"
print(f"路径: {vector_dir}")
print(f"存在: {vector_dir.exists()}")

if vector_dir.exists():
    sqlite_file = vector_dir / "chroma.sqlite3"
    if sqlite_file.exists():
        size_mb = sqlite_file.stat().st_size / (1024 * 1024)
        print(f"数据库文件: {size_mb:.2f} MB")
    print("[OK] 目录检查通过")
else:
    print("[FAIL] 目录不存在")
    sys.exit(1)

print()

# 2. 导入_chroma_concurrent
print("【步骤2】导入_chroma_concurrent模块")
try:
    from _chroma_concurrent import get_chroma_client
    print("[OK] 模块导入成功")
except Exception as e:
    print(f"[FAIL] 模块导入失败: {e}")
    import traceback
    traceback.print_exc()
    sys.exit(1)

print()

# 3. 获取客户端
print("【步骤3】获取ChromaDB客户端")
try:
    client = get_chroma_client()
    print(f"[OK] 客户端获取成功: {type(client)}")
except Exception as e:
    print(f"[FAIL] 客户端获取失败: {e}")
    import traceback
    traceback.print_exc()
    sys.exit(1)

print()

# 4. 列出集合
print("【步骤4】列出所有集合")
try:
    with client.read_lock():
        collections = client.get_client().list_collections()
        print(f"集合数量: {len(collections)}")
        
        if collections:
            print()
            print("【集合详情】")
            for col in collections:
                count = col.count()
                print(f"  - {col.name}: {count} 条")
        else:
            print("[WARN] 没有集合")
            
except Exception as e:
    print(f"[FAIL] 列出集合失败: {e}")
    import traceback
    traceback.print_exc()
    sys.exit(1)

print()

# 5. 计算总向量数
print("【步骤5】计算总向量数")
try:
    total_vectors = 0
    with client.read_lock():
        collections = client.get_client().list_collections()
        for col in collections:
            total_vectors += col.count()
    
    print(f"总向量数: {total_vectors}")
    
    if total_vectors > 0:
        print("[OK] 向量库正常")
    else:
        print("[WARN] 向量库为空")
        
except Exception as e:
    print(f"[FAIL] 计算失败: {e}")
    import traceback
    traceback.print_exc()
    sys.exit(1)

print()
print("=" * 70)
print("测试完成！")
print("=" * 70)
print()
print("【总结】")
print(f"  目录: [OK] {vector_dir}")
print(f"  模块: [OK] _chroma_concurrent")
print(f"  客户端: [OK] 获取成功")
print(f"  集合: [OK] {len(collections) if 'collections' in locals() else 0} 个")
print(f"  向量: [OK] {total_vectors if 'total_vectors' in locals() else 0} 条")
print()
