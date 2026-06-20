#!/usr/bin/env python3
# encoding: utf-8
"""
_event_bus.py — CFA Agent 事件总线客户端
==========================================
任何模块一行调用 push_to_agent() 即可向Agent推送事件。

事件格式:
  {"type": str, "data": dict, "priority": int(1-10), "source": str, "timestamp": float}

优先级定义:
  1-3:  低优先级 (状态更新、日志)
  4-6:  中优先级 (告警、文件变更)
  7-10: 高优先级 (崩溃、安全事件)

背压机制:
  - 令牌桶限流: 每个source每分钟max_events条
  - 超限丢弃低优先级事件，保留计数器
  - 超限自动切换"隔离巡检模式"标记

用法:
  from _event_bus import push_to_agent
  push_to_agent("health_alert", {"cpu": 95}, priority=7)

作者: 思雅
创建: 2026-05-31
"""

import os
import sys
import time
import json
import threading
import logging
from enum import Enum
from collections import defaultdict
from pathlib import Path
from typing import Optional, Dict, Any

# ═══ CFA 依赖自举 ═══
_mydir = os.path.dirname(os.path.abspath(__file__))
_boot = os.path.join(_mydir, '..', 'deps_tools', '_bootstrap.py')
if os.path.exists(_boot):
    exec(open(_boot, encoding='utf-8').read())
# ══════════════════════════════════════════════════════════════════════

try:
    import zmq
    ZMQ_AVAILABLE = True
except ImportError:
    ZMQ_AVAILABLE = False

# ============================================================
# 配置
# ============================================================

# ZeroMQ事件总线地址 (Agent PULL socket)
if sys.platform == "win32":
    EVENT_BUS_ADDR = "tcp://127.0.0.1:5558"
else:
    EVENT_BUS_ADDR = "ipc:///tmp/cfa_agent_pull"

# 令牌桶配置: 每source每分钟最大事件数
DEFAULT_MAX_EVENTS_PER_MIN = 60
# 高优先级阈值: >= 此值的事件不被丢弃
HIGH_PRIORITY_THRESHOLD = 7

# ============================================================
# 风暴高优先级策略（三态枚举，备忘录#4决议）
# ============================================================

class StormHighPriorityPolicy(Enum):
    """storm_mode下高优先级事件处理策略
    
    EXEMPT:           高优先级(>=7)豁免风暴丢弃，始终放行
    DROP_WITH_SUMMARY: 统一丢弃，但生成“被丢弃HIGH信号摘要”
    AUTO:             根据系统负载自动选择 (CPU<70%且MEM<80%时EXEMPT，否则DROP)
    """
    EXEMPT = "exempt"
    DROP_WITH_SUMMARY = "drop_with_summary"
    AUTO = "auto"

# AUTO模式阈值（由BaselineLearner基线派生，可配置）
AUTO_THRESHOLDS = {
    "cpu_exempt_below": 70,   # CPU<70% → EXEMPT
    "cpu_drop_above": 90,     # CPU>90% → DROP
    "mem_exempt_below": 80,   # MEM<80% → EXEMPT
    "mem_drop_above": 90,     # MEM>90% → DROP
}

_logger = logging.getLogger('cfa_agent.event_bus')

# ============================================================
# 令牌桶限流器
# ============================================================

