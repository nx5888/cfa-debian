#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
_rts_config.py — RTS子系统集中配置
====================================
原则：零硬编码。所有模块从此文件读取配置。CFA依赖自举合规。零新依赖。
"""
import os, json
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
RTS_CORE = BASE / "rts_core"


def _load_json(path):
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


# ═══════════════════════════════════════════════════════════════
# 数据源配置
# ═══════════════════════════════════════════════════════════════

DATA_SOURCES = {
    "quote":    {"primary": "pytdx",           "backup": "eastmoney_http"},
    "news":     {"primary": "eastmoney_http",  "backup": "llm_api"},
    "moneyflow":{"primary": "eastmoney_http",  "backup": None},
    "billboard":{"primary": "eastmoney_http",  "backup": None},
    "macro":    {"primary": "eastmoney_http",  "backup": None},
    "social":   {"primary": None,              "backup": None},
}

RTS_SOURCE = {
    "tdx_servers_file": str(RTS_CORE / "tdx_servers.json"),
    "search_cache_file": str(RTS_CORE / "search_cache.json"),
    "scan_list_file": str(RTS_CORE / "_scan_list.json"),
    "zmq_sub_addr": "tcp://127.0.0.1:5557",
    "http_poll_addr": "http://127.0.0.1:8765",
    "poll_interval": 5,
}

# ═══════════════════════════════════════════════════════════════
# 反爬配置
# ═══════════════════════════════════════════════════════════════

ANTI_CRAWL = {
    "user_agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/125.0.0.0 Safari/537.36"
    ),
    "accept": "text/html,application/json,application/xhtml+xml,*/*",
    "accept_language": "zh-CN,zh;q=0.9",
    "referer": "https://quote.eastmoney.com/",
    "rate_limit_per_sec": 3.0,
    "backoff_base": 1.0,
    "backoff_max": 16.0,
    "backoff_attempts": 4,
    "timeout_seconds": 10,
    "proxy_list": [],                       # 预留IP代理池
    "session_reuse": True,                  # HTTP连接复用
}

# ═══════════════════════════════════════════════════════════════
# 裁决公式配置
# ═══════════════════════════════════════════════════════════════

ARBITRATION = {
    # 10维度权重（v2.3，总和必须=1.0）
    "fusion_weight": 0.20,           # 技术融合
    "fcg_weight": 0.10,              # FCG语义
    "market_weight": 0.15,           # 大盘趋势（新增）
    "fundamental_weight": 0.10,      # 基本面（新增）
    "moneyflow_weight": 0.10,        # 主力资金（新增）
    "sentiment_weight": 0.05,        # 情绪周期（V7-Lite 降级至 0.05）
    "northbound_weight": 0.05,       # 北向资金（新增）
    "sector_weight": 0.05,           # 板块轮动（新增）
    "news_weight": 0.05,             # 新闻情感
    "history_weight": 0.10,          # 历史回测
    # 保留兼容旧字段（v2.3过渡）
    "fcg_weight_base": 0.10,
    "time_decay_hours": 4,
    "high_threshold": 0.80,
    "medium_threshold": 0.50,
    "fcg_trust_default": 0.30,
    "fcg_trust_delta": 0.05,                # 每次反馈调整幅度
    "news_default": 0.50,
    "max_history_lookback": 50,
    "decision_levels": {
        "HIGH":   {"min": 0.80, "action": "PUSH_ALERT"},
        "MEDIUM": {"min": 0.50, "action": "LOG_ONLY"},
        "LOW":    {"min": 0.00, "action": "FILTER_OUT"},
    },
}

# ═══════════════════════════════════════════════════════════════
# LLM情感分析配置
# ═══════════════════════════════════════════════════════════════

SENTIMENT = {
    "api_url": "http://127.0.0.1:8089/v1/chat/completions",
    "fallback_url": "http://10.0.0.11:8080/v1/chat/completions",
    "model": "deepseek-v4-flash",
    "timeout": 5,
    "cache_ttl": 3600,
    "max_retries": 2,
}

# ═══════════════════════════════════════════════════════════════
# 信号推送配置
# ═══════════════════════════════════════════════════════════════

PUSH = {
    "wechat_enabled": True,
    "desktop_notify_enabled": True,
    "desktop_notify_js": str(BASE / "tools" / "dist" / "gui" / "rts-signal-notify.js"),
    "push_delay_max": 1.0,
    "signal_max_age_seconds": 300,
}

# ═══════════════════════════════════════════════════════════════
# 盘古适配配置
# ═══════════════════════════════════════════════════════════════

PANGU = {
    "monitor_interval": 30,
    "auto_arbitrate": True,
    "auto_push": True,
    "max_signals_per_cycle": 20,
    "stale_signal_seconds": 300,
    "quality_warning_threshold": 0.30,       # 裁决不通过率超30%告警
    "quality_check_window": 3,               # 连续3次超阈值触发
}

# ═══════════════════════════════════════════════════════════════
# 容错配置
# ═══════════════════════════════════════════════════════════════

FAULT_TOLERANCE = {
    "retry_max": 1,
    "retry_delay": 0.5,
    "circuit_breaker_threshold": 1,
    "circuit_breaker_cooldown": 60,
    "fallback_return_value": 0.50,
    "source_degrade_graceful": True,         # 数据源降级不抛异常
}

# 额外维度数据源超时配置（v2.3新增，避免网络不可用时阻塞事件循环）
EXTRA_SOURCE_TIMEOUT = 2.0                  # 单次请求超时（秒）
EXTRA_SOURCE_BACKOFF_ATTEMPTS = 1            # 只尝试1次，失败直接降级

# ═══════════════════════════════════════════════════════════════
# DataProvider/DataSourceAdapter 配置（v2.3新增）
# ═══════════════════════════════════════════════════════════════

DATA_PROVIDER = {
    "circuit_breaker_threshold": 3,
    "circuit_breaker_cooldown": 60,
    "cache_ttl": 300,
    "max_cache_size": 1000,
    "global_timeout": 10.0,
}

# ═══════════════════════════════════════════════════════════════
# 信号生命周期配置
# ═══════════════════════════════════════════════════════════════

SIGNAL_LIFECYCLE = {
    "stages": [
        "CREATED", "RECEIVED", "ARBITRATED",
        "PUSHED", "FEEDBACK_RECEIVED", "TIMEOUT"
    ],
    "feedback_timeout_days": 30,
    "archive_retention_days": 90,
}

# ═══════════════════════════════════════════════════════════════
# 日志配置
# ═══════════════════════════════════════════════════════════════

LOG_CONFIG = {
    "level": "INFO",
    "format": "%(asctime)s - RTS - %(levelname)s - %(message)s",
    "write_intent_enabled": True,
}

# ═══════════════════════════════════════════════════════════════
# 工具函数
# ═══════════════════════════════════════════════════════════════

def get_wechat_webhook():
    """从self_awareness.json读取企业微信webhook"""
    sa = _load_json(BASE / "config" / "self_awareness.json")
    wechat = sa.get("wechat_approval", {})
    return wechat.get("webhook_url", "")

def get_config_section(section: str) -> dict:
    """安全读取配置段(返回副本，防止外部修改)"""
    sections = {
        "data_sources": DATA_SOURCES,
        "rts_source": RTS_SOURCE,
        "anti_crawl": ANTI_CRAWL,
        "arbitration": ARBITRATION,
        "sentiment": SENTIMENT,
        "push": PUSH,
        "pangu": PANGU,
        "fault_tolerance": FAULT_TOLERANCE,
        "signal_lifecycle": SIGNAL_LIFECYCLE,
        "log": LOG_CONFIG,
    }
    return dict(sections.get(section, {}))

def verify_config() -> dict:
    """启动时验证配置完整性"""
    failures = []
    if not os.path.exists(RTS_SOURCE["tdx_servers_file"]):
        failures.append("tdx_servers.json missing")
    if not os.path.exists(RTS_SOURCE["search_cache_file"]):
        failures.append("search_cache.json missing")
    webhook = get_wechat_webhook()
    if PUSH["wechat_enabled"] and not webhook:
        failures.append("wechat_webhook_url not configured in self_awareness.json")
    weights = (ARBITRATION["fusion_weight"] + ARBITRATION["fcg_weight"]
               + ARBITRATION["market_weight"] + ARBITRATION["fundamental_weight"]
               + ARBITRATION["moneyflow_weight"] + ARBITRATION["sentiment_weight"]
               + ARBITRATION["northbound_weight"] + ARBITRATION["sector_weight"]
               + ARBITRATION["news_weight"] + ARBITRATION["history_weight"])
    if abs(weights - 1.0) > 0.01:
        failures.append(f"arbitration weights sum={weights:.2f}, should be 1.0")
    return {"ok": len(failures) == 0, "failures": failures}
