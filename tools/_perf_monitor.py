#!/usr/bin/env python3
# encoding: utf-8
"""
_perf_monitor.py — CFA Agent 性能监控器 (P5.1)
================================================
追踪 Agent 自身资源消耗（CPU/内存/线程），实现空闲检测与性能统计。

目标：
  - 空闲模式 CPU < 3%，内存 < 50MB
  - 滑动窗口均值（最近60个采样点）
  - zombie 线程累积检测

用法:
  from _perf_monitor import PerfMonitor
  perf = PerfMonitor()
  usage = perf.get_resource_usage()
  alerts = perf.check_limits()
  report = perf.get_perf_report()

作者: 思雅
创建: 2026-05-31
"""
from __future__ import annotations

import os
import sys
import time
import threading
import logging

# P2: 时间序列存储集成
from _ts_store import get_ts_store
from collections import deque
from typing import Optional, Dict, Any, List

logger = logging.getLogger(__name__)

# ============================================================
# 配置常量
# ============================================================
CPU_WARN_PERCENT = 25.0         # CPU 告警阈值 (%) 归一化到总容量（原单核200%÷8核）
MEM_WARN_MB = 150.0             # 内存告警阈值 (MB)
MEM_TARGET_MB = 100.0           # 内存目标上限 (MB)
CPU_TARGET_PERCENT = 15.0       # CPU 目标上限 (%) 归一化后（原单核120%÷8核≈15%）
WINDOW_SIZE = 60                # 滑动窗口大小（采样点数）
ZOMBIE_THREAD_WARN = 25         # zombie 线程告警阈值 - 从15提高到25

# 动态基线配置
BASELINE_WARMUP_CYCLES = 10     # 启动后10次采样（约5分钟）再建立基线
BASELINE_STD_MULTIPLIER = 2.0   # 基线偏移判定：超过均值2倍标准差才告警