class TokenBucket:
    """令牌桶限流器（线程安全）
    
    增强: 事件风暴检测 + 丢弃事件摘要
    - storm_mode: 当速率超过正常值10倍时激活
    - storm_mode下: 全部丢弃，每10秒生成摘要元事件
    """
    
    # 风暴检测: 速率超过正常值的N倍
    STORM_MULTIPLIER = 10
    # 风暴摘要生成间隔（秒）
    STORM_SUMMARY_INTERVAL = 10.0
    
    def __init__(self, max_events_per_min: int = DEFAULT_MAX_EVENTS_PER_MIN):
        self.max_events = max_events_per_min
        self.tokens = float(max_events_per_min)
        self.last_refill = time.time()
        self.lock = threading.Lock()
        
        # 统计计数器 (即使丢弃也记录)
        self.total_sent = 0
        self.total_dropped = 0
        self.dropped_by_type: Dict[str, int] = defaultdict(int)
        # 隔离巡检模式标记
        self.isolated = False
        
        # === 事件风暴增强 ===
        # 风暴模式标记
        self.storm_mode = False
        self.storm_start_time: float = 0
        self.storm_dropped_count = 0
        self.storm_dropped_by_type: Dict[str, int] = defaultdict(int)
        # 风暴期间高优先级被丢弃计数（DROP_WITH_SUMMARY策略下）
        self._storm_high_dropped: int = 0
        # 风暴摘要上次生成时间
        self.last_storm_summary: float = 0
        # 速率跟踪（滑动窗口）
        self._rate_window_start: float = time.time()
        self._rate_window_count: int = 0
        # 历史平均速率（用于风暴检测）
        self._avg_rate: float = max_events_per_min / 60.0  # events/sec
        # 风暴摘要缓存（供自愈决策器读取）
        self._pending_storm_summary: Optional[dict] = None
    
    def _refill(self):
        """补充令牌 + 更新速率跟踪"""
        now = time.time()
        elapsed = now - self.last_refill
        # 每分钟补充 max_events 个令牌
        self.tokens = min(self.max_events, self.tokens + elapsed * (self.max_events / 60.0))
        self.last_refill = now
        
        # 速率滑动窗口更新（每10秒计算一次平均速率）
        self._rate_window_count += 1
        window_elapsed = now - self._rate_window_start
        if window_elapsed >= 10.0:
            current_rate = self._rate_window_count / window_elapsed
            # EMA平滑
            alpha = 0.3
            self._avg_rate = alpha * current_rate + (1 - alpha) * self._avg_rate
            self._rate_window_start = now
            self._rate_window_count = 0
    
    def _check_storm(self, now: float) -> bool:
        """检测是否进入/退出风暴模式"""
        normal_rate = self.max_events / 60.0
        threshold = normal_rate * self.STORM_MULTIPLIER
        
        if not self.storm_mode:
            # 检测是否应进入风暴模式
            if self._avg_rate > threshold and self._avg_rate > 0:
                self.storm_mode = True
                self.storm_start_time = now
                self.storm_dropped_count = 0
                self.storm_dropped_by_type.clear()
                self.last_storm_summary = now
                return True
        else:
            # 风暴模式中: 速率恢复正常则退出
            if self._avg_rate < normal_rate * 2:
                self.storm_mode = False
                return False
        return self.storm_mode
    
    def dropped_event_summary(self) -> Optional[dict]:
        """
        返回被丢弃事件的摘要（供自愈决策器读取）
        
        Returns:
            摘要dict 或 None（无风暴/未到摘要间隔）
        """
        with self.lock:
            # 检查是否有待返回的摘要
            if self._pending_storm_summary:
                summary = self._pending_storm_summary
                self._pending_storm_summary = None
                return summary
            return None
    
    def _maybe_generate_storm_summary(self, now: float):
        """风暴模式下定期生成摘要元事件"""
        if not self.storm_mode:
            return
        
        if now - self.last_storm_summary >= self.STORM_SUMMARY_INTERVAL:
            self._pending_storm_summary = {
                "type": "storm_summary",
                "source": "event_bus",
                "data": {
                    "storm_active": True,
                    "storm_duration_s": now - self.storm_start_time,
                    "dropped_count": self.storm_dropped_count,
                    "dropped_by_type": dict(self.storm_dropped_by_type),
                    "high_priority_dropped": self._storm_high_dropped,
                    "current_policy": _get_effective_policy().value,
                    "current_rate": round(self._avg_rate, 2),
                    "normal_rate": round(self.max_events / 60.0, 2)
                },
                "priority": 6,
                "timestamp": now
            }
            self.last_storm_summary = now
    
    def try_acquire(self, event_type: str, priority: int) -> bool:
        """尝试获取令牌，返回是否允许发送"""
        with self.lock:
            self._refill()
            self.total_sent += 1
            now = time.time()
            
            # 风暴检测
            self._check_storm(now)
            
            # 风暴模式: 根据策略决定高优先级行为
            if self.storm_mode:
                # 检查当前生效策略
                effective = _get_effective_policy()
                
                if effective == StormHighPriorityPolicy.EXEMPT and priority >= HIGH_PRIORITY_THRESHOLD:
                    # EXEMPT: 高优先级走独立通道，不受风暴丢弃
                    if self.tokens >= 1:
                        self.tokens -= 1
                    return True
                
                # DROP_WITH_SUMMARY 或 低优先级: 全部丢弃，记录统计
                self.storm_dropped_count += 1
                self.storm_dropped_by_type[event_type] += 1
                self.total_dropped += 1
                self.dropped_by_type[event_type] += 1
                # 高优先级被丢弃时单独计数（供GUI摘要）
                if priority >= HIGH_PRIORITY_THRESHOLD:
                    self._storm_high_dropped += 1
                self._maybe_generate_storm_summary(now)
                return False
            
            # 高优先级事件始终放行
            if priority >= HIGH_PRIORITY_THRESHOLD:
                if self.tokens >= 1:
                    self.tokens -= 1
                # 即使令牌不足也放行，但标记过载
                return True
            
            # 普通事件检查令牌
            if self.tokens >= 1:
                self.tokens -= 1
                self.isolated = False
                return True
            else:
                # 令牌不足: 丢弃事件，保留计数
                self.total_dropped += 1
                self.dropped_by_type[event_type] += 1
                # 连续过载: 标记隔离巡检模式
                if self.total_dropped > self.max_events * 2:
                    self.isolated = True
                return False
    
    def get_stats(self) -> dict:
        """获取统计摘要"""
        with self.lock:
            return {
                "total_sent": self.total_sent,
                "total_dropped": self.total_dropped,
                "dropped_by_type": dict(self.dropped_by_type),
                "isolated": self.isolated,
                "tokens_remaining": round(self.tokens, 1),
                "storm_mode": self.storm_mode,
                "storm_dropped": self.storm_dropped_count if self.storm_mode else 0,
                "avg_rate": round(self._avg_rate, 2)
            }
    
    def reset(self):
        """重置令牌桶"""
        with self.lock:
            self.tokens = float(self.max_events)
            self.last_refill = time.time()
            self.total_dropped = 0
            self.isolated = False


