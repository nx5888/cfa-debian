#!/usr/bin/env python3
"""
agent_worker.py — CFA 外部监工脚本 v5.1（实际状态匹配版）
============================================================

> **历史教训**：v5.0 中 `call_agent_sync()` 被作为主力执行路径，
> 但实测确认 API 隔离 session **不会执行工具**（详见 DARK_KNOWLEDGE #4）。
> v5.1 将已废弃的代码标记保留，实际有效路径仅为"通道推送"模式。

当前实际架构：
  - 脚本只负责"守夜"和"喊话"——轮询 TASK.md + channels send 推送
  - Agent 是唯一执行者——在对话框中看到任务后激活 CFA 上下文处理
  - 结单权在 Agent——手动标记 TASK.md [x] 才算闭环
  - call_agent_sync() 已确认不可用（API session 无 CFA 上下文）

用法：
  python agent_worker.py                    # 前台运行（死循环）
  python agent_worker.py --once             # 执行一次当前待办后退出
  python agent_worker.py --task "做某事"    # 已废弃（call_agent_sync 不可用）
  python agent_worker.py --daemon           # 后台模式（Windows 隐藏窗口）
"""

import argparse
import hashlib
import json
import os
import re
import socket
import subprocess
import sys
import time
import traceback
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from uuid import uuid4

import requests

# ══════════════════════════════════════════════════════════════════════
# 常量
# ══════════════════════════════════════════════════════════════════════

BASE_DIR = Path(__file__).parent.resolve()
STATE_FILE = BASE_DIR / "agent_state.json"
LOG_FILE = BASE_DIR / "qwenpaw.log"

# 轮询配置
STATE_POLL_SEC = 10        # 状态文件轮询间隔（秒）
MAX_WAIT_SEC = 600         # 任务最大等待时间（10分钟）
ERROR_SLEEP_SEC = 15       # 异常后休眠
MAX_CONSECUTIVE_ERRORS = 10  # 连续错误熔断阈值
COOLDOWN_SEC = 60          # 推送冷却窗口（秒）— 同一 hash 60s 内不重复推
REMINDER_SEC = 900         # 超时提醒间隔（秒）— 15 分钟
MAX_PUSH_COUNT = 2         # 同一 hash 最多推送次数（含初始推送）

# Agent 配置（从统一配置加载）
try:
    from _settings import get_value, get_platform_path, get_agent_config
    _agent_config = get_agent_config()
    TARGET_AGENT_ID = _agent_config.get('target_agent_id', 'rts20260428')
    FROM_AGENT_ID = _agent_config.get('from_agent_id', 'cfa_supervisor')
except Exception:
    # 回退到环境变量或硬编码
    TARGET_AGENT_ID = os.environ.get("QWENPAW_AGENT_ID", "rts20260428")
    FROM_AGENT_ID = "cfa_supervisor"

# TASK.md 默认路径（仅中央库）
# 可通过 QWENPAW_TASK_MD 环境变量覆盖
TASK_MD = Path(
    os.environ.get(
        "QWENPAW_TASK_MD",
        str(BASE_DIR.parent / "memory" / "TASK.md")
    )
)
TASK_MD_FILES = [TASK_MD]

# 任务执行结果报告
REPORT_FILE = BASE_DIR / "task_report.md"

# 唤醒模式常量（从统一配置加载）
try:
    from _settings import get_platform_path
    QWENPAW_CMD = get_platform_path('qwenpaw_cmd')
except Exception:
    # 回退到硬编码
    QWENPAW_CMD = r"D:\Program Files\QwenPaw\qwenpaw.cmd"

# 端口扫描列表（按活跃度降序排列，可自动扩展）
# 实际 QwenPaw 后端当前在 51524（PID 6876），49755 已漂移
FALLBACK_PORTS = [51524, 49755, 62424, 59669, 8088, 56731, 56732, 56733, 8081]

# 端口自动同步缓存（持久化新发现的端口）
PORTS_CACHE_FILE = BASE_DIR / "_ports_auto.json"

# 启动时从缓存恢复已发现端口
try:
    if PORTS_CACHE_FILE.exists():
        with open(PORTS_CACHE_FILE, "r", encoding="utf-8") as _f:
            _cache = json.load(_f)
        _cached_ports = _cache.get("discovered_ports", [])
        if _cached_ports:
            # 去重插入到 FALLBACK_PORTS 首位
            for _p in reversed(_cached_ports):
                if _p in FALLBACK_PORTS:
                    FALLBACK_PORTS.remove(_p)
                FALLBACK_PORTS.insert(0, _p)
            print(f"[缓存] 从 _ports_auto.json 恢复 {len(_cached_ports)} 个端口，首位: {FALLBACK_PORTS[0]}")
except Exception:
    pass


# ══════════════════════════════════════════════════════════════════════
# 工具函数
# ══════════════════════════════════════════════════════════════════════

def log(msg: str) -> None:
    """日志输出，兼容 Windows GBK 终端（过滤 emoji/装饰性符号/变体选择器）。"""
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    # 过滤 emoji 区块 (1F300-1FFFF) + 装饰符号 (2000-2BFF) + 变体选择器 (FE00-FE0F) + 其它杂项
    clean = re.sub(
        r'[\U0001F300-\U0001FFFF\U00002000-\U00002BFF\uFE00-\uFE0F\u200D\u20E3]',
        '', msg
    )
    line = f"[{ts}] {clean}"
    try:
        print(line, flush=True)
    except UnicodeEncodeError:
        safe = line.encode('ascii', errors='replace').decode('ascii')
        print(safe, flush=True)
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass


