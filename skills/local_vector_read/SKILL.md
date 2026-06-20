---
name: local_vector_read
description: "📖 本地向量库阅读 — 本地读取全部内容摘要，不发送给大模型，零 token 消耗"
metadata:
  builtin_skill_version: "1.0"
---

# 📖 本地向量库阅读技能 v1（2026-05-18）

## 场景

需要快速浏览大量文档内容，但不消耗 LLM token。

**典型场景**：
- 阅读 REPO WIKI（57 个文档，616 条向量）
- 遍历某个源的全部内容摘要
- 批量检查知识库中有哪些相关内容

## 核心方法

### 方法1：直接查询向量库（推荐）

```bash
# 默认紧凑模式，返回 ID+summary+source（不返回全文）
python D:\workspace\_memory_\tools\_qvec.py "关键词"

# 完整模式，用于复杂任务/Bug修复/debug
python D:\workspace\_memory_\tools\_qvec.py "关键词" --full

# JSON 格式输出
python D:\workspace\_memory_\tools\_qvec.py "关键词" --json

# 按源过滤（如只看 REPO WIKI）
python D:\workspace\_memory_\tools\_qvec.py "关键词" --source rts_repo_wiki
```

**原理**：查询 Chroma 向量库，返回 metadata 中的 summary（摘要），不返回完整 document。

### 方法2：本地脚本遍历（批量阅读）

创建脚本 `list_vectors.py`：

```python
import sys
sys.path.insert(0, r'D:\workspace\_memory_\tools')
from cnx_chroma import get_client, get_or_create_collection

client = get_client()
collection = get_or_create_collection(client)

# 获取全部向量
results = collection.get(include=["metadatas", "documents"])

# 筛选特定源的向量
for meta, doc in zip(results["metadatas"], results["documents"]):
    source = meta.get("source", "")
    if "repo_wiki" in source.lower():  # 改成目标源
        title = meta.get("title", "")[:60]
        section = meta.get("section", "")[:40]
        doc_preview = doc[:200].replace("\n", " ") if doc else ""
        print(f"\n### {title}")
        print(f"**来源**: {source} | **章节**: {section}")
        print(f"**摘要**: {doc_preview}...")
```

### 方法3：保存全部摘要到 MD 文件

```python
# 修改上面的脚本，将输出重定向到 .md 文件
# 然后用任何编辑器阅读
python list_vectors.py > all_summaries.md
```

## 常用查询示例

### 查询 REPO WIKI 全部内容

```bash
python D:\workspace\_memory_\tools\_qvec.py "技术" --n 100 --source rts_repo_wiki --compact
```

### 查询 MEMORY.md 全部内容

```bash
python D:\workspace\_memory_\tools\_qvec.py "经验" --n 50 --source MEMORY --compact
```

### 查询 BOOKMARKS.md

```bash
python D:\workspace\_memory_\tools\_qvec.py "书签" --source BOOKMARKS --compact
```

### 无查询获取全部向量

需要写脚本（方法2），因为 _qvec.py 需要 query 参数。

## 向量库当前状态

- **总向量数**：1010 条
- **向量源分布**：
  - _memory: MEMORY.md (145), BOOKMARKS.md (11), DEVELOP.md (23)
  - skills: 30 个技能 (164条)
  - 项目文档: 开发文档.md, 开发者指南.md, 方案设计.md, 开发文档.md (58条)
  - REPO WIKI: 57 个文档 (616条)

## 工具文件位置

| 文件 | 路径 |
|------|------|
| 向量检索 | `D:\workspace\_memory_\tools\_qvec.py` |
| 向量库管理 | `D:\workspace\_memory_\tools\cnx_chroma.py` |
| 配置 | `D:\workspace\_memory_\_vectorize_config.json` |

## 注意事项

1. **--compact 参数**：只返回 ID + metadata 中的 summary，不返回完整 document（大幅减少输出）
2. **向量化配置**：`--init` 会读取 `_vectorize_config.json`，修改配置后需重新运行
3. **源过滤**：`--source` 参数支持部分匹配，如 `rts_repo_wiki`、`MEMORY`、`BOOKMARKS`

## 快速开始

```bash
# 1. 查看当前向量库状态
python D:\workspace\_memory_\tools\cnx_chroma.py --stats

# 2. 查询特定关键词
python D:\workspace\_memory_\tools\_qvec.py "连接池" --compact

# 3. 批量导出到 MD
python D:\workspace\_memory_\tools\list_vectors.py > output.md
```

## 扩展用法

### 添加新的文档源到向量库

1. 编辑 `D:\workspace\_memory_\_vectorize_config.json`
2. 添加新的 source 条目（参考现有格式）
3. 运行 `python D:\workspace\_memory_\tools\cnx_chroma.py --init`

### 自定义查询脚本

参考 `list_vectors.py` 示例，根据需要修改过滤条件和输出格式。