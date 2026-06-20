# -*- coding: utf-8 -*-
"""
风控中间件 - RiskMiddleware
==========================
三层防护架构：
1. CooldownGuard   - K线根数冷却守卫（防抖与防重复）
2. CircuitBreaker - 连续亏损动态熔断（防上头与防死扛）
3. RiskMiddleware  - 统一风控中间件（解耦与统一）

配合未来函数防护的四层架构：
  K线数据层 → 信号计算层 → 共振计算层 → 风控中间件 → 前端展示
"""

from typing import Dict, List, Optional, Any
from datetime import datetime, timedelta
from logging import Logger


class CooldownGuard:
    """
    基于 K 线周期的冷却守卫
    ==========================
    核心功能：
    - 记录距离上次信号的 K 线根数
    - 只有冷却期满才允许新信号通过
    - 状态持久化到 IndicatorState
    
    用法：
    guard = CooldownGuard(cooldown_bars=5, logger=logger)
    guard.update()  # 每来一根新K线
    if guard.can_trigger():
        execute_trade(signal)
        guard.reset()
    """
    
    def __init__(self, cooldown_bars: int = 5, logger: Logger = None):
        self.cooldown_bars = cooldown_bars  # 冷却周期（K线根数）
        self.bars_since_signal = 999       # 初始化为极大值，初次可触发
        self.last_signal_bar_index = -1   # 上次信号的K线索引
        self.logger = logger
    
    def update(self, current_bar_index: int):
        """每来一根新K线，更新冷却状态"""
        if current_bar_index > self.last_signal_bar_index:
            self.bars_since_signal = current_bar_index - self.last_signal_bar_index
        else:
            self.bars_since_signal += 1
    
    def can_trigger(self, current_bar_index: int = None) -> bool:
        """判断是否可以通过冷却检查"""
        if self.bars_since_signal >= self.cooldown_bars:
            return True
        if self.logger:
            self.logger.info("CooldownGuard: blocked (bars_since=%d < cooldown=%d)",
                           self.bars_since_signal, self.cooldown_bars)
        return False
    
    def reset(self, current_bar_index: int = None):
        """触发信号后，重置冷却计数器"""
        self.bars_since_signal = 0
        if current_bar_index is not None:
            self.last_signal_bar_index = current_bar_index
    
    def to_dict(self) -> Dict:
        """序列化为字典（用于持久化）"""
        return {
            "cooldown_bars": self.cooldown_bars,
            "bars_since_signal": self.bars_since_signal,
            "last_signal_bar_index": self.last_signal_bar_index,
        }
    
    @classmethod
    def from_dict(cls, data: Dict, logger: Logger = None) -> 'CooldownGuard':
        """从字典恢复状态"""
        guard = cls(cooldown_bars=data.get("cooldown_bars", 5), logger=logger)
        guard.bars_since_signal = data.get("bars_since_signal", 999)
        guard.last_signal_bar_index = data.get("last_signal_bar_index", -1)
        return guard