def read_state() -> Optional[Dict[str, Any]]:
    """读取 agent_state.json，返回 None 如果不存在/损坏。"""
    if not STATE_FILE.exists():
        return None
    try:
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else None
    except (json.JSONDecodeError, OSError) as e:
        log(f"WARN 读取状态文件失败: {e}")
        return None


def write_state(data: Dict[str, Any]) -> bool:
    """安全写入 agent_state.json（原子写：先写 tmp 再 rename）。"""
    tmp = STATE_FILE.with_suffix(".json.tmp")
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        tmp.replace(STATE_FILE)
        return True
    except OSError as e:
        log(f"ERROR 写入状态文件失败: {e}")
        return False


# ══════════════════════════════════════════════════════════════════════
# 端口探测
# ══════════════════════════════════════════════════════════════════════

def detect_api_base() -> str:
    """自动探测 QwenPaw HTTP REST API 地址。

    优先级：
      1. 环境变量 QWENPAW_API（完全覆盖）
      2. QwenPaw 内置 read_last_api()（从配置读取上次启动记录的端口）
      3. 扫描常见端口列表（/api/agents 可达即判有效）
      4. 回退 127.0.0.1:8088
    """
    env_url = os.environ.get("QWENPAW_API")
    if env_url:
        log(f"  > 使用环境变量 QWENPAW_API = {env_url}")
        return env_url.rstrip("/")


    # 扫描常见端口
    for port in FALLBACK_PORTS:
        base = f"http://127.0.0.1:{port}"
        if _check_api_alive(base):
            log(f"  > 端口扫描发现: {base}")
            return base

    # 所有已知端口失败 → 尝试 TCP 范围扫描发现新端口
    log("  > 已知端口全失败，启动 TCP 范围扫描...")
    new_port = _scan_qwenpaw_port_range()
    if new_port:
        log(f"  > TCP 扫描发现新端口: {new_port}")
        _update_port_discovery(new_port)
        base = f"http://127.0.0.1:{new_port}"
        return base

    log("  > 所有探测失败，回退 127.0.0.1:8088")
    return "http://127.0.0.1:8088"


def _check_api_alive(base: str) -> bool:
    """检查 API 是否存活。"""
    try:
        resp = requests.get(f"{base}/api/agents", timeout=3)
        return resp.status_code == 200
    except (requests.exceptions.ConnectionError, requests.exceptions.Timeout, requests.exceptions.HTTPError):
        return False


def _scan_tcp_ports(host: str, ports: List[int], timeout: float = 0.3) -> List[int]:
    """快速 TCP 连接扫描，返回开放端口列表。"""
    open_ports = []
    for port in ports:
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(timeout)
            result = sock.connect_ex((host, port))
            sock.close()
            if result == 0:
                open_ports.append(port)
        except OSError:
            continue
    return open_ports


def _scan_qwenpaw_port_range() -> Optional[int]:
    """TCP 快速扫描常见 QwenPaw 端口区间，找到开放端口后验证 HTTP 存活。"""
    # 常见 QwenPaw 端口区间
    ranges = [
        list(range(49750, 49761)),    # 当前实际端口区间
        list(range(62420, 62431)),    # 当前主流区间
        list(range(59660, 59681)),    # 旧端口区间
        list(range(8080, 8091)),      # 通用备选
        list(range(56730, 56735)),    # FALLBACK_PORTS 已知区间
    ]
    for port_list in ranges:
        open_ports = _scan_tcp_ports("127.0.0.1", port_list)
        for port in open_ports:
            base = f"http://127.0.0.1:{port}"
            if _check_api_alive(base):
                return port
    return None


def _update_port_discovery(new_port: int) -> None:
    """发现新端口时自动同步到持久化存储和配置。

    1. 更新 FALLBACK_PORTS 内存列表（首位）
    2. 写入 _ports_auto.json 持久化缓存
    3. 更新 CHEATSHEET.md 端口记录（安全替换）
    4. 追加 MEMORY.md 日志
    """
    # 1. 更新内存 FALLBACK_PORTS
    global FALLBACK_PORTS
    if new_port in FALLBACK_PORTS:
        FALLBACK_PORTS.remove(new_port)
    FALLBACK_PORTS.insert(0, new_port)
    log(f"  > [端口自动同步] FALLBACK_PORTS 首位已更新为 {new_port}")

    # 2. 写入持久化缓存
    try:
        cache = {
            "discovered_ports": FALLBACK_PORTS,
            "last_discovered": new_port,
            "timestamp": datetime.now().isoformat(),
        }
        with open(PORTS_CACHE_FILE, "w", encoding="utf-8") as f:
            json.dump(cache, f, ensure_ascii=False, indent=2)
        log(f"  > [端口自动同步] 缓存已写入: _ports_auto.json")
    except OSError as e:
        log(f"  > [端口自动同步] 写入缓存失败: {e}")

    # 3. 更新 CHEATSHEET.md（安全替换）
    cheatsheet = BASE_DIR.parent / "CHEATSHEET.md"
    if cheatsheet.exists():
        try:
            content = cheatsheet.read_text(encoding="utf-8")
            old_port_match = re.search(r"\*\*127\.0\.0\.1:(\d+)\*\*", content)
            if old_port_match:
                old_port = int(old_port_match.group(1))
                if old_port != new_port:
                    # 将旧端口行标记为已失效，更新当前端口
                    new_old_line = f"| ❌ 旧端口 {old_port} | 已失效 | QwenPaw 重启后端口漂移 |"
                    content = content.replace(
                        f"**127.0.0.1:{old_port}**", f"**127.0.0.1:{new_port}**"
                    )
                    content = content.replace(
                        f"--port {old_port}", f"--port {new_port}"
                    )
                    # 在第一个 | ❌ 旧端口 行前插入新失效行
                    first_old = content.find("| ❌ 旧端口")
                    if first_old != -1:
                        insert_pos = content.rfind("\n", 0, first_old)
                        if insert_pos != -1:
                            content = (
                                content[: insert_pos + 1]
                                + new_old_line + "\n"
                                + content[insert_pos + 1 :]
                            )
                    cheatsheet.write_text(content, encoding="utf-8")
                    log(f"  > [端口自动同步] CHEATSHEET.md 端口从 {old_port} 更新为 {new_port}")
                else:
                    log("  > [端口自动同步] CHEATSHEET.md 端口无须更新")
            else:
                log("  > [端口自动同步] CHEATSHEET.md 中未找到端口标记，跳过")
        except Exception as e:
            log(f"  > [端口自动同步] 更新 CHEATSHEET.md 失败: {e}")

    # 4. 追加 MEMORY.md 日志
    memory_file = BASE_DIR.parent / "MEMORY.md"
    if memory_file.exists():
        try:
            ts = datetime.now().strftime("%Y-%m-%d %H:%M")
            with open(memory_file, "a", encoding="utf-8") as f:
                f.write(
                    f"\n### ⚡ 自动发现新端口 {new_port}（{ts}）\n"
                    f"监工脚本自动扫描到新活跃端口 {new_port}，"
                    f"已自动更新 FALLBACK_PORTS 和 CHEATSHEET.md。\n"
                )
            log(f"  > [端口自动同步] MEMORY.md 已追加端口发现日志")
        except OSError as e:
            log(f"  > [端口自动同步] 追加 MEMORY.md 失败: {e}")


