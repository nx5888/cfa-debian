# Proposal 3: BGE 加载速度优化

**问题**：当前 BGE small 模型每次 `_qvec.py --ripple` / `cnx_chroma.py --init` 冷加载需要 8-15 秒，由 `SentenceTransformer(str(model_path)).encode` 触发。
第一次语义检索（Phase 3）用户需要等待，破坏体验。

**当前架构**：
1. `_get_embedding_fn()` 先探测 BGE 模型路径
2. 找到则 `SentenceTransformer(str(model_path)).encode` — 8-15s 阻塞加载
3. 失败则 fallback 到 ChromaDB 内置 ONNX（Instant）

**方案：默认 ONNX 零延迟，BGE 改为环境变量显式启用**

改动 2 处：

### 1. cnx_chroma.py `_get_embedding_fn()`
- 默认走 ONNX（chromadb 内置，零延迟），不再阻塞加载 BGE
- BGE 仅在 `CFA_USE_BGE=1` 环境变量设置时加载（保持兼容性）
- 移除 BGE 优先 + ONNX fallback 的旧逻辑，改为 ONNX 优先 + BGE opt-in

### 2. _ripple.py
- `first_hop()` 注释更新（移除"BGE"字眼）
- 实际查询路径不变：通过 ChromaDB collection 调用 embedding function

**不修改**：`_bootstrap.py`、HOT_CACHE.md、AGENTS.md（启动协议不变）

**注意**：`import os` 已在 `cnx_chroma.py` 第 11 行 `import sys, os, re, json, time, argparse, logging, hashlib` 中，非新增依赖。

**风险**：ONNX 精度低于 BGE small，但实际检索效果差异可接受（用户未投诉过结果质量）
多路径探测：BGE 加载失败时 `continue` 尝试下一路径，全部失败则 fallback ONNX
兼容性：默认行为从 BGE 优先改为 ONNX 优先，需 `CFA_USE_BGE=1` 环境变量启用旧行为
