#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
_test_pangu_visual.py — 盘古控制台视觉回归测试
==============================================
Playwright 真实浏览器 → 11个TAB逐一验证 → 截图 → OCR文字识别 → 回归对比
修复后自动跑：编码 → 验证 → 确认 自动化闭环。不是单元测试，是端到端浏览器验证。

用法：
  python _test_pangu_visual.py              # 全量测试
  python _test_pangu_visual.py --tab quant  # 单TAB测试
  python _test_pangu_visual.py --baseline   # 创建基线截图
  python _test_pangu_visual.py --compare    # 与基线对比

依赖：
  - Playwright (pip install playwright / _deps_check.py --fix)
  - Umi-OCR (可选，用于中文OCR验证)
"""
import sys, os, time, json, asyncio, re
from pathlib import Path
from datetime import datetime

BASE = Path(__file__).resolve().parent.parent
SCREENSHOT_DIR = BASE / "_cache" / "test_screenshots" / "pangu"
BASELINE_DIR = SCREENSHOT_DIR / "baseline"
SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)
BASELINE_DIR.mkdir(parents=True, exist_ok=True)

sys.path.insert(0, str(Path(__file__).parent))

# ── TAB定义：名称, data-tab, 验证关键词 ──
PANGU_TABS = [
    ("系统概览", "overview", ["已连接", "运行中", "CPU", "内存"]),
    ("盘古对话", "chat",       ["认证", "盘古"]),
    ("授权与白名单", "auth",    ["白名单", "认证"]),
    ("子进程管理", "process",   ["PID", "子进程", "重启"]),
    ("自动修复", "repair",      ["修复", "监控"]),
    ("性能监控", "perf",        ["性能", "均值"]),
    ("黑客攻防", "hacking",     ["蜜罐", "防御"]),
    ("股票量化", "quant",       ["信号", "股票", "RTS"]),
    ("盘古执法", "enforcement",  ["G-E1", "G-E2", "正常", "异常"]),
    ("运行模式", "mode",        ["切换", "模式"]),
    ("安全管理", "security",    ["配置", "安全"]),
]


def ocr_screenshot(image_path: str) -> str:
    """Umi-OCR 中文文字识别（可选，OCR引擎不可用时回退）"""
    try:
        sys.path.insert(0, r'D:\workspace\Umi-OCR-main\Umi-OCR_Rapid_v2.1.5\UmiOCR-data\plugins\win7_x64_RapidOCR-json')
        from rapidocr import Rapid_pipe
        
        exe_path = r'D:\workspace\Umi-OCR-main\Umi-OCR_Rapid_v2.1.5\UmiOCR-data\plugins\win7_x64_RapidOCR-json\RapidOCR-json.exe'
        cfg = {
            "models": "models",
            "det": "ch_PP-OCRv3_det_infer.onnx",
            "cls": "ch_ppocr_mobile_v2.0_cls_infer.onnx",
            "rec": "rec_ch_PP-OCRv4_infer.onnx",
            "keys": "dict_chinese.txt",
            "ensureAscii": 0, "numThread": 2, "doAngle": 1, "mostAngle": 1, "maxSideLen": 1024,
        }
        
        pipe = Rapid_pipe(exe_path, cfg)
        res = pipe.run(image_path)
        pipe.exit()
        
        if res.get("code") == 100:
            texts = [item.get("text", "").strip() for item in res.get("data", []) if item.get("text", "").strip()]
            return "\n".join(texts)
        return ""
    except Exception as e:
        return f"[OCR不可用: {e}]"


async def test_single_tab(page, name: str, tab_id: str, keywords: list, timestamp: str) -> dict:
    """测试单个TAB"""
    result = {"tab": name, "passed": True, "checks": [], "screenshot": None}
    
    try:
        # 1. 点击TAB按钮
        btn = page.locator(f'[data-tab="{tab_id}"]')
        count = await btn.count()
        if count == 0:
            result["passed"] = False
            result["checks"].append({"step": f"{name}: 按钮存在", "ok": False, "detail": "未找到"})
            return result
        
        await btn.first.click()
        await page.wait_for_timeout(1000)
        
        result["checks"].append({"step": f"{name}: 按钮点击", "ok": True})
        
        # 2. 检查TAB内容是否显示
        tab_content = page.locator(f'#tab-{tab_id}')
        if await tab_content.count() > 0:
            result["checks"].append({"step": f"{name}: 内容区存在", "ok": True})
        else:
            result["passed"] = False
            result["checks"].append({"step": f"{name}: 内容区存在", "ok": False, "detail": "未找到"})
            return result
        
        # 3. 提取文本内容
        page_text = await page.evaluate(f"""
            () => {{
                var tab = document.getElementById('tab-{tab_id}');
                return tab ? tab.innerText : '';
            }}
        """)
        
        # 4. 验证关键词
        found_keywords = []
        missing_keywords = []
        for kw in keywords:
            if kw.lower() in page_text.lower():
                found_keywords.append(kw)
            else:
                missing_keywords.append(kw)
        
        if missing_keywords:
            result["passed"] = False
            result["checks"].append({
                "step": f"{name}: 关键词验证",
                "ok": False,
                "found": found_keywords,
                "missing": missing_keywords
            })
        else:
            result["checks"].append({
                "step": f"{name}: 关键词验证",
                "ok": True,
                "found": len(found_keywords)
            })
        
        # 5. 截图
        screenshot_path = str(SCREENSHOT_DIR / f"{timestamp}_{tab_id}.png")
        await page.screenshot(path=screenshot_path, full_page=False)
        result["screenshot"] = screenshot_path
        result["checks"].append({"step": f"{name}: 截图", "ok": True})
        
        # 6. OCR识别（可选）
        ocr_text = ocr_screenshot(screenshot_path)
        if ocr_text and not ocr_text.startswith("[OCR"):
            result["ocr_text"] = ocr_text[:500]
            # OCR验证：检查关键中文词是否被识别
            ocr_matches = [kw for kw in keywords if kw in ocr_text]
            result["ocr_matches"] = ocr_matches
        
    except Exception as e:
        result["passed"] = False
        result["checks"].append({"step": f"{name}: 异常", "ok": False, "detail": str(e)[:200]})
    
    return result


async def run_pangu_visual_test(tabs: list = None) -> dict:
    """运行盘古控制台完整视觉回归测试"""
    from playwright.async_api import async_playwright
    
    results = {"passed": True, "tabs": {}, "errors": [], "timestamp": datetime.now().isoformat()}
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    
    if tabs is None:
        tabs = [t[1] for t in PANGU_TABS]  # 全部TAB
    
    async with async_playwright() as p:
        # 连接浏览器
        try:
            browser = await p.chromium.connect_over_cdp("http://127.0.0.1:9222", timeout=5000)
            results["browser_mode"] = "cdp_connected"
        except Exception:
            try:
                browser = await p.chromium.launch(
                    headless=True,
                    args=["--no-sandbox", "--disable-gpu", "--disable-dev-shm-usage"]
                )
                results["browser_mode"] = "headless_launched"
            except Exception as e:
                results["passed"] = False
                results["errors"].append(f"浏览器不可用: {e}")
                return results
        
        page = await browser.new_page()
        
        try:
            # 1. 打开盘古控制台
            await page.goto("http://127.0.0.1:8899/agent.html", timeout=15000, wait_until="networkidle")
            await page.wait_for_timeout(2000)
            
            # 验证页面加载
            body_text = await page.evaluate("document.body.innerText")
            if "盘古" not in body_text and "CFA" not in body_text:
                results["errors"].append("页面未正确加载")
                results["passed"] = False
            
            # 2. 逐个测试TAB
            for name, tab_id, keywords in PANGU_TABS:
                if tab_id not in tabs:
                    continue
                
                print(f"  [{name}] 测试中...")
                tab_result = await test_single_tab(page, name, tab_id, keywords, timestamp)
                results["tabs"][tab_id] = tab_result
                
                if not tab_result["passed"]:
                    results["passed"] = False
                    print(f"    [FAIL] {len([c for c in tab_result['checks'] if not c['ok']])} checks failed")
                else:
                    print(f"    [OK]")
            
            # 3. 完整页面截图
            full_path = str(SCREENSHOT_DIR / f"{timestamp}_full.png")
            await page.screenshot(path=full_path, full_page=True)
            results["full_screenshot"] = full_path
            
        except Exception as e:
            results["passed"] = False
            results["errors"].append(str(e)[:300])
        finally:
            await browser.close()
    
    # 4. 保存结果
    result_path = str(SCREENSHOT_DIR / f"{timestamp}_result.json")
    with open(result_path, "w", encoding="utf-8") as f:
        json.dump(results, ensure_ascii=False, indent=2, default=str, fp=f)
    results["result_file"] = result_path
    
    return results


def create_baseline() -> dict:
    """创建基线截图（首次运行或重置基线时使用）"""
    result = asyncio.run(run_pangu_visual_test())
    
    if not result["passed"]:
        print("❌ 基线创建失败：测试未通过，请先修复问题")
        return result
    
    # 复制当前截图到基线目录
    import shutil
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    baseline_meta = {"created": timestamp, "tabs": {}}
    
    for tab_id, tab_result in result.get("tabs", {}).items():
        screenshot = tab_result.get("screenshot")
        if screenshot and os.path.exists(screenshot):
            basename = f"{tab_id}.png"
            dest = str(BASELINE_DIR / basename)
            shutil.copy2(screenshot, dest)
            baseline_meta["tabs"][tab_id] = {
                "file": basename,
                "keywords_matched": len([c for c in tab_result.get("checks", []) if c.get("ok")]),
            }
    
    meta_path = str(BASELINE_DIR / "baseline_meta.json")
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(baseline_meta, ensure_ascii=False, indent=2, fp=f)
    
    print(f"✅ 基线创建完成: {len(baseline_meta['tabs'])} 个TAB")
    return baseline_meta


def write_audit(result: dict):
    """写入WriteIntent审计"""
    try:
        from _write_intent import write_intent
        passed = result.get("passed", False)
        tab_count = len(result.get("tabs", {}))
        write_intent("pangu_visual_test", "pangu", {
            "passed": passed,
            "tabs_tested": tab_count,
            "errors": result.get("errors", [])[:3],
            "timestamp": result.get("timestamp", "")
        })
    except Exception:
        pass


def run(tabs: list = None):
    """入口：运行测试并输出结果"""
    result = asyncio.run(run_pangu_visual_test(tabs))
    
    # 输出摘要
    print("\n" + "=" * 60)
    status_text = "PASS" if result["passed"] else "FAIL"
    print(f"Pangu Visual Test: {status_text}")
    print("=" * 60)
    
    for tab_id, tab_result in result.get("tabs", {}).items():
        name = tab_result["tab"]
        status = "[OK]" if tab_result["passed"] else "[FAIL]"
        checks = tab_result.get("checks", [])
        failed = [c for c in checks if not c.get("ok")]
        print(f"  {status} {name}: {len(checks)} checks, {len(failed)} failed")
        for f in failed:
            print(f"    - {f.get('step', '?')}: {f.get('detail', '')}")
    
    write_audit(result)
    return result


if __name__ == "__main__":
    import argparse
    p = argparse.ArgumentParser(description="盘古控制台视觉回归测试")
    p.add_argument("--tab", type=str, help="只测试指定TAB")
    p.add_argument("--baseline", action="store_true", help="创建基线截图")
    p.add_argument("--compare", action="store_true", help="与基线对比")
    args = p.parse_args()
    
    if args.baseline:
        create_baseline()
    elif args.tab:
        tabs = [args.tab]
        run(tabs)
    elif args.compare:
        # TODO: 像素级对比
        print("对比功能开发中，先跑全量测试...")
        run()
    else:
        run()