def _normalize_api(base: str) -> str:
    """确保 base URL 以 /api 结尾。"""
    base = base.rstrip("/")
    if not base.endswith("/api"):
        base = f"{base}/api"
    return base


# ══════════════════════════════════════════════════════════════════════
# Agent 同步调用（SSE 流式）
# ══════════════════════════════════════════════════════════════════════

def call_agent_sync(
    api_base: str,
    agent_id: str,
    text: str,
    session_id: Optional[str] = None,
    timeout: int = 300,
) -> Tuple[bool, str]:
    """通过 POST /api/agent/process (SSE 流) 同步调用 Agent。

    ⚠️ 已废弃（自 v5.1，2026-05-15）：
    ====================================
    API 隔离 session 中的 Agent 缺少 CFA 上下文（工具列表、项目结构），
    实测仅返回文字确认，不会调用任何工具（read_file / edit_file 等）。
    详见 DARK_KNOWLEDGE.md #4。

    保留代码作为历史参考，不删除。当前有效路径为 _push_via_channel()。
    ====================================

    QwenPaw API 响应格式（SSE events）：
      - data: {"status":"created", ...}
      - data: {"status":"in_progress", ...}
      - data: {"status":"completed", "type":"text", "text":"回复内容", ...}

    使用 requests 流式读取 SSE，等待 completed 事件后提取 text。

    Args:
        api_base: QwenPaw API base URL
        agent_id: 目标 Agent ID（当前: rts20260428）
        text: 任务文本
        session_id: 可选的会话ID（自动生成）
        timeout: 最大等待秒数

    Returns:
        (success: bool, response_text: str)
    """
    normalized = _normalize_api(api_base)
    sid = session_id or f"{FROM_AGENT_ID}:to:{agent_id}:{int(time.time()*1000)}:{str(uuid4())[:8]}"

    # 构造 payload（与 QwenPaw 内部 chat_with_agent 工具一致）
    payload = {
        "session_id": sid,
        "input": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": text}
                ],
            },
        ],
        "request_context": {
            "root_agent_id": FROM_AGENT_ID,
        },
    }

    headers = {
        "X-Agent-Id": agent_id,
        "Accept": "text/event-stream",
    }

    log(f"  > POST /api/agent/process -> agent={agent_id}")
    log(f"  > session_id = {sid}")
    log(f"  > timeout = {timeout}s")

    start = time.time()
    accumulated = ""

    try:
        with requests.post(
            f"{normalized}/agent/process",
            json=payload,
            headers=headers,
            timeout=timeout,
            stream=True,
        ) as resp:
            resp.raise_for_status()
            for line in resp.iter_lines(decode_unicode=True):
                if not line:
                    continue
                stripped = line.strip()

                if not stripped.startswith("data: "):
                    continue

                try:
                    event = json.loads(stripped[6:])
                except json.JSONDecodeError:
                    continue

                # 提取 text（最常用的回复载体）
                text_content = event.get("text", "")
                if text_content and text_content not in accumulated:
                    accumulated += text_content

                # 检查完成状态
                status = event.get("status", "")
                if status == "completed":
                    break
                if status == "failed":
                    error_msg = event.get("error", "Unknown error")
                    log(f"ERROR Agent 返回 failed: {error_msg}")
                    return False, f"Agent 失败: {error_msg}"

        elapsed = time.time() - start
        log(f"  < SSE 流结束，耗时 {elapsed:.1f}s，接收 {len(accumulated)} 字符")

        if accumulated:
            return True, accumulated.strip()
        return True, "(Agent 返回空内容)"

    except requests.exceptions.Timeout:
        elapsed = time.time() - start
        log(f"WARN 超时 ({elapsed:.0f}s > {timeout}s)")
        if accumulated:
            return True, accumulated.strip() + "\n\n[任务执行超时，已部分完成]"
        return False, f"API 请求超时 ({timeout}s)"
    except requests.exceptions.ConnectionError as e:
        log(f"ERROR 连接失败: {e}")
        return False, f"连接失败: {e}"
    except requests.exceptions.HTTPError as e:
        status = e.response.status_code if e.response is not None else "?"
        body = e.response.text[:300] if e.response is not None else ""
        log(f"ERROR HTTP {status}: {body}")
        return False, f"HTTP {status}: {body[:200]}"
    except Exception as e:
        log(f"ERROR 未知异常: {e}")
        log(traceback.format_exc())
        return False, f"异常: {e}"


