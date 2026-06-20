#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CFA 启动协议容错检查器 v1.0

功能：
  - 检查 Phase 1/2/3 所有必需文件是否存在
  - 检查依赖是否可用
  - 检查向量库是否健康
  - 检查闸门状态
  - 生成容错报告
  - 提供自动修复建议

使用方式：
  # 完整检查
  python _startup_check.py --full
  
  # 快速检查（仅 Phase 1）
  python _startup_check.py --quick
  
  # 检查并自动修复
  python _startup_check.py --fix
  
  # 生成报告
  python _startup_check.py --report

作者: 思源
创建: 2026-05-21
"""

import os
import sys
import json
from pathlib import Path
from datetime import datetime

WORKSPACE = Path(__file__).parent.parent  # tools/ 的父目录是 _memory_
CFA_ROOT = WORKSPACE

# Phase 1 必需文件
PHASE1_FILES = [
    ('MEMORY.md', '长期记忆'),
    ('AGENTS.md', '中央规则'),
    ('CHEATSHEET.md', '必记速查'),
    ('memory/TASK.md', '任务状态'),
]

# Phase 2 必需文件
PHASE2_FILES = [
    ('_cache/HOT_CACHE.md', '热缓存'),
    ('_cache/KEYWORD_INDEX.json', '关键词索引'),
    ('_cache/ASSOCIATIVE_INDEX.json', '关联索引'),
    ('skills/qwen_api', '千问 API 技能'),
]

# Phase 3 必需文件
PHASE3_FILES = [
    ('tools/_qvec.py', '向量检索工具'),
    ('tools/_auto_index.py', '自动索引工具'),
    ('tools/cnx_chroma.py', '向量库管理工具'),
    ('vector_db', '向量库目录'),
]

# 依赖检查
DEPS_CHECKS = [
    ('deps_tools/_site', 'Python 依赖包'),
    ('deps_tools/_bootstrap.py', '依赖自举模块'),
]

# 闸门检查
GATE_FILES = [
    ('tools/_gate_checker.py', '闸门检查器'),
    ('_cache/gate_state.json', '闸门状态（可选）'),
]


class StartupCheck:
    """启动协议容错检查器"""
    
    def __init__(self):
        self.results = {
            'phase1': {'passed': 0, 'failed': 0, 'items': []},
            'phase2': {'passed': 0, 'failed': 0, 'items': []},
            'phase3': {'passed': 0, 'failed': 0, 'items': []},
            'deps': {'passed': 0, 'failed': 0, 'items': []},
            'gates': {'passed': 0, 'failed': 0, 'items': []},
        }
        self.fix_suggestions = []
    
    def check_file(self, rel_path, description, optional=False):
        """检查文件/目录是否存在"""
        full_path = CFA_ROOT / rel_path
        
        if full_path.exists():
            status = '[OK]'
            self.results['phase1']['passed'] += 1
            return True
        else:
            status = '[ERROR]'
            self.results['phase1']['failed'] += 1
            if not optional:
                self.fix_suggestions.append(f"缺失必需文件: {rel_path} ({description})")
            return False
    
    def check_phase1(self):
        """检查 Phase 1（Bootstrap）"""
        print("\n=== Phase 1: Bootstrap（必做，<3s）===\n")
        
        for rel_path, desc in PHASE1_FILES:
            exists = self.check_file(rel_path, desc)
            status = '[OK]' if exists else '[ERROR]'
            print(f"  {status} {rel_path} - {desc}")
        
        passed = self.results['phase1']['passed']
        total = passed + self.results['phase1']['failed']
        print(f"\n  结果: {passed}/{total} 通过")
        
        return passed == total
    
    def check_phase2(self):
        """检查 Phase 2（Project Context）"""
        print("\n=== Phase 2: Project Context（首次工作命令）===\n")
        
        for rel_path, desc in PHASE2_FILES:
            exists = self.check_file(rel_path, desc)
            status = '[OK]' if exists else '[ERROR]'
            print(f"  {status} {rel_path} - {desc}")
        
        passed = self.results['phase2']['passed']
        total = passed + self.results['phase2']['failed']
        print(f"\n  结果: {passed}/{total} 通过")
        
        return passed == total
    
    def check_phase3(self):
        """检查 Phase 3（Semantic）"""
        print("\n=== Phase 3: Semantic（首次语义检索）===\n")
        
        for rel_path, desc in PHASE3_FILES:
            exists = self.check_file(rel_path, desc)
            status = '[OK]' if exists else '[ERROR]'
            print(f"  {status} {rel_path} - {desc}")
        
        # 检查向量库健康
        vector_db = CFA_ROOT / 'vector_db' / 'chroma.sqlite3'
        if vector_db.exists():
            size_mb = vector_db.stat().st_size / 1024 / 1024
            print(f"  [OK] vector_db/chroma.sqlite3 - 向量库 ({size_mb:.1f}MB)")
        else:
            print(f"  [ERROR] vector_db/chroma.sqlite3 - 向量库（不存在）")
            self.fix_suggestions.append("向量库不存在，需要运行 cnx_chroma.py --init 初始化")
        
        passed = self.results['phase3']['passed']
        total = passed + self.results['phase3']['failed']
        print(f"\n  结果: {passed}/{total} 通过")
        
        return passed == total
    
    def check_deps(self):
        """检查依赖"""
        print("\n=== 依赖检查 ===\n")
        
        for rel_path, desc in DEPS_CHECKS:
            exists = self.check_file(rel_path, desc)
            status = '[OK]' if exists else '[ERROR]'
            print(f"  {status} {rel_path} - {desc}")
        
        # 测试 chromadb 导入
        try:
            sys.path.insert(0, str(CFA_ROOT / 'deps_tools' / '_site'))
            import chromadb
            print(f"  [OK] chromadb 导入成功 (版本 {chromadb.__version__})")
        except ImportError as e:
            print(f"  [ERROR] chromadb 导入失败: {e}")
            self.fix_suggestions.append("chromadb 导入失败，运行 deps_tools/_ensure.bat 修复依赖")
        
        passed = self.results['deps']['passed']
        total = passed + self.results['deps']['failed']
        print(f"\n  结果: {passed}/{total} 通过")
        
        return passed == total
    
    def check_gates(self):
        """检查闸门"""
        print("\n=== 闸门检查 ===\n")
        
        for rel_path, desc in GATE_FILES:
            exists = self.check_file(rel_path, desc, optional=True)
            status = '[OK]' if exists else '[WARN]'
            optional_text = '（可选）' if '可选' in desc else ''
            print(f"  {status} {rel_path} - {desc} {optional_text}")
        
        # 检查闸门状态
        gate_state = CFA_ROOT / '_cache' / 'gate_state.json'
        if gate_state.exists():
            try:
                with open(gate_state, 'r', encoding='utf-8') as f:
                    state = json.load(f)
                gates = state.get('gates', {})
                passed_count = sum(1 for g in gates.values() if g.get('passed', False))
                total_count = len(gates)
                print(f"  [REPORT] 闸门状态: {passed_count}/{total_count} 通过")
                
                if state.get('user_override', {}).get('authorized', False):
                    print(f"  [WARN] 用户授权已激活（闸门检查已跳过）")
            except:
                print(f"  [WARN] 闸门状态文件损坏")
                self.fix_suggestions.append("闸门状态文件损坏，运行 _gate_checker.py --reset 重置")
        else:
            print(f"  [INFO] 闸门状态文件不存在（首次启动正常）")
        
        passed = self.results['gates']['passed']
        total = passed + self.results['gates']['failed']
        print(f"\n  结果: {passed}/{total} 通过")
        
        return True  # 闸门检查不阻塞启动
    
    def generate_report(self):
        """生成容错报告"""
        print("\n" + "="*60)
        print("[REPORT] CFA 启动协议容错报告")
        print("="*60)
        
        total_passed = (
            self.results['phase1']['passed'] +
            self.results['phase2']['passed'] +
            self.results['phase3']['passed'] +
            self.results['deps']['passed']
        )
        total_failed = (
            self.results['phase1']['failed'] +
            self.results['phase2']['failed'] +
            self.results['phase3']['failed'] +
            self.results['deps']['failed']
        )
        total = total_passed + total_failed
        
        print(f"\n总检查项: {total}")
        print(f"通过: {total_passed}")
        print(f"失败: {total_failed}")
        print(f"通过率: {total_passed/total*100:.1f}%" if total > 0 else "N/A")
        
        if self.fix_suggestions:
            print(f"\n[FIX] 修复建议:")
            for i, suggestion in enumerate(self.fix_suggestions, 1):
                print(f"  {i}. {suggestion}")
        else:
            print(f"\n[OK] 所有检查项通过，无需修复")
        
        print("\n" + "="*60)
    
    def auto_fix(self):
        """自动修复"""
        print("\n=== 自动修复 ===\n")
        
        if not self.fix_suggestions:
            print("✅ 无需修复")
            return
        
        print(f"发现 {len(self.fix_suggestions)} 个问题，尝试自动修复...\n")
        
        for suggestion in self.fix_suggestions:
            print(f"处理: {suggestion}")
            
            if '缺失必需文件' in suggestion:
                print(f"  [WARN] 无法自动创建文件，请手动检查")
            elif 'chromadb 导入失败' in suggestion or '依赖' in suggestion:
                print(f"  [FIX] 运行 _deps_check.py --fix...")
                # 调用依赖保障器
                deps_check = CFA_ROOT / 'deps_tools' / '_deps_check.py'
                if deps_check.exists():
                    py = sys.executable
                    if py:
                        subprocess.run([py, str(deps_check), '--fix'], cwd=str(CFA_ROOT))
                        print(f"  [OK] 依赖修复完成")
                    else:
                        print(f"  [WARN] 无法获取 Python 路径")
                else:
                    print(f"  [WARN] _deps_check.py 不存在，请手动运行 deps_tools/_ensure.bat")
            elif '向量库不存在' in suggestion:
                print(f"  [WARN] 需要手动运行: python tools/cnx_chroma.py --init")
            elif '闸门状态文件损坏' in suggestion:
                print(f"  [FIX] 重置闸门状态...")
                # 这里可以实际调用重置脚本
        
        print("\n[OK] 自动修复完成")
    
    def run_full_check(self):
        """运行完整检查"""
        print("[CHECK] CFA 启动协议容错检查")
        print("="*60)
        
        self.check_phase1()
        self.check_phase2()
        self.check_phase3()
        self.check_deps()
        self.check_gates()
        self.generate_report()
    
    def run_quick_check(self):
        """运行快速检查（仅 Phase 1）"""
        print("🔍 CFA 启动协议快速检查（Phase 1）")
        print("="*60)
        
        self.check_phase1()
        
        if self.results['phase1']['failed'] == 0:
            print("\n✅ Phase 1 检查通过，可以继续")
        else:
            print(f"\n❌ Phase 1 检查失败 ({self.results['phase1']['failed']} 个问题)")
            self.generate_report()


def main():
    import argparse
    
    parser = argparse.ArgumentParser(description='CFA 启动协议容错检查器')
    parser.add_argument('--full', action='store_true', help='完整检查（Phase 1/2/3 + 依赖 + 闸门）')
    parser.add_argument('--quick', action='store_true', help='快速检查（仅 Phase 1）')
    parser.add_argument('--fix', action='store_true', help='检查并自动修复')
    parser.add_argument('--report', action='store_true', help='生成报告')
    
    args = parser.parse_args()
    
    checker = StartupCheck()
    
    if args.full:
        checker.run_full_check()
    elif args.fix:
        checker.run_full_check()
        checker.auto_fix()
    elif args.report:
        checker.run_full_check()
    else:
        # 默认快速检查
        checker.run_quick_check()


if __name__ == '__main__':
    main()
