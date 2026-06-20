# RTS前端 → CFA GUI 迁移 P1-P7 适配分析

> **日期**: 2026-06-05
> **原则**: 不是抄代码——每个组件评估适配度、复用可行性、CFA化改造方案

---

## P1: 自选股管理 → CFA适配

**RTS原版**: WatchList.tsx (50只, Zustand持久化, localStorage)
**CFA现状**: 已用纯JS+DOM实现基础版(搜索+添加+删除, 写_scan_list.json)
**适配度**: 80% — 功能覆盖，缺Zustand级的状态管理和容量守卫

**改造方案**:
- 保留现有JS实现，不加Zustand(保持轻量)
- 补容量上限50只 + 去重守卫
- 补搜索防抖400ms
- 补`search_cache.json`模糊搜索(当前只精确匹配)

---

## P2: 股票搜索 → CFA适配

**RTS原版**: SearchBar.tsx (防抖400ms, searchStock API, 下拉结果)
**CFA现状**: 有输入框但无防抖、无下拉建议、无模糊搜索
**适配度**: 40% — 骨架在，功能缺

**改造方案**:
- 输入框加防抖 → 调`/api/rts/search?q=xxx` → 搜索结果下拉
- 搜索源从`search_cache.json`(5000+条)模糊匹配
- 点击结果→直接添加到自选股

---

## P3: K线图表 → CFA适配

**RTS原版**: KLineChart.tsx (lightweight-charts, MA叠加, 十字线, 信号标记, 缩放记忆)
**CFA现状**: 无图表
**适配度**: 10% — 零实现。且需要引入lightweight-charts库(新的前端依赖)

**决策**: ⚠️ P2延期。K线图是重型前端组件，需要:
1. lightweight-charts npm包 → 打包进CFA GUI
2. K线数据API端点 → 从RTS data_server.py提供
3. 当前优先打通信号管线，图表属于锦上添花

**MVP替代**: 在管道状态卡片下加一个"当前价格快照"表格(纯文本，零依赖)

---

## P4: 信号日志 → CFA适配

**RTS原版**: SignalLogRow.tsx (水平滚动, 10000条, 多周期过滤, CSV导出, 企业微信设置)
**CFA现状**: 有"最近裁决记录"卡片(调用/api/rts/signal-log, 10条, 只读)
**适配度**: 50% — 基础展示有，交互缺

**改造方案**:
- 补方向图标(BUY红色/SELL绿色) + 星级标识
- 补信号类型过滤下拉(按indicator筛选)
- 补WriteIntent审计ID显示(可追溯)
- 不抄水平滚动条——保持垂直列表，CFA页面风格统一

---

## P5: 股票筛选 → CFA适配

**RTS原版**: ScreenDialog.tsx (7维筛选, 批量加入自选)
**CFA现状**: 无筛选
**适配度**: 0% — 零实现

**决策**: ⏸ P2延期。筛选需要RTS data_server.py的screenStocks端点在线。当前RTS后端未启动(开关OFF状态)。等Phase 1打通后再加。

---

## P6: 实时行情 → CFA适配

**RTS原版**: useQuotes.ts (5秒轮询) + StockHeader.tsx (价格/涨跌/周期切换)
**CFA现状**: 无行情显示
**适配度**: 0%

**需要的后端支撑**: 东方财富HTTP行情接口已有(`_rts_source.py fetch_quote_eastmoney`)，但未接到前端。

**改造方案**:
- 加`/api/rts/quote?symbols=000001,600519` 端点
- 自选股卡片上显示实时价格+涨跌幅(颜色标识)
- 5秒自动刷新(从useQuotes.ts借鉴)

---

## P7: WebSocket实时推送 → CFA适配

**RTS原版**: useWebSocket.ts (ws://127.0.0.1:8766, 心跳, 3秒递增重连)
**CFA现状**: ZMQ PUB/SUB 已就绪, 但前端无WebSocket客户端
**适配度**: 30% — 后端消息总线在, 前端连接缺失

**改造方案**:
- CFA已有`_event_bus.py`推ZMQ, `_rts_signal_push.py`推event_bus
- 前端加EventSource或WebSocket监听`/api/rts/stream`
- 不需要重连逻辑——`rts-signal-notify.js`已在页面监听ZMQ事件

---

## 综合判决

| 功能 | 适配度 | 动作 | 工期 |
|------|--------|------|------|
| 自选股管理 P1 | 80% | 补防抖+容量守卫+模糊搜索 | 0.5天 |
| 股票搜索 P2 | 40% | 补防抖+下拉+模糊匹配 | 0.5天 |
| K线图 P3 | 10% | ⏸ P2延期 | — |
| 信号日志 P4 | 50% | 补方向图标+过滤 | 0.5天 |
| 股票筛选 P5 | 0% | ⏸ P2延期(等RTS后端在线) | — |
| 实时行情 P6 | 0% | 补行情端点+价格显示 | 1天 |
| WebSocket P7 | 30% | 已有event_bus, 前端连上即可 | 0.5天 |

**结论**: P1/P2/P4/P7 本周可行(~2天), P3/P5/P6 需后端支撑后补。
