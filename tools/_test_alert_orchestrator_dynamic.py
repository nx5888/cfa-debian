# -*- coding: utf-8 -*-
"""
AlertOrchestrator 动态集成测试
验证：冷却过滤、推送到日志、冷却过期恢复
"""
import os, json, time, sys, unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

BASE = Path(r'D:\_memory_')
TOOLS = BASE / "tools"
sys.path.insert(0, str(TOOLS))
CACHE = BASE / "_cache"

class TestAlertOrchestratorDynamic(unittest.TestCase):
    
    def setUp(self):
        # 清理测试残留
        self.fail_log = CACHE / "alert_channel_fail.log"
        self.cooldown_file = CACHE / "alert_cooldown_state.json"
        for fp in [self.fail_log, self.cooldown_file]:
            if fp.exists():
                fp.unlink()
        # 创建 mock wechat sender
        self.mock_sender = MagicMock()
        self.mock_sender.enabled = True
    
    def tearDown(self):
        for fp in [self.fail_log, self.cooldown_file]:
            if fp.exists():
                fp.unlink()
    
    def test_fail_log_written_on_push_failure(self):
        """推送失败 → fail.log 写入"""
        from _alert_orchestrator import AlertOrchestrator
        ao = AlertOrchestrator(wechat_sender=self.mock_sender)
        self.mock_sender.send_alert.side_effect = Exception("模拟推送失败")
        ao.add_alert({"type": "enforcement_failure", "msg": "test"})
        ao._flush_internal()
        self.assertTrue(self.fail_log.exists(), "推送失败后 fail.log 应被创建")
        content = self.fail_log.read_text(encoding='utf-8')
        self.assertIn("模拟推送失败", content, "fail.log 应包含失败原因")
    
    def test_recovery_after_push_failure(self):
        """推送失败记录 → 恢复后能正常发送新告警"""
        from _alert_orchestrator import AlertOrchestrator
        ao = AlertOrchestrator(wechat_sender=self.mock_sender)
        # 第一次：推送失败
        self.mock_sender.send_alert.side_effect = Exception("临时故障")
        ao.add_alert({"type": "enforcement_failure", "msg": "fail1"})
        ao._flush_internal()
        self.assertTrue(self.fail_log.exists())
        # 第二次：恢复
        self.mock_sender.send_alert.side_effect = None
        ao.add_alert({"type": "enforcement_failure", "msg": "recover"})
        ao._flush_internal()
        self.assertEqual(self.mock_sender.send_alert.call_count, 2,
                        "恢复后应能成功发送")
    
    def test_cooldown_drops_duplicate_type(self):
        """同类型告警在冷却期内被丢弃"""
        from _alert_orchestrator import AlertOrchestrator
        ao = AlertOrchestrator(wechat_sender=self.mock_sender)
        ao.cooldown_seconds = 300  # 5分钟冷却
        # 发送类型 A
        ao.add_alert({"type": "enforcement_failure", "msg": "first"})
        ao._flush_internal()
        self.assertEqual(self.mock_sender.send_alert.call_count, 1, "第一条应发送")
        # 立即添加同类型 A（在冷却期内）
        ao.add_alert({"type": "enforcement_failure", "msg": "dropped"})
        ao._flush_internal()
        self.assertEqual(self.mock_sender.send_alert.call_count, 1,
                        "冷却期内同类型应被丢弃，不增加发送次数")
    
    def test_cooldown_expiry_allows_next_send(self):
        """冷却期结束后同类型告警可以再次发送"""
        from _alert_orchestrator import AlertOrchestrator
        ao = AlertOrchestrator(wechat_sender=self.mock_sender)
        ao.cooldown_seconds = 0.05  # 50ms 冷却（测试用短窗口）
        # 发送类型 A
        ao.add_alert({"type": "enforcement_failure", "msg": "first"})
        ao._flush_internal()
        self.assertEqual(self.mock_sender.send_alert.call_count, 1, "第一条应发送")
        # 等待冷却过期
        time.sleep(0.1)
        # 再次添加同类型 A
        ao.add_alert({"type": "enforcement_failure", "msg": "after_cooldown"})
        ao._flush_internal()
        self.assertEqual(self.mock_sender.send_alert.call_count, 2,
                        "冷却过期后同类型应能再次发送")
    
    def test_cooldown_uses_real_timestamp(self):
        """发送成功后使用实时时间戳而非过滤阶段缓存时间"""
        from _alert_orchestrator import AlertOrchestrator
        ao = AlertOrchestrator(wechat_sender=self.mock_sender)
        # 计数器，第一次发送时产生延迟
        def counting_send(**kwargs):
            time.sleep(0.05)
            return None
        self.mock_sender.send_alert.side_effect = counting_send
        # 发送
        ao.add_alert({"type": "enforcement_failure", "msg": "slow_send"})
        ao._flush_internal()
        t_after = time.monotonic()
        # 验证 cooldowns 时间戳接近 t_after 而非 0
        cool_ts = ao.cooldowns.get("enforcement_failure", 0)
        self.assertNotEqual(cool_ts, 0, "冷却时间戳不应为 0")
        self.assertAlmostEqual(cool_ts, t_after, delta=0.15,
                               msg="冷却时间戳应为发送完成后的实时时间")

if __name__ == '__main__':
    suite = unittest.TestLoader().loadTestsFromTestCase(TestAlertOrchestratorDynamic)
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    sys.exit(0 if result.wasSuccessful() else 1)
