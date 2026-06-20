# L2 会话上下文快照 — 当前焦点

> 由 cfamonitor --auto 步骤 1.6 自动生成，每次挂载刷新
> 不修改任何永久文件，会话结束后可忽略

---

## 🔔 G-E7 知识归档执法提醒

> **G-E7 知识归档执法 — REMIND**
> 
> 🔔 **状态**: remind | **未归档文件**: 2个
> **详情**: 知识库文件已变更但未走完归档流程 (2个文件变更/135个实质更新)
> **要求**: 请立即将改动文件归档到knowledge_base/并更新INDEX.md
> **时间**: 2026-06-19 20:09:24

---

## 当前模式

- 执行模式: **MANDATORY_GATE**
- 挂载时间: 2026-06-19T20:09:38.232519
- 模型: unknown-model

## 已知问题

- [待处理] **CLOSE_WAIT**: Port 8899: 10 CLOSE_WAIT 连接，可能 socket 泄漏
- [待处理] **RTS_PARSE_ERROR**: RTS 信号解析错误: 2 条（含无效方向 BAD 等）

## 当前会话规则

- MG模式下功能变更须用户同意或提出——AI主动发现优化点并建议，但未经批准不得自行修改(如缓存命中率标签/算法)
- 修复后必须用Playwright+API双重验证，确认无JS错误+功能正常，严禁未验证直接报告
- 含中文文件禁止用Edit工具读写，必须用Python脚本(subprocess+git show或直接open)操作，防止UTF-8编码损坏
- 优先通过向量库(cfa_memory/documents collection)查询已有知识，而非全文grep
- 缓冲区文件仅当前会话有效，有价值的内容通过归档API写入knowledge_base/
- 每次发现新系统知识后更新 session_context.json 的 discovered_context
- 会话结束时清理 buffer/ 目录中无价值的临时文件
- 自动裁剪: discovered_context 最多15条、仅保留7天内高置信度条目，防轻量模型过载
- 手动构建上下文快照: python cfamonitor.py --上下文快照 或 python _build_session_context.py --auto
- 技能库有playwright_browser/Umi-OCR，GUI验证优先用视觉测试而非纯API检查

---
*L2 缓存，每次挂载自动刷新，无需手工维护*
