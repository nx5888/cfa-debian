# CFA GUI v2.0 重构实施计划

> **模式**: 新开发（不考虑旧代码，按设计方案从零构建）
> **复用**: 仅复用完好后端API（_gui_server.py）和系统托盘（_gui_tray.py）
> **架构**: TAB横排布局 + 懒加载 + WebSocket实时推送

---

## Phase 1: 基础设施+Dashboard（3天）

### Day 1: 前端框架搭建
**目标**: 创建TAB横排布局基础框架

**文件**:
- `_memory_/dist/gui/index.html` - 主页面（TAB横排导航）
- `_memory_/dist/gui/css/main.css` - 全局样式
- `_memory_/dist/gui/js/app.js` - TAB切换+懒加载逻辑

**任务**:
1. 创建HTML骨架（头部导航+TAB横排+主内容区）
2. 实现TAB横排样式（横向滚动+激活状态）
3. 实现懒加载机制（点击TAB时动态加载内容）
4. 响应式设计（移动端适配）

**验收**:
- ✅ 浏览器访问 http://localhost:8899 显示11个TAB
- ✅ TAB可横排滚动切换
- ✅ 懒加载正常工作

### Day 2: Dashboard开发
**目标**: 系统健康总览面板

**文件**:
- `_memory_/dist/gui/tabs/dashboard.html` - Dashboard内容
- `_memory_/dist/gui/js/dashboard.js` - Dashboard逻辑

**任务**:
1. 系统健康度卡片（总评分+状态指示器）
2. 资源使用统计（记忆文件数/向量库条目/缓存大小）
3. FCG循环状态（运行中/已停止/错误）
4. 授权状态显示（PRO/TRIAL/EXPIRED）
5. WebSocket实时推送（健康度变化自动更新）

**API端点**:
```
GET /api/health          # 总体健康度
GET /api/status/memory   # 记忆文件状态
GET /api/status/vector   # 向量库状态
GET /api/status/fcg      # FCG循环状态
GET /api/status/license  # 授权状态
```

**验收**:
- ✅ Dashboard显示所有健康指标
- ✅ WebSocket推送实时更新
- ✅ 状态指示器颜色正确（绿/黄/红）

### Day 3: 后端API完善
**目标**: 补充Dashboard所需API

**文件**:
- `_memory_/tools/_gui_server.py` - 修改（添加端点）

**任务**:
1. 实现 `/api/health` 端点（聚合所有状态）
2. 实现 `/api/status/*` 系列端点
3. 实现 WebSocket 推送机制
4. 添加CORS配置（允许localhost访问）

**验收**:
- ✅ 所有API端点返回正确JSON
- ✅ WebSocket连接成功
- ✅ 前端可接收实时推送

---

## Phase 2: 核心配置TAB（5天）

### Day 4: TAB 2 记忆管理
**文件**: `tabs/memory.html` + `js/memory.js`

**功能**:
- 记忆文件浏览（MEMORY.md/PROFILE.md/TASK.md等）
- 记忆条目搜索（关键词+标签过滤）
- 记忆编辑（在线编辑+保存）
- 记忆统计（总数/分类/热度）

**API**:
```
GET  /api/memory/files        # 记忆文件列表
GET  /api/memory/search?q=xx  # 搜索记忆
POST /api/memory/save         # 保存修改
```

### Day 5: TAB 3 向量化
**文件**: `tabs/vector.html` + `js/vector.js`

**功能**:
- 模型配置（BGE small/base/large）
- 向量化源管理（_vectorize_config.json编辑）
- 一键索引按钮（触发cnx_chroma.py）
- 向量库统计（总数/分类/覆盖率）

**API**:
```
GET  /api/vector/config      # 向量化配置
POST /api/vector/config      # 更新配置
POST /api/vector/index       # 触发索引
GET  /api/vector/stats       # 向量库统计
```

### Day 6: TAB 4 FCG循环
**文件**: `tabs/fcg.html` + `js/fcg.js`

**功能**:
- FCG阈值配置（L1/L2/L3滑块）
- 闸门配置（G1-G7启用/禁用+阈值）
- 主动遗忘配置（权重+保护模式）
- FCG执行日志（实时查看）

**API**:
```
GET  /api/fcg/config         # FCG配置
POST /api/fcg/config         # 更新配置
GET  /api/fcg/logs           # 执行日志
POST /api/fcg/run            # 手动触发
```

### Day 7: TAB 5 授权管理
**文件**: `tabs/license.html` + `js/license.js`

**功能**:
- 许可证状态显示（PRO/TRIAL/EXPIRED）
- 硬件指纹显示（可复制）
- 授权历史日志
- 在线验证按钮

**API**:
```
GET  /api/license/status     # 授权状态
POST /api/license/verify     # 在线验证
GET  /api/license/logs       # 授权历史
```