# ══════════════════════════════════════════════════════════════════════
# 通道消息推送
# ══════════════════════════════════════════════════════════════════════
# 推送（v5.2：直接唤醒目标 Agent，不走外部通道）
# ══════════════════════════════════════════════════════════════════════


def _platform_quote(s: str) -> str:
    """
    跨平台命令行参数安全引用
    
    Windows: 双引号包裹，内部双引号转义
    Linux/macOS: 单引号包裹
    """
    import platform
    system = platform.system().lower()
    
    if system == "windows":
        # Windows cmd.exe: 双引号包裹
        return '"' + s.replace('"', '""') + '"'
    else:
        # Linux/macOS: 单引号包裹（更安全）
        return "'" + s.replace("'", "'\\''") + "'"


def _push_via_channel(task_detail: str) -> bool:
    """通过 qwenpaw agents chat --background 唤醒目标 Agent（v5.2 主力路径）。

    v5.2 架构变更：
    - 旧版（v5.1）：qwenpaw channels send → console/QQ 通道
      → 消息丢到对话历史但不触发 Agent 处理
    - 新版（v5.2）：qwenpaw agents chat --background
      → 直接唤醒目标 Agent，fire-and-forget（不等回复）
      → 不走任何外部通道，不依赖通道配置
      → 不修改 QwenPaw 任何内部文件

    流程：worker 检测 TASK.md 有待办 → agents chat → Agent 被触发
    → 走启动协议 + CFA 上下文处理 → 更新 TASK.md → 闭环

    Args:
        task_detail: 任务描述文本

    Returns:
        True 表示推送成功
    """
    message = f"[CFA 任务] {task_detail}"
    from_agent = FROM_AGENT_ID
    to_agent = TARGET_AGENT_ID

    cmd = (
        f'{_platform_quote(QWENPAW_CMD)} agents chat'
        f' --background'
        f' --from-agent {_platform_quote(from_agent)}'
        f' --to-agent {_platform_quote(to_agent)}'
        f' --text {_platform_quote(message)}'
    )

    try:
        log(f"  > [Agent推送] {from_agent} → {to_agent}")
        log(f"  > [Agent推送] 消息: {message[:80]}...")

        result = subprocess.run(
            cmd,
            shell=True,
            capture_output=True,
            encoding='utf-8',
            errors='replace',
            timeout=30,
        )

        if result.returncode == 0:
            log(f"  > [Agent推送] ✅ 成功 (exit 0)")
            return True
        else:
            log(f"  > [Agent推送] ❌ 失败 (exit {result.returncode})")
            if result.stderr:
                log(f"  > [Agent推送] stderr: {result.stderr[:200]}")
            return False

    except subprocess.TimeoutExpired:
        log("  > [Agent推送] ❌ 超时 (15s)")
        return False
    except FileNotFoundError:
        log(f"  > [Agent推送] ❌ qwenpaw.cmd 未找到: {QWENPAW_CMD}")
        return False
    except Exception as e:
        log(f"  > [Agent推送] ❌ 异常: {e}")
        return False


# ══════════════════════════════════════════════════════════════════════
# API 推送（会话历史，不可见 — v5 已废弃，保留作为回退）
# ══════════════════════════════════════════════════════════════════════

def _push_to_session(api_base: str, task_text: str) -> bool:
    """通过 API 直接推送任务到当前 Agent 会话。

    ⚠️ 已废弃（自 v5.1，2026-05-15）：
    ====================================
    API session 的推送不可见——任务消息和回复都不出现在对话框，
    Agent 无法在完整 CFA 上下文中处理。详 DARK_KNOWLEDGE.md #4。
    保留作为回退参考，不删除。
    当前有效路径为 _push_via_channel()。
    ====================================

    使用 POST /api/agent/process + 当前会话 ID，
    任务立即出现在 Agent 的对话窗口中，触发 AI 处理。
    使用 fire-and-forget 模式：POST 后确认送达即断开。

    返回 True 表示推送成功。
    """
    agent_id = TARGET_AGENT_ID
    session_id = "1778092845236"  # 旧会话 ID（_push_to_session 已废弃，保留值防 NameError）

    payload = {
        "session_id": session_id,
        "input": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": f"[CFA 通知] {task_text}"}
                ],
            },
        ],
        "request_context": {
            "root_agent_id": FROM_AGENT_ID,
        },
    }

    headers = {
        "X-Agent-Id": agent_id,
        "Accept": "text/event-stream",
    }

    try:
        resp = requests.post(
            f"{_normalize_api(api_base)}/agent/process",
            json=payload,
            headers=headers,
            timeout=15,
            stream=True,
        )
        if resp.status_code != 200:
            resp.close()
            log(f"WARN 推送失败 (HTTP {resp.status_code})")
            return False

        # 读取第一个 SSE 事件确认送达后关闭连接
        for line in resp.iter_lines(decode_unicode=True):
            if line and line.strip().startswith("data: "):
                try:
                    event = json.loads(line.strip()[6:])
                    if event.get("status") in ("created", "in_progress"):
                        log(f"  > [推送] OK: {task_text[:60]}...")
                        resp.close()
                        return True
                except json.JSONDecodeError:
                    pass
            break  # 只读第一行，不等完整流

        resp.close()
        log(f"  > [推送] OK: {task_text[:60]}...")
        return True

    except requests.exceptions.Timeout:
        log("WARN 推送超时 (15s)")
        return False
    except requests.exceptions.ConnectionError as e:
        log(f"WARN 推送连接失败: {e}")
        return False
    except Exception as e:
        log(f"ERROR 推送异常: {e}")
        return False


