#!/usr/bin/env python3
# encoding: utf-8
"""
_qwen_harness.py — 千问三问强制工具 v1.0
========================================
独立于 QwenPaw 的千问三问强制关卡工具。
广播链 ④.5 的程式化执行器。

用法:
  python _qwen_harness.py plan   "我要修改接口，方案是否合理？"
  python _qwen_harness.py blind  "我准备删除旧代码，可能漏了什么？"
  python _qwen_harness.py verify "最终方案是XX，风险和合理性如何？"

返回:
  JSON 格式 { "passed": bool, "stage": "Q1|Q2|Q3", "summary": "..." }
  退出码: 0=通过, 1=未通过/有风险

CFA 记忆固化:
  Q1 → _cache/Q1_PLAN.md（覆盖）
  Q2 → MEMORY.md 「暗知识」节（追加）
  Q3 → _cache/AUDIT_LOG.md（追加）

依赖:
  Python 3.8+（stdlib 仅需 urllib + json + os + sys，零外部包）
"""

import json, os, sys, datetime, subprocess

# ── 路径 ──
MEMORY_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # _memory_/
CACHE_DIR = os.path.join(MEMORY_DIR, '_cache')
TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))
MEMORY_MD = os.path.join(MEMORY_DIR, 'MEMORY.md')
L4_BLIND_MD = os.path.join(MEMORY_DIR, 'memory', 'L4_blind_spot.md')
Q1_PLAN = os.path.join(CACHE_DIR, 'Q1_PLAN.md')
AUDIT_LOG = os.path.join(CACHE_DIR, 'AUDIT_LOG.md')
QWEN_PY = os.path.join(MEMORY_DIR, 'skills', 'qwen_api', 'qwen.py')

# 确保缓存目录存在
os.makedirs(CACHE_DIR, exist_ok=True)

# ── 统一配置（从共享模块引入）──
from _qapi_config import (
    DEFAULT_HOST, DEFAULT_PORT, DEFAULT_KEY,
    parse_hosts, FALLBACK_RAW,
    MODEL_CHAIN as _MODEL_CHAIN,
)
API_HOST = os.environ.get("QWEN_API_HOST", DEFAULT_HOST)
API_PORT = os.environ.get("QWEN_API_PORT", DEFAULT_PORT)
API_KEY = os.environ.get("QWEN_API_KEY", DEFAULT_KEY)
ALL_HOSTS = [(API_HOST, API_PORT, API_KEY)]
ALL_HOSTS.extend(parse_hosts(os.environ.get("QWEN_FALLBACK_HOSTS", FALLBACK_RAW)))


# ══════════════════════════════════════════════════════════════════════
# 核心 API 调用（QwenPaw 独立，直接 HTTP）
# ══════════════════════════════════════════════════════════════════════

