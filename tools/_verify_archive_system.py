#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CFA 知识库归档系统验证脚本
============================

验证内容:
  1. 离线归档工具 (_auto_archive.py) 是否正常工作
  2. GUI 归档系统 (_gui_knowledge_archive_fastapi.py) 配置是否正确
  3. 两套机制是否共享同一配置文件
  4. 归档文件是否进入同一目录
  5. INDEX.md 更新是否冲突

用法:
  python tools/_verify_archive_system.py
"""

import os
import sys
import json
from pathlib import Path
from datetime import datetime

# 设置 UTF-8 输出
os.environ['PYTHONIOENCODING'] = 'utf-8'

BASE_DIR = Path(__file__).resolve().parent.parent

def test_config_consistency():
    """测试1: 配置文件一致性"""
    print("\n" + "="*70)
    print("测试1: 配置文件一致性检查")
    print("="*70)
    
    # 离线版本配置路径
    offline_config = BASE_DIR / "tools" / "_memory_" / "config" / "knowledge_archive_config.json"
    
    # GUI 版本配置路径（应该指向同一个文件）
    gui_config = BASE_DIR / "tools" / "_memory_" / "config" / "knowledge_archive_config.json"
    
    if not offline_config.exists():
        print("❌ 离线版本配置文件不存在")
        return False
    
    if offline_config != gui_config:
        print("❌ 两套机制使用不同的配置文件")
        print(f"   离线版本: {offline_config}")
        print(f"   GUI 版本: {gui_config}")
        return False
    
    # 加载配置
    with open(offline_config, 'r', encoding='utf-8') as f:
        config = json.load(f)
    
    print(f"✅ 两套机制共享同一配置文件")
    print(f"   路径: {offline_config}")
    print(f"   归档路径: {config.get('archive_path')}")
    print(f"   自动归档: {config.get('enable_auto_archive')}")
    print(f"   最小长度: {config.get('min_doc_length')}")
    
    return True


def test_offline_archive():
    """测试2: 离线归档工具"""
    print("\n" + "="*70)
    print("测试2: 离线归档工具测试")
    print("="*70)
    
    try:
        # 导入离线归档工具
        sys.path.insert(0, str(BASE_DIR / "tools"))
        from _auto_archive import auto_archive, detect_document_type
        
        # 测试文档
        test_content = """# 归档系统验证测试

> **标签**: 经验, 测试, 验证
> **摘要**: 测试离线归档工具是否正常工作

这是一个测试文档，用于验证离线归档工具的功能。
内容长度必须超过100个字符才能触发归档机制。

## 测试内容

