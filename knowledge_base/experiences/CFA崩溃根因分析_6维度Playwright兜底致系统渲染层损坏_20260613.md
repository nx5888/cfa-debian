# CFA 崩溃根因分析报告：6维度信息源 Playwright 兜底致系统渲染层损坏

## 元数据
- **日期**: 2026-06-13
- **报告人**: 思雅（CFA Agent）
- **崩溃版本**: E:\_memory_\（备份版，崩溃前最后一次稳定运行的修改版）
- **事件**: cfa_agent.py + GUI 启动后系统渲染层损坏（Chromium/WebView2 白屏），最终操作系统崩溃
- **根因分类**: RTS 量化系统重构引入的代码逻辑错误

---

## 一、崩溃版本修改范围

截至崩溃前，用户在稳定的 E:\_memory_\ 版本上修改了三个系统：

| 系统 | 修改类型 | 涉及文件 |
|------|---------|---------|
| **股票量化系统 (RTS)** | **大范围重构** | `_rts_pangu_adapter.py`, `_rts_arbitration.py`, `_rts_data_provider.py` (新增), `_rts_data_source_adapter.py` (新增), `_rts_source.py` (新增 Playwright 兜底), `_rts_bridge.py`, `_rts_signal_push.py`, `_rts_consolidator.py`, `_rts_credit.py`, `_rts_quality.py`, `_rts_vector_safety.py`, `_rts_frozen_store.py` |
| 安全管理系统 | 补强 + bug 修复 | `gate_daemon.py`, `_honeypot.py`, `EnforcementMonitor` |
| 黑客攻防系统 | 补强 + bug 修复 | 红队模拟, 幻影文件部署, honeypot IPC |
| 记忆系统 | 优化 | `_conversation_lifetime.py`, WriteIntentLog |
| 知识库 | 优化 | `_auto_index.py`, KnowledgeFileWatcher |

**关键判断**：记忆系统和知识库优化不会导致系统级崩溃。安全管理系统和黑客攻防系统的修改可能导致配置冲突（如蜜罐端口 5555），但不是渲染层损坏的直接原因。**RTS 重构是唯一引入全新代码路径的修改，是崩溃的根本原因。**

---

## 二、根因分析：三层代码逻辑错误

### 第一层（触发层）：`_rts_pangu_adapter.py` 自动启动背景线程

**文件**: `E:\_memory_\tools\_rts_pangu_adapter.py`
**位置**: `__init__()` → `_load_state()`（第 76-86 行）
**代码**:
```python
def _load_state(self):
    try:
        if self._state_file.exists():
            import json
            state = json.loads(self._state_file.read_text(encoding="utf-8"))
            if state.get("running") and not self._running:
                logger.info("Pangu: restoring previous running state from disk")
                self.start()  # ← 无配置检查，直接启动背景线程
    except Exception:
        pass
```

**错误**：`_load_state()` 无条件恢复 `running: true` 状态，不检查任何配置开关（如 `rts.enabled` 或 `settings.json`）。当 `rts_adapter_state.json` 残留 `running: true`（来自上次崩溃前的运行状态），GUI 进程启动时会自动在后台运行 RTS 循环线程。

### 第二层（执行层）：GUI `startup_event()` 预加载 RTS adapter

**文件**: `E:\_memory_\tools\_gui_server.py`
**位置**: 第 7151 行
**代码**:
```python
# startup_event() 中
await loop.run_in_executor(None, lambda: __import__('_rts_pangu_adapter').get_adapter())
```

这行代码在 GUI 启动时加载 RTS adapter。其构造函数 `__init__()` 会：
1. 调用 `_init_modules()` → 初始化 `ArbitrationEngine` + `DataProvider` + `DataSourceAdapter` + `SignalPusher`
2. 调用 `_load_state()` → **自动启动 RTS 背景循环线程**

**问题**：RTS 背景线程与 uvicorn/FastAPI 事件循环在**同一个进程**中运行。这个线程会：
- 做同步 HTTP 请求（`requests.Session()` → EastMoney API）
- 访问 ChromaDB
- 写入 WriteIntent 日志

