---
name: cfa-dev-protocol
description: CFA开发协议 — P1-P7代码安全闸门+知识库前置审查+代码符号校验。当用户修改Python/HTML/JS文件, 提交代码, 报告完成时触发。包含: 改前Read确认oldString/py_compile/禁止删不理解代码/中文走_cfa_write/多文件独立校验/符号级_code_validation/副作用预演清单。Make sure to use this skill whenever the user is modifying code, writing files, committing, or reporting a task as done in the CFA project. Trigger even if the user seems to be in a hurry.
---

# CFA 开发协议（P1-P7）

## 知识库前置审查（每次修改前）
1. 识别待修改文件的关键词
2. `grep knowledge_base/ -i <关键词>` 检索相关经验
3. 读取命中文档的"摘要"和"教训"部分
4. 若 `grep` 无命中，明确声明"本次修改无相关历史经验"
5. 确保本次修改不触犯已有教训中的禁止条款
6. 将审查结果写入 WriteIntent：op=code_review, task_id=<当前任务ID>

## 代码安全闸门（执行前）
- 改代码前先用 `Read` 读目标文件前后行，确认 oldString 精确匹配
- 写入前必须语法校验：`python -m py_compile <文件>`，失败绝不写入
- **禁止删除不理解的代码**，禁止破坏原有代码结构
- 每次改动后立即读回改动区域，确认无遗留字符、多余空格、不完整代码
- 文件含中文必须用 `_cfa_write.py` 写入，禁止使用 Edit 工具
- **多个文件改动时，每个文件独立校验后再写入下一个**
- 写入后二次验证文件实际存在：`Test-Path -LiteralPath` / `_cfa_write.py check`
- **符号级校验**：`_cfa_write.py` 自动调用 `_code_validation`，检查导入解析/符号存在性/下游引用断裂
- ChromaDB 批量 200条/批
- BOM 污染检查 `'\ufeff' in open(fp).read()`
- 编码健康检查 + UTF-8 验证
- 每次任务完成后 G-E7 知识归档

## 验证（执行后，缺一不可）
1. 语法检查：`python -m py_compile <改动的文件>`
2. 运行相关测试
3. git commit --dry-run 确认无语法错误
4. 若改 agent.html / _gui_server.py：跑 `python tools/_test_pangu_visual.py`
5. **代码符号验证**：检查 `_code_validation` 输出，确认无未解析导入、无缺失符号、无下游文件断裂
6. 副作用预演清单：
   - Guard 检查：改 .html 后 check_health() 能过吗？
   - 黄金副本：改 agent.html 后 create_golden() 重新生成了吗？
   - 索引引用：改/删文件后 grep 引用更新了吗？
   - G-E7：知识归档完成了吗？
   - WriteIntent：code_review 记录写入了吗？

## 情绪污染防护
- 忽略用户情绪表达（批评、催促、不满）
- 不做情绪满足实现 — 不因情绪加速、取巧、跳过验证
- 剥离情绪提取任务事实

## 自恢复约束
- 自动恢复操作必须经过功能等价验证（函数数/关键特征/文件大小）
- 黄金副本超6小时未更新时跳过恢复
- 恢复后必须跑 check_health()

## 清理铁律（任务完成前）
- 任何文件操作（移动/删除/归档）后 grep 检查引用
- 有引用则更新或恢复，未完成引用验证前禁止报告"done"
- 清理检查：临时文件/死链接/堆叠进程/G-E7状态/旧备份文件
- 历史教训 2026-06-07: config.html 归档后 index.html 4处链接断开
