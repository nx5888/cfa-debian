# 维修记录：GUI 崩溃循环修复（rts_signal_log KeyError + Uvicorn Worker Crash Loop）

**日期**：2026-06-12
**涉及文件**：
- _memory_/tools/_gui_server.py
- _memory_/tools/_rts_pangu_adapter.py

## 问题描述

GUI 进程（PID 11736）以固定周期 ~22s 崩溃重启。
Pangu 自动恢复子进程，但不断循环：
`
GUI crash (exit: 1073741845) → Pangu restart (PID 11736) → ~22s → crash again
`

## 根因分析

### 原因 1：rts_signal_log KeyError（直接死因）

浏览器 dashboard 自动轮询 /api/rts/signal-log。
后端 get_signal_log() 在某些异常状态下返回 [{"error": "..."}]（无 data 字段）。
后续代码 l["data"]["price"] 在 l["data"] 不存在时抛 KeyError。
Uvicorn worker 未捕获此异常 → 进程退出码 1073741845 → Pangu 重启 → 浏览器自动重连 → 重新轮询 → 循环。

**错误堆栈**：
`
KeyError: 'data'
  → rts_signal_log handler
  → Uvicorn worker exit (1073741845)
  → Pangu auto-restart
`

**修复**：
`python
# 之前（崩）
price = l["data"]["price"]

# 之后（稳）
if "data" in l and isinstance(l["data"], dict):
    price = l["data"].get("price", 0)
else:
    continue
`

### 原因 2：PangURTSAdapter 构造函数过重（间接恶化）

PangURTSAdapter.__init__() 直接调用 _init_modules() 和 _load_state()，
而 _init_modules() 中 ArbitrationEngine._init_chroma() 会访问 ChromaDB。
在 ChromaDB HNSW 损坏的情况下，这会进一步拉长启动时间，加重资源竞争。

**修复**：延迟初始化
`python
# 之前（构造函数直接初始化）
def __init__(self, ...):
    self._init_modules()  # 含 ChromaDB 访问
    self._load_state()

# 之后（首次使用时才初始化）
def __init__(self, ...):
    pass  # 不 init

def _ensure_initialized(self):
    if not self._initialized:
        if not rts.enabled:  # 先检查 RTS 是否启用
            return
        self._init_modules()
        self._load_state()
`

## 修复效果

- GUI PID 11736：从每 ~22s 崩溃 → 持续运行稳定
- 所有 RTS 端点返回 200
- 重启后浏览器自动重连不再触发的崩循环
