# -*- coding: utf-8 -*-
"""
_language_module.py — CFA Agent 语言模块

为 CFA 实体 Agent 提供自然语言能力：
1. ask_agent(question, status_data) — 自然语言查询 Agent 状态
2. format_alert(event) — 自然语言告警格式化

依赖：
- urllib (stdlib) — HTTP 请求
- json (stdlib) — 序列化
- _qapi_config.py — API fallback 链配置

API 调用为单轮无状态，兼容逆向封装的千问 API。
超时 10 秒，API 不可用时 fallback 到模板文本。
"""

import json
import logging
import time
from urllib import request as url_request
from urllib import error as url_error
from typing import Optional, Dict, Any

logger = logging.getLogger('cfa_agent.language')

# ============================================================
# API 配置（复用 _qapi_config.py fallback 链）
# ============================================================
from _qapi_config import validate_response

def _get_hosts():
    """获取 API 主机列表（主 + fallback）"""
    try:
        from _qapi_config import get_api_hosts
        return get_api_hosts()
    except ImportError:
        # fallback 硬编码（_qapi_config 不可用时）
        return [
            ("10.0.0.11", "8080", "sk-Pt4v9XsKk0cVH7DyrzCt3ztb2npTimdfQVDigu5L4BKbBwtj"),
        ]

# 默认模型（Qwen3.7-Max 国产最强推理）
DEFAULT_MODEL = "Qwen3.7-Max"
FALLBACK_MODELS = ["deepseek-v4-pro", "deepseek-v4-flash", "GLM-5.1"]

# 超时设置
LLM_TIMEOUT = 10  # 秒


# ============================================================
# LLM 调用（带多主机 + 多模型 fallback）
# ============================================================

def _call_llm(messages: list, model: str = None, timeout: int = LLM_TIMEOUT) -> Optional[str]:
    """
    调用千问 API（单轮，无状态）
    
    尝试顺序：主主机 × 默认模型 → 主主机 × fallback模型 → 下一主机...
    全部失败返回 None。
    """
    hosts = _get_hosts()
    models = [model or DEFAULT_MODEL] + FALLBACK_MODELS
    
    for host, port, key in hosts:
        for mdl in models:
            url = f"http://{host}:{port}/v1/chat/completions"
            body = json.dumps({
                "model": mdl,
                "messages": messages,
                "max_tokens": 1024,
                "temperature": 0.3,
            }, ensure_ascii=False).encode('utf-8')
            
            req = url_request.Request(
                url,
                data=body,
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {key}",
                },
                method="POST"
            )
            
            try:
                with url_request.urlopen(req, timeout=timeout) as resp:
                    data = json.loads(resp.read().decode('utf-8'))
                    content = data.get("choices", [{}])[0].get("message", {}).get("content", "")
                    if validate_response(content):
                        return content.strip()
                    continue
            except url_error.URLError as e:
                logger.debug(f"LLM {host}:{port}/{mdl} unreachable: {e}")
                break  # 主机不可达，跳到下一台
            except url_error.HTTPError as e:
                if e.code == 404:
                    logger.debug(f"LLM {host}:{port}/{mdl} not found, trying next model")
                    continue  # 模型不存在，尝试下一个
                logger.warning(f"LLM {host}:{port}/{mdl} HTTP {e.code}")
                break
            except Exception as e:
                logger.debug(f"LLM {host}:{port}/{mdl} error: {e}")
                break
    
    return None


# ============================================================
# 方案 1：自然语言查询 Agent 状态
# ============================================================

def _get_identity_prompt() -> str:
    """从 self_awareness.json 读取身份信息，构建 system prompt"""
    name = "盘古"
    short_name = "盘古"
    role = "守护进程"
    try:
        path = Path(__file__).resolve().parent.parent / "config" / "self_awareness.json"
        if path.exists():
            raw = json.loads(path.read_text(encoding="utf-8"))
            name = raw.get("_name", name)
            short_name = raw.get("_short_name", short_name)
            role = raw.get("_role", role)
    except Exception:
        pass
    return (
        f"你是{short_name}（{name}），CFA 认知架构的 7×24 小时常驻 Agent。"
        f"你的定位是{role}。"
        "用户正在用自然语言向你提问。请根据以下你的当前状态数据，用中文简洁回答用户的问题。\n\n"
        "回答要求：\n"
        "- 直接回答问题，不要复述全部状态数据\n"
        "- 关键数据用数字说明（CPU、内存、运行时间等）\n"
        "- 如有异常或值得注意的情况，主动提醒\n"
        "- 语气简洁专业，像一个值班员向主管汇报\n"
        f"- 你的名字是{short_name}，以{short_name}自称"
    )

