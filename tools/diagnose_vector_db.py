#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
向量库诊断脚本 - 检查打包后的向量库环境
==========================================

功能：
  1. 检查vector_db目录和文件
  2. 检查chromadb模块导入
  3. 检查_chroma_concurrent模块
  4. 检查_cfa_lock模块
  5. 尝试连接向量库
  6. 输出详细诊断信息

用法：
  python diagnose_vector_db.py
"""

import os
import sys
from pathlib import Path
from datetime import datetime

def print_section(title):
    """打印分隔符"""
    print("\n" + "=" * 70)
    print(title)
    print("=" * 70)

def check_vector_db_directory():
    """检查向量库目录"""
    print_section("1. 检查向量库目录")
    
    memory_dir = Path(__file__).parent.parent
    vector_dir = memory_dir / "vector_db"
    
    print(f"Memory目录: {memory_dir}")
    print(f"Vector目录: {vector_dir}")
    
    if not vector_dir.exists():
        print("❌ vector_db目录不存在")
        return False
    
    print("✅ vector_db目录存在")
    
    # 检查chroma.sqlite3
    sqlite_file = vector_dir / "chroma.sqlite3"
    if sqlite_file.exists():
        size_mb = sqlite_file.stat().st_size / (1024 * 1024)
        print(f"✅ chroma.sqlite3存在 ({size_mb:.2f} MB)")
    else:
        print("❌ chroma.sqlite3不存在")
        return False
    
    # 检查WAL文件
    wal_file = vector_dir / "chroma.sqlite3-wal"
    if wal_file.exists():
        size_mb = wal_file.stat().st_size / (1024 * 1024)
        print(f"✅ chroma.sqlite3-wal存在 ({size_mb:.2f} MB)")
    
    return True

def check_chromadb_import():
    """检查chromadb模块导入"""
    print_section("2. 检查chromadb模块导入")
    
    try:
        import chromadb
        print(f"✅ chromadb导入成功")
        print(f"   版本: {chromadb.__version__ if hasattr(chromadb, '__version__') else '未知'}")
        print(f"   路径: {chromadb.__file__}")
    except ImportError as e:
        print(f"❌ chromadb导入失败: {e}")
        return False
    except Exception as e:
        print(f"❌ chromadb导入异常: {e}")
        return False
    
    # 检查PersistentClient
    try:
        from chromadb import PersistentClient
        print(f"✅ PersistentClient导入成功")
    except ImportError as e:
        print(f"❌ PersistentClient导入失败: {e}")
        return False
    except Exception as e:
        print(f"❌ PersistentClient导入异常: {e}")
        return False
    
    return True

def check_chroma_concurrent():
    """检查_chroma_concurrent模块"""
    print_section("3. 检查_chroma_concurrent模块")
    
    tools_dir = Path(__file__).parent
    chroma_concurrent_file = tools_dir / "_chroma_concurrent.py"
    
    if not chroma_concurrent_file.exists():
        print(f"❌ _chroma_concurrent.py不存在: {chroma_concurrent_file}")
        return False
    
    print(f"✅ _chroma_concurrent.py存在")
    print(f"   路径: {chroma_concurrent_file}")
    print(f"   大小: {chroma_concurrent_file.stat().st_size} 字节")
    
    # 尝试导入
    sys.path.insert(0, str(tools_dir))
    try:
        from _chroma_concurrent import get_chroma_client
        print(f"✅ _chroma_concurrent导入成功")
        return True
    except ImportError as e:
        print(f"❌ _chroma_concurrent导入失败: {e}")
        return False
    except Exception as e:
        print(f"❌ _chroma_concurrent导入异常: {e}")
        import traceback
        traceback.print_exc()
        return False

def check_cfa_lock():
    """检查_cfa_lock模块"""
    print_section("4. 检查_cfa_lock模块")
    
    tools_dir = Path(__file__).parent
    cfa_lock_file = tools_dir / "_cfa_lock.py"
    
    if not cfa_lock_file.exists():
        print(f"❌ _cfa_lock.py不存在: {cfa_lock_file}")
        return False
    
    print(f"✅ _cfa_lock.py存在")
    print(f"   路径: {cfa_lock_file}")
    print(f"   大小: {cfa_lock_file.stat().st_size} 字节")
    
    # 尝试导入
    try:
        from _cfa_lock import create_lock_manager
        print(f"✅ _cfa_lock导入成功")
        return True
    except ImportError as e:
        print(f"❌ _cfa_lock导入失败: {e}")
        return False
    except Exception as e:
        print(f"❌ _cfa_lock导入异常: {e}")
        return False

def try_connect_vector_db():
    """尝试连接向量库"""
    print_section("5. 尝试连接向量库")
    
    try:
        from _chroma_concurrent import get_chroma_client
        
        memory_dir = Path(__file__).parent.parent
        vector_dir = memory_dir / "vector_db"
        
        print(f"向量库路径: {vector_dir}")
        print("正在连接...")
        
        client = get_chroma_client()
        
        if client is None:
            print("❌ 客户端返回None")
            return False
        
        print(f"✅ 客户端获取成功: {type(client)}")
        
        # 尝试列出集合
        try:
            collections = client.list_collections()
            print(f"✅ 集合列表获取成功")
            print(f"   集合数量: {len(collections) if collections else 0}")
            if collections:
                for col in collections[:5]:  # 只显示前5个
                    print(f"   - {col.name}")
            return True
        except Exception as e:
            print(f"⚠️  列出集合失败: {e}")
            print("（这不影响连接成功）")
            return True
        
    except Exception as e:
        print(f"❌ 连接向量库失败: {e}")
        import traceback
        traceback.print_exc()
        return False

def check_hidden_imports():
    """检查build_exe.bat中的hidden-import是否完整"""
    print_section("6. 检查hidden-import配置")
    
    required_imports = [
        "chromadb",
        "chromadb.config",
        "chromadb.api",
        "chromadb.db",
        "chromadb.api.models",
        "chromadb.api.types",
        "chromadb.telemetry",
        "chromadb.utils",
        "chromadb.errors",
        "_chroma_concurrent",
        "_cfa_lock",
        "_config_manager",
    ]
    
    print("【需要添加到hidden-import的模块】")
    for imp in required_imports:
        try:
            __import__(imp)
            print(f"  ✅ {imp}")
        except ImportError:
            print(f"  ❌ {imp} (导入失败)")
    
    print()
    print("【建议】")
    print("如果打包后向量库无法使用，需要在build_exe.bat中添加：")
    for imp in required_imports:
        print(f"  --hidden-import={imp}")

def generate_report(results):
    """生成诊断报告"""
    print_section("诊断报告总结")
    
    print()
    print("【检查结果】")
    for check_name, passed in results.items():
        status = "✅ 通过" if passed else "❌ 失败"
        print(f"  {check_name}: {status}")
    
    print()
    total = len(results)
    passed = sum(1 for v in results.values() if v)
    failed = total - passed
    
    print(f"【统计】")
    print(f"  总计: {total} 项")
    print(f"  通过: {passed} 项")
    print(f"  失败: {failed} 项")
    print(f"  通过率: {passed/total*100:.1f}%")
    
    print()
    if passed == total:
        print("✅ 所有检查通过！向量库环境正常。")
    else:
        print("⚠️  部分检查失败，需要修复。")
        print()
        print("【修复建议】")
        if not results.get("chromadb模块"):
            print("  1. 安装chromadb: pip install chromadb")
        if not results.get("_chroma_concurrent模块"):
            print("  2. 检查_chroma_concurrent.py是否存在")
        if not results.get("_cfa_lock模块"):
            print("  3. 检查_cfa_lock.py是否存在")
        if not results.get("向量库连接"):
            print("  4. 检查vector_db/chroma.sqlite3是否存在")
            print("  5. 检查build_exe.bat的hidden-import是否完整")
    
    print()

def main():
    """主函数"""
    print("=" * 70)
    print("CFA向量库诊断工具")
    print("=" * 70)
    print(f"诊断时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"Python版本: {sys.version}")
    print(f"运行目录: {os.getcwd()}")
    
    results = {}
    
    # 1. 检查目录
    results["向量库目录"] = check_vector_db_directory()
    
    # 2. 检查chromadb
    results["chromadb模块"] = check_chromadb_import()
    
    # 3. 检查_chroma_concurrent
    results["_chroma_concurrent模块"] = check_chroma_concurrent()
    
    # 4. 检查_cfa_lock
    results["_cfa_lock模块"] = check_cfa_lock()
    
    # 5. 尝试连接
    results["向量库连接"] = try_connect_vector_db()
    
    # 6. 检查hidden-imports
    check_hidden_imports()
    
    # 生成报告
    generate_report(results)
    
    # 返回退出码
    all_passed = all(results.values())
    sys.exit(0 if all_passed else 1)

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\n❌ 用户中断")
        sys.exit(1)
    except Exception as e:
        print(f"\n\n❌ 诊断失败: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
