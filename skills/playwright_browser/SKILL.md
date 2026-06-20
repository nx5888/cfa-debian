# 🎭 Playwright 浏览器自动化技能

> **技能 ID**：`playwright_browser`
> **脚本位置**：`_memory/skills/playwright_browser/pw_utils.py`
> **依赖**：`playwright>=1.40.0`（`deps_tools/requirements.txt`）
> **触发方式**：通过 Python 脚本调用 Playwright API 连接到现有 Edge/Chrome 浏览器

---

## 概述

Playwright 是一个跨浏览器自动化框架，相比 CDP（Chrome DevTools Protocol）有以下优势：

| 对比维度 | CDP (WebSocket 直连) | Playwright (connect_over_cdp) |
|---------|---------------------|------------------------------|
| **React 兼容性** | ❌ `innerText` + `dispatchEvent` 导致 React 重置状态 | ✅ `fill()` 自动触发 React 事件链 |
| **API 复杂度** | 手动处理 JSON-RPC 消息、消息 ID 序列、响应匹配 | ✅ 简洁的异步 API 调用 |
| **元素定位** | 需要手写 DOM 选择器 | ✅ `locator` + `nth()` + `get_by_text()` 等 |
| **可见性检查** | 无内置检查，需要手动判断 | ✅ 自动等待元素可见/稳定 |
| **截图** | 需手动 base64 编解码 | ✅ `page.screenshot()` 一行搞定 |
| **页面跳转** | WebSocket 断连需重连 | ✅ 自动跟随页面导航 |

---

## 环境要求

### 安装 Playwright

```bash
# 安装 Playwright 库
pip install playwright>=1.40.0

# 安装浏览器驱动（只需要一次）
python -m playwright install chromium
```

Playwright 浏览器驱动会被安装到 `%USERPROFILE%\AppData\Local\ms-playwright\` 目录下。

### 连接方式

Playwright **不直接启动浏览器**，而是通过 CDP 协议连接到**用户已打开的 Edge/Chrome 浏览器**：

1. 用户先以远程调试模式启动浏览器：
   ```bash
   "C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe" --remote-debugging-port=9222
   ```
2. Playwright 通过 `connect_over_cdp("http://127.0.0.1:9222")` 连接

---

## 核心用法

### 1. 连接浏览器

```python
from playwright.async_api import async_playwright

async with async_playwright() as p:
    browser = await p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    page = browser.contexts[0].pages[0]
    # 现在可以操作 page
```

### 2. 元素定位与填充

```python
# 获取所有匹配元素
editors = page.locator('.basic-info-editor.eeditor__editor')
count = await editors.count()

# 遍历填充（React 兼容）
for i in range(count):
    ed = editors.nth(i)
    await ed.click()
    await ed.fill(value)     # Playwright fill 自动触发 React 事件
```

### 3. 执行 JS（绕过 Playwright 可见性检查）

当 Playwright 的可见性检查阻止操作时，用 `evaluate()` 直接执行 JS：

```python
# 点击弹出菜单中的隐藏项
await page.evaluate('''
    () => {
        var items = document.querySelectorAll('[class*=ref-menu-item]');
        for (var i = 0; i < items.length; i++) {
            if (items[i].textContent.trim() === '添加新参考资料') {
                items[i].click();
                break;
            }
        }
    }
''')
```

### 4. 填充 React 输入框（浏览器原生 Dialog 字段）

对于 React 管理的 input 字段，Playwright 的 `fill()` 通常工作良好。如果遇到 React 不响应的情况，使用原生 value setter：

```python
await page.evaluate('''
    (name, value) => {
        var inp = document.querySelector('input[name="' + name + '"]');
        if (!inp) return;
        var nativeInputValueSetter = Object.getOwnPropertyDescriptor(
            window.HTMLInputElement.prototype, 'value'
        ).set;
        nativeInputValueSetter.call(inp, value);
        inp.dispatchEvent(new Event('input', { bubbles: true }));
    }
''', name, value)
```

### 5. 截图

```python
# 可视区域截图
await page.screenshot(path="screenshot.png")

