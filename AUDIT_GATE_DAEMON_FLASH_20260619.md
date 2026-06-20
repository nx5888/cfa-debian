AUDIT_GATE_DAEMON_FLASH_20260619 — RTS 快速审计与修复建议
=============================================================================

**目标**：基于对仓库中 RTS 子系统（`rts_core` + `tools`）的代码审计，给出关键兼容性/运行时错误点与可执行修复方案，便于快速落地修补与回归验证。

**摘要结论**
- 主风险集中在 HTTP 增量轮询契约、`signal_id` 一致性、`direction` 字段大小写不一致、端口配置/绑定与子进程启动鲁棒性。RTS 运行时主路径为：`cfa_agent` → 启动 `rts_core/data_server.py` → `PangURTSAdapter.run_cycle()` → `RTSBridge.poll()`（HTTP）→ 仲裁/推送。

**主要发现（高优先级）**
1. HTTP 增量游标不兼容
   - `tools/rts_signal_receiver.py` 使用 `?after=<signal_id>` 作为增量游标；但 `rts_core/routes.py` 的 `/api/signals` 只接受 `since=<ms>`（时间戳）。结果：接收器每次拉取会退化为全量过滤，性能与稳定性下降。

2. `signal_id` 并非保证存在
   - `rts_core/data_server.py` 的 `push_signal_to_history()` 只附加 `timestamp`，并未在所有信号路径中强制 `signal_id`，导致 `RTSSignalReceiver` 的基于 `signal_id` 的去重/游标失效与解析失败风险。

3. `direction` 字段大小写不一致
   - `rts_core` 的信号生成/算法模块倾向于输出小写 (`"buy"`/`"sell"`)；`tools/signal_models.py` 的 `RTSSignal.from_rts_raw()` 强制大写 `BUY/SELL/RESONANCE`。导致大量来自 `/api/signals` 的信号被判为非法并记录 parse error。

4. 端口绑定与硬编码不一致
   - `data_server.py` 绑定 `PORT` 范围 8765-8767 并选择可用端口；但 `cfa_agent.py` 与 `rts_signal_receiver.py` 硬编码使用 8765。若 8765 被占用，子进程可绑定 8766/8767，但接收器仍轮询 8765，导致 HTTP 兜底通道失效。

5. 去重与责任分裂
   - 去重在 `rts_core`（scan dedup）、`RTSSignalReceiver`（LRU）与 `RTSBridge`（LRUCache）多处实现，去重键不一致（有时基于 `signal_id`，有时基于 `symbol/timestamp/indicator`），增加误判、漏接及重复推送风险。

**影响评估**
- 可直接导致实时推送缺失（兜底失败）、重复/漏推、审计/回测数据污染、服务资源浪费（重复拉取/解析）。在高并发或长时间运行时，影响显著。

**优先修复建议（按优先级）**
1. 内核兼容性修复（紧急）
   - 在 `tools/signal_models.py::RTSSignal.from_rts_raw()` 中接受大小写兼容 `direction`（同时接受 `buy/sell/BUY/SELL`），或在 `rts_core` 端统一输出大写。优先实现接收端兼容以最快消除 parse error。

2. 增量轮询协议对齐（紧急）
   - 两条可选路径：
     a) 修改 `RTSSignalReceiver._http_fetch()` 使用 `?since=<ms>`（将内部用的 `after` 游标替换为 `since` 时间戳游标，亦可维护上次最大 timestamp）;
     b) 或在 `rts_core/routes.py::handle_api_signals` 增加对 `after=<signal_id>` 的支持并保证稳定排序与唯一性返回。
   - 推荐：短期实现接收端兼容 `since`，中期增加 `after` 支持并回归测试。

3. 确保 `signal_id` 在历史中稳定存在（高）
   - 在 `rts_core/data_server.py::push_signal_to_history()` 写入历史前，确保每条信号包含 `signal_id`。若缺失，则生成唯一 ID（建议格式 `rts_{int(ts*1000)}_{hash}` 或基于 `_make_signal_key` + 自增序列），并记录来源字段。

