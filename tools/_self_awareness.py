#!/usr/bin/env python3
# encoding: utf-8
"""
_self_awareness.py - CFA Agent自我认知模块

功能：
1. 加载self_awareness.yaml配置
2. 提供should_alert()判断函数
3. 提供log_to_self_observation()专用日志通道
4. 实现扫描行为熔断机制

作者: 思雅 + 元宝
创建: 2026-06-01
"""

import os
import time
import json
import logging
from pathlib import Path
from typing import Dict, List, Optional

logger = logging.getLogger(__name__)


class SelfAwareness:
    """CFA Agent自我认知引擎"""
    
    def __init__(self, config_path: str = None):
        # 配置文件路径
        if config_path is None:
            _mydir = os.path.dirname(os.path.abspath(__file__))
            config_path = os.path.join(_mydir, '..', 'config', 'self_awareness.json')
        
        self.config_path = Path(config_path)
        self.config = None
        
        # 加载配置
        self._load_config()
        
        # 临时豁免表（熔断机制）
        self.temp_exempt = {}  # {feature_key: expire_time}
        
        # 告警计数器（熔断触发）
        self.alert_counter = {}  # {feature_key: [(timestamp, count), ...]}
        
        # 自我观察日志
        self.observation_logger = self._init_observation_logger()
        
        logger.info(f"SelfAwareness initialized ({self.config_path})")
    
    def _load_config(self):
        """加载自我认知配置（JSON格式，符合现有架构）"""
        try:
            if self.config_path.exists():
                with open(self.config_path, 'r', encoding='utf-8') as f:
                    self.config = json.load(f)
                logger.info(f"self_awareness.json loaded")
            else:
                logger.warning(f"self_awareness.json not found: {self.config_path}")
                self.config = {}
        except Exception as e:
            logger.error(f"Failed to load self_awareness.json: {e}")
            self.config = {}
    
    def reload(self):
        """运行时重载 self_awareness.json"""
        self._load_config()
        logger.info("SelfAwareness config reloaded")
        return True
    def _init_observation_logger(self) -> logging.Logger:
        """初始化自我观察日志"""
        log_file = "logs/self_observation.log"
        os.makedirs("logs", exist_ok=True)
        
        obs_logger = logging.getLogger('self_observation')
        obs_logger.setLevel(logging.DEBUG)
        
        # 避免重复添加handler
        if not obs_logger.handlers:
            handler = logging.FileHandler(log_file, encoding='utf-8')
            handler.setLevel(logging.DEBUG)
            formatter = logging.Formatter('%(asctime)s - %(message)s')
            handler.setFormatter(formatter)
            obs_logger.addHandler(handler)
        
        return obs_logger
    
    def should_alert(self, process_name: str, pid: int, port: int = None, 
                     alert_type: str = "port_scan") -> bool:
        """
        判断是否应该告警（应用自我认知规则）
        
        Args:
            process_name: 进程名
            pid: 进程ID
            port: 端口号（可选）
            alert_type: 告警类型（port_scan/baseline_drift等）
        
        Returns:
            True = 应该告警，False = 豁免
        """
        # 规则1：检查自身进程
        if self._is_self_process(process_name, pid):
            self._log_observation("自身进程豁免", process_name, pid, port)
            return False
        
        # 规则2：检查友军进程
        if self._is_friendly_process(process_name):
            self._log_observation("友军进程豁免", process_name, pid, port)
            return False
        
        # 规则3：检查端口豁免
        if port and self._is_exempt_port(port):
            self._log_observation("豁免端口", process_name, pid, port)
            return False
        
        # 规则4：检查临时豁免表（熔断机制）
        feature_key = f"{process_name}:{pid}"
        if self._is_temp_exempt(feature_key):
            self._log_observation("临时豁免（熔断）", process_name, pid, port)
            return False
        
        # 规则5：检查基线容忍窗口（仅针对进程数波动）
        if alert_type == "baseline_drift":
            if not self._check_baseline_drift(process_name, pid, port):
                self._log_observation("基线容忍窗口内", process_name, pid, port)
                return False
        
        # 其他情况：应该告警
        # 记录告警计数（用于熔断）
        self._record_alert(feature_key)
        
        return True
    
    def _is_self_process(self, process_name: str, pid: int) -> bool:
        """检查是否为CFA Agent自身进程"""
        self_identity = self.config.get('self_identity', {})
        
        # 进程名匹配
        patterns = self_identity.get('process_patterns', [])
        for pattern in patterns:
            if pattern.endswith('*'):
                # 通配符匹配（cfa_*）
                if process_name.startswith(pattern[:-1]):
                    return True
            else:
                if process_name == pattern:
                    return True
        
        # PID匹配（动态填充的CFA进程）
        exclude_pids = self.config.get('hard_protection', {}).get('exclude_pids', [])
        if str(pid) in exclude_pids or pid in exclude_pids:
            return True
        
        return False
    
    def _is_friendly_process(self, process_name: str) -> bool:
        """检查是否为友军进程"""
        friendly = self.config.get('environment_baseline', {}).get('friendly_processes', [])
        for proc in friendly:
            if process_name == proc.get('name'):
                return True
        return False
    
    def _is_exempt_port(self, port: int) -> bool:
        """检查端口是否在豁免列表"""
        hard_protection = self.config.get('hard_protection', {})
        exclude_ports = hard_protection.get('exclude_ports', [])
        
        # 格式：127.0.0.1:5555
        for ep in exclude_ports:
            if ':' in ep:
                _, p = ep.split(':')
                if int(p) == port:
                    return True
        
        # 管理端口
        management_ports = self.config.get('self_identity', {}).get('behavior_patterns', {}).get('management_ports', [])
        if port in management_ports:
            return True
        
        return False
    
    def _is_temp_exempt(self, feature_key: str) -> bool:
        """检查是否在临时豁免表中（熔断机制）"""
        now = time.time()
        if feature_key in self.temp_exempt:
            if now < self.temp_exempt[feature_key]:
                return True
            else:
                # 过期，删除
                del self.temp_exempt[feature_key]
        return False
    
    def _record_alert(self, feature_key: str):
        """记录告警计数（用于熔断触发）"""
        now = time.time()
        circuit_breaker = self.config.get('hard_protection', {}).get('circuit_breaker', {})
        threshold = circuit_breaker.get('threshold', 5)
        time_window = circuit_breaker.get('time_window', 60)
        ttl = circuit_breaker.get('ttl', 3600)
        
        # 初始化计数器
        if feature_key not in self.alert_counter:
            self.alert_counter[feature_key] = []
        
        # 添加当前告警
        self.alert_counter[feature_key].append(now)
        
        # 清理过期记录
        self.alert_counter[feature_key] = [
            t for t in self.alert_counter[feature_key]
            if now - t < time_window
        ]
        
        # 检查是否触发熔断
        if len(self.alert_counter[feature_key]) >= threshold:
            self.temp_exempt[feature_key] = now + ttl
            logger.warning(f"Circuit breaker triggered: {feature_key} (TTL={ttl}s)")
            self.alert_counter[feature_key] = []
    
    def _check_baseline_drift(self, process_name: str, pid: int, port: int = None) -> bool:
        """检查基线漂移是否超过容忍窗口"""
        baseline_config = self.config.get('environment_baseline', {}).get('process_count_baseline', {})
        
        tolerance_lower = baseline_config.get('tolerance_lower', 250)
        tolerance_upper = baseline_config.get('tolerance_upper', 350)
        
        # 这里需要获取当前进程数（由调用方传入）
        # 简化实现：如果port是进程数，则检查
        if port is not None:
            if tolerance_lower <= port <= tolerance_upper:
                return False  # 在容忍窗口内，不告警
        
        return True  # 超出窗口，需要告警
    
    def _log_observation(self, reason: str, process_name: str, pid: int, port: int = None):
        """记录到自我观察日志"""
        msg = f"[{reason}] process={process_name}, pid={pid}"
        if port:
            msg += f", port={port}"
        
        self.observation_logger.debug(msg)
    
    def get_stats(self) -> Dict:
        """获取自我认知模块状态"""
        return {
            "config_loaded": self.config is not None,
            "temp_exempt_count": len(self.temp_exempt),
            "alert_counter_count": len(self.alert_counter),
        }


# ============================================================
# 全局单例
# ============================================================

_self_awareness = None

def get_self_awareness() -> SelfAwareness:
    """获取全局SelfAwareness单例"""
    global _self_awareness
    if _self_awareness is None:
        _self_awareness = SelfAwareness()
    return _self_awareness
