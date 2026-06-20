# CFA-GUI知识资产归档集成指南

**创建时间**: 2026-05-26 15:25  
**版本**: v1.0  

---

## 📋 集成概述

将知识资产自动落盘归档功能集成到CFA-GUI,提供可视化配置界面,让用户可以:
- ✅ 控制归档总开关
- ✅ 选择需要归档的文档类型(11大分类)
- ✅ 自定义自动落盘关键词
- ✅ 查看归档统计和日志
- ✅ 执行测试/迁移/重建索引等操作

---

## 📐 架构设计

### 前端页面
**文件**: `dist/gui/tab-knowledge-archive.html` (874行)

**功能模块**:
1. **归档统计** - 总归档数/今日归档/已用分类/成功率
2. **归档控制** - 总开关/广播链触发/元数据校验
3. **分类控制** - 9个分类的启用/禁用(全选/取消全选)
4. **关键词自定义** - 9类关键词的自定义配置
5. **高级设置** - 归档路径/文件名格式/最小长度/保留原文件/自动索引
6. **归档日志** - 实时日志查看/刷新/清空/导出
7. **快捷操作** - 测试归档/迁移历史/重建索引/查看归档库

### 后端API
**文件**: `tools/_gui_knowledge_archive.py` (432行)

**API端点**:
| 端点 | 方法 | 功能 |
|------|------|------|
| `/api/knowledge-archive/config` | GET | 获取归档配置 |
| `/api/knowledge-archive/config` | POST | 更新归档配置 |
| `/api/knowledge-archive/stats` | GET | 获取归档统计 |
| `/api/knowledge-archive/logs` | GET | 获取归档日志 |
| `/api/knowledge-archive/test` | POST | 测试归档功能 |
| `/api/knowledge-archive/migrate` | POST | 迁移历史文档 |
| `/api/knowledge-archive/rebuild-index` | POST | 重建索引 |
| `/api/knowledge-archive/detect` | POST | 检测文档并自动归档 |

---

## 🔧 集成步骤

### 步骤1: 注册API蓝图

编辑 `_gui_server.py`,在应用初始化后注册蓝图:

```python
# _gui_server.py (约L50)
from _gui_knowledge_archive import register_knowledge_archive

# 在 create_app() 函数中
def create_app():
    app = Flask(__name__)
    
    # ... 其他蓝图注册 ...
    
    # 注册知识资产归档API
    register_knowledge_archive(app)
    
    return app
```

### 步骤2: 添加TAB到config.html

编辑 `dist/gui/config.html`,在TAB标签头添加按钮:

```html
<!-- 在 tab-header 中添加 (约L305后) -->
<button class="tab-btn" onclick="switchTab('knowledge-archive', event)">知识资产</button>
```

添加TAB内容容器:

```html
<!-- 在 tabs 容器末尾添加 -->
<div id="tab-knowledge-archive" class="tab-content">
    <iframe src="tab-knowledge-archive.html" 
            style="width: 100%; height: 100vh; border: none;"
            onload="this.style.height = (this.contentWindow.document.body.scrollHeight + 50) + 'px';">
    </iframe>
</div>
```

### 步骤3: 更新配置默认值

编辑 `tools/config/defaults.json`,添加知识资产归档默认配置:

```json
{
  "knowledge_archive": {
    "enable_auto_archive": true,
    "enable_broadcast_trigger": true,
    "enable_metadata_check": true,
    "categories": {
      "designs": true,
      "plans": true,
      "solutions": true,
      "summaries": true,
      "reports": true,
      "experiences": true,
      "documents": true,
      "analyses": true,
      "instances": true
    },
    "keywords": {
      "designs": "设计,架构,方案,结构,模块",
      "plans": "规划,计划,路线,演进,roadmap",
      "solutions": "方案,解决,修复,优化,改进",
      "summaries": "总结,回顾,汇总,盘点,overview",
      "reports": "报告,测试,验证,审查,review",
      "experiences": "经验,教训,踩坑,实践,最佳实践,trap,pitfall",
      "documents": "说明,文档,指南,tutorial,API,使用",
      "analyses": "分析,对比,比较,评估,analysis",
      "instances": "实例,测试,运行,挂载,mount"
    },
    "archive_path": "_memory_/knowledge_base",
    "filename_format": "{title}_{YYYYMMDD}_{HHMM}.md",
    "min_doc_length": 100,
    "keep_original": true,
    "auto_index": true
  }
}
```

---

## 🎯 用户使用流程

### 1. 首次使用
1. 打开CFA-GUI → 配置中心 → **知识资产** TAB
2. 查看默认配置(已全部启用)
3. 点击**测试归档**按钮验证功能
4. 查看归档日志确认成功

