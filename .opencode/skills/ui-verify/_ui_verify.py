"""
_ui_verify.py — UI 自动化验证闭环 (独立封装 v1.0)

┌──────────────────────────────────────────────────────────┐
│  闭环: 视觉截图 → OCR 识文 → 操作组件 → 断言底层数据    │
│  入口: import / CLI / skill 三种                        │
│  自举: 依赖自动检测缺失提示                              │
│  跨平台: Windows (exe) / Linux (pip) / Docker           │
│  可迁移: 所有路径基于 __file__ 相对定位                  │
└──────────────────────────────────────────────────────────┘

用法:
    # CLI 单步
    python _ui_verify.py screenshot http://localhost:8899/agent.html --tab auth
    python _ui_verify.py ocr screenshot.png --expect "授权管理"

    # CLI 完整闭环
    python _ui_verify.py verify http://localhost:8899/agent.html --click "#tab-auth" --expect "授权管理"

    # Python import
    from _ui_verify import UIVerifier
    v = UIVerifier()
    v.start()
    v.navigate("http://localhost:8899/agent.html")
    v.click("#tab-auth")
    ok, msg = v.assert_ocr("授权管理")
    v.close()
"""

import os
import sys
import json
import time
import base64
import platform
import tempfile
import subprocess
import argparse
import traceback
import importlib.util
from pathlib import Path
from typing import List, Optional, Tuple, Dict, Union

# ─── 路径发现（基于 __file__ 自定位，可迁移） ──────────────────
SKILL_DIR = Path(__file__).resolve().parent
# 向上找到 _memory_ 目录：.opencode/skills/ui-verify 往上3层
_MARKER_DIRS = [".opencode", "AGENTS.md"]
def _find_project_root(start: Path) -> Path:
    for p in [start] + list(start.parents):
        if (p / "AGENTS.md").exists() or (p / ".opencode").exists():
            return p
    return start.parents[2]  # fallback

PROJECT_ROOT = _find_project_root(SKILL_DIR)
UMI_OCR_DIR = PROJECT_ROOT / "skills" / "Umi-OCR-dev"
OCR_SCREEN_PY = UMI_OCR_DIR / "ocr_screen.py"
OCR_EXE = UMI_OCR_DIR / "RapidOCR-json.exe"
OCR_MODELS_DIR = UMI_OCR_DIR / "models"

# ─── 动态加载 ocr_screen 模块（跨平台 Umi-OCR 引擎） ─────
_OCR_MODULE = None
def _load_ocr_screen():
    """动态加载 ocr_screen.py，不依赖系统路径"""
    global _OCR_MODULE
    if _OCR_MODULE is not None:
        return _OCR_MODULE
    ocr_path = str(OCR_SCREEN_PY)
    if not os.path.exists(ocr_path):
        _log(f"ocr_screen.py 不存在: {ocr_path}", "WARN")
        return None
    try:
        spec = importlib.util.spec_from_file_location("ocr_screen", ocr_path)
        if spec is None or spec.loader is None:
            return None
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _OCR_MODULE = mod
        _log(f"ocr_screen.py 加载成功")
        return mod
    except Exception as e:
        _log(f"ocr_screen.py 加载失败: {e}", "WARN")
        return None
DEPS_TOOLS = PROJECT_ROOT / "deps_tools"
PYTHON_BIN = DEPS_TOOLS / "python" / "python.exe"
DEPS_CHECK = PROJECT_ROOT / "tools" / "_deps_check.py"

# ─── 日志 ───────────────────────────────────────────────────
_VERBOSE = True

def _log(msg: str, tag: str = "INFO") -> None:
    if _VERBOSE:
        print(f"[ui-verify][{tag}] {msg}", file=sys.stderr)


# ═══════════════════════════════════════════════════════════
#  核心类
# ═══════════════════════════════════════════════════════════

