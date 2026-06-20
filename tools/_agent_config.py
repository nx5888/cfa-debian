#!/usr/bin/env python3
# encoding: utf-8
"""
_agent_config.py — CFA Agent 统一配置管理器 (P4.5)
===================================================
热更新所有可调参数，无需重启Agent。

管理的配置域:
  1. 模式匹配调参 (TUNING_CONFIG) — 时间衰减/评分公式
  2. 信号验证阈值 (HIGH/MEDIUM/权重)
  3. 事件总线策略 (storm_policy)
  4. 故障隔离参数 (timeout_ms)
  5. 反馈速率限制

用法:
  from _agent_config import AgentConfigManager
  mgr = AgentConfigManager()
  
  # 热更新
  mgr.apply({
      "tuning": {"time_decay_halflife_days": 14.0},
      "validator": {"high_threshold": 0.75},
  })
  
  # 从文件加载
  mgr.reload_from_file()
  
  # 获取当前完整配置
  current = mgr.get_all()
  
  # 保存到文件
  mgr.save()

作者: 思雅
创建: 2026-05-31
"""
from __future__ import annotations

import os
import sys
import json
import time
import logging
import threading
from pathlib import Path
from typing import Optional, Dict, Any

# ═══ CFA 依赖自举 ═══
_mydir = os.path.dirname(os.path.abspath(__file__))
_boot = os.path.join(_mydir, '..', 'deps_tools', '_bootstrap.py')
if os.path.exists(_boot):
    exec(open(_boot, encoding='utf-8').read())
# ══════════════════════════════════════════════════════════════════════

logger = logging.getLogger(__name__)

# 配置文件路径
CONFIG_FILE = Path(__file__).parent.parent / "_cache" / "agent_config.json"

# ============================================================
# 默认配置
# ============================================================

DEFAULT_CONFIG = {
    # 模式匹配调参
    "tuning": {
        "time_decay_enabled": True,
        "time_decay_halflife_days": 7.0,
        "time_decay_min_weight": 0.1,
        "pnl_bonus_enabled": True,
        "pnl_bonus_weight": 0.2,
        "pnl_cap": 5.0,
        "similarity_power": 1.0,
    },
    
    # 信号验证阈值
    "validator": {
        "high_threshold": 0.8,
        "medium_threshold": 0.5,
        "weights_full": {"history": 0.4, "fcg": 0.3, "market": 0.3},
        "weights_no_market": {"history": 0.6, "fcg": 0.4},
        "time_decay_horizon": 3600,
        "time_decay_min": 0.5,
    },
    
    # 事件总线
    "event_bus": {
        "storm_policy": "AUTO",  # AUTO / EXEMPT / DROP
    },
    
    # 故障隔离
    "fault_isolation": {
        "timeout_ms": 50,
        "max_workers": 8,
    },
    
    # 反馈速率
    "feedback": {
        "record_outcome_max_per_min": 60,
    },
}