class CircuitBreaker:
    """
    连续亏损动态熔断器
    =====================
    核心功能：
    - 监控连续亏损次数
    - 连续亏损达标后触发熔断
    - 熔断期间禁止开新仓
    - 自动恢复机制
    
    用法：
    breaker = CircuitBreaker(max_losses=2, freeze_duration=3600, logger=logger)
    
    # 平仓后调用
    breaker.on_trade_closed(profit)
    
    # 信号执行前检查
    if not breaker.is_frozen():
        execute_trade(signal)
    """
    
    def __init__(self, max_consecutive_losses: int = 2, 
                 freeze_duration: int = 4 * 3600,  # 默认4小时
                 logger: Logger = None):
        self.max_consecutive_losses = max_consecutive_losses  # 最大连续亏损次数
        self.freeze_duration = freeze_duration              # 熔断时长（秒）
        self.consecutive_losses = 0                         # 当前连续亏损次数
        self.freeze_until = 0.0                             # 熔断截止时间戳
        self.total_losses = 0                              # 累计亏损次数
        self.total_trades = 0                               # 累计交易次数
        self.logger = logger
    
    def on_trade_closed(self, profit: float, timestamp: float = None):
        """
        每笔交易平仓后调用
        =================
        profit > 0: 盈利，亏损计数清零
        profit <= 0: 亏损，累计连续亏损次数
        """
        self.total_trades += 1
        
        if profit > 0:
            # 盈利：亏损计数清零
            if self.consecutive_losses > 0 and self.logger:
                self.logger.info("CircuitBreaker: profit=%.2f, losses reset (%d -> 0)",
                               profit, self.consecutive_losses)
            self.consecutive_losses = 0
        else:
            # 亏损：累计连续亏损
            self.consecutive_losses += 1
            self.total_losses += 1
            
            # 连续亏损达标，触发熔断
            if self.consecutive_losses >= self.max_consecutive_losses:
                self.freeze_until = (timestamp or datetime.now().timestamp()) + self.freeze_duration
                if self.logger:
                    self.logger.warning("CircuitBreaker: TRIGGERED! %d consecutive losses, frozen until %s",
                                     self.consecutive_losses,
                                     datetime.fromtimestamp(self.freeze_until).strftime("%Y-%m-%d %H:%M:%S"))
    
    def is_frozen(self, timestamp: float = None) -> bool:
        """
        判断当前是否处于熔断期
        ========================
        返回 True = 冻结中，禁止开仓
        """
        now = timestamp or datetime.now().timestamp()
        if now < self.freeze_until:
            remaining = self.freeze_until - now
            if self.logger and remaining > 0:
                self.logger.info("CircuitBreaker: frozen (%.1f seconds remaining)", remaining)
            return True
        else:
            # 熔断时间已过，自动恢复
            if self.consecutive_losses > 0:
                if self.logger:
                    self.logger.info("CircuitBreaker: auto-recovered from frozen state")
                self.consecutive_losses = 0
            return False
    
    def get_status(self) -> Dict:
        """获取熔断器状态"""
        return {
            "consecutive_losses": self.consecutive_losses,
            "total_losses": self.total_losses,
            "total_trades": self.total_trades,
            "win_rate": (self.total_trades - self.total_losses) / max(self.total_trades, 1),
            "is_frozen": self.is_frozen(),
            "freeze_until": datetime.fromtimestamp(self.freeze_until).strftime("%Y-%m-%d %H:%M:%S") if self.freeze_until > 0 else None,
        }
    
    def to_dict(self) -> Dict:
        """序列化为字典（用于持久化）"""
        return {
            "max_consecutive_losses": self.max_consecutive_losses,
            "freeze_duration": self.freeze_duration,
            "consecutive_losses": self.consecutive_losses,
            "freeze_until": self.freeze_until,
            "total_losses": self.total_losses,
            "total_trades": self.total_trades,
        }
    
    @classmethod
    def from_dict(cls, data: Dict, logger: Logger = None) -> 'CircuitBreaker':
        """从字典恢复状态"""
        breaker = cls(
            max_consecutive_losses=data.get("max_consecutive_losses", 2),
            freeze_duration=data.get("freeze_duration", 4 * 3600),
            logger=logger
        )
        breaker.consecutive_losses = data.get("consecutive_losses", 0)
        breaker.freeze_until = data.get("freeze_until", 0.0)
        breaker.total_losses = data.get("total_losses", 0)
        breaker.total_trades = data.get("total_trades", 0)
        return breaker


