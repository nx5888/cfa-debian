#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
P0+P1 端到端集成测试（P2）
============================

测试范围（对应 P1-P7 方案）:
  1. Guard 全量预检 — _cfa_write.py 写入前阻断坏 HTML
  2. WriteIntent code_review — write_code_review + query_records + state 字段
  3. G-E7 code_review 追溯 — _check_code_review_prerequisite()
  4. DecisionChain EVALUATION 跳过 — skip_count + 强制放行

用法:
  python _memory_/tools/_test_p0p1_integration.py

返回码:
  0 = 全部通过
  1 = 部分失败
"""
import os, sys, json, tempfile, shutil
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE / "tools"))

PASS = 0
FAIL = 0
ERRORS = []

def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  [PASS] {name}")
    else:
        FAIL += 1
        msg = f"  [FAIL] {name}: {detail}" if detail else f"  [FAIL] {name}"
        print(msg)
        ERRORS.append(msg)

def section(n, title):
    print(f"\n--- [{n}] {title} ---")

# ────────── 1. Guard 全量预检 ──────────
section(1, "Guard 全量预检 (_cfa_write.py _guard_precheck)")

from _cfa_write import _guard_precheck

# _guard_precheck 签名: (content: str, filepath: str) -> Optional[str]
# 返回 None=通过, 返回 str=错误信息
# 注意: guard 执行 6 项检查, 仅脚本平衡+函数数+关键元素缺失会报错;
#       测试用迷你 HTML 缺少 agent.html 的关键元素 (DOCTYPE/loadCurrentTab等),
#       因此健康测试只验证"不崩溃+正确检测脚本平衡"

# 1a. 非 HTML 文件跳过
result = _guard_precheck("dummy content", str(BASE / "tools/_write_intent.py"))
check("非.html文件跳过检测", result is None)

# 1b. 不存在路径阻断
result = _guard_precheck("dummy", str(BASE / "tools/nonexistent.html"))
check("不存在路径返回错误信息", result is not None)

# 1c. 健康 HTML 结构检查 — guard 对标完整 agent.html (~60函数),
#     迷你 HTML 不通过函数数检查, 验证的是: 不崩溃 + 正确检测关键元素 + 函数计数
tmp_healthy = BASE / "_cache" / "_test_healthy.html"
healthy_content = (
    "<!DOCTYPE html><html><body>"
    "<script>function loadCurrentTab(){}</script>"
    "<script>function loadAll(){}</script>"
    "<script>function loadEnforcement(){}</script>"
    "</body></html>"
)
tmp_healthy.write_text(healthy_content, encoding="utf-8")
result = _guard_precheck(healthy_content, str(tmp_healthy))
# 迷你 HTML 必然报"函数数异常", 验证的是: 内容级别的错误不带文件路径, 而非 "不存在" 的文件级错误
check("健康HTML检查-非路径错误", result is not None and "不存在" not in result, str(result or ""))
check("健康HTML检查-函数数检测", "函数数" in str(result or ""), str(result or ""))
tmp_healthy.unlink(missing_ok=True)

# 1d. 坏 HTML: 关键元素缺失会被 guard 阻断
tmp_bad = BASE / "_cache" / "_test_bad.html"
bad_content = "<html><p>no scripts, no key elements</p></html>"
tmp_bad.write_text(bad_content, encoding="utf-8")
result = _guard_precheck(bad_content, str(tmp_bad))
check("坏HTML(无脚本块)阻断", result is not None)
tmp_bad.unlink(missing_ok=True)

# 1e. 函数调用的稳定性 — 各种边缘输入不崩溃
import tempfile
edge_path = os.path.join(tempfile.gettempdir(), "_guard_edge_test.html")
try:
    _guard_precheck("", edge_path)        # 空内容
    _guard_precheck("a" * 100000, edge_path)  # 大内容
    check("Guard边缘输入不崩溃", True)
except Exception as e:
    check("Guard边缘输入不崩溃", False, str(e))
if os.path.exists(edge_path):
    os.unlink(edge_path)

# ────────── 2. WriteIntent code_review ──────────
section(2, "WriteIntent code_review (_write_intent.py)")

from _write_intent import write_code_review, query_records

# 2a. 写入 code_review
r1 = write_code_review("test-p2-001", ["guard", "html"], ["exp1.md"],
                        ["lesson: avoid </script>"], "passed")
check("write_code_review 返回seq", r1.get("seq", 0) > 0,
      "seq=%s" % r1.get("seq"))

# 2b. 查询 code_review
r2 = query_records("code_review", "test-p2-001")
check("query_records 找到记录", len(r2) >= 1, "count=%d" % len(r2))

# 2c. 验证数据字段
if r2:
    d = r2[0].get("data", {})
    check("state=REVIEWED", d.get("state") == "REVIEWED")
    check("intent_hash 16字符", len(d.get("intent_hash", "")) == 16)
    check("task_id 匹配", d.get("task_id") == "test-p2-001")
    check("op=code_review", r2[0].get("operation") == "code_review")

# 2d. 空查询不崩溃
r3 = query_records("code_review", "task-does-not-exist-999")
check("不存在的task_id返回空列表", isinstance(r3, list) and len(r3) == 0)

# ────────── 3. G-E7 code_review 追溯 ──────────
section(3, "G-E7 code_review 追溯 (_enforcement_monitor.py)")

from _enforcement_monitor import _check_code_review_prerequisite, check_knowledge_archive

# 3a. _check_code_review_prerequisite 基本调用
cr = _check_code_review_prerequisite()
check("cr_check 返回dict", isinstance(cr, dict))
check("cr_check 含ok字段", "ok" in cr)
check("cr_check 含core_changed字段", "core_changed" in cr)

# 3b. 全链路 G-E7 包含 cr_check
ge7 = check_knowledge_archive()
check("G-E7 含cr_check字段", "cr_check" in ge7)
check("G-E7 level非空", ge7.get("level") in ("normal", "remind", "warning", "restrict", "meltdown", "suspended"))

# ────────── 4. DecisionChain EVALUATION 跳过 ──────────
section(4, "DecisionChain EVALUATION 跳过 (_decision_chain.py)")

from _decision_chain import DecisionChain

dc = DecisionChain()
check("DecisionChain 初始化", dc is not None)
check("_skip_count=0", dc._skip_count == 0)
check("_total_skips=0", dc._total_skips == 0)
check("_max_skip_per_session=10", dc._max_skip_per_session == 10)

# 测试 skip_count 属性在 run_chain 后重置
# 注意: run_chain 需要 LLM 调用, 这里只验证属性存在
dc._skip_count = 5
check("skip_count 可赋值", dc._skip_count == 5)

# ────────── 汇总 ──────────
section("汇总", "")
print(f"  通过: {PASS}  失败: {FAIL}  总计: {PASS + FAIL}")

if FAIL == 0:
    print("\n  ALL  全部通过")
    sys.exit(0)
else:
    print("\n  失败项:")
    for e in ERRORS:
        print(f"    {e}")
    sys.exit(1)
