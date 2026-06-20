# 对话寿命修复 + FCG 健康分 Fallback 经验 — 从残废版到正版

> **分类**: experiences  
> **日期**: 2026-06-15~2026-06-16  
> **来源**: CFA 意识流操作系统 — 六项补充任务中的 Task 1 & Task 6(part)  
> **关键词**: 对话寿命, 残废版移植, PID 追踪, last_run.json 回退, FCG  
> **INDEX.md 条目**: 待更新

---

## 背景

2026-06-13 的 36GB 内存崩溃后，旧版 cfa_agent（残废版）中有一套"对话寿命追踪"机制（`_conversation_lifetime.py`），但在 v2.3 重建时被剥离。当前 session 的任务要求：

- **Task 1**: FCG 健康分在 `fcg_state.json` 不存在时，回退到 `last_run.json`
- **Task 6(part)**: 对话寿命从残废版移植 PID 追踪 + 关闭检测

---

## 经验 1：从残废版移植的黄金流程

### 正确做法

```
① 阅读残废版代码 → 识别可复用机制
② 理解原设计意图（不是逐行复制）
③ 找到当前版中对应的插入点
④ 适配当前版的变量名/函数名/API
⑤ 保留对旧版作者的 credit（注释说明来源）
```

### 对话寿命修复核心修改（`_conversation_lifetime.py`）

```python
# 新增函数（移植自残废版）:
_parse_agent_pid()        # 读取 PID 文件 → 判断进程是否变了
_is_conversation_closed() # 检测时间线中的「| 关闭 |」标记
_write_birth_record()     # 写入出生记录（含 PID）

# 修改函数:
init_conversation()       # 检测已关闭 → 自动重置出生记录
close_conversation()      # 写入关闭事件到时间线
check_conversation_age()  # 检测已关闭 → 自动重置
get_conversation_status() # 返回年龄 + 警告（供 GUI 调用）
```

### 经验教训

1. **不要重造轮子** — 残废版虽然不是"可运行"版本，但其算法逻辑（PID 追踪、时间线解析）是经验证的。从旧代码提取比从头写更可靠。
2. **不要逐行复制** — 残废版的变量名、函数签名、依赖导入方式可能与当前版不兼容。必须理解每段代码的意图后，用当前版的风格适配。
3. **保留 credit** — 注释写明「移植自残废版」可防止 future AI 误判为冗余代码而删除。

### 遗留

- `_parse_agent_pid()` 已定义但当前**未强制用于重置**（仅写入）。后续可扩展为：PID 变化 → 自动判断为新会话 → 重置出生记录。此举可彻底消除跨进程误报。

---

## 经验 2：FCG 健康分双回退策略

### 背景

`/api/health` 接口的 FCG 维度得分依赖 `fcg_state.json` 的存在。当 FCG 从未运行过（或刚刚重启后 `fcg_state.json` 尚未生成）但实际 FCG 是健康的时，得分错误为 0。

### 解决方案

在 `_gui_server.py` 的 `_fetch_health_sync()` 中增加 fallback：

```python
if not fcg_healthy:
    lr = MEMORY_DIR / "_cache" / "last_run.json"
    if lr.exists():
        lr_data = json.loads(lr.read_text(encoding="utf-8"))
        fcg_entry = lr_data.get("fcg_gate") or {}
        last_run_str = fcg_entry.get("last_run", "")
        if last_run_str:
            lr_ts = datetime.fromisoformat(last_run_str).timestamp()
            fcg_healthy = (time.time() - lr_ts) < 7200  # 2h 宽限
```

### 经验教训

1. **双数据源容错** — `fcg_state.json` 是精确状态（含 interval），`last_run.json` 是粗粒度回退（只含时间戳）。两层兜底的设计本质与「航空冗余仪表」模式相同。
2. **宽限期选择** — 2h (7200s) 是一个平衡：FCG 通常每 10 分钟运行一次，2h = 12 个周期未更新才算下线。太短（10min）则重启冷启动时误报；太长（24h）则僵尸 FCG 不被发现。
3. **CREATE→SEARCH 铁律** — 此实现前先 grep 了 `last_run.json` 的结构，确认其 `fcg_gate.last_run` 字段确实可用，未重复造新结构。

---

## 铁律更新

1. **🔴 移植铁律**：从旧代码移植功能时，必须先理解原设计意图，再用当前版风格适配，绝不逐行复制。
2. **🔴 回退铁律**：状态类 API 的数据源应为"精确状态 + 粗粒度回退"双层容错，回退行为必须记录日志以便排查。

---

## 关联文档

- `_conversation_lifetime.py` — 对话寿命核心实现（含移植代码）
- `_gui_server.py` — `_fetch_health_sync()` 中的 FCG fallback
- `E:\CFA\_memory_.20260613残废版\` — 残废版仓库（对话寿命源）
- `knowledge_base/experiences/冷启动保护审计收敛教训-20260616-思雅.md`
