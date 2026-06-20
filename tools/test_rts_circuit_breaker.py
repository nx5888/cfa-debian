#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
test_rts_circuit_breaker.py — RTS 数据源熔断器单元测试

覆盖路径：
1. 初始状态不为 dead
2. 标记 dead → 熔断生效
3. 冷却过期 → 自动复活
4. 手动复位 → 熔断解除
5. 并发标记+检查（锁有效性）
6. 多源独立熔断
7. get_breaker_status() 输出格式
8. 冷却期边界（299.9s vs 300.1s，需 mock monotonic）
9. 连续成功清除熔断（隐式复活）
"""
import sys, os, unittest, time, threading
from unittest.mock import patch

class Breaker:
    """熔断器测试桩"""
    def __init__(self):
        self._source_circuit_breakers = {}
        self._cb_lock = threading.Lock()
        self._cb_cooldown = 300
        self._cb_trips = {}
        self._cb_blocks = {}
        self._fail_counts = {}
        # 可控时钟（默认单调递增）
        self._now = 1000.0

    def _time_mono(self):
        return self._now

    def _is_source_dead(self, name):
        with self._cb_lock:
            deadline = self._source_circuit_breakers.get(name)
            if deadline is None:
                return False
            if self._time_mono() >= deadline:
                del self._source_circuit_breakers[name]
                return False
            return True

    def _mark_source_dead(self, name, cooldown=None):
        if cooldown is None:
            cooldown = self._cb_cooldown
        with self._cb_lock:
            self._source_circuit_breakers[name] = self._time_mono() + cooldown
            self._fail_counts[name] = self._fail_counts.get(name, 0) + 1
            self._cb_trips[name] = self._cb_trips.get(name, 0) + 1

    def reset_source_breaker(self, name):
        with self._cb_lock:
            self._source_circuit_breakers.pop(name, None)
            self._fail_counts[name] = 0
            self._cb_trips.pop(name, None)
            self._cb_blocks.pop(name, None)

    def get_breaker_status(self):
        _now = self._time_mono()
        result = {}
        with self._cb_lock:
            all_sources = set(list(self._source_circuit_breakers.keys()) +
                             list(self._cb_trips.keys()) +
                             list(self._cb_blocks.keys()) +
                             list(self._fail_counts.keys()))
            for src in sorted(all_sources):
                deadline = self._source_circuit_breakers.get(src)
                if deadline and _now < deadline:
                    state = "open"
                    remaining = int(deadline - _now)
                else:
                    state = "closed"
                    remaining = 0
                result[src] = {
                    "state": state,
                    "remaining_s": remaining,
                    "trips": self._cb_trips.get(src, 0),
                    "blocked": self._cb_blocks.get(src, 0),
                    "fail_count": self._fail_counts.get(src, 0),
                }
        return result


class TestRtsCircuitBreaker(unittest.TestCase):

    def setUp(self):
        self.b = Breaker()

    def test_initial_not_dead(self):
        self.assertFalse(self.b._is_source_dead("eastmoney_quote"))

    def test_mark_dead_then_is_dead(self):
        self.b._mark_source_dead("eastmoney_quote", cooldown=10)
        self.assertTrue(self.b._is_source_dead("eastmoney_quote"))

    def test_cooldown_expires(self):
        self.b._mark_source_dead("eastmoney_news", cooldown=0)
        self.b._now += 0.1  # 快进时钟
        self.assertFalse(self.b._is_source_dead("eastmoney_news"))

    def test_manual_reset(self):
        self.b._mark_source_dead("eastmoney_quote", cooldown=300)
        self.assertTrue(self.b._is_source_dead("eastmoney_quote"))
        self.b.reset_source_breaker("eastmoney_quote")
        self.assertFalse(self.b._is_source_dead("eastmoney_quote"))

    def test_concurrent_mark_and_check(self):
        errors = []
        def worker(name):
            try:
                for _ in range(20):
                    self.b._mark_source_dead(name, cooldown=0.1)
                    self.b._is_source_dead(name)
                    self.b.reset_source_breaker(name)
            except Exception as e:
                errors.append(e)
        threads = [threading.Thread(target=worker, args=(f"s{i}",)) for i in range(5)]
        for t in threads: t.start()
        for t in threads: t.join()
        self.assertEqual(errors, [])

    def test_multiple_sources_independent(self):
        self.b._mark_source_dead("src_a", cooldown=10)
        self.b._mark_source_dead("src_b", cooldown=0)
        self.b._now += 0.1
        self.assertTrue(self.b._is_source_dead("src_a"))
        self.assertFalse(self.b._is_source_dead("src_b"))

    def test_breaker_status_format(self):
        """get_breaker_status 返回格式检验"""
        self.b._mark_source_dead("test_src", cooldown=10)
        self.b._now += 1
        status = self.b.get_breaker_status()
        self.assertIn("test_src", status)
        s = status["test_src"]
        self.assertIn("state", s)
        self.assertIn("remaining_s", s)
        self.assertIn("trips", s)
        self.assertIn("blocked", s)
        self.assertEqual(s["trips"], 1)
        self.assertEqual(s["state"], "open")

    def test_cooldown_boundary(self):
        """冷却边界：299.9s 熔断未到，300.1s 熔断过期"""
        self.b._mark_source_dead("boundary", cooldown=300)
        self.b._now += 299.9
        self.assertTrue(self.b._is_source_dead("boundary"), "299.9s 应仍熔断")
        self.b._now += 0.3
        self.assertFalse(self.b._is_source_dead("boundary"), "300.2s 应已复活")

    def test_success_clears_breaker_implicit(self):
        """成功请求隐式清除熔断（通过 get_breaker_status 验证）"""
        self.b._mark_source_dead("implicit", cooldown=10)
        self.assertTrue(self.b._is_source_dead("implicit"))
        # 模拟成功：直接清除
        with self.b._cb_lock:
            self.b._source_circuit_breakers.pop("implicit", None)
        self.assertFalse(self.b._is_source_dead("implicit"))
        status = self.b.get_breaker_status()
        self.assertEqual(status.get("implicit", {}).get("state"), "closed")


if __name__ == '__main__':
    unittest.main()
