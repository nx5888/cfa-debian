# 量化TAB加载失败修复：loadDualSignals缺少async关键字

> **归档时间**: 2026-06-08 21:30
> **重要性**: high
> **标签**: JS语法, async/await, 量化系统, GUI, 脚本块
> **摘要**: 股票量化系统TAB显示"TAB加载失败"的根因是loadDualSignals()函数缺少async关键字，导致整个第二script块语法错误

---

## 问题描述

股票量化系统TAB点击后显示"TAB加载失败"，无法加载RTS状态、扫描列表、信号日志等内容。

## 根因分析

### 链式故障

1. **直接原因**: `function loadDualSignals()` (line 2809) 使用 `await` 但未声明 `async`
2. **语法错误**: Chromium 抛出 `await is only valid in async functions` SyntaxError
3. **级联失效**: 整个第二 `<script>` 块 (lines 2461-2888) 因语法错误被浏览器跳过
4. **函数未定义**: `loadRTSStatus()`, `loadScanList()`, `exportBaseline()`, `_onQuantTabVisible()` 等所有 RTS 函数均未定义
5. **TAB加载失败**: `loadCurrentTab()` 调用了未定义的 `loadRTSStatus()` 导致 ReferenceError，被 catch 捕获后显示 "TAB加载失败"

### 副效应

`loadEnforcement()` 尝试更新 `doc('creditDisplay').innerHTML`，但 enforcement tab HTML 中缺少 `id="creditDisplay"` 的元素，导致 "Cannot set properties of null" 控制台错误。

## 修复方案

### Fix 1: 添加 async 关键字 (line 2809)

```
- function loadDualSignals() {
+ async function loadDualSignals() {
```

### Fix 2: 补全 creditDisplay 元素

在 enforcement tab 的 HTML 中添加 `id="creditDisplay"` 元素。

### Fix 3: 更新黄金副本

强制更新 golden copy 以匹配修复后的 `agent.html`，防止下次自恢复回滚到错误版本。

## 验证结果

Playwright headless Chromium 验证：
- TBA加载成功：rtsServerStatus=stopped, scanCount=0 stocks, signalLog=加载中...
- 控制台错误：0
- 无 "TAB加载失败" 错误提示

## 关键教训

1. **async/await 一致性检查**: 每次添加/修改 async 函数时，确认所有包含 await 的函数都声明了 async
2. **语法错误的级联效应**: 单个 `<script>` 块内的语法错误会导致整个块的函数均未定义，形成级联失效
3. **黄金副本刷新**: 任何 JS 修复后应同时更新 golden copy，防止自恢复系统回滚到错误版本
4. **DOM 元素一致性**: JavaScript 中 `doc('xxx')` 或 `document.getElementById('xxx')` 引用的元素 ID 必须在 HTML 中真实存在

## 相关文件

- `tools/dist/gui/agent.html` — 主修改文件
- `_cache/gui_snapshot/agent.html.golden` — 黄金副本已同步更新
