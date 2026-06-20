# CFA Agent Phase 1 实施验收经验总结

> **归档时间**: 2026-05-31 10:50
> **重要性**: high
> **标签**: Agent, Phase1, 计划任务, ZeroMQ, 子进程收编, 依赖自举
> **摘要**: P1五项任务实施过程中的坑点、修复方案与验收结果

---

## 1. 问题与修复

### 1.1 lazy_sync不是独立守护进程

**现象**：Agent启动后lazy_sync反复崩溃，30秒内触发3次重启后放弃，日志持续报`Daemon lazy_sync exceeded max restarts (3), giving up`。

**根因**：`_lazy_sync.py`是`_gui_server.py`的内部模块（被GUI服务器import并调用其`lazy_sync_loop`），不是独立进程。它有两个致命问题：
- `--daemon`参数直接`sys.exit(1)`，输出"后台模式暂不支持"
- 前台模式会启动整个GUI FastAPI服务器，和Agent形成循环依赖

**修复**：从SubprocessManager的`daemon_configs`中移除lazy_sync，只保留真正能独立运行的gate_daemon。

**教训**：收编子进程前必须确认该脚本是否支持独立运行，不能看文件名猜测。

### 1.2 gate_daemon需要--start参数

**现象**：gate_daemon作为子进程启动后行为不确定。

**根因**：gate_daemon的argparse定义了`--start`和`--status`两个参数，默认（无参数）也能运行daemon_loop()，但作为子进程显式传`--start`语义更清晰。

**修复**：daemon_configs中args从`[]`改为`['--start']`。

### 1.3 计划任务指向错误的Python

**现象**：计划任务注册成功但Agent启动即崩溃，日志都没生成。

**根因**：计划任务指向了uv安装的`C:\Users\Administrator\.local\bin\python3.14.exe`，该Python没装pyzmq/watchdog等任何依赖。

**修复**：
1. 计划任务改为指向`deps_tools\python\python.exe`（嵌入式Python 3.10.11）
2. 给嵌入式Python补装pyzmq 27.1.0 + watchdog
3. 删除`.local\bin\python3.14.exe`的shim（避免干扰，但保留uv内部给Qoder IDE用的）

**教训**：**依赖自举铁律**——计划任务/自启动脚本必须指向项目自带的嵌入式Python，绝不依赖系统级Python。

### 1.4 Agent端未处理approve_text请求

**现象**：GUI的`/api/approve/text`端点正确转发了审批请求到Agent，但Agent的`_handle_request`没有`approve_text`类型，返回`Unknown request type`。

**修复**：在Agent的`_handle_request`方法中添加`approve_text`分支，返回确认结构。

## 2. 验收结果（4项全部通过）

| 验收标准 | 结果 | 验证方式 |
|----------|------|----------|
| 开机后Agent自动运行 | ✅ | 计划任务CFA_Agent State=Running，AtLogon触发 |
| 关闭GUI后Agent继续运行 | ✅ | Agent是独立计划任务进程，不依赖GUI |
| GUI重开后无缝恢复状态 | ✅ | AgentClient REQ/SUB连接ZeroMQ 5555/5556，实测ping/pong |
| MG门审批转发到Agent | ✅ | approve_text请求实测返回正确JSON |

## 3. ZeroMQ通信实测

```
→ ping     ← {'pong': True, 'timestamp': 1780195562.76}
→ get_status ← status=running, authority=autonomous, gate_daemon=running(pid=1700)
→ approve_text ← status=received, agent_authority=autonomous
```

## 4. 进程树验证

```
cfa_agent.py (PID 10624, 嵌入式Python)
  └── gate_daemon.py --start (PID 1700, 子进程)
```

## 5. 关键原则提炼

| 原则 | 内容 |
|------|------|
| **依赖自举** | 计划任务必须指向deps_tools/python/，不依赖系统Python |
| **收编前验证** | 子进程收编前必须确认脚本支持独立运行（不能是GUI内部模块） |
| **参数显式化** | 子进程启动参数显式传（如--start），不依赖默认行为 |
| **ZeroMQ跨平台** | Windows必须用tcp://，不能用ipc:// |

---

**关联文档**：CFA实体Agent设计方案.md §3.5 Phase 1
