#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
verify_wild_architect.py - 验证野生架构师模式所有更新的一致性
"""

import os
import sys
from pathlib import Path

# 设置路径
TOOLS_DIR = Path(__file__).parent  # _memory_/tools/
MEMORY_DIR = TOOLS_DIR.parent      # _memory_/
CONFIG_DIR = MEMORY_DIR / "config"
DOCS_DIR = MEMORY_DIR / "docs"

def check_file_exists(filepath, description):
    """检查文件是否存在"""
    if Path(filepath).exists():
        print(f"  [OK] {description}: {filepath}")
        return True
    else:
        print(f"  [ERROR] {description}缺失: {filepath}")
        return False

def check_file_contains(filepath, keyword, description):
    """检查文件包含特定关键词"""
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            content = f.read()
            if keyword in content:
                print(f"  [OK] {description}")
                return True
            else:
                print(f"  [ERROR] {description} - 未找到关键词: {keyword}")
                return False
    except Exception as e:
        print(f"  [ERROR] {description} - 读取失败: {e}")
        return False

def main():
    print("=" * 60)
    print("野生架构师模式更新一致性验证")
    print("=" * 60)
    
    all_passed = True
    
    # 1. 核心模块
    print("\n1. 核心模块检查")
    all_passed &= check_file_exists(
        TOOLS_DIR / "_action_engine.py",
        "行动引擎"
    )
    all_passed &= check_file_exists(
        TOOLS_DIR / "_wild_architect.py",
        "野生架构师"
    )
    
    # 2. 配置文件
    print("\n2. 配置文件检查")
    all_passed &= check_file_exists(
        CONFIG_DIR / "action_engine.json",
        "行动引擎配置"
    )
    all_passed &= check_file_exists(
        CONFIG_DIR / "wild_architect.json",
        "野生架构师配置"
    )
    
    # 3. 启动协议
    print("\n3. 启动协议检查（AGENTS.md）")
    agents_path = Path(__file__).parent.parent / "AGENTS.md"
    all_passed &= check_file_exists(agents_path, "AGENTS.md")
    all_passed &= check_file_contains(
        agents_path,
        "行动引擎 + 野生架构师模式",
        "Phase 1新增行动引擎"
    )
    all_passed &= check_file_contains(
        agents_path,
        "行动引擎 + 野生架构师模式",
        "L2.0章节"
    )
    
    # 4. 开发文档
    print("\n4. 开发文档检查（DEVELOP.md）")
    develop_path = MEMORY_DIR / "DEVELOP.md"
    all_passed &= check_file_contains(
        develop_path,
        "CFA行动引擎与野生架构师双系统架构升级",
        "DEVELOP.md更新记录"
    )
    
    # 5. 新AI指引
    print("\n5. 新AI指引检查（README.md）")
    readme_path = MEMORY_DIR / "README.md"
    all_passed &= check_file_contains(
        readme_path,
        "Phase 1（Bootstrap + 行动引擎）",
        "README.md启动流程"
    )
    all_passed &= check_file_contains(
        readme_path,
        "行动引擎与野生架构师模式",
        "README.md使用说明"
    )
    
    # 6. GUI配置中心
    print("\n6. GUI配置中心检查")
    gui_path = TOOLS_DIR / "dist" / "gui" / "config.html"
    all_passed &= check_file_contains(
        gui_path,
        "11.6 野生架构师",
        "TAB 11.6按钮"
    )
    all_passed &= check_file_contains(
        gui_path,
        "野生架构师模式配置",
        "TAB 11.6内容"
    )
    
    # 7. GUI后端API
    print("\n7. GUI后端API检查")
    gui_server_path = TOOLS_DIR / "_gui_server.py"
    all_passed &= check_file_contains(
        gui_server_path,
        "/api/config/architect-mode",
        "野生架构师API端点"
    )
    
    # 8. 使用示例文档
    print("\n8. 使用示例文档检查")
    all_passed &= check_file_exists(
        DOCS_DIR / "野生架构师使用示例.md",
        "使用示例文档"
    )
    
    # 9. 热缓存标记
    print("\n9. 热缓存标记检查（HOT_CACHE.md）")
    hotcache_path = MEMORY_DIR / "HOT_CACHE.md"
    all_passed &= check_file_contains(
        hotcache_path,
        "野生架构师模式 [ACTIVE]",
        "HOT_CACHE.md标记"
    )
    
    # 10. 记忆日志
    print("\n10. 记忆日志检查")
    memory_path = MEMORY_DIR / "memory" / "2026-05-24.md"
    all_passed &= check_file_contains(
        memory_path,
        "CFA行动引擎与野生架构师双系统架构升级",
        "当日日志记录"
    )
    
    # 总结
    print("\n" + "=" * 60)
    if all_passed:
        print("[OK] 所有检查通过！野生架构师模式更新一致。")
    else:
        print("[ERROR] 部分检查失败，请检查上述错误。")
    print("=" * 60)
    
    return 0 if all_passed else 1

if __name__ == '__main__':
    sys.exit(main())