# 全页截图
await page.screenshot(path="full_page.png", full_page=True)
```

### 6. 获取页面文本

```python
text = await page.evaluate('document.body.innerText.substring(0, 3000)')
```

### 7. 选中页面文字

```python
await page.evaluate('''
    (() => {
        var sel = window.getSelection();
        var ctx = document.getElementById('___7');
        var p = ctx ? ctx.querySelector('p') : null;
        if (p) {
            var range = document.createRange();
            range.selectNodeContents(p);
            sel.removeAllRanges();
            sel.addRange(range);
        }
    })()
''')
```

---

## 典型工作流

### 百度百科编辑器填充

```python
# 1. 连接
browser = await p.chromium.connect_over_cdp("http://127.0.0.1:9222")
page = browser.contexts[0].pages[0]

# 2. 填充基本信息（6 个 basic-info-editor 字段）
editors = page.locator('.basic-info-editor.eeditor__editor')
for i, val in enumerate(["名称", "平台", "语言", "开发商", "授权", "版本"]):
    ed = editors.nth(i)
    await ed.click()
    await ed.fill(val)

# 3. 填充义项名
desc_input = page.locator('.lemma-desc')
await desc_input.fill('义项名内容')

# 4. 填充概述
summary = page.locator('#J-lemma-abstract-context-word')
await summary.fill('概述内容')

# 5. 填充正文（通过 innerHTML + 触发 input 事件）
body = page.locator('#___7')
body_html = '<h2>章节标题</h2><p>正文内容</p>'
await body.evaluate('el => { el.innerHTML = "' + body_html.replace('"', '\\"') + '"; el.dispatchEvent(new Event("input", {bubbles:true})); }')
```

### 参考资料添加

```python
# 1. 选中正文文字（必须选中才能添加引用）
await page.evaluate('(() => { ... select text ... })()')

# 2. 点击 ref 图标弹出菜单
await page.evaluate('document.querySelector(\'[class*="baike_icon_word-ref"]\').click()')

# 3. 点击"添加新参考资料"（用 evaluate 绕过可见性检查）
await page.evaluate('''
    () => {
        var items = document.querySelectorAll('[class*=ref-menu-item]');
        for (var i = 0; i < items.length; i++) {
            if (items[i].textContent.trim() === '添加新参考资料') items[i].click();
        }
    }
''')

# 4. 填写参考资料字段
ref_data = {"url": "...", "title": "...", "site": "...", "publishDate": "2025-01-15"}
for name, value in ref_data.items():
    await page.evaluate('''
        (n, v) => {
            var inp = document.querySelector('input[name="' + n + '"]');
            var setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set;
            setter.call(inp, v);
            inp.dispatchEvent(new Event('input', { bubbles: true }));
        }
    ''', name, value)

# 5. 点击确定
await page.evaluate('''
    () => {
        var btns = document.querySelectorAll('button');
        for (var b of btns) { if (b.textContent.trim() === '确定') b.click(); }
    }
''')
```

---

## 重要经验教训

### React 兼容性

- **Playwright `fill()`** 是正确的选择 ✅，能触发完整的 React 事件链
- **不要使用** `innerText` + `dispatchEvent(new Event('input'))` ❌——React 会重置未受控字段
- 对于 React 管理的输入框，`fill()` 比 CDP evaluate 更可靠

### 可见元素处理

- Playwright 默认会等待元素可见（`offsetParent !== null`）
- 如果元素在弹出菜单/下拉菜单中不可见，用 `page.evaluate()` 直接执行 JS 点击
- 选中文字 + 点击引用按钮的顺序很关键——必须先选中再触发

### 对话框生命周期

- 参考资料对话框是 React `rc-dialog` 组件
- 表单字段用 `name` 属性定位（如 `input[name="url"]`）
- 关闭对话框时注意可能有多个重叠的弹窗

### 浏览器连接

- Edge/Chrome 必须先用 `--remote-debugging-port=9222` 启动
- Playwright 只连接不启动浏览器，stop 不会关闭外部浏览器
- 页面导航后 Playwright 自动跟踪当前页面，无需重连

---

## 故障排查

| 问题 | 原因 | 解决 |
|------|------|------|
| `connect_over_cdp` 失败 | 浏览器未以调试模式启动 | 确认 `curl.exe http://127.0.0.1:9222/json/list` 有返回 |
| `fill()` 后输入框为空 | React 状态未正确触发 | 改用 `evaluate()` + native value setter |
| "element is not visible" | Playwright 可见性检查 | 用 `evaluate()` 执行 JS 点击 |
| 页面跳转后操作失败 | 旧 page 对象不再有效 | Playwright 自动跟踪，通常不需要处理 |
| 点击没有反应 | 元素被遮盖/未加载完成 | 增加 `await asyncio.sleep(1-2)` 或 `await page.wait_for_timeout(2000)` |
