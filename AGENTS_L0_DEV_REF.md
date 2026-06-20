# CFA 开发参考手册

## 一、向量库使用

> ChromaDB 向量库，集合：`cfa_memory`/`documents`/`cfa_signals`

**CLI**：`python cnx_chroma.py --init`（增量）`--reset`（重建）`--query "xxx"` `--stats` `--list-sources` `--update-source <ID>`

**Python API**：
```python
from cnx_chroma import get_client, get_or_create_collection, add_entry, safe_count
col = get_or_create_collection(get_client())
cnt = safe_count(col)     # 索引损坏返回0不崩
col.query(query_texts=["关键词"], n_results=5)
```

**涟漪检索（推荐）**：`_ripple.py` — 两跳检索（向量→实体→关键词→合并排序）

**数据源**：`_vectorize_config.json` `sources[]`，parser 类型：`memory_entries`/`bookmark_entries`/`section_h2`/`file`

**批量索引**：API `POST /api/vector/index-all/start`（后台异步），前端"索引全部"按钮触发

**自动同步**：懒同步 10min 定时 `_lazy_sync.py` + 文档同步 `_sync_documents.py` + 索引同步 `_auto_index.py --sync`

**排障**：
- hnsw 损坏 → `safe_count()` / `--reset`
- ONNX 首次慢 / SSL 失败 → 设环境变量 `CFA_USE_BGE=1`（使用本地 BGE 模型，规避远程下载）
- exit code 1 → 看 stderr（已 2000 字符截断）
