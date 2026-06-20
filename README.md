# CFA — 认知操作系统

## 新 AI 首次挂载

**第一步：检查对话继承**
```
GET /api/status/conversation
├── handoff.has_content == true → 读 buffer/CONTEXT_HANDOFF.md
└── 无 handoff → 正常启动
```

**第二步：加载上下文**
```
AGENTS.md → AGENTS_L0_DEV.md（~70行，开发启动协议）→ buffer/L2_DEV_TASK.md（任务进度）
```

**第三步：获取动态数量**
```
GET /api/status/counts → 实时工具/知识库/启动token统计
```

## 关键文件

| 文件 | 作用 |
|------|------|
| `AGENTS_L0_DEV.md` | 开发启动协议（7步任务循环 + 代码安全闸门） |
| `buffer/CONTEXT_HANDOFF.md` | 跨对话经验手递交桥 |
| `buffer/L2_DEV_TASK.md` | 当前任务进度 |
| `tools/_conversation_lifetime.py` | 盘古管理：对话年龄 + 手递交桥 |
| `tools/_code_validation.py` | 符号级代码验证（AST导入/下游断裂） |
| `knowledge_base/INDEX.md` | 知识资产总索引（实时数量见API） |
| `HOT_CACHE.md` | 核心铁律（按需读） |

## 编码铁律
- Python：`deps_tools/python/python.exe`，禁止 `pip install`
- 中文文件：`_cfa_write.py`，**禁用 Edit 工具**
- 每改 .py：py_compile → _code_validation → G-E7 归档
- 手递交桥：发现坑/做决策时写入 `CONTEXT_HANDOFF.md`

## 编码规范
- **类型注解**：所有函数必须带类型签名
- **异步**：I/O 操作用 async/await
- **异常**：禁止裸 except。JS 端同样禁止空 `catch(e) {}`
- **依赖**：禁止 pip install，用 `_deps_check.py --fix` 管理
- **完整铁律**见 `HOT_CACHE.md`（🔴永久区块，按需读）

---

## 一、向量库使用

> ChromaDB 向量库，集合 `cfa_memory`（33852条）/ `documents` / `cfa_signals`  
> **⚠ 集合使用 BGE-small-zh 512 维中文向量，查询必须用 `cnx_chroma.query()`，禁用 `col.query(query_texts=...)`（维度不匹配）**

**环境变量**：`CFA_USE_BGE=1`（必须设，否则 fallback 到关键词匹配）

**CLI**：
```bash
set CFA_USE_BGE=1
python tools/cnx_chroma.py --query "搜索内容"
python tools/cnx_chroma.py --init          # 重建索引
python tools/cnx_chroma.py --stats
```

**Python API（正确方式）**：
```python
from cnx_chroma import get_client, query
col = get_client().get_collection("cfa_memory")
r = query(col, "关键词", n_results=5)   # 自动用 BGE 512 维查询
# ✅ 正确：query_embeddings=BGE_vector，与集合维度一致
```

**Python API（错误方式——维度不匹配，禁用）**：
```python
col.query(query_texts=["关键词"], n_results=5)
# ❌ Chroma 默认用 MiniLM 384 维英文模型，集合是 BGE 512 维 → 报错
```

**兜底**：BGE 不可用时 `cnx_chroma.query()` 自动降级到关键词匹配。

**涟漪检索**：`_ripple.py` — 两跳检索（向量→实体→关键词→合并排序）

**批量索引**：API `POST /api/vector/index-all/start`，前端"索引全部"

**自动同步**：懒同步10min `_lazy_sync.py` + `_sync_documents.py` + `_auto_index.py --sync`

**排障**：
- HNSW 损坏 → `--init` 重建
- BGE 模型不存在 → 检查 `deps_tools/models/bge-small-zh-v1.5/`
- 查询报维度错误 → 用了 `col.query(query_texts=...)`，改为 `cnx_chroma.query()`
