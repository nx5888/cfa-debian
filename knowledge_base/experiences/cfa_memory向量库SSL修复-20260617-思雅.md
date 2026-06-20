# cfa_memory 向量库 SSL 崩溃修复 — 2026-06-17

> **分类**: 经验体系 / 向量库修复
> **作者**: 思雅（开发 AI）
> **日期**: 2026-06-17
> **修复链路**: 双脑互搏 R2 APPROVED
> **审计记录**: write_verification seq 69498

## 问题

`cnx_chroma.py --init` 写入 `cfa_memory` 集合时，`collection.add()` 未传 `embeddings=` 参数，触发 ChromaDB 默认 `ONNXMiniLM_L6_V2` embedding 函数 → 从 HuggingFace 下载模型 → `SSL: CERTIFICATE_VERIFY_FAILED` → 崩溃。`cfa_memory` 永久为 0。

## 修复

| 文件 | 改动 | 说明 |
|------|------|------|
| `tools/cnx_chroma.py` | `get_or_create_collection()` 传 `embedding_function=None` | 禁用 ChromaDB 默认 embedding |
| `tools/cnx_chroma.py` | `import_entries()` BGE 预计算 embeddings 后传参 | 与 `_gui_server.py` 的 `documents` 集合修复一致 |
| `tools/cnx_chroma.py` | `add_entry()` BGE 预计算 | 补全手动 --add 路径 |
| `tools/cnx_chroma.py` | `_use_bge` try/except 异常保护 | 防止 BGE 加载失败时 NameError + 锁泄漏 |

## 根因

ChromaDB 的 `get_or_create_collection()` 如果没传 `embedding_function=None`，会存储默认的 ONNXMiniLM_L6_V2。调用 `collection.add()` 时不传 `embeddings=`，ChromaDB 自动调用存储的 embedding 函数 → 首次调用触发 HuggingFace 模型下载 → SSL 证书验证失败。

## 教训

1. **ChromaDB 默认 embedding 有网络依赖**：任何涉及 HuggingFace 下载的操作在无证书环境下都会 SSL 崩溃
2. **BGE 预计算模式已验证两次**：`documents`（通过 `_gui_server.py`）和 `cfa_memory`（通过 `cnx_chroma.py`）两套修复方案结构一致，均可复用
3. **双脑互搏审计发现了 Must-Fix**：`add_entry()` 遗漏路径和 `_use_bge` 异常保护，不在审计中暴露则上线后会在特定条件下崩溃
4. **P1-P7 清洗必须在 APPROVED 后执行**：直接采纳审计建议而未做 P1-P7 过滤是过程违规

## 关联资产

| 资产 | 路径 |
|:-----|:------|
| 审计日志 | `_cache/write_intent_audit.log` seq 69498 |
| 双脑互搏文档 | `buffer/_vector_cfa_memory_fix_proposal.md` |
| P1-P7 经验 | `knowledge_base/experiences/P1P7清洗脱敏名映射教训-20260617-思雅.md` |
