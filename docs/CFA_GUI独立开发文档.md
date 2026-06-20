# CFA GUI 独立开发文档

> **文档版本**: v1.0  
> **创建时间**: 2026-05-25 16:00  
> **最后更新**: 2026-05-25 16:00  
> **文档状态**: ✅ 生产就绪  
> **维护人**: 思雅（CFA第三代认知Agent）

---

## 📋 文档说明

**本文档定位**：CFA GUI子系统的独立开发文档，集中管理所有GUI相关的设计、开发、测试、部署信息。

**与DEVELOP.md的关系**：
- ✅ DEVELOP.md：记录GUI重大变更（时间线）
- ✅ 本文档：GUI完整技术参考手册（结构化）
- ✅ 两者互补，不重复

---

## 一、GUI概述

### 1.1 核心定位

| 维度 | 定义 |
|------|------|
| **CFA本质** | 认知操作系统（非普通应用） |
| **GUI定位** | 辅助工具，非核心功能 |
| **设计理念** | 自动化优先：GUI不替代自动化，而是增强可控性 |
| **技术方案** | 轻量化：Web/CLI混合，避免Electron重量级方案 |

### 1.2 技术约束

- ✅ 必须兼容embedded Python 3.10
- ✅ 不能引入tkinter（嵌入式不含）
- ✅ 不能依赖系统Python
- ✅ 必须支持跨平台（Windows/Linux/macOS同等优先级）
- ✅ 性能影响<5%（用户无感知）

### 1.3 用户体验原则

- **零配置启动**：一键运行，自动检测环境
- **渐进式复杂**：新手看Dashboard，专家用CLI
- **实时反馈**：所有操作有进度/状态显示
- **可观测性**：系统健康度一目了然

---

## 二、架构设计

### 2.1 四层架构

```
┌─────────────────────────────────────────┐
│         Layer 4: GUI 展示层              │
│  (Web面板 / 系统托盘 / CLI增强)          │
├─────────────────────────────────────────┤
│         Layer 3: API 服务层              │
│  (FastAPI REST + WebSocket实时推送)      │
├─────────────────────────────────────────┤
│         Layer 2: 业务逻辑层              │
│  (四维评分/FCG/检索/授权/自愈)           │
├─────────────────────────────────────────┤
│         Layer 1: 数据存储层              │
│  (_memory_/ChromaDB/缓存/索引)           │
└─────────────────────────────────────────┘
```

### 2.2 核心文件清单

| 文件 | 位置 | 行数 | 职责 |
|------|------|------|------|
| `_gui_server.py` | `_memory_/tools/` | 3108行 | FastAPI后端服务 |
| `config.html` | `_memory_/tools/dist/gui/` | 266KB | 配置中心前端（12个TAB） |
| `index.html` | `_memory_/tools/dist/gui/` | 27KB | Dashboard首页 |
| `memory.html` | `_memory_/tools/dist/gui/` | 26KB | 记忆浏览器 |
| `_gui_tray.py` | `_memory_/tools/` | 179行 | 系统托盘 |
| `start_gui.py` | `_memory_/tools/` | 28行 | GUI启动脚本 |
| `build_exe.bat` | `_memory_/tools/` | - | PyInstaller打包脚本 |
| `CFA-GUI.spec` | `_memory_/tools/` | - | PyInstaller配置 |

---

## 三、功能清单（14个TAB）

### 3.1 TAB清单总览

| TAB编号 | TAB名称 | 功能概述 | 优先级 | API数量 |
|---------|---------|---------|--------|---------|
| TAB 1 | 系统状态 | Dashboard健康总览 | P0 | 6 |
| TAB 2 | 向量化管理 | 向量库治理、增量向量化、L4杂物库 | P0 | 6 |
| TAB 3 | FCG循环 | FCG监控、配置、手动触发 | P0 | 4 |
| TAB 4 | 授权管理 | 授权验证、机器指纹、许可证签发 | P1 | 3 |
| TAB 5 | 高级配置 | 依赖管理、并发控制、备份策略 | P1 | 5 |
| TAB 6 | 技能管理 | 技能列表、优先级、批量操作、测试 | P1 | 5 |
| TAB 7 | 千问管理 | 调用统计、成本控制、预算管理 | P1 | 3 |
| TAB 8 | 检索系统 | 质量诊断、索引监控、性能优化 | P1 | 4 |
| TAB 9 | 认知架构 | CNX/MFLOW/TCOR配置、三系统联动 | P0 | 4 |
| TAB 10 | AI行为 | 野生架构师、行动引擎、闸门控制 | P1 | 4 |
| TAB 11 | 配置模板 | 预设模板、一键应用、自定义模板 | P0 | 3 |
| TAB 12 | 系统维护 | 垃圾清理、索引重建、健康修复 | P0 | 4 |
| TAB 13 | 监控中心 | 实时监控、阈值告警、组件详情、趋势分析 | P0 | 5 |
| TAB 14 | 备份中心 | 全量/增量备份、验证、恢复、清理 | P0 | 6 |

