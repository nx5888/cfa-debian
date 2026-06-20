#!/usr/bin/env python3
"""qwen.py — curl 后端版 v3（多主机 fallback + 跨系统迁移）

架构：
  1. 主配置（环境变量可覆盖）
  2. 内置 fallback 链: 127.0.0.1 → 10.0.0.11 (VM内网) → 100.118.135.19 (VM外网/Tailscale)
  3. 每主机有独立 API key（10.0.0.11和100.118.135.19是同一台VM，用相同key）
  4. 模型自动适配（去除不存在的模型名）

访问链路：
  - 127.0.0.1:8080 - 本地Chat2API（模型最少：Qwen3系列7个）
  - 10.0.0.11:8080 - VM内网直连（模型最全：27个，含deepseek/GLM/Kimi等）
  - 100.118.135.19:8080 - Tailscale虚拟组网（外网可访问，同10.0.0.11）

用法：
  python qwen.py "问题"                    # 默认模式
  python qwen.py -s "方案审查"             # 方案审查
  python qwen.py -c "代码审查"             # 代码审查
  python qwen.py -d "报错分析"             # Debug
  python qwen.py -m Qwen3-Max-Thinking "..." # 指定模型

跨系统迁移：
  # 设置环境变量即可完整覆盖
  set QWEN_API_HOST=127.0.0.1
  set QWEN_API_PORT=8080
  set QWEN_API_KEY=sk-xxx
  set QWEN_FALLBACK_HOSTS=10.0.0.11:8080:sk-yyy,100.118.135.19:8080:sk-yyy
  
注意：
  - 10.0.0.11和100.118.135.19是同一台VM（前者内网，后者Tailscale外网）
  - 两个地址使用相同的API Key
  - 外网环境需登录Tailscale才能访问100.118.135.19
"""

import json, subprocess, os, sys, shutil, re
from urllib import request, error

# 安全输出（Windows GBK 终端支持 emoji/Unicode）
sys.stdout.reconfigure(encoding='utf-8', errors='replace')

# ── 统一配置（从 _qapi_config.py 引入，消除重复） ──
_TOOLS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), 'tools')
if _TOOLS_DIR not in sys.path:
    sys.path.insert(0, _TOOLS_DIR)

from _qapi_config import (
    DEFAULT_HOST, DEFAULT_PORT, DEFAULT_KEY,
    parse_hosts, FALLBACK_RAW, validate_response,
    MODEL_CHAIN as _MODEL_CHAIN,
)

API_HOST = os.environ.get("QWEN_API_HOST", DEFAULT_HOST)
API_PORT = os.environ.get("QWEN_API_PORT", DEFAULT_PORT)
API_KEY = os.environ.get("QWEN_API_KEY", DEFAULT_KEY)

FALLBACK_HOSTS = parse_hosts(os.environ.get("QWEN_FALLBACK_HOSTS", FALLBACK_RAW))

CURL = os.environ.get("QWEN_CURL", "curl")

SYSTEM_PROMPTS = {
    "default": "你是一个有经验的软件工程师。请提供直接、简洁、有深度的回答。",
    "coder":   "你是一个代码审查专家。仔细审查代码，找bug/性能/安全/边界问题，按严重程度排序。",
    "scheme":  "你是一个架构评审专家。仔细审查方案，找盲点/风险/边界情况/资源消耗/可维护性问题。",
    "debug":   "你是一个调试专家。分析错误信息和上下文，推断根因和修复方案。",
}


# ══════════════════════════════════════════════════════════════════════
# 核心调用（带多主机 + 多模型 fallback）
# ══════════════════════════════════════════════════════════════════════

ALL_HOSTS = [(API_HOST, API_PORT, API_KEY)] + FALLBACK_HOSTS


