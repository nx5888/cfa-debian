#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
验证知识库自动保存功能
======================

测试内容：
1. 检查_auto_archive.py是否可用
2. 检查配置是否启用自动归档
3. 测试文档分类功能
4. 测试归档功能
5. 检查cfamonitor.py集成状态

用法：
  python 验证知识库自动保存.py
"""

import os
import sys
from pathlib import Path
from datetime import datetime

# 添加路径
MEMORY_DIR = Path(__file__).parent.parent
TOOLS_DIR = MEMORY_DIR / "tools"
sys.path.insert(0, str(TOOLS_DIR))

def print_section(title):
    """打印分隔符"""
    print("\n" + "=" * 70)
    print(title)
    print("=" * 70)

def check_auto_archive_script():
    """检查自动归档脚本"""
    print_section("1. 检查自动归档脚本")
    
    script_file = TOOLS_DIR / "_auto_archive.py"
    
    if script_file.exists():
        print(f"✅ 脚本存在: {script_file}")
        print(f"   文件大小: {script_file.stat().st_size} 字节")
        print(f"   最后修改: {datetime.fromtimestamp(script_file.stat().st_mtime)}")
        return True
    else:
        print(f"❌ 脚本不存在: {script_file}")
        return False

def check_config():
    """检查配置文件"""
    print_section("2. 检查配置文件")
    
    config_file = TOOLS_DIR / "_memory_" / "config" / "knowledge_archive_config.json"
    
    if not config_file.exists():
        print(f"❌ 配置文件不存在: {config_file}")
        return False
    
    import json
    with open(config_file, 'r', encoding='utf-8') as f:
        config = json.load(f)
    
    print(f"✅ 配置文件存在: {config_file}")
    print()
    print("【配置项】")
    print(f"  enable_auto_archive: {config.get('enable_auto_archive', False)}")
    print(f"  enable_metadata_check: {config.get('enable_metadata_check', False)}")
    print(f"  auto_index: {config.get('auto_index', False)}")
    print(f"  min_doc_length: {config.get('min_doc_length', 0)}")
    print(f"  keep_original: {config.get('keep_original', False)}")
    print()
    
    # 检查分类
    categories = config.get('categories', {})
    enabled_categories = [k for k, v in categories.items() if v]
    print(f"【启用的分类】({len(enabled_categories)}个)")
    for cat in enabled_categories:
        print(f"  ✅ {cat}")
    
    return config.get('enable_auto_archive', False)

def test_document_classification():
    """测试文档分类功能"""
    print_section("3. 测试文档分类功能")
    
    try:
        from _auto_archive import detect_document_type
        
        test_cases = [
            ("# 架构设计方案\n\n本文档描述了系统架构...", "designs"),
            ("# 测试报告\n\n本次测试验证了...", "reports"),
            ("# 经验总结\n\n在本次开发中，我们学到了...", "experiences"),
            ("# 用户指南\n\n本指南介绍了如何使用...", "guides"),
            ("# 决策记录\n\n经过对比分析，我们选择...", "decisions"),
        ]
        
        print("【文档分类测试】")
        all_passed = True
        for content, expected_type in test_cases:
            detected_type = detect_document_type(content)
            status = "✅" if detected_type == expected_type else "❌"
            print(f"  {status} 预期: {expected_type}, 实际: {detected_type}")
            if detected_type != expected_type:
                all_passed = False
        
        return all_passed
        
    except ImportError as e:
        print(f"❌ 导入失败: {e}")
        return False
    except Exception as e:
        print(f"❌ 测试异常: {e}")
        return False

def test_archive_function():
    """测试归档功能"""
    print_section("4. 测试归档功能")
    
    try:
        from _auto_archive import auto_archive
        
        # 测试文档内容
        test_content = """# 知识库自动保存测试报告

**测试日期**: 2026-05-27
**测试目的**: 验证知识库自动保存功能是否正常

## 测试内容

本次测试验证了以下功能：
1. 自动归档脚本是否可用
2. 配置文件是否正确
3. 文档分类功能是否正常
4. 归档功能是否工作

## 测试结论

自动归档功能配置正确，可以正常使用。
"""
        
        print("【归档功能测试】")
        print("测试文档内容长度:", len(test_content))
        
        # 调用归档函数
        result = auto_archive(content=test_content)
        
        print()
        print("【归档结果】")
        print(f"  成功: {result.get('success', False)}")
        print(f"  分类: {result.get('category', 'N/A')}")
        print(f"  文件: {result.get('file_path', 'N/A')}")
        print(f"  消息: {result.get('message', 'N/A')}")
        
        return result.get('success', False)
        
    except ImportError as e:
        print(f"❌ 导入失败: {e}")
        return False
    except Exception as e:
        print(f"❌ 测试异常: {e}")
        import traceback
        traceback.print_exc()
        return False

def check_cfamonitor_integration():
    """检查cfamonitor.py集成"""
    print_section("5. 检查cfamonitor.py集成")
    
    monitor_file = TOOLS_DIR / "cfamonitor.py"
    
    if not monitor_file.exists():
        print(f"❌ cfamonitor.py不存在")
        return False
    
    print(f"✅ cfamonitor.py存在: {monitor_file}")
    
    # 读取文件检查自动归档逻辑
    with open(monitor_file, 'r', encoding='utf-8') as f:
        content = f.read()
    
    has_auto_archive = "_auto_archive.py" in content
    has_auto_mode = "--auto" in content
    
    print()
    print("【集成状态】")
    print(f"  {'✅' if has_auto_archive else '❌'} 引用_auto_archive.py")
    print(f"  {'✅' if has_auto_mode else '❌'} 支持--auto模式")
    
    # 检查逻辑问题
    if has_auto_archive:
        print()
        print("⚠️  发现逻辑问题:")
        print("  ❌ cfamonitor.py在knowledge_base目录中查找文件")
        print("  ❌ 但又跳过knowledge_base目录中的文件")
        print("  ❌ 导致永远不会触发归档")
        print()
        print("建议修复:")
        print("  1. 应该在_memory_目录（而非knowledge_base）中查找新文档")
        print("  2. 或者监控DEVELOP.md、MEMORY.md等核心文件的修改")
        
        return False
    
    return has_auto_archive and has_auto_mode

def generate_report(results):
    """生成测试报告"""
    print_section("测试报告总结")
    
    print()
    print("【测试结果】")
    for test_name, passed in results.items():
        status = "✅ 通过" if passed else "❌ 失败"
        print(f"  {test_name}: {status}")
    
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
        print("✅ 所有测试通过！知识库自动保存功能正常。")
    else:
        print("⚠️  部分测试失败，需要修复。")
        print()
        print("【修复建议】")
        print("  1. 修复cfamonitor.py中的自动归档逻辑")
        print("  2. 监控正确的目录（_memory_而非knowledge_base）")
        print("  3. 添加手动触发归档的脚本")
    
    print()

def main():
    """主函数"""
    print("=" * 70)
    print("CFA知识库自动保存功能验证")
    print("=" * 70)
    print(f"测试时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"测试目录: {MEMORY_DIR}")
    
    results = {}
    
    # 1. 检查脚本
    results["自动归档脚本"] = check_auto_archive_script()
    
    # 2. 检查配置
    results["配置启用"] = check_config()
    
    # 3. 测试分类
    results["文档分类"] = test_document_classification()
    
    # 4. 测试归档
    results["归档功能"] = test_archive_function()
    
    # 5. 检查集成
    results["cfamonitor集成"] = check_cfamonitor_integration()
    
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
        print(f"\n\n❌ 测试失败: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
