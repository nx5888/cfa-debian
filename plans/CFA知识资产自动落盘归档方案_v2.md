# CFA知识资产自动落盘归档方案 v2.0

**创建时间**: 2026-05-26 15:10  
**更新时间**: 2026-05-26 15:20  
**创建者**: Qoder  
**版本**: v2.0 (全类型覆盖版)  
**状态**: ✅ 已批准,准备执行  

---

## 📋 核心需求

### 用户需求
> "自动落盘保存内容的范围拓展为：包括设计、规划、方案、总结、报告、经验、教训、开发文档、说明、分析、实例等等重要的有保存价值的"

### 当前痛点
1. **流水账存储**: 所有AI产出写入当日日志,难以追溯
2. **原始文件名丢失**: 内容被追加后,原始结构消失
3. **检索困难**: 需要阅读大量日志才能找到特定文档
4. **知识流失风险**: 重要设计决策、经验教训散落在日志中

---

## 🎯 归档范围(12大分类 - 精简优化版)

| 分类 | 目录 | 示例 | 触发条件 |
|------|------|------|---------|
| **设计** | `designs/` | 架构设计、方案设计、系统设计 | 完成设计文档 |
| **规划** | `plans/` | 项目规划、进化路线、实施计划 | 创建规划文档 |
| **报告** | `reports/` | 验证报告、测试报告、审查报告 | 生成报告 |
| **总结** | `summaries/` | 阶段总结、项目总结、会议总结 | 完成总结 |
| **经验教训** | `experiences/` | 成功经验、失败教训、Bug修复、踩坑记录 | 提炼经验/记录教训 |
| **指引** | `guides/` | 操作指引、快速入门、使用指引、教程 | 创建指引文档 |
| **分析** | `analyses/` | 问题分析、性能分析、对比分析 | 完成分析 |
| **实例** | `instances/` | 挂载实例、测试实例、运行实例 | 记录实例 |
| **决策** | `decisions/` | 方案决策、技术选型、权衡分析 | 做出重要决策 |
| **规则** | `rules/` | 铁律、原则、规定、规范 | 定义规则 |
| **文档** | `documents/` | 开发文档、功能说明、API文档、配置说明、部署说明 | 编写文档 |
| **归档** | `archives/` | 历史归档、版本归档、项目归档 | 执行归档操作 |

### 优化说明

**相比16分类的变化**:
- ✅ **新增**: `decisions/`(决策) - 记录重要决策的背景、选项、权衡、理由
- ✅ **合并**: 铁律+原则+规定 → `rules/`(规则) - 通过`importance`字段区分优先级
- ✅ **合并**: 开发文档+说明 → `documents/`(文档) - 统一文档管理
- ✅ **优化**: 16→12,降低AI判断成本,提升配置简洁性

### 规则分类的元数据区分

```yaml
# 铁律(最高优先级)
type: "规则"
importance: "critical"
description: "不可违反的底线"

# 原则(高优先级)
type: "规则"
importance: "high"
description: "指导性的最佳实践"

# 规定(中优先级)
type: "规则"
importance: "medium"
description: "操作流程规范"
```

---

## 📐 架构设计

### 目录结构

```
_memory_/
└── knowledge_base/                 # 知识资产归档库
    ├── INDEX.md                    # 总索引
    ├── designs/                    # 设计文档
    ├── plans/                      # 规划方案
    ├── solutions/                  # 技术方案
    ├── summaries/                  # 总结
    ├── reports/                    # 报告
    ├── experiences/                # 经验教训(合并)
    ├── documents/                  # 开发文档/说明
    ├── analyses/                   # 分析报告
    ├── instances/                  # 实例记录
    └── templates/                  # 文档模板(7个)
```

### 文件命名规范

```
格式: {文档主题}_{YYYYMMDD}_{HHMM}.md
示例:
  - 多AI协作架构设计_20260526_1505.md
  - 旧协议彻底清理报告_20260526.md
  - QwenPaw进程识别经验_20260526_1510.md
```

### 元数据标准

