# WriteIntent AI验证门控 — 设计实施总结

> **归档时间**: 2026-06-04 19:00
> **重要性**: critical
> **标签**: WriteIntent, 验证门控, 审计链, 反黑箱, AI行为约束
> **摘要**: 基于WriteIntent不可变审计链的AI验证强制门控系统，含GUI实时验证状态显示、闸门守护进程集成、API查询接口

---

## 问题

AI（OpenCode/DeepSeek）频繁出现"未验证即报告完成"的行为模式，重复违反"验证先于报告"铁律。纯指令约束（cfa-instructions.md）被证明无效——AI在对话中承诺遵守，实际行为未改变。

## 设计思路

**机械约束替代行为指令**：不要求AI记住验证，而是创造一个AI无法隐藏的审计轨迹。

WriteIntent是附加式不可变审计日志（链式SHA-256哈希），任何记录写入后不可删除、不可修改。利用这个特性：

1. **验证记录写入WriteIntent** — AI完成任务前必须调用`write_verification()`
2. **不写验证就报告** → WriteIntent链中`task_complete`之前无`verification_check`  → 审计可查
3. **GUI实时显示** — hacking tab文件完整性区域显示"已验證/未驗證"
4. **闸门守护进程巡检** — gate_daemon每30秒检查最近任务验证状态，未验证则写gate.lock

## 实现组件

### 1. WriteIntent 验证方法 (`_write_intent.py`)
- `write_verification(task, check_type, passed, detail)` — 写入验证记录
- `write_task_start(task, files)` — 记录任务开始
- `write_task_complete(task, summary)` — 记录任务完成
- `last_task_verified()` — 检查最近任务是否经过验证

### 2. API 端点 (`_gui_server.py`)
- `GET /api/write-intent/verify-status` — 返回验证状态

### 3. GUI 指示器 (`agent.html`)
- hacking tab > 文件完整性卡片 > "AI验证: 已驗證/未驗證" 标签

### 4. 闸门集成 (`gate_daemon.py`)
- 新增 `verify_ai_verification()` 检查
- daemon_loop 每30秒执行，未验证则 lock_system()
- 违规记录写入 gate_violations.json

### 5. AI指令铁律 (`.opencode/cfa-instructions.md`)
- 报告完成前必须先 write_verification()

## 验证结果

- API: 200 OK, verified=True after writing
- HTML: 9/9 结构检查通过
- WriteIntent: 链式哈希完整，seq=3379 验证记录已写入
- Gate Daemon: verify_ai_verification() 函数已集成

## 已知限制

- GUI需重启后才能看到新的 `/api/write-intent/verify-status` 端点（uvicorn无热重载）
- 指令层面的"必须先验证"铁律依赖AI遵守，机械约束（WriteIntent审计 + 闸门巡检）才是真正的兜底