### Day 8: TAB 6 技能管理
**文件**: `tabs/skills.html` + `js/skills.js`

**功能**:
- 技能卡片网格（33个技能）
- 搜索/过滤（按名称/标签/状态）
- 启用/禁用开关
- 技能详情弹窗（SKILL.md预览）

**API**:
```
GET  /api/skills/list        # 技能列表
POST /api/skills/toggle      # 启用/禁用
GET  /api/skills/{id}/md     # 获取SKILL.md
```

---

## Phase 3: 高级配置TAB（5天）

### Day 9: TAB 7 千问管理
**文件**: `tabs/qwen.html` + `js/qwen.js`

**功能**:
- 千问浏览器技能配置
- 千问API配置（Key/模型/限额）
- 三问工具配置（Q1/Q2/Q3）
- 调用历史日志

### Day 10: TAB 8 认知架构
**文件**: `tabs/architecture.html` + `js/architecture.js`

**功能**:
- CortexNet配置（检索强度L0-L3）
- MessageFlow配置（五步管道）
- Trigger Core配置（15+触发事件）
- 执行流程可视化

### Day 11: TAB 9 检索系统
**文件**: `tabs/retrieval.html` + `js/retrieval.js`

**功能**:
- 主检索链配置
- 关联索引管理
- 涟漪检索配置
- 性能优化参数

### Day 12: TAB 10 AI行为
**文件**: `tabs/ai-behavior.html` + `js/ai-behavior.js`

**功能**:
- 四维评分配置
- 能动性参数
- 工具选择策略
- 配置模板（🌱新手/⚡进阶/🔥专家）

### Day 13: TAB 11 系统维护
**文件**: `tabs/maintenance.html` + `js/maintenance.js`

**功能**:
- 系统诊断（一键检测）
- 备份管理（创建/恢复）
- 日志清理
- 版本更新检查

---

## Phase 4: 增强功能（4天）

### Day 14-15: 系统托盘
**文件**: `_memory_/tools/_gui_tray.py` - 修改

**功能**:
- 系统托盘图标
- 右键菜单（打开GUI/启动/停止/退出）
- 状态提示（健康度/授权状态）
- 双击打开浏览器

### Day 16-17: PyInstaller打包
**文件**: `build_gui.bat`

**功能**:
- 打包脚本（含前端静态文件）
- embedded Python集成
- 依赖自举（_site目录）
- 测试打包产物

---

## 文件结构

```
_memory_/
├── dist/
│   └── gui/
│       ├── index.html                    # 主页面（TAB横排）
│       ├── css/
│       │   └── main.css                  # 全局样式
│       ├── js/
│       │   ├── app.js                    # TAB切换+懒加载
│       │   ├── dashboard.js              # Dashboard逻辑
│       │   ├── memory.js                 # 记忆管理
│       │   ├── vector.js                 # 向量化
│       │   ├── fcg.js                    # FCG循环
│       │   ├── license.js                # 授权管理
│       │   ├── skills.js                 # 技能管理
│       │   ├── qwen.js                   # 千问管理
│       │   ├── architecture.js           # 认知架构
│       │   ├── retrieval.js              # 检索系统
│       │   ├── ai-behavior.js            # AI行为
│       │   └── maintenance.js            # 系统维护
│       └── tabs/
│           ├── dashboard.html            # TAB 1
│           ├── memory.html               # TAB 2
│           ├── vector.html               # TAB 3
│           ├── fcg.html                  # TAB 4
│           ├── license.html              # TAB 5
│           ├── skills.html               # TAB 6
│           ├── qwen.html                 # TAB 7
│           ├── architecture.html         # TAB 8
│           ├── retrieval.html            # TAB 9
│           ├── ai-behavior.html          # TAB 10
│           └── maintenance.html          # TAB 11
├── tools/
│   ├── _gui_server.py                    # FastAPI后端（复用）
│   └── _gui_tray.py                      # 系统托盘（复用）
└── plans/
    └── GUI_IMPLEMENTATION_PLAN.md        # 本文件
```

---

## 开发原则

### 新开发模式
1. **不考虑旧代码** - 按v2.0设计从零构建
2. **仅复用API** - _gui_server.py后端接口完整可用
3. **TAB横排** - 严格按设计方案，不允许竖排
4. **懒加载** - 11个TAB按需加载，初始仅加载Dashboard

### 质量保证
1. **每日验收** - 每个Day结束前验证功能
2. **API优先** - 先定义API，再开发前端
3. **响应式** - 所有页面支持移动端
4. **实时推送** - 状态变化通过WebSocket推送

### 性能要求
1. **初始加载** < 1秒（仅Dashboard）
2. **TAB切换** < 300ms（懒加载）
3. **内存占用** < 50MB
4. **CPU影响** < 2%

---

**总计**: 17天（可并行压缩至12-14天）

**开始时间**: 待定
**预计完成**: 待定