```yaml
---
title: "文档标题"
author: "AI名称"
date: "2026-05-26 15:05"
type: "设计/规划/方案/总结/报告/经验/教训/文档/说明/分析/实例"
category: "designs/plans/solutions/summaries/reports/experiences/documents/analyses/instances"
tags: ["标签1", "标签2"]
related_files: ["相关文件1.md"]
status: "已完成/进行中/待审批"
importance: "high/medium/low"
---
```

---

## 🔧 实施工具

### 1. 归档工具 `_archive_knowledge.py`

```python
"""
CFA知识资产自动归档工具

用法:
  python _archive_knowledge.py --title "标题" --author "作者" --type "设计" --file "文档.md"
  python _archive_knowledge.py --auto  # 从元数据头部自动提取
"""

def archive_knowledge(file_path, metadata):
    """归档知识资产"""
    # 1. 根据type确定归档目录
    category_map = {
        '设计': 'designs',
        '规划': 'plans',
        '方案': 'solutions',
        '总结': 'summaries',
        '报告': 'reports',
        '经验': 'experiences',
        '教训': 'experiences',
        '文档': 'documents',
        '说明': 'documents',
        '分析': 'analyses',
        '实例': 'instances'
    }
    
    category = category_map.get(metadata['type'], 'documents')
    archive_dir = Path("_memory_/knowledge_base") / category
    
    # 2. 生成文件名
    title = metadata['title']
    date_str = metadata['date'].replace('-', '')[:8]
    time_str = metadata['date'].split()[1].replace(':', '')[:4] if ' ' in metadata['date'] else ''
    archive_file = archive_dir / f"{title}_{date_str}_{time_str}.md"
    
    # 3. 确保元数据头部
    content = ensure_metadata(file_path, metadata)
    
    # 4. 写入归档文件
    archive_file.write_text(content, encoding='utf-8')
    
    # 5. 更新索引
    update_index(category, metadata, archive_file)
    
    print(f"✅ 已归档: {archive_file}")
```

### 2. 索引生成工具 `_update_index.py`

自动更新各级INDEX.md文件,支持按类型/标签/作者/时间检索。

### 3. 文档模板(7个)

- `design_template.md` - 设计文档模板
- `plan_template.md` - 规划方案模板
- `report_template.md` - 报告模板
- `summary_template.md` - 总结模板
- `experience_template.md` - 经验教训模板
- `document_template.md` - 开发文档模板
- `analysis_template.md` - 分析报告模板

---

## 📊 索引系统

### 总索引(INDEX.md)

```markdown
# 知识资产总索引

## 按类型统计
| 类型 | 数量 | 链接 |
|------|------|------|
| 设计 | 3 | [designs/](designs/INDEX.md) |
| 规划 | 2 | [plans/](plans/INDEX.md) |
| 报告 | 5 | [reports/](reports/INDEX.md) |
| 经验教训 | 4 | [experiences/](experiences/INDEX.md) |

## 按作者统计
| 作者 | 数量 | 链接 |
|------|------|------|
| Qoder | 8 | [查看](#qoder) |
| 思雅 | 6 | [查看](#思雅) |

## 按时间
| 日期 | 数量 | 链接 |
|------|------|------|
| 2026-05-26 | 5 | [查看](#2026-05-26) |
| 2026-05-25 | 3 | [查看](#2026-05-25) |
```

---

## 🚀 实施计划

### Phase 1: 基础设施(立即执行,1小时)
- [ ] 创建`knowledge_base/`目录结构(9个子目录)
- [ ] 创建7个文档模板
- [ ] 创建归档工具`_archive_knowledge.py`
- [ ] 创建索引生成工具`_update_index.py`
- [ ] 测试归档流程(设计/报告/经验各1个)

### Phase 2: AI集成(30分钟)
- [ ] 更新`_memory_/AGENTS.md`添加知识资产归档规则
- [ ] 定义11类文档的触发条件
- [ ] 修改广播链增加自动归档触发
- [ ] 测试AI自动归档流程

### Phase 3: 历史迁移(可选,2小时)
- [ ] 迁移近7天的重要文档到knowledge_base
- [ ] 更新总索引
- [ ] 生成迁移报告