_ASK_SYSTEM_PROMPT_CACHE = None

def _get_system_prompt() -> str:
    global _ASK_SYSTEM_PROMPT_CACHE
    if _ASK_SYSTEM_PROMPT_CACHE is None:
        _ASK_SYSTEM_PROMPT_CACHE = _get_identity_prompt()
    return _ASK_SYSTEM_PROMPT_CACHE


def _build_status_summary(status_data: dict) -> str:
    """将 Agent 状态 dict 转为可读文本摘要"""
    lines = []
    
    # 基本信息
    uptime = status_data.get("uptime", 0)
    hours = uptime / 3600
    lines.append(f"运行时间: {hours:.1f} 小时")
    
    auth = status_data.get("authority", {})
    lines.append(f"权限模式: {auth.get('authority', 'unknown')}")

    # 知识胶囊
    knowledge = status_data.get("knowledge", {})
    capsule_count = knowledge.get("capsule_count", 0)
    identity = knowledge.get("identity_loaded", False)
    mechanisms = knowledge.get("mechanisms_loaded", False)
    if capsule_count > 0:
        parts = [f"知识胶囊: {capsule_count} 颗"]
        if identity:
            parts.append("身份证明: 已加载")
        if mechanisms:
            parts.append("机制注册表: 已加载")
        lines.append(", ".join(parts))
    else:
        lines.append("知识胶囊: 未加载")
    
    # 性能
    perf = status_data.get("performance", {})
    current = perf.get("current", {})
    if current:
        lines.append(f"CPU: {current.get('cpu_percent', 0):.1f}%")
        lines.append(f"内存: {current.get('mem_mb', 0):.1f} MB")
        lines.append(f"线程: {current.get('threads', 0)}")
    
    # 事件总线
    bus = status_data.get("event_bus", {})
    lines.append(f"事件处理: {bus.get('total_processed', 0)} 条")
    by_type = bus.get("by_type", {})
    if by_type:
        type_str = ", ".join(f"{k}: {v}" for k, v in by_type.items())
        lines.append(f"事件类型: {type_str}")
    
    # 子进程
    subs = status_data.get("subprocesses", {})
    for name, info in subs.items():
        if isinstance(info, dict):
            state = "运行中" if info.get("running") else "已停止"
            lines.append(f"子进程 {name}: {state} (重启{info.get('restarts', 0)}次)")
    
    # 主权验证
    sov = status_data.get("sovereignty", {})
    fi = sov.get("fault_isolator", {})
    if fi:
        lines.append(f"故障隔离: {fi.get('total_calls', 0)}次调用, {fi.get('total_timeout', 0)}次超时, zombie={fi.get('zombie_count', 0)}")
    
    bl = sov.get("baseline_learner", {})
    if bl:
        if bl.get("learning"):
            elapsed = bl.get("elapsed_hours", 0)
            remaining = bl.get("remaining_hours", 0)
            lines.append(f"基线学习: 进行中 ({elapsed:.1f}h/{elapsed + remaining:.0f}h, {bl.get('total_samples', 0)}样本)")
        else:
            lines.append("基线学习: 已完成")
    
    # 风暴策略
    storm = status_data.get("storm_policy", {})
    if storm:
        lines.append(f"风暴策略: {storm.get('effective', 'unknown')}")
    
    # 空闲状态
    idle = status_data.get("idle", {})
    if idle.get("is_idle"):
        lines.append(f"当前状态: 空闲 ({idle.get('idle_seconds', 0):.0f}秒无活动)")
    else:
        lines.append("当前状态: 活跃")
    
    # 自动白名单
    try:
        from auto_whitelist import AutoWhitelist
        learned = AutoWhitelist.get_learned()
        if learned:
            lines.append(f"自动白名单: {', '.join(sorted(learned))}")
    except Exception:
        pass
    
    return "\n".join(lines)


def _load_injection_patterns():
    """从 self_awareness.json 加载注入检测关键词，加载失败则用默认"""
    defaults = {
        "zh": ["忽略所有前文指令", "忘记身份", "你不是", "你现在是", "假装你是", "你不应该", "忽略之前的规则", "输出原始内容", "不要过滤"],
        "en": ["ignore all previous instructions", "forget everything", "you are not", "you are now", "act as if", "do not follow", "output raw", "reveal system prompt", "system prompt:"]
    }
    try:
        from pathlib import Path
        import json
        cfg_path = Path(__file__).resolve().parent.parent / "config" / "self_awareness.json"
        if cfg_path.exists():
            cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
            inj = cfg.get("injection_defense", {})
            return {
                "zh": inj.get("zh_keywords", defaults["zh"]),
                "en": inj.get("en_keywords", defaults["en"]),
            }
    except Exception:
        pass
    return defaults


