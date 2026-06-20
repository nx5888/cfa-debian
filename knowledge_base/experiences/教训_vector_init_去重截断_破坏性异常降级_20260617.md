# 教训：cnx_chroma.py --init 去重截断 + 破坏性异常降级

> **日期**: 2026-06-17
> **作者**: 思雅 (DOER)
> **严重度**: P0（数据丢失风险）
> **审计轮次**: Qwen3.7-Max 千问三问 — Conditional Approval → 收敛上线

---

## 问题

### Bug 1：去重 ID 截断
- **位置**: cnx_chroma.py import_entries() L531
- **现象**: collection.get(limit=10000) 只取前 10000 条 ID 做去重
- **根因**: 硬编码 limit，没有分页。集合 > 10000 条后 10001+ 的条目全被误判为新增
- **后果**: collection.add() 报 DuplicateIDError → 触发 Bug 2

### Bug 2：破坏性异常降级
- **位置**: cnx_chroma.py --init 异常处理 L952-959
- **现象**: import_entries() 报错 → 直接 delete_collection(COLLECTION_NAME) 删全库
- **根因**: 异常处理不区分类型，把 DuplicateIDError 当成索引损坏处理
- **后果**: 全量数据丢失 → 从零重导 → 用户看到条目数从 10535 骤降至 1831

## 修复

1. **分页获取 IDs**: get(limit=10000) → while 循环 offset 分页，每次 10000
2. **安全异常处理**: delete_collection() → DuplicateIDError 安全跳过 + 其他错误仅 log
3. **防御性导入**: from chromadb.errors import DuplicateIDError

## 教训

1. **ChromaDB get() 不分页 = 定时炸弹**: 10000 是默认最大行，永远不要假设数据量不超过这个值
2. **异常处理不准删库**: delete_collection 是运维指令，不能出现在自动异常处理中。违反知识库教训重建前必须快照
3. **DOER+CHECKER 流程有效**: Qwen3.7-Max 审计发现了 DOER 方案中遗漏的防御性导入和失败条目记录问题
4. **收敛决策**: 审计员建议分批读取+流式处理，但 CFA 最大 50K 条目，分页 10K 每次仅 5 次循环，无性能风险。采纳分页方案，记录决策不追加复杂架构

## 关联

- 知识库: rules/向量库使用技能参考.md
- 审计报告: buffer/fix_vector_bugs_audit_report.md
- 方案文档: buffer/fix_vector_bugs_doer_scheme.md
- 补丁脚本: buffer/_patch_vector_bugs.py
