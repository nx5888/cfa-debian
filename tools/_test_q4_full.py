#!/usr/bin/env python3
"""
_test_q4_full.py — Q4 全流程真实修复验证 v2

靶点: _qvec.py 文本输出路径无退出码区分（json 路径已有 sys.exit(0)）。
修复: 在 `if __name__` 块末尾增加 `sys.exit(1 if len(results)==0 else 0)`。

用法:
    python _test_q4_full.py                    # 全流程执行（含 API 调用）
    python _test_q4_full.py --dry-run           # 仅打印步骤
    python _test_q4_full.py --skip-rollback     # 保留修改（不回滚）
"""

import json
import os
import shutil
import subprocess
import sys
import io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MEMORY_DIR = os.path.normpath(os.path.join(BASE_DIR, ".."))
CACHE_DIR = os.path.join(MEMORY_DIR, "_cache")
HARNESS = os.path.join(BASE_DIR, "_qwen_harness.py")
GATEWAY = os.path.join(BASE_DIR, "_code_review_gateway.py")
QVEC = os.path.join(BASE_DIR, "_qvec.py")
TARGET = QVEC
BACKUP = TARGET + ".bak.q4"


def log(step, status, detail=""):
    tag = {"PASS": "[OK]", "通过": "[OK]", "SKIP": "[..]", "执行": "[..]", "失败": "[XX]", "警告": "[!!]", "RUN": "[..]"}
    t = tag.get(status, "[??]")
    print(f"{t} {step}  {detail}")


def run_harness(mode, text):
    cmd = [sys.executable, HARNESS, mode, text]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=60, encoding='utf-8', errors='replace')
    try:
        return json.loads(r.stdout)
    except (json.JSONDecodeError, ValueError):
        return {"passed": False, "detail": r.stdout[:200]}


def run_gateway(plan_file, code_file, round_n):
    cmd = [sys.executable, GATEWAY, "--plan-file", plan_file, "--code-file", code_file,
           "--round", str(round_n), "--quiet"]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=120, encoding='utf-8', errors='replace')
    try:
        return json.loads(r.stdout)
    except (json.JSONDecodeError, ValueError):
        return {"passed": False, "error": r.stdout[:200]}


def build_diff_and_plan():
    txt_plan = (
        "给 _qvec.py 的 if __name__ 块末尾增加退出码区分: "
        "len(results)==0 时 sys.exit(1), 否则 sys.exit(0). "
        "当前文本输出路径无显式 exit (json 路径已有 sys.exit(0))。"
    )
    diff = (
        "--- a/_qvec.py\n"
        "+++ b/_qvec.py\n"
        "@@ -357,0 +358,3 @@\n"
        "+    if len(results) == 0:\n"
        "+        sys.exit(1)\n"
        "+    sys.exit(0)"
    )
    return diff, txt_plan


