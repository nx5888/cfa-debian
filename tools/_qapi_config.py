# -*- coding: utf-8 -*-
"""
_qapi_config.py — CFA 共享 API 配置模块

跨系统迁移时只需修改此文件（或设置环境变量），所有脚本自动生效。

用法：
  from tools._qapi_config import get_api_hosts

主机 Fallback 链（按优先级，IP 不可达自动切换）：
  1. 10.0.0.11:8080       (VM Chat2API — 默认最快最稳，模型最全)
  2. 100.118.135.19:8080  (Tailscale 虚拟网 fallback)
"""

import os
from typing import List, Tuple

# ── API 配置（环境变量优先） ──
# 主主机（10.0.0.11 VM Chat2API，模型最全最快）
DEFAULT_HOST = os.environ.get("QWEN_API_HOST", "10.0.0.11")
DEFAULT_PORT = os.environ.get("QWEN_API_PORT", "8080")
DEFAULT_KEY = os.environ.get(
    "QWEN_API_KEY",
    "sk-Pt4v9XsKk0cVH7DyrzCt3ztb2npTimdfQVDigu5L4BKbBwtj",
)

# Fallback 链（环境变量覆盖，格式: host1:port1:key1,host2:port2:key2）
_default_fallback = (
    "100.118.135.19:8080:sk-Pt4v9XsKk0cVH7DyrzCt3ztb2npTimdfQVDigu5L4BKbBwtj"
)
FALLBACK_RAW = os.environ.get("QWEN_FALLBACK_HOSTS", _default_fallback)


def parse_hosts(raw: str) -> List[Tuple[str, str, str]]:
    """解析 host:port:key 列表"""
    if not raw or not raw.strip():
        return []
    hosts = []
    for entry in raw.split(","):
        parts = entry.strip().split(":")
        if len(parts) >= 3:
            key = ":".join(parts[2:])
            hosts.append((parts[0], parts[1], key))
    return hosts


def get_api_hosts() -> List[Tuple[str, str, str]]:
    """获取完整 API 主机列表（主 + fallback）"""
    hosts = [(DEFAULT_HOST, DEFAULT_PORT, DEFAULT_KEY)]
    hosts.extend(parse_hosts(FALLBACK_RAW))
    return hosts


# ── 模型映射 ──
# 10.0.0.11:8080 实测可用模型（2026-06-19）
AVAILABLE_MODELS = [
    "Qwen3.7-Max", "Qwen3.6", "Qwen3-Max", "Qwen3.5-Flash", "Qwen3-Coder",
    "Qwen3-Max-Thinking-Preview",
    "deepseek-v4-pro", "deepseek-v4-flash", "deepseek-v4-flash-think",
    "deepseek-v4-flash-search", "deepseek-v4-pro-think",
    "deepseek-v4-flash-think-search", "deepseek-v4-pro-search",
    "deepseek-v4-pro-think-search",
    "GLM-5.1",
    # 不可用（超时/500）：Kimi-K2.6, MiMo-V2.5-Pro, MiMo-V2.5, MiMo-V2-Flash,
    # GLM-5-Turbo, GLM-5V-Turbo, GLM-5, GLM-4.7
]

# ── 响应清洗（Chat2API 偶发返回 HTML 错误页/拒绝回答/空响应） ──
_REJECT_PATTERNS = [
    "我不能", "无法回答", "我无法", "抱歉，我",
    "作为AI", "作为一个人工智能",
    "I cannot", "I'm sorry", "sorry, I",
]
_HTML_PATTERNS = ["<div", "<html", "<!DOCTYPE", "&lt;", "&gt;"]

def validate_response(text: str) -> bool:
    """验证 Chat2API 返回内容是否有效，过滤 HTML/拒绝/空响应"""
    if not text or len(text.strip()) < 10:
        return False
    for pat in _HTML_PATTERNS:
        if pat in text:
            return False
    for pat in _REJECT_PATTERNS:
        if pat in text:
            return False
    return True

# 模型链（10.0.0.11:8080 — 2026-06-19 实测）
# 可用：Qwen3.7-Max, Qwen3.6, Qwen3-Max, Qwen3.5-Flash, Qwen3-Coder,
#       deepseek-v4-pro(1s), deepseek-v4-flash(2s), deepseek-v4-flash-search,
#       deepseek-v4-pro-think(1.2s), deepseek-v4-flash-think(3s), GLM-5.1
# 不可用：Kimi-K2.6/超时, MiMo全系/500, GLM-5-Turbo/GLM-4.7/错误
MODEL_CHAIN = {
    "default":  ["deepseek-v4-pro", "deepseek-v4-flash", "Qwen3.7-Max", "Qwen3.6", "GLM-5.1"],
    "fast":     ["deepseek-v4-pro", "deepseek-v4-flash", "Qwen3.7-Max", "Qwen3.5-Flash", "Qwen3.6"],
    "coder":    ["deepseek-v4-pro", "deepseek-v4-flash", "Qwen3.7-Max", "Qwen3-Coder", "Qwen3.6"],
    "scheme":   ["deepseek-v4-pro", "deepseek-v4-flash", "Qwen3.7-Max", "Qwen3.6", "GLM-5.1"],
    "debug":    ["deepseek-v4-pro", "deepseek-v4-flash-think", "deepseek-v4-flash-search", "Qwen3.7-Max", "Qwen3-Max-Thinking-Preview"],
    "thinking": ["deepseek-v4-pro", "deepseek-v4-flash-think", "deepseek-v4-pro-think", "Qwen3.7-Max", "Qwen3-Max-Thinking-Preview", "deepseek-v4-pro-think-search"],
    "search":   ["deepseek-v4-flash-search", "deepseek-v4-pro-search", "deepseek-v4-flash-think-search", "deepseek-v4-pro-think-search"],
}
