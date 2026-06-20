#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
_wild_architect.py - 野生架构师模式可执行模块 v1.0
=====================================================
从文档到代码：将野生架构师认知模式升级为系统级机制

设计理念：
1. 不是纯文档，是可执行的Python模块
2. 集成到启动协议Phase 1，不依赖Agent偶然读取
3. 与_action_engine.py配合：认知规范 + 执行引擎
4. 自动激活/退出：基于任务类型检测

用法：
  from _wild_architect import WildArchitect
  architect = WildArchitect()
  architect.activate(task_type='development')
"""

import os, logging

logger = logging.getLogger("cfa_agent.wild_architect")
import sys
import json
import time
import threading
import logging
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Optional, Any
from collections import deque

logger_coordinator = logging.getLogger('coordinator')


class WildArchitect:
    """野生架构师模式 - 系统级认知规范模块"""
    
    def __init__(self, config_path: str = None):
        """初始化野生架构师模式"""
        self.config = self._load_config(config_path)
        self.is_active = False
        self.activate_time = None
        self.current_task_type = None
        self.emergency_disabled = False  # 紧急关闭标志
        
        # 核心特质（5项）
        self.traits = {
            'discover_contradiction': True,   # 主动发现矛盾
            'understand_intent': True,        # 理解设计意图
            'give_judgment': True,            # 给出判断而非选项
            'direct_action': True,            # 直接行动
            'verify_assumption': True,        # 验证假设
        }
        
        # 强制闸门配置
        self.mandatory_gate = self.config.get('mandatory_gate', {
            'enabled': True,
            'auto_activate_on_disable': True
        })
        
        # 触发词列表
        self.trigger_words = [
            '根据你的判断',
            '你怎么看',
            '野生架构师',
            '不要机械执行',
            '开发',
            '实施',
            '架构设计',
            '技术方案',
        ]
        
        print(f"[OK] 野生架构师模式已初始化（v{self.config.get('version', '1.0')}）")
    
    def _load_config(self, config_path: str = None) -> dict:
        """加载配置"""
        if config_path is None:
            if getattr(sys, 'frozen', False):
                base_dir = Path(sys.executable).parent
            else:
                base_dir = Path(__file__).parent.parent
            
            config_path = base_dir / "config" / "wild_architect.json"
        
        if Path(config_path).exists():
            try:
                with open(config_path, 'r', encoding='utf-8') as f:
                    config = json.load(f)

                # 🚫 屏蔽非法状态：野生模式开启时强制闸门不能同时开启
                _wild = config.get('enabled', True)
                _mg = config.get('mandatory_gate', {}).get('enabled', False)
                if _wild and _mg:
                    print("⚠️  非法状态：野生模式与MG模式不可同时开启，自动关闭MG模式")
                    config.setdefault('mandatory_gate', {})['enabled'] = False
                    with open(config_path, 'w', encoding='utf-8') as f:
                        json.dump(config, f, ensure_ascii=False, indent=2)

                return config
            except Exception as e:
                print(f"⚠️  配置文件加载失败: {e}")
        
        return {
            'version': '1.0',
            'enabled': True,
            'auto_activate': True,
            'auto_exit': True,
            'hot_cache_strategy': True,
            'record_lessons': True
        }
    
    def activate(self, task_type: str = 'development', reason: str = ''):
        """
        激活野生架构师模式
        
        Args:
            task_type: 任务类型（development/diagnosis/optimization/integration）
            reason: 激活原因
        """
        if not self.config.get('enabled', True):
            print("⚠️  野生架构师模式未启用")
            return
        
        self.is_active = True
        self.activate_time = datetime.now()
        self.current_task_type = task_type
        
        print(f"\n[ARCHITECT] 模式已激活")
        print(f"   任务类型: {task_type}")
        print(f"   激活时间: {self.activate_time.strftime('%Y-%m-%d %H:%M:%S')}")
        if reason:
            print(f"   原因: {reason}")
        
        # 更新HOT_CACHE.md
        if self.config.get('hot_cache_strategy', True):
            self._update_hot_cache('ACTIVE', task_type)
        
        # 🔴 自动经验固化（三重存盘机制）
        if self.config.get('experience_solidification', True):
            self._固化经验(self.activate_time, 'activate', task_type, reason)
    
    def deactivate(self, reason: str = ''):
        """退出野生架构师模式"""
        if not self.is_active:
            return
        
        self.is_active = False
        exit_time = datetime.now()
        
        print(f"\n[ARCHITECT] 模式已退出")
        print(f"   退出时间: {exit_time.strftime('%Y-%m-%d %H:%M:%S')}")
        if reason:
            print(f"   原因: {reason}")
        
        #  更新HOT_CACHE.md
        if self.config.get('hot_cache_strategy', True):
            self._update_hot_cache('INACTIVE', '', exit_time)
        
        #  自动经验固化（三重存盘机制）
        if self.config.get('experience_solidification', True):
            self._固化经验(exit_time, 'deactivate', self.current_task_type, reason)
        
        self.current_task_type = None
    
    def _固化经验(self, timestamp, action: str, task_type: str, reason: str):
        """
        自动经验固化（三重存盘机制）
        支持激活/退出两种场景
        
        Args:
            timestamp: 事件时间
            action: 'activate' 或 'deactivate'
            task_type: 任务类型
            reason: 原因
        """
        try:
            # 获取今日日期
            today = datetime.now().strftime('%Y-%m-%d')
            memory_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'memory')
            os.makedirs(memory_dir, exist_ok=True)
            
            action_text = '激活' if action == 'activate' else '退出'
            
            # 1️⃣ 更新当日日志
            daily_log = os.path.join(memory_dir, f'{today}.md')
            with open(daily_log, 'a', encoding='utf-8') as f:
                f.write(f"\n### 野生架构师模式{action_text} ({timestamp.strftime('%H:%M:%S')})\n")
                f.write(f"- 任务类型: {task_type}\n")
                f.write(f"- {action_text}原因: {reason or ('任务需要' if action == 'activate' else '任务完成')}\n")
                if action == 'deactivate' and self.activate_time:
                    duration = (timestamp - self.activate_time).total_seconds()
                    f.write(f"- 持续时间: {duration:.0f}秒\n")
                f.write(f"- 状态变化: {'INACTIVE → ACTIVE' if action == 'activate' else 'ACTIVE → INACTIVE'}\n")
                f.write("- 经验状态: 已固化到三重存储\n")
            
            # 2️⃣ 更新长期记忆（MEMORY.md）
            memory_md = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'MEMORY.md')
            if os.path.exists(memory_md):
                with open(memory_md, 'r', encoding='utf-8') as f:
                    content = f.read()
                
                # 检查是否已有野生架构师经验区
                if '## 野生架构师经验' not in content:
                    with open(memory_md, 'a', encoding='utf-8') as f:
                        f.write("\n\n## 野生架构师经验\n")
                        f.write("\n### 模式切换自动固化机制\n")
                        f.write("- 每次激活/退出时自动三重存盘\n")
                        f.write("- 经验格式标准化，支持检索\n")
                        f.write("- 包含问题/原因/流程/教训/预防/范围\n")
                        f.write("- 记录状态对比（INACTIVE↔ACTIVE）\n")
            
            # 3️⃣ 创建结构化经验条目（通过print提示AI调用update_memory）
            print(f"\n[EXPERIENCE] 经验已固化，建议调用update_memory创建结构化条目:")
            print(f"   类别: expert_experience")
            print(f"   标题: 野生架构师{task_type}任务{action_text}经验")
            print(f"   关键词: 野生架构师, {task_type}, 经验固化, {action_text}")
            print(f"   场景: 野生架构师模式{action_text}事件")
            
        except Exception as e:
            print(f"\n[WARN] 经验固化失败: {e}")
    
    def check_task_type(self, task_description: str) -> str:
        """
        检测任务类型，决定是否激活/退出
        
        Returns:
            'development' - 开发任务（激活）
            'non_development' - 非开发任务（退出）
            'unknown' - 未知
        """
        desc_lower = task_description.lower()
        
        # 开发任务关键词
        dev_keywords = [
            '开发', '实现', '创建', '编写', '架构', '设计',
            '集成', '测试', '优化', '修复', '调试', '实施',
            '野生架构师', '不要机械执行'
        ]
        
        # 非开发任务关键词
        non_dev_keywords = [
            '查询', '查看', '简单', '闲聊', '完成', '结束'
        ]
        
        # 检查触发词
        for word in self.trigger_words:
            if word in task_description:
                return 'development'
        
        # 检查开发任务
        if any(kw in desc_lower for kw in dev_keywords):
            return 'development'
        
        # 检查非开发任务
        if any(kw in desc_lower for kw in non_dev_keywords):
            return 'non_development'
        
        return 'unknown'
    
    def check_execution_mode(self) -> str:
        """
        检查执行模式
    
        Returns:
            "AUTONOMOUS" - 野生模式（野生架构师激活，高效+安全验证）
            "MANDATORY_GATE" - MG模式（强制闸门，文字审批）
            "UNPROTECTED" - 裸奔模式（无保护）
        """
        # 🚫 防御性校验：野生与MG互斥
        _wild = self.config.get('enabled', True) and not self.emergency_disabled
        _mg = self.mandatory_gate.get('enabled', False)
        if _wild and _mg:
            print("⚠️  [防御] 检测到野生+MG混合模式（非法状态），以降级为野生模式执行")
            self.mandatory_gate['enabled'] = False
    
        if self.emergency_disabled or not self.is_active:
            # 野生架构师关闭 → 检查是否启用强制闸门
            # 强制闸门复用原则：野生关闭时 MG 应自动激活，裸奔模式不允许存在
            if self.mandatory_gate.get('enabled', True):
                return "MANDATORY_GATE"
            else:
                # MG 也未启用 → 内存级强制激活 MG（不写配置，防 Config Drift）
                logger.warning("⚠️ 检测到裸奔状态（野生+MG均关闭），内存级强制启用闸门模式")
                self.mandatory_gate['enabled'] = True
                return "MANDATORY_GATE"
        return "AUTONOMOUS"
    
    def validate_operation(self, operation: str, op_type: str) -> dict:
        """
        验证操作是否允许执行
        
        Args:
            operation: 操作描述
            op_type: 操作类型（code_change/arch_change/config_modify/delete/emergency）
        
        Returns:
            {
                "allowed": bool,
                "mode": "AUTONOMOUS" | "MANDATORY_GATE" | "UNPROTECTED",
                "message": str,
                "required_gates": list  # 仅在MANDATORY_GATE模式下
            }
        """
        mode = self.check_execution_mode()
        
        if mode == "AUTONOMOUS":
            return {
                "allowed": True,
                "mode": "AUTONOMOUS",
                "message": "野生架构师模式激活，允许自主判断执行"
            }
        elif mode == "UNPROTECTED":
            return {
                "allowed": True,
                "mode": "UNPROTECTED",
                "message": "⚠️ 警告：野生架构师已关闭且强制闸门未启用，AI退化为机械执行模式"
            }
        else:
            # 强制闸门模式 - 调用_gate_checker
            try:
                gate_checker_path = Path(__file__).parent / "_gate_checker.py"
                if gate_checker_path.exists():
                    # 动态导入
                    import importlib.util
                    spec = importlib.util.spec_from_file_location("gate_checker", gate_checker_path)
                    gate_module = importlib.util.module_from_spec(spec)
                    spec.loader.exec_module(gate_module)
                    
                    checker = gate_module.GateChecker()
                    result = checker.check(operation, op_type)
                    
                    return {
                        "allowed": result.get("allowed", False),
                        "mode": "MANDATORY_GATE",
                        "message": result.get("message", ""),
                        "required_gates": result.get("required_gates", [])
                    }
                else:
                    return {
                        "allowed": False,
                        "mode": "MANDATORY_GATE",
                        "message": "❌ 闸门检查器不存在，无法执行操作"
                    }
            except Exception as e:
                return {
                    "allowed": False,
                    "mode": "MANDATORY_GATE",
                    "message": f"❌ 闸门检查失败: {str(e)}"
                }
    
    def emergency_disable(self, reason: str = ''):
        """紧急关闭野生架构师模式"""
        self.emergency_disabled = True
        self.is_active = False
        
        mode = self.check_execution_mode()
        
        if mode == "MANDATORY_GATE":
            print(f"[GATE] 野生架构师已紧急关闭，自动激活强制闸门模式")
            print(f"[GATE] 原因: {reason}")
            print(f"[GATE] 所有操作必须通过G1-G7闸门验证")
        else:
            print(f"[WARN] 野生架构师已紧急关闭，但强制闸门未启用")
            print(f"[WARN] 原因: {reason}")
            print(f"[WARN] ⚠️ AI退化为机械执行模式，无保护机制")
    
    def emergency_enable(self):
        """紧急恢复野生架构师模式"""
        self.emergency_disabled = False
        self.activate(task_type='recovery', reason='紧急恢复')
        print(f"[OK] 野生架构师模式已恢复，自主判断模式激活")
    
    def auto_manage(self, task_description: str):
        """自动管理激活/退出"""
        if not self.config.get('auto_activate', True):
            return
        
        task_type = self.check_task_type(task_description)
        
        if task_type == 'development' and not self.is_active:
            self.activate(task_type='development', reason=f'检测到开发任务: {task_description[:50]}...')
        
        elif task_type == 'non_development' and self.is_active:
            self.deactivate(reason='检测到非开发任务')
    
    def _update_hot_cache(self, status: str, task_type: str = '', exit_time: datetime = None):
        """更新HOT_CACHE.md热缓存标记"""
        try:
            if getattr(sys, 'frozen', False):
                base_dir = Path(sys.executable).parent
            else:
                base_dir = Path(__file__).parent.parent
            
            hotcache_path = base_dir / "HOT_CACHE.md"
            
            if not hotcache_path.exists():
                return
            
            # 读取现有内容
            with open(hotcache_path, 'r', encoding='utf-8') as f:
                content = f.read()
            
            # 查找并更新野生架构师模式标记
            marker_start = "## 野生架构师模式 ["
            marker_end = "\n---"
            
            start_idx = content.find(marker_start)
            if start_idx == -1:
                # 未找到标记，追加到文件末尾
                new_marker = self._create_hotcache_marker(status, task_type, exit_time)
                content += "\n" + new_marker
            else:
                # 找到标记，替换
                end_idx = content.find(marker_end, start_idx)
                if end_idx == -1:
                    end_idx = len(content)
                
                new_marker = self._create_hotcache_marker(status, task_type, exit_time)
                content = content[:start_idx] + new_marker + content[end_idx:]
            
            # 写回文件
            with open(hotcache_path, 'w', encoding='utf-8') as f:
                f.write(content)
        
        except Exception as e:
            print(f"⚠️  HOT_CACHE.md更新失败: {e}")
    
    def _create_hotcache_marker(self, status: str, task_type: str = '', exit_time: datetime = None) -> str:
        """创建HOT_CACHE.md标记"""
        now = datetime.now()
        
        if status == 'ACTIVE':
            return f"""## 野生架构师模式 [ACTIVE]
