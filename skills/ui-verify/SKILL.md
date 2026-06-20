---
name: ui-verify
description: "UI自动化验证闭环 - Playwright截图+Umi-OCR+断言。改HTML/JS后交付前必须使用。"
metadata:
  builtin_skill_version: "1.0"
  cfa:
    emoji: "V"
    requires: {}
---

# UI Verify - 自动化验证闭环

## 快速使用
```bash
# 完整闭环: 导航->点击->截图->OCR->断言
_python_/_python.exe skills/ui-verify/_ui_verify.py verify <URL> \
  --click "<selector>" --expect "<中文>"

# 示例
_python_/_python.exe skills/ui-verify/_ui_verify.py verify http://127.0.0.1:8899/agent.html \
  --click "button[data-tab='auth']" --expect "授权"
```

## Python import
```python
from _ui_verify import UIVerifier
with UIVerifier(headless=True) as v:
    ok, msg, img = v.verify_chain(
        url="http://127.0.0.1:8899/agent.html",
        actions=[{"type":"click","selector":"button[data-tab='auth']","wait":1.5}],
        expected_text="授权")
    print(msg, img)
```

## 强制规则
- **改 dist/gui/ 下 HTML/JS 后** -> `verify` 命令截图+OCR
- **报告 done 前** -> 必须跑一次 verify + 写WriteIntent
- tab 选择器用 `button[data-tab='<name>']`，不是 `#tab-<name>`
- lazy load 需要等 1-2 秒
- OCR 对纯数字/图标识别不准，需配合 JS 断言

## P1-P7 渲染等待策略 (AI DOM监听优化)
解决“DOM有数据但画面没渲染”的问题。

|层级|方法|原理|
|---|---|---|
|P1 三重验证|`verify_chain()`|数据层(JS) + 渲染层(rAF) + 视觉层(OCR)|
|P2 等待重绘|`wait_for_render(n)`|requestAnimationFrame 套层xN|
|P3 布局稳定|`wait_for_stable_layout(sel)`|ResizeObserver 检测容器尺寸稳定|
|P4 视口可见|`wait_for_visible(sel)`|IntersectionObserver 检测真正可见|
|P5 Loading检测|`wait_for_loading_done()`|检查 .loading/.spinner/aria-busy|
|P6 网络空闲|`wait_for_network_idle()`|等待网络请求停止|
|P7 像素差分|`wait_for_visual_stability()`|连续截图Hash对比，画面不变即稳定|

默认策略: verify_chain 自动启用 P2+P5，P7可选(较慢但最可靠)。

## 分步调试
```bash
python skills/ui-verify/_ui_verify.py screenshot <URL> --tab auth
python skills/ui-verify/_ui_verify.py ocr screenshot.png --expect "授权"
python skills/ui-verify/_ui_verify.py check  # 检查依赖
```
