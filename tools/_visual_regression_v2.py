"""
CFA Pangu Console — Data-Loaded Visual Verification v2
======================================================
Per-tab: waits for API data, checks text content is NOT placeholder,
verifies real values are rendered. Playwright acts as OCR proxy.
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

# Per-tab data verification rules
# Format: (tab_id, tab_name, checks)
# Each check: (selector, description, validator_fn)
# validator_fn(text) -> (passed: bool, detail: str)
TABS = []

def T(tab_id, name, *checks):
    TABS.append((tab_id, name, checks))

def text_is_not_placeholder():
    """Returns True if text is NOT a placeholder like '--' or '加载中...'"""
    def check(text):
        text = (text or "").strip()
        if not text:
            return False, "空文本"
        if text in ("--", "...", "加载中...", "检测中", "检测中..."):
            return False, f"占位文本: {text}"
        return True, f"真实数据: {text[:60]}"
    return check

def text_contains_number():
    """Returns True if text contains any digit"""
    def check(text):
        text = (text or "").strip()
        if re.search(r'\d', text):
            return True, f"含数字: {text[:60]}"
        return False, f"无数字: {text[:60]}"
    return check

def text_contains(needle, label=None):
    """Returns True if text contains the needle string"""
    def check(text):
        text = (text or "").strip()
        label2 = label or needle
        if needle in text:
            return True, f"含'{label2}': {text[:60]}"
        return False, f"不含'{label2}': {text[:60]}"
    return check

def text_not_empty():
    def check(text):
        text = (text or "").strip()
        if text and text not in ("--", "...", ""):
            return True, f"有内容: {text[:60]}"
        return False, "无内容"
    return check

# Define all tabs with data checks
T("overview", "系统概览",
  ("#connStatus", "连接状态", text_is_not_placeholder()),
  ("#headerStatusText", "页头状态", text_contains("在线")),
)

T("auth", "授权与白名单",
  ("#authBadge", "认证徽章", text_not_empty()),
)

T("process", "子进程管理",
  ("#tab-process", "进程TAB容器", text_is_not_placeholder()),
)

T("perf", "性能监控",
  ("#tab-perf", "性能TAB容器", text_is_not_placeholder()),
)

T("mode", "运行模式",
  ("#tab-mode", "模式TAB容器", text_is_not_placeholder()),
)

T("enforcement", "盘古执法",
  ("#enforceStatus", "执法状态", text_is_not_placeholder()),
)

T("security", "安全管理系统",
  ("#secFiles", "受保护文件数", text_is_not_placeholder()),
  ("#secRulesCount", "防护规则数", text_is_not_placeholder()),
  ("#secThreatsCount", "威胁端口数", text_is_not_placeholder()),
  ("#secAlertsCount", "告警次数", text_contains_number()),
  ("#fiStatus", "文件完整性", text_is_not_placeholder()),
  ("#gitStatus", "Git状态", text_is_not_placeholder()),
  ("#aiVerifyStatus", "AI验证状态", text_is_not_placeholder()),
  ("#popupStatus", "弹窗拦截状态", text_not_empty()),
)

T("hacking", "黑客攻防系统",
  ("#honeypotStatus", "蜜罐状态", text_is_not_placeholder()),
  ("#redTeamStatus", "红队状态", text_is_not_placeholder()),
)

T("quant", "股票量化系统",
  ("#rtsServerStatus", "RTS服务器", text_is_not_placeholder()),
  ("#rtsCycles", "管道循环", text_is_not_placeholder()),
  ("#rtsSignals", "信号处理", text_is_not_placeholder()),
  ("#scanCount", "自选股数", text_is_not_placeholder()),
)


def run_tests():
    from playwright.sync_api import sync_playwright
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    results = []
    screenshots = []
    console_errors = []
    api_responses = []

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 900})

        # Track console errors
        page.on("console", lambda msg: (
            console_errors.append(msg.text) if msg.type == "error" else None
        ))

        # Track network responses
        page.on("response", lambda resp: (
            api_responses.append(f"{resp.status} {resp.url}") 
            if "/api/" in resp.url else None
        ))

        print(f"Opening {URL}...")
        page.goto(URL, wait_until="commit", timeout=30000)
        # Wait for tab bar to render (JS execution)
        try:
            page.wait_for_selector("button.tab-btn", timeout=15000)
            print("  Tab bar rendered")
        except:
            print("  WARNING: Tab bar not rendered within 15s")
        time.sleep(2)  # additional time for async data

        # Verify initial load
        init_errors = len([e for e in console_errors if "error" in e.lower()])
        print(f"  Initial JS errors: {init_errors}")

        for tab_id, tab_name, checks in TABS:
            print(f"\n{'='*60}")
            print(f"TAB: {tab_name} ({tab_id})")
            tab_result = {
                "tab": tab_id, "name": tab_name, "visible": False,
                "checks_passed": 0, "checks_failed": 0, "details": [], "screenshot": ""
            }

            # Click tab
            try:
                selector = f'button.tab-btn[data-tab="{tab_id}"]'
                btn = page.locator(selector)
                if btn.count() == 0:
                    print(f"  SKIP: Tab button not found")
                    results.append(tab_result)
                    continue
                btn.click()
                tab_result["visible"] = True
            except Exception as e:
                print(f"  FAIL: click - {e}")
                results.append(tab_result)
                continue

            # Wait for data to load (poll for placeholder disappearance)
            time.sleep(1.0)

            # For tabs that load async data, wait longer and poll
            max_wait = 10  # seconds
            if tab_id in ("overview", "security", "hacking", "quant", "enforcement", "auth"):
                for attempt in range(max_wait * 2):
                    all_loaded = True
                    for selector, desc, validator in checks:
                        el = page.locator(selector)
                        if el.count() > 0:
                            text = el.first.text_content() or ""
                            if not text.strip() or text.strip() in ("--", "...", "加载中...", "检测中"):
                                all_loaded = False
                                break
                    if all_loaded:
                        break
                    time.sleep(0.5)
                if attempt > 0:
                    print(f"    Waited {attempt * 0.5:.1f}s for data")

            # Run content checks
            for selector, desc, validator in checks:
                try:
                    el = page.locator(selector)
                    if el.count() == 0:
                        tab_result["checks_failed"] += 1
                        tab_result["details"].append(f"❌ {desc} ({selector}): 元素不存在")
                        print(f"    ❌ {desc}: 元素不存在")
                        continue

                    text = el.first.text_content() or ""
                    passed, detail = validator(text)
                    if passed:
                        tab_result["checks_passed"] += 1
                        tab_result["details"].append(f"✅ {desc}: {detail}")
                        print(f"    ✅ {desc}: {detail}")
                    else:
                        tab_result["checks_failed"] += 1
                        tab_result["details"].append(f"❌ {desc}: {detail}")
                        print(f"    ❌ {desc}: {detail}")
                except Exception as e:
                    tab_result["checks_failed"] += 1
                    tab_result["details"].append(f"❌ {desc}: 异常-{e}")
                    print(f"    ❌ {desc}: {e}")

            # Screenshot
            try:
                filename = f"{ts}_{tab_id}.png"
                filepath = SCREENSHOT_DIR / filename
                page.screenshot(path=str(filepath), full_page=False)
                tab_result["screenshot"] = str(filepath)
                screenshots.append(str(filepath))
                print(f"    📸 {filename}")
            except Exception as e:
                print(f"    📸 FAIL: {e}")

            results.append(tab_result)

        browser.close()

    # Summary
    total_pass = sum(1 for r in results if r["checks_failed"] == 0 and r["visible"])
    total_fail = sum(1 for r in results if r["checks_failed"] > 0 or not r["visible"])
    js_ok = len([e for e in console_errors if "error" in e.lower()]) == 0
    api_count = len(set(r.split(" ")[1].split("?")[0] for r in api_responses if "/api/" in r))

    print(f"\n{'='*60}")
    print(f"FINAL RESULTS")
    print(f"{'='*60}")
    for r in results:
        total_checks = r["checks_passed"] + r["checks_failed"]
        status = "✅" if r["checks_failed"] == 0 else "❌"
        print(f"  {status} {r['name']}: {r['checks_passed']}/{total_checks} checks passed")
        if r["checks_failed"] > 0:
            for d in r["details"]:
                if d.startswith("❌"):
                    print(f"      {d}")

    print(f"\n  TABs: {total_pass} pass / {total_fail} fail / {len(results)} total")
    print(f"  JS: {'PASS' if js_ok else 'FAIL'} ({len(console_errors)} errors)")
    print(f"  API calls: {api_count} unique endpoints")
    print(f"  Screenshots: {len(screenshots)}")

    # WriteIntent
    for r in results:
        tab_ok = r["checks_failed"] == 0 and r["visible"]
        write_verification(
            f"数据闭环-{r['name']}TAB",
            "feature_check",
            tab_ok,
            f"checks: {r['checks_passed']}/{r['checks_passed']+r['checks_failed']} passed"
        )
    write_verification(
        "数据闭环-JS健康",
        "js_check",
        js_ok,
        f"{len(console_errors)} console errors, {api_count} API endpoints"
    )

    # Save summary
    summary_path = SCREENSHOT_DIR / f"summary_data_{ts}.json"
    summary_path.write_text(json.dumps({
        "timestamp": ts,
        "all_ok": total_fail == 0 and js_ok,
        "tabs_passed": total_pass,
        "tabs_failed": total_fail,
        "js_ok": js_ok,
        "api_endpoints": api_count,
        "screenshots": screenshots,
        "results": results,
    }, ensure_ascii=False, indent=2), "utf-8")

    print(f"\nSummary: {summary_path}")
    return total_fail == 0 and js_ok


if __name__ == "__main__":
    ok = run_tests()
    print(f"\n{'='*60}")
    print(f"VERDICT: {'✅ ALL DATA VERIFIED' if ok else '❌ DATA GAPS DETECTED'}")
    sys.exit(0 if ok else 1)