# ══════════════════════════════════════════════════════════════════════
# TASK.md 管理
# ══════════════════════════════════════════════════════════════════════

def _mark_task_done_in_tasks(task_text: str) -> bool:
    """在 TASK.md 中将第一个 - [ ] 标记为 - [x]。

    这样监工脚本不会重复推送同一个任务。返回 True 表示已修改。
    """
    task_file = DEFAULT_TASK_MD
    if not task_file.exists():
        return False
    try:
        content = task_file.read_text(encoding="utf-8")
        new_content = content.replace("- [ ]", "- [x]", 1)
        if new_content != content:
            task_file.write_text(new_content, encoding="utf-8")
            log(f"  > TASK.md 已标记任务完成: {task_text[:60]}...")
            return True
        else:
            log("  > TASK.md 中未找到 - [ ] 待办（可能已被手动标记）")
            return False
    except Exception as e:
        log(f"ERROR 更新 TASK.md 失败: {e}")
        return False


# ══════════════════════════════════════════════════════════════════════
# 核心任务执行逻辑
# ══════════════════════════════════════════════════════════════════════

def execute_task(
    api_base: str,
    agent_id: str,
    task_text: str,
    state_data: Dict[str, Any],
) -> Dict[str, Any]:
    """执行单个任务，返回更新后的状态。

    流程：
      1. 设置状态 → running
      2. 调用 call_agent_sync() 同步等待 Agent 完成
      3. 更新状态 → completed + result
    """
    # 标记为 running
    state_data["status"] = "running"
    state_data["started_at"] = datetime.now(timezone.utc).isoformat()
    write_state(state_data)

    log(f"  > 开始执行: {task_text[:120]}...")
    success, response = call_agent_sync(api_base, agent_id, task_text)

    # 更新结果
    state_data["status"] = "completed" if success else "failed"
    state_data["result"] = response[:2000]  # 截断避免文件过大
    state_data["completed_at"] = datetime.now(timezone.utc).isoformat()
    state_data["last_error"] = "" if success else response[:500]
    if "next_task" in state_data and success:
        # 完成后清除任务
        state_data["next_task"] = ""
    write_state(state_data)

    status_emoji = "DONE" if success else "FAIL"
    log(f"  [{status_emoji}] {task_text[:80]}...")
    log(f"  [{status_emoji}] 回复 ({len(response)} chars): {response[:150]}...")

    return state_data


# ══════════════════════════════════════════════════════════════════════
# CFA 待办注入（骨架）
# ══════════════════════════════════════════════════════════════════════