class RiskMiddleware:
    """
    统一风控中间件
    ================
    组合多个风控组件，统一过滤原始信号
    
    架构流向：
    原始信号 → CooldownGuard → CircuitBreaker → 最终可执行信号
    
    特性：
    - 解耦：策略层只负责生产原始信号，不关心冷却/熔断
    - 统一：所有信号必须经过风控中间件过滤
    - 可配置：不同标的/策略可配置不同的冷却参数
    - 可持久化：状态保存到 IndicatorState
    """
    
    def __init__(self, 
                 cooldown_bars: int = 5,
                 max_consecutive_losses: int = 2,
                 freeze_duration: int = 4 * 3600,
                 logger: Logger = None):
        self.logger = logger
        
        # 冷却守卫（可按周期配置）
        self.cooldown_guard = CooldownGuard(cooldown_bars=cooldown_bars, logger=logger)
        
        # 熔断器
        self.circuit_breaker = CircuitBreaker(
            max_consecutive_losses=max_consecutive_losses,
            freeze_duration=freeze_duration,
            logger=logger
        )
        
        # 统计数据
        self.total_blocked_by_cooldown = 0
        self.total_blocked_by_breaker = 0
        self.total_passed = 0
    
    def update(self, current_bar_index: int):
        """每来一根新K线，更新冷却状态"""
        self.cooldown_guard.update(current_bar_index)
    
    def check(self, signal: Dict, current_bar_index: int = None) -> tuple[bool, str]:
        """
        检查信号是否可以通过风控
        ==========================
        返回: (can_pass, reason)
            - can_pass=True: 信号可通过
            - can_pass=False: 信号被拦截，reason 说明原因
        """
        if signal is None:
            return False, "signal is None"
        
        # 1. 检查冷却守卫
        if current_bar_index is not None and not self.cooldown_guard.can_trigger(current_bar_index):
            self.total_blocked_by_cooldown += 1
            reason = f"cooldown ({self.cooldown_guard.bars_since_signal}/{self.cooldown_guard.cooldown_bars} bars)"
            if self.logger:
                self.logger.info("RiskMiddleware: blocked by cooldown - %s", reason)
            return False, reason
        
        # 2. 检查熔断器
        if self.circuit_breaker.is_frozen():
            self.total_blocked_by_breaker += 1
            status = self.circuit_breaker.get_status()
            reason = f"circuit_breaker (consecutive_losses={status['consecutive_losses']})"
            if self.logger:
                self.logger.warning("RiskMiddleware: blocked by circuit_breaker - %s", reason)
            return False, reason
        
        # 3. 信号通过
        self.total_passed += 1
        return True, "passed"
    
    def on_signal_triggered(self, signal: Dict, current_bar_index: int = None):
        """信号触发后，重置冷却"""
        self.cooldown_guard.reset(current_bar_index)
        if self.logger:
            self.logger.info("RiskMiddleware: signal triggered, cooldown reset")
    
    def on_trade_closed(self, profit: float):
        """交易平仓后，通知熔断器"""
        self.circuit_breaker.on_trade_closed(profit)
    
    def get_status(self) -> Dict:
        """获取风控中间件状态"""
        return {
            "cooldown": {
                "cooldown_bars": self.cooldown_guard.cooldown_bars,
                "bars_since_signal": self.cooldown_guard.bars_since_signal,
            },
            "circuit_breaker": self.circuit_breaker.get_status(),
            "statistics": {
                "total_blocked_by_cooldown": self.total_blocked_by_cooldown,
                "total_blocked_by_breaker": self.total_blocked_by_breaker,
                "total_passed": self.total_passed,
            }
        }
    
    def to_dict(self) -> Dict:
        """序列化为字典（用于持久化）"""
        return {
            "cooldown_guard": self.cooldown_guard.to_dict(),
            "circuit_breaker": self.circuit_breaker.to_dict(),
            "statistics": {
                "total_blocked_by_cooldown": self.total_blocked_by_cooldown,
                "total_blocked_by_breaker": self.total_blocked_by_breaker,
                "total_passed": self.total_passed,
            }
        }
    
    @classmethod
    def from_dict(cls, data: Dict, logger: Logger = None) -> 'RiskMiddleware':
        """从字典恢复状态"""
        middleware = cls(logger=logger)
        
        if "cooldown_guard" in data:
            middleware.cooldown_guard = CooldownGuard.from_dict(data["cooldown_guard"], logger)
        
        if "circuit_breaker" in data:
            middleware.circuit_breaker = CircuitBreaker.from_dict(data["circuit_breaker"], logger)
        
        if "statistics" in data:
            middleware.total_blocked_by_cooldown = data["statistics"].get("total_blocked_by_cooldown", 0)
            middleware.total_blocked_by_breaker = data["statistics"].get("total_blocked_by_breaker", 0)
            middleware.total_passed = data["statistics"].get("total_passed", 0)
        
        return middleware