### 2. 自定义关键词
1. 滚动到**自动落盘关键词自定义**区域
2. 修改各类别的关键词(逗号分隔)
3. 点击**保存关键词**按钮
4. 系统自动检测文档中的关键词并归档

### 3. 控制归档范围
1. 在**归档分类控制**区域勾选需要的分类
2. 或使用**全选/取消全选**快速操作
3. 配置立即生效

### 4. 查看归档统计
1. 顶部统计卡片实时显示:
   - 总归档数
   - 今日归档
   - 已用分类数
   - 成功率
2. 点击**刷新日志**查看详细操作记录

### 5. 迁移历史文档
1. 点击**迁移历史文档**按钮
2. 系统扫描近7天日志
3. 提取符合关键词的文档并归档
4. 显示迁移结果

---

## 📊 配置文件

### 配置文件位置
`_memory_/config/knowledge_archive_config.json`

### 配置结构
```json
{
  "enable_auto_archive": true,          // 总开关
  "enable_broadcast_trigger": true,     // 广播链触发
  "enable_metadata_check": true,        // 元数据校验
  "categories": { ... },                // 分类启用状态
  "keywords": { ... },                  // 关键词配置
  "archive_path": "_memory_/knowledge_base",  // 归档路径
  "filename_format": "{title}_{YYYYMMDD}_{HHMM}.md",  // 文件名格式
  "min_doc_length": 100,                // 最小文档长度
  "keep_original": true,                // 保留原始文件
  "auto_index": true                    // 自动生成索引
}
```

---

## 🔍 广播链集成

### 自动触发机制

修改 `_auto_index.py` 或广播链步骤⑤,添加归档检测:

```python
# _auto_index.py (修改)
import requests

def on_file_changed(file_path, content):
    """文件变更钩子"""
    # 原有的向量化逻辑...
    
    # 新增: 知识资产归档检测
    try:
        response = requests.post(
            'http://localhost:5000/api/knowledge-archive/detect',
            json={
                'file_path': str(file_path),
                'content': content
            },
            timeout=5
        )
        result = response.json()
        if result.get('archived'):
            print(f"✅ 已自动归档: {result['file']}")
    except Exception as e:
        print(f"⚠️ 归档检测失败: {e}")
```

---

## 📝 AGENTS.md集成

在 `_memory_/AGENTS.md` 中添加归档规则说明:

```markdown
## 📚 知识资产归档规则

### 自动归档
完成以下工作后,系统将**自动检测并归档**:

| 分类 | 触发关键词 | 归档目录 |
|------|-----------|---------|
| 设计 | 设计,架构,方案,结构,模块 | `knowledge_base/designs/` |
| 规划 | 规划,计划,路线,演进,roadmap | `knowledge_base/plans/` |
| 方案 | 方案,解决,修复,优化,改进 | `knowledge_base/solutions/` |
| 总结 | 总结,回顾,汇总,盘点,overview | `knowledge_base/summaries/` |
| 报告 | 报告,测试,验证,审查,review | `knowledge_base/reports/` |
| 经验/教训 | 经验,教训,踩坑,实践,最佳实践 | `knowledge_base/experiences/` |
| 开发文档 | 说明,文档,指南,tutorial,API | `knowledge_base/documents/` |
| 分析 | 分析,对比,比较,评估,analysis | `knowledge_base/analyses/` |
| 实例 | 实例,测试,运行,挂载,mount | `knowledge_base/instances/` |

### 手动归档
如需手动归档,运行:
```bash
python _memory_/tools/_archive_knowledge.py --file "文档.md"
```

### 配置管理
打开CFA-GUI → 配置中心 → **知识资产** TAB,可自定义:
- 归档开关
- 分类启用
- 关键词配置
- 高级设置
```

---

## ✅ 验收标准

### 功能验收
- [ ] GUI页面正常显示,无报错
- [ ] 配置保存/加载正常
- [ ] 测试归档功能成功
- [ ] 统计数据显示正确
- [ ] 日志记录完整
- [ ] 关键词自定义生效
- [ ] 分类控制生效
- [ ] 广播链自动触发正常

### 性能验收
- [ ] 页面加载 < 2秒
- [ ] 配置保存 < 1秒
- [ ] 归档检测 < 3秒
- [ ] 统计查询 < 1秒

### 兼容性验收
- [ ] 与现有TAB无冲突
- [ ] 与向量化系统兼容
- [ ] 与FCG循环兼容
- [ ] 与并发控制兼容

---

## 🚀 下一步

1. **集成到config.html** - 添加TAB按钮和内容容器
2. **注册API蓝图** - 在_gui_server.py中注册
3. **测试完整流程** - 从GUI配置到自动归档
4. **更新AGENTS.md** - 添加归档规则说明
5. **用户培训** - 编写使用文档

---

**状态**: 📋 待集成  
**预计完成**: 2026-05-26 17:00
