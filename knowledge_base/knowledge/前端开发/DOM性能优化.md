# DOM(文档对象模型)性能优化

> **来源**: Carlos Rojas DOM性能 2025, Lighthouse DOM大小指南
> **类别**: web_frontend
> **P-Pass**: P1✓ P2✓ P3✓ P4✓ P5✓ P6✓ P7✓
> **日期**: 2026-06-11

## 摘要

DOM操作通常是前端渲染中的瓶颈。优化JavaScript与DOM的交互方式直接影响页面响应速度、帧率和Core Web Vitals(核心网页指标)。本文档涵盖了减少布局抖动、批量写入和避免内存泄漏的关键模式。

## 内容

### 1. DocumentFragment批量操作

不要逐个追加元素（每次追加触发一次重排），而是将所有DOM变更批量放入DocumentFragment：

```javascript
const fragment = document.createDocumentFragment();
for (const item of items) {
  const el = document.createElement("div");
  el.textContent = item;
  fragment.appendChild(el);
}
container.appendChild(fragment); // 单次重排
```

这将批量布局计算从O(n)减少到O(1)。

### 2. 避免重排/布局抖动

重排（布局重新计算）在读取或写入几何属性时发生。在读取和写入之间交替操作时会产生抖动：

```javascript
// 差——强制多次重排
for (const el of elements) {
  el.style.width = el.offsetWidth + 10 + "px"; // 先读后写
}

// 好——先批量读取，再批量写入
const widths = elements.map(el => el.offsetWidth);
elements.forEach((el, i) => {
  el.style.width = widths[i] + 10 + "px";
});
```

使用`requestAnimationFrame`将样式写入合并到下一帧。

### 3. 读写分离

维护一个读写队列。FastDOM等库实现了这一模式。关键洞察：读取操作强制浏览器同步计算最新布局。

- **读取阶段**: 收集所有测量值（scrollTop、offsetWidth、getBoundingClientRect）
- **写入阶段**: 应用所有变更（样式更改、类切换、DOM插入）

### 4. 事件委托

在父元素上挂载单个监听器，而不是在每个子元素上挂载N个监听器：

```javascript
document.querySelector("#list").addEventListener("click", (e) => {
  const item = e.target.closest(".list-item");
  if (!item) return;
  handleItemClick(item.dataset.id);
});
```

优点：更低的内存占用，支持动态添加的子元素，清理更简单。

### 5. 内存泄漏预防

单页应用中常见的内存泄漏来源：

- **分离的DOM树**: 在移除元素之前先移除事件监听器
- **闭包引用**: 回调持有大型DOM子树的引用
- **定时器泄漏**: 组件卸载时执行clearInterval/clearTimeout
- **观察者泄漏**: 断开ResizeObserver/MutationObserver

高级场景可使用`WeakRef`和`FinalizationRegistry`，但更推荐使用显式的清理钩子（例如React `useEffect`返回的`cleanup()`函数）。

### 6. innerHTML vs 虚拟DOM

| 方式 | 使用场景 | 权衡 |
|----------|----------|-----------|
| `innerHTML` | 静态内容、初始渲染 | 简单但丢失绑定；未转义时有XSS风险 |
| `textContent` | 纯文本 | 最快；自动转义 |
| VDOM (React/Vue) | 动态、有状态的UI | Diff开销；适合复杂树结构 |
| Lit/模板字面量 | 小到中型组件 | 无VDOM开销；直接操作DOM |

对于高频更新（如实时仪表盘），优先选择有针对性的DOM补丁，而非完整的VDOM重新协调。

## 对CFA的适用性

CFA的`agent.html`仪表盘使用原生JavaScript进行有针对性的DOM更新。需遵循的关键模式：

- 从API响应重建标签面板时使用`DocumentFragment`
- 在`_renderMetricCard()`中采用先读后写模式——先批量读取所有DOM再写入
- 在标签容器（`#tab-container`）上使用事件委托而非每个标签各自挂载监听器
- 面板隐藏时清理`setInterval`轮询：按组件存储定时器ID，在`display: none`时清除
- 对于实时日志流，使用`textContent`赋值（安全、快速）而非`innerHTML`
- 避免在渲染循环内访问`offsetHeight`/`scrollTop`——在调整大小时缓存这些值

## 参考

- Carlos Rojas, "DOM Performance: The Hidden Cost of the DOM", 2025
- Google Web Dev, "Lighthouse DOM Size Audit"
- MDN: "DocumentFragment", "Reflow and Repaint"
- Wilson Page, "FastDOM"（读写批量库）
