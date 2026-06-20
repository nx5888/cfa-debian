# AGENTS_L0_DEV 参考手册（按需读取，非自动加载）

## 一、向量库使用

> ChromaDB 向量库，集合：cfa_memory/documents/cfa_signals

**CLI**：
`
python cnx_chroma.py --init      # 增量重建
python cnx_chroma.py --reset     # 全量重建
python cnx_chroma.py --query "xxx"
python cnx_chroma.py --stats
python cnx_chroma.py --list-sources
`

**Python API（注意：cfa_memory 是 BGE-512 维，必须用专用查询）**：
`python
# 写入用标准 API
from cnx_chroma import get_client, get_or_create_collection, add_entry, safe_count
col = get_or_create_collection(get_client())

# 查询必须用 cnx_chroma.query()（自动 BGE 向量化）
from cnx_chroma import query as vec_query
r = vec_query(col, "关键词", n_results=5)

# 禁用 col.query(query_texts=...) -- 维度不匹配
`

**涟漪检索（推荐）**：_ripple.py -- 两跳检索（向量 -> 实体 -> 关键词 -> 合并排序）

**自动同步**：懒同步 10min _lazy_sync.py + 文档同步 _sync_documents.py + 索引同步 _auto_index.py --sync

**排障**：HNSW 损坏 -> safe_count()/--reset；ONNX 首次慢 -> 设 CFA_USE_BGE=1；exit code 1 -> 看 stderr

---

## 二、千问三问送审技能

> 将技术方案送审到 DeepSeek V4 Pro / Qwen3.7-Max，执行三问审计。

**API 端点**：127.0.0.1:8080，模型 Qwen3.7-Max

**调用**：
`python
from skills.qwen_api.qwen_audit import send_to_audit
result = send_to_audit(scheme_file="方案.md", output_file="审计报告.md")
`

**审计三问**：Q1 架构风险 -> Q2 遗漏盲点 -> Q3 最终验证（批准/有条件/拒绝）

**最佳实践**：送审前自查 6 项清单；正常需 2-3 轮审计；API 超时可在源码改 timeout

---

## 三、CFA 四大铁律

1. **依赖自举**：必须用 deps_tools/python/python.exe 执行所有 Python 脚本
2. **可迁移性**：记忆与 Agent 架构解耦，不绑定特定框架
3. **协议统一**：仅 AGENTS.md 为有效启动协议
4. **记忆完整性**：所有 AI 知识产出自动归档到 knowledge_base/，禁止流失

铁律不可豁免。唯一例外：灾难恢复 + 3Agent 决策 + 用户授权 + 归档记录。

---

## 四、P1-P7 流程协议参考

| 阶段 | 产出 |
|------|------|
| P1 现象确认 | 问题描述 + 影响范围 |
| P2 路径验证 | 文件路径 + 行号 |
| P3 代码审查 | 现有逻辑说明 |
| P4 假设建立 | 方案描述 |
| P5 假设验证 | 依赖兼容 + 不改坏别处 |
| P6 最小改动 | 实际改动 |
| P7 验证落盘 | 测试结果 + 经验归档 |

**关键**：必须顺序执行。每阶段用户确认。P7 必须知识落盘更新 INDEX.md。紧急修复可加速不可省略 P1/P7。
