# 单页应用(SPA)架构模式

> **来源**: 行业最佳实践（React, Vue, Svelte）, Google Web Dev
> **类别**: web_frontend
> **P-Pass**: P1✓ P2✓ P3✓ P4✓ P5✓ P6✓ P7✓
> **日期**: 2026-06-11

## 摘要

单页应用(SPA)依赖客户端路由、代码的懒加载和高效的状态管理。本文档描述了与CFA基于标签页的仪表盘GUI相关的架构模式。

## 内容

### 1. 客户端路由

SPA路由拦截URL变化，无需完整页面刷新即可加载内容。实现方式：

- **基于哈希的路由**（`#/tab/security`）：更简单，无需服务器配置；CFA采用此方式
- **History API路由**（`pushState`/`popState`）：URL更简洁，需要服务器回退支持

对于深层链接仅为内部使用的仪表盘，基于哈希的路由已足够。路由器将哈希片段映射到组件渲染器：

```javascript
window.addEventListener("hashchange", () => {
  const route = location.hash.slice(1) || "/dashboard";
  renderRoute(route);
});
```

### 2. 懒加载与代码分割

按需加载代码以减少初始包大小。在原生JS中，动态`import()`提供了原生代码分割能力：

```javascript
async function renderRoute(route) {
  const module = await import(`./panels/${route}.js`);
  module.init(document.getElementById("content"));
}
```

优点：更快的初始加载、更低的内存占用、延迟的JS解析。

### 3. 状态管理模式

| 模式 | 范围 | 使用时机 |
|---------|-------|-------------|
| 模块级变量 | 单个页面/标签 | 简单的仪表盘面板 |
| 单例存储 | 应用级 | 跨标签共享数据（用户会话、设置） |
| 事件总线（发布/订阅） | 跨组件 | 解耦通信、实时更新 |
| 基于Proxy的响应式 | 深度观察 | 具有嵌套更新的复杂状态 |

CFA使用混合方案：每个标签页使用模块级变量，跨切关注点（主题、认证）使用单例`AppState`，实时数据则使用ZeroMQ事件总线。

### 4. 基于标签页的仪表盘架构

SPA中的标签页映射为独立的组件生命周期：

```
标签容器
├── 标签1（仪表盘）— 挂载/卸载，独立状态
├── 标签2（安全）  — 挂载/卸载，独立状态
├── 标签3（日志）  — 挂载/卸载，独立状态
└── 标签4（设置）  — 挂载/卸载，独立状态
```

切换标签时：
1. **卸载**当前标签：清除定时器、断开观察者、保存部分状态
2. **挂载**新标签：初始化获取循环、渲染静态内容、挂载监听器
3. **缓存**（可选）：如果用户可能切回，将之前渲染的标签保持为`display: none`

## 对CFA的适用性

CFA的`agent.html`实现了基于标签页的SPA：

- **哈希路由**: `#dashboard`、`#security`、`#hacking`、`#logs`、`#settings`
- **懒加载面板**: 每个标签的渲染逻辑是模块化的（同一JS文件中的专用函数，未来可支持动态导入）
- **每标签状态**: 每个标签拥有闭包作用域内的变量（定时器ID、缓存数据和DOM引用），与其他标签隔离
- **标签生命周期**: `onTabShow(tabId)`设置轮询；`onTabHide(tabId)`清除定时器和观察者
- **跨标签通信**: 通过全局事件总线（`window.__cfaEventBus`）实现实时告警

## 参考

- MDN: "SPA架构" / "客户端路由"
- Google Web Dev: "使用动态导入的懒加载"
- Martin Fowler, "状态管理模式"
