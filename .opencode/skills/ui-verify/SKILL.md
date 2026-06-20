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

## 分步调试
```bash
python skills/ui-verify/_ui_verify.py screenshot <URL> --tab auth
python skills/ui-verify/_ui_verify.py ocr screenshot.png --expect "授权"
python skills/ui-verify/_ui_verify.py check  # 检查依赖
```