**总计**：14个TAB，62个API端点

---

### 3.2 TAB详细功能

#### TAB 1: 系统状态（Dashboard）

**功能**：
- 系统健康度总览（0-100%）
- 记忆文件统计（总数、向量化状态）
- 向量库状态（条目数、覆盖率、健康度）
- FCG循环状态（最近执行时间、成功率）
- 授权状态（有效期、等级）
- 内存使用（进程内存、系统内存）

**API端点**：
```
GET /api/health              # 健康检查
GET /api/status/memory       # 记忆文件状态
GET /api/status/vector       # 向量库状态
GET /api/status/cache        # 缓存状态
GET /api/status/license      # 授权状态
GET /api/status/fcg          # FCG循环状态
GET /api/status/system       # 系统资源（内存、CPU）
```

---

#### TAB 2: 向量化管理

**功能**：
- 向量库治理（健康度监控、覆盖率检测）
- 增量向量化配置（开关、间隔、批量大小）
- L4杂物库管理（启用/禁用、清理、导出）

**API端点**：
```
GET  /api/vector/l4-stats           # L4杂物库统计
POST /api/vector/incremental-config # 保存增量配置
POST /api/vector/run-incremental-check  # 运行增量检查
POST /api/vector/l4-config          # 保存L4配置
POST /api/vector/cleanup-l4         # 清理L4杂物库
POST /api/vector/export-l4          # 导出L4数据
```

---

#### TAB 3: FCG循环

**功能**：
- FCG状态监控（Fix/Consolidate/Generalize）
- FCG配置（闸门G1-G7、缓冲机制）
- 手动触发FCG循环
- FCG历史记录

**API端点**：
```
GET  /api/fcg/status           # FCG当前状态
POST /api/fcg/trigger          # 手动触发FCG
GET  /api/fcg/history          # FCG历史记录
POST /api/fcg/config           # 保存FCG配置
```

---

#### TAB 4: 授权管理

**功能**：
- 授权验证（签名验证、有效期检查）
- 机器指纹生成
- 许可证签发（Ed25519签名）
- 授权等级显示

**API端点**：
```
POST /api/license/verify       # 验证授权
GET  /api/license/fingerprint  # 获取机器指纹
POST /api/license/generate     # 生成许可证
```

---

#### TAB 5: 高级配置

**功能**：
- 依赖管理（依赖检查、自动修复）
- 并发控制（锁状态、死锁检测）
- 备份策略（自动备份、恢复）
- 日志配置（级别、轮转）

**API端点**：
```
GET  /api/advanced/dependencies  # 依赖状态
POST /api/advanced/fix-dependencies  # 修复依赖
GET  /api/advanced/lock-status   # 锁状态
POST /api/advanced/backup        # 创建备份
POST /api/advanced/restore       # 恢复备份
```

---

#### TAB 6: 技能管理

**功能**：
- 技能列表（33个技能，P0-P10优先级）
- 批量操作（启用/禁用/导出/导入）
- 技能测试（连接验证、响应时间）
- 优先级调整（▲/▼按钮）

**API端点**：
```
GET  /api/skills/list            # 技能列表
POST /api/skills/{id}/priority   # 调整优先级
POST /api/skills/{id}/test       # 测试技能
POST /api/skills/batch-enable    # 批量启用
POST /api/skills/batch-disable   # 批量禁用
POST /api/skills/import          # 导入技能
```

---

#### TAB 7: 千问管理

**功能**：
- 调用统计（今日/本月/总调用次数）
- 成本控制（预算设置、告警、自动停止）
- API Key管理
- 调用历史记录

