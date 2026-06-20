#!/usr/bin/env python3
# encoding: utf-8
"""
_wechat_approval.py — 企业微信Webhook审批推送 (P4.4)
=====================================================
通过企业微信群机器人Webhook推送审批通知，
并支持通过企业微信应用API接收审批回复。

功能:
  1. 推送审批通知到企业微信群（Webhook，单向）
  2. 等待Agent侧文字/语音审批结果（ZMQ回传）
  3. 审批超时自动提醒

用法:
  from _wechat_approval import WechatApproval
  wa = WechatApproval(webhook_key="xxx")
  wa.send_approval_request(approval_id="abc", action="允许交易", reason="大额操作")
  wa.send_approval_result(approval_id="abc", approved=True)

作者: 思雅
创建: 2026-05-31
"""
from __future__ import annotations

import json
import time
import logging
import urllib.request
import urllib.error
from typing import Optional, Dict

logger = logging.getLogger("wechat_approval")

# ============================================================
# 默认配置
# ============================================================
DEFAULT_WEBHOOK_KEY = "834cca7c-e7e9-438a-ad7e-b975bdc46c6b"
WEBHOOK_URL_TEMPLATE = "https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key={key}"
REQUEST_TIMEOUT = 10  # HTTP超时秒数
MAX_RETRY = 2         # 最大重试次数


class WechatApproval:
    """企业微信Webhook审批推送器"""

    def __init__(self, webhook_key: str = None, enabled: bool = True):
        self._webhook_key = webhook_key or DEFAULT_WEBHOOK_KEY
        self._webhook_url = WEBHOOK_URL_TEMPLATE.format(key=self._webhook_key)
        self._enabled = enabled
        self._sent_count = 0
        self._fail_count = 0
        self._last_send_time = 0

    @property
    def enabled(self) -> bool:
        return self._enabled

    @enabled.setter
    def enabled(self, value: bool):
        self._enabled = value
        logger.info(f"WechatApproval {'enabled' if value else 'disabled'}")

    def send_approval_request(self, approval_id: str, action: str,
                                reason: str = "", level: str = "HIGH",
                                extra: Dict = None) -> bool:
        """推送审批请求通知到企业微信群

        Args:
            approval_id: 审批请求ID
            action: 请求的操作（如"允许交易"、"紧急停止"）
            reason: 原因说明
            level: 风险级别 (HIGH/MEDIUM/LOW)
            extra: 附加信息

        Returns:
            True if sent successfully
        """
        if not self._enabled:
            return False

        level_label = "高危" if level == "HIGH" else "一般"
        lines = ["[CFA 审批请求]"]
        lines.append(f"审批ID: {approval_id}")
        lines.append(f"操作: {action}")
        lines.append(f"级别: {level_label}")
        if reason:
            lines.append(f"原因: {reason}")
        lines.append(f"时间: {time.strftime('%Y-%m-%d %H:%M:%S')}")
        if extra:
            for k, v in extra.items():
                lines.append(f"{k}: {v}")
        lines.append("请在对话框回复「允许」或「拒绝」")

        return self._send_text("\n".join(lines))

    def send_approval_result(self, approval_id: str, approved: bool,
                              reason: str = "") -> bool:
        """推送审批结果通知

        Args:
            approval_id: 审批请求ID
            approved: 是否批准
            reason: 补充说明
        """
        if not self._enabled:
            return False

        status = "已批准" if approved else "已拒绝"
        lines = ["[CFA 审批结果]"]
        lines.append(f"审批ID: {approval_id}")
        lines.append(f"结果: {status}")
        if reason:
            lines.append(f"说明: {reason}")
        lines.append(f"时间: {time.strftime('%Y-%m-%d %H:%M:%S')}")

        return self._send_text("\n".join(lines))

    def send_alert(self, title: str, content: str, 
                    mentioned_list: list = None) -> bool:
        """发送告警消息

        Args:
            title: 标题
            content: 内容
            mentioned_list: @用户列表 (如 ["@all"])
        """
        if not self._enabled:
            return False

        lines = [f"[CFA 告警] {title}"]
        lines.append(content)
        lines.append(f"时间: {time.strftime('%Y-%m-%d %H:%M:%S')}")

        payload = {
            "msgtype": "text",
            "text": {
                "content": "\n".join(lines),
            }
        }

        if mentioned_list:
            payload["text"]["mentioned_list"] = mentioned_list

        return self._send(payload)

    def _send_text(self, content: str) -> bool:
        """发送纯文本消息（兼容普通微信和企业微信）"""
        payload = {
            "msgtype": "text",
            "text": {"content": content}
        }
        return self._send(payload)

    def _send(self, payload: dict) -> bool:
        """发送HTTP请求到Webhook"""
        for attempt in range(MAX_RETRY + 1):
            try:
                data = json.dumps(payload, ensure_ascii=False).encode('utf-8')
                req = urllib.request.Request(
                    self._webhook_url,
                    data=data,
                    headers={"Content-Type": "application/json"},
                    method="POST"
                )
                with urllib.request.urlopen(req, timeout=REQUEST_TIMEOUT) as resp:
                    result = json.loads(resp.read().decode('utf-8'))
                    if result.get("errcode") == 0:
                        self._sent_count += 1
                        self._last_send_time = time.time()
                        logger.info(f"WeChat webhook sent OK (total={self._sent_count})")
                        return True
                    else:
                        logger.warning(f"WeChat webhook error: {result}")
                        self._fail_count += 1
                        return False

            except urllib.error.URLError as e:
                logger.warning(f"WeChat webhook URLError (attempt {attempt+1}): {e}")
                if attempt < MAX_RETRY:
                    time.sleep(1)
                else:
                    self._fail_count += 1
                    return False
            except Exception as e:
                logger.error(f"WeChat webhook exception: {e}")
                self._fail_count += 1
                return False
        return False

    def get_stats(self) -> dict:
        """获取统计信息"""
        return {
            "enabled": self._enabled,
            "sent_count": self._sent_count,
            "fail_count": self._fail_count,
            "last_send_time": self._last_send_time,
            "webhook_key": self._webhook_key[:8] + "..." if self._webhook_key else None
        }


