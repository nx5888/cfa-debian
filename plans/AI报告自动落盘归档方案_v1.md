# CFA知识资产自动落盘归档方案 v2.0

**创建时间**: 2026-05-26 15:10  
**更新时间**: 2026-05-26 15:15  
**创建者**: Qoder  
**版本**: v2.0 (扩展范围版)  
**状态**: 📋 待审批  

---

## 📋 问题描述

### 当前痛点
1. **流水账存储**: 所有AI产出(设计/规划/报告/总结/经验等)写入当日日志,难以追溯
2. **原始文件名丢失**: 内容被追加到日志后,原始文件名和结构消失
3. **检索困难**: 用户/AI需要阅读大量流水账才能找到特定文档
4. **历史追溯差**: 无法按主题/类型/作者快速定位历史知识资产
5. **知识流失风险**: 重要设计决策、经验教训散落在日志中,容易被遗忘

### 典型案例
```
❌ 当前方式:
2026-05-26.md (12KB+)
  ├─ 多AI协作机制启用 (50行)
  ├─ 旧协议彻底清理 (30行)
  ├─ 向量化TAB修复 (20行)
  └─ ... 所有内容混在一起,难以检索

✅ 目标方式:
knowledge_base/                    # 知识资产归档库
  ├─ designs/                      # 设计文档
  │  └─ 多AI协作架构设计_20260526.md
  ├─ plans/                        # 规划方案
  │  └─ Qclaw挂载测试方案_20260526.md
  ├─ reports/                      # 报告
  │  └─ 旧协议彻底清理报告_20260526.md
  ├─ summaries/                    # 总结
  │  └─ CFA系统进化总结_20260526.md
  ├─ experiences/                  # 经验教训
  │  ├─ QwenPaw进程识别经验_20260526.md
  │  └─ 多AI协作协议缺陷教训_20260526.md
  ├─ documents/                    # 开发文档
  │  └─ 向量化TAB功能说明_20260526.md
  ├─ analyses/                     # 分析报告
  │  └─ 3AI保存行为差异分析_20260526.md
  ├─ instances/                    # 实例记录
  │  └─ Qclaw首次挂载实例_20260526.md
  └── INDEX.md                     # 总索引 → 快速检索
```

---

## 🎯 设计目标

### 核心原则
1. **原始文件名保留**: 所有知识资产以原始文件名独立存储
2. **分类结构化归档**: 按类型+日期+主题三维组织(11大分类)
3. **自动落盘**: AI完成文档后自动归档,无需手动操作
4. **历史可追溯**: 支持按类型/主题/时间/作者快速检索
5. **零破坏性**: 兼容现有日志系统,不删除当日日志
6. **全类型覆盖**: 设计/规划/方案/总结/报告/经验/教训/开发文档/说明/分析/实例

### 归档范围(11大分类)

| 分类 | 目录 | 示例 | 触发条件 |
|------|------|------|---------|
| **设计** | `designs/` | 架构设计、方案设计、系统设计 | 完成设计文档 |
| **规划** | `plans/` | 项目规划、进化路线、实施计划 | 创建规划文档 |
| **方案** | `solutions/` | 技术方案、修复方案、优化方案 | 制定方案 |
| **总结** | `summaries/` | 阶段总结、项目总结、会议总结 | 完成总结 |
| **报告** | `reports/` | 验证报告、测试报告、审查报告 | 生成报告 |
| **经验** | `experiences/` | 成功经验、最佳实践、技巧 | 提炼经验 |
| **教训** | `experiences/` | 失败教训、踩坑记录、避免事项 | 记录教训 |
| **开发文档** | `documents/` | 功能说明、API文档、使用指南 | 编写文档 |
| **说明** | `documents/` | 配置说明、部署说明、操作说明 | 撰写说明 |
| **分析** | `analyses/` | 问题分析、性能分析、对比分析 | 完成分析 |
| **实例** | `instances/` | 挂载实例、测试实例、运行实例 | 记录实例 |

