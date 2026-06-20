# RTS 审计完整记录与落盘总结

## 1. 审计请求与目标

用户请求：
- 彻底审查 CFA 股票量化系统代码，包括 RTS 后端
- 继续深入审计 RTS 数据服务器信号输出接口和数据提供源实现
- 先落盘前面的审计并补充审计发现问题和解决方案

当前任务：
- 将已审查过程记录落盘到知识库
- 继续深入审计

---

## 2. 审计环境与工作区

工作区根目录：`d:\_memory_`
操作系统：Windows

包含关键目录与文件：
- `tools/` 下有 `_rts_pangu_adapter.py`, `_rts_bridge.py`, `_rts_arbitration.py`, `_rts_data_provider.py`, `_rts_data_source_adapter.py`, `_rts_source.py`, `_rts_signal_push.py`, `_rts_quality.py`, `_gui_server.py`, `cfa_agent.py` 等
- `rts_core/` 下有 `routes.py`, `data_server.py`, `rts_agent_server.py` 等

---

## 3. 审计过程记录

### 3.1 初始审计范围

审计目标包括：
- RTS 后端核心管道
- 信号接收与桥接
- 仲裁逻辑与数据提供
- GUI API 访问与运行时集成
- `rts_core` 子进程与数据服务器接口

### 3.2 关键文件与职责确认

#### 3.2.1 `tools/_rts_pangu_adapter.py`

目的：RTS 生命周期控制与定时巡检运行
状态：已审计

关键点：
- 延迟初始化所有重型模块
- `settings.json` rts.enabled 守卫
- `run_cycle()`、`manual_arbitrate()`、`process_feedback()`
- 依赖 `RTSBridge`, `ArbitrationEngine`, `SignalPusher`, `QualityMonitor`, `settings.json`

#### 3.2.2 `tools/_rts_bridge.py`

目的：信号桥接到 CFA 内部队列，做去重/背压
状态：已审计

关键点：
- 复用 `RTSSignalReceiver`
- `poll()`、`get_queue()`、`LRUDedupCache`
- `signal_queue`, `last_polled` 缓存

#### 3.2.3 `tools/rts_signal_receiver.py`

目的：双通道 RTS 信号接收，ZMQ + HTTP 轮询
状态：已审计

关键点：
- ZMQ 和 HTTP 轮询并行接收
- `RTSSignal.from_rts_raw` 解析
- `push_to_agent` 注入
- `HTTP_POLL_URL = "http://127.0.0.1:8765/api/signals"`
- HTTP 通道不走 `on_signal` 回调，只走背压体系 `push_to_agent`
- ZMQ 通道走 `on_signal` 回调

#### 3.2.4 `tools/_rts_arbitration.py`

目的：信号决策引擎，十维度评分
状态：已审计

关键点：
- `arbitrate()`, `arbitrate_dry_run()`, `process_feedback()`
- `_compute_fusion()`, `_compute_fcg()`, `_compute_news()`, `_compute_history()`
- 依赖 `DataProvider`, `ChromaDB`, `_rts_source` 新闻/情绪

#### 3.2.5 `tools/_rts_data_provider.py`

目的：维度获取缓存与全局超时编排
状态：已审计

关键点：
- TTL+LRU 缓存
- `fetch_all_dimensions()`
- `get_quality_report()`
- 依赖 `DataSourceAdapter`

#### 3.2.6 `tools/_rts_data_source_adapter.py`

目的：标准化数据获取、熔断、主备来源
状态：已审计

关键点：
- `CircuitBreaker`
- `DataSourceAdapter._fetch_with_fallback()`
- `fetch_market_trend()`, `fetch_fundamental()`, `fetch_moneyflow()`, `fetch_sentiment()`, `fetch_northbound()`, `fetch_sector_rotation()`
- 依赖 `_rts_source`, `pytdx`

#### 3.2.7 `tools/_rts_source.py`

目的：EastMoney / HTTP 数据获取与反爬会话管理
状态：已审计

关键点：
- `AntiCrawlSession`
- `fetch_quote_eastmoney()`, `fetch_news_eastmoney()`, `fetch_fundamental_eastmoney()`, `fetch_sentiment_eastmoney()`
- `get_source_health()`

#### 3.2.8 `tools/_rts_signal_push.py`

目的：HIGH RTS 决策推送到 webhook / 桌面通知
状态：已审计

关键点：
- 构建 markdown payload
- 发送到企业微信/自定义 webhook
- `push_all()`

#### 3.2.9 `tools/_rts_quality.py`

目的：源健康、仲裁质量、延迟监控
状态：已审计

关键点：
- `full_report()`

#### 3.2.10 `tools/_gui_server.py`

目的：GUI HTTP 端点 RTS 控制与状态
状态：已审计

关键点：
- `/api/rts/toggle`, `/api/rts/status`, `/api/rts/arbitrate`, `/api/rts/feedback`, `/api/rts/source-status`, `/api/rts/tdx-status`
- 依赖 `agent_client.query`, `get_adapter()`