4. 统一端口配置与公开绑定端口（高）
   - 在 `data_server.py` 启动成功后将实际绑定端口写入一个约定文件（例如 `rts_core/.bound_port` 或者环境变量/IPC），或在 stdout 中打印 JSON 行 `{AUDIT_GATE_DAEMON_FLASH_20260619 — RTS 审计（基于代码走查）

概述
-----
本报告基于对 `tools/` 和 `rts_core/` 子系统的代码审计（见工作区），定位了 RTS 信号管道的若干兼容性与可靠性缺陷，并给出修复建议与优先级。

关键发现（要点）
-----------------
- HTTP 增量轮询协定不一致：`tools/rts_signal_receiver.py` 的 `_http_fetch()` 使用 `?after=<signal_id>` 作为游标，而 `rts_core/routes.py` 的 `/api/signals` 只支持 `?since=<timestamp>`（ms）。结果：接收器退化为每次拉取大批历史信号，依赖本地去重，效率与稳定性受损。

- `direction` 字段大小写不一致：`rts_core` 内部信号生成/检测（`indicators.py`/`data_server.py`）产生小写 `"buy"`/`"sell"`，但 `tools/signal_models.py` 的 `RTSSignal.from_rts_raw()` 要求大写 `"BUY"`/`"SELL"`/`"RESONANCE"`，造成解析错误并写入 `rts_parse_errors.log`。

- `signal_id` 游标/生成不确定：`rts_core/data_server.py` 的 `_signal_history` 项并未保证在所有上下文中自动生成稳定的 `signal_id`，`RTSSignalReceiver` 与 `RTSBridge` 都依赖 `signal_id` 做去重与游标推进，若缺失会导致丢弃或重复。

- 端口绑定与硬编码不一致：`data_server.py` 会尝试绑定 `PORT .. PORT+2` (8765-8767)，但 `RTSSignalReceiver` 与 `cfa_agent` 默认硬编码为 `8765`；若首选端口被占用，会出现接收器轮询错误端口的问题。

- 职责重复与复杂：去重逻辑分散在 `_signal_dedup_cache`（后端），`RTSSignalReceiver._dedup`（接收器）以及 `RTSBridge.dedup`（桥接），没有清晰边界，增加出错面与状态不一致风险。

- 运行路径确认：当前生产路径主要为 `cfa_agent.py` 启动 `rts_core/data_server.py` 子进程，`_rts_pangu_adapter` 周期调用 `RTSBridge.poll()`，`RTSBridge` 取用 `RTSSignalReceiver.poll_all()`（HTTP），也就是说桥接层在运行时主要走 HTTP 拉取，而 ZMQ 订阅仅在直接用 `RTSSignalReceiver`（如 `SignalPipeline`）时被启用。

影响评估（高/中/低）
--------------------
- 高：HTTP 协议不一致与端口硬编码 — 导致兜底通道失效、信号漏接或重复、长期运行性能退化。
- 高：`direction` 大小写不匹配 — 导致解析失败和信号无法进入裁决/推送链路。
- 中：`signal_id` 不稳定 — 增量查询与去重机制不可靠。
- 中：多处去重实现 — 增加维护成本与竞态风险。

优先修复建议（按优先级）
-----------------------
1) 立即修复协议与方向兼容（高优先）：
   - 在 `tools/signal_models.py::RTSSignal.from_rts_raw()` 中接受大小写不敏感的 `direction`，将其规范化为大写内部表示（最小改动、低风险）。
   - 同时在 `rts_core/indicators.py` 或 `data_server.py` 的信号出站前，明确将 `direction` 统一为大写（建议二选一：首选修改接收端容错）。

2) 对 `/api/signals` 增量查询与接收器对齐（高优先）：
   - 最佳做法：让 `RTSSignalReceiver._http_fetch()` 支持 `since=<ms>` 参数（依据 `serverTime`/`timestamp`），并以时间游标为主；或
   - 替代做法：在 `rts_core/routes.py::handle_api_signals()` 增加 `after=<signal_id>` 支持（需保证信号按稳定顺序返回），但这需要服务端保证 `signal_id` 可比较并按顺序排列。
   - 推荐同时实现：接收端兼容 `since` 与 `after` 两种参数（向后兼容），服务器端返回同时包含 `signal_id` 与 `timestamp` 字段。

3) 保证 `signal_id` 在出站信号中稳定存在（高优先）：
   - 在 `rts_core/data_server.py` 的 `push_signal_to_history()` 或信号丰富环节 `_enrich_signals_with_name()` 中，若 `signal_id` 缺失，则生成一个稳定且可读的 `signal_id`（例如 `sig_{int(timestamp*1000)}_{hash(prefix...)}` 或基于 `_make_signal_key` 的短哈希），并写入历史与返回给 `/api/signals`。

4) 统一端口配置与发现（高优先）：
   - 增加一个共享配置：`config/settings.json` 或 `environment` 中写入 `rts.http_port`，使 `cfa_agent` 在启动 `data_server.py` 前读取并传递（或读取 `RTS_CORE` 写入的实际绑定端口文件）。
   - 或在 `data_server.py` 启动成功后将 `bound_port` 写回到 `rts_core/bound_port.json`（或 tmp 文件），`cfa_agent`/`RTSSignalReceiver` 读取该文件进行轮询。

5) 精简去重边界（中优先）：
   - 明确分层：后端（`_signal_history`）保证时间序/唯一键；接收端（`RTSSignalReceiver`）仅在网络层面短期去重；桥接层（`RTSBridge`）做业务级别去重（基于 symbol+timestamp+indicator）。
   - 合并重复逻辑并在文档中明确去重键与 TTL。

6) 改善子进程启动日志与稳健性（中优先）：
   - `cfa_agent._start_rts_server()` 不应丢弃 `stdout`/`stderr`，改为写入轮换日志文件，并在启动检测中读取 `bound_port` 或 `/health` 端点确认服务实际可用后再标记为 `running`。

7) 测试与回归（必做）：
   - 单元测试：为 `RTSSignalReceiver._http_fetch()`、`RTSBridge.poll()`、`get_incremental_signals()` 添加单元测试覆盖两种游标(`since`/`after`)与缺失 `signal_id` 场景。
   - 集成测试：在 CI 或本地测试环境用 MockHTTPServer/MockRTSPublisher 验证 ZMQ+HTTP 双通道、去重及背压策略。

具体补丁建议（最小可行改动）
---------------------------
- 在 `tools/signal_models.py::from_rts_raw()` 内添加：
  - 处理 `direction = raw.get('direction','').upper()`，并在验证时接受常见变体(`BUY`,`buy`,`Buy`,`SELL`,`sell`)

- 在 `tools/rts_signal_receiver.py::_http_fetch()` 内：
  - 支持 `since` 参数，并优先使用时间游标（ms）。如果传入 `after`，保持向后兼容但写注释说明服务器不支持 `after` 时的行为。

- 在 `rts_core/data_server.py::push_signal_to_history()`：
  - 若 `signal_data` 不含 `signal_id`，生成一个短唯一 ID：
    - 示例：`signal_id = f"sig_{int(time.time()*1000)}_{abs(hash(_make_signal_key(signal_data)))%100000}"`
  - 保证返回给 `/api/signals` 的条目含 `signal_id` 与 `timestamp`。

部署与回滚策略
----------------
- 小步提交：先在 `tools/signal_models.py` 中放开 `direction` 校验（回滚风险最低），部署并观测 parse error 日志下降。
- 再修接收端 `_http_fetch()` 与测试；在 QA 环境运行 24 小时观察 `http_poll_count` 与 `http_poll_errors` 指标。
- 最后在 `data_server.py` 中确保 `signal_id` 与 `bound_port` 可观测并写入状态文件，更新 `cfa_agent` 启动与读取逻辑。

后续步骤（建议）
----------------
- 我可以基于上述最小补丁建议先实现三处最小改动：
  1. `tools/signal_models.py` 兼容 `direction` 大小写
  2. `tools/rts_signal_receiver.py` 支持 `since` 参数并兼容 `after`
  3. `rts_core/data_server.py` 在 `push_signal_to_history()` 生成缺失 `signal_id`

- 是否现在按优先级 1→2→3 依次实现并运行本地单元测试？

附：关键代码位置（便于快速定位）
---------------------------------
- `tools/rts_signal_receiver.py` — HTTP poll, `_http_fetch()`, `_http_loop()`, `poll_all()`
- `tools/signal_models.py` — `RTSSignal.from_rts_raw()`
- `tools/_rts_bridge.py` — `RTSBridge.poll()`、`get_queue()`
- `rts_core/data_server.py` — `_signal_history`, `push_signal_to_history()`, `get_incremental_signals()`, `PORT` 绑定逻辑
- `tools/cfa_agent.py` — `_start_rts_server()`, `_check_rts_crash()`, `get_rts_full_status()`

报告生成：
-----------
已基于代码走查完成初步审计并写出修复建议。下一步我可按建议逐项实现最小修复并运行测试。