def inject_cfa_tasks(state_data: Dict[str, Any], api_base: str = "") -> Dict[str, Any]:
    """从 TASK.md 找到待办任务并推送到 Agent 对话框（v5.2 纯推送模式）。

    v5.2 核心逻辑（脚本只推送，Agent 在对话框处理）：
      1. 读取 TASK.md，找到第一个 - [ ] 待办
      2. 计算 hash，与 last_pushed_hash 对比
         - 相同 → 跳过（已推送过，等待 Agent 处理中）
         - 不同 → 新任务，继续
      3. **Agent 推送**：通过 _push_via_channel() 用 agents chat --background
         唤醒目标 Agent（rts20260428），fire-and-forget
      4. 保存 hash 到 state（防止重复推送）
      5. Agent 收到消息后自动走启动协议 + CFA 上下文处理
      6. Agent 处理完自行标记 TASK.md [x]（结单权在 Agent）
      7. 脚本下次轮询检测到 [x] → 清除 hash

    v5.2 变化：
      - 通知方式从 qwenpaw channels send → qwenpaw agents chat --background
      - 不走任何外部通道（console/QQ），不依赖通道配置
      - agents chat 直接唤醒目标 Agent，fire-and-forget 模式
      - 不修改 QwenPaw 任何内部文件

    不调用 call_agent_sync()：独立会话中的 Agent 缺少 CFA 上下文，
    不会执行工具操作（实测仅返回文字确认）。
    不标记 TASK.md [x]：结单权在 Agent，不在脚本。
    """
    if state_data.get("status") not in ("idle", "completed", "failed", ""):
        return state_data
    if state_data.get("next_task"):
        return state_data

    # 扫描多个 TASK.md，直到找到有 [ ] 待办的文件
    task_file = None
    content = None
    for _f in TASK_MD_FILES:
        if not _f.exists():
            continue
        try:
            _content = _f.read_text(encoding="utf-8")
        except Exception:
            continue
        # 快速判断是否有 [ ] 条目
        if "- [ ]" in _content:
            content = _content
            task_file = _f
            log(f"  > [CFA 注入] 读取 {task_file}，发现待办")
            break
        else:
            log(f"  > [CFA 注入] {_f.name} 存在但无 [ ]，扫下一个")
    if task_file is None or content is None:
        log("  > [CFA 注入] 所有 TASK.md 均无待办项")
        # 清理过期的 hash，防止 run_once 误报 "已推送"
        if state_data.get("last_pushed_hash"):
            state_data["last_pushed_hash"] = ""
            state_data["push_count"] = 0
        return state_data

    lines = content.split("\n")

    task_text = ""
    parent_section = ""
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("## ") or stripped.startswith("### "):
            parent_section = stripped.lstrip("#").strip()
        idx = stripped.find("- [ ]")
        if idx != -1:
            task_text = stripped[idx + 6:].strip()
            if task_text:
                break

    # 获取上次推送的 hash
    last_hash = state_data.get("last_pushed_hash", "")

    if not task_text:
        # 没有待办 → 清除 hash 记录
        if last_hash:
            state_data["last_pushed_hash"] = ""
            state_data["push_count"] = 0
        log(f"  > [CFA 注入] {task_file.name}: 无未完成待办项（可能是误匹配）")
        return state_data

    # 组装任务文本（明确指令：必须使用工具实际执行，不能只文字回复）
    if parent_section:
        task_detail = f"[CFA] {parent_section}: {task_text}"
    else:
        task_detail = f"[CFA] {task_text}"
    full_text = (
        "【任务指令】请使用工具实际执行以下任务，不要仅文字回复。\n"
        "需要读文件就用 read_file，需要改代码就用 edit_file/edit_file，"
        "需要运行命令就用 execute_shell_command。\n"
        "任务完成后请回复执行结果摘要（改了哪些文件、做了什么操作）。\n\n"
        f"{task_detail}"
    )

    # 计算任务 hash
    task_hash = hashlib.md5(full_text.encode('utf-8')).hexdigest()[:16]
    now_ts = time.time()
    last_push_time_str = state_data.get("last_push_time", "")
    last_push_time = float(last_push_time_str) if last_push_time_str else 0

    # ── 冷却检查 ──────────────────────────────────────────────
    # 任何推送（含新任务、提醒）后 60s 内，不再进行任何推送
    # 防止：进程 crash 后重启、多 agent_worker 实例竞争
    cooldown_remaining = COOLDOWN_SEC - (now_ts - last_push_time)
    if last_push_time > 0 and cooldown_remaining > 0:
        log(f"  > [冷却] 距上次推送仅 {cooldown_remaining:.0f}s (< {COOLDOWN_SEC}s)，跳过推送")
        return state_data

    # ── hash 检查 ─────────────────────────────────────────────
    if task_hash == last_hash:
        push_count = state_data.get("push_count", 0)
        if push_count >= MAX_PUSH_COUNT:
            log(f"  > [CFA 注入] 同一任务已推送 {push_count} 次（上限 {MAX_PUSH_COUNT}），不再推送")
            return state_data

        # 检查是否需要超时提醒
        if last_push_time > 0 and (now_ts - last_push_time) > REMINDER_SEC:
            push_count += 1
            state_data["push_count"] = push_count
            log(f"  > [v5 推送] ⏰ 任务超时未处理（>{REMINDER_SEC}s），重新推送提醒 (#{push_count})")
            push_ok = _push_via_channel(f"⏰ 提醒 (#{push_count}): {task_detail}")
            if push_ok:
                state_data["last_push_time"] = str(now_ts)
                write_state(state_data)
            else:
                log(f"  > [v5 推送] ❌ 提醒推送失败")
        else:
            log(f"  > [CFA 注入] 任务已推送过（{int(now_ts-last_push_time)}s，上限 {REMINDER_SEC}s），等待处理中...")
        return state_data

    # ════════════════════════════════════════════════════════════════
    # v5: 新任务 → 通道推送（脚本只推送，Agent 在对话框处理）
    # ════════════════════════════════════════════════════════════════
    # v5 核心原则：
    #   1. 脚本只负责发现任务 + 通道推送（channels send）
    #   2. 消息推送到 QQ/API 对话框（用户可见）
    #   3. Agent 在对话框中自然处理（有完整 CFA 上下文）
    #   4. Agent 处理完手动标记 TASK.md [x]
    #   5. 脚本下次轮询检测到 [x] → 清除 hash
    #
    # 不调用 call_agent_sync()（独立会话无 CFA 上下文）
    # 不标记 TASK.md [x]（结单权在 Agent）
    # ============================================================

    log(f"  > [v5 推送] {task_file.name}: {task_detail[:80]}...")
    log(f"  > [v5 决策] hash={task_hash}, last_hash={last_hash}, "
        f"last_push={(now_ts-last_push_time):.0f}s ago")
    push_ok = _push_via_channel(task_detail)

    if push_ok:
        state_data["last_pushed_hash"] = task_hash
        state_data["last_push_time"] = str(now_ts)
        state_data["push_count"] = 1  # 首次推送
        log(f"  > [v5 推送] ✅ 已推送到对话框，等待 Agent 处理")
    else:
        log(f"  > [v5 推送] ❌ 推送失败（任务保留，下次重试）")
        # 不保存 hash，下次轮询重试推送

    return state_data


# ══════════════════════════════════════════════════════════════════════
# 主循环
# ══════════════════════════════════════════════════════════════════════