class UIVerifier:
    """
    UI 自动化验证闭环

    属性:
        headless: 是否无头模式 (默认 True)
        timeout: 元素等待超时秒数 (默认 10)
        browser_type: chromium / firefox / webkit (默认 chromium)
    """

    def __init__(self, headless: bool = True, timeout: int = 10,
                 browser_type: str = "chromium"):
        self.headless = headless
        self.timeout = timeout
        self.browser_type = browser_type
        self._playwright = None
        self._browser = None
        self._page = None
        self._screenshot_dir = None
        self._result_log: List[dict] = []

    # ── 浏览器生命周期 ──

    def start(self) -> bool:
        """启动 Playwright 浏览器。返回 True 表示成功。"""
        try:
            from playwright.sync_api import sync_playwright
            self._playwright = sync_playwright().start()
            browser_launcher = getattr(self._playwright, self.browser_type)
            launch_kwargs = {"headless": self.headless}
            # Windows 下加一些防检测参数
            if platform.system() == "Windows":
                launch_kwargs["args"] = [
                    "--disable-blink-features=AutomationControlled",
                    "--no-sandbox",
                ]
            self._browser = browser_launcher.launch(**launch_kwargs)
            self._page = self._browser.new_page()
            self._page.set_viewport_size({"width": 1280, "height": 800})
            _log(f"Browser started: {self.browser_type} headless={self.headless}")
            return True
        except ImportError:
            _log("playwright 未安装", "ERROR")
            self._bootstrap_hint("playwright")
            return False
        except Exception as e:
            _log(f"启动浏览器失败: {e}", "ERROR")
            return False

    def close(self) -> None:
        """关闭浏览器并清理。"""
        try:
            if self._page:
                self._page.close()
            if self._browser:
                self._browser.close()
            if self._playwright:
                self._playwright.stop()
        except Exception as e:
            _log(f"关闭浏览器异常: {e}", "WARN")
        self._page = None
        self._browser = None
        self._playwright = None
        _log("Browser closed")

    # ── 页面操作 ──

    def navigate(self, url: str, wait_until: str = "domcontentloaded") -> bool:
        """
        导航到 URL。
        
        参数:
            url: 目标 URL
            wait_until: 等待策略
                - "domcontentloaded": DOM 解析完成（默认，适合有轮询的页面）
                - "load": 所有资源加载完成
                - "networkidle": 网络空闲（对轮询页面无效）
        """
        if not self._page:
            _log("浏览器未启动", "ERROR")
            return False
        try:
            self._page.goto(url, wait_until=wait_until, timeout=self.timeout * 1000)
            _log(f"Navigated: {url}")
            return True
        except Exception as e:
            _log(f"导航失败: {url} — {e}", "ERROR")
            return False

    def click(self, selector: str, timeout: Optional[int] = None) -> bool:
        """点击页面元素。支持 CSS / XPath / text= 选择器。"""
        if not self._page:
            return False
        t = (timeout or self.timeout) * 1000
        try:
            self._page.wait_for_selector(selector, timeout=t)
            self._page.click(selector)
            _log(f"Clicked: {selector}")
            return True
        except Exception as e:
            _log(f"点击失败: {selector} — {e}", "ERROR")
            return False

    def fill(self, selector: str, text: str) -> bool:
        """填充输入框。"""
        if not self._page:
            return False
        try:
            self._page.wait_for_selector(selector, timeout=self.timeout * 1000)
            self._page.fill(selector, text)
            _log(f"Filled: {selector} = '{text}'")
            return True
        except Exception as e:
            _log(f"填充失败: {selector} — {e}", "ERROR")
            return False

    def wait_for(self, selector: str, timeout: Optional[int] = None) -> bool:
        """等待元素出现。"""
        if not self._page:
            return False
        t = (timeout or self.timeout) * 1000
        try:
            self._page.wait_for_selector(selector, timeout=t)
            return True
        except Exception:
            return False

    def eval_js(self, script: str) -> Optional[str]:
        """执行 JavaScript 并返回结果字符串。"""
        if not self._page:
            return None
        try:
            result = self._page.evaluate(script)
            return str(result) if result is not None else None
        except Exception as e:
            _log(f"JS eval 失败: {e}", "WARN")
            return None

    # ── 截图 ──

    def screenshot(self, path: Optional[Union[str, Path]] = None,
                   full_page: bool = True) -> Optional[str]:
        """
        截图并保存。返回图片路径。
        
        参数:
            path: 保存路径，None 则自动生成临时文件
            full_page: 是否截取完整页面
        """
        if not self._page:
            _log("浏览器未启动", "ERROR")
            return None
        if path is None:
            if self._screenshot_dir is None:
                self._screenshot_dir = Path(tempfile.mkdtemp(prefix="ui_verify_"))
            ts = time.strftime("%Y%m%d_%H%M%S")
            path = str(self._screenshot_dir / f"screenshot_{ts}.png")
        try:
            self._page.screenshot(path=path, full_page=full_page)
            _log(f"Screenshot saved: {path}")
            return path
        except Exception as e:
            _log(f"截图失败: {e}", "ERROR")
            return None

    # ── OCR ──

    def ocr(self, image_path: str) -> str:
        """
        对图片进行 OCR 文字识别。
        
        优先使用 Umi-OCR-dev (ocr_screen.py) 引擎，识别率最高。
        Windows 调用 RapidOCR-json.exe，Linux 调用 rapidocr_onnxruntime。
        Fallback: 直接调用 RapidOCR-json.exe 子进程 → pytesseract。
        
        返回识别到的文字。空字符串表示无识别结果或出错。
        """
        if not os.path.exists(image_path):
            _log(f"图片不存在: {image_path}", "ERROR")
            return ""

        # 第一优先：通过 ocr_screen.py 调用 Umi-OCR 引擎
        ocr_mod = _load_ocr_screen()
        if ocr_mod is not None:
            try:
                text = ocr_mod.ocr_image(image_path)
                if text and not text.startswith("[Error"):
                    return text
                _log(f"ocr_screen.ocr_image 返回异常: {text[:100]}", "WARN")
            except Exception as e:
                _log(f"ocr_screen.ocr_image 执行异常: {e}", "WARN")

        # 第二优先：直接调用 RapidOCR-json.exe (Windows)
        if platform.system() == "Windows" and OCR_EXE.exists():
            return self._ocr_direct_exe(image_path)

        # 第三优先：rapidocr_onnxruntime (Linux)
        if platform.system() != "Windows":
            return self._ocr_linux_direct(image_path)

        # 最终 fallback
        return self._ocr_fallback_python(image_path)

    def _ocr_direct_exe(self, image_path: str) -> str:
        """直接调用 RapidOCR-json.exe (Umi-OCR 引擎)"""
        import re
        # 处理中文路径
        image_path = os.path.abspath(image_path).replace("\\", "/")
        has_chinese = bool(re.search(r'[\u4e00-\u9fff]', image_path))
        safe_path = image_path
        tmp_created = False
        if has_chinese:
            ext = os.path.splitext(image_path)[1]
            safe_path = os.path.join(tempfile.gettempdir(),
                                     f"ocr_exe_{os.getpid()}{ext}").replace("\\", "/")
            try:
                import shutil
                shutil.copy2(image_path, safe_path)
                tmp_created = True
            except Exception as e:
                _log(f"复制图片到临时路径失败: {e}", "WARN")
                safe_path = image_path

        model_args = [
            "--models=models",
            "--det=ch_PP-OCRv3_det_infer.onnx",
            "--cls=ch_ppocr_mobile_v2.0_cls_infer.onnx",
            "--rec=rec_ch_PP-OCRv4_infer.onnx",
            "--keys=dict_chinese.txt",
        ]
        model_str = " ".join(model_args)
        cmd_str = f'"{OCR_EXE}" {model_str} --image_path="{safe_path}"'

        startupinfo = subprocess.STARTUPINFO()
        startupinfo.dwFlags = subprocess.STARTF_USESHOWWINDOW
        startupinfo.wShowWindow = subprocess.SW_HIDE

        try:
            result = subprocess.run(
                cmd_str,
                cwd=str(UMI_OCR_DIR),
                capture_output=True,
                timeout=30,
                startupinfo=startupinfo,
                shell=True,
            )
        except subprocess.TimeoutExpired:
            _log("OCR 超时", "ERROR")
            return ""
        except Exception as e:
            _log(f"OCR 执行失败: {e}", "ERROR")
            return self._ocr_fallback_python(image_path)
        finally:
            if tmp_created and os.path.exists(safe_path):
                try:
                    os.remove(safe_path)
                except Exception:
                    pass

        stdout = result.stdout.decode("utf-8", errors="replace")
        # 解析 JSON 行输出
        texts = []
        for line in stdout.split("\n"):
            line = line.strip()
            if not line:
                continue
            try:
                data = json.loads(line)
                if data.get("code") == 100:
                    for item in data.get("data", []):
                        t = item.get("text", "").strip()
                        if t:
                            texts.append(t)
            except json.JSONDecodeError:
                continue
        if texts:
            return "\n".join(texts)
        return stdout  # 非 JSON 格式时原样返回

    def _ocr_linux_direct(self, image_path: str) -> str:
        """Linux 下直接调用 rapidocr_onnxruntime"""
        try:
            from rapidocr_onnxruntime import RapidOCR
            engine = RapidOCR()
            result, elapse = engine(image_path)
            if not result:
                return ""
            texts = []
            for line in result:
                box, text, score = line
                if text and text.strip():
                    texts.append(text.strip())
            return "\n".join(texts)
        except ImportError:
            _log("rapidocr_onnxruntime 未安装", "ERROR")
            return self._ocr_fallback_python(image_path)
        except Exception as e:
            _log(f"Linux OCR 失败: {e}", "ERROR")
            return ""

    def _ocr_fallback_python(self, image_path: str) -> str:
        """
        最简 fallback：如果能用 Pillow + pytesseract 则尝试。
        """
        try:
            from PIL import Image
            import pytesseract
            text = pytesseract.image_to_string(Image.open(image_path), lang='chi_sim+eng')
            return text.strip()
        except ImportError:
            _log("OCR fallback 不可用（无 pytesseract）", "WARN")
            return ""
        except Exception as e:
            _log(f"OCR fallback 失败: {e}", "WARN")
            return ""

    # ── 断言 ──

    def assert_ocr(self, expected: str, image_path: Optional[str] = None,
                   timeout: int = 15) -> Tuple[bool, str]:
        """
        断言 OCR 截图包含预期文字。
        
        参数:
            expected: 预期文字片段（支持中英文）
            image_path: 图片路径，None 则实时截图
            timeout: 等待超时（秒），会重试直到超时
        
        返回:
            (通过, 详细信息)
        """
        start = time.time()
        last_text = ""
        while time.time() - start < timeout:
            # 截图
            if image_path is None:
                img = self.screenshot(full_page=True)
                if img is None:
                    time.sleep(1)
                    continue
            else:
                img = image_path

            # OCR
            text = self.ocr(img)
            last_text = text

            # 检查
            if expected in text:
                detail = f"[PASS] 预期文字 [{expected}] 已出现在 OCR 结果中"
                _log(detail)
                self._result_log.append({
                    "type": "assert_ocr",
                    "expected": expected,
                    "found": True,
                    "detail": detail,
                })
                return True, detail

            # 如果指定了图片路径，不重试
            if image_path is not None:
                break

            _log(f"[RETRY] 未找到 [{expected}]，1秒后重试...", "WARN")
            time.sleep(1)

        detail = f"[FAIL] 未找到预期文字 [{expected}]。最后 OCR 结果({len(last_text)}字符): {last_text[:200]}"
        _log(detail, "FAIL")
        self._result_log.append({
            "type": "assert_ocr",
            "expected": expected,
            "found": False,
            "ocr_text": last_text[:500],
            "detail": detail,
        })
        return False, detail

    def assert_js(self, js_expr: str, expected: str) -> Tuple[bool, str]:
        """
        断言 JS 表达式返回值包含预期字符串。
        用于验证底层数据状态。
        """
        val = self.eval_js(js_expr)
        if val is None:
            return False, f"JS eval 返回 None: {js_expr}"
        if expected in val:
            detail = f"[PASS] JS 返回值包含 [{expected}]: {val[:100]}"
            self._result_log.append({
                "type": "assert_js",
                "js": js_expr,
                "expected": expected,
                "found": True,
                "detail": detail,
            })
            return True, detail
        else:
            detail = f"[FAIL] JS 返回值不包含 [{expected}]。实际: {val[:200]}"
            self._result_log.append({
                "type": "assert_js",
                "js": js_expr,
                "expected": expected,
                "found": False,
                "actual": val[:500],
                "detail": detail,
            })
            return False, detail

    # ── 完整闭环 ──

    def verify_chain(self, url: str, actions: List[dict],
                     expected_text: str,
                     expected_js: Optional[str] = None,
                     timeout: int = 15) -> Tuple[bool, str, Optional[str]]:
        """
        完整闭环验证：导航 → 操作 → 截图 → OCR → 断言
        
        参数:
            url: 目标 URL
            actions: 操作列表，每项 {type: "click"|"fill"|"wait", selector: "...", text: "..."}
            expected_text: OCR 预期文字
            expected_js: 可选 JS 表达式验证底层数据
            timeout: OCR 断言超时
        
        返回:
            (通过, 详细信息, 截图路径)
        """
        self._result_log = []
        screenshot_path = None

        # 1. 导航
        if not self.navigate(url):
            return False, f"导航失败: {url}", None

        # 2. 执行操作
        for i, action in enumerate(actions):
            act_type = action.get("type", "click")
            selector = action.get("selector", "")
            text = action.get("text", "")
            wait_sec = action.get("wait", 0.5)

            if act_type == "click":
                if not self.click(selector):
                    return False, f"操作{i} 点击失败: {selector}", None
            elif act_type == "fill":
                if not self.fill(selector, text):
                    return False, f"操作{i} 填充失败: {selector}", None
            elif act_type == "wait":
                self.wait_for(selector, timeout=action.get("timeout", self.timeout))

            if wait_sec > 0:
                time.sleep(wait_sec)

        # 3. 截图
        screenshot_path = self.screenshot()
        if screenshot_path is None:
            return False, "截图失败", None

        # 4. OCR 断言
        ocr_ok, ocr_msg = self.assert_ocr(expected_text, timeout=timeout)
        if not ocr_ok:
            return False, ocr_msg, screenshot_path

        # 5. JS 断言（可选）
        if expected_js:
            js_ok, js_msg = self.assert_js(expected_js, "")
            if not js_ok:
                return False, f"OCR通过但JS验证失败: {js_msg}", screenshot_path

        return True, "[PASS] 闭环验证全部通过", screenshot_path

    def get_report(self) -> dict:
        """获取验证报告。"""
        return {
            "passed": all(r.get("found", False) for r in self._result_log),
            "checks": self._result_log,
            "total": len(self._result_log),
            "passed_count": sum(1 for r in self._result_log if r.get("found", False)),
        }

    # ── 依赖自举 ──

    @staticmethod
    def check_deps() -> dict:
        """检查依赖状态，返回 {'ok': bool, 'missing': [str], 'ocr_engine': str}"""
        missing = []
        ocr_engine = "none"
        playwright_ok = False
        # playwright
        try:
            import playwright.sync_api
            playwright_ok = True
        except ImportError:
            missing.append("playwright (pip install playwright)")
        # Umi-OCR (Windows exe)
        if platform.system() == "Windows":
            if OCR_EXE.exists() and OCR_MODELS_DIR.exists():
                ocr_engine = "Umi-OCR (RapidOCR-json.exe)"
            else:
                if not OCR_EXE.exists():
                    missing.append(f"OCR 引擎不存在: {OCR_EXE}")
                if not OCR_MODELS_DIR.exists():
                    missing.append(f"OCR 模型目录不存在: {OCR_MODELS_DIR}")
        # Umi-OCR (Linux)
        else:
            try:
                from rapidocr_onnxruntime import RapidOCR
                ocr_engine = "rapidocr_onnxruntime"
            except ImportError:
                missing.append("rapidocr_onnxruntime (pip install rapidocr-onnxruntime) 或部署 Umi-OCR-dev")
        # crc_screen.py
        if not OCR_SCREEN_PY.exists():
            missing.append(f"ocr_screen.py 不存在: {OCR_SCREEN_PY}")
        return {
            "ok": len(missing) == 0,
            "missing": missing,
            "ocr_engine": ocr_engine,
            "python": sys.executable,
            "platform": platform.system(),
            "playwright_ok": playwright_ok,
            "skill_dir": str(SKILL_DIR),
            "project_root": str(PROJECT_ROOT),
        }

    @staticmethod
    def _bootstrap_hint(name: str) -> None:
        """给出依赖安装提示。"""
        hints = {
            "playwright": (
                "\n--- 依赖安装提示 ---\n"
                f"  {PYTHON_BIN} -m pip install playwright\n"
                f"  {PYTHON_BIN} -m playwright install chromium\n"
            ),
        }
        print(hints.get(name, f"请安装依赖: {name}"), file=sys.stderr)

    def __enter__(self):
        self.start()
        return self

    def __exit__(self, *args):
        self.close()


