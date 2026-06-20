#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
打包后向量库诊断脚本
======================

用于诊断打包后的exe为什么无法连接向量库

用法：
  将此脚本添加到PyInstaller打包配置中
  或在开发模式运行检查环境
"""

import os
import sys
from pathlib import Path

print("=" * 70)
print("打包环境诊断")
print("=" * 70)
print()

# 1. Python信息
print("【1. Python环境】")
print(f"  Python路径: {sys.executable}")
print(f"  Python版本: {sys.version}")
print(f"  是否打包: {getattr(sys, 'frozen', False)}")
print()

# 2. sys.path
print("【2. sys.path】")
for i, p in enumerate(sys.path[:10], 1):
    exists = "OK" if os.path.exists(p) else "MISSING"
    print(f"  {i}. [{exists}] {p}")
print()

# 3. 检查chromadb
print("【3. chromadb模块检查】")
try:
    import chromadb
    print(f"  [OK] chromadb导入成功")
    print(f"  版本: {getattr(chromadb, '__version__', '未知')}")
    print(f"  路径: {chromadb.__file__}")
except ImportError as e:
    print(f"  [FAIL] chromadb导入失败: {e}")
    print()
    print("  可能原因:")
    print("  1. PyInstaller没有打包chromadb")
    print("  2. hidden-import配置不正确")
    print("  3. deps_tools/_site没有在sys.path中")
print()

# 4. 检查deps_tools/_site
print("【4. deps_tools/_site检查】")
script_dir = Path(__file__).parent if not getattr(sys, 'frozen', False) else Path(sys.executable).parent
deps_site = script_dir.parent / "deps_tools" / "_site"

if deps_site.exists():
    print(f"  [OK] deps_tools/_site存在: {deps_site}")
    
    # 检查chromadb是否在_site中
    chromadb_in_site = deps_site / "chromadb"
    if chromadb_in_site.exists():
        print(f"  [OK] chromadb在_site中: {chromadb_in_site}")
    else:
        print(f"  [FAIL] chromadb不在_site中")
else:
    print(f"  [FAIL] deps_tools/_site不存在")
    print(f"  查找路径: {deps_site}")
    
    # 尝试其他可能的位置
    print()
    print("  尝试其他位置...")
    possible_paths = [
        script_dir / "deps_tools" / "_site",
        script_dir / "_site",
        Path.cwd() / "deps_tools" / "_site",
    ]
    for p in possible_paths:
        if p.exists():
            print(f"  [OK] 找到: {p}")
            break
    else:
        print(f"  [FAIL] 未找到deps_tools/_site")
print()

# 5. 检查bootstrap
print("【5. _bootstrap.py检查】")
bootstrap_files = [
    script_dir.parent / "deps_tools" / "_bootstrap.py",
    script_dir / "deps_tools" / "_bootstrap.py",
    Path.cwd() / "deps_tools" / "_bootstrap.py",
]

bootstrap_found = False
for boot in bootstrap_files:
    if boot.exists():
        print(f"  [OK] bootstrap存在: {boot}")
        bootstrap_found = True
        
        # 读取并检查bootstrap内容
        with open(boot, 'r', encoding='utf-8') as f:
            content = f.read()
            if '_site' in content:
                print(f"  [OK] bootstrap包含_site路径逻辑")
            if 'add_deps_path' in content:
                print(f"  [OK] bootstrap有add_deps_path函数")
        break

if not bootstrap_found:
    print(f"  [FAIL] bootstrap未找到")
print()

# 6. 检查_chroma_concurrent.py
print("【6. _chroma_concurrent.py检查】")
chroma_files = [
    script_dir / "_chroma_concurrent.py",
    script_dir.parent / "tools" / "_chroma_concurrent.py",
]

chroma_found = False
for cf in chroma_files:
    if cf.exists():
        print(f"  [OK] _chroma_concurrent.py存在: {cf}")
        chroma_found = True
        
        # 检查导入顺序
        with open(cf, 'r', encoding='utf-8') as f:
            lines = f.readlines()
            bootstrap_line = None
            import_chroma_line = None
            
            for i, line in enumerate(lines, 1):
                if '_bootstrap.py' in line and 'exec' in line:
                    bootstrap_line = i
                if 'import chromadb' in line and not line.strip().startswith('#'):
                    import_chroma_line = i
            
            if bootstrap_line and import_chroma_line:
                print(f"  bootstrap在第 {bootstrap_line} 行")
                print(f"  import chromadb在第 {import_chroma_line} 行")
                if bootstrap_line < import_chroma_line:
                    print(f"  [OK] 顺序正确（bootstrap在前）")
                else:
                    print(f"  [FAIL] 顺序错误（import在前！）")
        break

if not chroma_found:
    print(f"  [FAIL] _chroma_concurrent.py未找到")
print()

# 7. 尝试导入
print("【7. 实际导入测试】")
try:
    # 先执行bootstrap
    for boot in bootstrap_files:
        if boot.exists():
            print(f"  执行bootstrap: {boot}")
            exec(open(boot, encoding='utf-8').read())
            break
    
    # 再导入chromadb
    print("  导入chromadb...")
    import chromadb
    print(f"  [OK] chromadb导入成功")
    
    # 测试连接
    print("  连接向量库...")
    from _chroma_concurrent import get_chroma_client
    client = get_chroma_client()
    print(f"  [OK] 客户端获取成功")
    
    with client.read_lock():
        collections = client.get_client().list_collections()
        total = sum(c.count() for c in collections)
        print(f"  [OK] 集合数: {len(collections)}")
        print(f"  [OK] 总向量数: {total}")
        
except Exception as e:
    print(f"  [FAIL] 失败: {e}")
    import traceback
    traceback.print_exc()
print()

print("=" * 70)
print("诊断完成")
print("=" * 70)