---

## 📝 AGENTS.md归档规则

```markdown
## 📚 知识资产归档规则

### 何时需要归档
完成以下工作后,**必须**创建独立文档并归档到`knowledge_base/`:

| 类型 | 目录 | 示例 |
|------|------|------|
| 设计 | `designs/` | 架构设计、方案设计 |
| 规划 | `plans/` | 项目规划、实施计划 |
| 方案 | `solutions/` | 技术方案、修复方案 |
| 总结 | `summaries/` | 阶段总结、项目总结 |
| 报告 | `reports/` | 验证报告、测试报告 |
| 经验/教训 | `experiences/` | 成功经验、失败教训 |
| 开发文档 | `documents/` | 功能说明、API文档 |
| 说明 | `documents/` | 配置说明、部署说明 |
| 分析 | `analyses/` | 问题分析、对比分析 |
| 实例 | `instances/` | 挂载实例、测试实例 |

### 归档流程
1. 创建文档,使用标准模板(见`knowledge_base/templates/`)
2. 填写元数据头部(title/author/date/type/category/tags)
3. 运行归档工具:
   ```bash
   python _memory_/tools/_archive_knowledge.py --auto --file "文档.md"
   ```
4. 在当日日志中写入简要说明+链接

### 示例
```markdown
## 🤝 多AI协作机制启用(简要)
- 详见完整设计: [多AI协作架构设计_20260526_1505.md](../knowledge_base/designs/多AI协作架构设计_20260526_1505.md)
- 核心成果: 创建MULTI_AGENT_TASK.md,更新TASK.md
```

### 禁止行为
- ❌ 将完整文档追加到当日日志
- ❌ 忘记填写元数据头部
- ❌ 使用非标准文件名格式
- ❌ 跳过归档步骤
```

---

## ✅ 预期效果

### Before(当前)
```
2026-05-26.md (12KB+,流水账)
  ├─ 设计、规划、报告、经验全部混在一起
  ├─ 原始文件名丢失
  └─ 难以检索
```

### After(实施后)
```
knowledge_base/
  ├─ designs/多AI协作架构设计_20260526_1505.md (独立文件)
  ├─ reports/旧协议彻底清理报告_20260526.md (独立文件)
  ├─ experiences/QwenPaw进程识别经验_20260526.md (独立文件)
  └── INDEX.md (快速检索)

2026-05-26.md (仅保留摘要+链接,体积减少70%)
```

### 核心收益
1. ✅ **11类知识资产全覆盖**: 设计/规划/方案/总结/报告/经验/教训/文档/说明/分析/实例
2. ✅ **原始文件名保留**: 每个文档独立存储
3. ✅ **结构化归档**: 按类型+日期+主题三维组织
4. ✅ **快速检索**: 通过索引文件按类型/标签/作者/时间检索
5. ✅ **日志精简**: 当日日志仅保留摘要,体积减少70%
6. ✅ **知识不流失**: 重要文档永久保存,易于追溯

---

## ⚠️ 风险与对策

| 风险 | 对策 |
|------|------|
| AI忘记归档 | AGENTS.md明确规则,列为硬规则;广播链自动触发 |
| 文件名冲突 | 命名规范包含时间戳;工具自动检测冲突 |
| 元数据缺失 | 模板预设必填字段;归档工具校验 |
| 历史迁移失败 | dry-run模式先测试;保留原始文件 |

---

## 🎯 决策确认

### 已确认决策
1. ✅ **目录名称**: `knowledge_base/` (知识资产库)
2. ✅ **归档范围**: 11大分类(设计/规划/方案/总结/报告/经验/教训/文档/说明/分析/实例)
3. ✅ **自动触发**: 启用广播链自动归档钩子
4. ✅ **历史迁移**: 仅迁移近7天重要文档
5. ✅ **索引频率**: 实时追加(归档时自动更新)

---

**状态**: ✅ 已批准,准备执行  
**下一步**: 立即执行Phase 1(基础设施搭建)  
**预计完成**: 2026-05-26 16:00
