#!/usr/bin/env python3
# encoding: utf-8
"""
_settings.py - CFA统一配置加载器
==================================

功能：
  1. 从config/settings.json加载配置
  2. 支持环境变量覆盖
  3. 提供配置访问接口
  4. 配置验证和默认值

用法：
  from _settings import get_config, get_value
  
  # 获取完整配置
  config = get_config()
  
  # 获取单个值
  agent_id = get_value('agent.target_agent_id')
  qwenpaw_path = get_value('paths.qwenpaw_cmd')
"""

import os
import json
from pathlib import Path
from typing import Any, Optional

# 配置文件路径
CONFIG_DIR = Path(__file__).resolve().parent.parent / "config"
SETTINGS_FILE = CONFIG_DIR / "settings.json"

# 配置缓存
_config_cache = None


def load_config(force_reload: bool = False) -> dict:
    """
    加载配置文件
    
    Args:
        force_reload: 强制重新加载（忽略缓存）
        
    Returns:
        配置字典
    """
    global _config_cache
    
    if _config_cache is not None and not force_reload:
        return _config_cache
    
    if not SETTINGS_FILE.exists():
        raise FileNotFoundError(f"配置文件不存在: {SETTINGS_FILE}")
    
    with open(SETTINGS_FILE, 'r', encoding='utf-8') as f:
        _config_cache = json.load(f)
    
    # 应用环境变量覆盖
    _apply_env_overrides(_config_cache)
    
    return _config_cache


def _apply_env_overrides(config: dict) -> None:
    """应用环境变量覆盖"""
    # Agent配置
    if os.environ.get("QWENPAW_AGENT_ID"):
        config['agent']['target_agent_id'] = os.environ["QWENPAW_AGENT_ID"]
    
    # GUI配置
    if os.environ.get("CFA_GUI_PORT"):
        config['gui']['port'] = int(os.environ["CFA_GUI_PORT"])
    
    # 路径配置
    if os.environ.get("QWENPAW_CMD"):
        config['paths']['qwenpaw_cmd'] = os.environ["QWENPAW_CMD"]


def get_value(key: str, default: Any = None) -> Any:
    """
    获取配置值（支持点号路径）
    
    Args:
        key: 配置键（如 'agent.target_agent_id'）
        default: 默认值
        
    Returns:
        配置值
    """
    config = load_config()
    
    keys = key.split('.')
    value = config
    
    for k in keys:
        if isinstance(value, dict) and k in value:
            value = value[k]
        else:
            return default
    
    return value


def get_config() -> dict:
    """获取完整配置"""
    return load_config()


def get_platform_path(key: str) -> str:
    """
    获取当前平台的路径配置
    
    Args:
        key: 路径键（如 'qwenpaw_cmd'）
        
    Returns:
        当前平台的路径
    """
    import platform
    
    config = load_config()
    paths = config.get('paths', {})
    
    # 检测操作系统
    system = platform.system().lower()
    
    if system == 'linux':
        return paths.get(f'{key}_linux', paths.get(key, ''))
    elif system == 'darwin':
        return paths.get(f'{key}_macos', paths.get(key, ''))
    else:
        return paths.get(key, '')


def validate_config() -> list:
    """
    验证配置完整性
    
    Returns:
        错误列表（空表示验证通过）
    """
    errors = []
    config = load_config()
    
    # 验证必需字段
    required_fields = [
        ('agent.target_agent_id', str),
        ('agent.from_agent_id', str),
        ('paths.qwenpaw_cmd', str),
        ('gui.host', str),
        ('gui.port', int),
    ]
    
    for field, expected_type in required_fields:
        value = get_value(field)
        if value is None:
            errors.append(f"配置缺失: {field}")
        elif not isinstance(value, expected_type):
            errors.append(f"配置类型错误: {field} 应为 {expected_type.__name__}")
    
    # 验证路径存在性
    qwenpaw_cmd = get_value('paths.qwenpaw_cmd')
    if qwenpaw_cmd and not Path(qwenpaw_cmd).exists():
        errors.append(f"QwenPaw路径不存在: {qwenpaw_cmd}")
    
    # 验证端口范围
    port = get_value('gui.port')
    if port and (port < 1 or port > 65535):
        errors.append(f"GUI端口无效: {port}")
    
    return errors


def reload_config() -> dict:
    """重新加载配置"""
    global _config_cache
    _config_cache = None
    return load_config(force_reload=True)


# 便捷访问函数
def get_agent_config() -> dict:
    """获取Agent配置"""
    return get_value('agent', {})

def get_paths_config() -> dict:
    """获取路径配置"""
    return get_value('paths', {})

def get_backup_config() -> dict:
    """获取备份配置"""
    return get_value('backup', {})

def get_gui_config() -> dict:
    """获取GUI配置"""
    return get_value('gui', {})


if __name__ == "__main__":
    import sys
    
    print("=== CFA配置加载测试 ===\n")
    
    try:
        config = get_config()
        print(f"✅ 配置加载成功")
        print(f"   版本: {config.get('version')}")
        print(f"   目标Agent: {get_value('agent.target_agent_id')}")
        print(f"   QwenPaw路径: {get_value('paths.qwenpaw_cmd')}")
        print(f"   GUI端口: {get_value('gui.port')}")
        
        # 验证配置
        errors = validate_config()
        if errors:
            print(f"\n❌ 配置验证失败:")
            for error in errors:
                print(f"   - {error}")
            sys.exit(1)
        else:
            print(f"\n✅ 配置验证通过")
            
    except Exception as e:
        print(f"❌ 配置加载失败: {e}")
        sys.exit(1)
