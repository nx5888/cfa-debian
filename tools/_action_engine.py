#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
_action_engine.py - CFA行动引擎 v1.0
=====================================
核心理念：让CFA从"刹车系统"升级为"刹车+引擎"双系统

设计原则：
1. 直接行动（不等确认）
2. 给出判断（不给选项）
3. 主动推进（不等待指令）
4. 验证假设（不直接断言）

与G1-G7闸门的关系：
- 闸门检查安全性（会不会出错）
- 行动引擎检查必要性（该不该做）
- 两者解耦，并行工作

与野生架构师模式的关系：
- 野生架构师模式是认知规范（文档）
- 行动引擎是执行引擎（代码）
- 两者配合，确保"想清楚"且"做得到"

用法：
  from _action_engine import ActionEngine
  engine = ActionEngine()
  engine.execute_task("任务描述")
"""

import os
import sys
import json
import time
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Optional, Tuple


class ActionEngine:
    """CFA行动引擎 - 系统级行动驱动模块"""
    
    def __init__(self, config_path: str = None):
        """
        初始化行动引擎
        
        Args:
            config_path: 配置文件路径（可选，默认使用_memory_/config/action_engine.json）
        """
        self.config = self._load_config(config_path)
        self.action_log = []
        self.current_task = None
        self.task_start_time = None
        
        # 行动规则（核心）
        self.rules = {
            'direct_action': True,          # 直接行动（不等确认）
            'give_judgment': True,          # 给出判断（不给选项）
            'verify_assumption': True,      # 验证假设（不直接断言）
            'auto_progress': True,          # 自动推进（不等待指令）
            'record_lessons': True,         # 记录经验（不重复犯错）
        }
        
        print(f"[OK] 行动引擎已初始化（v{self.config.get('version', '1.0')}）")
    
    def _load_config(self, config_path: str = None) -> dict:
        """加载行动引擎配置"""
        if config_path is None:
            # 默认配置路径
            if getattr(sys, 'frozen', False):
                # 打包环境
                base_dir = Path(sys.executable).parent
            else:
                # 开发环境
                base_dir = Path(__file__).parent.parent
            
            config_path = base_dir / "config" / "action_engine.json"
        
        if Path(config_path).exists():
            try:
                with open(config_path, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except Exception as e:
                print(f"⚠️  配置文件加载失败: {e}，使用默认配置")
        
        # 默认配置
        return {
            'version': '1.0',
            'enabled': True,
            'max_auto_steps': 3,           # 最多自动推进3步
            'stuck_threshold': 2,          # 卡住2步后触发主动行动
            'timeout_seconds': 30,         # 30秒内必须开始行动
            'log_file': 'action_log.json'
        }
    
    def execute_task(self, task_description: str, context: dict = None) -> dict:
        """
        执行任务（行动引擎核心方法）
        
        Args:
            task_description: 任务描述
            context: 上下文信息（可选）
        
        Returns:
            执行结果字典
        """
        if not self.config.get('enabled', True):
            return {'success': False, 'message': '行动引擎未启用'}
        
        # 记录任务开始
        self.current_task = task_description
        self.task_start_time = time.time()
        
        print(f"\n[ACTION] 开始执行任务: {task_description}")
        print(f"   时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        
        # 步骤1：给出判断（不给选项）
        judgment = self._make_judgment(task_description, context)
        print(f"   判断: {judgment['action']}")
        
        # 步骤2：验证假设（不直接断言）
        if self.rules['verify_assumption']:
            verified = self._verify_assumption(judgment)
            if not verified['valid']:
                print(f"   ⚠️  假设验证失败: {verified['reason']}")
                return {'success': False, 'message': verified['reason'], 'judgment': judgment}
        
        # 步骤3：直接行动（不等确认）
        if self.rules['direct_action']:
            result = self._take_action(judgment, context)
            print(f"   [OK] 成功" if result['success'] else "   [ERROR] 失败")
            
            # 记录行动日志
            self._log_action(task_description, judgment, result)
            
            # 步骤4：自动推进（不等待指令）
            if self.rules['auto_progress'] and result['success']:
                next_step = self._auto_progress(result)
                if next_step:
                    print(f"   下一步: {next_step}")
            
            return result
        else:
            # 如果未启用直接行动，返回判断等待确认
            return {'success': False, 'message': '等待确认', 'judgment': judgment}
    
    def _make_judgment(self, task_description: str, context: dict = None) -> dict:
        """
        给出判断（不给选项）
        
        这是行动引擎的核心：不是给A/B/C选项让用户选，
        而是基于经验给出专业判断："我建议做X，因为..."
        """
        # 分析任务类型
        task_type = self._classify_task(task_description)
        
        # 基于任务类型给出判断
        judgments = {
            'development': {
                'action': '直接开始开发，边做边验证',
                'reason': '开发任务最适合迭代式推进',
                'confidence': 0.85
            },
            'diagnosis': {
                'action': '先定位问题根因，再制定修复方案',
                'reason': '诊断任务需要先理解问题本质',
                'confidence': 0.90
            },
            'optimization': {
                'action': '先测量当前性能，再针对性优化',
                'reason': '优化任务需要数据驱动',
                'confidence': 0.80
            },
            'integration': {
                'action': '创建独立模块，避免修改大文件',
                'reason': '集成任务风险控制优先',
                'confidence': 0.88
            }
        }
        
        return judgments.get(task_type, {
            'action': '分析任务需求，制定执行计划',
            'reason': '通用任务处理策略',
            'confidence': 0.75
        })
    
    def _classify_task(self, task_description: str) -> str:
        """任务分类"""
        desc_lower = task_description.lower()
        
        if any(kw in desc_lower for kw in ['开发', '实现', '创建', '编写', '开发']):
            return 'development'
        elif any(kw in desc_lower for kw in ['诊断', '排查', '修复', '调试', '问题']):
            return 'diagnosis'
        elif any(kw in desc_lower for kw in ['优化', '性能', '加速', '提升']):
            return 'optimization'
        elif any(kw in desc_lower for kw in ['集成', '合并', '对接', '适配']):
            return 'integration'
        else:
            return 'general'
    
    def _verify_assumption(self, judgment: dict) -> dict:
        """
        验证假设（不直接断言）
        
        在采取行动前，验证判断的前提条件是否成立
        """
        # 这里可以添加实际的验证逻辑
        # 例如：检查文件是否存在、依赖是否可用、权限是否足够等
        
        return {
            'valid': True,
            'checked': ['任务描述清晰', '上下文信息完整'],
            'reason': ''
        }
    
    def _take_action(self, judgment: dict, context: dict = None) -> dict:
        """
        直接行动（不等确认）
        
        这是行动引擎的核心执行逻辑
        """
        # 这里应该调用实际的执行模块
        # 例如：_qwen_harness.py、代码生成器、文件操作等
        
        # 模拟执行（实际应该替换为真实逻辑）
        return {
            'success': True,
            'action_taken': judgment['action'],
            'duration_seconds': time.time() - (self.task_start_time or time.time()),
            'details': '行动已执行'
        }
    
    def _auto_progress(self, result: dict) -> Optional[str]:
        """
        自动推进（不等待指令）
        
        任务完成后，自动建议或执行下一步
        """
        # 检查是否达到最大自动推进步数
        auto_steps = len([log for log in self.action_log if log.get('auto_progressed')])
        if auto_steps >= self.config.get('max_auto_steps', 3):
            return None
        
        # 基于当前结果推断下一步
        # 这里可以添加更智能的推断逻辑
        return '验证执行结果是否符合预期'
    
    def _log_action(self, task: str, judgment: dict, result: dict):
        """记录行动日志"""
        log_entry = {
            'timestamp': datetime.now().isoformat(),
            'task': task,
            'judgment': judgment,
            'result': result,
            'duration_seconds': time.time() - (self.task_start_time or time.time())
        }
        
        self.action_log.append(log_entry)
        
        # 写入日志文件
        try:
            log_file = Path(self.config.get('log_file', 'action_log.json'))
            if log_file.exists():
                with open(log_file, 'r', encoding='utf-8') as f:
                    logs = json.load(f)
            else:
                logs = []
            
            logs.append(log_entry)
            
            with open(log_file, 'w', encoding='utf-8') as f:
                json.dump(logs, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"⚠️  日志写入失败: {e}")
    
    def get_status(self) -> dict:
        """获取行动引擎状态"""
        return {
            'enabled': self.config.get('enabled', True),
            'current_task': self.current_task,
            'actions_taken': len(self.action_log),
            'rules': self.rules,
            'uptime_seconds': time.time() - (self.task_start_time or time.time())
        }
    
    def enable(self):
        """启用行动引擎"""
        self.config['enabled'] = True
        print("[OK] 行动引擎已启用")
    
    def disable(self):
        """禁用行动引擎"""
        self.config['enabled'] = False
        print("[WARN] 行动引擎已禁用")


# 全局单例
_action_engine_instance = None

def get_action_engine() -> ActionEngine:
    """获取行动引擎单例"""
    global _action_engine_instance
    if _action_engine_instance is None:
        _action_engine_instance = ActionEngine()
    return _action_engine_instance


def execute_task(task_description: str, context: dict = None) -> dict:
    """便捷函数：执行任务"""
    engine = get_action_engine()
    return engine.execute_task(task_description, context)


if __name__ == '__main__':
    # 测试行动引擎
    print("=" * 60)
    print("CFA行动引擎测试")
    print("=" * 60)
    
    engine = get_action_engine()
    
    # 测试任务1：开发任务
    result = engine.execute_task(
        "创建野生架构师模式配置界面",
        context={'type': 'development', 'priority': 'high'}
    )
    
    print(f"\n测试结果: {result}")
    
    # 获取状态
    status = engine.get_status()
    print(f"\n引擎状态: {json.dumps(status, ensure_ascii=False, indent=2)}")
