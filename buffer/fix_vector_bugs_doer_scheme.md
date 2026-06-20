# Bug 修复：向量库 import_entries 去重截断 + 破坏性异常降级

> **日期**: 2026-06-17
> **作者**: 思雅 (DOER)
> **关联**: 向量库 --init 超时 / 条目数波动 / 源覆盖率不足

---

## 目标

修复 cnx_chroma.py 中 2 个 P0 级 Bug，消除 --init 运行时条目数异常波动和重复导入问题。不改 scope，不添加新功能。

## 根因分析

### Bug 1：去重 ID 截断（L531）

import_entries() → collection.get(limit=10000) ← 只取前 10000 条 ID
10001+ 条目被误判为新增 → collection.add() 报 DuplicateIDError

类型: 代码 bug — get() limit 硬编码，未分页
影响: 集合 > 10000 条后每次 --init 都会触发重复导入

### Bug 2：破坏性异常降级（L952-959）

import_entries() 报错 → except → delete_collection(COLLECTION_NAME) ← 炸库！
从零重建 → 全部重导入 → 耗时 25+ 分钟

类型: 代码 bug — 异常处理不分类型，直接删全库
影响: 违反知识库教训删除前必须快照；用户看到条目数从 10535 骤降至 1831

### 知识库前置审查

已检索 knowledge_base/:
- rules/向量库使用技能参考.md — 确认 --init 是增量模式，不应删数据
- plans/P3-P5综合维修计划V5.md L237 — 明确教训：删除 collection 前必须快照备份
- 本次修改不触犯已有禁止条款

## 改动清单

| 文件 | 变更 | 类型 |
|------|------|------|
| tools/cnx_chroma.py | L529-534: get(limit=10000) 改为分页循环获取全部 IDs | 修复 |
| tools/cnx_chroma.py | L952-959: delete_collection() 改为 DuplicateIDError 安全跳过 + 其他错误仅 log | 修复 |
| tools/cnx_chroma.py | 新增 from chromadb.errors import DuplicateIDError | 导入 |

## 验证计划

- [x] 语法: python -m py_compile tools/cnx_chroma.py
- [x] 符号: python tools/_code_validation.py tools/cnx_chroma.py
- [x] 运行: python tools/cnx_chroma.py --stats 验证仍可正常查询
- [x] 回归: 验证集合条目数不异常下降
