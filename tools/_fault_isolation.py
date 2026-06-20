#!/usr/bin/env python3
# encoding: utf-8
"""
_fault_isolation.py — CFA Agent 故障隔离沙箱
==============================================
主权验证里程碑核心组件: 50ms故障隔离。

设计原则:
  - Agent代码抛异常或死循环 → CFA核心决策链50ms内完全隔离并继续响应
  - 若不能隔离，"深度绑定"退化为"致命耦合"，必须修复
  - 所有模块调用通过 FaultIsolator 包装
  - 超时后线程标记为zombie，不再等待结果

实现:
  - ThreadPoolExecutor + future.result(timeout=50ms)
  - 超时/异常 → IsolationResult(isolated=True)
  - CFA主循环不阻塞

用法:
  from _fault_isolation import FaultIsolator, IsolationResult
  isolator = FaultIsolator(timeout_ms=50)
  result = isolator.execute(some_risky_function, arg1, arg2)
  if result.isolated:
      print("Module timed out, isolated")

作者: 思雅
创建: 2026-05-31
"""

import time
import logging
import threading
from dataclasses import dataclass, field
from typing import Any, Optional, Callable, Dict
from concurrent.futures import ThreadPoolExecutor, TimeoutError, Future

# ═══ CFA 依赖自举 ═══
import os
_mydir = os.path.dirname(os.path.abspath(__file__))
_boot = os.path.join(_mydir, '..', 'deps_tools', '_bootstrap.py')
if os.path.exists(_boot):
    exec(open(_boot, encoding='utf-8').read())
# ══════════════════════════════════════════════════════════════════════

logger = logging.getLogger('cfa_agent.fault_isolation')


@dataclass
class IsolationResult:
    """隔离执行结果"""
    success: bool = False          # 是否成功执行完成
    result: Any = None             # 执行结果（成功时）
    elapsed_ms: float = 0.0        # 实际耗时（毫秒）
    isolated: bool = False         # 是否被隔离（超时/异常）
    error: Optional[str] = None    # 错误信息（异常时）
    func_name: str = ""            # 被调用函数名
    zombie: bool = False           # 是否留下zombie线程