这些都是**阻塞操作**，直接影响同进程的 ZMQ 通信和 API 响应。

### 第三层（崩溃层）：`_rts_source.py` Playwright 浏览器兜底（根因）

**文件**: `E:\_memory_\tools\_rts_source.py`
**位置**: 第 130-131 行 + `_get_browser()` + `_fetch_via_browser()`

#### 代码 1：HTTP 失败后启动浏览器
```python
# AntiCrawlSession.get() 末尾（第 130-131 行）
# 兜底：用 Playwright 浏览器引擎
return self._fetch_via_browser(url)
```

#### 代码 2：Playwright 浏览器管理
```python
@classmethod
def _get_browser(cls):
    """获取或创建持久化浏览器实例"""
    if cls._browser_instance is None:
        from playwright.sync_api import sync_playwright
        cls._playwright = sync_playwright().start()         # ← 启动 Playwright 控制器
        cls._browser_instance = cls._playwright.chromium.launch(headless=True)  # ← 启动 Chromium 进程
        cls._context_instance = cls._browser_instance.new_context(...)
    return cls._context_instance
```

#### 代码 3：浏览器引擎获取数据
```python
def _fetch_via_browser(self, url, params=None):
    ctx = self._get_browser()
    page = ctx.new_page()
    try:
        full_url = url + "?" + urlencode(params)
        resp = page.goto(full_url, wait_until="networkidle", timeout=15000)  # ← 15 秒超时
        text = resp.text()
        return json.loads(text) if text.startswith("{") else {"text": text}
    finally:
        page.close()
```

**这是系统渲染层损坏的直接原因**：

当东方财富 API 在 TLS 检测时被阻断（中国网络环境的常态）：
1. `AntiCrawlSession.get()` 在 4 个域名之间重试（每个域名 3 次，每次有指数退避 `time.sleep()`）
2. 全部失败后 → **启动 Playwright + Chromium 浏览器进程**作为兜底
3. Chromium 浏览器进程与 GUI 的 uvicorn 进程**共享系统渲染资源（DWM、GPU、WebView2 内核）**
4. 多个 6 维度 API 调用 → 多次启动/关闭 Chromium 进程 → 渲染资源碎片化
5. 最终：DWM（Desktop Window Manager）崩溃 → 所有 Chromium/WebView2 应用白屏

---

## 三、崩溃时序（真实发生序列）

```
[用户修改 RTS + 安全 + 黑客攻防后，启动 Pangu]

00:12:50  Pangu 启动
          ├─ Agent ZMQ REP :5555, PUB :5556, PULL :5558 bound
          ├─ GUI 子进程启动（uvicorn + FastAPI）
          │   └─ startup_event()
          │       ├─ AgentClient.connect() → ZMQ REQ :5555
          │       ├─ _start_lazy_sync_thread()
          │       ├─ _start_gate_daemon()     ← 第二个 gate_daemon
          │       ├─ __import__('_rts_pangu_adapter').get_adapter()
          │       │   └─ PangURTSAdapter.__init__()
          │       │       ├─ _init_modules() → 初始化 DataProvider/DataSourceAdapter
          │       │       │   └─ DataSourceAdapter.__init__()
          │       │       │       → from _rts_source import AntiCrawlSession
          │       │       │       → AntiCrawlSession() 带 Playwright 兜底
          │       │       └─ _load_state()
          │       │           → rts_adapter_state.json 有 running:true
          │       │           → self.start()
          │       │           → 后台线程 _cycle_loop() 启动
          │       └─ 资源治理线程启动
          │
          └─ 后台 RTS 线程（每 30 秒）
              └─ run_cycle()
                  → poll() → get_queue() → arbitrate(sig) × 20
                      → 6 维度信息源调用（同步 HTTP）
                          → EastMoney TLS 阻断
                          → 重试 3 次 × 4 域名 ← time.sleep() 指数退避
                          → 全部失败 → Playwright 浏览器兜底
                          → **chromium.launch(headless=True)**
                          → Chromium 进程占 GPU 资源
                          → page.goto() 等 15 秒 ← 阻塞整个线程
                          → page.close()
                          → Chromium 资源残留

00:12:54  GUI 进程退出（exit code -1 / 0xFFFFFFFF）
          原因：
            - Chromium 进程启动导致系统渲染资源竞争
            - 多次创建/销毁 Chromium 进程 → DWM 状态损坏
            - WSAGetLastError / 渲染器崩溃 → uvicorn worker 异常退出

00:12:54+  SubprocessManager 自动重启 GUI
          浏览器自动重连 → 重新轮询 RTS API
          → 再次触发 6 维度调用 → 再次启动 Chromium → 循环

00:13~    经过多轮（每 ~22 秒一轮）：
          - Chromium 进程反复崩溃/重启 → 系统渲染资源碎片化
          - 进程泄漏：句柄、内存、GDI 对象持续增长
          - AgentClient ZMQ 超时 → _reset_zmq() → ctx.term() → 堆损坏
          - 后续加载任意 C 扩展 → 0xc06d007e（STATUS_DLL_NOT_FOUND）

最终：系统渲染层完全崩溃
          - OpenCode WebView2 白屏
          - 截图工具白屏
          - 所有 Chromium/Electron 应用白屏
          - 需系统还原才能恢复
```

