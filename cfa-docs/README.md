# CFA数字盘古交互式文档站

> 认知架构（Cognitive Fabric Architecture）官方文档

## 快速开始

```bash
# 安装依赖
npm install

# 启动开发服务器
npm run dev

# 访问 http://localhost:5173
```

## 功能特性

- ✅ **可搜索** - Ctrl+K 全局搜索
- ✅ **可导航** - 侧边栏+顶部导航
- ✅ **响应式** - 手机/平板/PC自适应
- ✅ **代码高亮** - 语法高亮+行号
- ✅ **暗色模式** - 自动跟随系统

## 内容结构

```
docs/
├── index.md                    # 首页
├── capsules/                   # 认知胶囊（11个）
│   ├── index.md
│   ├── capsule-01.md
│   ├── capsule-02.md
│   └── ...
├── architecture/               # 架构文档
│   ├── overview.md
│   ├── modes.md
│   └── knowledge.md
└── develop/                    # 开发指南
    ├── getting-started.md
    ├── modules.md
    └── api.md
```

## 部署

### 本地访问

```bash
npm run dev
```

### 构建静态站点

```bash
npm run build
# 输出到 docs/.vitepress/dist/
```

### 部署到服务器

将 `docs/.vitepress/dist/` 目录部署到任何静态文件服务器（Nginx/Apache/GitHub Pages）

---

**维护者**: BossR  
**版本**: v1.0  
**更新时间**: 2026-06-02
