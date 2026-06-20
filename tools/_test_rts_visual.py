#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
_rts_visual_test.py — RTS GUI 视觉回归测试
===========================================
Playwright 真实浏览器 → 截图 → 文字 OCR → 验证 GUI 功能
独立于 RTS 数据源，验证 GUI 结构和 API 响应是否正常。
"""
import sys, os, time, json, asyncio
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

TEST_RESULTS = []

async def run_visual_test():
    from playwright.async_api import async_playwright
    results = {"passed": True, "steps": [], "errors": []}

    async with async_playwright() as p:
        try:
            browser = await p.chromium.connect_over_cdp("http://127.0.0.1:9222", timeout=5000)
        except Exception:
            try:
                browser = await p.chromium.launch(headless=True)
            except Exception as e:
                results["passed"] = False
                results["errors"].append(f"Browser unavailable: {e}")
                return results

        page = await browser.new_page()
        try:
            await page.goto("http://127.0.0.1:8899", timeout=10000, wait_until="networkidle")
            await page.wait_for_timeout(2000)

            body_text = await page.evaluate("document.body.innerText")

            checks = [
                ("GUI loaded", "盘古" in body_text or "CFA" in body_text or "Agent" in body_text),
                ("Quant tab exists", await page.locator('[data-tab="quant"]').count() > 0),
            ]
            for name, ok in checks:
                results["steps"].append({"step": name, "ok": ok})
                if not ok: results["passed"] = False

            # Navigate to quant tab
            quant_btn = page.locator('[data-tab="quant"]')
            if await quant_btn.count() > 0:
                await quant_btn.first.click()
                await page.wait_for_timeout(1500)
                quant_text = await page.evaluate("""
                    () => {
                        var tab = document.getElementById("tab-quant");
                        return tab ? tab.innerText.substring(0, 500) : "";
                    }
                """)
                quant_checks = [
                    ("Pipeline Cycles", "Pipeline Cycles" in quant_text or "管道循环" in quant_text),
                    ("Signals Processed", "Signals Processed" in quant_text or "信号处理" in quant_text),
                    ("Toggle buttons", "start" in quant_text or "启动" in quant_text or "启动" in quant_text),
                ]
                for name, ok in quant_checks:
                    results["steps"].append({"step": f"Quant: {name}", "ok": ok})
                    if not ok: results["passed"] = False

            # Screenshot
            screenshot_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "_cache", "test_screenshots")
            os.makedirs(screenshot_dir, exist_ok=True)
            path = os.path.join(screenshot_dir, f"rts_visual_{int(time.time())}.png")
            await page.screenshot(path=path, full_page=False)
            results["screenshot"] = path
            results["steps"].append({"step": "Screenshot", "ok": True, "path": path})

        except Exception as e:
            results["passed"] = False
            results["errors"].append(str(e))
        finally:
            await browser.close()

    return results


def run():
    result = asyncio.run(run_visual_test())
    print(json.dumps(result, ensure_ascii=False, indent=2))

    try:
        from _write_intent import write_intent
        write_intent("rts_visual_test", "pangu", {
            "passed": result["passed"],
            "steps": len(result.get("steps", [])),
            "errors": result.get("errors", [])[:3],
            "screenshot": result.get("screenshot", "")
        })
    except: pass

    return result

if __name__ == "__main__":
    run()