def main_loop() -> None:
    """死循环：轮询 agent_state.json → 发现 pending → 执行 → 继续轮询。"""
    api_base = detect_api_base()
    agent_id = TARGET_AGENT_ID
    log(f"  API: {api_base}, Agent: {agent_id}")
    log(f"  状态文件: {STATE_FILE}")
    log("开始轮询...")
    log("")

    consecutive_errors = 0

    while True:
        try:
            state = read_state()

            if state is None:
                # 文件不存在 → 创建空的
                log("状态文件不存在，创建默认...")
                state = {"status": "idle", "next_task": "", "last_error": "", "push_count": 0}
                write_state(state)
                time.sleep(STATE_POLL_SEC)
                continue

            status = state.get("status", "")

            if status == "pending":
                task = state.get("next_task", "")
                if not task:
                    log("WARN status=pending 但 next_task 为空，重置为 idle")
                    state["status"] = "idle"
                    write_state(state)
                    time.sleep(STATE_POLL_SEC)
                    continue

                # 执行任务
                consecutive_errors = 0
                state = execute_task(api_base, agent_id, task, state)

                log(f"  任务完成，继续轮询...")
                log("")

            elif status == "idle":
                # 尝试注入（传递 api_base 以使用 /api/agent/process）
                state = inject_cfa_tasks(state, api_base)
                # 无论是否注入成功，都写回 state（持久化 last_pushed_hash）
                write_state(state)
                time.sleep(STATE_POLL_SEC)

            elif status in ("completed", "failed"):
                # 任务已完成 → 重置为 idle 以便发现新任务
                state["status"] = "idle"
                state["result"] = ""
                state["next_task"] = ""
                write_state(state)
                log(f"  > 状态 {status} → idle，等待新任务...")
                # 不 sleep，立即进入下一轮循环检查新任务

            elif status == "running":
                # 可能上次运行异常退出，重置
                log("WARN 检测到 running 状态（可能上次异常退出），重置为 idle")
                state["status"] = "idle"
                state["last_error"] = "异常中断，已重置"
                write_state(state)
                time.sleep(STATE_POLL_SEC)

            else:
                log(f"未知状态: {status}，跳过")
                time.sleep(STATE_POLL_SEC)

        except KeyboardInterrupt:
            log("\n收到 Ctrl+C，退出。")
            break
        except Exception as e:
            consecutive_errors += 1
            log(f"ERROR [{consecutive_errors}/{MAX_CONSECUTIVE_ERRORS}] {e}")
            log(traceback.format_exc())
            if consecutive_errors >= MAX_CONSECUTIVE_ERRORS:
                log("熔断触发！连续错误过多，退出。")
                break
            time.sleep(ERROR_SLEEP_SEC)


# ══════════════════════════════════════════════════════════════════════
# 单次执行 / 命令行任务
# ══════════════════════════════════════════════════════════════════════

def run_once() -> None:
    """读取当前待办并执行一次后退出。

    v5 模式：
      - TASK.md 任务 → 仅推送（inject_cfa_tasks），不直接执行
      - agent_state.json pending → execute_task（外部直接写入的任务）
      - 推送后持久化 last_pushed_hash
    """
    api_base = detect_api_base()
    agent_id = TARGET_AGENT_ID
    log(f"API: {api_base}, Agent: {agent_id}")

    state = read_state()
    if state is None:
        log("状态文件不存在，无需执行。")
        return

    status = state.get("status", "")
    task = state.get("next_task", "")

    if status == "pending" and task:
        # 外部写入的 pending 任务（agent_state.json）→ 直接执行
        log(f"单次执行 (pending): {task[:120]}...")
        execute_task(api_base, agent_id, task, state)
    elif status in ("idle", "completed", "failed"):
        # TASK.md 任务 → 仅推送（v5 模式）
        state = inject_cfa_tasks(state, api_base)
        write_state(state)  # 持久化推送状态（hash）
        if state.get("last_pushed_hash"):
            log(f"  任务已推送到对话框，等待 Agent 处理")
        else:
            log(f"无待办任务 (status={state.get('status', status)})")
    else:
        log(f"无待办任务 (status={status})")


