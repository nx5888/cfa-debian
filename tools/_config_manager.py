#!/usr/bin/env python3
# encoding: utf-8
"""
_config_manager.py - CFA统一配置管理器
========================================

功能：
  1. 统一配置读写（settings.json）
  2. 配置分类管理（gui/agent/backup/fcg等）
  3. 配置验证
  4. 配置热加载
  5. 配置备份

用法：
  from _config_manager import ConfigManager
  
  manager = ConfigManager()
  manager.save_section('gui', {'port': 8899})
  config = manager.load_section('gui')
"""

import json
import os
import sys
from pathlib import Path
from datetime import datetime
from typing import Dict, Any, Optional
import shutil


def _get_memory_dir() -> Path:
    """获取_memory_根目录（打包/开发双模式）"""
    if getattr(sys, 'frozen', False):
        _exe_dir = Path(sys.executable).resolve().parent
        base = _exe_dir.parent.parent.parent  # _memory_/
        if not (base / "config").exists():
            base = Path(r"D:\workspace\_memory_")
        return base
    else:
        return Path(__file__).resolve().parent.parent


class ConfigManager:
    """统一配置管理器"""
    
    def __init__(self, config_dir: Path = None):
        if config_dir is None:
            config_dir = _get_memory_dir() / "config"
        
        self.config_dir = config_dir
        self.settings_file = config_dir / "settings.json"
        self.backup_dir = config_dir / "backups"
        
        # 确保目录存在
        self.config_dir.mkdir(parents=True, exist_ok=True)
        self.backup_dir.mkdir(parents=True, exist_ok=True)
        
        # 加载配置
        self._config = self._load_config()
    
    def _load_config(self) -> dict:
        """加载配置文件"""
        if self.settings_file.exists():
            try:
                with open(self.settings_file, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except Exception as e:
                print(f"⚠️ 加载配置失败: {e}")
                return {}
        return {}
    
    def _save_config(self):
        """保存配置文件"""
        # 备份旧配置
        if self.settings_file.exists():
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            backup_file = self.backup_dir / f"settings_{timestamp}.json"
            shutil.copy2(self.settings_file, backup_file)
        
        # 写入新配置
        with open(self.settings_file, 'w', encoding='utf-8') as f:
            json.dump(self._config, f, ensure_ascii=False, indent=2)
    
    def load_section(self, section: str) -> dict:
        """
        加载配置段
        
        Args:
            section: 配置段名称（gui/agent/backup等）
            
        Returns:
            配置字典
        """
        return self._config.get(section, {})
    
    def save_section(self, section: str, config: dict):
        """
        保存配置段
        
        Args:
            section: 配置段名称
            config: 配置字典
        """
        if section not in self._config:
            self._config[section] = {}
        
        # 更新配置
        self._config[section].update(config)
        
        # 持久化
        self._save_config()
    
    def get_value(self, key: str, default: Any = None) -> Any:
        """
        获取配置值（支持点号路径）
        
        Args:
            key: 配置键（如 'gui.port'）
            default: 默认值
            
        Returns:
            配置值
        """
        keys = key.split('.')
        value = self._config
        
        for k in keys:
            if isinstance(value, dict) and k in value:
                value = value[k]
            else:
                return default
        
        return value
    
    def set_value(self, key: str, value: Any):
        """
        设置配置值
        
        Args:
            key: 配置键（如 'gui.port'）
            value: 配置值
        """
        keys = key.split('.')
        config = self._config
        
        # 导航到倒数第二层
        for k in keys[:-1]:
            if k not in config:
                config[k] = {}
            config = config[k]
        
        # 设置值
        config[keys[-1]] = value
        
        # 持久化
        self._save_config()
    
    def delete_section(self, section: str):
        """删除配置段"""
        if section in self._config:
            del self._config[section]
            self._save_config()
    
    def get_all(self) -> dict:
        """获取完整配置"""
        return self._config.copy()
    
    def reload(self):
        """重新加载配置"""
        self._config = self._load_config()
    
    def validate(self) -> list:
        """
        验证配置
        
        Returns:
            错误列表
        """
        errors = []
        
        # 验证GUI配置
        gui = self._config.get('gui', {})
        if 'port' in gui:
            port = gui['port']
            if not isinstance(port, int) or port < 1 or port > 65535:
                errors.append(f"GUI端口无效: {port}")
        
        # 验证Agent配置
        agent = self._config.get('agent', {})
        if 'target_agent_id' in agent:
            if not agent['target_agent_id']:
                errors.append("目标Agent ID不能为空")
        
        # 验证路径配置
        paths = self._config.get('paths', {})
        for key, path in paths.items():
            if key.endswith('_cmd') and path:
                if not Path(path).exists():
                    errors.append(f"路径不存在: {key}={path}")
        
        return errors
    
    def export(self, file_path: Path):
        """导出配置到文件"""
        with open(file_path, 'w', encoding='utf-8') as f:
            json.dump(self._config, f, ensure_ascii=False, indent=2)
    
    def import_config(self, file_path: Path):
        """从文件导入配置"""
        with open(file_path, 'r', encoding='utf-8') as f:
            imported = json.load(f)
        
        self._config.update(imported)
        self._save_config()


# 全局单例
_config_manager = None

def get_config_manager() -> ConfigManager:
    """获取配置管理器单例"""
    global _config_manager
    if _config_manager is None:
        _config_manager = ConfigManager()
    return _config_manager


def save_config(section: str, config: dict):
    """便捷函数：保存配置段"""
    get_config_manager().save_section(section, config)


def load_config(section: str) -> dict:
    """便捷函数：加载配置段"""
    return get_config_manager().load_section(section)


def get_config_value(key: str, default=None):
    """便捷函数：获取配置值"""
    return get_config_manager().get_value(key, default)


def set_config_value(key: str, value):
    """便捷函数：设置配置值"""
    get_config_manager().set_value(key, value)


if __name__ == "__main__":
    print("=== 配置管理器测试 ===\n")
    
    manager = ConfigManager()
    
    # 测试1: 保存配置
    print("测试1: 保存GUI配置")
    manager.save_section('gui', {
        'host': '127.0.0.1',
        'port': 8899,
        'auto_open_browser': True
    })
    print("✅ 保存成功\n")
    
    # 测试2: 加载配置
    print("测试2: 加载GUI配置")
    gui_config = manager.load_section('gui')
    print(f"   配置: {gui_config}\n")
    
    # 测试3: 获取值
    print("测试3: 获取端口")
    port = manager.get_value('gui.port')
    print(f"   端口: {port}\n")
    
    # 测试4: 设置值
    print("测试4: 修改端口")
    manager.set_value('gui.port', 9000)
    port = manager.get_value('gui.port')
    print(f"   新端口: {port}\n")
    
    # 测试5: 验证
    print("测试5: 验证配置")
    errors = manager.validate()
    if errors:
        print(f"   ❌ 验证失败: {errors}")
    else:
        print("   ✅ 验证通过\n")
    
    print("测试完成！")