# ============================================================
# 全局状态
# ============================================================

_buckets: Dict[str, TokenBucket] = {}
_buckets_lock = threading.Lock()
_zmq_context: Optional[zmq.Context] = None
_zmq_socket: Optional[zmq.Socket] = None
_socket_lock = threading.Lock()
_caller_source: str = "unknown"

# === 风暴高优先级策略（三态，线程安全） ===
_storm_policy: StormHighPriorityPolicy = StormHighPriorityPolicy.AUTO
_storm_policy_lock = threading.Lock()
_storm_policy_effective: StormHighPriorityPolicy = StormHighPriorityPolicy.DROP_WITH_SUMMARY  # AUTO的实际生效值
_storm_policy_change_callbacks: list = []


def set_storm_policy(policy: StormHighPriorityPolicy, reason: str = "manual",
                     cpu: float = 0, mem: float = 0, audit_func=None) -> dict:
    """
    设置风暴高优先级策略（原子操作）
    
    Args:
        policy: 目标策略 (EXEMPT/DROP_WITH_SUMMARY/AUTO)
        reason: 切换原因 ("manual"/"auto_eval"/"baseline_incomplete")
        cpu: 当前CPU% (AUTO模式评估用)
        mem: 当前MEM% (AUTO模式评估用)
        audit_func: 审计日志函数 (可选，write_intent)
    
    Returns:
        {"previous": str, "current": str, "effective": str, "reason": str}
    """
    global _storm_policy, _storm_policy_effective
    
    with _storm_policy_lock:
        previous = _storm_policy
        _storm_policy = policy
        
        # 计算实际生效策略
        if policy == StormHighPriorityPolicy.AUTO:
            _storm_policy_effective = _evaluate_auto_policy(cpu, mem)
        else:
            _storm_policy_effective = policy
        
        result = {
            "previous": previous.value,
            "current": policy.value,
            "effective": _storm_policy_effective.value,
            "reason": reason,
            "timestamp": time.time()
        }
    
    # 审计日志（锁外写，避免死锁）
    if audit_func:
        try:
            audit_func("storm_policy_changed", "event_bus", result)
        except Exception:
            pass
    
    _logger.info(
        f"Storm policy changed: {previous.value} -> {policy.value} "
        f"(effective={_storm_policy_effective.value}, reason={reason})"
    )
    
    # 回调
    for cb in _storm_policy_change_callbacks:
        try:
            cb(result)
        except Exception:
            pass
    
    return result