### 验收标准
- ✅ 11类知识资产均以独立文件保存,原始文件名完整
- ✅ 自动归档,无需AI/用户手动操作
- ✅ 提供索引文件,支持按类型/主题/时间/作者检索
- ✅ 与现有`2026-05-26.md`日志共存(日志仅保留摘要+链接)
- ✅ 支持向后兼容(历史文档可选择性迁移)
- ✅ 归档成功率100%,无丢失

---

## 📐 架构设计

### 目录结构

```
_memory_/
└── knowledge_base/                 # 新增: 知识资产归档库
    ├── INDEX.md                    # 总索引(所有知识资产元数据)
    ├── designs/                    # 设计文档
    │   ├── INDEX.md
    │   ├── 多AI协作架构设计_20260526.md
    │   └── CFA系统架构设计_20260525.md
    ├── plans/                      # 规划方案
    │   ├── INDEX.md
    │   ├── Qclaw挂载测试方案_20260526.md
    │   └── CFA进化路线规划_20260524.md
    ├── solutions/                  # 技术方案
    │   ├── INDEX.md
    │   └── 旧协议清理方案_20260526.md
    ├── summaries/                  # 总结
    │   ├── INDEX.md
    │   └── CFA系统进化总结_20260525.md
    ├── reports/                    # 报告
    │   ├── INDEX.md
    │   ├── 旧协议彻底清理报告_20260526.md
    │   └── 向量化测试报告_20260524.md
    ├── experiences/                # 经验教训(合并)
    │   ├── INDEX.md
    │   ├── QwenPaw进程识别经验_20260526.md
    │   └── 多AI协作协议缺陷教训_20260526.md
    ├── documents/                  # 开发文档/说明
    │   ├── INDEX.md
    │   ├── 向量化TAB功能说明_20260526.md
    │   └── CFA部署说明_20260523.md
    ├── analyses/                   # 分析报告
    │   ├── INDEX.md
    │   └── 3AI保存行为差异分析_20260526.md
    ├── instances/                  # 实例记录
    │   ├── INDEX.md
    │   └── Qclaw首次挂载实例_20260526.md
    └── templates/                  # 文档模板
        ├── design_template.md      # 设计文档模板
        ├── plan_template.md        # 规划方案模板
        ├── report_template.md      # 报告模板
        ├── summary_template.md     # 总结模板
        ├── experience_template.md  # 经验教训模板
        ├── document_template.md    # 开发文档模板
        └── analysis_template.md    # 分析报告模板
```

### 文件命名规范

```
格式: {报告主题}_{YYYYMMDD}_{HHMM}.md
示例:
  - 多AI协作机制启用_20260526_1505.md
  - 旧协议彻底清理报告_20260526.md
  - Qclaw挂载测试验证报告_20260526_1530.md

规则:
  1. 报告主题: 简洁描述,最长50字符
  2. 日期: YYYYMMDD格式
  3. 时间: HHMM格式(可选,同一天多个报告时需要)
  4. 扩展名: .md
```

### 元数据标准(报告头部)

```markdown
---
title: "多AI协作机制启用"
author: "Qoder"
date: "2026-05-26 15:05"
type: "机制启用"
tags: ["多AI协作", "TASK.md", "agent_worker"]
related_tasks: ["MULTI_AGENT_TASK.md"]
status: "已完成"
---

# 多AI协作机制启用

## 背景
...

## 执行过程
...

## 结果
...
```

---

## 🔧 实施方案

### Phase 1: 基础设施搭建(第1天)