class AgentConfigManager:
    """CFA Agent 统一配置管理器
    
    特性:
    - 热更新: apply() 即时生效，无需重启
    - 持久化: save()/reload_from_file() 读写JSON文件
    - 原子性: 单个配置域失败不影响其他域
    - 审计: 每次变更记录到 history
    """
    
    def __init__(self, config_file: Optional[Path] = None):
        self._config_file = config_file or CONFIG_FILE
        self._config = _deep_copy(DEFAULT_CONFIG)
        self._lock = threading.Lock()
        self._history = []  # 变更历史
        
        # 尝试从文件加载
        if self._config_file.exists():
            self.reload_from_file()
    
    def apply(self, updates: Dict[str, Any]) -> Dict[str, Any]:
        """应用配置更新（热更新）
        
        Args:
            updates: 嵌套字典，键为配置域，值为该域的配置项
            
        Returns:
            {"applied": [...], "failed": [...], "config": {...}}
        """
        applied = []
        failed = []
        
        with self._lock:
            for domain, values in updates.items():
                if domain not in self._config:
                    failed.append(f"unknown_domain: {domain}")
                    continue
                
                if not isinstance(values, dict):
                    failed.append(f"invalid_format: {domain} (expected dict)")
                    continue
                
                try:
                    self._config[domain].update(values)
                    applied.append(domain)
                    self._dispatch(domain)
                except Exception as e:
                    failed.append(f"{domain}: {e}")
            
            # 记录变更
            self._history.append({
                "ts": time.time(),
                "updates": updates,
                "applied": applied,
                "failed": failed,
            })
        
        return {
            "applied": applied,
            "failed": failed,
            "config": self.get_all(),
        }
    
    def _dispatch(self, domain: str):
        """将配置变更分发到对应模块"""
        if domain == "tuning":
            try:
                from _pattern_matcher import reload_tuning_config
                reload_tuning_config(self._config["tuning"])
                logger.info("tuning config dispatched to _pattern_matcher")
            except ImportError:
                pass  # 模块未加载，跳过
        
        elif domain == "validator":
            try:
                import _signal_validator as sv
                v = self._config["validator"]
                if "high_threshold" in v:
                    sv.HIGH_THRESHOLD = v["high_threshold"]
                if "medium_threshold" in v:
                    sv.MEDIUM_THRESHOLD = v["medium_threshold"]
                if "weights_full" in v:
                    sv.WEIGHTS_FULL = v["weights_full"]
                if "weights_no_market" in v:
                    sv.WEIGHTS_NO_MARKET = v["weights_no_market"]
                if "time_decay_horizon" in v:
                    sv.TIME_DECAY_HORIZON = v["time_decay_horizon"]
                if "time_decay_min" in v:
                    sv.TIME_DECAY_MIN = v["time_decay_min"]
                logger.info("validator config dispatched to _signal_validator")
            except ImportError:
                pass
        
        elif domain == "event_bus":
            try:
                from _event_bus import set_storm_policy
                policy = self._config["event_bus"].get("storm_policy", "AUTO")
                set_storm_policy(policy, reason="config_hot_reload")
                logger.info(f"storm_policy dispatched: {policy}")
            except (ImportError, Exception):
                pass
        
        elif domain == "fault_isolation":
            # FaultIsolator参数在实例化时读取，运行时变更需要重建实例
            logger.info("fault_isolation config updated (applies to new isolators)")
        
        elif domain == "feedback":
            try:
                import _pattern_matcher as pm
                rate = self._config["feedback"].get("record_outcome_max_per_min", 60)
                pm.RECORD_OUTCOME_MAX_PER_MIN = rate
                logger.info(f"feedback rate dispatched: {rate}/min")
            except (ImportError, AttributeError):
                pass
    
    def get_all(self) -> Dict[str, Any]:
        """获取当前完整配置"""
        with self._lock:
            return _deep_copy(self._config)
    
    def get_domain(self, domain: str) -> Optional[Dict[str, Any]]:
        """获取指定域的配置"""
        with self._lock:
            return _deep_copy(self._config.get(domain, {}))
    
    def save(self) -> bool:
        """保存当前配置到文件"""
        try:
            self._config_file.parent.mkdir(parents=True, exist_ok=True)
            with open(self._config_file, 'w', encoding='utf-8') as f:
                json.dump(self._config, f, indent=2, ensure_ascii=False)
            logger.info(f"Config saved to {self._config_file}")
            return True
        except Exception as e:
            logger.error(f"Failed to save config: {e}")
            return False
    
    def reload_from_file(self) -> bool:
        """从文件重新加载配置（热更新）"""
        try:
            if not self._config_file.exists():
                logger.info("No config file found, using defaults")
                return False
            
            with open(self._config_file, 'r', encoding='utf-8') as f:
                file_config = json.load(f)
            
            # 合并（文件配置覆盖默认值）
            with self._lock:
                for domain, values in file_config.items():
                    if domain in self._config and isinstance(values, dict):
                        self._config[domain].update(values)
                
                # 分发所有域
                for domain in self._config:
                    self._dispatch(domain)
            
            logger.info(f"Config reloaded from {self._config_file}")
            return True
        except Exception as e:
            logger.error(f"Failed to reload config: {e}")
            return False
    
    def reset(self) -> Dict[str, Any]:
        """恢复所有默认配置"""
        with self._lock:
            self._config = _deep_copy(DEFAULT_CONFIG)
            for domain in self._config:
                self._dispatch(domain)
        
        self._history.append({
            "ts": time.time(),
            "action": "reset",
        })
        
        return self.get_all()
    
    def get_history(self, limit: int = 20) -> list:
        """获取变更历史"""
        with self._lock:
            return list(self._history[-limit:])