def _evaluate_auto_policy(cpu: float, mem: float) -> StormHighPriorityPolicy:
    """AUTO模式: 根据系统负载评估实际策略"""
    th = AUTO_THRESHOLDS
    if cpu < th["cpu_exempt_below"] and mem < th["mem_exempt_below"]:
        return StormHighPriorityPolicy.EXEMPT
    elif cpu > th["cpu_drop_above"] or mem > th["mem_drop_above"]:
        return StormHighPriorityPolicy.DROP_WITH_SUMMARY
    else:
        # 中间地带: 保守选择EXEMPT（信号完整性优先）
        return StormHighPriorityPolicy.EXEMPT


def _get_effective_policy() -> StormHighPriorityPolicy:
    """获取当前生效的策略（线程安全读取）"""
    with _storm_policy_lock:
        if _storm_policy == StormHighPriorityPolicy.AUTO:
            return _storm_policy_effective
        return _storm_policy


def get_storm_policy_status() -> dict:
    """获取策略状态（供GUI REQ查询）"""
    with _storm_policy_lock:
        return {
            "policy": _storm_policy.value,
            "effective": _storm_policy_effective.value if _storm_policy == StormHighPriorityPolicy.AUTO else _storm_policy.value,
            "auto_thresholds": AUTO_THRESHOLDS,
            "is_auto": _storm_policy == StormHighPriorityPolicy.AUTO
        }


def on_storm_policy_change(callback):
    """注册策略变更回调"""
    _storm_policy_change_callbacks.append(callback)


def _get_bucket(source: str, max_events: int = DEFAULT_MAX_EVENTS_PER_MIN) -> TokenBucket:
    """获取或创建指定source的令牌桶"""
    with _buckets_lock:
        if source not in _buckets:
            _buckets[source] = TokenBucket(max_events)
        return _buckets[source]


def _get_socket():
    """获取或创建ZeroMQ PUSH socket (线程安全，懒初始化)"""
    global _zmq_context, _zmq_socket
    
    if not ZMQ_AVAILABLE:
        return None
    
    # 进程守卫：使用环境变量区分进程角色
    # GUI 进程不创建 PUSH socket（已有 AgentClient REQ->:5555，避免双重ZMQ连接）
    if os.environ.get("CFA_PROCESS_ROLE") == "gui":
        return None
    
    with _socket_lock:
        if _zmq_socket is None:
            try:
                _zmq_context = zmq.Context.instance()
                _zmq_socket = _zmq_context.socket(zmq.PUSH)
                _zmq_socket.setsockopt(zmq.LINGER, 500)  # 500ms超时关闭
                _zmq_socket.setsockopt(zmq.SNDTIMEO, 1000)  # 1秒发送超时
                _zmq_socket.connect(EVENT_BUS_ADDR)
            except Exception:
                _zmq_socket = None
                return None
        return _zmq_socket


def _detect_source() -> str:
    """自动检测调用者模块名"""
    import inspect
    frame = inspect.currentframe()
    try:
        # 向上找2层: _detect_source -> push_to_agent -> 调用者
        caller = frame.f_back.f_back if frame.f_back else None
        if caller:
            filename = os.path.basename(caller.f_code.co_filename)
            return filename.replace('.py', '')
    finally:
        del frame
    return "unknown"


# ============================================================
# 核心API
# ============================================================