#### 1.1 创建目录结构
```python
# 工具脚本: _memory_/tools/_setup_reports_archive.py
import os
from pathlib import Path

REPORTS_DIR = Path("_memory_/reports")
REPORTS_DIR.mkdir(exist_ok=True)
(REPORTS_DIR / "templates").mkdir(exist_ok=True)

# 创建总索引
INDEX_FILE = REPORTS_DIR / "INDEX.md"
INDEX_FILE.write_text("# 报告归档索引\n\n> 自动维护,请勿手动编辑\n\n## 索引\n\n| 日期 | 报告数 | 索引文件 |\n|------|--------|----------|\n")
```

#### 1.2 创建报告模板
```markdown
<!-- templates/report_template.md -->
---
title: "{报告主题}"
author: "{AI名称}"
date: "{YYYY-MM-DD HH:MM}"
type: "{报告类型}"
tags: [{标签1}, {标签2}]
related_tasks: ["{相关任务文件}"]
status: "已完成"
---

# {报告主题}

## 背景
{问题/需求描述}

## 执行过程
{步骤、决策、关键代码}

## 结果
{成果、数据、验证结果}

## 教训/经验
{可复用的经验、避免的坑}

## 相关文件
- [文件1](路径)
- [文件2](路径)
```

#### 1.3 创建归档工具
```python
# 工具脚本: _memory_/tools/_archive_report.py
"""
AI报告自动归档工具

用法:
  python _archive_report.py --title "报告主题" --author "Qoder" --file "报告文件.md"
  python _archive_report.py --auto  # 从报告头部自动提取元数据
"""

import argparse
import re
from pathlib import Path
from datetime import datetime

def archive_report(report_file: Path, metadata: dict):
    """归档单个报告"""
    # 1. 生成归档路径
    date_str = metadata['date'].split()[0]  # YYYY-MM-DD
    archive_dir = Path("_memory_/reports") / date_str
    archive_dir.mkdir(parents=True, exist_ok=True)
    
    # 2. 生成文件名
    title = metadata['title']
    timestamp = metadata['date'].replace('-', '').replace(' ', '_').replace(':', '')[:12]
    archive_file = archive_dir / f"{title}_{timestamp}.md"
    
    # 3. 确保元数据头部存在
    content = report_file.read_text(encoding='utf-8')
    if not content.startswith('---'):
        header = generate_header(metadata)
        content = header + '\n\n' + content
    
    # 4. 写入归档文件
    archive_file.write_text(content, encoding='utf-8')
    
    # 5. 更新索引
    update_index(archive_dir, metadata)
    
    print(f"✅ 报告已归档: {archive_file}")

def generate_header(metadata: dict) -> str:
    """生成YAML元数据头部"""
    return f"""---
title: "{metadata['title']}"
author: "{metadata['author']}"
date: "{metadata['date']}"
type: "{metadata.get('type', '报告')}"
tags: {metadata.get('tags', [])}
related_tasks: {metadata.get('related_tasks', [])}
status: "{metadata.get('status', '已完成')}"
---"""

def update_index(archive_dir: Path, metadata: dict):
    """更新当日索引"""
    index_file = archive_dir / "INDEX.md"
    
    if not index_file.exists():
        index_file.write_text(f"# {archive_dir.name} 报告索引\n\n| 时间 | 报告 | 作者 | 类型 |\n|------|------|------|------|\n")
    
    with open(index_file, 'a', encoding='utf-8') as f:
        f.write(f"| {metadata['date']} | [{metadata['title']}](链接) | {metadata['author']} | {metadata.get('type', '报告')} |\n")
    
    # 更新总索引
    update_global_index(archive_dir)
```

---

### Phase 2: AI集成(第2天)

#### 2.1 AGENTS.md集成

在`_memory_/AGENTS.md`中添加报告归档规则:

