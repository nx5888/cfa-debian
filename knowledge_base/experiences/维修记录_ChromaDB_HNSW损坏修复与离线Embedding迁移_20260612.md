# 维修记录：ChromaDB HNSW 索引损坏修复 + 离线 Embedding 迁移

**日期**：2026-06-12
**涉及文件**：
- _memory_/tools/cnx_chroma.py
- _memory_/tools/_gui_server.py
- _memory_/DEVELOP.md

## 问题背景

### 1. HNSW 索引损坏
ChromaDB 的 cfa_memory 集合在多次进程强杀（0xFFFFFFFF）后，HNSW 索引的 segment 文件损坏。
具体表现：collection.count() 抛出 Error constructing hnsw segment reader: Error loading hnsw index。
根因：ChromaDB 写入过程中进程被终止，HNSW 的 data_level0.bin / link_lists.bin 与 SQLite 元数据不一致。

### 2. ONNX 模型下载失败
原厂 DefaultEmbeddingFunction 使用 ONNX MiniLM-L6-v2，模型从 AWS S3 下载。
中国大陆网络限制：AWS S3 不可达、HuggingFace 不可达、Google 不可达。
导致冷启动时 httpx.ConnectError: [SSL: CERTIFICATE_VERIFY_FAILED]，进程崩溃。

### 3. 跨语言语义检索失效
临时替换方案（sklearn HashingVectorizer char_wb）虽然零网络依赖，但：
- 纯字符匹配，无语义理解
- 中文与英文之间 cos=0（如 crash vs 崩溃）
- 失去跨语言检索能力

## 修复方案

### HNSW 修复（2026-06-12）
1. 删除损坏的 cfa_memory 集合（SQLite 元数据 + segment .bin 文件）
2. 重建空集合，确认 collection.count() 返回 0 不再崩溃
3. 全量重新导入

### Embedding 后端迁移（三次迭代）

**第一次：hash char_wb（临时）**
`python
sklearn.feature_extraction.text.HashingVectorizer(
    n_features=1024, analyzer='char_wb',
    ngram_range=(2, 4), norm='l2')
`
- monkey-patch DefaultEmbeddingFunction.__call__
- 零网络依赖，永远不崩溃
- 但中文/英文跨语言 cos=0

**第二次：transformers + torch（最终方案）**
- 使用 sentence-transformers/all-MiniLM-L6-v2（同原厂 ONNX 同一模型）
- 下载源改为 hf-mirror.com（中国大陆可达）
- 首次 ~90MB 下载，之后完全离线缓存
- 相同模型架构，相同语义精度

### Cosine 距离空间
- 集合 metadata 设为 hnsw:space = cosine
- 替代默认 L2 距离
- 嵌入向量做 L2 归一化，cosine 距离与语义相似度一致

## 关键技术决策

| 决策 | 选型 | 理由 |
|------|------|------|
| 推理后端 | transformers + torch | 与 ONNX 同一模型，hf-mirror 可达，缓存后离线 |
| 嵌入注册方式 | monkey-patch DefaultEmbeddingFunction | ChromaDB 不持久化自定义 EF，打开集合永远回退默认 |
| 距离空间 | cosine | 归一化向量语义匹配正确 |
| 下载源 | hf-mirror.com | 中国大陆 CDN 可达，已验证 200ms |

## 效果验证

- cfa_memory：198 条，语义嵌入，cosine 空间
- 跨语言查询 crash fix memory leak ZMQ → 中文 GUI 稳定性修复（score=0.49）
- 查询耗时 ~200ms（含 transformer 推理）
- 模型缓存后零网络依赖

## 配置变更

DEVELOP.md 3.1 节已更新为 v3.1：
- 推理后端从 ONNX/BGE 改为 Transformer
- 新增 monkey-patch 机制说明
- 新增 cosine 距离空间说明
- 新增 --source-list 参数
- 移除 BGE 相关内容
