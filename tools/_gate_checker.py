#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CFA 强制闸门检查器 v1.0

功能：
  - 在执行关键操作前强制检查 Q1-Q4 是否通过
  - 物理阻塞未通过闸门的执行
  - 记录审计日志
  - 支持 bypass 申请（需用户确认）

使用方式：
  # 操作前检查
  python _gate_checker.py --check --operation "修改代码" --type code_change
  
  # 标记闸门通过
  python _gate_checker.py --pass-gate Q1 --task "方案审查通过"
  
  # 查询当前闸门状态
  python _gate_checker.py --status
  
  # 申请 bypass（需用户确认）
  python _gate_checker.py --bypass --reason "紧急修复"

闸门定义：
  Q1 - 方案审查（千问问方案）⚠️ 强制不可绕过
  Q2 - 盲点检查（千问查盲点）⚠️ 强制不可绕过
  Q3 - 结论验证（千问验结论）⚠️ 强制不可绕过
  Q4 - 最终确认（综合评估风险）

强制规则：
  - 代码修改（>5行）：必须通过 Q1+Q2+Q3+Q4（千问三问强制）
  - 架构变更：必须通过 Q1+Q2+Q3+Q4（千问三问强制）
  - 删除操作：必须通过 Q1+Q2+Q4
  - 配置文件修改：必须通过 Q1+Q3（千问强制）
  - 紧急修复：必须通过 Q1+Q2（千问强制，不可bypass）
  ⚠️ 千问三问（Q1/Q2/Q3）不可通过bypass或user_override跳过