#### 3.2.11 `tools/cfa_agent.py`

目的：主 Agent 运行时与 RTS 集成
状态：已审计

关键点：
- `RTS enabled` 标志
- 适配器初始化
- `data_server.py` 子进程管理
- `_start_rts_server()`, `_stop_rts_server()`, `_check_rts_crash()`
- 处理 `set_rts_enabled`, `get_rts_full_status`, `get_rts_raw_signals`

#### 3.2.12 `rts_core/routes.py`

目的：RTS 数据服务器 HTTP 路由注册
状态：已审计

关键点：
- `/api/signals` route
- `/api/signals/debug` route

#### 3.2.13 `rts_core/data_server.py`

目的：独立 RTS 数据服务器子进程
状态：部分审计，继续深入中

关键点：
- 数据服务器启动、路由表、`DebugLogBuffer`, TDX 连接池

---

## 4. 进一步审计发现

### 4.1 `rts_core/routes.py` 与 `/api/signals`

- `/api/signals` 由 `handle_api_signals()` 处理
- 它调用 `data_server.get_incremental_signals(since_sec)`
- 返回格式：
  - `{"signals": signals, "serverTime": ..., "count": len(signals)}`

### 4.2 `rts_core/data_server.py` 的增量信号缓存

- `_signal_history` 为 `collections.deque(maxlen=100000)`
- `_signal_history_lock` 保护并发访问
- `push_signal_to_history(signal_data)` 将信号写入历史，并附加 `timestamp`
- `get_incremental_signals(since_ts)` 过滤 `timestamp > since_ts`
- `_signal_dedup_cache` 为 `_TtlSet(maxsize=50000, ttl=300)`

### 4.3 `RTSSignalReceiver` HTTP 轮询行为

- 默认 URL 为 `http://127.0.0.1:8765/api/signals`
- HTTP 轮询通过 `_http_loop()` 执行
- HTTP 轮询逻辑：
  - 下载 `signals`
  - 去重 `signal_id`
  - 解析为 `RTSSignal`
  - 通过 `push_to_agent("rts_signal", signal_to_dict(sig), priority=8, source="rts_receiver")`
- 该通道不触发 `on_signal` 回调，避免信号双投递

### 4.4 `RTSBridge` 的信号队列与背压

- `RTSBridge.poll()` 调用 `receiver.poll_all()`
- 标准化信号 dict 字段
- 二次去重 `key = f"{sig['symbol']}_{sig['timestamp']}_{sig['indicator']}"`
- 如果 `signal_queue` 长度 > 500，则丢弃低质量信号
- `get_queue()` 按 `stars` 和 `level` 排序弹出

### 4.5 `cfa_agent.py` 的 RTS 子进程控制

- `_start_rts_server()` 使用 `subprocess.Popen([sys.executable, "data_server.py"], cwd=rts_dir, stdout=DEVNULL, stderr=DEVNULL)`
- `_check_rts_crash()` 实现 60 秒内最多 5 次重启，采用指数退避
- `set_rts_enabled` 开启时：
  - 启动 `data_server.py` 子进程
  - 启动 `_rts_adapter.start()`
- `get_rts_raw_signals` 返回 `self._rts_adapter.bridge.peek_last(max_count=10)`
- `get_rts_full_status` 返回 adapter cycle、bridge、arbitration、quality stats

### 4.6 `_signal_pipeline.py` 的调用情况

- 文件存在但未在项目中任何位置直接引用
- 它更像是实验/备用信号流水线实现，不属于当前实际运行路径
### 4.7 深度兼容/接口问题

- `rts_core/data_server.py` 在 `_enrich_signals_with_name()` 写入信号时，`detect_signals()` 生成的 `direction` 为小写 `"buy"`/`"sell"`
- `tools/rts_signal_receiver.py` 的 `RTSSignal.from_rts_raw()` 只接受大写 `"BUY"`/`"SELL"`/`"RESONANCE"`
- 结果：HTTP轮询通道会对所有来自 `/api/signals` 的信号发生解析失败，导致 `rts_signal` push 失败并写 parse error

- `RTSSignalReceiver._http_fetch()` 发送 `after=<signal_id>` 参数，但 `/api/signals` 仅处理 `since` 参数
- 因此，HTTP轮询退化为每次请求都拉取全量历史信号，再由本地 `signal_id` dedup 过滤重复
- 这对长期运行的增量通道效率和稳定性构成风险，尤其当 `_signal_history` 蓄积大量信号时

- `RTSBridge.poll()` 只调用 `RTSSignalReceiver.poll_all()`，而 `poll_all()` 仅做一次 HTTP 增量取数。
- 这意味着 `RTSBridge` 实际运行时不使用 ZMQ 订阅通道；ZMQ 订阅更像是 `SignalPipeline`/直接接收备用路径