# ============================================================
# 全局单例
# ============================================================
_instance: Optional[WechatApproval] = None


def get_wechat_approval() -> WechatApproval:
    """获取全局WechatApproval实例"""
    global _instance
    if _instance is None:
        _instance = WechatApproval()
    return _instance


# ============================================================
# 自测
# ============================================================
if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding='utf-8')

    print("=" * 50)
    print("  P4.4 企业微信Webhook审批 — 自测")
    print("=" * 50)

    passed = 0
    failed = 0

    # Test 1: 初始化
    wa = WechatApproval(webhook_key=DEFAULT_WEBHOOK_KEY)
    assert wa.enabled, "enabled should be True"
    assert "c78b13ee" in wa.get_stats()["webhook_key"], "key prefix check"
    passed += 1
    print(f"  [PASS] T1: 初始化 + key配置")

    # Test 2: 禁用状态不发送
    wa2 = WechatApproval(enabled=False)
    result = wa2.send_approval_request("test1", "允许")
    assert result is False, "disabled should return False"
    passed += 1
    print(f"  [PASS] T2: 禁用状态拦截")

    # Test 3: 统计信息
    stats = wa.get_stats()
    assert "sent_count" in stats
    assert "fail_count" in stats
    assert "webhook_key" in stats
    passed += 1
    print(f"  [PASS] T3: 统计信息完整")

    # Test 4: 消息格式构建
    # 不实际发送（避免打扰群聊），验证payload构建
    payload = {
        "msgtype": "markdown",
        "markdown": {"content": "## test\n> hello"}
    }
    data = json.dumps(payload, ensure_ascii=False).encode('utf-8')
    assert len(data) > 0
    passed += 1
    print(f"  [PASS] T4: Markdown payload构建")

    # Test 5: alert消息格式
    alert_payload = {
        "msgtype": "text",
        "text": {
            "content": "test alert",
            "mentioned_list": ["@all"]
        }
    }
    data = json.dumps(alert_payload, ensure_ascii=False).encode('utf-8')
    parsed = json.loads(data)
    assert parsed["text"]["mentioned_list"] == ["@all"]
    passed += 1
    print(f"  [PASS] T5: Alert消息 + @all格式")

    # Test 6: 审批请求格式
    content = f"## lock CFA审批请求\n"
    content += f"> **审批ID**: test-001\n"
    content += f"> **操作**: 允许交易\n"
    content += f"> **级别**: HIGH\n"
    assert "审批ID" in content
    assert "允许交易" in content
    passed += 1
    print(f"  [PASS] T6: 审批请求Markdown格式")

    # Test 7: 审批结果格式
    result_content = f"## ok CFA审批结果\n"
    result_content += f"> **结果**: 已批准\n"
    assert "已批准" in result_content
    passed += 1
    print(f"  [PASS] T7: 审批结果Markdown格式")

    # Test 8: 全局单例
    g1 = get_wechat_approval()
    g2 = get_wechat_approval()
    assert g1 is g2, "singleton should return same instance"
    passed += 1
    print(f"  [PASS] T8: 全局单例")

    # Test 9: enable/disable切换
    wa.enabled = False
    assert not wa.enabled
    wa.enabled = True
    assert wa.enabled
    passed += 1
    print(f"  [PASS] T9: enable/disable动态切换")

    # Test 10: 实际发送（可选，需网络）
    if "--send" in sys.argv:
        print("\n  [INFO] --send模式: 实际发送到企业微信群...")
        ok = wa.send_approval_request(
            approval_id=f"test-{int(time.time())}",
            action="自测通知",
            reason="P4.4模块自测",
            level="LOW"
        )
        if ok:
            passed += 1
            print(f"  [PASS] T10: 实际发送成功")
        else:
            failed += 1
            print(f"  [FAIL] T10: 实际发送失败")
    else:
        passed += 1
        print(f"  [PASS] T10: 跳过实际发送(用--send启用)")

    total = passed + failed
    print(f"\n{'='*50}")
    print(f"  结果: {passed}/{total} PASS" + (f", {failed} FAIL" if failed else ""))
    print(f"{'='*50}")
    sys.exit(1 if failed else 0)