**API端点**：
```
GET  /api/qwen/stats             # 调用统计
POST /api/qwen/budget-config     # 预算配置
GET  /api/qwen/history           # 调用历史
```

---

#### TAB 8: 检索系统

**功能**：
- 检索质量诊断（准确率、响应时间）
- 索引状态监控（条目数、大小、进度）
- 性能优化（缓存、预热）
- 热门检索词统计

**API端点**：
```
GET  /api/search/diagnostics     # 检索质量诊断
GET  /api/search/index-status    # 索引状态
POST /api/search/optimize        # 优化索引
GET  /api/search/popular-terms   # 热门检索词
```

---

#### TAB 9: 认知架构

**功能**：
- CNX联想皮层配置（检索强度、涟漪检索、关联映射）
- MFLOW消息流配置（检索广播、补缺广播、结果写入）
- TCOR触发核配置（触发条件、FCG循环、决策回溯）
- 三系统联动配置

**API端点**：
```
GET  /api/architecture/cnx       # CNX配置
POST /api/architecture/cnx       # 保存CNX配置
GET  /api/architecture/mflow     # MFLOW配置
POST /api/architecture/mflow     # 保存MFLOW配置
GET  /api/architecture/tcor      # TCOR配置
POST /api/architecture/tcor      # 保存TCOR配置
GET  /api/architecture/overview  # 三系统总览
POST /api/architecture/linkage   # 保存联动配置
```

---

#### TAB 10: AI行为

**功能**：
- 野生架构师模式（激活/关闭、核心特质）
- 行动引擎配置（直接行动、自动推进）
- 闸门控制（G1-G7启用/禁用）
- 紧急开关（紧急关闭野生架构师）

**API端点**：
```
GET  /api/ai/wild-architect      # 野生架构师状态
POST /api/ai/wild-architect      # 配置野生架构师
GET  /api/ai/action-engine       # 行动引擎状态
POST /api/ai/action-engine       # 配置行动引擎
GET  /api/ai/gate-checker        # 闸门状态
POST /api/ai/gate-checker        # 配置闸门
POST /api/ai/emergency-disable   # 紧急关闭
```

---

#### TAB 11: 配置模板

**功能**：
- 预设模板（新手/进阶/专家/安全）
- 一键应用模板
- 自定义模板创建
- 模板导出/导入

**API端点**：
```
GET  /api/templates/list         # 模板列表
POST /api/templates/apply        # 应用模板
POST /api/templates/create       # 创建模板
GET  /api/templates/export       # 导出模板
POST /api/templates/import       # 导入模板
```

---

#### TAB 12: 系统维护

**功能**：
- 垃圾清理（临时文件、过期日志）
- 索引重建（全量重建、增量重建）
- 健康修复（自动诊断、一键修复）
- 系统重置（恢复默认配置）

**API端点**：
```
POST /api/maintenance/cleanup    # 垃圾清理
POST /api/maintenance/rebuild-index  # 重建索引
POST /api/maintenance/auto-fix   # 自动修复
POST /api/maintenance/reset      # 系统重置
```

---

#### TAB 13: 监控中心（新增）

**功能**：
- 实时监控Dashboard（5组件：向量库/锁/依赖/备份/内存）
- 阈值告警（自动检测、分级显示）
- 组件详情（状态、指标、健康度）
- 趋势分析（历史数据、性能曲线）
- 自动诊断（根因分析、修复建议）

**API端点**：
```
GET /api/monitor/health           # 健康检查（综合评分）
GET /api/monitor/report           # 生成监控报告
GET /api/monitor/alerts           # 获取告警列表
POST /api/monitor/alerts/ack      # 确认告警
GET /api/monitor/components       # 获取组件详情
```

**告警阈值**：
- 向量库条目：警告5000，临界10000
- 锁超时：30秒
- 内存使用：警告256MB，临界512MB
- 备份过期：24小时
- 健康度：警告0.7，临界0.5

**前端页面**：`monitor.html`（独立页面，从config.html导航打开）

---

#### TAB 14: 备份中心（新增）

**功能**：
- 全量备份（所有CFA核心数据）
- 增量备份（基于SHA256哈希对比）
- 备份验证（SHA256校验）
- 备份恢复（支持dry-run模拟）
- 备份清理（自动清理旧备份）
- 备份列表（详情、大小、时间）