- `rts_core/data_server.py` 绑定端口范围 `8765-8767`，但未公开实际绑定端口
- `tools/rts_signal_receiver.py` 和 `tools/cfa_agent.py` 均硬编码 `8765`
- 若端口 `8765` 被占用，RTS子进程仍会启动并绑定到 `8766/8767`，但接收器仍然轮询错误端口，造成 HTTP 兜底通道彻底失效

### 4.8 解决方案建议

- 规范信号方向字段：
  - 在 `rts_core/indicators.py` 统一输出 `direction` 为大写，或
  - 在 `tools/signal_models.py` `from_rts_raw()` 接受大小写兼容值

- 修正 HTTP 增量接口：
  - `RTSSignalReceiver._http_fetch()` 应使用 `/api/signals?since=<timestamp>` 或
  - `rts_core/routes.py` 增加 `after=<signal_id>` 支持并保持稳定排序
  - 推荐同时保留 `timestamp` 和 `signal_id` 游标，避免依赖字典序

- 统一端口配置：
  - 将 RTS HTTP 端口设为统一配置或环境变量
  - `data_server.py` 应在成功绑定后公开 `bound_port`
  - `cfa_agent.py` 应读取实际端口或拒绝启动

- 改善子进程启动与日志：
  - 避免将 `stdout`/`stderr` 丢弃；写入 `cfa_agent` 日志文件
  - 使用 `python -m rts_core.data_server` 或完整脚本路径，减少目录依赖
---

## 5. 已确认的实际运行路径

实际 RTS 运行时路径为：
1. `cfa_agent.py` 启动 `rts_core/data_server.py` 子进程
2. `tools/_rts_pangu_adapter.py` 自动周期 `run_cycle()`
3. `tools/_rts_bridge.py` poll HTTP 信号
4. `tools/rts_signal_receiver.py` 作为 HTTP 兜底源，读取 `/api/signals`
5. `tools/_rts_arbitration.py` 仲裁决策
6. `tools/_rts_signal_push.py` 推送 `HIGH` 信号

补充说明：
- `RTSBridge` 在当前运行路径中只使用 HTTP 拉取接口，不会启动 ZMQ 订阅线程
- `tools/_signal_pipeline.py` 虽然存在，但未发现实际生产调用链，当前主线以 `PangURTSAdapter` + `RTSBridge` 为核心

---

## 6. 审计发现的问题与解决方案

### 问题 1：`_signal_pipeline.py` 无实际调用

- 说明：当前项目中该模块不是生产路径，存在误导风险
- 解决方案：
  - 标记为“实验性/弃用”
  - 或移出主仓库路径
  - 若保留则在文件头说明“当前未被程序实际引用”

### 问题 2：子进程启动方式较脆弱

- 说明：当前采用 `cwd=rts_dir` 与 `data_server.py` 直接执行，依赖目录结构和 Python 环境
- 解决方案：
  - 增加启动前路径校验
  - 建议使用 `python -m rts_core.data_server` 或显式拼接路径
  - 避免将 stderr/stdout 丢弃，可写入日志文件

### 问题 3：HTTP 轮询接口与端口绑定不一致风险

- 说明：`data_server.py` 允许 8765-8767 端口绑定重试，但 `RTSSignalReceiver` 硬编码 8765
- 解决方案：
  - 将端口配置统一到 `config` 或环境变量
  - 让接收器使用配置而非硬编码
  - 或在 `data_server.py` 启动时写入实际端口到共享状态

### 问题 4：多层去重逻辑重复

- 说明：`rts_core/data_server.py`, `RTSSignalReceiver`, `RTSBridge` 各自有去重机制
- 解决方案：
  - 明确去重责任边界
  - 统一去重键格式和缓存策略
  - 避免重复实现导致行为不一致

### 问题 5：`/api/signals` 仅按 `timestamp` 增量

- 说明：若前端游标误差，可能出现信号漏接或重复
- 解决方案：
  - 增强接口参数支持 `after`, `since` 和 `signal_id`
  - 使用稳定排序与唯一键保证增量一致性

---

## 7. 当前审计结论

- `rts_core` 信号服务实际对外暴露 `/api/signals`
- `RTSSignalReceiver` HTTP 轮询是实际兜底通道
- `tools/_signal_pipeline.py` 不在实际运行路径
- 主要风险集中在端口配置、子进程启动可靠性、去重一致性

---

## 8. 当前工作状态

- `Review RTS arbitration and data provider` 已完成
- `Inspect RTS data server/runtime integration` 正在进行中
- `Summarize RTS backend security and integration points` 待完成

---

## 9. 下一步计划

1. 继续深入审计 `rts_core/data_server.py` 探索扫描器、信号格式与 `push_signal_to_history` 兼容性
2. 检查 `data_server.py` 启动配置和端口绑定机制与 `RTSSignalReceiver` 的实际匹配
3. 确认 `cfa_agent.py` 运行时状态读取和子进程崩溃恢复逻辑是否满足安全性要求