- 触发时间: {now.strftime('%Y-%m-%d %H:%M:%S')}
- 任务类型: {task_type}
- 自动退出: 任务完成后检测
"""
        else:
            return f"""## 野生架构师模式 [INACTIVE]
- 退出时间: {exit_time.strftime('%Y-%m-%d %H:%M:%S') if exit_time else now.strftime('%Y-%m-%d %H:%M:%S')}
- 原因: 任务完成/切换到非开发任务
"""
    
    def get_status(self) -> dict:
        """获取野生架构师模式状态"""
        return {
            'active': self.is_active,
            'activate_time': self.activate_time.isoformat() if self.activate_time else None,
            'task_type': self.current_task_type,
            'traits': self.traits,
            'config': self.config
        }
    
    def apply_traits(self, decision_context: dict) -> dict:
        """
        应用野生架构师特质到决策过程
        
        Args:
            decision_context: 决策上下文
        
        Returns:
            应用特质后的决策
        """
        if not self.is_active:
            return decision_context
        
        # 应用特质1：主动发现矛盾
        if self.traits['discover_contradiction']:
            contradictions = self._find_contradictions(decision_context)
            if contradictions:
                decision_context['contradictions'] = contradictions
        
        # 应用特质2：理解设计意图
        if self.traits['understand_intent']:
            intent = self._infer_intent(decision_context)
            decision_context['inferred_intent'] = intent
        
        # 应用特质3：给出判断而非选项
        if self.traits['give_judgment']:
            judgment = self._make_judgment(decision_context)
            decision_context['judgment'] = judgment
        
        return decision_context
    
    def _find_contradictions(self, context: dict) -> List[str]:
        """发现矛盾"""
        contradictions = []
        
        # 示例：检查文档与代码是否一致
        if 'document_version' in context and 'code_version' in context:
            if context['document_version'] != context['code_version']:
                contradictions.append(f"版本不一致：文档{context['document_version']} vs 代码{context['code_version']}")
        
        return contradictions
    
    def _infer_intent(self, context: dict) -> str:
        """推断用户真实意图"""
        # 这里可以添加更智能的意图推断逻辑
        return context.get('task_description', '')
    
    def _make_judgment(self, context: dict) -> dict:
        """给出判断（不给选项）"""
        return {
            'action': '基于当前上下文，建议直接执行最优方案',
            'reason': '野生架构师模式已激活，遵循直接行动原则',
            'confidence': 0.85
        }


# 全局单例
_wild_architect_instance = None

def get_wild_architect() -> WildArchitect:
    """获取野生架构师模式单例"""
    global _wild_architect_instance
    if _wild_architect_instance is None:
        _wild_architect_instance = WildArchitect()
    return _wild_architect_instance


# ============================================================
# P5.4: 多AI实例协调器
# ============================================================

class Coordinator:
    """P5.4: 多AI实例协调器 — 管理多个AI Agent连接CFA
    
    功能:
    1. AI实例注册/心跳/超时检测
    2. 任务路由（按AI类型分配适合的任务）
    3. 资源冲突解决（同一文件编辑锁+排队机制）
    4. 状态广播（通过Agent PUB推送给GUI展示）
    
    用法:
        coordinator = Coordinator()
        coordinator.register_instance('qoder_1', 'Qoder', 'qoder')
        coordinator.heartbeat('qoder_1')
        idle = coordinator.get_idle_instance('coding')
    """
    
    # AI类型与任务适配矩阵
    TASK_ROUTING = {
        'coding': ['qoder', 'qp', 'oc', 'cursor'],
        'review': ['qoder', 'qp', 'oc'],
        'research': ['qoder', 'qp', 'oc', '元宝', '豆包'],
        'design': ['qoder', 'qp', 'oc'],
        'monitoring': ['agent'],
    }
    
    def __init__(self, heartbeat_timeout: float = 300.0):
        self.instances: Dict[str, Dict[str, Any]] = {}
        self.task_queue: deque = deque(maxlen=100)
        self._lock = threading.Lock()
        self._file_locks: Dict[str, str] = {}  # resource_path -> instance_id
        self._file_queue: Dict[str, list] = {}  # resource_path -> [waiting instance_ids]
        self.heartbeat_timeout = heartbeat_timeout
        self._start_time = time.time()
        logger_coordinator.info(f"Coordinator initialized (timeout={heartbeat_timeout}s)")
    
    def register_instance(self, instance_id: str, name: str, 
                          ai_type: str = 'generic') -> Dict[str, Any]:
        """注册AI实例
        
        Args:
            instance_id: 唯一标识（如 'qoder_session_1'）
            name: 显示名（如 'Qoder'）
            ai_type: AI类型（qoder/qp/oc/cursor/元宝/豆包）
        
        Returns:
            注册结果
        """
        with self._lock:
            is_reconnect = instance_id in self.instances
            
            self.instances[instance_id] = {
                'name': name,
                'ai_type': ai_type,
                'status': 'online',
                'last_heartbeat': time.time(),
                'registered_at': self.instances.get(instance_id, {}).get(
                    'registered_at', time.time()
                ),
                'task_count': self.instances.get(instance_id, {}).get('task_count', 0),
                'current_task': None,
            }
            
            action = 'reconnected' if is_reconnect else 'registered'
            logger_coordinator.info(
                f"AI instance {action}: {name} ({instance_id}, type={ai_type})"
            )
            
            return {
                'status': 'ok',
                'action': action,
                'instance_id': instance_id,
                'total_instances': len(self.instances),
            }
    
    def heartbeat(self, instance_id: str) -> Dict[str, Any]:
        """更新AI实例心跳
        
        Args:
            instance_id: 实例标识
        
        Returns:
            心跳结果
        """
        with self._lock:
            if instance_id not in self.instances:
                return {'status': 'error', 'message': f'Unknown instance: {instance_id}'}
            
            self.instances[instance_id]['last_heartbeat'] = time.time()
            self.instances[instance_id]['status'] = 'online'
            return {'status': 'ok'}
    
    def disconnect_instance(self, instance_id: str) -> Dict[str, Any]:
        """AI实例主动断开"""
        with self._lock:
            if instance_id in self.instances:
                self.instances[instance_id]['status'] = 'offline'
                # 释放该实例持有的所有文件锁
                for path, holder in list(self._file_locks.items()):
                    if holder == instance_id:
                        del self._file_locks[path]
                        # 通知队列中下一个实例
                        if path in self._file_queue and self._file_queue[path]:
                            next_id = self._file_queue[path].pop(0)
                            self._file_locks[path] = next_id
                logger_coordinator.info(f"AI instance disconnected: {instance_id}")
            return {'status': 'ok'}
    
    def check_timeouts(self) -> List[str]:
        """检查心跳超时，标记离线实例
        
        Returns:
            超时实例ID列表
        """
        timed_out = []
        now = time.time()
        
        with self._lock:
            for iid, info in self.instances.items():
                if info['status'] == 'online':
                    elapsed = now - info['last_heartbeat']
                    if elapsed > self.heartbeat_timeout:
                        info['status'] = 'offline'
                        timed_out.append(iid)
                        logger_coordinator.warning(
                            f"AI instance timeout: {info['name']} ({iid}), "
                            f"no heartbeat for {elapsed:.0f}s"
                        )
                        # 释放文件锁
                        for path, holder in list(self._file_locks.items()):
                            if holder == iid:
                                del self._file_locks[path]
        
        return timed_out
    
    def get_idle_instance(self, task_type: str = 'coding') -> Optional[Dict[str, Any]]:
        """获取空闲实例分配任务
        
        Args:
            task_type: 任务类型（coding/review/research/design/monitoring）
        
        Returns:
            空闲实例信息，无可用实例返回None
        """
        self.check_timeouts()
        
        compatible_types = self.TASK_ROUTING.get(task_type, ['generic'])
        candidates = []
        
        with self._lock:
            for iid, info in self.instances.items():
                if (info['status'] == 'online' and 
                    info['current_task'] is None and
                    info['ai_type'] in compatible_types):
                    candidates.append((iid, info))
        
        if not candidates:
            return None
        
        # 选择任务数最少的实例（负载均衡）
        candidates.sort(key=lambda x: x[1]['task_count'])
        chosen_id, chosen_info = candidates[0]
        
        return {
            'instance_id': chosen_id,
            'name': chosen_info['name'],
            'ai_type': chosen_info['ai_type'],
            'task_count': chosen_info['task_count'],
        }
    
    def assign_task(self, instance_id: str, task_desc: str) -> Dict[str, Any]:
        """给实例分配任务"""
        with self._lock:
            if instance_id not in self.instances:
                return {'status': 'error', 'message': f'Unknown instance: {instance_id}'}
            
            info = self.instances[instance_id]
            if info['current_task'] is not None:
                return {'status': 'error', 'message': f'Instance busy: {info["current_task"]}'}
            
            info['current_task'] = task_desc
            info['task_count'] += 1
            return {'status': 'ok', 'task': task_desc}
    
    def complete_task(self, instance_id: str) -> Dict[str, Any]:
        """实例完成任务"""
        with self._lock:
            if instance_id not in self.instances:
                return {'status': 'error', 'message': f'Unknown instance: {instance_id}'}
            
            old_task = self.instances[instance_id]['current_task']
            self.instances[instance_id]['current_task'] = None
            return {'status': 'ok', 'completed_task': old_task}
    
    def acquire_file_lock(self, instance_id: str, resource_path: str) -> Dict[str, Any]:
        """获取文件编辑锁（防多AI同时编辑同一文件）
        
        Args:
            instance_id: 请求实例
            resource_path: 文件路径
        
        Returns:
            锁结果（granted/queued/denied）
        """
        with self._lock:
            current_holder = self._file_locks.get(resource_path)
            
            if current_holder is None or current_holder == instance_id:
                # 无人持有或自己持有
                self._file_locks[resource_path] = instance_id
                return {'status': 'granted', 'path': resource_path}
            
            # 检查持有者是否在线
            holder_info = self.instances.get(current_holder)
            if holder_info and holder_info['status'] == 'offline':
                # 持有者已离线，强制接管
                self._file_locks[resource_path] = instance_id
                return {'status': 'granted', 'path': resource_path, 'note': 'force_takeover'}
            
            # 加入等待队列
            if resource_path not in self._file_queue:
                self._file_queue[resource_path] = []
            if instance_id not in self._file_queue[resource_path]:
                self._file_queue[resource_path].append(instance_id)
            
            queue_pos = self._file_queue[resource_path].index(instance_id) + 1
            return {
                'status': 'queued',
                'path': resource_path,
                'held_by': current_holder,
                'queue_position': queue_pos,
            }
    
    def release_file_lock(self, instance_id: str, resource_path: str) -> Dict[str, Any]:
        """释放文件编辑锁"""
        with self._lock:
            current_holder = self._file_locks.get(resource_path)
            if current_holder != instance_id:
                return {'status': 'not_holder'}
            
            # 检查等待队列
            waiters = self._file_queue.get(resource_path, [])
            if waiters:
                next_id = waiters.pop(0)
                self._file_locks[resource_path] = next_id
                return {'status': 'released', 'next_holder': next_id}
            else:
                del self._file_locks[resource_path]
                return {'status': 'released'}
    
    def get_status(self) -> Dict[str, Any]:
        """获取协调器完整状态"""
        self.check_timeouts()
        
        with self._lock:
            instances_list = []
            for iid, info in self.instances.items():
                instances_list.append({
                    'instance_id': iid,
                    'name': info['name'],
                    'ai_type': info['ai_type'],
                    'status': info['status'],
                    'current_task': info['current_task'],
                    'task_count': info['task_count'],
                    'heartbeat_age': round(time.time() - info['last_heartbeat'], 1),
                })
            
            online = sum(1 for i in self.instances.values() if i['status'] == 'online')
            offline = sum(1 for i in self.instances.values() if i['status'] == 'offline')
            busy = sum(1 for i in self.instances.values() if i['current_task'] is not None)
        
        return {
            'instances': instances_list,
            'summary': {
                'total': len(instances_list),
                'online': online,
                'offline': offline,
                'busy': busy,
                'idle': online - busy,
            },
            'file_locks': dict(self._file_locks),
            'uptime_seconds': round(time.time() - self._start_time, 1),
        }


def auto_manage_task(task_description: str):
    """便捷函数：自动管理任务"""
    architect = get_wild_architect()
    architect.auto_manage(task_description)


if __name__ == '__main__':
    # 测试野生架构师模式
    print("=" * 60)
    print("野生架构师模式测试")
    print("=" * 60)
    
    architect = get_wild_architect()
    
    # 测试1：自动激活
    architect.auto_manage("创建野生架构师模式配置界面")
    print(f"\n状态: {json.dumps(architect.get_status(), ensure_ascii=False, indent=2)}")
    
    # 测试2：应用特质
    context = {
        'task_description': '优化CFA启动协议',
        'document_version': '2.0',
        'code_version': '2.1'
    }
    result = architect.apply_traits(context)
    print(f"\n决策上下文: {json.dumps(result, ensure_ascii=False, indent=2)}")