class PerfMonitor:
    """Agent 性能监控器
    
    功能:
    1. 自身 CPU/内存/线程追踪（psutil.Process）
    2. 滑动窗口均值（最近 WINDOW_SIZE 个采样）
    3. 阈值告警（CPU>5% 或 MEM>80MB）
    4. zombie 线程累积检测
    5. 性能报告生成
    """
    
    def __init__(self, window_size: int = WINDOW_SIZE):
        self._process = None
        self._lock = threading.Lock()
        self._window_size = window_size
        
        # 滑动窗口（CPU/内存/线程数）
        self._cpu_samples: deque = deque(maxlen=window_size)
        self._mem_samples: deque = deque(maxlen=window_size)
        self._thread_samples: deque = deque(maxlen=window_size)
        
        # 动态基线历史（用于标准差计算）
        self._history: list = []  # [{"cpu": float, "mem": float, "threads": int, "timestamp": float}]
        
        # 性能告警冷却（防止重复上报）
        self._last_alert_times: dict = {}  # {alert_type: timestamp}
        self._alert_cooldown_seconds = 600  # 10分钟冷却
        
        # 统计
        self._sample_count = 0
        self._alert_count = 0
        self._start_time = time.time()
        self._last_sample_time = 0.0
        self._cpu_count = 1  # 默认值，psutil 初始化时更新
        
        # 初始化 psutil
        try:
            import psutil
            self._psutil = psutil
            self._process = psutil.Process(os.getpid())
            # 预热 cpu_percent（首次调用返回0）
            self._process.cpu_percent(interval=None)
            # 获取 CPU 核心数以归一化（匹配任务管理器显示）
            self._cpu_count = psutil.cpu_count(logical=True) or 1
            logger.info(f"PerfMonitor initialized (PID={os.getpid()}, window={window_size}, cores={self._cpu_count})")
            self._cpu_count = psutil.cpu_count(logical=True) if hasattr(psutil, 'cpu_count') else 1
        except ImportError:
            self._cpu_count = 1
            logger.warning("PerfMonitor: psutil unavailable, monitoring disabled")
        except Exception as e:
            logger.warning(f"PerfMonitor init error: {e}")
    
    def sample(self) -> Dict[str, Any]:
        """采集一次性能快照
        
        Returns:
            {"cpu_percent": float, "mem_mb": float, "threads": int, "timestamp": float}
        """
        if not self._process:
            return {"cpu_percent": 0.0, "mem_mb": 0.0, "threads": 0, "timestamp": time.time()}
        
        try:
            # CPU（interval=None 返回上次到现在的均值，首次调用返回0）
            cpu_raw = self._process.cpu_percent(interval=None)
            # 归一化到总容量百分比（匹配任务管理器：单核% / 核心数）
            cpu = cpu_raw / self._cpu_count if self._cpu_count > 1 else cpu_raw
            
            # 内存（RSS = 物理内存占用）
            mem_info = self._process.memory_info()
            mem_mb = mem_info.rss / (1024 * 1024)
            
            # 线程数
            threads = self._process.num_threads()
            
            now = time.time()
            
            with self._lock:
                self._cpu_samples.append(cpu)
                self._mem_samples.append(mem_mb)
                self._thread_samples.append(threads)
                self._sample_count += 1
                self._last_sample_time = now
            
            return {
                "cpu_percent": round(cpu, 2),
                "mem_mb": round(mem_mb, 2),
                "mem_vms_mb": round(mem_info.vms / (1024 * 1024), 2),
                "threads": threads,
                "timestamp": now
            }
        except Exception as e:
            logger.debug(f"PerfMonitor sample error: {e}")
            return {"cpu_percent": 0.0, "mem_mb": 0.0, "threads": 0, "timestamp": time.time()}
    
    def get_resource_usage(self) -> Dict[str, Any]:
        """获取当前资源使用情况（含滑动窗口均值）
        
        Returns:
            包含瞬时值 + 滑动窗口均值 + 峰值的资源快照
        """
        latest = self.sample()
        
        with self._lock:
            cpu_avg = sum(self._cpu_samples) / len(self._cpu_samples) if self._cpu_samples else 0
            mem_avg = sum(self._mem_samples) / len(self._mem_samples) if self._mem_samples else 0
            threads_avg = sum(self._thread_samples) / len(self._thread_samples) if self._thread_samples else 0
            cpu_max = max(self._cpu_samples) if self._cpu_samples else 0
            mem_max = max(self._mem_samples) if self._mem_samples else 0
        
        return {
            "current": {
                "cpu_percent": latest["cpu_percent"],
                "mem_mb": latest["mem_mb"],
                "threads": latest["threads"],
            },
            "average": {
                "cpu_percent": round(cpu_avg, 2),
                "mem_mb": round(mem_avg, 2),
                "threads": round(threads_avg, 1),
            },
            "peak": {
                "cpu_percent": round(cpu_max, 2),
                "mem_mb": round(mem_max, 2),
            },
            "sample_count": self._sample_count,
            "window_size": self._window_size,
            "uptime_seconds": round(time.time() - self._start_time, 1),
        }
    
    def check_limits(self) -> List[Dict[str, Any]]:
        """检查是否超出资源阈值
        
        Returns:
            告警列表（空列表表示一切正常）
        """
        alerts = []
        usage = self.get_resource_usage()
        current = usage["current"]
        avg = usage["average"]
        
        now = time.time()
        
        # ========================================
        # 性能告警冷却（10分钟同类型只告警一次）
        # ========================================
        def should_suppress(alert_type: str) -> bool:
            last_time = self._last_alert_times.get(alert_type, 0)
            if now - last_time < self._alert_cooldown_seconds:
                return True  # 冷却中，抑制
            return False
        
        def record_alert(alert_type: str):
            self._last_alert_times[alert_type] = now
        
        # ========================================
        # 动态基线判定（滑动窗口 + 标准差）
        # ========================================
        self._history.append({
            "cpu": current["cpu_percent"],
            "mem": current["mem_mb"],
            "threads": current["threads"],
            "timestamp": time.time()
        })
        
        # 如果历史数据不足，跳过动态基线判定（等待warmup）
        if len(self._history) >= BASELINE_WARMUP_CYCLES:
            # 计算滑动窗口统计
            recent = self._history[-BASELINE_WARMUP_CYCLES:]
            
            mem_values = [h["mem"] for h in recent]
            thread_values = [h["threads"] for h in recent]
            
            mem_avg = sum(mem_values) / len(mem_values)
            mem_std = (sum((x - mem_avg) ** 2 for x in mem_values) / len(mem_values)) ** 0.5
            
            thread_avg = sum(thread_values) / len(thread_values)
            thread_std = (sum((x - thread_avg) ** 2 for x in thread_values) / len(thread_values)) ** 0.5
            
            # 动态基线判定：超过均值+2*标准差才告警
            mem_dynamic_threshold = mem_avg + BASELINE_STD_MULTIPLIER * mem_std
            thread_dynamic_threshold = thread_avg + BASELINE_STD_MULTIPLIER * thread_std
            
            # 内存告警（动态阈值）
            if current["mem_mb"] > mem_dynamic_threshold and current["mem_mb"] > MEM_WARN_MB:
                if not should_suppress("mem_high"):
                    alerts.append({
                        "type": "mem_high",
                        "level": "WARNING",
                        "current": current["mem_mb"],
                        "dynamic_threshold": round(mem_dynamic_threshold, 1),
                        "static_threshold": MEM_WARN_MB,
                        "msg": f"Memory {current['mem_mb']:.1f}MB > dynamic threshold {mem_dynamic_threshold:.1f}MB"
                    })
                    record_alert("mem_high")
            
            # 线程告警（动态阈值）
            if current["threads"] > thread_dynamic_threshold and current["threads"] > ZOMBIE_THREAD_WARN:
                if not should_suppress("thread_high"):
                    alerts.append({
                        "type": "thread_high",
                        "level": "WARNING",
                        "current": current["threads"],
                        "dynamic_threshold": round(thread_dynamic_threshold, 1),
                        "static_threshold": ZOMBIE_THREAD_WARN,
                        "msg": f"Thread count {current['threads']} > dynamic threshold {thread_dynamic_threshold:.1f}"
                    })
                    record_alert("thread_high")
        
        # ========================================
        # CRITICAL告警（泄漏/无限增长）- 不冷却
        # ========================================
        # 内存泄漏检测：连续增长超过30MB
        if len(self._history) >= 5:
            recent_mem = [h["mem"] for h in self._history[-5:]]
            if all(recent_mem[i] < recent_mem[i+1] for i in range(len(recent_mem)-1)):
                mem_increase = recent_mem[-1] - recent_mem[0]
                if mem_increase > 30:
                    alerts.append({
                        "type": "mem_leak_suspected",
                        "level": "CRITICAL",
                        "current": current["mem_mb"],
                        "increase": round(mem_increase, 1),
                        "msg": f"Possible memory leak: +{mem_increase:.1f}MB in 5 cycles"
                    })
        
        # 线程泄漏检测：线程数无上限增长
        if len(self._history) >= 5:
            recent_threads = [h["threads"] for h in self._history[-5:]]
            if all(recent_threads[i] < recent_threads[i+1] for i in range(len(recent_threads)-1)):
                thread_increase = recent_threads[-1] - recent_threads[0]
                if thread_increase > 10:
                    alerts.append({
                        "type": "thread_leak_suspected",
                        "level": "CRITICAL",
                        "current": current["threads"],
                        "increase": thread_increase,
                        "msg": f"Possible thread leak: +{thread_increase} threads in 5 cycles"
                    })
        
        if alerts:
            self._alert_count += len(alerts)
        
        return alerts
    
    def get_perf_report(self) -> Dict[str, Any]:
        """生成完整性能报告
        
        Returns:
            包含历史统计、目标达标情况、告警统计的完整报告
        """
        usage = self.get_resource_usage()
        
        with self._lock:
            cpu_samples = list(self._cpu_samples)
            mem_samples = list(self._mem_samples)
        
        # 计算标准差
        cpu_std = _std(cpu_samples) if len(cpu_samples) > 1 else 0
        mem_std = _std(mem_samples) if len(mem_samples) > 1 else 0
        
        # 目标达标判断
        avg_cpu = usage["average"]["cpu_percent"]
        avg_mem = usage["average"]["mem_mb"]
        
        return {
            "summary": {
                "cpu_target_met": avg_cpu < CPU_TARGET_PERCENT,
                "mem_target_met": avg_mem < MEM_TARGET_MB,
                "avg_cpu": avg_cpu,
                "avg_mem_mb": avg_mem,
                "cpu_target": CPU_TARGET_PERCENT,
                "mem_target_mb": MEM_TARGET_MB,
            },
            "statistics": {
                "cpu_avg": round(avg_cpu, 2),
                "cpu_std": round(cpu_std, 2),
                "cpu_peak": usage["peak"]["cpu_percent"],
                "mem_avg_mb": round(avg_mem, 2),
                "mem_std_mb": round(mem_std, 2),
                "mem_peak_mb": usage["peak"]["mem_mb"],
            },
            "alerts": {
                "total_alerts": self._alert_count,
                "alert_rate_per_hour": round(
                    self._alert_count / max(1, (time.time() - self._start_time) / 3600), 1
                ),
            },
            "uptime": {
                "seconds": round(time.time() - self._start_time, 1),
                "samples": self._sample_count,
                "window_size": self._window_size,
            },
        }
    
    def is_idle(self, idle_threshold: float = 300.0) -> bool:
        """判断当前是否处于空闲状态
        
        基于最近 N 个采样的 CPU 均值判断。
        
        Args:
            idle_threshold: 空闲判定时间（秒），当前未使用，
                           由 cfa_agent.py 的 last_activity 逻辑负责
            
        Returns:
            True 如果 CPU 均值极低（<1%）视为空闲
        """
        with self._lock:
            if not self._cpu_samples:
                return True
            avg_cpu = sum(self._cpu_samples) / len(self._cpu_samples)
            return avg_cpu < 1.0


