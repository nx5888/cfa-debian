# gate_daemon 启动冲突初步审计

日期: 2026-06-19

## 问题描述

启动过程中出现 `gate_daemon` 命令行窗口自动退出，伴随日志:

- `[2026-06-19 13:51:16] [DAEMON] [ENV] Git: FOUND ...`
- `[2026-06-19 13:51:16] [DAEMON] [DIAG] post-ai-verify OK, lock_reason=None`
- `已有 gate_daemon 运行中 (PID 13556)，本实例退出`

用户观察到 CMD 在 GUI 启动后自动退出，盘古持续报 `已有 gate_daemon 运行中`。

## 核心结论

本次初步审计判断为:

1. `gate_daemon.py` 启动时的单实例互斥逻辑触发了正常退出，而不是 `gate_daemon` 本身崩溃。
2. `tools/_gui_server.py` 的 `startup_event()` 会主动调用 `_start_gate_daemon()` 启动子进程。
3. 另一个启动路径（如 `cfa_agent.py` 的 `SubprocessManager.start_daemon('gate_daemon')`）也可能同时存在，导致重复启动/竞争。
4. 这种重复启动会导致新实例在检测到已有 PID 后直接 `sys.exit(0)`，表现为“命令行窗闪退”。

## 证据与关键代码位置

- `d:\_memory_\tools\gate_daemon.py`
  - `ensure_single_instance()` 检测 `_cache/gate_daemon.pid`
  - 若旧 PID 存活，则输出 `已有 gate_daemon 运行中 (PID ...)` 并 `sys.exit(0)`。

- `d:\_memory_\tools\_gui_server.py`
  - `@app.on_event("startup")` 中调用 `_start_gate_daemon()`。
  - `_start_gate_daemon()` 先执行 `_kill_existing_gate_daemons()`，再启动新进程。
  - 该函数没有明确等待旧进程退出或确认 PID 文件清理。

- `d:\_memory_\tools\cfa_agent.py`
  - `SubprocessManager.start_daemon('gate_daemon')` 也会尝试启动 `gate_daemon.py --start`。

## 风险与建议

- 风险: 启动时存在多条路径同时拉起 `gate_daemon`，会引发进程竞争、僵尸/孤儿进程和启动失败回路。
- 建议:
  - 统一 `gate_daemon` 启动入口，避免 GUI 与 Agent 两者重复启动。
  - 将 `_kill_existing_gate_daemons()` 改为“等待旧进程完全退出后再启动”，并清理 PID 文件。
  - 考虑优化 `gate_daemon` 单实例逻辑，改为强制等待旧实例终止或采用进程组/命名互斥体。

## 后续跟进

- 继续排查是否是 `cfa_agent.py`、GUI 启动和盘古 `SubprocessManager` 三者之间的竞态。
- 对该问题进行定位完毕后，将根据实际触发路径修正启动协调逻辑。

## 已实施修复

已根据审计结论同步修正启动协调逻辑：

- `d:\_memory_\tools\cfa_agent.py`
  - 在 `run()` 启动前检测已存在的 `gate_daemon.py` 进程。
  - 如果已发现运行实例，采用 `_AdoptedProcess(existing_gate_pid)` 收养它，而不是强制终止或重新启动。
  - 仅对 GUI 进程 `start_gui.py` 做残留清理，避免重复 GUI 启动。

- `d:\_memory_\tools\_gui_server.py`
  - 调整 `_start_gate_daemon()` 为“最后一道防线”启动逻辑。
  - 启动前仅检查是否已有 `gate_daemon` 实例，若存在则跳过启动。
  - 移除默认调用 `_kill_existing_gate_daemons()` 的行为，避免与 agent 启动路径发生冲突。

## 当前状态

- `gate_daemon` 已从“GUI 和 agent 竞态启动”改为“agent 优先收养，GUI 仅在无实例时启动”。
- 该修复方向降低了重复实例、窗口闪退和 PID 竞争的风险。
- 仍需继续监控 `gate_daemon.py` 单实例互斥逻辑在 Windows 下的 PID 文件/存在性检测是否稳定。
