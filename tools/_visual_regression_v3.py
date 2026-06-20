"""
CFA Pangu Console — Single-Tab Data Verification v3
====================================================
Tests ONE tab at a time with generous waits to avoid
overloading the ZeroMQ agent queue.
"""
import os, sys, json, re, time
from pathlib import Path
from datetime import datetime

PROJ = Path(r"D:/workspace/_memory_")
SCREENSHOT_DIR = PROJ / "_cache" / "visual_tests"
SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)

sys.path.insert(0, str(PROJ / "tools"))
from _write_intent import write_verification

URL = "http://127.0.0.1:8899/agent.html"

def text_is_data(text):
    text = (text or "").strip()
    if not text or text in ("--", "...", "加载中...", "检测中", "检测中..."):
        return False, f"占位: '{text}'"
    if re.search(r'\d', text):
        return True, f"数值: {text[:60]}"
    return True, f"文本: {text[:60]}"

def text_not_empty(text):
    text = (text or "").strip()
    if text and text not in ("--", "...", ""):
        return True, f"有内容: {text[:80]}"
    return False, "空/占位"

# Each tab: (tab_id, label, [(selector, description)])
TABS = [
    ("overview", "系统概览", [
        ("#connStatus", "连接状态"),
        ("#headerStatusText", "在线标识"),
    ]),
    ("auth", "授权", [
        ("#authBadge", "认证徽章"),
    ]),
    ("enforcement", "盘古执法", [
        ("#enforceStatus", "闸门状态"),
    ]),
    ("security", "安全管理", [
        ("#secAlertsCount", "告警次数"),
        ("#fiStatus", "文件完整性"),
        ("#gitStatus", "Git状态"),
        ("#aiVerifyStatus", "AI验证"),
        ("#popupStatus", "弹窗拦截"),
        ("#popupLog", "弹窗日志区"),
        ("#quarantineList", "隔离区"),
    ]),
    ("hacking", "黑客攻防", [
        ("#honeypotStatus", "蜜罐状态"),
        ("#redTeamStatus", "红队状态"),
    ]),
    ("quant", "量化系统", [
        ("#rtsServerStatus", "RTS服务器"),
        ("#scanCount", "自选股数"),
        ("#rtsCycles", "管道循环"),
        ("#rtsSignals", "信号处理"),
    ]),
]


def test_tab(page, tab_id, label, checks):
    print(f"\n{'='*60}")
    print(f"TAB: {label} ({tab_id})")

    # Click tab
    btn = page.locator(f'button.tab-btn[data-tab="{tab_id}"]')
    if btn.count() == 0:
        print("  SKIP: button not found")
        return {"tab": tab_id, "label": label, "visible": False, "passed": 0, "failed": len(checks), "details": []}
    
    btn.click()
    print(f"  Clicked tab")

    # Wait for data with polling
    results = []
    for selector, desc in checks:
        found = False
        for attempt in range(30):  # 15 seconds max
            el = page.locator(selector)
            if el.count() > 0:
                text = el.first.text_content() or ""
                ok, detail = text_is_data(text) if selector not in ("#popupLog", "#quarantineList") else (True, "元素存在")
                if ok:
                    results.append((True, desc, detail))
                    found = True
                    break
            time.sleep(0.5)
        
        if not found:
            # One more check: element exists even if empty?
            el = page.locator(selector)
            if el.count() > 0:
                text = el.first.text_content() or ""
                results.append((False, desc, f"无数据: '{text.strip()[:40]}'"))
            else:
                results.append((False, desc, "元素不存在"))
    
    # Screenshot
    filename = f"data_{tab_id}.png"
    filepath = SCREENSHOT_DIR / filename
    page.screenshot(path=str(filepath), full_page=False)

    passed = sum(1 for r in results if r[0])
    failed = sum(1 for r in results if not r[0])
    
    print(f"  Results: {passed}/{passed+failed} passed")
    for ok, desc, detail in results:
        print(f"    {'✅' if ok else '❌'} {desc}: {detail}")
    print(f"  📸 {filename}")

    return {
        "tab": tab_id, "label": label, "visible": True,
        "passed": passed, "failed": failed,
        "screenshot": str(filepath), "details": [
            {"check": desc, "ok": ok, "detail": detail}
            for ok, desc, detail in results
        ]
    }


def run_tests():
    from playwright.sync_api import sync_playwright
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    all_results = []
    console_errors = []

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.on("console", lambda msg: console_errors.append(msg.text) if msg.type == "error" else None)

        print(f"Loading {URL}...")
        page.goto(URL, wait_until="commit", timeout=30000)
        try:
            page.wait_for_selector("button.tab-btn", timeout=20000)
            print("Page loaded OK")
        except:
            print("WARNING: Tab bar not found")
        time.sleep(2)

        # Test each tab with cooldown between
        for i, (tab_id, label, checks) in enumerate(TABS):
            if i > 0:
                print(f"\n  ...cooling down {3}s...")
                time.sleep(3)
            result = test_tab(page, tab_id, label, checks)
            all_results.append(result)

        browser.close()

    # Summary
    js_ok = len(console_errors) == 0
    total_pass = sum(1 for r in all_results if r["failed"] == 0)
    total_fail = sum(1 for r in all_results if r["failed"] > 0)

    print(f"\n{'='*60}")
    print(f"FINAL")
    print(f"{'='*60}")
    for r in all_results:
        status = "✅" if r["failed"] == 0 else "❌"
        print(f"  {status} {r['label']}: {r['passed']}/{r['passed']+r['failed']} passed")

    print(f"\n  TABs: {total_pass}/{len(all_results)} pass")
    print(f"  JS: {'PASS' if js_ok else 'FAIL'} ({len(console_errors)} errors)")

    # WriteIntent
    for r in all_results:
        tab_ok = r["failed"] == 0
        write_verification(
            f"数据闭环-{r['label']}TAB",
            "feature_check",
            tab_ok,
            f"checks: {r['passed']}/{r['passed']+r['failed']} passed"
        )
    write_verification("数据闭环-JS健康", "js_check", js_ok, f"{len(console_errors)} errors")

    # Save
    summary = {
        "timestamp": ts,
        "all_ok": total_fail == 0 and js_ok,
        "tabs_passed": total_pass, "tabs_failed": total_fail,
        "js_ok": js_ok, "results": all_results
    }
    (SCREENSHOT_DIR / f"summary_data_{ts}.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), "utf-8")

    all_ok = total_fail == 0 and js_ok
    print(f"\nVERDICT: {'✅ ALL DATA VERIFIED' if all_ok else '❌ DATA GAPS'}")
    return all_ok


if __name__ == "__main__":
    ok = run_tests()
    sys.exit(0 if ok else 1)