```markdown
## 📝 报告归档规则(新增)

### 何时需要归档
完成以下工作后,**必须**创建独立报告并归档:
- ✅ 机制启用/修复
- ✅ 系统清理/优化
- ✅ 验证/测试报告
- ✅ 多AI协作结果
- ✅ 用户明确要求归档的任务

### 归档流程
1. 创建报告文件,使用标准模板
2. 填写元数据头部(title/author/date/type/tags)
3. 运行归档工具:
   ```bash
   python _memory_/tools/_archive_report.py --auto --file "报告文件.md"
   ```
4. 在当日日志中写入简要说明+链接到归档文件

### 示例
```markdown
## 🤝 多AI协作机制启用(简要)
- 详见完整报告: [多AI协作机制启用_20260526_1505.md](reports/2026-05-26/多AI协作机制启用_20260526_1505.md)
- 核心成果: 创建MULTI_AGENT_TASK.md,更新TASK.md
```

### 禁止行为
- ❌ 将完整报告追加到当日日志
- ❌ 忘记填写元数据头部
- ❌ 使用非标准文件名格式
```

#### 2.2 自动触发钩子

修改广播链步骤⑤(写入后自动向量化),增加报告归档触发:

```python
# _memory_/tools/_auto_index.py (修改)
# 新增: 检查是否为报告文件
if is_report_file(changed_file):
    # 自动归档
    subprocess.run([
        "python", "_memory_/tools/_archive_report.py",
        "--auto", "--file", str(changed_file)
    ])
```

---

### Phase 3: 历史迁移(第3天,可选)

#### 3.1 迁移脚本

```python
# 工具脚本: _memory_/tools/_migrate_history_reports.py
"""
迁移历史报告到归档库

扫描过去30天的日志,提取独立报告内容,生成归档文件
"""

import re
from pathlib import Path
from datetime import datetime, timedelta

def migrate_history_reports(days=30):
    """迁移历史报告"""
    memory_dir = Path("_memory_/memory")
    
    for i in range(days):
        date = datetime.now() - timedelta(days=i)
        daily_log = memory_dir / f"{date.strftime('%Y-%m-%d')}.md"
        
        if not daily_log.exists():
            continue
        
        # 提取报告块(### 标题 + 内容)
        content = daily_log.read_text(encoding='utf-8')
        reports = extract_report_blocks(content)
        
        for report in reports:
            # 生成归档文件
            archive_report(report, date)
        
        print(f"✅ {daily_log.name}: 迁移 {len(reports)} 个报告")

def extract_report_blocks(content: str) -> list:
    """从日志中提取报告块"""
    # 匹配模式: ### 标题 + 元数据 + 内容
    pattern = r'### (.+?)\n(.*?)(?=###|$)'
    matches = re.findall(pattern, content, re.DOTALL)
    
    reports = []
    for title, body in matches:
        # 过滤非报告内容(太短的块)
        if len(body.strip()) < 100:
            continue
        
        reports.append({
            'title': title.strip(),
            'content': body.strip()
        })
    
    return reports
```

---

## 📊 索引系统

### 总索引(INDEX.md)

```markdown
# 报告归档总索引

> 自动维护,最后更新: 2026-05-26 15:10

## 快速检索

### 按类型
| 类型 | 报告数 | 链接 |
|------|--------|------|
| 机制启用 | 1 | [查看](#机制启用) |
| 清理报告 | 2 | [查看](#清理报告) |
| 验证报告 | 0 | [查看](#验证报告) |

### 按作者
| 作者 | 报告数 | 链接 |
|------|--------|------|
| Qoder | 3 | [查看](#qoder) |
| 思雅 | 0 | [查看](#思雅) |

## 按日期

| 日期 | 报告数 | 索引文件 |
|------|--------|----------|
| 2026-05-26 | 3 | [INDEX.md](2026-05-26/INDEX.md) |
| 2026-05-25 | 0 | [INDEX.md](2026-05-25/INDEX.md) |
```

### 当日索引(2026-05-26/INDEX.md)

```markdown
# 2026-05-26 报告索引

| 时间 | 报告 | 作者 | 类型 | 链接 |
|------|------|------|------|------|
| 15:05 | 多AI协作机制启用 | Qoder | 机制启用 | [查看](多AI协作机制启用_20260526_1505.md) |
| 15:01 | 旧协议彻底清理报告 | Qoder | 清理报告 | [查看](旧协议彻底清理报告_20260526.md) |
```