class FaultIsolator:
    """故障隔离沙箱
    
    包装所有Agent模块调用，确保:
    1. 50ms超时隔离
    2. 异常不传播到CFA核心
    3. 统计隔离次数和zombie线程数
    """
    
    def __init__(self, timeout_ms: int = 50, max_workers: int = 8):
        self.timeout_ms = timeout_ms
        self.timeout_s = timeout_ms / 1000.0
        self.executor = ThreadPoolExecutor(
            max_workers=max_workers,
            thread_name_prefix="isolator"
        )
        self.max_workers = max_workers
        
        # 统计
        self._lock = threading.Lock()
        self.total_calls = 0
        self.total_success = 0
        self.total_timeout = 0
        self.total_error = 0
        self.zombie_count = 0
        self._zombie_futures: list = []  # 跟踪超时的 future，用于回收
        
        # 按函数名统计隔离次数
        self.isolation_by_func: Dict[str, int] = {}
        
        # 最近隔离记录（保留最近20条）
        self.recent_isolations: list = []
        
        logger.info(
            f"FaultIsolator initialized: timeout={timeout_ms}ms, "
            f"max_workers={max_workers}"
        )
    
    def _reap_zombies_locked(self) -> int:
        """清理已完成的 zombie future，返回仍在运行的 zombie 数（调用时须持有 self._lock）"""
        alive = []
        for f in self._zombie_futures:
            if f.done():
                try:
                    f.result(timeout=0)
                except Exception:
                    pass
            else:
                alive.append(f)
        self._zombie_futures = alive
        return len(alive)
    
    def execute(self, func: Callable, *args, **kwargs) -> IsolationResult:
        """
        在隔离沙箱中执行函数
        
        Args:
            func: 要执行的函数
            *args, **kwargs: 函数参数
        
        Returns:
            IsolationResult
        """
        func_name = getattr(func, '__name__', str(func))
        t0 = time.perf_counter()
        
        with self._lock:
            self.total_calls += 1
        
        try:
            future = self.executor.submit(func, *args, **kwargs)
            
            try:
                result = future.result(timeout=self.timeout_s)
                elapsed_ms = (time.perf_counter() - t0) * 1000
                
                with self._lock:
                    self.total_success += 1
                
                return IsolationResult(
                    success=True,
                    result=result,
                    elapsed_ms=elapsed_ms,
                    func_name=func_name
                )
            
            except TimeoutError:
                elapsed_ms = (time.perf_counter() - t0) * 1000
                
                with self._lock:
                    self.total_timeout += 1
                    self._zombie_futures.append(future)
                    self.zombie_count = self._reap_zombies_locked()
                    self.isolation_by_func[func_name] = \
                        self.isolation_by_func.get(func_name, 0) + 1
                    
                    # 记录隔离事件
                    self.recent_isolations.append({
                        "ts": time.time(),
                        "func": func_name,
                        "elapsed_ms": elapsed_ms,
                        "reason": "timeout"
                    })
                    # 只保留最近20条
                    if len(self.recent_isolations) > 20:
                        self.recent_isolations = self.recent_isolations[-20:]
                
                logger.warning(
                    f"ISOLATED: {func_name} exceeded {self.timeout_ms}ms "
                    f"(elapsed={elapsed_ms:.1f}ms), thread marked as zombie"
                )
                
                return IsolationResult(
                    success=False,
                    elapsed_ms=elapsed_ms,
                    isolated=True,
                    zombie=True,
                    func_name=func_name
                )
            
            except Exception as e:
                elapsed_ms = (time.perf_counter() - t0) * 1000
                
                with self._lock:
                    self.total_error += 1
                    self.isolation_by_func[func_name] = \
                        self.isolation_by_func.get(func_name, 0) + 1
                    
                    self.recent_isolations.append({
                        "ts": time.time(),
                        "func": func_name,
                        "elapsed_ms": elapsed_ms,
                        "reason": str(e)
                    })
                    if len(self.recent_isolations) > 20:
                        self.recent_isolations = self.recent_isolations[-20:]
                
                logger.warning(
                    f"ISOLATED: {func_name} raised {type(e).__name__}: {e}"
                )
                
                return IsolationResult(
                    success=False,
                    elapsed_ms=elapsed_ms,
                    isolated=True,
                    error=f"{type(e).__name__}: {e}",
                    func_name=func_name
                )
        
        except Exception as e:
            # executor.submit 本身失败（极端情况）
            elapsed_ms = (time.perf_counter() - t0) * 1000
            
            with self._lock:
                self.total_error += 1
            
            logger.error(f"FaultIsolator submit error: {e}")
            
            return IsolationResult(
                success=False,
                elapsed_ms=elapsed_ms,
                isolated=True,
                error=f"submit_error: {e}",
                func_name=func_name
            )
    
    def execute_with_fallback(
        self, 
        func: Callable, 
        fallback: Optional[Callable] = None,
        *args, **kwargs
    ) -> IsolationResult:
        """
        执行函数，超时/异常时调用fallback
        
        Args:
            func: 主函数
            fallback: 降级函数（接收相同参数）
        
        Returns:
            IsolationResult (可能是fallback的结果)
        """
        result = self.execute(func, *args, **kwargs)
        
        if result.isolated and fallback is not None:
            try:
                fallback_result = fallback(*args, **kwargs)
                result.result = fallback_result
                result.success = True
            except Exception as e:
                result.error = f"fallback also failed: {e}"
        
        return result
    
    def get_stats(self) -> dict:
        """获取隔离统计"""
        with self._lock:
            real_zombie = self._reap_zombies_locked()
            self.zombie_count = real_zombie
            return {
                "timeout_ms": self.timeout_ms,
                "total_calls": self.total_calls,
                "total_success": self.total_success,
                "total_timeout": self.total_timeout,
                "total_error": self.total_error,
                "zombie_count": real_zombie,
                "isolation_rate": (
                    (self.total_timeout + self.total_error) / max(1, self.total_calls)
                ),
                "isolation_by_func": dict(self.isolation_by_func),
                "recent_isolations": list(self.recent_isolations[-5:])
            }
    
    def reset_stats(self):
        """重置统计"""
        with self._lock:
            self.total_calls = 0
            self.total_success = 0
            self.total_timeout = 0
            self.total_error = 0
            self.zombie_count = 0
            self.isolation_by_func.clear()
            self.recent_isolations.clear()
            self._zombie_futures.clear()
    
    def shutdown(self, wait: bool = False):
        """关闭线程池"""
        self.executor.shutdown(wait=wait)
        logger.info("FaultIsolator shutdown")


# ============================================================
# 模块级便捷函数
# ============================================================

_global_isolator: Optional[FaultIsolator] = None

def get_isolator(timeout_ms: int = 50) -> FaultIsolator:
    """获取全局隔离器实例"""
    global _global_isolator
    if _global_isolator is None:
        _global_isolator = FaultIsolator(timeout_ms=timeout_ms)
    return _global_isolator

def safe_execute(func: Callable, *args, **kwargs) -> IsolationResult:
    """快捷隔离执行"""
    return get_isolator().execute(func, *args, **kwargs)


# ============================================================
# 自测
# ============================================================

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    
    print("=== FaultIsolator Self-Test ===\n")
    
    isolator = FaultIsolator(timeout_ms=50)
    
    # 测试1: 正常函数（应该成功）
    def fast_func():
        return "fast result"
    
    r = isolator.execute(fast_func)
    print(f"Test 1 (fast): success={r.success}, elapsed={r.elapsed_ms:.1f}ms")
    assert r.success, "Fast function should succeed"
    
    # 测试2: 慢函数（应该被隔离）
    def slow_func():
        time.sleep(1.0)
        return "slow result"
    
    r = isolator.execute(slow_func)
    print(f"Test 2 (slow): isolated={r.isolated}, elapsed={r.elapsed_ms:.1f}ms")
    assert r.isolated, "Slow function should be isolated"
    assert r.elapsed_ms < 100, "Should isolate within 100ms"
    
    # 测试3: 异常函数（应该被隔离）
    def error_func():
        raise ValueError("test error")
    
    r = isolator.execute(error_func)
    print(f"Test 3 (error): isolated={r.isolated}, error={r.error}")
    assert r.isolated, "Error function should be isolated"
    
    # 测试4: 统计
    stats = isolator.get_stats()
    print(f"\nStats: {stats}")
    assert stats["total_calls"] == 3
    assert stats["total_success"] == 1
    assert stats["total_timeout"] == 1
    assert stats["total_error"] == 1
    
    isolator.shutdown()
    print("\nAll tests passed!")