def run_task_direct(task_text: str) -> None:
    """直接提交一条任务并等待完成。"""
    api_base = detect_api_base()
    agent_id = TARGET_AGENT_ID
    log(f"直接任务: {task_text[:120]}...")

    state = {
        "status": "pending",
        "next_task": task_text,
        "last_error": "",
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    write_state(state)

    execute_task(api_base, agent_id, task_text, state)


# ══════════════════════════════════════════════════════════════════════
# 唤醒模式：gui（虚拟输入）/ api（agents chat）
# ══════════════════════════════════════════════════════════════════════

def _wake_via_gui(task_text: str) -> bool:
    """GUI唤醒：clipboard + Ctrl+V + Enter 到 QwenPaw Desktop 输入框。

    最暴力最可靠的方式，模拟人手操作。用户全程可见。
    """
    try:
        import pygetwindow as gw
        import pyautogui
        import pyperclip
    except ImportError:
        log("  > [GUI] ❌ 需要安装: pip install pyautogui pyperclip")
        return False

    wins = gw.getWindowsWithTitle('QwenPaw Desktop')
    if not wins:
        log("  > [GUI] ❌ QwenPaw Desktop 窗口未找到")
        return False

    win = wins[0]
    try:
        win.activate()
    except Exception:
        try:
            win.minimize()
            time.sleep(0.2)
            win.restore()
        except Exception as e:
            log(f"  > [GUI] ⚠️ 窗口激活失败: {e}")

    time.sleep(0.3)
    message = f"[CFA 任务] {task_text}"
    pyperclip.copy(message)
    time.sleep(0.05)
    pyautogui.hotkey('ctrl', 'v')
    time.sleep(0.15)
    pyautogui.press('enter')

    log(f"  > [GUI] ✅ 消息已注入: {message[:80]}...")
    return True


def _wake_via_api(task_text: str) -> bool:
    """API唤醒：通过 qwenpaw agents chat 发送消息到目标 Agent。

    Agent 在 inter-agent session 中处理，结果写入 REPORT_FILE。
    """
    message = f"[CFA 任务] {task_text}"
    cmd = (
        f'{_platform_quote(QWENPAW_CMD)} agents chat'
        f' --agent-id default'
        f' --to-agent {_platform_quote(TARGET_AGENT_ID)}'
        f' --text {_platform_quote(message)}'
    )

    try:
        log(f"  > [API] agents chat → {TARGET_AGENT_ID}...")
        result = subprocess.run(
            cmd, shell=True, capture_output=True, text=True, timeout=120,
            encoding='utf-8', errors='replace',
        )

        if result.returncode == 0:
            log(f"  > [API] ✅ 发送成功")
            # 记录 Agent 响应（CLI stdout）
            response = result.stdout.strip()
            if response:
                log(f"  > [API] Agent 响应: {response[:200]}")
            return True
        else:
            log(f"  > [API] ❌ 发送失败 (exit {result.returncode})")
            if result.stderr:
                log(f"  > [API] stderr: {result.stderr[:200]}")
            return False

    except subprocess.TimeoutExpired:
        log("  > [API] ❌ 超时 (120s)")
        return False
    except FileNotFoundError:
        log(f"  > [API] ❌ qwenpaw.cmd 未找到: {QWENPAW_CMD}")
        return False


def _wait_for_report(task_text: str, timeout: int = 600) -> Optional[str]:
    """等待 REPORT_FILE 更新，返回报告内容。

    轮询文件修改时间，每 2 秒检查一次。非阻塞。
    """
    before_mtime = REPORT_FILE.stat().st_mtime if REPORT_FILE.exists() else 0
    before_size = REPORT_FILE.stat().st_size if REPORT_FILE.exists() else 0

    log(f"  > [等待] 轮询 {REPORT_FILE.name} (超时 {timeout}s)...")
    start = time.time()

    while time.time() - start < timeout:
        time.sleep(2)
        if REPORT_FILE.exists():
            mtime = REPORT_FILE.stat().st_mtime
            size = REPORT_FILE.stat().st_size
            if mtime > before_mtime or size != before_size:
                elapsed = int(time.time() - start)
                content = REPORT_FILE.read_text(encoding='utf-8')
                log(f"  > [等待] ✅ 检测到更新 ({elapsed}s)")
                return content

    log(f"  > [等待] ⏰ 超时 ({timeout}s)")
    return None


def run_wake_task(task_text: str, wake_mode: str = "gui") -> None:
    """使用指定唤醒模式发送任务并等待完成。

    Args:
        task_text: 任务描述文本
        wake_mode: "gui"=pyautogui注入, "api"=agents chat
    """
    log(f"{'='*40}")
    log(f"[开始] 模式={wake_mode}, 任务={task_text[:120]}")

    # Step 1: 发送消息
    ok = False
    if wake_mode == "gui":
        ok = _wake_via_gui(task_text)
    elif wake_mode == "api":
        ok = _wake_via_api(task_text)
    else:
        log(f"❌ 未知唤醒模式: {wake_mode}，可选: gui, api")
        return

    if not ok:
        log("❌ 消息发送失败，任务未执行")
        return

    # Step 2: 等待处理完成
    report = _wait_for_report(task_text)

    # Step 3: 输出结果
    if report:
        log("─" * 40)
        log("[完成] 任务处理报告:")
        # 截取前 500 字符显示
        lines = report.strip().split('\n')
        for line in lines[:20]:
            log(f"  | {line[:100]}")
        if len(lines) > 20:
            log(f"  | ... (共 {len(lines)} 行)")
        log("─" * 40)

        # 同时写入 state 文件
        state = read_state() or {}
        state["last_report"] = {
            "task": task_text[:200],
            "time": datetime.now(timezone.utc).isoformat(),
            "summary": report[:500],
        }
        write_state(state)
    else:
        log("⚠️ 未收到处理报告")
        log("   Agent 可能还在处理中，或到对话框检查进度")
        log(f"   报告文件: {REPORT_FILE}")


# ══════════════════════════════════════════════════════════════════════
# 后台模式
# ══════════════════════════════════════════════════════════════════════

def run_daemon() -> None:
    """以隐藏窗口模式启动自身。"""
    script = Path(__file__).resolve()
    log("启动后台模式...")
    subprocess.Popen(
        [sys.executable, str(script)],
        creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
        stdout=open(LOG_FILE, "a", encoding="utf-8"),
        stderr=subprocess.STDOUT,
    )
    print(f"后台进程已启动 (PID: {os.getpid()})，日志写入 {LOG_FILE}")


# ══════════════════════════════════════════════════════════════════════
# 入口
# ══════════════════════════════════════════════════════════════════════

def main() -> None:
    parser = argparse.ArgumentParser(
        description="CFA 外部监工 - 唤醒 Agent 执行任务",
        epilog="示例:\n"
               "  %(prog)s --wake-mode gui \"修复冷却接口\"\n"
               "  %(prog)s --wake-mode api \"刷新缓存数据\"\n"
               "  %(prog)s --once\n"
               "  %(prog)s --daemon",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--once", action="store_true", help="执行一次当前待办后退出")
    parser.add_argument("--task", type=str, help="(旧模式) 直接提交任务后退出")
    parser.add_argument("--daemon", action="store_true", help="后台模式（Windows 隐藏窗口）")
    parser.add_argument("--wake-mode", type=str, choices=["gui", "api"],
                        help="唤醒模式: gui=虚拟输入(可见), api=agents chat(后台)")
    parser.add_argument("--text", type=str, help="任务描述文本（配合 --wake-mode）")
    args = parser.parse_args()

    if args.daemon:
        run_daemon()
    elif args.wake_mode and args.text:
        run_wake_task(args.text, args.wake_mode)
    elif args.task:
        run_task_direct(args.task)
    elif args.once:
        run_once()
    else:
        main_loop()


if __name__ == "__main__":
    main()
