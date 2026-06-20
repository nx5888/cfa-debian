# Web性能指标

> **来源**: MadDevs前端性能2026, web.dev, Lighthouse文档
> **类别**: web_frontend
> **P-Pass**: P1✓ P2✓ P3✓ P4✓ P5✓ P6✓ P7✓
> **日期**: 2026-06-11

## 摘要

Web性能通过标准化指标进行量化。Core Web Vitals（核心网页指标：LCP、INP、CLS）是主要的排名信号。本文档涵盖了与CFA及类似仪表盘相关的测量技术、解读方法和优化目标。

## 内容

### 1. Core Web Vitals（核心网页指标）

| 指标 | 定义 | 良好目标 | 较差 |
|--------|------------|-------------|------|
| **LCP**（最大内容绘制） | 最大可见元素渲染完成的时间 | ≤ 2.5秒 | > 4.0秒 |
| **INP**（与下一次绘制的交互延迟） | 所有点击/按键/触摸交互的延迟 | ≤ 200毫秒 | > 500毫秒 |
| **CLS**（累积布局偏移） | 意外布局偏移的总和 | ≤ 0.1 | > 0.25 |

对于CFA等内部仪表盘，这些阈值仍然相关——加载速度慢直接影响操作员的响应时间。

### 2. Long Tasks API（长任务API）

检测阻塞主线程超过50毫秒的JavaScript：

```javascript
const observer = new PerformanceObserver((list) => {
  for (const entry of list.getEntries()) {
    console.warn("检测到长任务:", {
      duration: entry.duration,
      startTime: entry.startTime,
      culprit: entry.attribution?.[0]?.containerName,
    });
  }
});
observer.observe({ type: "longtask", buffered: true });
```

使用此API识别阻塞渲染的脚本、繁重的事件处理器和延迟绘制的计算。

### 3. performance.now()与用户计时

在不引入`Date.now()`开销的情况下进行精确测量：

```javascript
performance.mark("loadStart");
await loadData();
performance.mark("loadEnd");
performance.measure("loadData", "loadStart", "loadEnd");
const measure = performance.getEntriesByName("loadData")[0];
console.log(`数据加载耗时 ${measure.duration}毫秒`);
```

在生产环境中使用PerformanceObserver模式进行被动监控。

### 4. Lighthouse评分

Lighthouse按类别生成加权评分：

| 类别 | 权重 | 关键指标 |
|----------|--------|-------------|
| 性能 | 40% | LCP、TBT、CLS、Speed Index |
| 可访问性 | 25% | ARIA、对比度、键盘导航 |
| 最佳实践 | 15% | HTTPS、无错误、现代JS |
| SEO | 10% | Meta标签、可爬取性 |
| PWA | 10% | Service Worker、清单文件 |

目标：生产应用中桌面端性能 ≥ 90，移动端 ≥ 70。

### 5. 包大小分析

监控JS包大小分布：

- **解析/编译时间**: 包越大，处理时间越长
- **传输大小**: 影响慢速网络上的首字节时间和LCP
- **执行成本**: 未被tree-shaking的函数会增加TBT

使用`source-map-explorer`或`webpack-bundle-analyzer`可视化包构成。

### 6. 资源提示

| 提示 | 用途 |
|------|---------|
| `<link rel="preload">` | 早期需要的关键资源 |
| `<link rel="preconnect">` | 跨域资源的早期DNS+TLS握手 |
| `<link rel="dns-prefetch">` | 导航前的DNS解析 |
| `<link rel="prefetch">` | 未来导航的非关键资源 |

CFA预连接到ZeroMQ API源并预加载CSS包。

## 对CFA的适用性

CFA的`agent.html`针对以下性能目标：

- **LCP < 1.5秒**: 初始DOM轻量（无框架、无阻塞JS）
- **INP < 100毫秒**: 事件委托消除了逐个元素的事件处理器；繁重计算（如日志过滤）推迟到空闲回调执行
- **CLS < 0.05**: 图片具有明确尺寸；动态内容使用`min-height`占位符
- **包大小**: ~12KB gzipped，单个文件，无框架开销
- **预连接**: `<link rel="preconnect" href="/api">`用于所有API调用
- **长任务**: 日志过滤使用`requestIdleCallback`防抖；API轮询在fetch响应路径中运行，不阻塞绘制

## 参考

- web.dev: "Core Web Vitals"
- MadDevs, "Frontend Performance Optimization 2026"
- Google Chrome Developers, "Performance Monitoring with Lighthouse"
- MDN: "Performance API", "Long Tasks API"