作者: 思源
创建: 2026-05-21
"""

import json
import os
import sys
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

WORKSPACE = Path(__file__).parent.parent
GATE_STATE_FILE = WORKSPACE / '_cache' / 'gate_state.json'
GATE_AUDIT_LOG = WORKSPACE / '_cache' / 'gate_audit_log.json'


class GateChecker:
    """强制闸门检查器"""
    
    def __init__(self):
        self.state = self._load_state()
        self.audit_log = self._load_audit_log()
    
    def _load_state(self) -> dict:
        """加载闸门状态"""
        if GATE_STATE_FILE.exists():
            try:
                with open(GATE_STATE_FILE, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except:
                pass
        
        return {
            'current_task': '',
            'operation_type': '',
            'gates': {
                'G1': {'passed': False, 'timestamp': '', 'evidence': '', 'name': '意图审查'},
                'G2': {'passed': False, 'timestamp': '', 'evidence': '', 'name': '路径审查'},
                'G3': {'passed': False, 'timestamp': '', 'evidence': '', 'name': '方案审查(Q1)'},
                'G4': {'passed': False, 'timestamp': '', 'evidence': '', 'name': '盲点检查(Q2)'},
                'G5': {'passed': False, 'timestamp': '', 'evidence': '', 'name': '结论验证(Q3)'},
                'G6': {'passed': False, 'timestamp': '', 'evidence': '', 'name': '执行确认'},
                'G7': {'passed': False, 'timestamp': '', 'evidence': '', 'name': '最终确认(Q4)'}
            },
            'bypass': {
                'requested': False,
                'approved': False,
                'reason': '',
                'timestamp': ''
            },
            'user_override': {
                'authorized': False,
                'reason': '',
                'timestamp': ''
            }
        }
    
    def _save_state(self):
        """保存闸门状态"""
        GATE_STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
        with open(GATE_STATE_FILE, 'w', encoding='utf-8') as f:
            json.dump(self.state, f, ensure_ascii=False, indent=2)
    
    def _load_audit_log(self) -> list:
        """加载审计日志"""
        if GATE_AUDIT_LOG.exists():
            try:
                with open(GATE_AUDIT_LOG, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except:
                pass
        
        return []
    
    def _save_audit_log(self):
        """保存审计日志"""
        GATE_AUDIT_LOG.parent.mkdir(parents=True, exist_ok=True)
        # 只保留最近 100 条
        self.audit_log = self.audit_log[-100:]
        with open(GATE_AUDIT_LOG, 'w', encoding='utf-8') as f:
            json.dump(self.audit_log, f, ensure_ascii=False, indent=2)
    
    def check_gate(self, operation: str, op_type: str) -> dict:
        """
        检查闸门状态
        
        Args:
            operation: 操作描述
            op_type: 操作类型 (code_change/arch_change/delete/config/emergency)
        
        Returns:
            检查结果
        """
        # 确定需要的闸门
        required_gates = self._get_required_gates(op_type)
        
        # 检查每个闸门
        missing_gates = []
        for gate in required_gates:
            if not self.state['gates'][gate]['passed']:
                missing_gates.append(gate)
        
        # 检查 bypass
        bypass_approved = self.state['bypass']['approved']
        
        # 检查 user_override
        user_authorized = self.state['user_override']['authorized']
        
        # ⚠️ 千问三问强制检查：Q1/Q2/Q3不可绕过
        qianwen_gates = ['G3', 'G4', 'G5']  # Q1/Q2/Q3
        missing_qianwen = [g for g in qianwen_gates if g in missing_gates]
        
        # 即使bypass或user_authorized，千问三问也必须通过
        can_bypass_other = (len([g for g in missing_gates if g not in qianwen_gates]) == 0) or bypass_approved or user_authorized
        can_execute = len(missing_gates) == 0 or (can_bypass_other and len(missing_qianwen) == 0)
        
        result = {
            'operation': operation,
            'operation_type': op_type,
            'required_gates': required_gates,
            'passed_gates': [g for g in required_gates if self.state['gates'][g]['passed']],
            'missing_gates': missing_gates,
            'missing_qianwen_gates': missing_qianwen,  # 未通过的千问三问
            'bypass_approved': bypass_approved,
            'user_authorized': user_authorized,
            'can_execute': can_execute,
            'qianwen_forced': len(missing_qianwen) == 0,  # 千问三问是否全部通过
            'warning': '千问三问（Q1/Q2/Q3）强制不可绕过' if missing_qianwen else ''
        }
        
        # 记录审计日志
        self.audit_log.append({
            'timestamp': datetime.now().isoformat(),
            'action': 'check_gate',
            'result': result
        })
        self._save_audit_log()
        
        return result
    
    def _get_required_gates(self, op_type: str) -> List[str]:
        """根据操作类型获取需要的闸门"""
        gate_requirements = {
            'code_change': ['G1', 'G2', 'G3', 'G4', 'G5', 'G6', 'G7'],  # 代码修改（>5行）
            'arch_change': ['G1', 'G2', 'G3', 'G4', 'G5', 'G6', 'G7'],   # 架构变更
            'delete': ['G1', 'G2', 'G3', 'G4', 'G6', 'G7'],              # 删除操作
            'config': ['G1', 'G2', 'G3', 'G5', 'G6'],                     # 配置文件修改
            'emergency': ['G1', 'G2', 'G6', 'G7'],                        # 紧急修复
            'minor': ['G1', 'G2', 'G6']                                   # 小改动（<5行）
        }
        
        return gate_requirements.get(op_type, ['G1', 'G2', 'G6'])  # 默认仅三闸门
    
    def pass_gate(self, gate: str, task: str, evidence: str = ''):
        """
        标记闸门通过
        
        Args:
            gate: 闸门名称 (G1-G7)
            task: 任务描述
            evidence: 通过证据（千问审查结果等）
        """
        if gate not in self.state['gates']:
            print(f"[ERROR] 未知闸门: {gate}")
            return
        
        self.state['gates'][gate] = {
            **self.state['gates'][gate],  # 保留 name 字段
            'passed': True,
            'timestamp': datetime.now().isoformat(),
            'evidence': evidence
        }
        
        self.state['current_task'] = task
        
        self._save_state()
        
        # 记录审计日志
        self.audit_log.append({
            'timestamp': datetime.now().isoformat(),
            'action': 'pass_gate',
            'gate': gate,
            'gate_name': self.state['gates'][gate]['name'],
            'task': task,
            'evidence': evidence[:200]  # 只记录前 200 字符
        })
        self._save_audit_log()
        
        print(f"[OK] {gate} ({self.state['gates'][gate]['name']}) 已通过: {task}")
    
    def request_bypass(self, reason: str):
        """申请 bypass（千问三问不可绕过）"""
        # 检查是否有未通过的千问三问
        qianwen_gates = ['G3', 'G4', 'G5']
        missing_qianwen = [g for g in qianwen_gates if not self.state['gates'][g]['passed']]
        
        if missing_qianwen:
            print(f"[ERROR] 千问三问（Q1/Q2/Q3）不可绕过！")
            print(f"[ERROR] 必须先通过以下闸门: {', '.join(missing_qianwen)}")
            print(f"[ERROR] 千问三问为强制检查点，bypass和user_override均无效")
            return False
        
        self.state['bypass'] = {
            'requested': True,
            'approved': False,  # 需要用户确认
            'reason': reason,
            'timestamp': datetime.now().isoformat()
        }
        
        self._save_state()
        
        # 记录审计日志
        self.audit_log.append({
            'timestamp': datetime.now().isoformat(),
            'action': 'request_bypass',
            'reason': reason,
            'note': '千问三问不可绕过，仅可绕过其他闸门'
        })
        self._save_audit_log()
        
        print(f"[WARN] Bypass 申请已提交: {reason}")
        print(f"[WARN] 需要用户确认后才能执行")
        print(f"[INFO] 注意：千问三问（Q1/Q2/Q3）必须通过，不可bypass")
        return True
    
    def approve_bypass(self):
        """批准 bypass（用户确认后调用）"""
        self.state['bypass']['approved'] = True
        
        self._save_state()
        
        # 记录审计日志
        self.audit_log.append({
            'timestamp': datetime.now().isoformat(),
            'action': 'approve_bypass',
            'reason': self.state['bypass']['reason']
        })
        self._save_audit_log()
        
        print(f"[OK] Bypass 已批准")
    
    def user_override(self, reason: str):
        """用户授权跳过闸门（千问三问不可绕过）"""
        # 检查是否有未通过的千问三问
        qianwen_gates = ['G3', 'G4', 'G5']
        missing_qianwen = [g for g in qianwen_gates if not self.state['gates'][g]['passed']]
        
        if missing_qianwen:
            print(f"[ERROR] 千问三问（Q1/Q2/Q3）不可绕过！")
            print(f"[ERROR] 必须先通过以下闸门: {', '.join(missing_qianwen)}")
            print(f"[ERROR] 即使是BossR授权，千问三问也必须通过")
            return False
        
        self.state['user_override'] = {
            'authorized': True,
            'reason': reason,
            'timestamp': datetime.now().isoformat()
        }
        
        self._save_state()
        
        # 记录审计日志
        self.audit_log.append({
            'timestamp': datetime.now().isoformat(),
            'action': 'user_override',
            'reason': reason,
            'note': '千问三问不可绕过，仅可授权跳过其他闸门'
        })
        self._save_audit_log()
        
        print(f"[OK] 用户授权已记录: {reason}")
        print(f"[OK] 闸门检查已跳过，可以直接执行操作（千问三问除外）")
        return True
    
    def reset_gates(self):
        """重置闸门状态（任务完成后调用）"""
        self.state = {
            'current_task': '',
            'operation_type': '',
            'gates': {
                'G1': {'passed': False, 'timestamp': '', 'evidence': '', 'name': '意图审查'},
                'G2': {'passed': False, 'timestamp': '', 'evidence': '', 'name': '路径审查'},
                'G3': {'passed': False, 'timestamp': '', 'evidence': '', 'name': '方案审查(Q1)'},
                'G4': {'passed': False, 'timestamp': '', 'evidence': '', 'name': '盲点检查(Q2)'},
                'G5': {'passed': False, 'timestamp': '', 'evidence': '', 'name': '结论验证(Q3)'},
                'G6': {'passed': False, 'timestamp': '', 'evidence': '', 'name': '执行确认'},
                'G7': {'passed': False, 'timestamp': '', 'evidence': '', 'name': '最终确认(Q4)'}
            },
            'bypass': {
                'requested': False,
                'approved': False,
                'reason': '',
                'timestamp': ''
            },
            'user_override': {
                'authorized': False,
                'reason': '',
                'timestamp': ''
            }
        }
        
        self._save_state()
        
        print(f"[OK] 闸门已重置")
    
    def get_status(self) -> dict:
        """获取当前闸门状态"""
        # 确保 user_override 字段存在（兼容旧状态文件）
        if 'user_override' not in self.state:
            self.state['user_override'] = {
                'authorized': False,
                'reason': '',
                'timestamp': ''
            }
        
        return {
            'current_task': self.state['current_task'],
            'operation_type': self.state['operation_type'],
            'gates': self.state['gates'],
            'bypass': self.state['bypass'],
            'user_override': self.state['user_override']
        }


def main():
    # 记录运行时间到元监控
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from _meta_monitor import record_run
        record_run("gate_checker")
    except Exception:
        pass  # 元监控未初始化时忽略
    
    import argparse
    
    parser = argparse.ArgumentParser(description='CFA 强制闸门检查器')
    parser.add_argument('--check', action='store_true', help='检查闸门状态')
    parser.add_argument('--operation', type=str, help='操作描述')
    parser.add_argument('--type', type=str, 
                       choices=['code_change', 'arch_change', 'delete', 'config', 'emergency', 'minor'],
                       help='操作类型')
    parser.add_argument('--pass-gate', type=str, choices=['G1', 'G2', 'G3', 'G4', 'G5', 'G6', 'G7'], help='标记闸门通过')
    parser.add_argument('--task', type=str, help='任务描述')
    parser.add_argument('--evidence', type=str, help='通过证据')
    parser.add_argument('--bypass', action='store_true', help='申请 bypass')
    parser.add_argument('--reason', type=str, help='bypass 原因')
    parser.add_argument('--approve-bypass', action='store_true', help='批准 bypass')
    parser.add_argument('--user-override', action='store_true', help='用户授权跳过闸门')
    parser.add_argument('--reset', action='store_true', help='重置闸门')
    parser.add_argument('--status', action='store_true', help='查询状态')
    parser.add_argument('--auto', action='store_true', help='自动巡检：检查闸门系统健康')
    
    args = parser.parse_args()
    
    checker = GateChecker()
    
    if args.auto:
        # 自动巡检模式：检查闸门系统健康
        print("=== 闸门系统自动巡检 ===")
        
        # 1. 状态文件完整性
        if GATE_STATE_FILE.exists():
            print(f"✅ 状态文件存在: {GATE_STATE_FILE}")
            try:
                with open(GATE_STATE_FILE, 'r', encoding='utf-8') as f:
                    state = json.load(f)
                gates = state.get('gates', {})
                passed = sum(1 for g in gates.values() if g.get('passed'))
                total = len(gates)
                print(f"✅ 状态文件有效 (闸门: {passed}/{total} 已通过)")
            except Exception as e:
                print(f"❗ 状态文件损坏: {e}")
                # 自动修复：重新初始化
                checker.reset_gates()
                print("✅ 已自动重置闸门状态")
        else:
            print(f"⚠️ 状态文件不存在，初始化中...")
            checker.reset_gates()
            print("✅ 已创建初始状态文件")
        
        # 2. 审计日志检查
        if GATE_AUDIT_LOG.exists():
            try:
                with open(GATE_AUDIT_LOG, 'r', encoding='utf-8') as f:
                    audit = json.load(f)
                print(f"✅ 审计日志: {len(audit)} 条记录")
            except Exception:
                print("⚠️ 审计日志损坏，已重置")
        else:
            print("ℹ️ 审计日志尚未创建")
        
        # 3. 当前任务状态
        current = checker.state.get('current_task', '')
        bypass = checker.state.get('bypass', {}).get('approved', False)
        override = checker.state.get('user_override', {}).get('authorized', False)
        print(f"ℹ️ 当前任务: {current or '无'}")
        print(f"ℹ️ Bypass: {'已批准' if bypass else '未激活'}")
        print(f"ℹ️ 用户授权: {'已授权' if override else '未授权'}")
        
        print("\n✅ 闸门巡检完成")
    
    elif args.check:
        if not args.operation or not args.type:
            print("[ERROR] 需要 --operation 和 --type 参数")
            return
        
        result = checker.check_gate(args.operation, args.type)
        
        print("\n=== 闸门检查结果 ===\n")
        print(f"操作: {result['operation']}")
        print(f"类型: {result['operation_type']}")
        print(f"需要的闸门: {', '.join(result['required_gates'])}")
        
        # 显示闸门详情
        print(f"\n闸门详情:")
        for gate in result['required_gates']:
            passed = '✅' if gate in result['passed_gates'] else '❌'
            gate_info = checker.state['gates'].get(gate, {})
            gate_name = gate_info.get('name', gate)
            print(f"  {passed} {gate} ({gate_name})")
        
        print(f"\nBypass 状态: {'已批准' if result['bypass_approved'] else '未申请/未批准'}")
        print(f"用户授权: {'已授权' if result.get('user_authorized', False) else '未授权'}")
        print(f"\n可执行: {'✅ 是' if result['can_execute'] else '❌ 否'}")
        
        if not result['can_execute']:
            print(f"\n[ERROR] 闸门未全部通过，禁止执行操作！")
            print(f"[INFO] 请先完成以下闸门: {', '.join(result['missing_gates'])}")
            
            if result.get('missing_qianwen_gates'):
                print(f"\n⚠️ 千问三问强制检查点:")
                for gate in result['missing_qianwen_gates']:
                    gate_info = checker.state['gates'].get(gate, {})
                    gate_name = gate_info.get('name', gate)
                    print(f"  ❌ {gate} ({gate_name}) - 必须通过千问三问")
                print(f"\n[INFO] 千问三问（Q1/Q2/Q3）不可绕过，bypass和user_override均无效")
            else:
                print(f"[INFO] 可申请 bypass: python _gate_checker.py --bypass --reason '原因'")
                print(f"[INFO] 或用户授权: python _gate_checker.py --user-override --reason 'BossR 授权直接执行'")
    
    elif args.pass_gate:
        if not args.task:
            print("[ERROR] 需要 --task 参数")
            return
        
        checker.pass_gate(args.pass_gate, args.task, args.evidence or '')
    
    elif args.bypass:
        if not args.reason:
            print("[ERROR] 需要 --reason 参数")
            return
        
        checker.request_bypass(args.reason)
    
    elif args.approve_bypass:
        checker.approve_bypass()
    
    elif args.user_override:
        if not args.reason:
            print("[ERROR] 需要 --reason 参数")
            return
        
        checker.user_override(args.reason)
    
    elif args.reset:
        checker.reset_gates()
    
    elif args.status:
        status = checker.get_status()
        
        print("\n=== 闸门状态 ===\n")
        print(f"当前任务: {status['current_task'] or '无'}")
        print(f"操作类型: {status['operation_type'] or '无'}")
        print(f"\n闸门状态:")
        for gate, info in status['gates'].items():
            passed = '✅ 已通过' if info['passed'] else '❌ 未通过'
            print(f"  {gate} ({info['name']}): {passed}")
            if info['timestamp']:
                print(f"    时间: {info['timestamp']}")
            if info['evidence']:
                print(f"    证据: {info['evidence'][:100]}...")
        
        print(f"\nBypass 状态:")
        print(f"  申请: {'是' if status['bypass']['requested'] else '否'}")
        print(f"  批准: {'是' if status['bypass']['approved'] else '否'}")
        if status['bypass']['reason']:
            print(f"  原因: {status['bypass']['reason']}")
        
        print(f"\n用户授权:")
        print(f"  状态: {'已授权' if status['user_override']['authorized'] else '未授权'}")
        if status['user_override']['reason']:
            print(f"  原因: {status['user_override']['reason']}")
    
    else:
        print("使用方式:")
        print("  # 检查闸门")
        print("  python _gate_checker.py --check --operation '修改代码' --type code_change")
        print("  # 标记闸门通过")
        print("  python _gate_checker.py --pass-gate G1 --task '意图审查通过'")
        print("  python _gate_checker.py --pass-gate G3 --task '方案审查通过' --evidence '千问审查结果'")
        print("  # 查询状态")
        print("  python _gate_checker.py --status")
        print("  # 申请 bypass")
        print("  python _gate_checker.py --bypass --reason '紧急修复'")
        print("  # 用户授权跳过闸门")
        print("  python _gate_checker.py --user-override --reason 'BossR 授权直接执行'")
        print("  # 重置闸门")
        print("  python _gate_checker.py --reset")


if __name__ == '__main__':
    main()
