#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CFA Safe Mode - 启动协议安全模式
=================================

功能：
  1. 校验失败时不直接退出，而是进入Safe Mode
  2. 显示损坏文件清单
  3. 提供修复选项（自动/手动/回滚/继续）
  4. 根据用户选择执行对应操作

用法：
  由verify_startup_files.py自动调用
  也可独立运行：python safe_mode.py --damaged file1.json file2.json

作者：思雅
创建：2026-05-27
版本：v1.0 (Phase 2)
"""

import os
import sys
import json
import shutil
from pathlib import Path
from datetime import datetime
from typing import List, Dict, Optional

MEMORY_DIR = Path(__file__).parent.parent
CACHE_DIR = MEMORY_DIR / "_cache"
BACKUP_DIR = MEMORY_DIR / ".backup"

class SafeMode:
    """Safe Mode管理器"""
    
    def __init__(self, damaged_files: List[Dict]):
        """
        初始化Safe Mode
        
        Args:
            damaged_files: 损坏文件清单，格式：
                [
                    {"filename": "AGENTS_L0.md", "error": "哈希不匹配", "path": "..."},
                    ...
                ]
        """
        self.damaged_files = damaged_files
        self.timestamp = datetime.now().isoformat()
        
    def enter_safe_mode(self) -> bool:
        """
        进入Safe Mode
        
        Returns:
            bool: 是否成功修复并继续启动
        """
        print("\n" + "=" * 70)
        print("⚠️  CFA 启动协议检测到文件损坏")
        print("=" * 70)
        print(f"检测时间: {self.timestamp}")
        print(f"损坏文件: {len(self.damaged_files)} 个")
        print()
        
        # 显示损坏文件清单
        print("【损坏文件清单】")
        print("-" * 70)
        for i, file_info in enumerate(self.damaged_files, 1):
            print(f"{i}. {file_info['filename']}")
            print(f"   错误: {file_info.get('error', '未知')}")
            if file_info.get('path'):
                print(f"   路径: {file_info['path']}")
            print()
        
        # 提供修复选项
        print("【修复选项】")
        print("-" * 70)
        print("1. 自动修复（从.backup/恢复）")
        print("2. 手动修复（用户介入）")
        print("3. 回滚到上一版本")
        print("4. 继续启动（不推荐，可能不稳定）")
        print("5. 退出系统")
        print()
        
        # 等待用户选择（非交互模式下自动选择5）
        if sys.stdin.isatty():
            try:
                choice = input("请选择 [1/2/3/4/5]: ").strip()
            except (EOFError, KeyboardInterrupt):
                choice = "5"
        else:
            # 非交互模式（如CI/CD），默认退出
            print("非交互模式，默认退出")
            choice = "5"
        
        # 执行对应操作
        if choice == "1":
            return self.auto_repair()
        elif choice == "2":
            return self.manual_repair()
        elif choice == "3":
            return self.rollback()
        elif choice == "4":
            return self.continue_with_warnings()
        else:
            print("\n❌ 用户选择退出系统")
            return False
    
    def auto_repair(self) -> bool:
        """
        自动修复：从.backup/目录恢复
        
        Returns:
            bool: 是否修复成功
        """
        print("\n" + "=" * 70)
        print("🔧 自动修复模式")
        print("=" * 70)
        
        if not BACKUP_DIR.exists():
            print(f"❌ 备份目录不存在: {BACKUP_DIR}")
            print("无法自动修复，请选择其他选项")
            return False
        
        success_count = 0
        fail_count = 0
        
        for file_info in self.damaged_files:
            filename = file_info['filename']
            backup_file = BACKUP_DIR / filename
            
            if backup_file.exists():
                try:
                    # 恢复到原始位置
                    target_path = Path(file_info['path']) if file_info.get('path') else MEMORY_DIR / filename
                    shutil.copy2(backup_file, target_path)
                    print(f"✅ 已恢复: {filename}")
                    success_count += 1
                except Exception as e:
                    print(f"❌ 恢复失败 {filename}: {e}")
                    fail_count += 1
            else:
                print(f"⚠️  备份不存在: {filename}")
                fail_count += 1
        
        print()
        print("=" * 70)
        print(f"修复结果: 成功 {success_count}/{len(self.damaged_files)}")
        if fail_count > 0:
            print(f"失败: {fail_count} 个文件需要手动修复")
        print("=" * 70)
        
        return fail_count == 0
    
    def manual_repair(self) -> bool:
        """
        手动修复：提示用户介入
        
        Returns:
            bool: 用户确认修复完成
        """
        print("\n" + "=" * 70)
        print("📝 手动修复模式")
        print("=" * 70)
        print()
        print("请手动修复以下文件：")
        for file_info in self.damaged_files:
            print(f"  - {file_info['filename']} ({file_info.get('error', '未知错误')})")
        
        print()
        print("修复完成后，请输入 'done' 继续启动")
        print("输入 'abort' 退出系统")
        print()
        
        if sys.stdin.isatty():
            try:
                response = input("请输入: ").strip().lower()
                if response == "done":
                    print("\n✅ 用户确认修复完成")
                    return True
                else:
                    print("\n❌ 用户放弃修复")
                    return False
            except (EOFError, KeyboardInterrupt):
                return False
        else:
            print("非交互模式，无法手动修复")
            return False
    
    def rollback(self) -> bool:
        """
        回滚到上一版本
        
        Returns:
            bool: 是否回滚成功
        """
        print("\n" + "=" * 70)
        print("⏪ 回滚模式")
        print("=" * 70)
        
        # 调用Rescue Mode的回滚功能
        try:
            from rescue_mode import RescueMode
            rescue = RescueMode(self.damaged_files)
            return rescue.rollback_to_previous_version()
        except ImportError:
            print("⚠️  Rescue Mode模块未实现")
            print("建议使用手动修复或自动修复")
            return False
    
    def continue_with_warnings(self) -> bool:
        """
        继续启动（带警告）
        
        Returns:
            bool: 总是返回True（用户选择继续）
        """
        print("\n" + "=" * 70)
        print("⚠️  警告模式")
        print("=" * 70)
        print()
        print("您选择继续启动，但系统可能不稳定！")
        print()
        print("损坏文件：")
        for file_info in self.damaged_files:
            print(f"  - {file_info['filename']}")
        
        print()
        print("建议：")
        print("  1. 尽快修复损坏文件")
        print("  2. 避免执行关键操作")
        print("  3. 备份重要数据")
        print()
        
        return True
    
    def log_safe_mode_event(self, action: str, success: bool):
        """
        记录Safe Mode事件
        
        Args:
            action: 用户选择的操作（auto_repair/manual_repair/rollback/continue/exit）
            success: 是否成功
        """
        log_file = CACHE_DIR / "safe_mode_log.json"
        
        # 加载现有日志
        if log_file.exists():
            with open(log_file, 'r', encoding='utf-8') as f:
                logs = json.load(f)
        else:
            logs = []
        
        # 添加新事件
        logs.append({
            "timestamp": self.timestamp,
            "action": action,
            "success": success,
            "damaged_files": [f['filename'] for f in self.damaged_files],
            "details": {f['filename']: f.get('error', '未知') for f in self.damaged_files}
        })
        
        # 保存日志（保留最近100条）
        logs = logs[-100:]
        os.makedirs(CACHE_DIR, exist_ok=True)
        with open(log_file, 'w', encoding='utf-8') as f:
            json.dump(logs, f, ensure_ascii=False, indent=2)


def enter_safe_mode(damaged_files: List[Dict]) -> bool:
    """
    Safe Mode入口函数（供verify_startup_files.py调用）
    
    Args:
        damaged_files: 损坏文件清单
    
    Returns:
        bool: 是否可以继续启动
    """
    safe_mode = SafeMode(damaged_files)
    
    try:
        can_continue = safe_mode.enter_safe_mode()
        
        # 记录事件
        if can_continue:
            safe_mode.log_safe_mode_event("repair", True)
        else:
            safe_mode.log_safe_mode_event("exit", False)
        
        return can_continue
    except Exception as e:
        print(f"\n❌ Safe Mode异常: {e}")
        safe_mode.log_safe_mode_event("error", False)
        return False


if __name__ == "__main__":
    # 独立运行测试
    import argparse
    
    parser = argparse.ArgumentParser(description="CFA Safe Mode")
    parser.add_argument("--damaged", nargs="+", help="损坏文件列表")
    parser.add_argument("--test", action="store_true", help="运行测试")
    
    args = parser.parse_args()
    
    if args.test:
        # 测试模式
        test_damaged = [
            {"filename": "AGENTS_L0.md", "error": "哈希不匹配", "path": str(MEMORY_DIR / "AGENTS_L0.md")},
            {"filename": "PHYSICAL_GATE.md", "error": "编码异常", "path": str(MEMORY_DIR / "PHYSICAL_GATE.md")},
        ]
        result = enter_safe_mode(test_damaged)
        print(f"\n测试结果: {'可以继续启动' if result else '需要退出'}")
    elif args.damaged:
        # 从命令行参数
        damaged = [{"filename": f, "error": "未知"} for f in args.damaged]
        result = enter_safe_mode(damaged)
        sys.exit(0 if result else 1)
    else:
        parser.print_help()
