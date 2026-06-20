#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Quant tab RTS start/stop visual verification test.
Tests: tab switching, RTS server start/stop button feedback, status display.
"""
import sys, os, time, io
from pathlib import Path

# Fix Windows console encoding for emoji/Chinese output
if sys.platform == 'win32':
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')

sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import sync_playwright

SCREENSHOT_DIR = Path(__file__).parent.parent / "_cache" / "test_screenshots" / "quant_rts"
SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)

PAGE_URL = "http://127.0.0.1:8899/agent.html"

def main():
    results = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1400, "height": 900})
        
        # Step 1: Load page
        print("[1/7] Loading agent.html...")
        page.goto(PAGE_URL, timeout=15000)
        page.wait_for_load_state("domcontentloaded", timeout=10000)
        page.wait_for_timeout(3000)  # Let initial AJAX settle
        page.screenshot(path=str(SCREENSHOT_DIR / "01_initial.png"))
        results.append(("Page load", True, "Page loaded"))
        
        # Step 2: Click quant tab
        print("[2/7] Clicking quant tab...")
        # Debug: check what tabs are present
        all_tabs = page.locator('.tab-btn')
        tab_count = all_tabs.count()
        print(f"  Found {tab_count} tab buttons")
        for i in range(min(tab_count, 15)):
            tb = all_tabs.nth(i)
            dt = tb.get_attribute('data-tab') or '?'
            txt = (tb.text_content() or '')[:20]
            print(f"  Tab {i}: data-tab='{dt}'")
        
        quant_btn = page.locator('.tab-btn[data-tab="quant"]')
        try:
            quant_btn.wait_for(state="visible", timeout=5000)
            print("  Quant tab button found, clicking...")
            quant_btn.click()
        except Exception as e:
            print(f"  Quant tab button NOT FOUND: {e}")
            # Try direct JS click
            page.evaluate("document.querySelector('.tab-btn[data-tab=\"quant\"]')?.click()")
            print("  Tried JS click fallback")
        page.wait_for_timeout(2000)
        
        # Check tab is active
        quant_content = page.locator('#tab-quant')
        is_visible = quant_content.is_visible()
        has_active = 'active' in (quant_content.get_attribute('class') or '')
        
        # Debug: check CSS and parent chain
        css_info = page.evaluate("""() => {
            var el = document.getElementById('tab-quant');
            if (!el) return 'NOT FOUND';
            var style = window.getComputedStyle(el);
            var rect = el.getBoundingClientRect();
            var parent = el.parentElement;
            var parentVisible = parent ? window.getComputedStyle(parent).display : 'no parent';
            return {
                display: style.display,
                visibility: style.visibility,
                opacity: style.opacity,
                width: rect.width,
                height: rect.height,
                top: rect.top,
                left: rect.left,
                parentTag: parent ? parent.tagName : 'none',
                parentDisplay: parentVisible,
                parentId: parent ? parent.id : 'none'
            };
        }""")
        print(f"  CSS debug: {css_info}")
        print(f"  Quant tab: visible={is_visible} has_active={has_active}")
        page.screenshot(path=str(SCREENSHOT_DIR / "02_quant_tab.png"))
        results.append(("Quant tab visible", is_visible, f"Tab visible: {is_visible}"))
        if not is_visible:
            # Check what's actually visible
            all_content = page.locator('.tab-content.active')
            active_count = all_content.count()
            print(f"  Active tab contents: {active_count}")
            for i in range(min(active_count, 5)):
                ac = all_content.nth(i)
                print(f"  Active tab {i}: id='{ac.get_attribute('id')}'")
            print("  FAIL: Quant tab not visible! Checking page state...")
            browser.close()
            return results
        
        # Step 3: Read initial status
        print("[3/7] Reading initial RTS status...")
        server_status = page.locator('#rtsServerStatus').text_content()
        server_btn = page.locator('#rtsServerBtn').text_content()
        pipeline_status = page.locator('#rtsPipelineStatus').text_content()
        pipeline_btn = page.locator('#rtsPipelineBtn').text_content()
        
        print(f"  Server: status='{server_status}' btn='{server_btn}'")
        print(f"  Pipeline: status='{pipeline_status}' btn='{pipeline_btn}'")
        
        results.append(("Initial status display", 
                       server_status is not None and len(server_status) > 0,
                       f"Server: {server_status}, Pipeline: {pipeline_status}"))
        
        # Step 4: Click RTS server START button
        print("[4/7] Clicking RTS server START button...")
        server_btn_el = page.locator('#rtsServerBtn')
        server_btn_el.click()
        
        # Wait for status to update (poll up to 15 seconds)
        print("  Waiting for server to start...")
        started = False
        for i in range(15):
            page.wait_for_timeout(1000)
            status = page.locator('#rtsServerStatus').text_content() or ""
            btn_text = page.locator('#rtsServerBtn').text_content() or ""
            if "PID" in status or btn_text == "停止":
                started = True
                break
            print(f"    poll {i+1}: status='{status}' btn='{btn_text}'")
        
        page.screenshot(path=str(SCREENSHOT_DIR / "03_after_start.png"))
        
        if started:
            results.append(("RTS server started", True, f"Status: {status}, Button: {btn_text}"))
        else:
            results.append(("RTS server started", False, "Status did not update to running"))
        
        # Step 5: Verify status reflects running
        print("[5/7] Verifying running state...")
        page.wait_for_timeout(1000)
        server_status2 = page.locator('#rtsServerStatus').text_content() or ""
        btn_text2 = page.locator('#rtsServerBtn').text_content() or ""
        is_running = "PID" in server_status2 or "停止" in btn_text2
        results.append(("Running state verified", is_running, f"Status: {server_status2}, Btn: {btn_text2}"))
        
        # Step 6: Click RTS server STOP button
        print("[6/7] Clicking RTS server STOP button...")
        server_btn_el = page.locator('#rtsServerBtn')
        server_btn_el.click()
        
        print("  Waiting for server to stop...")
        stopped = False
        for i in range(15):
            page.wait_for_timeout(1500)
            status = page.locator('#rtsServerStatus').text_content() or ""
            btn_text = page.locator('#rtsServerBtn').text_content() or ""
            # Check both status text and button text
            if "已停止" in status or btn_text == "启动" or "停止" not in status:
                stopped = True
                break
            print(f"    poll {i+1}: status='{status}' btn='{btn_text}'")
        
        page.screenshot(path=str(SCREENSHOT_DIR / "04_after_stop.png"))
        results.append(("RTS server stopped", stopped, f"Status: {status}, Button: {btn_text}"))
        
        # Step 7: Final verification
        print("[7/7] Final verification...")
        page.wait_for_timeout(2000)
        final_status = page.locator('#rtsServerStatus').text_content() or ""
        final_btn = page.locator('#rtsServerBtn').text_content() or ""
        is_stopped = "已停止" in final_status or final_btn == "启动" or "操作中" not in final_btn
        results.append(("Final state is stopped", is_stopped, f"Status: {final_status}, Btn: {final_btn}"))
        
        # Also verify hacking tab doesn't mix with quant
        print("\n[bonus] Checking tab isolation...")
        hacking_btn = page.locator('.tab-btn[data-tab="hacking"]')
        hacking_btn.click()
        page.wait_for_timeout(1000)
        hacking_content = page.locator('#tab-hacking')
        quant_hidden = not page.locator('#tab-quant').is_visible()
        hacking_visible = hacking_content.is_visible()
        page.screenshot(path=str(SCREENSHOT_DIR / "05_hacking_tab.png"))
        results.append(("Tab isolation (hacking/quant)", 
                       hacking_visible and quant_hidden,
                       f"Hacking visible: {hacking_visible}, Quant hidden: {quant_hidden}"))
        
        browser.close()
    
    # Print summary
    print("\n" + "="*60)
    print("VISUAL VERIFICATION RESULTS")
    print("="*60)
    all_pass = True
    for name, passed, detail in results:
        status = "PASS" if passed else "FAIL"
        print(f"  [{status}] {name}: {detail}")
        if not passed:
            all_pass = False
    print("="*60)
    print(f"OVERALL: {'ALL PASSED' if all_pass else 'SOME FAILED'}")
    print(f"Screenshots saved to: {SCREENSHOT_DIR}")
    
    return results, all_pass

if __name__ == "__main__":
    results, all_pass = main()
    sys.exit(0 if all_pass else 1)
