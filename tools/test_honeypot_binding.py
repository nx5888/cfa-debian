#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
test_honeypot_binding.py — Honeypot 端口绑定单元测试 (Mock Socket)

覆盖场景（对应 CHECKER 审计 Q2-Critical）：
1. 首选端口绑定成功
2. 首选失败 + 白名单降级成功
3. 所有白名单端口均失败 → Critical 日志 + socket 置 None
"""
import sys, os, unittest, socket, logging, io
from unittest.mock import patch, MagicMock

# 禁用日志输出
logging.disable(logging.CRITICAL)

class TestHoneypotBinding(unittest.TestCase):

    def setUp(self):
        # 清除可能已导入的模块缓存
        for mod in list(sys.modules.keys()):
            if 'honeypot' in mod:
                del sys.modules[mod]
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

    def _make_honeypot(self, port):
        """创建 HoneypotService 实例"""
        from _honeypot import HoneypotService
        return HoneypotService(port=port)

    @patch('socket.socket')
    def test_first_port_success(self, mock_socket):
        """场景1: 首选端口绑定成功"""
        mock_sock = MagicMock()
        mock_socket.return_value = mock_sock
        
        hp = self._make_honeypot(8080)
        hp.run()
        
        # 验证 bind 被调用且参数正确
        mock_sock.bind.assert_called_once_with(('0.0.0.0', 8080))
        mock_sock.listen.assert_called_once_with(5)
        self.assertTrue(hp._running)
        self.assertEqual(hp.port, 8080)

    @patch('socket.socket')
    def test_fallback_port_success(self, mock_socket):
        """场景2: 首选端口失败 → 白名单降级成功"""
        mock_sock = MagicMock()
        # 首次 bind 失败（EACCES），第二次成功
        mock_sock.bind.side_effect = [
            OSError(10013, "Permission denied"),  # 首选端口失败
            None,  # 降级端口成功
        ]
        mock_socket.return_value = mock_sock
        
        hp = self._make_honeypot(22)  # 低端口
        hp.run()
        
        # 验证 bind 被调用两次：首选 + 降级
        self.assertEqual(mock_sock.bind.call_count, 2)
        # 第二次调用应使用白名单中的高位端口
        args, _ = mock_sock.bind.call_args
        self.assertGreater(args[0][1], 1024)  # 高位端口
        self.assertTrue(hp._running)

    @patch('socket.socket')
    def test_all_ports_fail(self, mock_socket):
        """场景3: 所有白名单端口均失败"""
        mock_sock = MagicMock()
        # 所有端口都返回权限错误
        mock_sock.bind.side_effect = OSError(10013, "Permission denied")
        mock_socket.return_value = mock_sock
        
        hp = self._make_honeypot(22)
        hp.run()
        
        # 验证 socket 被关闭，running 为 False
        self.assertFalse(hp._running)
        self.assertIsNone(hp._sock)
        # bind 被调用了多次（首选 + 白名单所有端口）
        self.assertGreater(mock_sock.bind.call_count, 1)


if __name__ == '__main__':
    unittest.main()