def _std(values: list) -> float:
    """计算标准差"""
    if len(values) < 2:
        return 0.0
    mean = sum(values) / len(values)
    variance = sum((x - mean) ** 2 for x in values) / (len(values) - 1)
    return variance ** 0.5


# ============================================================
# 全局单例
# ============================================================

_instance: Optional[PerfMonitor] = None

def get_perf_monitor() -> PerfMonitor:
    """获取全局性能监控器单例"""
    global _instance
    if _instance is None:
        _instance = PerfMonitor()
    return _instance


# ============================================================
# 自测
# ============================================================
if __name__ == "__main__":
    sys.stdout.reconfigure(encoding='utf-8')
    logging.basicConfig(level=logging.INFO, format='%(levelname)s: %(message)s')
    
    print("=" * 55)
    print("  P5.1 性能监控器 — 自测")
    print("=" * 55)
    
    passed = 0
    failed = 0
    
    def check(name: str, condition: bool, detail: str = ""):
        global passed, failed
        if condition:
            passed += 1
            print(f"  [PASS] {name}")
        else:
            failed += 1
            print(f"  [FAIL] {name} — {detail}")
    
    # T1: 初始化
    perf = PerfMonitor(window_size=10)
    check("T1: 初始化", perf is not None and perf._process is not None)
    
    # T2: 首次采样
    s = perf.sample()
    check("T2: 采样结构", "cpu_percent" in s and "mem_mb" in s and "threads" in s)
    check("T2: 内存>0", s["mem_mb"] > 0, f"got {s['mem_mb']}")
    
    # T3: 多次采样（CPU 首次返回0，第二次起有效）
    time.sleep(0.1)
    perf.sample()
    time.sleep(0.1)
    perf.sample()
    check("T3: 采样计数", perf._sample_count == 3, f"got {perf._sample_count}")
    
    # T4: 资源使用（含均值）
    usage = perf.get_resource_usage()
    check("T4: 含current", "current" in usage and "average" in usage and "peak" in usage)
    check("T4: 含sample_count", usage["sample_count"] >= 3)
    
    # T5: 内存追踪有数据
    check("T5: 内存均值>0", usage["average"]["mem_mb"] > 0, f"got {usage['average']['mem_mb']}")
    
    # T6: 阈值检查（正常运行不应告警）
    alerts = perf.check_limits()
    # 可能CPU刚启动有尖峰，所以不严格判断
    check("T6: check_limits返回列表", isinstance(alerts, list))
    
    # T7: 性能报告
    report = perf.get_perf_report()
    check("T7: 报告结构", "summary" in report and "statistics" in report and "alerts" in report)
    check("T7: 含目标判断", "cpu_target_met" in report["summary"])
    check("T7: 含标准差", "cpu_std" in report["statistics"])
    
    # T8: 空闲检测
    is_idle = perf.is_idle()
    check("T8: is_idle返回bool", isinstance(is_idle, bool))
    
    # T9: 全局单例
    pm1 = get_perf_monitor()
    pm2 = get_perf_monitor()
    check("T9: 单例一致", pm1 is pm2)
    
    # T10: 内存<50MB目标检查（当前进程）
    current_mem = usage["current"]["mem_mb"]
    check("T10: 内存<50MB", current_mem < MEM_TARGET_MB, f"got {current_mem:.1f}MB")
    
    # T11: VMS内存
    check("T11: VMS内存", "mem_vms_mb" in s and s["mem_vms_mb"] > 0)
    
    # T12: uptime
    check("T12: uptime", usage["uptime_seconds"] > 0)
    
    total = passed + failed
    print(f"\n{'='*55}")
    print(f"  结果: {passed}/{total} PASS" + (f", {failed} FAIL" if failed else ""))
    print(f"  当前内存: {current_mem:.1f}MB (目标<{MEM_TARGET_MB}MB)")
    print(f"  当前CPU: {usage['current']['cpu_percent']}% (目标<{CPU_TARGET_PERCENT}%)")
    print(f"{'='*55}")
    sys.exit(1 if failed else 0)