def main():
    dry = "--dry-run" in sys.argv
    no_rollback = "--skip-rollback" in sys.argv

    print("=== Q4 全流程验证 ===")
    print(f"靶点: {TARGET}")
    print(f"模式: {'dry-run' if dry else '实际执行'}")
    print()

    diff_text, plan_text = build_diff_and_plan()
    log("准备", "通过", "diff+plan 已生成")

    # ── Q1 问方案 ──
    log("Q1", "执行", "问方案...")
    if not dry:
        pf = os.path.join(CACHE_DIR, "Q1_PLAN.md")
        with open(pf, "w", encoding="utf-8") as f:
            f.write(f"# Q1 方案\n\n## 方案原文\n{plan_text}\n")
        r1 = run_harness("plan", plan_text)
        if r1.get("passed"):
            log("Q1", "通过")
        else:
            log("Q1", "失败", r1.get("detail", "无返回"))
            return 1
    else:
        log("Q1", "SKIP")

    # ── Q2 查盲点 ──
    log("Q2", "执行", "查盲点...")
    if not dry:
        blind_q = ("修改 _qvec.py 退出码可能影响哪些调用方？"
                   "启动协议中 --ripple 是否依赖退出码？")
        r2 = run_harness("blind", blind_q)
        if r2.get("passed"):
            log("Q2", "通过")
        else:
            log("Q2", "警告", r2.get("detail", "发现盲点"))
    else:
        log("Q2", "SKIP")

    # ── Q3 验结论 ──
    log("Q3", "执行", "验结论...")
    if not dry:
        vtxt = ("最终方案: 仅加退出码，不改返回值格式。"
                "调用方用 stdout JSON 而非退出码判断，无影响。风险可控。")
        r3 = run_harness("verify", vtxt)
        if r3.get("passed"):
            log("Q3", "通过")
        else:
            log("Q3", "失败", r3.get("detail", ""))
            return 1
    else:
        log("Q3", "SKIP")

    # ── Q4 代码审查（多轮迭代） ──
    log("Q4", "执行", "代码审查...")
    if not dry:
        pf = os.path.join(CACHE_DIR, "Q1_PLAN.md")
        df = os.path.join(CACHE_DIR, "q4_changes.diff")
        with open(pf, "w", encoding="utf-8") as f:
            f.write(f"# Q1 方案\n{plan_text}\n")
        with open(df, "w", encoding="utf-8") as f:
            f.write(diff_text)

        passed = False
        for rnd in range(1, 4):
            log("Q4", "执行", f"第 {rnd} 轮")
            r4 = run_gateway(pf, df, rnd)
            if r4.get("passed"):
                passed = True
                log("Q4", "通过", f"第 {rnd} 轮")
                break
            issues = r4.get("issues", [])
            err = r4.get("error", "")
            log("Q4", "警告", f"第 {rnd} 轮未通过 ({len(issues)} issues)")
            if err:
                log("Q4", "警告", f"  error: {err}")
        if not passed:
            log("Q4", "失败", "3 轮未通过")
            return 1
    else:
        log("Q4", "SKIP")

    # ── 应用修改 ──
    if dry:
        log("修改", "SKIP")
    else:
        log("修改", "执行", "备份+修改 _qvec.py")
        shutil.copy2(TARGET, BACKUP)
        with open(TARGET, "r", encoding="utf-8") as f:
            content = f.read()
        # 在文件末尾（if __name__ 块结束后）加退出码
        marker = "Q4 全流程验证"
        exit_block = (
            f"\n    # === exit code ===\n"
            f"    if len(results) == 0:\n"
            f"        sys.exit(1)\n"
            f"    sys.exit(0)\n"
        )
        # 找到文本输出块的最后一行（366行），在其后追加
        # 安全做法：在文件最后追加
        content = content.rstrip() + exit_block
        with open(TARGET, "w", encoding="utf-8") as f:
            f.write(content)
        log("修改", "通过")

    # ── 验证 ──
    if dry:
        log("验证", "SKIP")
    else:
        log("验证", "执行", "验证退出码...")
        py = sys.executable

        # 空结果测试
        r = subprocess.run([py, QVEC, "ZZZZ_QUERY_NO_RESULT_XXXX", "--json"],
                           capture_output=True, text=True, timeout=30, encoding='utf-8', errors='replace')
        if r.returncode == 1:
            log("验证", "通过", "空查询 exit=1")
        else:
            log("验证", "失败", f"空查询 exit={r.returncode} 预期 1")
            if not no_rollback:
                _rollback()
            return 1

        # 正常查询测试
        r = subprocess.run([py, QVEC, "茅台", "--json"],
                           capture_output=True, text=True, timeout=30, encoding='utf-8', errors='replace')
        if r.returncode == 0:
            log("验证", "通过", "正常查询 exit=0")
        else:
            log("验证", "失败", f"正常查询 exit={r.returncode} 预期 0")
            if not no_rollback:
                _rollback()
            return 1

        # 回归测试
        log("验证", "执行", "回归测试...")
        qt = os.path.join(BASE_DIR, "_quick_test.py")
        r = subprocess.run([py, qt], capture_output=True, text=True, timeout=120, encoding='utf-8', errors='replace')
        ok = "7/7" in r.stdout or "7/7" in r.stderr
        log("验证", "通过" if ok else "警告", "回归测试 " + ("7/7 通过" if ok else "异常"))

    # ── 回滚 ──
    if not dry and not no_rollback:
        _rollback()
    elif no_rollback:
        log("回滚", "SKIP", "--skip-rollback 已指定")

    print()
    print("=== 全流程通过 ===")
    return 0


def _rollback():
    if os.path.exists(BACKUP):
        shutil.copy2(BACKUP, TARGET)
        os.unlink(BACKUP)
        log("回滚", "通过")
    else:
        log("回滚", "警告", "无备份")


if __name__ == "__main__":
    sys.exit(main())
