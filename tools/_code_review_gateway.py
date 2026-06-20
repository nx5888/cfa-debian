#!/usr/bin/env python3
# encoding: utf-8
"""
_code_review_gateway.py — Q4 代码审查网关 v1.0
============================================
千问三问链之后的新关卡：方案 + 全部修改代码一起送审，多轮迭代直至达成一致。

核心规则：
  - agent 必须将「修改方案」与「全部修改代码」一起提交
  - 千问逐项审查，返回结构化反馈（issues / suggestions）
  - agent 根据反馈调整后重新提交（round+1）
  - 直到千问返回 passed=true 才允许执行 edit_file/write_file

用法:
  # 文件模式（推荐，适合大量代码）
  python _code_review_gateway.py --plan-file plan.md --code-file changes.diff [--round N]

  # 内联模式（适合少量代码）
  python _code_review_gateway.py --plan "方案描述" --code "代码变更" [--round N]

  # 混合模式
  python _code_review_gateway.py --plan-file plan.md --code "内联代码"

参数:
  --plan TEXT       方案描述（内联）
  --plan-file PATH  从文件读方案描述
  --code TEXT       代码变更（内联）
  --code-file PATH  从文件读代码变更
  --round N         当前审查轮次（默认 1），后续轮次自动 +1
  --quiet           只输出 JSON，无额外日志

返回 JSON:
  {
    "passed": bool,      // true=达成一致可执行, false=需修改后重审
    "round": int,        // 当前轮次
    "issues": [str],     // 发现的问题列表
    "suggestions": [str],// 改进建议列表
    "summary": str,      // 总体评价
    "error": str         // 仅失败时存在
  }

退出码:
  0 = 已达成一致
  1 = 审查未通过
  2 = 参数错误 / API 不可用

依赖: Python 3.8+（stdlib 仅需 urllib + json + os + sys）

审计写入:
  passed=true  → _cache/AUDIT_LOG.md（追加，含通过的代码审查记录）
  passed=false → 不写入，agent 调整后重试
"""

import json, os, sys, datetime
from urllib.request import Request, urlopen
from urllib.error import URLError

# ── 安全输出（Windows GBK 终端支持 Unicode） ──
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')

# ── 路径 ──
MEMORY_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # _memory/
CACHE_DIR = os.path.join(MEMORY_DIR, '_cache')
AUDIT_LOG = os.path.join(CACHE_DIR, 'AUDIT_LOG.md')
os.makedirs(CACHE_DIR, exist_ok=True)

# ── API 配置（与 _qapi_config.py 保持一致） ──
API_HOST = os.environ.get("QWEN_API_HOST", "10.0.0.11")
API_PORT = os.environ.get("QWEN_API_PORT", "8080")
API_KEY = os.environ.get("QWEN_API_KEY",
                         "sk-QpaJZdctziX4dRI7hndzrSH11zgwfjX0tuvIzTDs2hGocmO3")
_FALLBACK = os.environ.get("QWEN_FALLBACK_HOSTS", "")

ALL_HOSTS = [(API_HOST, API_PORT, API_KEY)]
for entry in _FALLBACK.split(","):
    parts = entry.strip().split(":")
    if len(parts) == 3:
        ALL_HOSTS.append((parts[0], parts[1], ":".join(parts[2:])))


# ══════════════════════════════════════════════════════════════════════
# 核心 API 调用
# ══════════════════════════════════════════════════════════════════════

def _call_qwen(messages, model_chain=None, temperature=0.3, timeout=60):
    """多主机+多模型 fallback，返回 (True, text) 或 (False, 错误信息)"""
    if model_chain is None:
        model_chain = ["Qwen3.7-Max", "deepseek-v4-pro", "deepseek-v4-flash"]

    for host, port, key in ALL_HOSTS:
        for model in model_chain:
            url = f"http://{host}:{port}/v1/chat/completions"
            body = json.dumps({
                "model": model,
                "messages": messages,
                "max_tokens": 8192,
                "temperature": temperature,
            }, ensure_ascii=False).encode('utf-8')

            req = Request(url, data=body, headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {key}",
            })

            try:
                resp = urlopen(req, timeout=timeout)
                data = json.loads(resp.read().decode('utf-8'))
                text = data['choices'][0]['message']['content'].strip()
                return True, text
            except Exception:
                continue

    return False, "全部 API 端点不可用"


def _now():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


# ══════════════════════════════════════════════════════════════════════
# Q4: 代码审查
# ══════════════════════════════════════════════════════════════════════

SYSTEM_PROMPT = """\
你是一个极其严谨的代码审查专家。你的任务是审查「修改方案」与「全部修改代码」是否一致、正确、安全。

审查维度（按优先级排序）：
1. **方案与代码一致性**：代码是否忠实实现了方案？有无遗漏或多余？
2. **正确性**：有无逻辑错误、边界遗漏、类型错误、竞态条件？
3. **安全性**：有无注入风险、权限泄露、敏感数据暴露？
4. **兼容性**：是否破坏现有功能？接口变更是否向后兼容？
5. **健壮性**：错误处理是否充分？极端输入是否考虑？
6. **可维护性**：命名是否清晰？有无死代码？注释是否恰当？

回复必须使用以下 JSON 格式（不要加 markdown 代码块标记，纯 JSON 文本）：

{
  "passed": true,
  "issues": [],
  "suggestions": [],
  "summary": "总体评价"
}

- passed=true：你同意按此代码执行修改，无需再改
- passed=false：你需要指出具体 issues 和 suggestions，agent 修改后重新提交审查
- issues：必须修正的问题（passed=false 时至少 1 条）
- suggestions：可选改进建议（passed=true 时也可有）
- summary：一句话总结审查结论
"""


