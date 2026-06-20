"""
Playwright 浏览器自动化工具函数库

用途：为 Playwright 浏览器自动化脚本提供可复用的辅助函数。
      基于百度百科编辑器自动化的实战经验提炼。

依赖：playwright>=1.40.0（见 deps_tools/requirements.txt）

用法示例：
    from pw_utils import fill_react_input, click_hidden_element

使用场景：
    - 连接 CDP 调试端口
    - React 富编辑器表单填充
    - 浏览器原生 Dialog 输入
    - 弹出菜单元素操作
"""

import asyncio
from playwright.async_api import Page


async def connect_browser(cdp_url: str = "http://127.0.0.1:9222"):
    """连接到已打开的 Edge/Chrome 浏览器
    
    浏览器必须先用 --remote-debugging-port=9222 启动。
    返回 (playwright, browser, page) 三元组。
    """
    from playwright.async_api import async_playwright
    p = await async_playwright().__aenter__()
    browser = await p.chromium.connect_over_cdp(cdp_url)
    page = browser.contexts[0].pages[0]
    return p, browser, page


async def fill_react_editors(page: Page, selector: str, values: list[str]) -> list[str]:
    """填充 React 富编辑器字段（使用 Playwright fill，正确处理 React 事件）
    
    Args:
        page: Playwright Page 对象
        selector: 编辑器元素 CSS 选择器（如 '.basic-info-editor.eeditor__editor'）
        values: 要填充的值列表
    
    Returns:
        填充验证结果列表
    """
    editors = page.locator(selector)
    count = await editors.count()
    results = []
    for i, val in enumerate(values):
        if i < count:
            ed = editors.nth(i)
            await ed.click()
            await ed.fill(val)
            results.append(val)
    return results


async def fill_react_input(page: Page, selector: str, value: str) -> bool:
    """填充 React input 字段（兼容 React 状态更新）
    
    使用原生 value setter 绕过 React 的受控组件检测。
    Playwright 的 fill() 通常够用，此函数作为备用方案。
    """
    result = await page.evaluate(f'''
        (() => {{
            var inp = document.querySelector('{selector}');
            if (!inp) return 'not_found';
            var nativeInputValueSetter = Object.getOwnPropertyDescriptor(
                window.HTMLInputElement.prototype, 'value'
            ).set;
            nativeInputValueSetter.call(inp, '{value.replace("'", "\\'")}');
            inp.dispatchEvent(new Event('input', {{ bubbles: true, cancelable: true }}));
            return 'ok';
        }})()
    ''')
    return result == 'ok'


async def fill_form_fields(page: Page, fields: dict[str, str]) -> dict[str, str]:
    """批量填充表单字段
    
    Args:
        page: Playwright Page 对象
        fields: {name属性: 值} 字典，如 {"url": "https://...", "title": "文章名"}
    
    Returns:
        {name: 状态} 字典
    """
    results = {}
    for name, value in fields.items():
        result = await page.evaluate(f'''
            (() => {{
                var inp = document.querySelector('input[name="{name}"]');
                if (!inp) return 'not_found';
                var setter = Object.getOwnPropertyDescriptor(
                    window.HTMLInputElement.prototype, 'value'
                ).set;
                setter.call(inp, '{value.replace("'", "\\'")}');
                inp.dispatchEvent(new Event('input', {{ bubbles: true }}));
                return 'ok';
            }})()
        ''')
        results[name] = result
    return results


async def click_by_text(page: Page, text: str, selector: str = 'button, a, span') -> bool:
    """通过文本内容点击元素（用 evaluate 绕过 Playwright 可见性检查）
    
    Args:
        page: Playwright Page 对象
        text: 要匹配的文本内容
        selector: 元素选择器范围
    
    Returns:
        是否成功点击
    """
    result = await page.evaluate(f'''
        (() => {{
            var items = document.querySelectorAll('{selector}');
            for (var i = 0; i < items.length; i++) {{
                if (items[i].textContent.trim() === '{text}') {{
                    items[i].click();
                    return 'clicked';
                }}
            }}
            return 'not_found';
        }})()
    ''')
    return result == 'clicked'


async def click_first_match(page: Page, css_selector: str) -> bool:
    """点击第一个匹配 CSS 选择器的元素"""
    result = await page.evaluate(f'''
        (() => {{
            var el = document.querySelector('{css_selector}');
            if (el) {{ el.click(); return 'clicked'; }}
            return 'not_found';
        }})()
    ''')
    return result == 'clicked'


async def select_text_in_element(page: Page, css_selector: str, partial: bool = True):
    """选中指定元素内的文本
    
    用于引用/注释等需要先选中文字的操作。
    
    Args:
        page: Playwright Page 对象
        css_selector: 目标元素选择器
        partial: True=选中第一个子元素，False=选中整个元素
    """
    await page.evaluate(f'''
        (() => {{
            var sel = window.getSelection();
            var ctx = document.querySelector('{css_selector}');
            var target = {'ctx.querySelector("p")' if partial else 'ctx'};
            if (target) {{
                var range = document.createRange();
                range.selectNodeContents(target);
                sel.removeAllRanges();
                sel.addRange(range);
            }}
        }})()
    ''')


async def get_page_text(page: Page, max_len: int = 3000) -> str:
    """获取页面可见文本"""
    return await page.evaluate(f'document.body.innerText.substring(0, {max_len})')


async def close_dialogs(page: Page):
    """关闭页面上所有可见的对话框"""
    await page.evaluate('''
        () => {
            var closeBtns = document.querySelectorAll(
                '.dialog-header__close, [class*=close]'
            );
            closeBtns.forEach(function(btn) {
                if (btn.offsetParent !== null) btn.click();
            });
        }
    ''')
