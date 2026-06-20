#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
_rts_signal_push.py — 信号推送器
=================================
仅推送"实时"信号到企业微信/DingTalk/自定义 Webhook。
推送内容包含：完整裁决依据 + 完整原始技术信号全文。
"""
import json, time, logging, urllib.request
from typing import Dict
from pathlib import Path

logger = logging.getLogger("cfa.rts.push")

WEBHOOK_URL_TEMPLATE = "https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key={key}"
DEFAULT_WEBHOOK_KEY = "834cca7c-8c6b-431e-8f63-9efb9e1b8e26"


def _load_webhook_config() -> dict:
    """Load webhook config from disk (same file as GUI saves to)"""
    try:
        fp = Path(__file__).parent.parent / "_cache" / "rts_webhook.json"
        if fp.exists():
            return json.loads(fp.read_text(encoding="utf-8"))
    except Exception:
        pass
    return {"enabled": False, "wechat_webhook": "", "custom_webhook": "", "token": "cfa4619"}


def _send_webhook(url: str, payload: dict) -> bool:
    """Send HTTP POST to webhook URL. Returns True on success."""
    try:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
        resp = urllib.request.urlopen(req, timeout=10)
        return resp.status == 200
    except Exception as e:
        logger.warning(f"Webhook POST failed: {e}")
        return False


def _build_wechat_markdown(decision: dict) -> str:
    """Build WeChat markdown message with complete signal data."""
    sig = decision.get("signal", {})
    symbol = sig.get("symbol", "")
    name = sig.get("name", "")
    direction = sig.get("direction", "BUY")
    level = decision.get("decision_level", "?")
    score = decision.get("final_score", 0)
    price = sig.get("price", 0)
    indicator = sig.get("indicator", "")
    period = sig.get("period", "")
    stars = sig.get("stars", 0)
    memo = sig.get("memo", "")
    date = sig.get("date", sig.get("signal_date", ""))
    
    emoji = "📈" if direction == "BUY" else "📉"
    dir_cn = "买入" if direction == "BUY" else "卖出"
    
    msg = f"""## {emoji} RTS 实时信号推送

> **{symbol} {name}** | {dir_cn} | **{level}** | 评分: {score:.3f}

**原始技术信号**:
- 指标: {indicator} | 周期: {period} | 星级: {stars}
- 价格: {price} | 行情日期: {date}
- 描述: {memo}

**裁决依据**:
"""
    components = decision.get("components", {})
    if components:
        msg += f"- 融合评分: {components.get('fusion_score', 0):.3f}\n"
        msg += f"- FCG评分: {components.get('fcg_score', 0):.3f} (信任度: {components.get('fcg_trust', 0):.2f})\n"
        msg += f"- 新闻情绪: {components.get('news_sentiment', 0):.3f}\n"
        msg += f"- 历史胜率: {components.get('history_win_rate', 0):.1%}\n"
        msg += f"- 时间衰减: {components.get('time_decay', 0):.3f}\n"
    else:
        msg += "- (无详细依据)\n"
    
    msg += f"\n> 裁决时间: {time.strftime('%Y-%m-%d %H:%M:%S')}"
    return msg


class SignalPusher:
    def __init__(self):
        from _rts_config import PUSH
        self.cfg = PUSH
        self._event_bus_ready = False
        self._init_channels()

    def _init_channels(self):
        """Initialize push channels: EventBus (ZMQ) for desktop notifications."""
        import os
        if os.environ.get("CFA_PROCESS_ROLE") == "gui":
            logger.debug("SignalPusher: GUI process, skipping EventBus")
            return
        try:
            from _event_bus import push_to_agent
            self._push_event = push_to_agent
            self._event_bus_ready = True
        except Exception as e:
            logger.warning(f"EventBus push unavailable: {e}")

    def push(self, decision: dict) -> dict:
        """Push ONE signal to all configured webhook channels.
        Only pushes real-time signals (live_status == "实时")."""
        result = {"wechat_ok": False, "custom_ok": False, "desktop_ok": False}
        
        sig = decision.get("signal", {})
        symbol = sig.get("symbol", "")
        direction = sig.get("direction", "BUY")
        score = decision.get("final_score", 0)
        memo = sig.get("memo", "")

        # Load webhook config (fresh each push to pick up GUI changes)
        cfg = _load_webhook_config()
        if not cfg.get("enabled"):
            return result

        # Build complete push payload
        push_payload = {
            "type": "rts_signal",
            "live_status": "实时",
            "symbol": symbol,
            "name": sig.get("name", ""),
            "direction": direction,
            "level": decision.get("decision_level", ""),
            "score": round(score, 3),
            "price": sig.get("price", 0),
            "indicator": sig.get("indicator", ""),
            "period": sig.get("period", ""),
            "stars": sig.get("stars", 0),
            "memo": memo,
            "date": sig.get("date", sig.get("signal_date", "")),
            "signal_id": sig.get("signal_id", ""),
            "components": decision.get("components", {}),
            "timestamp": time.time(),
        }

        # WeChat webhook
        wechat_url = cfg.get("wechat_webhook", "").strip()
        if wechat_url:
            try:
                markdown = _build_wechat_markdown(decision)
                wc_payload = {
                    "msgtype": "markdown",
                    "markdown": {"content": markdown}
                }
                result["wechat_ok"] = _send_webhook(wechat_url, wc_payload)
            except Exception as e:
                logger.warning(f"WeChat push error: {e}")

        # Custom/DingTalk webhook
        custom_url = cfg.get("custom_webhook", "").strip()
        if custom_url:
            try:
                result["custom_ok"] = _send_webhook(custom_url, push_payload)
            except Exception as e:
                logger.warning(f"Custom webhook error: {e}")

        # Desktop notification via EventBus (ZMQ)
        if self._event_bus_ready:
            try:
                notify = {
                    "type": "rts_signal_high",
                    "data": push_payload,
                    "priority": 8
                }
                self._push_event("rts_signal_high", notify, 8, "rts_push")
                result["desktop_ok"] = True
            except Exception as e:
                logger.warning(f"Desktop push failed: {e}")

        return result

    def push_all(self, decisions: list) -> dict:
        """Push all HIGH-level, 实时-only decisions."""
        results = []
        for d in decisions:
            sig = d.get("signal", {})
            # Only push HIGH decisions
            if d.get("decision_level") != "HIGH":
                continue
            # Only push 实时 signals — 回测 signals are pollution for live trading
            live_status = sig.get("live_status", "回测")
            if live_status != "实时":
                continue
            results.append(self.push(d))
        return {"pushed": len(results), "details": results}