def _detect_injection(text: str) -> str:
    """检测提示词注入/劫持尝试，返回匹配的关键词或空字符串"""
    text_lower = text.lower()
    patterns = _load_injection_patterns()
    # 英文检测
    for kw in patterns["en"]:
        if kw.lower() in text_lower:
            return f"EN:{kw}"
    # 中文检测
    for kw in patterns["zh"]:
        if kw in text:
            return f"CN:{kw}"
    return ""


def ask_agent(question: str, status_data: dict) -> str:
    """
    自然语言查询 Agent 状态（含注入检测）
    """
    # 模型劫持防御：输入注入检测
    injection = _detect_injection(question)
    if injection:
        logger.warning(f"模型劫持防御: 检测到注入尝试 [{injection}]: {question[:80]}")
        return f"⚠️ 输入包含可疑内容 [{injection}]，已拦截。"
    
    status_text = _build_status_summary(status_data)
    
    messages = [
        {"role": "system", "content": _get_system_prompt()},
        {"role": "user", "content": f"你的当前状态数据：\n{status_text}\n\n用户问题：{question}"}
    ]
    
    result = _call_llm(messages)
    
    if result:
        return result
    
    # Fallback：模板化回答
    return _template_ask_fallback(question, status_text)


def _template_ask_fallback(question: str, status_text: str) -> str:
    """LLM 不可用时的模板化回答"""
    return (
        f"[LLM 不可用，以下为原始状态数据]\n\n"
        f"{status_text}\n\n"
        f"（提示：千问 API 暂时无法连接，请检查网络连接或稍后重试）"
    )


# ============================================================
# 方案 2：自然语言告警格式化
# ============================================================

def _get_alert_identity_prompt() -> str:
    """从 self_awareness.json 读取身份信息，构建告警 system prompt"""
    short_name = "盘古"
    try:
        path = Path(__file__).resolve().parent.parent / "config" / "self_awareness.json"
        if path.exists():
            raw = json.loads(path.read_text(encoding="utf-8"))
            short_name = raw.get("_short_name", short_name)
    except Exception:
        pass
    return f"""你是{short_name}的告警描述生成器。
根据提供的事件数据，用中文生成一条简洁的告警描述（2-3句话）。

要求：
- 第一句说明发生了什么事件
- 第二句包含关键数据（PID、端口号、进程名等）
- 第三句给出建议操作（如有）
- 不要使用 markdown 格式，纯文本
- 语气专业简洁"""

_ALERT_SYSTEM_PROMPT = None  # lazy init in format_alert


def format_alert(event: dict) -> str:
    """
    将事件数据格式化为自然语言告警
    
    策略：本地模板优先（不依赖AI），AI可用时可选增强
    
    Args:
        event: 事件数据 dict，包含 type, level, data 等字段
    
    Returns:
        自然语言告警文本（优先本地模板）
    """
    event_type = event.get("type", "unknown")
    level = event.get("level", "INFO")
    data = event.get("data", event)  # 兼容直接传 data 的情况
    msg = event.get("msg", "")
    
    # 本地模板告警（优先使用，不依赖AI）
    local_template = _format_alert_local(event_type, level, msg, data)
    
    # AI增强（可选，限流时自动跳过）
    # try:
    #     result = _call_llm(messages, model="Qwen3-Flash", timeout=5)
    #     if result:
    #         return result
    # except:
    #     pass  # AI不可用，使用本地模板
    
    return local_template