---

## 🎯 实施计划

### 第1天: 基础设施(2小时)
- [ ] 创建`reports/`目录结构
- [ ] 创建报告模板(3个)
- [ ] 创建归档工具`_archive_report.py`
- [ ] 创建索引生成工具
- [ ] 测试归档流程

### 第2天: AI集成(1小时)
- [ ] 更新`_memory_/AGENTS.md`添加归档规则
- [ ] 更新广播链步骤⑤增加归档触发
- [ ] 测试AI自动归档流程
- [ ] 编写使用文档

### 第3天: 历史迁移(可选,2小时)
- [ ] 运行历史迁移脚本
- [ ] 验证迁移完整性
- [ ] 更新总索引
- [ ] 生成迁移报告

---

## 📈 预期效果

### Before(当前)
```
2026-05-26.md (12KB+)
  ├─ 所有内容混在一起
  ├─ 原始文件名丢失
  ├─ 难以检索特定报告
  └─ 历史追溯困难
```

### After(实施后)
```
reports/2026-05-26/
  ├─ INDEX.md (当日索引)
  ├─ 多AI协作机制启用_20260526_1505.md (独立文件,保留原始名称)
  ├─ 旧协议彻底清理报告_20260526.md (独立文件)
  └─ Qclaw挂载测试验证报告_20260526.md (独立文件)

2026-05-26.md (仅保留简要说明+链接)
  ├─ 🤝 多AI协作机制启用 → [详见报告](reports/2026-05-26/...)
  ├─ 🔧 旧协议彻底清理 → [详见报告](reports/2026-05-26/...)
  └─ 📊 Qclaw挂载测试 → [详见报告](reports/2026-05-26/...)
```

### 核心收益
1. ✅ **原始文件名保留**: 每个报告独立存储,名称完整
2. ✅ **结构化归档**: 按日期+类型+作者三维组织
3. ✅ **快速检索**: 通过索引文件快速定位
4. ✅ **历史可追溯**: 支持按主题/时间/作者检索
5. ✅ **日志精简**: 当日日志仅保留摘要,体积减少70%

---

## ⚠️ 风险与对策

### 风险1: AI忘记归档
**对策**: 
- AGENTS.md中明确规则,列为硬规则
- 广播链步骤⑤自动触发归档
- 每日检查未归档报告

### 风险2: 文件名冲突
**对策**:
- 命名规范包含时间戳(HHMM)
- 归档工具自动检测冲突,添加序号

### 风险3: 历史报告迁移失败
**对策**:
- 迁移脚本dry-run模式先测试
- 保留原始日志文件,不删除
- 迁移后人工抽检验证

---

## 📝 决策点

### 需要用户确认
1. **目录名称**: `reports/` vs `archive/reports/` vs `report_archive/`
2. **历史迁移**: 是否迁移过去30天的报告?
3. **自动触发**: 是否启用广播链自动归档钩子?
4. **索引频率**: 每日更新索引 vs 实时追加

### 我的建议
1. ✅ 目录名称: `reports/` (简洁,与memory平级)
2. ✅ 历史迁移: 仅迁移近7天,更早的保持原样
3. ✅ 自动触发: 启用,减少AI负担
4. ✅ 索引频率: 实时追加(归档时自动更新)

---

## 🚀 下一步

1. **用户审批方案** → 确认决策点
2. **执行Phase 1** → 搭建基础设施
3. **执行Phase 2** → AI集成测试
4. **执行Phase 3** → 历史迁移(可选)

**预计总工时**: 3-5小时  
**预计完成**: 2026-05-26 晚间

---

**状态**: 📋 待审批  
**创建者**: Qoder  
**日期**: 2026-05-26 15:10
