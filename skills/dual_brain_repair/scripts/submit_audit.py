# -*- coding: utf-8 -*-
"""
双脑互搏送审脚本 — 独立技能版

用法:
    from skills.dual_brain_repair.scripts.submit_audit import send_to_audit

    result = send_to_audit(
        scheme_file="path/to/scheme.md",
        output_file="path/to/audit_report.md"
    )

依赖: requests (stdlib 可降级到 urllib)
API: http://10.0.0.11:8080 (Qwen3.7-Max)
"""
import os, sys, json, textwrap

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))

# 从 CFA 共享配置获取 API 端点和 key
sys.path.insert(0, os.path.join(_THIS_DIR, "..", "..", "..", "tools"))
try:
    from _qapi_config import DEFAULT_HOST, DEFAULT_PORT, DEFAULT_KEY
except ImportError:
    DEFAULT_HOST = "10.0.0.11"
    DEFAULT_PORT = "8080"
    DEFAULT_KEY = "sk-Pt4v9XsKk0cVH7DyrzCt3ztb2npTimdfQVDigu5L4BKbBwtj"

API_URL = f"http://{DEFAULT_HOST}:{DEFAULT_PORT}/v1/chat/completions"
API_KEY = DEFAULT_KEY

AUDIT_SYSTEM = textwrap.dedent("""\
你是量化交易系统架构师和技术审计专家，负责执行千问三问审计。
你必须严格按照以下步骤审计技术方案：
1. Q1 方案审查（找新工程风险）- 检查架构设计、公式逻辑、安全机制
2. Q2 盲点检测（发现遗漏）- 检查边界情况、异常处理、监控机制
3. Q3 最终验证（风险评估）- 综合评估可行性，给出批准/修正/拒绝建议
审计标准：涉及真实交易必须零缺陷；设计阶段完全闭环；所有假设必须验证。
输出必须按Q1→Q2→Q3顺序，标注严重度，给出明确修复建议和最终结论。""")

def send_to_audit(scheme_file=None, scheme_text=None, output_file=None,
                   model="Qwen3.7-Max", max_tokens=8000, temperature=0.1):
    """
    送审技术方案到 Qwen3.7-Max 执行千问三问审计。

    Args:
        scheme_file: 方案文件路径（优先）
        scheme_text: 方案文本（二选一）
        output_file: 审计报告输出路径（可选）
    Returns: 审计结果文本
    """
    if scheme_file:
        with open(scheme_file, 'r', encoding='utf-8') as f:
            content = f.read()
    elif scheme_text:
        content = scheme_text
    else:
        raise ValueError("必须提供 scheme_file 或 scheme_text")

    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": AUDIT_SYSTEM},
            {"role": "user", "content": f"请审计以下技术方案：\n\n{content}"}
        ],
        "max_tokens": max_tokens,
        "temperature": temperature,
        "stream": False
    }
    headers = {
        "Authorization": f"Bearer {API_KEY}",
        "Content-Type": "application/json"
    }

    import requests as req
    resp = req.post(API_URL, json=payload, headers=headers, timeout=120)
    resp.raise_for_status()
    result = resp.json()["choices"][0]["message"]["content"]

    if output_file:
        os.makedirs(os.path.dirname(output_file) or ".", exist_ok=True)
        # 编码消毒：清除 U+FFFD（Unicode 替换字符）防止 G-E1 误报
        _clean = result.replace('\ufffd', '')
        with open(output_file, 'w', encoding='utf-8') as f:
            f.write(_clean)
        print(f"[送审] 审计结果已保存到: {output_file}")

    return result


def main():
    """CLI 入口"""
    import argparse
    parser = argparse.ArgumentParser(description="双脑互搏送审")
    parser.add_argument("scheme_file", help="方案文件路径")
    parser.add_argument("-o", "--output", default=None, help="审计报告输出路径")
    parser.add_argument("-m", "--model", default="Qwen3.7-Max", help="模型名")
    args = parser.parse_args()

    out = args.output or args.scheme_file.replace(".md", "-审计报告.md")
    text = send_to_audit(scheme_file=args.scheme_file, output_file=out, model=args.model)
    print(text)


if __name__ == "__main__":
    main()
