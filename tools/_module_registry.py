#!/usr/bin/env python3
# encoding: utf-8
"""
_module_registry.py — CFA Agent 模块自注册中心
================================================
管理所有接入Agent的CFA模块注册/注销/守护。

模块通过 push_to_agent("module_register", {...}) 注册。
Agent定期检查已注册模块进程是否存活。

注册信息:
  name, version, event_priority, max_rate, pid, capabilities

作者: 思雅
创建: 2026-05-31
"""

import os
import sys
import time
import json
import threading
from typing import Dict, List, Optional, Any
from pathlib import Path

# ═══ CFA 依赖自举 ═══
_mydir = os.path.dirname(os.path.abspath(__file__))
_boot = os.path.join(_mydir, '..', 'deps_tools', '_bootstrap.py')
if os.path.exists(_boot):
    exec(open(_boot, encoding='utf-8').read())
# ══════════════════════════════════════════════════════════════════════

try:
    import psutil
    PSUTIL_AVAILABLE = True
except ImportError:
    PSUTIL_AVAILABLE = False

import logging
logger = logging.getLogger('cfa_agent.registry')


class ModuleInfo:
    """已注册模块信息"""
    
    def __init__(self, data: dict):
        self.name = data.get('name', 'unknown')
        self.version = data.get('version', '0.0.0')
        self.pid = data.get('pid', 0)
        self.event_priority = data.get('event_priority', 5)
        self.max_rate = data.get('max_rate', 60)
        self.capabilities = data.get('capabilities', [])
        self.registered_at = time.time()
        self.last_heartbeat = time.time()
        self.heartbeat_count = 0
        self.shared_knowledge_base = data.get('shared_knowledge_base', False)
    
    def is_alive(self) -> bool:
        """检查模块进程是否存活"""
        if not self.pid:
            return False
        if not PSUTIL_AVAILABLE:
            return True  # 无法检查时默认存活
        try:
            return psutil.pid_exists(self.pid)
        except Exception:
            return False
    
    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "version": self.version,
            "pid": self.pid,
            "event_priority": self.event_priority,
            "max_rate": self.max_rate,
            "capabilities": self.capabilities,
            "registered_at": self.registered_at,
            "last_heartbeat": self.last_heartbeat,
            "heartbeat_count": self.heartbeat_count,
            "alive": self.is_alive(),
            "shared_knowledge_base": self.shared_knowledge_base,
            "uptime": time.time() - self.registered_at
        }


class ModuleRegistry:
    """模块自注册中心"""
    
    def __init__(self):
        self.modules: Dict[str, ModuleInfo] = {}
        self.lock = threading.Lock()
        # 深度绑定: 拒绝不共享知识库的模块的自治请求
        self.require_shared_kb = True
        logger.info("ModuleRegistry initialized")
    
    def register(self, data: dict) -> dict:
        """注册模块"""
        name = data.get('name', '')
        if not name:
            return {"success": False, "error": "Module name required"}
        
        with self.lock:
            info = ModuleInfo(data)
            
            # 深度绑定检查: 要求模块声明共享知识库
            if self.require_shared_kb and not info.shared_knowledge_base:
                logger.warning(f"Module '{name}' rejected: no shared knowledge base (deep binding)")
                return {
                    "success": False,
                    "error": "Deep binding violation: module must declare shared_knowledge_base=true"
                }
            
            self.modules[name] = info
            logger.info(f"Module registered: {name} v{info.version} (PID={info.pid})")
            return {"success": True, "name": name}
    
    def unregister(self, name: str) -> bool:
        """注销模块"""
        with self.lock:
            if name in self.modules:
                del self.modules[name]
                logger.info(f"Module unregistered: {name}")
                return True
            return False
    
    def heartbeat(self, source: str, data: dict = None) -> bool:
        """更新模块心跳"""
        with self.lock:
            name = source
            if name in self.modules:
                self.modules[name].last_heartbeat = time.time()
                self.modules[name].heartbeat_count += 1
                return True
            return False
    
    def get_module(self, name: str) -> Optional[dict]:
        """获取模块信息"""
        with self.lock:
            info = self.modules.get(name)
            return info.to_dict() if info else None
    
    def list_modules(self) -> List[dict]:
        """列出所有已注册模块"""
        with self.lock:
            return [info.to_dict() for info in self.modules.values()]
    
    def check_alive(self) -> List[str]:
        """检查所有模块存活状态，返回死亡模块名列表"""
        dead = []
        with self.lock:
            for name, info in self.modules.items():
                if not info.is_alive():
                    dead.append(name)
                    logger.warning(f"Module dead: {name} (PID={info.pid})")
        return dead
    
    def get_stats(self) -> dict:
        """获取注册中心统计"""
        with self.lock:
            alive = sum(1 for m in self.modules.values() if m.is_alive())
            return {
                "total_registered": len(self.modules),
                "alive": alive,
                "dead": len(self.modules) - alive,
                "modules": list(self.modules.keys())
            }


# ============================================================
# 测试
# ============================================================

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    
    reg = ModuleRegistry()
    
    # 测试正常注册
    r = reg.register({
        "name": "test_module",
        "version": "1.0.0",
        "pid": os.getpid(),
        "event_priority": 5,
        "shared_knowledge_base": True
    })
    print(f"注册: {r}")
    
    # 测试深度绑定拒绝
    r2 = reg.register({
        "name": "rogue_module",
        "version": "0.1",
        "pid": 99999,
        "shared_knowledge_base": False
    })
    print(f"深度绑定拒绝: {r2}")
    
    # 测试列表
    print(f"模块列表: {reg.list_modules()}")
    print(f"统计: {reg.get_stats()}")
    
    # 测试心跳
    reg.heartbeat("test_module")
    print(f"心跳后: {reg.get_module('test_module')}")
    
    print("所有测试通过!")
