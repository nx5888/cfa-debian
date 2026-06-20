# 现代CSS布局技术

> **来源**: CSS工作组, MDN, web.dev
> **类别**: web_frontend
> **P-Pass**: P1✓ P2✓ P3✓ P4✓ P5✓ P6✓ P7✓
> **日期**: 2026-06-11

## 摘要

现代CSS提供了强大的布局原语——Flexbox、Grid、容器查询和自定义属性——它们共同实现了响应式、可维护的UI，几乎不需要JavaScript。本文档描述了应用于CFA卡片式仪表盘的布局技术。

## 内容

### 1. Flexbox vs Grid

| 特性 | Flexbox | CSS Grid |
|---------|---------|----------|
| 维度 | 一维（行或列） | 二维（行+列） |
| 最适合 | 导航栏、工具栏、居中 | 页面布局、卡片网格、仪表盘 |
| 内容驱动 | 是——项目根据内容调整大小 | 模板驱动——项目填充定义的单元格 |
| 换行 | `flex-wrap: wrap` | `auto-fill` / `auto-fit` 配合 `minmax` |

**经验法则**: Flexbox用于组件，Grid用于页面布局。

### 2. CSS Grid仪表盘布局

CFA的仪表盘使用响应式网格展示指标卡片：

```css
.dashboard-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
  gap: 1rem;
  padding: 1rem;
}
```

这确保了卡片在宽屏上从4列自然流动到移动端的1列，无需媒体查询。

### 3. 容器查询

容器查询允许组件响应父容器的宽度而非视口：

```css
.metric-card {
  container-type: inline-size;
}

@container (min-width: 300px) {
  .metric-card { flex-direction: row; }
  .metric-value { font-size: 2rem; }
}

@container (max-width: 299px) {
  .metric-card { flex-direction: column; }
  .metric-value { font-size: 1.25rem; }
}
```

这使得组件在不同上下文（侧边栏、主面板、模态框）中真正可复用。

### 4. CSS自定义属性（变量）

集中管理主题并减少优先级冲突：

```css
:root {
  --color-bg: #1a1b2e;
  --color-surface: #232540;
  --color-primary: #6c63ff;
  --color-success: #00c853;
  --color-warning: #ffd600;
  --color-danger: #ff1744;
  --radius-sm: 4px;
  --radius-md: 8px;
  --radius-lg: 16px;
  --spacing-xs: 4px;
  --spacing-sm: 8px;
  --spacing-md: 16px;
  --spacing-lg: 24px;
}
```

CFA使用此模式实现暗色主题，并通过JS驱动主题切换（`document.documentElement.style.setProperty(...)`）。

### 5. 无需媒体查询的响应式设计

使用clamp()、min()、max()实现流式排版和间距：

```css
h1 { font-size: clamp(1.5rem, 3vw, 2.5rem); }
.card { padding: clamp(0.5rem, 2vw, 1.5rem); }
```

结合grid的`auto-fill`/`minmax`可在无需断点的情况下处理大多数布局响应性。

## 对CFA的适用性

CFA的仪表盘（`agent.html`）应用了以下模式：

- **仪表盘网格**: `.grid-panels`使用`grid-template-columns: repeat(auto-fill, minmax(300px, 1fr))`展示指标卡片
- **自定义属性**: `--cfa-bg`、`--cfa-surface`、`--cfa-accent`在`:root`上定义；通过`data-theme`属性切换主题
- **容器查询**: `.panel-box`使用`container-type: inline-size`根据可用宽度自适应卡片内容布局（水平vs垂直）
- **Flexbox用于UI框架**: 工具栏、标签栏和状态栏使用Flexbox进行对齐
- **无Bootstrap**: CFA的CSS完全自定义，将包大小保持在15KB以下

## 参考

- CSS Grid规范（W3C）
- MDN: "CSS容器查询"
- web.dev: "响应式布局模式"
- Una Kravets, "clamp()与流式排版"