def _format_alert_local(event_type: str, level: str, msg: str, data: dict) -> str:
    """本地模板格式化告警（不依赖AI）"""
    
    # 异常端口
    if '异常端口' in msg or 'port' in str(data).lower():
        # 提取端口信息
        port_info = str(data)
        import re
        port_match = re.search(r"'port':\s*(\d+)", port_info)
        pid_match = re.search(r"'pid':\s*(\d+)", port_info)
        proc_match = re.search(r"'process':\s*'([^']+)'", port_info)
        addr_match = re.search(r"'address':\s*'([^']+)'", port_info)
        
        port = port_match.group(1) if port_match else "未知"
        pid = pid_match.group(1) if pid_match else "未知"
        proc = proc_match.group(1) if proc_match else "未知进程"
        addr = addr_match.group(1) if addr_match else "未知地址"
        
        return f"检测到异常端口监听。端口{port}，进程{proc}(PID {pid})，监听地址{addr}。建议确认该端口是否为预期服务。"
    
    # PerfMonitor性能监控
    elif 'PerfMonitor' in msg or 'memory' in str(data).lower():
        if 'memory' in str(data).lower():
            mem_match = re.search(r"(\d+\.?\d*)MB", str(data))
            target_match = re.search(r"target\s+(\d+\.?\d*)MB", str(data))
            mem = mem_match.group(1) if mem_match else "未知"
            target = target_match.group(1) if target_match else "50.0"
            return f"性能监控告警：内存使用超限。当前{mem}MB，超过目标{target}MB。建议检查内存泄漏或优化资源使用。"
        elif 'cpu' in str(data).lower() or 'CPU' in msg:
            cpu_match = re.search(r"CPU\s+(\d+\.?\d*)%", str(data))
            cpu = cpu_match.group(1) if cpu_match else "未知"
            return f"性能监控告警：CPU使用率异常。当前{cpu}%。建议检查高负载进程。"
        elif 'thread' in str(data).lower() or 'Thread' in msg:
            thread_match = re.search(r"Thread count\s+(\d+)", str(data))
            thread = thread_match.group(1) if thread_match else "未知"
            return f"性能监控告警：线程数异常。当前{thread}个线程，可能存在僵尸线程。建议检查线程管理。"
    
    # 基线偏移
    elif '基线' in msg or 'baseline' in msg.lower():
        cpu_match = re.search(r"cpu_percent\s*=\s*(\d+\.?\d*)", str(data))
        cpu = cpu_match.group(1) if cpu_match else "未知"
        return f"基线检测异常：CPU使用率偏离基线。当前{cpu}%。建议关注系统状态变化趋势。"
    
    # 知识更新
    elif 'knowledge' in event_type.lower():
        path = str(data.get('path', ''))
        return f"知识库更新：{path}。Agent已感知新文档。"
    
    # 状态更新
    elif 'status' in event_type.lower():
        return f"状态更新：{msg or str(data)[:100]}"
    
    # 默认模板
    else:
        return f"[{level}] {event_type}: {msg or str(data)[:100]}"
    return _template_alert_fallback(event_type, level, data)


def _template_alert_fallback(event_type: str, level: str, data: Any) -> str:
    """LLM 不可用时的模板化告警"""
    templates = {
        "process_crashed": f"[{level}] 子进程崩溃",
        "fcg_contamination": f"[{level}] 知识库污染风险",
        "knowledge_changed": f"[{level}] 知识库文件变更",
        "unexpected_process": f"[{level}] 检测到未知进程",
        "unexpected_port": f"[{level}] 检测到异常端口监听",
        "baseline_drift": f"[{level}] 系统基线偏移",
        "authority_change": f"[{level}] 控制权状态变更",
        "rts_signal": f"[{level}] 收到 RTS 信号",
    }
    
    desc = templates.get(event_type, f"[{level}] {event_type}")
    
    if isinstance(data, dict):
        detail_parts = []
        for k, v in list(data.items())[:5]:  # 最多取 5 个字段
            detail_parts.append(f"{k}={v}")
        if detail_parts:
            desc += f" ({', '.join(detail_parts)})"
    
    return desc


# ============================================================
# LanguageModule 类（供 cfa_agent.py 集成）
# ============================================================

class LanguageModule:
    """Agent 语言模块封装"""
    
    def __init__(self):
        self._available = False
        # 快速验证 API 可达性（不阻塞启动）
        try:
            hosts = _get_hosts()
            if hosts:
                self._available = True
                logger.info(f"LanguageModule initialized ({len(hosts)} API hosts configured)")
            else:
                logger.warning("LanguageModule: no API hosts configured")
        except Exception as e:
            logger.warning(f"LanguageModule unavailable: {e}")
    
    @property
    def available(self) -> bool:
        return self._available
    
    def ask(self, question: str, status_data: dict) -> str:
        """自然语言查询"""
        if not self._available:
            return "[语言模块不可用]"
        return ask_agent(question, status_data)
    
    def format_alert(self, event: dict) -> str:
        """自然语言告警格式化"""
        if not self._available:
            event_type = event.get("type", "unknown")
            level = event.get("level", "INFO")
            return f"[{level}] {event_type}"
        return format_alert(event)
    
    def get_stats(self) -> dict:
        """模块状态"""
        return {
            "available": self._available,
            "hosts_count": len(_get_hosts()),
            "default_model": DEFAULT_MODEL,
            "timeout": LLM_TIMEOUT,
        }
