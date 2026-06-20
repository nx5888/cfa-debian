# 千问三问送审 — 向量库 cfa_memory 集合修复

## 背景

CFA 有两个向量库集合：
- `documents` — 整篇入库（每文件一条）
- `cfa_memory` — H2 分段入库（每 ## 节一条，预期 30000+ 条）

`documents` 集合已在 v2 修复中通过 BGE 预计算 embeddings 解决。但 `cfa_memory` 集合对应的 `cnx_chroma.py --init` 调用路径未修复，`collection.add()` 不传 embeddings → 触发 ChromaDB 默认 embedding 函数 → SSL 下载 HuggingFace 模型失败 → cfa_memory 永远为 0。

## 修复方案

| 文件 | 改动 | 类型 |
|------|------|------|
| `tools/cnx_chroma.py` | `get_or_create_collection()` 传 `embedding_function=None` | 修复 |
| `tools/cnx_chroma.py` | `import_entries()` 中 BGE 预计算 embeddings → 传参 | 修复 |

## 涟漪效应

| 涟漪 | 影响 |
|------|------|
| embedding 由本地 BGE 计算 | 无网络依赖，SSL 问题彻底消除 |
| `_get_embedding_fn()` 已有 BGE 加载逻辑 | 复用现有函数，不新增依赖 |
| 175 条 vs 30000+ 条 | 175 是当前配置源的实际 H2 段数，非 bug |

请执行 Q1 方案审查、Q2 盲点检测、Q3 风险评估。
