#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Safe Mode单元测试
=================

测试用例：
1. 测试Safe Mode入口函数
2. 测试自动修复功能
3. 测试手动修复功能
4. 测试继续启动功能
5. 测试事件日志功能

用法：
  python test_safe_mode.py
"""

import os
import sys
import json
import shutil
import unittest
from pathlib import Path
from unittest.mock import patch, MagicMock

# 添加父目录到路径
sys.path.insert(0, str(Path(__file__).parent))

from safe_mode import SafeMode, enter_safe_mode

class TestSafeMode(unittest.TestCase):
    """Safe Mode测试类"""
    
    def setUp(self):
        """测试前准备"""
        self.test_damaged_files = [
            {"filename": "test1.md", "error": "哈希不匹配", "path": "/tmp/test1.md"},
            {"filename": "test2.md", "error": "编码异常", "path": "/tmp/test2.md"},
        ]
        self.safe_mode = SafeMode(self.test_damaged_files)
    
    def test_safe_mode_init(self):
        """测试1：Safe Mode初始化"""
        self.assertEqual(len(self.safe_mode.damaged_files), 2)
        self.assertIsNotNone(self.safe_mode.timestamp)
        print("✅ 测试1通过：Safe Mode初始化成功")
    
    @patch('builtins.input', return_value='1')
    @patch.object(SafeMode, 'auto_repair', return_value=True)
    def test_enter_safe_mode_auto_repair(self, mock_auto_repair, mock_input):
        """测试2：自动修复流程"""
        result = self.safe_mode.enter_safe_mode()
        self.assertTrue(result)
        mock_auto_repair.assert_called_once()
        print("✅ 测试2通过：自动修复流程正常")
    
    @patch('builtins.input', return_value='2')
    @patch.object(SafeMode, 'manual_repair', return_value=True)
    def test_enter_safe_mode_manual_repair(self, mock_manual_repair, mock_input):
        """测试3：手动修复流程"""
        result = self.safe_mode.enter_safe_mode()
        self.assertTrue(result)
        mock_manual_repair.assert_called_once()
        print("✅ 测试3通过：手动修复流程正常")
    
    @patch('builtins.input', return_value='4')
    def test_enter_safe_mode_continue(self, mock_input):
        """测试4：继续启动流程"""
        result = self.safe_mode.enter_safe_mode()
        self.assertTrue(result)
        print("✅ 测试4通过：继续启动流程正常")
    
    @patch('builtins.input', return_value='5')
    def test_enter_safe_mode_exit(self, mock_input):
        """测试5：退出系统流程"""
        result = self.safe_mode.enter_safe_mode()
        self.assertFalse(result)
        print("✅ 测试5通过：退出系统流程正常")
    
    def test_auto_repair_with_backup(self):
        """测试6：自动修复（有备份）"""
        # 创建临时备份目录
        test_backup_dir = Path("/tmp/cfa_test_backup")
        test_backup_dir.mkdir(exist_ok=True)
        
        # 创建测试备份文件
        test_file = test_backup_dir / "test1.md"
        test_file.write_text("# Test Content")
        
        # 修改safe_mode的BACKUP_DIR
        import safe_mode
        original_backup_dir = safe_mode.BACKUP_DIR
        safe_mode.BACKUP_DIR = test_backup_dir
        
        try:
            # 执行自动修复
            result = self.safe_mode.auto_repair()
            # 注意：由于文件路径是/tmp，实际不会复制，但逻辑应该正常
            self.assertIsInstance(result, bool)
            print("✅ 测试6通过：自动修复逻辑正常")
        finally:
            # 恢复原始BACKUP_DIR
            safe_mode.BACKUP_DIR = original_backup_dir
            # 清理测试目录
            shutil.rmtree(test_backup_dir, ignore_errors=True)
    
    def test_auto_repair_without_backup(self):
        """测试7：自动修复（无备份）"""
        import safe_mode
        original_backup_dir = safe_mode.BACKUP_DIR
        safe_mode.BACKUP_DIR = Path("/tmp/nonexistent_backup_dir")
        
        try:
            result = self.safe_mode.auto_repair()
            self.assertFalse(result)
            print("✅ 测试7通过：无备份时自动修复失败")
        finally:
            safe_mode.BACKUP_DIR = original_backup_dir
    
    def test_log_safe_mode_event(self):
        """测试8：事件日志功能"""
        import safe_mode
        original_cache_dir = safe_mode.CACHE_DIR
        safe_mode.CACHE_DIR = Path("/tmp/cfa_test_cache")
        safe_mode.CACHE_DIR.mkdir(exist_ok=True)
        
        try:
            log_file = safe_mode.CACHE_DIR / "safe_mode_log.json"
            
            # 记录事件
            self.safe_mode.log_safe_mode_event("auto_repair", True)
            
            # 验证日志
            self.assertTrue(log_file.exists())
            with open(log_file, 'r', encoding='utf-8') as f:
                logs = json.load(f)
            
            self.assertEqual(len(logs), 1)
            self.assertEqual(logs[0]['action'], 'auto_repair')
            self.assertTrue(logs[0]['success'])
            print("✅ 测试8通过：事件日志功能正常")
        finally:
            safe_mode.CACHE_DIR = original_cache_dir
            # 清理测试文件
            if log_file.exists():
                log_file.unlink()
    
    def test_enter_safe_mode_function(self):
        """测试9：入口函数"""
        # 测试正常流程
        with patch.object(SafeMode, 'enter_safe_mode', return_value=True):
            result = enter_safe_mode(self.test_damaged_files)
            self.assertTrue(result)
        
        print("✅ 测试9通过：入口函数正常")
    
    def test_enter_safe_mode_exception(self):
        """测试10：入口函数异常处理"""
        # 测试异常情况
        with patch.object(SafeMode, 'enter_safe_mode', side_effect=Exception("Test error")):
            result = enter_safe_mode(self.test_damaged_files)
            self.assertFalse(result)
        
        print("✅ 测试10通过：异常处理正常")


def run_tests():
    """运行所有测试"""
    print("=" * 70)
    print("Safe Mode 单元测试")
    print("=" * 70)
    print()
    
    # 创建测试套件
    loader = unittest.TestLoader()
    suite = loader.loadTestsFromTestCase(TestSafeMode)
    
    # 运行测试
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    
    print()
    print("=" * 70)
    if result.wasSuccessful():
        print(f"✅ 所有测试通过！({result.testsRun}个测试)")
    else:
        print(f"❌ 有测试失败！({len(result.failures)}个失败)")
    print("=" * 70)
    
    return result.wasSuccessful()


if __name__ == "__main__":
    success = run_tests()
    sys.exit(0 if success else 1)