def _deep_copy(obj):
    """简单深拷贝（仅处理dict/list/primitive）"""
    if isinstance(obj, dict):
        return {k: _deep_copy(v) for k, v in obj.items()}
    elif isinstance(obj, list):
        return [_deep_copy(v) for v in obj]
    return obj


# ============================================================
# 全局单例
# ============================================================

_manager = None

def get_config_manager() -> AgentConfigManager:
    """获取全局配置管理器单例"""
    global _manager
    if _manager is None:
        _manager = AgentConfigManager()
    return _manager


# ============================================================
# 单元测试
# ============================================================

def _run_tests():
    passed = 0
    failed = 0
    
    def check(name, condition, detail=""):
        nonlocal passed, failed
        if condition:
            passed += 1
            print(f"  [PASS] {name}")
        else:
            failed += 1
            print(f"  [FAIL] {name} — {detail}")
    
    print("=" * 60)
    print("_agent_config.py 单元测试")
    print("=" * 60)
    
    # --- 基础功能 ---
    print("\n--- 基础功能 ---")
    
    mgr = AgentConfigManager(config_file=Path("_cache/_test_agent_config.json"))
    
    cfg = mgr.get_all()
    check("默认配置完整", "tuning" in cfg and "validator" in cfg)
    check("tuning默认值", cfg["tuning"]["time_decay_halflife_days"] == 7.0)
    check("validator默认值", cfg["validator"]["high_threshold"] == 0.8)
    
    # --- 热更新 ---
    print("\n--- 热更新 ---")
    
    result = mgr.apply({"tuning": {"time_decay_halflife_days": 14.0}})
    check("热更新成功", "tuning" in result["applied"])
    check("配置已变更", mgr.get_domain("tuning")["time_decay_halflife_days"] == 14.0)
    check("其他域不变", mgr.get_domain("validator")["high_threshold"] == 0.8)
    
    result2 = mgr.apply({
        "validator": {"high_threshold": 0.75, "medium_threshold": 0.4},
        "tuning": {"pnl_bonus_weight": 0.3},
    })
    check("多域更新", len(result2["applied"]) == 2)
    check("validator更新", mgr.get_domain("validator")["high_threshold"] == 0.75)
    check("tuning更新", mgr.get_domain("tuning")["pnl_bonus_weight"] == 0.3)
    
    # --- 错误处理 ---
    print("\n--- 错误处理 ---")
    
    result3 = mgr.apply({"nonexistent": {"key": "val"}})
    check("未知域拒绝", len(result3["failed"]) > 0)
    check("有效域不受影响", mgr.get_domain("tuning")["pnl_bonus_weight"] == 0.3)
    
    # --- 持久化 ---
    print("\n--- 持久化 ---")
    
    saved = mgr.save()
    check("保存成功", saved)
    
    # 重建实例，从文件加载
    mgr2 = AgentConfigManager(config_file=Path("_cache/_test_agent_config.json"))
    check("文件加载", mgr2.get_domain("validator")["high_threshold"] == 0.75)
    check("跨实例持久化", mgr2.get_domain("tuning")["pnl_bonus_weight"] == 0.3)
    
    # --- 重置 ---
    print("\n--- 重置 ---")
    
    mgr.reset()
    check("重置tuning", mgr.get_domain("tuning")["time_decay_halflife_days"] == 7.0)
    check("重置validator", mgr.get_domain("validator")["high_threshold"] == 0.8)
    
    # --- 变更历史 ---
    print("\n--- 变更历史 ---")
    
    history = mgr.get_history()
    check("历史有记录", len(history) >= 3)
    check("含reset记录", any(h.get("action") == "reset" for h in history))
    
    # 清理
    test_file = Path("_cache/_test_agent_config.json")
    if test_file.exists():
        test_file.unlink()
    
    # --- 全局单例 ---
    print("\n--- 全局单例 ---")
    
    gm1 = get_config_manager()
    gm2 = get_config_manager()
    check("单例一致", gm1 is gm2)
    
    print(f"\n{'=' * 60}")
    print(f"结果: {passed}/{passed + failed} PASS")
    print(f"{'=' * 60}")
    
    return failed == 0


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    success = _run_tests()
    sys.exit(0 if success else 1)
