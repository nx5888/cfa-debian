#!/usr/bin/env python3
# encoding: utf-8
"""
离线测试配置管理器
==================

不依赖GUI服务器，直接测试_config_manager.py
"""

import sys
from pathlib import Path

# 添加tools目录到路径
sys.path.insert(0, str(Path(__file__).parent))

from _config_manager import ConfigManager, save_config, load_config

def test_config_manager():
    """测试配置管理器核心功能"""
    print("="*60)
    print("配置管理器离线测试")
    print("="*60)
    
    manager = ConfigManager()
    
    # 测试1: 保存配置段
    print("\n测试1: 保存配置段")
    test_configs = {
        'vector': {
            'vectorModel': 'test-model-v1',
            'batchSize': 128,
            'vectorThreads': 8,
            'autoIndex': False
        },
        'fcg': {
            'l1_threshold': 0.8,
            'l2_threshold': 0.6,
            'interval_minutes': 15
        },
        'advanced': {
            'port': 9000,
            'debug_mode': True,
            'auto_cleanup': False
        },
        'architecture': {
            'retrieval_level': 'L2',
            'ripple_count': 3,
            'auto_associate': False
        },
        'qwen': {
            'model': 'qwen-max',
            'rpm': 100,
            'api_key': 'test-key-12345'
        },
        'search': {
            'topK': 15,
            'similarityThreshold': 0.75,
            'hybridSearch': True
        },
        'ai_behavior': {
            'autoProgress': False,
            'initiative': 'high'
        },
        'ai_tools': {
            'enabled_tools': ['web_search', 'code_executor'],
            'max_concurrent': 5
        },
        'skills': {
            'skills': [
                {'id': 'test_skill', 'name': '测试技能', 'enabled': True}
            ]
        }
    }
    
    for section, config in test_configs.items():
        print(f"  保存 {section}...")
        save_config(section, config)
    
    print("  ✅ 所有配置段保存成功")
    
    # 测试2: 加载配置段
    print("\n测试2: 加载配置段")
    all_match = True
    for section, expected_config in test_configs.items():
        loaded_config = load_config(section)
        
        # 验证关键字段
        for key, expected_value in expected_config.items():
            actual_value = loaded_config.get(key)
            if actual_value != expected_value:
                print(f"  ❌ {section}.{key}: 期望={expected_value}, 实际={actual_value}")
                all_match = False
    
    if all_match:
        print("  ✅ 所有配置段加载成功，数据一致")
    else:
        print("  ❌ 部分配置数据不一致")
    
    # 测试3: 点号路径访问
    print("\n测试3: 点号路径访问")
    manager.set_value('test.nested.value', 'hello')
    value = manager.get_value('test.nested.value')
    
    if value == 'hello':
        print("  ✅ 点号路径访问正常")
    else:
        print(f"  ❌ 点号路径访问失败: 期望=hello, 实际={value}")
    
    # 测试4: 配置验证
    print("\n测试4: 配置验证")
    errors = manager.validate()
    
    if not errors:
        print("  ✅ 配置验证通过")
    else:
        print(f"  ⚠️  配置验证警告: {errors}")
    
    # 测试5: 备份文件
    print("\n测试5: 备份文件")
    backup_dir = Path(__file__).parent.parent / "config" / "backups"
    if backup_dir.exists():
        backup_files = list(backup_dir.glob("settings_*.json"))
        print(f"  ✅ 备份文件数: {len(backup_files)}")
        if backup_files:
            print(f"  最新备份: {backup_files[-1].name}")
    else:
        print("  ⚠️  备份目录不存在")
    
    # 测试6: 配置文件内容
    print("\n测试6: 配置文件内容检查")
    settings_file = Path(__file__).parent.parent / "config" / "settings.json"
    
    if settings_file.exists():
        import json
        with open(settings_file, 'r', encoding='utf-8') as f:
            settings = json.load(f)
        
        sections = list(settings.keys())
        print(f"  ✅ 配置文件存在，包含 {len(sections)} 个配置段")
        print(f"  配置段: {', '.join(sections)}")
        
        # 验证至少包含测试的配置段
        required_sections = ['vector', 'fcg', 'advanced', 'architecture', 'qwen', 'search', 'ai_behavior', 'ai_tools', 'skills']
        missing = [s for s in required_sections if s not in sections]
        
        if not missing:
            print(f"  ✅ 所有测试配置段都已保存")
        else:
            print(f"  ❌ 缺失配置段: {missing}")
    else:
        print("  ❌ 配置文件不存在")
    
    # 汇总
    print("\n" + "="*60)
    print("测试完成")
    print("="*60)
    
    return 0 if all_match else 1


if __name__ == "__main__":
    try:
        exit_code = test_config_manager()
        exit(exit_code)
    except Exception as e:
        print(f"\n❌ 测试失败: {e}")
        import traceback
        traceback.print_exc()
        exit(1)