# ═══════════════════════════════════════════════════════════
#  CLI 入口
# ═══════════════════════════════════════════════════════════

def main():
    # 处理控制台编码（Windows GBK 兼容 Unicode 输出）
    for stream in (sys.stdout, sys.stderr):
        try:
            enc = stream.encoding
            if enc and enc.upper() in ('GBK', 'GB2312', 'CP936'):
                stream.reconfigure(encoding='utf-8', errors='replace')
        except Exception:
            pass

    parser = argparse.ArgumentParser(
        description="UI Verify — 自动化验证闭环工具",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  # 检查依赖
  python _ui_verify.py check

  # 截图
  python _ui_verify.py screenshot http://localhost:8899/agent.html

  # 截图 + OCR
  python _ui_verify.py screenshot http://localhost:8899/agent.html --tab auth --expect "授权"

  # 完整闭环
  python _ui_verify.py verify http://localhost:8899/agent.html --click "#tab-auth" --expect "授权管理"

  # 仅 OCR 已有图片
  python _ui_verify.py ocr screenshot.png
"""
    )
    sub = parser.add_subparsers(dest="cmd")

    # check
    sub.add_parser("check", help="检查依赖状态")

    # screenshot
    p_ss = sub.add_parser("screenshot", help="截图（可选 + OCR）")
    p_ss.add_argument("url", help="目标 URL")
    p_ss.add_argument("--tab", help="点击的 tab 选择器 (CSS)")
    p_ss.add_argument("--expect", help="预期文字（如有则执行 OCR 断言）")
    p_ss.add_argument("--output", "-o", help="截图保存路径")
    p_ss.add_argument("--headless", action="store_true", default=True,
                      help="无头模式（默认启用）")
    p_ss.add_argument("--visible", dest="headless", action="store_false",
                      help="显示浏览器窗口")

    # ocr
    p_ocr = sub.add_parser("ocr", help="OCR 识别图片文字")
    p_ocr.add_argument("image", help="图片路径")
    p_ocr.add_argument("--expect", help="预期文字（如有则执行断言）")

    # verify (完整闭环)
    p_vfy = sub.add_parser("verify", help="完整闭环验证")
    p_vfy.add_argument("url", help="目标 URL")
    p_vfy.add_argument("--click", action="append", dest="clicks",
                       help="点击选择器（可多次）")
    p_vfy.add_argument("--fill", nargs=2, action="append", dest="fills",
                       metavar=("SELECTOR", "TEXT"),
                       help="填充输入框（选择器+文本，可多次）")
    p_vfy.add_argument("--expect", required=True, help="OCR 预期文字")
    p_vfy.add_argument("--expect-js", help="JS 表达式验证底层数据")
    p_vfy.add_argument("--output", "-o", help="截图保存路径")
    p_vfy.add_argument("--visible", dest="headless", action="store_false",
                       default=True, help="显示浏览器窗口")

    args = parser.parse_args()

    if args.cmd is None:
        parser.print_help()
        sys.exit(1)

    # ── check ──
    if args.cmd == "check":
        deps = UIVerifier.check_deps()
        print(json.dumps(deps, ensure_ascii=False, indent=2))
        sys.exit(0 if deps["ok"] else 1)

    # ── screenshot ──
    if args.cmd == "screenshot":
        with UIVerifier(headless=args.headless) as v:
            if not v.navigate(args.url):
                sys.exit(1)
            if args.tab:
                time.sleep(1)
                v.click(args.tab)
                time.sleep(1.5)
            img = v.screenshot(path=args.output)
            if img is None:
                sys.exit(1)
            print(f"截图: {img}")
            if args.expect:
                ok, msg = v.assert_ocr(args.expect, image_path=img)
                print(msg)
                sys.exit(0 if ok else 1)
        sys.exit(0)

    # ── ocr ──
    if args.cmd == "ocr":
        v = UIVerifier()  # 不用浏览器，仅 OCR
        text = v.ocr(args.image)
        if text:
            print(text)
        else:
            print("[OCR 未识别到文字]")
        if args.expect:
            if args.expect in text:
                print(f"✓ 找到预期文字「{args.expect}」")
                sys.exit(0)
            else:
                print(f"✗ 未找到预期文字「{args.expect}」")
                sys.exit(1)
        sys.exit(0)

    # ── verify ──
    if args.cmd == "verify":
        actions = []
        if args.clicks:
            for sel in args.clicks:
                actions.append({"type": "click", "selector": sel, "wait": 1.5})
        if args.fills:
            for sel, txt in args.fills:
                actions.append({"type": "fill", "selector": sel, "text": txt, "wait": 0.5})

        with UIVerifier(headless=args.headless) as v:
            ok, msg, img = v.verify_chain(
                url=args.url,
                actions=actions,
                expected_text=args.expect,
                expected_js=args.expect_js,
            )
            print(msg)
            if img:
                print(f"截图: {img}")
            report = v.get_report()
            print(json.dumps(report, ensure_ascii=False, indent=2))
            sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
