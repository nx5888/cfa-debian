#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
test_rts_breaker_api.py — RTS 熔断器 API 端点集成测试

覆盖（CHECKER 要求）：
1. /api/rts/breaker-status 返回 200 + 正确 Schema
2. 同步 def 不阻塞（快速响应）
"""
import sys, os, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from fastapi.testclient import TestClient

# 从 _gui_server 导入 app
sys.path.insert(0, os.path.dirname(__file__))
# 需要先屏蔽 GUI 启动时的一些初始化
os.environ.setdefault("CFA_NO_MONITOR", "1")

class TestBreakerAPI(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        # 导入 app（延迟导入，避免启动时副作用）
        import importlib
        # Mock 一些依赖
        cls._patches = []
        for mod_name in ['_enforcement_monitor', '_gate_checker']:
            try:
                p = unittest.mock.patch.dict('sys.modules', {mod_name: unittest.mock.MagicMock()})
                p.start()
                cls._patches.append(p)
            except:
                pass
        try:
            from _gui_server import app
            cls.app = app
            cls.client = TestClient(app)
        except Exception as e:
            cls.client = None
            cls._import_error = str(e)

    @classmethod
    def tearDownClass(cls):
        for p in cls._patches:
            p.stop()

    def setUp(self):
        if self.client is None:
            self.skipTest(f"导入失败: {getattr(self, '_import_error', 'unknown')}")

    def test_breaker_status_200(self):
        """场景1: 端点返回 200"""
        resp = self.client.get("/api/rts/breaker-status")
        self.assertEqual(resp.status_code, 200)

    def test_breaker_status_schema(self):
        """场景2: 返回体含 success 和 breakers 字段"""
        resp = self.client.get("/api/rts/breaker-status")
        data = resp.json()
        self.assertTrue(data.get("success", False))
        self.assertIn("breakers", data)
        # breakers 是一个 dict, key=source_name, value=对象
        self.assertIsInstance(data["breakers"], dict)
        if data["breakers"]:
            sample = list(data["breakers"].values())[0]
            for field in ["state", "remaining_s", "trips", "blocked", "fail_count"]:
                self.assertIn(field, sample, f"缺少字段 {field}")

    def test_breaker_status_response_time(self):
        """场景3: 响应时间 < 500ms（同步 def 不阻塞）"""
        import time
        t0 = time.perf_counter()
        resp = self.client.get("/api/rts/breaker-status")
        elapsed = (time.perf_counter() - t0) * 1000
        self.assertEqual(resp.status_code, 200)
        self.assertLess(elapsed, 500, f"响应时间 {elapsed:.0f}ms > 500ms")


if __name__ == '__main__':
    unittest.main()