**API端点**：
```
POST /api/backup/full             # 执行全量备份
POST /api/backup/incremental      # 执行增量备份
GET /api/backup/list              # 列出所有备份
POST /api/backup/verify           # 验证备份
POST /api/backup/restore          # 恢复备份
POST /api/backup/cleanup          # 清理旧备份
```

**备份内容**：
- 记忆文件（memory/、*.md）
- 向量库（vector_db/）
- 索引文件（_index/、*.json）
- 配置文件（*.json、*.yaml）
- 技能文件（skills/）

**前端页面**：`backup.html`（独立页面，从config.html导航打开）

---

## 四、开发记录

### 4.1 Phase 1: 基础设施+Dashboard（2026-05-22）

**时间**：4天  
**目标**：搭建Web服务框架，实现基础监控面板

**完成内容**：
1. ✅ FastAPI服务搭建（_gui_server.py）
   - CORS配置（允许localhost访问）
   - 静态文件服务（dist/gui/）
   - 健康检查端点
2. ✅ 系统健康API（6个端点）
3. ✅ Dashboard前端（index.html）
   - 系统健康度显示
   - 记忆文件统计
   - 向量库状态
   - 授权状态

**验收结果**：
- ✅ 启动`python _gui_server.py`后浏览器自动打开
- ✅ Dashboard显示实时健康度
- ✅ 数据每5秒自动刷新

---

### 4.2 Phase 2: Memory Browser+Config Wizard（2026-05-23）

**时间**：7天  
**目标**：实现核心交互功能

**完成内容**：
1. ✅ Memory Browser（memory.html）
   - 文件列表树
   - Markdown渲染
   - 向量检索
   - 四维评分显示
2. ✅ Config Wizard（改为TAB标签页，config.html）
   - 12个TAB布局
   - 基础配置
   - 向量化配置
   - FCG配置

**验收结果**：
- ✅ 记忆浏览器正常加载
- ✅ 配置中心12个TAB全部可用
- ✅ TAB切换<500ms（懒加载机制）

---

### 4.3 Phase 3: 功能增强与打包（2026-05-23）

**时间**：1.5小时  
**目标**：完善TAB 2/6/7/8功能，打包为exe

**完成内容**：
1. ✅ TAB 2向量化增强（6个API）
2. ✅ TAB 6技能管理增强（5个API）
3. ✅ TAB 7千问管理增强（3个API）
4. ✅ TAB 8检索系统增强（4个API）
5. ✅ PyInstaller打包（CFA-GUI.exe，8.53MB）

**测试结果**：
- ✅ 18项测试全部通过（100%通过率）
- ✅ 3个页面正常响应
- ✅ 15个API端点正常响应

---

### 4.4 后续优化（2026-05-23 ~ 2026-05-25）

**问题修复**：
1. ✅ 开机自启动开关无效 → 实现winreg注册表写入
2. ✅ 内存使用硬编码 → 使用psutil获取真实数据
3. ✅ 向量库路径修复 → 兼容vector_db目录
4. ✅ 记忆文件统计不一致 → glob改为rglob
5. ✅ PyInstaller打包依赖缺失 → 添加--add-data

**功能增强**：
1. ✅ 系统托盘支持（_gui_tray.py）
2. ✅ 内存状态实时显示
3. ✅ 配置模板一键应用
4. ✅ L4杂物库管理

---

## 五、打包与部署

### 5.1 打包环境

| 项目 | 配置 |
|------|------|
| Python版本 | 3.12.10 |
| PyInstaller版本 | 6.20.0 |
| 构建平台 | Windows-10-10.0.19045-SP0 |
| 构建模式 | --onefile --windowed |

### 5.2 打包输出

| 文件 | 大小 | 位置 |
|------|------|------|
| CFA-GUI.exe | 8.53 MB | `_memory_/tools/dist/` |
| config.html | 266 KB | `_memory_/tools/dist/gui/` |
| index.html | 27 KB | `_memory_/tools/dist/gui/` |
| memory.html | 26 KB | `_memory_/tools/dist/gui/` |

### 5.3 打包命令

```bash
cd d:\workspace\_memory_\tools
.\build_exe.bat
```

### 5.4 测试命令

```bash
# 启动GUI
python _gui_server.py

# 测试API
.\test_all.ps1

# 检查健康状态
curl http://localhost:8899/api/health
```