def stage_code_review(plan: str, code: str, round_n: int = 1) -> dict:
    """Q4 代码审查：方案 + 代码一起送审，返回结构化结果"""
    user_content = f"""\
## 第 {round_n} 轮审查

### 【修改方案】
{plan}

### 【全部修改代码】
{code}

请按审查维度逐项审查上述方案和代码，给出 JSON 格式结论。\
"""

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_content},
    ]

    ok, text = _call_qwen(messages, timeout=60)

    if not ok:
        return {
            "passed": False,
            "round": round_n,
            "error": f"API 调用失败: {text}",
            "issues": ["API 不可用，无法完成审查"],
            "suggestions": [],
            "summary": "审查因 API 错误中断",
        }

    # 解析 JSON 响应
    try:
        # 尝试从文本中提取 JSON 对象（千问有时会加 markdown 或额外文字）
        json_start = text.find('{')
        json_end = text.rfind('}') + 1
        if json_start >= 0 and json_end > json_start:
            result = json.loads(text[json_start:json_end])
        else:
            result = json.loads(text)

        result.setdefault("passed", False)
        result.setdefault("issues", [])
        result.setdefault("suggestions", [])
        result.setdefault("summary", "")
        result["round"] = round_n
        return result
    except json.JSONDecodeError:
        return {
            "passed": False,
            "round": round_n,
            "error": f"千问返回非 JSON 格式: {text[:500]}",
            "issues": ["无法解析审查结果，请重试"],
            "suggestions": [],
            "summary": "解析失败",
        }


# ══════════════════════════════════════════════════════════════════════
# CLI 入口
# ══════════════════════════════════════════════════════════════════════

def main():
    import argparse
    parser = argparse.ArgumentParser(
        description="Q4 代码审查网关 — 方案+代码联合送审，多轮迭代至达成一致"
    )
    parser.add_argument("--plan", type=str, default="", help="方案描述（内联文本）")
    parser.add_argument("--plan-file", type=str, default="", help="方案文件路径")
    parser.add_argument("--code", type=str, default="", help="代码变更（内联文本）")
    parser.add_argument("--code-file", type=str, default="", help="代码变更文件路径")
    parser.add_argument("--round", type=int, default=1, help="当前审查轮次（默认 1）")
    parser.add_argument("--quiet", action="store_true", help="只输出 JSON，无额外日志")
    args = parser.parse_args()

    # 收集 plan 内容
    plan = args.plan
    if args.plan_file:
        if not os.path.isfile(args.plan_file):
            result = {
                "passed": False, "round": args.round,
                "error": f"方案文件不存在: {args.plan_file}",
                "issues": [], "suggestions": [], "summary": "文件缺失",
            }
            print(json.dumps(result, ensure_ascii=False))
            sys.exit(2)
        with open(args.plan_file, 'r', encoding='utf-8') as f:
            plan = f.read().strip()

    # 收集 code 内容
    code = args.code
    if args.code_file:
        if not os.path.isfile(args.code_file):
            result = {
                "passed": False, "round": args.round,
                "error": f"代码文件不存在: {args.code_file}",
                "issues": [], "suggestions": [], "summary": "文件缺失",
            }
            print(json.dumps(result, ensure_ascii=False))
            sys.exit(2)
        with open(args.code_file, 'r', encoding='utf-8') as f:
            code = f.read().strip()

    if not plan:
        result = {
            "passed": False, "round": args.round,
            "error": "缺少方案内容（--plan 或 --plan-file）",
            "issues": [], "suggestions": [], "summary": "参数不足",
        }
        print(json.dumps(result, ensure_ascii=False))
        sys.exit(2)

    if not code:
        result = {
            "passed": False, "round": args.round,
            "error": "缺少代码变更（--code 或 --code-file）",
            "issues": [], "suggestions": [], "summary": "参数不足",
        }
        print(json.dumps(result, ensure_ascii=False))
        sys.exit(2)

    if not args.quiet:
        print(f"[Q4] 第 {args.round} 轮代码审查: plan={len(plan)}B, code={len(code)}B", file=sys.stderr)

    result = stage_code_review(plan, code, args.round)

    # 写入审计日志
    timestamp = _now()
    status = "✅ 通过" if result.get("passed") else "❌ 未通过"
    audit_entry = f"\n### {timestamp} — Q4 代码审查（第 {args.round} 轮）{status}\n"
    audit_entry += f"- **issues**: {json.dumps(result.get('issues', []), ensure_ascii=False)}\n"
    audit_entry += f"- **suggestions**: {json.dumps(result.get('suggestions', []), ensure_ascii=False)}\n"
    audit_entry += f"- **summary**: {result.get('summary', '')}\n"
    if result.get("error"):
        audit_entry += f"- **error**: {result['error']}\n"

    with open(AUDIT_LOG, 'a', encoding='utf-8') as f:
        f.write(audit_entry)

    print(json.dumps(result, ensure_ascii=False))

    if result.get("passed"):
        sys.exit(0)
    else:
        sys.exit(1)


if __name__ == "__main__":
    main()
