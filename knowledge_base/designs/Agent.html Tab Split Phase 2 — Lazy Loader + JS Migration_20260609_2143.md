# Agent.html Tab Split Phase 2 — Lazy Loader + JS Migration

> **归档时间**: 2026-06-09 21:40
> **重要性**: critical
> **标签**: 经验, 设计方案, 懒加载, tab拆分, JS迁移, 作用域, Phase 2
> **摘要**: agent.html Phase 2 实现了懒加载器 + 6个tab的JS迁移，解决了全局作用域执行、内联HTML替换和HTML/JS缓存的问题

---

## 问题

Phase 1 将 agent.html (~180KB) 拆分为 shell + 11 个 tab 文件 (`tabs/*.html`)，但只迁移了 HTML，JS 函数仍全部内联在 agent.html 中。缺少运行时加载机制，tab 文件中的 `<script>` 块从未被执行。

## 方案

### 懒加载器 (`agent.html` 内联脚本)

```javascript
var _tabScriptsLoaded = {};
var _tabHtmlsLoaded = {};

async function loadTabFile(tab) {
    if (_tabScriptsLoaded[tab]) return;
    try {
        var r = await fetch('/tabs/' + tab + '.html');
        var html = await r.text();
        var scriptMatch = html.match(/<script>([\s\S]*?)<\/script>/);
        if (scriptMatch) {
            // ⚠️ 关键：用 script 元素注入实现全局作用域
            // new Function() 只有局部作用域，函数声明不会暴露到 window
            var scriptEl = document.createElement('script');
            scriptEl.text = scriptMatch[1];
            document.body.appendChild(scriptEl);
            document.body.removeChild(scriptEl);
            html = html.replace(/<script>[\s\S]*?<\/script>/, '');
        }
        _tabHtmlsLoaded[tab] = html;
        _tabScriptsLoaded[tab] = true;
    } catch(e) {
        console.error('Tab file load failed [' + tab + ']:', e);
    }
}

// 页面加载后 100ms 自动拉取所有 tab 文件
setTimeout(function() {
    _ALL_TAB_FILES.forEach(function(t) { loadTabFile(t); });
}, 100);
```

### loadCurrentTab() 集成

`loadCurrentTab()` 在调用 tab 函数前先检查 `_tabHtmlsLoaded[tab]`，如有缓存则替换内联占位符。`_callOrRetry` 重试 5×300ms 等待懒加载完成。

### Tab 文件结构

每个 `tabs/{name}.html` 必须是：
1. `<script>` 块（包含 tab 的 JS 函数）
2. HTML 内容（script 块会被懒加载器移除）

## 已迁移的 Tab

| Tab | 文件名 | 函数 | 行数 |
|-----|--------|------|------|
| repair | tabs/repair.html | loadRepair, triggerAutoRepair, resetRepairCooldown | 2384b |
| process | tabs/process.html | loadProcess, restartSubprocess | 5409b |
| perf | tabs/perf.html | loadPerf, exportBaseline | 2554b |
| mode | tabs/mode.html | loadMode, switchMode, toggleArchMode, applyStormPolicy, emergencyStop, emergencyResume | 6390b |
| enforcement | tabs/enforcement.html | loadEnforcement, autoRecover, resetCredit | 4374b |
| auth | tabs/auth.html | loadAuth, authViaPage, addWhitelist, removeWhitelist, approveGate, loadTokens, createToken, revokeToken, updateAuthBadge | 4000b |

## 关键经验

1. **`new Function()` 只有局部作用域** — 声明在其中的 `function loadXxx()` 不会暴露到 `window`，必须用 `document.createElement('script')` + `appendChild` 才能全局可见。
2. **_agent_html_guard.py 阈值** — Phase 2 将 agent.html 函数从 ~106 降至 ~80，闸门阈值从 60 降至 20 以避免误恢复。
3. **Golden copy 同步** — 每次 agent.html 编辑后必须 `copy agent.html → _cache/gui_snapshot/agent.html.golden`，否则守卫会自动 checkout 恢复旧版本。
4. **单行 HTML** — Phase 1 的 tab 文件 HTML 被压缩为单行，重写为格式化 HTML 以便后续维护。

## 状态

- agent.html 大小: 180KB → 150KB
- 函数数: ~106 → 80
- 内联 HTML: 全部 11 个 tab-content 已替换为占位符
- Playwright: 11/11 tab 加载成功，0 控制台错误

## 下一步

- security/hacking/quant 三个复杂 tab 的 JS 迁移（各 15-25 个函数）
- 迁移完成后将闸门阈值进一步降低至 ~30
