# 快速开始

## 环境要求

- Python 3.11+
- Windows 10/11
- 8GB+ RAM（向量库需要内存）

## 安装部署

### 1. 解压项目

```powershell
# 项目根目录
D:\workspace\_memory_
```

### 2. 安装依赖

```powershell
# 使用嵌入式Python
cd D:\workspace\_memory_
deps_tools\python\python.exe -m pip install -r requirements.txt
```

### 3. 启动盘古

```powershell
# 零管道启动（推荐）
python tools\_startup.py

# 访问GUI
http://localhost:8899
```

## 核心命令

| 命令 | 功能 |
|------|------|
| `python tools\_startup.py` | 启动盘古+GUI |
| `python tools\cnx_chroma.py --stats` | 查看向量库统计 |
| `python tools\_ripple.py "问题"` | 测试知识检索 |
| `python tools\gate_daemon.py --start` | 启动闸门守护 |

## 目录结构

```
_memory/
├── tools/              # 核心代码
│   ├── cfa_agent.py    # 盘古主进程
│   ├── _gui_server.py  # GUI服务
│   ├── _ripple.py      # 知识检索
│   └── ...
├── knowledge_base/     # 知识库
│   ├── cognitive_capsules/  # 11颗认知胶囊
│   ├── experiences/         # 经验归档
│   └── documents/           # 技术文档
├── vector_db/          # ChromaDB向量库
├── _cache/             # 缓存
└── cfa-docs/           # 交互式文档站（本目录）
```

## 开发流程

### 添加新知识

1. 创建Markdown文件 → `knowledge_base/experiences/`
2. 命名规范: `主题_日期.md`
3. 盘古自动向量化（懒同步10分钟触发）

### 添加认知胶囊

1. 编辑文件 → `knowledge_base/cognitive_capsules/认知胶囊_XX_标题.md`
2. 同步到文档站 → `Copy-Item 到 cfa-docs/docs/capsules/`
3. 更新配置 → `docs/.vitepress/config.js` 侧边栏

### 测试修改

```powershell
# 1. 测试知识检索
python tools\_ripple.py "你的关键词" --n 3

# 2. 测试盘古对话
# 通过GUI或ZeroMQ通信

# 3. 查看向量库状态
python tools\cnx_chroma.py --stats
```

## 文档站

### 本地开发

```powershell
cd cfa-docs
npm install
npm run dev
# 访问 http://localhost:5173
```

### 构建生产版

```powershell
npm run build
# 输出到 cfa-docs/docs/.vitepress/dist/
```

---

**更多信息**: [认知胶囊09：开发文档浓缩](/capsules/capsule-09)