def push_to_agent(
    event_type: str,
    data: Optional[Dict[str, Any]] = None,
    priority: int = 5,
    source: Optional[str] = None,
    max_events_per_min: int = DEFAULT_MAX_EVENTS_PER_MIN
) -> bool:
    """
    向Agent推送事件（一行调用，任何模块可用）
    
    Args:
        event_type: 事件类型 (如 "health_alert", "process_crashed")
        data: 事件数据字典
        priority: 优先级 1-10 (>=7 为高优先级，不被丢弃)
        source: 事件来源模块名 (默认自动检测)
        max_events_per_min: 每分钟最大事件数 (令牌桶限流)
    
    Returns:
        True=已发送, False=被限流丢弃或Agent不在线
    """
    if data is None:
        data = {}
    
    # 自动检测来源
    if source is None:
        source = _detect_source()
    
    # 令牌桶限流
    bucket = _get_bucket(source, max_events_per_min)
    if not bucket.try_acquire(event_type, priority):
        return False  # 被限流丢弃
    
    # 构建事件
    event = {
        "type": event_type,
        "data": data,
        "priority": priority,
        "source": source,
        "timestamp": time.time()
    }
    
    # 如果source处于隔离模式，附加标记
    if bucket.isolated:
        event["isolated_mode"] = True
    
    # 发送
    socket = _get_socket()
    if socket is None:
        return False  # Agent不在线，静默降级
    
    try:
        socket.send_json(event, flags=zmq.NOBLOCK)
        return True
    except zmq.Again:
        return False  # 发送超时
    except Exception:
        return False


def get_bucket_stats(source: Optional[str] = None) -> dict:
    """获取令牌桶统计摘要"""
    if source:
        bucket = _buckets.get(source)
        return bucket.get_stats() if bucket else {}
    
    # 返回所有source的统计
    result = {}
    for src, bucket in _buckets.items():
        result[src] = bucket.get_stats()
    return result


def get_storm_report() -> dict:
    """获取所有source的风暴报告（供自愈决策器调用）"""
    report = {"active_storms": [], "all_stats": {}}
    for src, bucket in _buckets.items():
        stats = bucket.get_stats()
        report["all_stats"][src] = stats
        if stats.get("storm_mode"):
            report["active_storms"].append({
                "source": src,
                "dropped": stats.get("storm_dropped", 0),
                "avg_rate": stats.get("avg_rate", 0)
            })
        # 检查待返回的摘要
        summary = bucket.dropped_event_summary()
        if summary:
            report.setdefault("pending_summaries", []).append(summary)
    return report


def close():
    """关闭事件总线连接"""
    global _zmq_socket, _zmq_context
    with _socket_lock:
        if _zmq_socket:
            _zmq_socket.close()
            _zmq_socket = None


# ============================================================
# 便捷函数
# ============================================================

def push_alert(msg: str, level: str = "WARNING", priority: int = 6):
    """快捷推送告警"""
    push_to_agent("alert", {"msg": msg, "level": level}, priority=priority)


def push_health(status: str, detail: dict = None):
    """快捷推送健康状态"""
    push_to_agent("health_status", {"status": status, **(detail or {})}, priority=5)


def push_crash(process_name: str, pid: int = 0, exit_code: int = -1):
    """快捷推送进程崩溃"""
    push_to_agent("process_crashed", {
        "process_name": process_name, "pid": pid, "exit_code": exit_code
    }, priority=9)


# ============================================================
# 测试
# ============================================================

if __name__ == "__main__":
    print("事件总线测试...")
    
    # 测试令牌桶
    bucket = TokenBucket(max_events_per_min=5)
    sent = 0
    dropped = 0
    for i in range(20):
        if bucket.try_acquire("test", 5):
            sent += 1
        else:
            dropped += 1
    
    print(f"令牌桶测试: sent={sent}, dropped={dropped}")
    print(f"统计: {bucket.get_stats()}")
    
    # 测试高优先级不被丢弃
    bucket2 = TokenBucket(max_events_per_min=1)
    bucket2.tokens = 0  # 清空令牌
    assert bucket2.try_acquire("critical", 9) == True, "高优先级应始终放行"
    print("高优先级放行测试: PASS")
    
    # 测试push_to_agent (Agent不在线时应静默降级)
    result = push_to_agent("test_event", {"hello": "world"})
    print(f"push_to_agent (Agent offline): {result}")
    
    print("所有测试通过!")
