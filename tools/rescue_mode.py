#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CFA Rescue Mode - 启动协议救援模式
===================================

功能：
  1. 本地备份恢复（从.backup/目录）
  2. 远程拉取（从GitHub仓库）
  3. 重新初始化启动协议
  4. 诊断报告导出

用法：
  由safe_mode.py自动调用
  也可独立运行：python rescue_mode.py --restore-local
                python rescue_mode.py --pull-remote
                python rescue_mode.py --reinit
                python rescue_mode.py --export-diagnosis

作者：思雅
创建：2026-05-27
版本：v1.0 (Phase 4)
"""

import os
import sys
import json
import shutil
import subprocess
from pathlib import Path
from datetime import datetime
from typing import List, Dict, Optional

MEMORY_DIR = Path(__file__).parent.parent
CACHE_DIR = MEMORY_DIR / "_cache"
BACKUP_DIR = MEMORY_DIR / ".backup"
DIAGNOSIS_DIR = CACHE_DIR / "diagnosis"

class RescueMode:
    """Rescue Mode管理器"""
    
    def __init__(self, damaged_files: List[Dict]):
        """
        初始化Rescue Mode
        
        Args:
            damaged_files: 损坏文件清单
        """
        self.damaged_files = damaged_files
        self.timestamp = datetime.now().isoformat()
        
    def restore_from_local_backup(self) -> bool:
        """
        从本地备份恢复
        
        Returns:
            bool: 是否恢复成功
        """
        print("\n" + "=" * 70)
        print("💾 本地备份恢复模式")
        print("=" * 70)
        
        if not BACKUP_DIR.exists():
            print(f"❌ 备份目录不存在: {BACKUP_DIR}")
            return False
        
        success_count = 0
        fail_count = 0
        
        for file_info in self.damaged_files:
            filename = file_info['filename']
            backup_file = BACKUP_DIR / filename
            
            if backup_file.exists():
                try:
                    # 恢复到原始位置
                    target_path = Path(file_info.get('path', str(MEMORY_DIR / filename)))
                    
                    # 备份当前损坏文件
                    if target_path.exists():
                        corrupt_backup = target_path.with_suffix(f'.corrupt.{datetime.now().strftime("%Y%m%d_%H%M%S")}')
                        shutil.copy2(target_path, corrupt_backup)
                        print(f"📦 已备份损坏文件: {corrupt_backup.name}")
                    
                    # 恢复备份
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
        print(f"恢复结果: 成功 {success_count}/{len(self.damaged_files)}")
        if fail_count > 0:
            print(f"失败: {fail_count} 个文件需要其他修复方式")
        print("=" * 70)
        
        return fail_count == 0
    
    def pull_from_remote_repo(self, repo_url: str = "https://github.com/nx5888/cfa-memory.git") -> bool:
        """
        从远程仓库拉取
        
        Args:
            repo_url: Git仓库URL
        
        Returns:
            bool: 是否拉取成功
        """
        print("\n" + "=" * 70)
        print("🌐 远程仓库拉取模式")
        print("=" * 70)
        print(f"仓库: {repo_url}")
        print()
        
        # 检查Git是否可用
        try:
            subprocess.run(['git', '--version'], capture_output=True, check=True, encoding='utf-8', errors='replace')
        except (subprocess.CalledProcessError, FileNotFoundError):
            print("❌ Git未安装或不可用")
            return False
        
        # 创建临时目录用于克隆
        import tempfile
        temp_dir = Path(tempfile.mkdtemp(prefix="cfa_rescue_"))
        print(f"临时目录: {temp_dir}")
        
        try:
            # 克隆仓库
            print("正在克隆仓库...")
            result = subprocess.run(
                ['git', 'clone', '--depth', '1', repo_url, str(temp_dir)],
                capture_output=True,
                text=True,
                timeout=60,
                encoding='utf-8',
                errors='replace'
            )
            
            if result.returncode != 0:
                print(f"❌ 克隆失败: {result.stderr}")
                return False
            
            print("✅ 克隆成功")
            
            # 复制文件
            success_count = 0
            fail_count = 0
            
            for file_info in self.damaged_files:
                filename = file_info['filename']
                
                # 在克隆的仓库中查找文件
                source_file = None
                for f in temp_dir.rglob(filename):
                    source_file = f
                    break
                
                if source_file:
                    try:
                        target_path = Path(file_info.get('path', str(MEMORY_DIR / filename)))
                        shutil.copy2(source_file, target_path)
                        print(f"✅ 已拉取: {filename}")
                        success_count += 1
                    except Exception as e:
                        print(f"❌ 复制失败 {filename}: {e}")
                        fail_count += 1
                else:
                    print(f"⚠️  仓库中不存在: {filename}")
                    fail_count += 1
            
            print()
            print("=" * 70)
            print(f"拉取结果: 成功 {success_count}/{len(self.damaged_files)}")
            print("=" * 70)
            
            return fail_count == 0
            
        except subprocess.TimeoutExpired:
            print("❌ 克隆超时（60秒）")
            return False
        except Exception as e:
            print(f"❌ 拉取异常: {e}")
            return False
        finally:
            # 清理临时目录
            shutil.rmtree(temp_dir, ignore_errors=True)
    
    def reinitialize_startup_protocol(self) -> bool:
        """
        重新初始化启动协议
        
        Returns:
            bool: 是否初始化成功
        """
        print("\n" + "=" * 70)
        print("🔄 重新初始化启动协议")
        print("=" * 70)
        print()
        print("⚠️  警告：这将重新生成所有启动协议文件")
        print("    现有的自定义配置将会丢失！")
        print()
        
        if sys.stdin.isatty():
            try:
                confirm = input("是否继续？[y/N]: ").strip().lower()
                if confirm != 'y':
                    print("❌ 用户取消初始化")
                    return False
            except (EOFError, KeyboardInterrupt):
                return False
        else:
            print("非交互模式，取消初始化")
            return False
        
        # TODO: 实现重新初始化逻辑
        # 这里应该从模板文件生成新的启动协议文件
        print("⚠️  重新初始化功能尚未完全实现")
        print("建议：使用本地备份恢复或远程拉取")
        
        return False
    
    def rollback_to_previous_version(self) -> bool:
        """
        回滚到上一版本（Git reset）
        
        Returns:
            bool: 是否回滚成功
        """
        print("\n" + "=" * 70)
        print("⏪ Git回滚模式")
        print("=" * 70)
        
        # 检查Git是否可用
        try:
            subprocess.run(['git', '--version'], capture_output=True, check=True, encoding='utf-8', errors='replace')
        except (subprocess.CalledProcessError, FileNotFoundError):
            print("❌ Git未安装或不可用")
            return False
        
        # 检查是否在Git仓库中
        try:
            result = subprocess.run(
                ['git', 'rev-parse', '--is-inside-work-tree'],
                capture_output=True,
                text=True,
                cwd=MEMORY_DIR,
                encoding='utf-8',
                errors='replace'
            )
            
            if result.returncode != 0:
                print("❌ 当前目录不是Git仓库")
                return False
        except:
            return False
        
        print()
        print("⚠️  警告：这将回滚到上一个提交")
        print("    未提交的更改将会丢失！")
        print()
        
        if sys.stdin.isatty():
            try:
                confirm = input("是否继续？[y/N]: ").strip().lower()
                if confirm != 'y':
                    print("❌ 用户取消回滚")
                    return False
            except (EOFError, KeyboardInterrupt):
                return False
        else:
            print("非交互模式，取消回滚")
            return False
        
        try:
            # 显示当前提交
            result = subprocess.run(
                ['git', 'log', '--oneline', '-3'],
                capture_output=True,
                text=True,
                cwd=MEMORY_DIR,
                encoding='utf-8',
                errors='replace'
            )
            print("最近3个提交：")
            print(result.stdout)
            
            # 硬回滚到上一个提交
            print("\n正在回滚...")
            result = subprocess.run(
                ['git', 'reset', '--hard', 'HEAD~1'],
                capture_output=True,
                text=True,
                cwd=MEMORY_DIR,
                encoding='utf-8',
                errors='replace'
            )
            
            if result.returncode == 0:
                print("✅ 回滚成功")
                return True
            else:
                print(f"❌ 回滚失败: {result.stderr}")
                return False
                
        except Exception as e:
            print(f"❌ 回滚异常: {e}")
            return False
    
    def export_diagnosis_report(self) -> Optional[Path]:
        """
        导出诊断报告
        
        Returns:
            Path: 诊断报告文件路径，失败返回None
        """
        print("\n" + "=" * 70)
        print("📊 诊断报告导出")
        print("=" * 70)
        
        # 创建诊断目录
        DIAGNOSIS_DIR.mkdir(parents=True, exist_ok=True)
        
        # 生成报告文件名
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        report_file = DIAGNOSIS_DIR / f"startup_diagnosis_{timestamp}.json"
        
        # 收集诊断信息
        diagnosis = {
            "timestamp": self.timestamp,
            "damaged_files": self.damaged_files,
            "system_info": {
                "python_version": sys.version,
                "platform": sys.platform,
                "memory_dir": str(MEMORY_DIR),
                "cache_dir": str(CACHE_DIR),
                "backup_dir": str(BACKUP_DIR),
            },
            "file_status": [],
            "recommendations": []
        }
        
        # 检查每个损坏文件的状态
        for file_info in self.damaged_files:
            filename = file_info['filename']
            filepath = Path(file_info.get('path', str(MEMORY_DIR / filename)))
            
            file_status = {
                "filename": filename,
                "exists": filepath.exists(),
                "readable": False,
                "size": None,
                "error": file_info.get('error', '未知')
            }
            
            if filepath.exists():
                try:
                    file_status['size'] = filepath.stat().st_size
                    with open(filepath, 'r', encoding='utf-8') as f:
                        f.read(100)
                    file_status['readable'] = True
                except Exception as e:
                    file_status['error'] = str(e)
            
            diagnosis['file_status'].append(file_status)
        
        # 生成建议
        if BACKUP_DIR.exists():
            diagnosis['recommendations'].append("✅ 本地备份可用，建议使用本地备份恢复")
        else:
            diagnosis['recommendations'].append("❌ 本地备份不可用，建议使用远程拉取")
        
        diagnosis['recommendations'].append("💡 如果所有修复方式都失败，请联系技术支持")
        
        # 保存报告
        try:
            with open(report_file, 'w', encoding='utf-8') as f:
                json.dump(diagnosis, f, ensure_ascii=False, indent=2)
            
            print(f"✅ 诊断报告已导出: {report_file}")
            print()
            print("【诊断摘要】")
            print(f"损坏文件: {len(self.damaged_files)} 个")
            print(f"建议操作:")
            for rec in diagnosis['recommendations']:
                print(f"  {rec}")
            
            return report_file
            
        except Exception as e:
            print(f"❌ 导出失败: {e}")
            return None


def enter_rescue_mode(damaged_files: List[Dict]) -> bool:
    """
    Rescue Mode入口函数（供safe_mode.py调用）
    
    Args:
        damaged_files: 损坏文件清单
    
    Returns:
        bool: 是否修复成功
    """
    rescue = RescueMode(damaged_files)
    
    print("\n" + "=" * 70)
    print("🚨 CFA启动协议严重失败")
    print("=" * 70)
    print(f"检测时间: {rescue.timestamp}")
    print(f"关键失败: {len(damaged_files)} 个文件")
    print()
    
    print("【救援选项】")
    print("-" * 70)
    print("1. 从本地备份恢复（.backup/）")
    print("2. 从远程仓库拉取（GitHub）")
    print("3. 重新初始化启动协议")
    print("4. 回滚到上一版本（Git）")
    print("5. 导出诊断报告（用于技术支持）")
    print("6. 退出系统")
    print()
    
    # 等待用户选择
    if sys.stdin.isatty():
        try:
            choice = input("请选择 [1/2/3/4/5/6]: ").strip()
        except (EOFError, KeyboardInterrupt):
            choice = "6"
    else:
        print("非交互模式，默认导出诊断报告")
        choice = "5"
    
    # 执行对应操作
    if choice == "1":
        return rescue.restore_from_local_backup()
    elif choice == "2":
        return rescue.pull_from_remote_repo()
    elif choice == "3":
        return rescue.reinitialize_startup_protocol()
    elif choice == "4":
        return rescue.rollback_to_previous_version()
    elif choice == "5":
        report = rescue.export_diagnosis_report()
        if report:
            print(f"\n✅ 诊断报告已保存: {report}")
            print("请将此报告发送给技术支持")
        return False
    else:
        print("\n❌ 用户选择退出系统")
        return False


if __name__ == "__main__":
    # 独立运行测试
    import argparse
    
    parser = argparse.ArgumentParser(description="CFA Rescue Mode")
    parser.add_argument("--test", action="store_true", help="运行测试")
    parser.add_argument("--restore-local", action="store_true", help="本地备份恢复")
    parser.add_argument("--pull-remote", action="store_true", help="远程拉取")
    parser.add_argument("--reinit", action="store_true", help="重新初始化")
    parser.add_argument("--rollback", action="store_true", help="Git回滚")
    parser.add_argument("--export-diagnosis", action="store_true", help="导出诊断报告")
    
    args = parser.parse_args()
    
    # 测试数据
    test_damaged = [
        {"filename": "AGENTS_L0.md", "error": "文件缺失", "path": str(MEMORY_DIR / "AGENTS_L0.md")},
        {"filename": "PHYSICAL_GATE.md", "error": "读取失败", "path": str(MEMORY_DIR / "PHYSICAL_GATE.md")},
    ]
    
    rescue = RescueMode(test_damaged)
    
    if args.test:
        print("运行Rescue Mode测试...")
        # 测试诊断报告导出
        report = rescue.export_diagnosis_report()
        print(f"\n测试完成！报告: {report}")
    elif args.restore_local:
        rescue.restore_from_local_backup()
    elif args.pull_remote:
        rescue.pull_from_remote_repo()
    elif args.reinit:
        rescue.reinitialize_startup_protocol()
    elif args.rollback:
        rescue.rollback_to_previous_version()
    elif args.export_diagnosis:
        rescue.export_diagnosis_report()
    else:
        parser.print_help()