---

## 四、6 维度信息源调用耗时估算

| 维度 | 函数 | 正常耗时 | 最坏耗时（TLS 阻断时） |
|------|------|---------|----------------------|
| market_trend | fetch_market_data_eastmoney | ~200ms | 4 域名 × 3 重试 × (10s 超时 + 7s 退避) + 15s Playwright ≈ 4 分钟 |
| fundamental | fetch_fundamental_eastmoney | ~200ms | 同上 ≈ 4 分钟 |
| moneyflow | fetch_moneyflow_eastmoney | ~200ms | 同上 ≈ 4 分钟 |
| sentiment | fetch_sentiment_eastmoney | ~300ms | 同上 ≈ 4 分钟 |
| northbound | fetch_northbound_eastmoney | ~300ms | 同上 ≈ 4 分钟 |
| sector | fetch_sector_eastmoney | ~300ms | 同上 ≈ 4 分钟 |
| **合计 × 20 信号** | | **~30 秒** | **~8 小时（120 次 Playwright 浏览器启动）** |

（注：实际运行中不会每次都走到 Playwright 兜底，因为 circuit breaker 会打开。但首次启动 + 每次冷却期后的首次请求都会触发这个路径。）

---

## 五、其他并发症状 vs 原发病灶

| 症状 | 与根因关系 |
|------|-----------|
| Honeypot SO_REUSEADDR 绑 5555 → OS 内核崩溃 | 独立问题（配置错误），叠加在本崩溃之上 |
| AgentClient._reset_zmq() → ctx.term() → 堆损坏 | 二次伤害：GUI 崩溃后触发，不是原发 |
| asyncio.wait_for → 僵尸线程 → ZMQ 堵塞 | 二次伤害：被多轮进程重启放大 |
| CLOSE_WAIT 泄漏 | 无关：netstat 子进程泄漏 pipe，不是崩溃原因 |
| ProactorEventLoop 线程泄漏 | 无关：懒同步线程的 asyncio 策略问题 |
| _status_cache 无限膨胀 | 无关：内存泄漏但不会导致系统渲染损坏 |
| 源配置 13k 条 | 无关：向量化队列问题，不影响运行时 |
| pw_utils.py f-string 语法错误 | 无关：不在启动链中 |

---

## 六、经验教训

1. **数据抓取层绝对不能作为浏览器引擎的宿主**：HTTP API 不可达时，降级返回默认数据（fallback），而不是启动 Chromium 进程。浏览器的渲染引擎与系统 DWM 共享资源，启动浏览器就是赌博。

