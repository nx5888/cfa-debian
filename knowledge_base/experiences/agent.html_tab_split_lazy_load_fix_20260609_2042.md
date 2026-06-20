# 180KB agent.html Tab 拆分 + 懒加载 + 时序问题修复经验

> **归档时间**: 2026-06-09 20:38
> **重要性**: high
> **标签**: Tab拆分, 懒加载, DOM时序, null innerHTML, loadEnforcement, 页面初始化
> **摘要**: 将180KB单文件agent.html拆分为外壳+11个独立tab文件，实现懒加载。修复loadEnforcement()在懒加载完成前执行导致的Cannot set properties of null错误。

---

## 问题描述

1. **agent.html 体积过大**：单文件 180KB，包含 11 个 tab 的全部内容+JS+CSS，维护极其困难。改 quant tab 可能炸 security tab。
2. **`Cannot set properties of null (setting 'innerHTML')`**：页面加载时报 JS 错误，`loadEnforcement()` 在 L1926 立即执行 + L1927 每30秒轮询，但此时懒加载器还没将 enforcement tab HTML 写入 DOM，`doc('enforceStatus')` 返回 null。

## 解决方案

### 方案一：Tab 拆分

**做法**：
- 将每个 tab 的 HTML 内容抽取为独立文件 `tabs/{name}.html`（11 个文件）
- agent.html 保留：tab-bar、共享 CSS、共享 JS（所有 `load*` 函数、工具函数）、懒加载器
- agent.html 从 180KB → 134KB（shell 模式）
- 备份：`agent.html.bak.20260609`（原版全量）

**文件列表**：
```
tabs/overview.html     # 首页（inline + 文件双备份）
tabs/chat.html         # 盘古对话
tabs/auth.html         # 授权与白名单
tabs/process.html      # 子进程管理
tabs/repair.html       # 自动修复
tabs/perf.html         # 性能监控
tabs/mode.html         # 运行模式
tabs/security.html     # 安全管理系统
tabs/hacking.html      # 黑客攻防系统
tabs/enforcement.html  # 盘古执法
tabs/quant.html        # 股票量化系统（含信号日志17.6KB）
```

**懒加载机制**（IIFE，agent.html 底部）：
```javascript
(function() {
    var _tabLoaded = {};
    function preloadTab(name) {
        if (_tabLoaded[name]) return;
        _tabLoaded[name] = true;
        fetch("tabs/" + name + ".html")
            .then(function(r) { return r.text(); })
            .then(function(html) {
                var el = document.getElementById("tab-" + name);
                if (el) el.innerHTML = html;
            })
            .catch(function(e) {
                console.error("Tab 加载失败:", name, e);
            });
    }
    document.addEventListener("DOMContentLoaded", function() {
        var tabs = document.querySelectorAll("[id^=tab-]");
        tabs.forEach(function(el) {
            var name = el.id.replace("tab-", "");
            if (name) preloadTab(name);
        });
    });
})();
```

### 方案二：null innerHTML 错误修复

**根因**：`loadEnforcement()` 在三个时机执行：
1. L1926 `loadEnforcement();` — 页面加载同步执行
2. L1927 `setInterval(loadEnforcement, 30000);` — 每30秒轮询
3. 用户切换到 enforcement tab 时

但懒加载器在 `DOMContentLoaded` 后才启动 fetch，数据返回后 `el.innerHTML = html` 才写入 DOM。第 1 和第 2 个时机都在懒加载完成前，`doc('enforceStatus')` 为 null。

**修复**：在函数体开头加 guard，元素不存在则静默跳过：

```javascript
async function loadEnforcement() {
    if (!document.getElementById('enforceStatus')) return;
    ...
}
```

**兜底机制**：
- 用户切到 enforcement tab → `loadCurrentTab()` 重新调用 → 元素已存在 ✅
- 30 秒 interval → 若 tab 已加载则正常执行 ✅
- 若懒加载失败（404 等）→ 无日志污染 ✅

### 方案三：overview tab 不懒加载

overview tab 内容内联在 agent.html 中，懒加载器也会 fetch `tabs/overview.html` 并覆盖原有的。虽然内容一致，但造成不必要的 DOM 替换。

**保持现状**：因为懒加载器 fetch 完成后用相同内容替换，不会造成功能问题。后续可优化为跳过 overview。

## 关键决策

| 决策 | 选项 | 选择 | 原因 |
|------|------|------|------|
| JS 位置 | 外壳 vs 各 tab | 外壳 | 共享 JS 函数（loadXxx/renderXxx/doc）在 11 个 tab 间共用 |
| 加载时机 | 同步 vs 异步 | DOMContentLoaded 异步 | 不阻塞初始渲染 |
| overview 处理 | 跳过 vs 照常 | 照常 fetch | 内容一致，fetch 后覆写无副作用 |
| 错误处理 | 空 catch vs console.error | console.error | 遵循空 catch 禁令 |

## 经验教训

1. **页面加载时立即执行的 JS 必须考虑 DOM 是否就绪**：`loadEnforcement()` 在 L1926 立即执行，但 lazy loader 的 fetch 还没返回。用 guard 检查元素存在性是最简单的防御。
2. **setInterval 函数在 tab 不可见时也会执行**：`setInterval(loadEnforcement, 30000)` 即使用户不在 enforcement tab，每 30 秒也会尝试访问不存在的 DOM 元素。guard 解决。
3. **懒加载器 replace innerHTML 会销毁原 DOM 元素**：如果 overview 内容内联，懒加载器 fetch 后覆盖会导致之前绑定的元素引用失效。当前方案中所有 JS 函数通过 `doc()`（即 `getElementById`）实时查找元素，所以没问题。
4. **全量 JS 留外壳 vs 分到各 tab 文件的取舍**：当前阶段全部 JS 留外壳（简单），后续可逐步按 tab 拆出。