def _call_qwen(messages, model_chain=None, temperature=0.3, timeout=30):
    """多主机+多模型 fallback 调用。返回 (True, text) 或 (False, 错误信息)"""
    from urllib.request import Request, urlopen
    from urllib.error import URLError

    if model_chain is None:
        model_chain = _MODEL_CHAIN.get("default", ["Qwen3.7-Max", "deepseek-v4-pro", "deepseek-v4-flash"])
    
    for host, port, key in ALL_HOSTS:
        for model in model_chain:
            url = f"http://{host}:{port}/v1/chat/completions"
            body = json.dumps({
                "model": model,
                "messages": messages,
                "max_tokens": 4096,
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
                if not validate_response(text):
                    continue
                return True, text
            except Exception as e:
                continue  # 换下一主机/模型

    return False, "全部 API 端点不可用"


def _now():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


# ══════════════════════════════════════════════════════════════════════
# Q1: 问方案
# ══════════════════════════════════════════════════════════════════════

def stage_plan(user_question):
    """动手前强制方案审查"""
    system_prompt = (
        "你是一个架构评审专家。用户将提出一个变更方案。\n"
        "请严格审查以下维度：\n"
        "1. 方案完整性：有没有缺失步骤？\n"
        "2. 边界情况：极端输入/并发/错误处理？\n"
        "3. 兼容性：是否破坏现有功能？\n"
        "4. 资源消耗：性能/内存/磁盘影响？\n"
        "5. 安全性：权限/数据泄露风险？\n\n"
        "如果方案通过，回复格式：\n"
        "【通过】\n"
        "理由：...\n"
        "建议：...\n\n"
        "如果方案有问题，回复格式：\n"
        "【否决】\n"
        "风险：...\n"
        "必须修改：...\n"
        "建议方案：..."
    )

    ok, text = _call_qwen([
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": f"审查方案：{user_question}"},
    ], model_chain=_MODEL_CHAIN.get("default"), temperature=0.3)

    if not ok:
        return {"passed": False, "stage": "Q1", "error": text,
                "summary": "API 不可用，方案审查失败"}

    # 判断结果
    passed = "【通过】" in text
    summary = text[:300] + "..." if len(text) > 300 else text

    # 写入 Q1_PLAN.md（覆盖）
    ts = _now()
    plan_entry = f"""# Q1_PLAN.md — 方案审计（{ts}）

## 方案原文
{user_question}

## 千问审查结果
{"✅ 通过" if passed else "❌ 否决"}

## 审查详情
{text}
"""
    with open(Q1_PLAN, 'w', encoding='utf-8') as f:
        f.write(plan_entry)

    return {"passed": passed, "stage": "Q1", "summary": summary,
            "detail": text}


# ══════════════════════════════════════════════════════════════════════
# Q2: 查盲点
# ══════════════════════════════════════════════════════════════════════

def stage_blind(user_input):
    """有发现后交用户前强制盲点检查"""
    system_prompt = (
        "你是一个严格的风险审查员。用户将告诉你他的发现/方案。\n"
        "请以攻击性思维找出所有可能的问题：\n"
        "1. 逻辑漏洞：有没有因果错误？\n"
        "2. 遗漏场景：某个边界条件没覆盖？\n"
        "3. 过度自信：用户的假设是否成立？\n"
        "4. 已有教训：类似问题历史上踩过什么坑？\n"
        "5. 连锁反应：这个改动会影响什么？\n\n"
        "如果发现盲点，回复格式：\n"
        "【发现盲点：N 个】\n"
        "1. 问题：...\n"
        "   修正：...\n"
        "2. 问题：...\n"
        "   修正：...\n\n"
        "如果无盲点，回复格式：\n"
        "【无盲点】\n"
        "确认：...\n"
        "建议：..."
    )

    ok, text = _call_qwen([
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": f"检查我的发现：{user_input}"},
    ], model_chain=_MODEL_CHAIN.get("coder"), temperature=0.4)

    if not ok:
        return {"passed": False, "stage": "Q2", "error": text,
                "summary": "API 不可用，盲点检查失败"}

    has_blindspot = "【发现盲点" in text
    summary = text[:300] + "..." if len(text) > 300 else text

    # 通道 B：盲点写入 L4_blind_spot.md（不经 FCG 质检，Q2 协议已保证修正循环）
    if has_blindspot:
        ts = _now()
        # 基础清洗（通道 B，不调 AI）
        try:
            sys.path.insert(0, TOOLS_DIR)
            from _fcg_gate import fcg_fix
            cleaned = fcg_fix(text, is_blind=True)
        except ImportError:
            cleaned = text.strip()
        blind_entry = f"""
### [Blind {ts}] Q2 盲点发现
- **来源**: {user_input.strip()[:100]}
- **盲点详情**:
{cleaned}
"""
        # 确保目录存在
        os.makedirs(os.path.dirname(L4_BLIND_MD), exist_ok=True)
        with open(L4_BLIND_MD, 'a', encoding='utf-8') as f:
            f.write(blind_entry)

    return {"passed": not has_blindspot, "stage": "Q2", "summary": summary,
            "blindspot_count": text.count("问题：") if has_blindspot else 0,
            "detail": text}


# ══════════════════════════════════════════════════════════════════════
# Q3: 验结论
# ══════════════════════════════════════════════════════════════════════

def stage_verify(user_input):
    """交最终答案前强制结论审查"""
    system_prompt = (
        "你是一个最终结论评审专家。用户将提交他的最终结论。\n"
        "请审查：\n"
        "1. 结论完整性：是否回答了原始问题？\n"
        "2. 风险是否已充分说明？\n"
        "3. 是否还有未解决的隐患？\n"
        "4. 结论的合理性和可操作性？\n\n"
        "评审结果格式：\n"
        "【通过】\n"
        "风险等级：低/中/高\n"
        "评审意见：...\n\n"
        "【不通过】\n"
        "风险等级：中/高\n"
        "未解决问题：...\n"
        "必须补充：..."
    )

    ok, text = _call_qwen([
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": f"评审最终结论：{user_input}"},
    ], model_chain=_MODEL_CHAIN.get("scheme"), temperature=0.3)

    if not ok:
        return {"passed": False, "stage": "Q3", "error": text,
                "summary": "API 不可用，结论验证失败"}

    passed = "【通过】" in text
    risk = "低"
    for r in ["高风险", "中风险", "风险等级：高", "风险等级：中"]:
        if r in text:
            risk = "高" if "高" in r else "中"

    summary = text[:300] + "..." if len(text) > 300 else text

    # 写入 AUDIT_LOG.md（追加）
    ts = _now()
    log_entry = f"""---
## 审计记录 [{ts}]
- **阶段**: Q3 验结论
- **结论原文**: {user_input.strip()[:200]}
- **风险等级**: {risk}
- **结果**: {"✅ 通过" if passed else "❌ 不通过"}
- **详情**:
{text}
"""
    with open(AUDIT_LOG, 'a', encoding='utf-8') as f:
        f.write(log_entry)

    return {"passed": passed, "stage": "Q3", "risk": risk,
            "summary": summary, "detail": text}


# ══════════════════════════════════════════════════════════════════════
# 入口
# ══════════════════════════════════════════════════════════════════════

def main():
    if len(sys.argv) < 3:
        print(json.dumps({
            "error": "用法: python _qwen_harness.py {plan|blind|verify} \"问题\"",
            "usage": {
                "plan": "python _qwen_harness.py plan \"方案描述\"",
                "blind": "python _qwen_harness.py blind \"我的发现\"",
                "verify": "python _qwen_harness.py verify \"结论\"",
            }
        }, ensure_ascii=False, indent=2))
        sys.exit(1)

    stage = sys.argv[1]
    question = " ".join(sys.argv[2:])

    if stage == "plan":
        result = stage_plan(question)
    elif stage == "blind":
        result = stage_blind(question)
    elif stage == "verify":
        result = stage_verify(question)
    else:
        print(json.dumps({"error": f"未知阶段: {stage}，可用: plan, blind, verify"},
                         ensure_ascii=False))
        sys.exit(1)

    print(json.dumps(result, ensure_ascii=False, indent=2))
    sys.exit(0 if result.get("passed") else 1)


if __name__ == "__main__":
    main()
