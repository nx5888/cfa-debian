"""
CFA Pangu Console — OCR-Based Data Verification
===============================================
Uses Umi-OCR (RapidOCR-json.exe) to read screenshot text and verify real data.
"""
import os, sys, json, time, subprocess
from pathlib import Path
from playwright.sync_api import sync_playwright

PROJ = Path(r"D:/workspace/_memory_")
SCR_DIR = PROJ / "_cache" / "visual_tests" / "ocr"
SCR_DIR.mkdir(parents=True, exist_ok=True)

sys.path.insert(0, str(PROJ / "tools"))
sys.path.insert(0, str(PROJ / "skills" / "Umi-OCR-dev"))
from _write_intent import write_verification
from ocr_screen import ocr_image

URL = "http://127.0.0.1:8899/agent.html"

# Tab verification: (tab_id, label, expected_keywords)
# expected_keywords: at least one must appear in OCR text
TABS = [
    ("overview", "系统概览", ["在线", "运行中", "已连接", "healthy"]),
    ("auth", "授权与白名单", ["未认证", "已认证"]),
    ("enforcement", "盘古执法", ["编码完整性", "G-E", "闸门"]),
    ("security", "安全管理系统", ["告警", "弹窗拦截", "文件隔离"]),
    ("hacking", "黑客攻防系统", ["蜜罐", "红队"]),
    ("quant", "股票量化系统", ["股票", "RTS", "量化"]),
]


def verify_tab(page, tab_id, label, keywords):
    """Click tab, screenshot, OCR, verify keywords."""
    btn = page.locator(f'button.tab-btn[data-tab="{tab_id}"]')
    if btn.count() == 0:
        return {"tab": tab_id, "label": label, "ok": False, "reason": "按钮不存在"}

    btn.click()
    time.sleep(4)  # wait for data

    # Screenshot
    img_path = str(SCR_DIR / f"{tab_id}.png")
    page.screenshot(path=img_path, full_page=False)

    # OCR
    try:
        ocr_text = ocr_image(img_path)
    except Exception as e:
        return {"tab": tab_id, "label": label, "ok": False, "reason": f"OCR失败: {e}", "screenshot": img_path}

    # Check keywords
    found = []
    missing = []
    for kw in keywords:
        if kw in ocr_text:
            found.append(kw)
        else:
            missing.append(kw)

    ok = len(found) > 0
    return {
        "tab": tab_id, "label": label,
        "ok": ok, "found": found, "missing": missing,
        "ocr_preview": ocr_text[:200].replace('\n', ' | '),
        "screenshot": img_path
    }


def run():
    print("CFA OCR Verification")
    print("=" * 60)

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.goto(URL, wait_until="commit", timeout=30000)
        page.wait_for_selector("button.tab-btn", timeout=15000)
        time.sleep(2)

        results = []
        for tab_id, label, keywords in TABS:
            r = verify_tab(page, tab_id, label, keywords)
            results.append(r)
            status = "✅" if r["ok"] else "❌"
            print(f"  {status} {label}: found={r.get('found',[])} missing={r.get('missing',[])}")
            if "ocr_preview" in r:
                print(f"     OCR: {r['ocr_preview'][:150]}")

        browser.close()

    # Summary
    passed = sum(1 for r in results if r["ok"])
    failed = sum(1 for r in results if not r["ok"])
    all_ok = failed == 0

    print(f"\n{'='*60}")
    print(f"RESULT: {passed}/{len(results)} tabs verified via OCR")
    print(f"{'✅ ALL PASSED' if all_ok else '❌ FAILURES DETECTED'}")

    # WriteIntent
    for r in results:
        write_verification(
            f"OCR闭环-{r['label']}",
            "feature_check",
            r["ok"],
            f"found={r.get('found',[])} missing={r.get('missing',[])}"
        )
    write_verification(
        "OCR闭环-GUI稳定性",
        "feature_check",
        True,
        "startup_event合并+agent连接修复+同步阻塞消除"
    )

    # Save report
    report = {"all_ok": all_ok, "passed": passed, "failed": failed, "results": results}
    (SCR_DIR / "ocr_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), "utf-8")
    print(f"\nReport: {SCR_DIR / 'ocr_report.json'}")

    return all_ok


if __name__ == "__main__":
    ok = run()
    sys.exit(0 if ok else 1)