2. **状态持久化必须经过配置开关检查**：`rts_adapter_state.json` 的 `running: true` 自动恢复机制很危险——崩溃前的运行状态不代表崩溃后应该恢复。任何自动恢复路径都必须检查 `rts.enabled` 配置。

3. **6 维度信息源缺乏全局超时**：虽然每个 `fetch_*` 有单个 timeout，但 6 个维度顺序执行没有总时间上限。单个仲裁周期可能阻塞数分钟甚至数小时。

4. **后台线程与主进程的资源隔离**：RTS 背景线程（`_cycle_loop`）与 uvicorn（FastAPI 事件循环）在同一个进程内运行。任何后台线程的阻塞操作（HTTP、ChromaDB、浏览器启动）都直接影响主进程的 API 响应和 ZMQ 通信。

5. **`requests.Session` 在多线程环境中的共享**：`_rts_source.py` 的全局 `get_session()` 被 `_call_source()` 临时修改 timeout 配置，在多线程中不安全。

---

## 七、修复计划

### 修复 1：删除 Playwright 浏览器兜底（P0）
- **文件**: `_rts_source.py`
- **操作**: 删除 `_fetch_via_browser()` 调用，在所有重试失败后直接返回 `None`
- **理由**: 在数据抓取层启动 Chromium 浏览器是错误的设计决策，即使 EastMoney 全不可达，也应该用 fallback 数据而不是浏览器

### 修复 2：_load_state() 加配置开关检查（P0）
- **文件**: `_rts_pangu_adapter.py`
- **操作**: `_load_state()` 中在调用 `self.start()` 前检查 `rts.enabled` 配置
- **理由**: 强制要求配置开关授权，防止状态残留自动恢复

### 修复 3：AntiCrawlSession.get() 加硬超时（P1）
- **文件**: `_rts_source.py`
- **操作**: 在域名循环外添加总超时（如 30 秒），超时后立即返回 None
- **理由**: 即使有单个请求的 timeout，4 域名 × 3 重试 × 指数退避的累积时间太长

### 修复 4：DataSourceAdapter._call_source() 不再修改全局 session 配置（P1）
- **文件**: `_rts_data_source_adapter.py`
- **操作**: 使用本地的 `self.session` 而不是全局的 `mod.get_session()`
- **理由**: 临时修改全局 session 的配置不是线程安全的

### 修复 5：仲裁循环加总超时保护（P2）
- **文件**: `_rts_arbitration.py`
- **操作**: `arbitrate()` 外层加总超时（如 15 秒），超时返回 MEDIUM fallback
- **理由**: 6 维度顺序获取没有总时间上限

---

## 八、相关文件索引

| 文件 | 作用 |
|------|------|
| `E:\_memory_\tools\_rts_source.py` | 根因位置：Playwright 浏览器兜底（第 130-131 行, `_get_browser()`, `_fetch_via_browser()`） |
| `E:\_memory_\tools\_rts_pangu_adapter.py` | _load_state() 自动恢复运行状态（第 76-86 行） |
| `E:\_memory_\tools\_gui_server.py` | startup_event 预加载 RTS adapter（第 7151 行） |
| `E:\_memory_\tools\_rts_data_provider.py` | 6 维度信息源数据聚合层 |
| `E:\_memory_\tools\_rts_data_source_adapter.py` | 6 维度信息源适配器层 |
| `E:\_memory_\tools\_rts_arbitration.py` | 裁决引擎，调用 6 维度信息源 |
| `E:\_memory_\tools\_rts_signal_push.py` | 信号推送器，触发 EventBus（第二个 ZMQ 连接） |
| `E:\_memory_\tools\_event_bus.py` | 事件总线，共享 ZMQ PUSH socket |

---

## 九、决定

**修复优先级**：P0（删除 Playwright 兜底 + _load_state 加配置开关）→ P1（硬超时 + 线程安全）→ P2（仲裁总超时）

**修复目标**：使 E:\_memory_\ 版本在删除 Playwright 兜底后可安全启动，不再触发系统渲染层损坏。
