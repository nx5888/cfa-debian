# CFA 资源治理与FCG热启用经验总结

> **归档时间**: 2026-06-09 18:00
> **重要性**: critical
> **标签**: ZMQ泄漏, FCG热启用, 递归溢出, 告警盲区, 配置热加载
> **摘要**: 系统性解决ZMQ socket LINGER泄漏、FCG认知循环停止运行、ChromaDB递归溢出、告警推送盲区等四个深层次问题

---

## 1. ZMQ Socket LINGER泄漏

### 问题
GUI 的 REQ socket 设置了 `zmq.LINGER=1000`（1秒）。每次 ZMQ 超时后重建 socket 时，旧 socket 需要等 1 秒才会释放 OS 句柄。频繁超时 → 句柄累积 → 内存泄漏。

### 修复
`zmq.LINGER = 0` 立即释放，零等待、零泄漏。

### 教训
ZMQ socket 的超时和关闭策略必须一致。服务端的 REP socket 已经用了 `LINGER=0`，但客户端的 REQ 没有对齐。

---

## 2. FCG认知循环停止运行

### 问题
`cognitive_config.json` 中 `"enabled": false`，导致 FCG 从未启动。GUI 首页显示的"FCG: 54小时前"是真实状态——54小时前最后一次运行，之后从未启过。

### 修复
- `enabled` 改为 `true`
- `asyncio.run()` 阻塞主循环 → 改为 `_bg_executor.submit()` 后台线程，`new_event_loop` 执行
- 新增 `_run_cognitive_cycle` 方法跑在独立事件循环
- 新增 `_hot_reload_cognitive_config()` 每60秒检查配置文件变更，支持运行时启用/停用

### 教训
功能的启用/停用必须支持运行时热加载，不能依赖重启。配置文件变化后，Agent 的定时检查应该能感知并执行初始化和反初始化。

---

## 3. ChromaDB递归溢出

### 问题
批量替换 `col.count()` → `_safe_col_count(col)` 时，函数体内部的 `col.count()` 也被替换成了函数自己，导致无限递归。

### 修复
`_safe_col_count` 内部改回 `col.count()`。

### 教训
全文替换工具不能无脑命中所有匹配——函数定义内部的目标调用必须排除。

---

## 4. 告警推送盲区

### 问题
`_push_alert` 只在 Agent 端被调用。GUI 端的错误仅打印到本地日志，Agent 完全不知情，无法广播。

### 修复
- 新增 `report_alert` ZMQ 端点
- 新增 `_report_alert_to_agent()` 异步调用
- `_safe_col_count` 的错误路径调用 `_report_alert_to_agent`

### 教训
所有子系统的关键错误路径都必须问："Agent 知道吗？"