def _try_host_model(host, port, key, model, messages, timeout=20):
    """尝试一个主机+模型组合"""
    url = f"http://{host}:{port}/v1/chat/completions"
    body = json.dumps({
        "model": model,
        "messages": messages,
        "max_tokens": 8192,
        "temperature": 0.3,
    }, ensure_ascii=False)

    # 先用 curl（兼容性好）
    cmd = [
        CURL, "-s", "-X", "POST", url,
        "-H", "Content-Type: application/json",
        "-H", f"Authorization: Bearer {key}",
        "-d", body,
        "--connect-timeout", "5",
        "--max-time", str(timeout),
    ]

    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout + 5,
            encoding="utf-8",
            errors="replace",
        )
        if result.returncode == 0:
            try:
                data = json.loads(result.stdout)
                if "choices" in data:
                    text = data["choices"][0]["message"]["content"]
                    if validate_response(text):
                        return text, None
            except (json.JSONDecodeError, KeyError):
                pass
        elif "Invalid API key" in result.stdout or "invalid_api_key" in result.stdout:
            return None, f"[{host}] invalid API key"
        elif result.returncode == 28:  # curl timeout
            return None, f"[{host}] timeout"
    except Exception as e:
        return None, f"[{host}] {e}"

    return None, f"[{host}] no result"


def call_qwen(prompt: str, mode: str = "default", system_prompt: str = None,
              model: str = None) -> str:
    if system_prompt:
        prompt = f"[{system_prompt}]\n{prompt}"

    messages = [{"role": "user", "content": prompt}]

    # 优先使用指定模型
    models_to_try = [model] if model else _MODEL_CHAIN.get(mode, _MODEL_CHAIN["default"])

    last_error = ""

    # 遍历主机 × 模型
    for host, port, key in ALL_HOSTS:
        for m in models_to_try:
            content, err = _try_host_model(host, port, key, m, messages)
            if content is not None:
                return content
            if err:
                last_error = err
                # 快速失败：API key 无效时跳过该主机所有模型
                if "invalid API key" in err.lower():
                    break
        # 快速失败跳过剩余主机？不，继续试

    return f"[qwen error] 全部不可用: {last_error}"


# ══════════════════════════════════════════════════════════════════════
# CLI 入口（原有参数兼容）
# ══════════════════════════════════════════════════════════════════════

def main():
    import argparse
    parser = argparse.ArgumentParser(description="Qwen API 调用 v3")
    parser.add_argument("text", nargs="*", help="文本（空格分隔）或 - 读 stdin")
    parser.add_argument("-s", "--scheme", action="store_true", help="方案审查模式")
    parser.add_argument("-c", "--code", action="store_true", help="代码审查模式")
    parser.add_argument("-d", "--debug", action="store_true", help="Debug 模式")
    parser.add_argument("-m", "--model", type=str, default=None, help="指定模型")
    parser.add_argument("--list", action="store_true", help="列出可用模型")
    args = parser.parse_args()

    if args.list:
        for host, port, key in ALL_HOSTS:
            print(f"\n[{host}:{port}] 可用模型:")
            try:
                url = f"http://{host}:{port}/v1/models"
                req = request.Request(url, headers={"Authorization": f"Bearer {key}"})
                resp = request.urlopen(req, timeout=5)
                data = json.loads(resp.read())
                for m in data.get("data", []):
                    print(f"  - {m['id']}")
            except Exception as e:
                print(f"  ❌ {e}")
        return

    if not args.text:
        parser.print_help()
        return

    text = " ".join(args.text)
    if text == "-":
        text = sys.stdin.read().strip()

    mode = "default"
    if args.scheme:
        mode = "scheme"
    elif args.code:
        mode = "coder"
    elif args.debug:
        mode = "debug"

    # 根据 mode 注入 system prompt
    sp = SYSTEM_PROMPTS.get(mode, SYSTEM_PROMPTS["default"])
    result = call_qwen(text, mode=mode, system_prompt=sp, model=args.model)
    
    # 过滤emoji（避免Windows GBK编码错误）
    emoji_pattern = re.compile(
        "[\U00010000-\U0010FFFF]",
        flags=re.UNICODE
    )
    result_clean = emoji_pattern.sub('', result)
    print(result_clean)


if __name__ == "__main__":
    main()