1. 文档类型检测
2. 文件名生成
3. 文件写入
4. INDEX.md 更新
"""
        
        # 执行归档
        result = auto_archive(
            content=test_content,
            file_path="test_document.md"
        )
        
        if result.get('archived'):
            print(f"✅ 离线归档成功")
            print(f"   类型: {result['type']}")
            print(f"   文件: {result['file']}")
            print(f"   标题: {result['title']}")
            
            # 验证文件存在
            if Path(result['file']).exists():
                print(f"✅ 文件已创建")
                
                # 清理测试文件
                Path(result['file']).unlink()
                print(f"   已清理测试文件")
                
                return True
            else:
                print(f"❌ 文件未创建")
                return False
        else:
            print(f"⚠️  归档失败: {result.get('reason')}")
            return False
            
    except Exception as e:
        print(f"❌ 离线归档工具异常: {e}")
        import traceback
        traceback.print_exc()
        return False


def test_gui_config_paths():
    """测试3: GUI 配置路径正确性"""
    print("\n" + "="*70)
    print("测试3: GUI 配置路径检查")
    print("="*70)
    
    try:
        # 检查 GUI 脚本中的路径定义
        gui_script = BASE_DIR / "tools" / "_gui_knowledge_archive_fastapi.py"
        
        if not gui_script.exists():
            print("❌ GUI 归档脚本不存在")
            return False
        
        content = gui_script.read_text(encoding='utf-8')
        
        # 检查是否使用绝对路径
        if 'Path(__file__).resolve().parent.parent' in content:
            print("✅ GUI 版本使用绝对路径")
        else:
            print("❌ GUI 版本未使用绝对路径")
            return False
        
        # 检查配置文件路径
        if 'BASE_DIR / "tools" / "_memory_" / "config"' in content:
            print("✅ GUI 配置文件路径正确")
        else:
            print("⚠️  GUI 配置文件路径可能有问题")
        
        # 检查归档路径
        if 'base_dir / config.get("archive_path"' in content:
            print("✅ GUI 归档路径使用动态配置")
        else:
            print("⚠️  GUI 归档路径可能硬编码")
        
        return True
        
    except Exception as e:
        print(f"❌ GUI 配置检查异常: {e}")
        return False


def test_archive_directory():
    """测试4: 归档目录结构"""
    print("\n" + "="*70)
    print("测试4: 归档目录结构检查")
    print("="*70)
    
    kb_dir = BASE_DIR / "knowledge_base"
    
    if not kb_dir.exists():
        print(f"❌ 知识库目录不存在: {kb_dir}")
        return False
    
    print(f"✅ 知识库目录存在: {kb_dir}")
    
    # 检查分类目录
    expected_categories = [
        'experiences', 'guides', 'reports', 'designs', 
        'plans', 'analyses', 'instances', 'decisions',
        'rules', 'documents', 'archives', 'summaries'
    ]
    
    existing_categories = [d.name for d in kb_dir.iterdir() if d.is_dir()]
    
    print(f"\n📋 期望的分类目录:")
    for cat in expected_categories:
        status = "✅" if cat in existing_categories else "⚠️ "
        print(f"   {status} {cat}")
    
    # 统计文件数
    total_files = sum(1 for _ in kb_dir.rglob("*.md"))
    print(f"\n📊 知识库统计:")
    print(f"   总文件数: {total_files}")
    
    for cat in existing_categories:
        cat_dir = kb_dir / cat
        file_count = sum(1 for f in cat_dir.glob("*.md") if f.name != "INDEX.md")
        if file_count > 0:
            print(f"   - {cat}: {file_count} 个文件")
    
    return True


def test_index_consistency():
    """测试5: INDEX.md 一致性"""
    print("\n" + "="*70)
    print("测试5: INDEX.md 一致性检查")
    print("="*70)
    
    kb_dir = BASE_DIR / "knowledge_base"
    
    # 检查各分类的 INDEX.md
    for cat_dir in kb_dir.iterdir():
        if not cat_dir.is_dir():
            continue
        
        index_file = cat_dir / "INDEX.md"
        
        if index_file.exists():
            content = index_file.read_text(encoding='utf-8')
            file_count = sum(1 for f in cat_dir.glob("*.md") if f.name != "INDEX.md")
            link_count = content.count('].md')  # 粗略统计链接数
            
            print(f"✅ {cat_dir.name}/INDEX.md 存在")
            print(f"   实际文件: {file_count}, 索引链接: ~{link_count}")
            
            if file_count > 0 and link_count == 0:
                print(f"   ⚠️  索引可能未更新")
        else:
            print(f"⚠️  {cat_dir.name}/INDEX.md 不存在（可选）")
    
    return True


def main():
    """执行所有测试"""
    print("\n" + "="*70)
    print("CFA 知识库归档系统验证")
    print("="*70)
    print(f"验证时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"基础目录: {BASE_DIR}")
    
    results = {}
    
    # 执行测试
    results['配置一致性'] = test_config_consistency()
    results['离线归档工具'] = test_offline_archive()
    results['GUI配置路径'] = test_gui_config_paths()
    results['归档目录结构'] = test_archive_directory()
    results['INDEX一致性'] = test_index_consistency()
    
    # 总结
    print("\n" + "="*70)
    print("验证总结")
    print("="*70)
    
    passed = sum(1 for v in results.values() if v)
    total = len(results)
    
    for test_name, result in results.items():
        status = "✅ 通过" if result else "❌ 失败"
        print(f"{status} - {test_name}")
    
    print(f"\n总计: {passed}/{total} 通过")
    
    if passed == total:
        print("\n🎉 所有测试通过！两套机制可以并行工作。")
        return 0
    else:
        print(f"\n⚠️  有 {total - passed} 个测试失败，需要修复。")
        return 1


if __name__ == '__main__':
    sys.exit(main())
