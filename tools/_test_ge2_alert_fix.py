# -*- coding: utf-8 -*-
"""
G-E2 git离线 → ok=False + degraded=True 测试
验证：
1. check_all()['failing_gates'] 包含 G-E2
2. auto_recover() 跳过 G-E2（不尝试执行 git 命令）
"""
import os, sys, json, unittest
from pathlib import Path
from unittest.mock import patch

BASE = Path(r'D:\_memory_')
TOOLS = BASE / "tools"
sys.path.insert(0, str(TOOLS))

class TestGE2GitNotFound(unittest.TestCase):
    
    def setUp(self):
        # 保存 original 用于清理
        self.orig_state = TOOLS / "_enforcement_state.json"
        self.bak = None
        if self.orig_state.exists():
            self.bak = self.orig_state.read_text(encoding='utf-8')
    
    def tearDown(self):
        if self.bak:
            self.orig_state.write_text(self.bak, encoding='utf-8')
        elif self.orig_state.exists():
            self.orig_state.unlink()
    
    @patch('_enforcement_monitor._locate_git', return_value='')
    def test_check_git_returns_ok_false_when_git_missing(self, mock_locate):
        """G-E2: _locate_git() 返回空 → check_git() 返回 ok=False"""
        from _enforcement_monitor import check_git
        result = check_git()
        self.assertFalse(result["ok"], "git 不可用时 ok 应为 False")
        self.assertTrue(result["degraded"], "git 不可用时 degraded 应为 True")
        self.assertIn("Git not found", result.get("error", ""),
                      "error 字段应包含具体原因")
    
    @patch('_enforcement_monitor._locate_git', return_value='')
    def test_check_all_includes_ge2_in_failing(self, mock_locate):
        """G-E2 ok=False → check_all()['failing_gates'] 包含 G-E2"""
        from _enforcement_monitor import check_all
        status = check_all()
        self.assertIn("G-E2", status.get("failing_gates", []),
                      "failing_gates 应包含 G-E2")
        self.assertFalse(status.get("all_ok", True),
                        "all_ok 应为 False")
    
    @patch('_enforcement_monitor._locate_git', return_value='')
    def test_auto_recover_skips_ge2_when_degraded(self, mock_locate):
        """auto_recover(): degraded=True → G-E2 被跳过，不执行 git add/commit"""
        from _enforcement_monitor import auto_recover
        result = auto_recover()
        recovered_actions = result.get("recovered", [])
        ge2_actions = [a for a in recovered_actions if a.get("gate") == "G-E2"]
        self.assertTrue(ge2_actions, "应包含 G-E2 的处理记录")
        # G-E2 应为 skip（而不是 auto-commit 或 commit-skip）
        self.assertEqual(ge2_actions[0].get("action", ""), "skip",
                         "G-E2 动作应为 skip（git 不可用时不尝试提交）")
        # 验证最终状态
        final = result.get("final_status", {})
        self.assertIn("G-E2", final.get("failing_gates", []),
                     "最终状态中 G-E2 仍应在 failing_gates 中")
    
    @patch('_enforcement_monitor._locate_git', return_value='')
    def test_alert_type_matches_config_rule(self, mock_locate):
        """验证 enforcement_failure 类型在 self_awareness.json 中 level=2"""
        cfg_path = BASE / "config" / "self_awareness.json"
        with open(str(cfg_path), 'r', encoding='utf-8') as f:
            cfg = json.load(f)
        rules = cfg.get("alert_levels", {}).get("rules", {})
        self.assertIn("enforcement_failure", rules,
                     "self_awareness.json 应包含 enforcement_failure 规则")
        self.assertEqual(rules["enforcement_failure"], 2,
                         "enforcement_failure 等级应为 2（推送）")

if __name__ == '__main__':
    suite = unittest.TestLoader().loadTestsFromTestCase(TestGE2GitNotFound)
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    sys.exit(0 if result.wasSuccessful() else 1)