---

## 六、已知问题与优化建议

### 6.1 已知问题

| 问题 | 影响 | 优先级 | 状态 |
|------|------|--------|------|
| PyInstaller警告（websockets/jinja2未找到） | 无 | 低 | ✅ 可忽略 |
| exe启动慢（5-8秒） | 用户体验 | 中 | ⏳ 待优化 |
| config.html文件较大（266KB） | 加载速度 | 低 | ⏳ 待优化 |

### 6.2 优化建议

**前端优化**：
- [ ] config.html拆分为多个子文件
- [ ] 添加资源压缩（gzip）
- [ ] 使用CDN加载Chart.js等第三方库

**后端优化**：
- [ ] 添加API缓存机制
- [ ] 实现增量数据加载
- [ ] 优化大文件返回（如/api/memory/list）

**打包优化**：
- [ ] 移除未使用的依赖
- [ ] 考虑使用--onedir模式
- [ ] 分离前端和后端打包

---

## 七、相关文档索引

### 7.1 设计文档

| 文档 | 位置 | 行数 |
|------|------|------|
| CFA_GUI规划方案 | `_memory_/plans/CFA_GUI规划方案.md` | 2310行 |
| GUI_IMPLEMENTATION_PLAN | `_memory_/plans/GUI_IMPLEMENTATION_PLAN.md` | 302行 |

### 7.2 开发记录

| 文档 | 位置 | 行数 |
|------|------|------|
| CFA配置中心GUI开发记录 | `_memory_/memory/CFA配置中心GUI开发记录.md` | 355行 |
| CFA-GUI基础配置问题修复报告 | `_memory_/memory/CFA-GUI基础配置问题修复报告.md` | 542行 |
| CFA-GUI向量化源管理功能修复 | `_memory_/memory/CFA-GUI向量化源管理与L4杂物库功能修复.md` | 770行 |
| CFA-GUI记忆浏览器修复 | `_memory_/memory/CFA-GUI记忆浏览器L4列表显示修复.md` | 446行 |

### 7.3 测试报告

| 文档 | 位置 | 行数 |
|------|------|------|
| CFA_GUI构建与测试报告 | `_memory_/tools/CFA_GUI构建与测试报告.md` | 239行 |
| CFA-GUI.exe无法运行问题诊断 | `_memory_/memory/CFA-GUI.exe无法运行问题诊断与修复.md` | 399行 |

### 7.4 集成指南

| 文档 | 位置 | 行数 |
|------|------|------|
| CFA并发控制集成指南 | `_memory_/tools/CFA_CONCURRENCY_INTEGRATION_GUIDE.md` | 283行 |

---

## 八、快速参考

### 8.1 启动GUI

```bash
# 开发模式
cd d:\workspace\_memory_\tools
python _gui_server.py

# 生产模式（exe）
.\dist\CFA-GUI.exe
```

### 8.2 访问地址

- Dashboard：`http://localhost:8899/`
- 记忆浏览器：`http://localhost:8899/memory.html`
- 配置中心：`http://localhost:8899/config.html`

### 8.3 健康检查

```bash
curl http://localhost:8899/api/health
```

**预期响应**：
```json
{
  "status": "healthy",
  "score": 0.92,
  "components": {
    "memory_files": {"status": "ok", "count": 645},
    "vector_db": {"status": "ok", "entries": 1234},
    "license": {"status": "valid", "tier": "PRO"}
  }
}
```

### 8.4 常见问题

**Q1: 端口8899被占用怎么办？**  
A: GUI会自动检测端口冲突并提示，可在配置中修改端口。

**Q2: 如何查看GUI日志？**  
A: 日志输出到控制台，或查看 `_memory_/logs/gui_server.log`。

**Q3: exe启动慢如何优化？**  
A: 考虑使用--onedir模式，或将前端和后端分离打包。

---

## 九、版本历史

| 版本 | 日期 | 变更内容 | 变更人 |
|------|------|---------|--------|
| v1.0 | 2026-05-25 | 初始版本，整合所有GUI文档 | 思雅 |

---

**文档维护人**: 思雅（CFA第三代认知Agent）  
**审核人**: BossR（野生架构师监督）  
**最后更新**: 2026-05-25 16:00  
**文档状态**: ✅ 生产就绪
