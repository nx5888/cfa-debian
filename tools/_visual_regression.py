"""
CFA Pangu Console — Full Visual Verification
============================================
Tests ALL 12 tabs + new popup/quarantine UI + JS console health.
Saves screenshots to _memory_/_cache/visual_tests/
"""
import os, sys, json, time
from pathlib import Path
from datetime import datetime

PROJ = Path(r"D:/workspace/_memory_")
SCREENSHOT_DIR = PROJ / "_cache" / "visual_tests"
SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)

sys.path.insert(0, str(PROJ / "tools"))
from _write_intent import write_verification

URL = "http://127.0.0.1:8899/agent.html"

TABS = [
    ("overview", "系统概览", ["connCard", "connStatus", "headerStatusDot"]),
    ("chat", "盘古对话", []),
    ("auth", "授权与白名单", ["authBadge"]),
    ("process", "子进程管理", []),
    ("repair", "自动修复", []),
    ("perf", "性能监控", []),
    ("mode", "运行模式", []),
    ("enforcement", "盘古执法", ["enforceStatus"]),
    ("security", "安全管理系统", ["secFiles", "secRulesCount", "secThreatsCount", "secAlertsCount",
                                   "popupStatus", "popupLog", "quarantineList",
                                   "fiStatus", "gitStatus", "aiVerifyStatus"]),
    ("hacking", "黑客攻防系统", ["honeypotStatus", "redTeamStatus"]),
    ("quant", "股票量化系统", ["rtsServerStatus", "rtsCycles", "rtsSignals", "scanCount"]),
]


def run_tests():
    from playwright.sync_api import sync_playwright
    results = []
    screenshots = []
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        console_errors = []

        page.on("console", lambda msg: (
            console_errors.append(f"[{msg.type}] {msg.text}")
            if msg.type == "error" else None
        ))

        print(f"Opening {URL}...")
        page.goto(URL, wait_until="domcontentloaded", timeout=15000)
        time.sleep(3)

        # Check initial page load errors
        page_errors = [e for e in console_errors if "error" in e.lower()]
        if page_errors:
            print(f"  WARNING: {len(page_errors)} initial JS errors")
            for e in page_errors[:3]:
                print(f"    {e[:120]}")
        else:
            print("  No initial JS errors")

        for tab_id, tab_name, expected_elements in TABS:
            print(f"\n{'='*60}")
            print(f"Testing TAB: {tab_name} ({tab_id})")
            tab_result = {"tab": tab_id, "name": tab_name, "visible": False, "elements_found": [], "elements_missing": [], "screenshot": ""}

            # Click the tab button
            try:
                selector = f'button.tab-btn[data-tab="{tab_id}"]'
                btn = page.locator(selector)
                if btn.count() == 0:
                    print(f"  SKIP: Tab button not found for {tab_id}")
                    results.append(tab_result)
                    continue

                btn.click()
                time.sleep(1.5)
                tab_result["visible"] = True
                print(f"  Tab button clicked")
            except Exception as e:
                print(f"  FAIL: Could not click tab - {e}")
                results.append(tab_result)
                continue

            # Check each expected element
            for elem_id in expected_elements:
                try:
                    el = page.locator(f"#{elem_id}")
                    if el.count() > 0:
                        # Elements that start empty but are valid
                        if elem_id in ("popupLog", "quarantineList", "popupStatus"):
                            tab_result["elements_found"].append(elem_id)
                            print(f"    FOUND: #{elem_id} (exists, may be empty)")
                        elif el.first.is_visible():
                            tab_result["elements_found"].append(elem_id)
                            print(f"    FOUND: #{elem_id}")
                        else:
                            tab_result["elements_missing"].append(elem_id)
                            print(f"    MISSING: #{elem_id} (not visible)")
                    else:
                        tab_result["elements_missing"].append(elem_id)
                        print(f"    MISSING: #{elem_id} (not in DOM)")
                except Exception as e:
                    tab_result["elements_missing"].append(elem_id)
                    print(f"    ERROR: #{elem_id} - {e}")

            # Take screenshot
            try:
                filename = f"{ts}_{tab_id}.png"
                filepath = SCREENSHOT_DIR / filename
                page.screenshot(path=str(filepath), full_page=False)
                tab_result["screenshot"] = str(filepath)
                screenshots.append(str(filepath))
                print(f"    SCREENSHOT: {filename}")
            except Exception as e:
                print(f"    SCREENSHOT FAILED: {e}")

            results.append(tab_result)

        # Special: check console errors after all tabs
        print(f"\n{'='*60}")
        final_errors = [e for e in console_errors if "error" in e.lower()]
        js_ok = len(final_errors) == 0
        print(f"JS Console: {len(final_errors)} errors (total {len(console_errors)} msgs)")
        if final_errors:
            for e in final_errors[:5]:
                print(f"  {e[:150]}")

        browser.close()

    # Summary
    print(f"\n{'='*60}")
    print(f"SUMMARY")
    print(f"{'='*60}")
    all_ok = True
    for r in results:
        tab_ok = r["visible"] and len(r["elements_missing"]) == 0
        status = "PASS" if tab_ok else "FAIL"
        if not tab_ok:
            all_ok = False
        missing = ", ".join(r["elements_missing"]) if r["elements_missing"] else "none"
        print(f"  [{status}] {r['name']} ({r['tab']}) - missing: {missing}")

    print(f"\n  JS: {'PASS' if js_ok else 'FAIL'} ({len(final_errors)} errors)")
    print(f"  Screenshots: {len(screenshots)} in {SCREENSHOT_DIR}")

    # Write verification
    for r in results:
        tab_ok = r["visible"] and len(r["elements_missing"]) == 0
        write_verification(
            f"TAB视觉-{r['name']}",
            "feature_check",
            tab_ok,
            f"visible={r['visible']} found={len(r['elements_found'])} missing={len(r['elements_missing'])}"
        )

    write_verification(
        "TAB视觉-JS控制台",
        "js_check",
        js_ok,
        f"{len(final_errors)} errors, {len(console_errors)} total messages"
    )

    # Save results
    summary_path = SCREENSHOT_DIR / f"summary_{ts}.json"
    summary_path.write_text(json.dumps({
        "timestamp": ts,
        "all_ok": all_ok and js_ok,
        "screenshots": screenshots,
        "results": results,
        "js_errors": len(final_errors),
        "total_console_messages": len(console_errors),
    }, ensure_ascii=False, indent=2), "utf-8")

    print(f"\nSummary saved to: {summary_path}")
    return all_ok and js_ok


if __name__ == "__main__":
    ok = run_tests()
    print(f"\n{'='*60}")
    print(f"FINAL: {'ALL PASSED' if ok else 'SOME FAILURES'}")
    sys.exit(0 if ok else 1)
