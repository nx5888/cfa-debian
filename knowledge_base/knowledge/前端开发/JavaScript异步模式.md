# 前端JavaScript异步模式

> **来源**: MDN async/await, AbortController规范, Promises/A+
> **类别**: web_frontend
> **P-Pass**: P1✓ P2✓ P3✓ P4✓ P5✓ P6✓ P7✓
> **日期**: 2026-06-11

## 摘要

现代前端应用高度依赖异步JavaScript来处理数据获取、用户交互和后台处理。本文档记录了CFA的agent.html及其他生产前端中使用的稳健异步模式。

## 内容

### 1. async/await与错误边界

使用async/await配合结构化错误处理，而非原始Promise链。每个异步操作都应包裹在try/catch中或通过专用错误处理器路由：

```javascript
async function fetchData(url) {
  try {
    const response = await fetch(url);
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    return await response.json();
  } catch (err) {
    ErrorCapture.capture(err, { context: "fetchData", url });
    showToast("加载数据失败", "error");
    return null;
  }
}
```

### 2. 使用Promise.allSettled并行获取

当并行获取多个独立资源时，使用`Promise.allSettled`而非`Promise.all`，以避免单个失败级联影响整个请求组：

```javascript
const results = await Promise.allSettled([
  fetch("/api/status"),
  fetch("/api/metrics"),
  fetch("/api/events"),
]);
const [status, metrics, events] = results.map(r =>
  r.status === "fulfilled" ? r.value : fallback
);
```

此模式对CFA等仪表盘至关重要——某个指标端点失败不应阻止状态面板渲染。

### 3. 使用AbortController设置获取超时

所有网络请求必须设置超时。使用AbortController配合超时信号：

```javascript
function fetchWithTimeout(url, ms = 5000) {
  const controller = new AbortController();
  const timeoutId = setTimeout(() => controller.abort(), ms);
  return fetch(url, { signal: controller.signal }).finally(() => {
    clearTimeout(timeoutId);
  });
}
```

CFA的`agent.html`在状态轮询循环中实现了`fetchWithTimeout(url, 5000)`，确保后端服务无响应时仪表盘不会卡死。

### 4. 微任务与宏任务调度

| 类型 | 机制 | 示例 | 优先级 |
|------|-----------|----------|----------|
| 微任务 | Promise回调、queueMicrotask | .then()、await后续 | 更高（在下一帧绘制前执行） |
| 宏任务 | setTimeout、setInterval、I/O | 事件监听器、fetch响应 | 更低（在绘制后执行） |

Promise决议后使用`queueMicrotask`进行状态同步。使用`setTimeout(..., 0)`将非关键工作推迟到下一帧之后。

### 5. 错误边界（框架无关）

在原生JS中，将错误边界实现为包裹渲染函数的try/catch：

```javascript
function safeRender(renderFn, fallback) {
  try {
    return renderFn();
  } catch (err) {
    ErrorCapture.capture(err);
    return fallback;
  }
}
```

## 对CFA的适用性

CFA的`agent.html`使用了以下异步模式：

- **状态轮询循环**: 通过`setInterval`每2秒执行`fetchWithTimeout("/api/status", 5000)`并配合`AbortController`
- **并行仪表盘加载**: 使用`Promise.allSettled`同时加载状态、指标和安全状态
- **状态同步的微任务**: 收到WebSocket事件后，使用`queueMicrotask`在下一帧绘制前批量更新DOM
- **优雅降级**: 如果任何API端点返回错误（不仅仅是超时），面板会显示"重试"按钮，而不会影响相邻面板

## 参考

- MDN: 使用AbortController
- Jake Archibald, "Tasks, microtasks, queues and schedules"
- Promises/A+规范
