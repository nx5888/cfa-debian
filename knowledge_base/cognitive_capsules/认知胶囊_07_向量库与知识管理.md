# 认知胶囊 07：向量库与知识管理

> **源文件**: CFA知识工程体系设计, 共生体高效协作典范
> **蒸馏时间**: 2026-06-01

---

## 一、向量库架构

```
ChromaDB (持久化): _memory_/vector_db/chroma.sqlite3
          ↕
_chroma_concurrent.py (读写锁封装)
          ↕
cnx_chroma.py (配置驱动: 初始化/查询/统计/按源更新)
```

**集合**：
- `cfa_memory`（文档向量，主检索集合）
- `documents`（文件级向量）
- `cfa_signals`（信号模式向量）

**嵌入模型**：ChromaDB 内置 ONNX（默认）/ BGE-small-zh-v1.5（CFA_USE_BGE=1）

## 二、涟漪检索（Ripple v2）

两跳检索：
1. **第一跳**：向量搜索 Top-N（BGE 中文嵌入）
2. **实体提取**：LLM/规则双通道提取核心实体
3. **第二跳**：实体关键词 + metadata 过滤搜索
4. **合并去重** → 置信度排序 → 输出

关键参数：n=5, min_score=0.3，结果缓存 300 秒（QueryCache，LFU 淘汰）

## 三、知识资产归档

### 12 种分类
designs, plans, reports, analyses, experiences, guides, rules, decisions, documents, archives, manuals, instances

### 归档流程
```
AI 产出 → /api/knowledge-archive/detect API → 自动分类 + 命名 + 保存
    → 写入 knowledge_base/ 对应目录
    → 更新 INDEX.md
    → 写入 ChromaDB（向量化）
```

## 四、关联索引

`_cache/ASSOCIATIVE_INDEX.json` 存储实体→文档 ID 映射，作为向量检索的快速前置路径。
在涟漪检索中：先查关联索引命中（score=1.0），命中直接返回，未命中走向量搜索。

## 五、知识库当前状态

- 总计 112 文件（不含 export 原始数据）
- INDEX.md 已从 32 修正为 112
- 待改进：需要知识衰减机制（识别过时信息、合并重复、降低低价值权重）
