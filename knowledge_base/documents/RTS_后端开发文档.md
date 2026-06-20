# RTS 量化信号后端开发文档 v1.0

> **归档时间**: 2026-06-09
> **标签**: RTS后端, 信号管线, 双轨并行, 回测, 实盘信号
> **摘要**: RTS 量化信号后端全管线改造记录，包含双轨并行信号架构、各模块职责、核心原则

---

## 架构总览

```
data_server.py (8765)              tools/_rts_bridge.py          tools/_rts_pangu_adapter.py
  ┌──────────────────┐              ┌──────────────────┐          ┌──────────────────────┐
  │ _background_     │  HTTP poll   │ RTSBridge        │  queue   │ PangURTSAdapter       │
  │ signal_scanner() │─────────────►│  ├─ poll()       │─────────►│  ├─ run_cycle()      │
  │  ├─ 自适应扫描    │              │  ├─ signal_queue │          │  ├─ SignalConsolidator│
  │  ├─ 活跃周期过滤  │              │  ├─ 优先级消费    │          │  ├─ FrozenSignalStore │
  │  └─ _long_period │              │  └─ 队列背压      │          │  ├─ ArbitrationEngine │
  │    _scanner()    │              └──────────────────┘          │  └─ SignalPusher     │
  └──────────────────┘              ZMQ SUB (5557)                └──────────────────────┘
       │                                                                    │
       ▼                                                                    ▼
  _signal_history (deque)                                           Webhook / GUI
```                                                   

## 核心文件索引

| 文件 | 路径 | 行数 | 职责 |
|------|------|------|------|
| 数据服务器 | `rts_core/data_server.py` | ~3340 | K线获取、指标计算、信号扫描 |
| 指标引擎 | `rts_core/indicators.py` | ~2350 | 技术指标计算、信号检测、共振计算 |
| 路由 | `rts_core/routes.py` | ~996 | HTTP/WebSocket API 端点 |
| 信号桥接 | `tools/_rts_bridge.py` | ~157 | 接收信号、去重、优先级队列 |
| 盘古适配器 | `tools/_rts_pangu_adapter.py` | ~400 | RTS->盘古仲裁管道、周期调度 |
| 仲裁引擎 | `tools/_rts_arbitration.py` | ~226 | 多因子评分、决策等级、安全闸门 |
| 信号推送 | `tools/_rts_signal_push.py` | ~180 | Webhook推送、实时信号过滤 |
| 信号合路器 | `tools/_rts_consolidator.py` | 89 | 实盘/回测信号分流合并(P1a) |
| 信号固化存储 | `tools/_rts_frozen_store.py` | 136 | 收盘信号永久固化(P1a) |
| 复权因子PIT | `tools/_rts_fuquan_pit.py` | 170 | 回测复权因子时间点存储(P0b) |
| 回测引擎 | `tools/_rts_backtest.py` | 703 | 历史回测信号重现 |
| 回测Worker | `tools/_rts_backtest_worker.py` | 76 | 回测子进程管理(P1b) |
| 回测Runner | `tools/_rts_backtest_runner.py` | 102 | 回测子进程入口(P1b) |
| 信号接收器 | `tools/rts_signal_receiver.py` | 785 | ZMQ SUB + HTTP poll 双通道 |
| 数据源 | `tools/_rts_source.py` | ~600 | 多源数据采集、反爬、降级 |
| 配置 | `tools/_rts_config.py` | 204 | 所有RTS模块配置入口 |
| 全管线测试 | `tools/_test_rts_full_pipeline.py` | 370 | 39项自动化测试 |

## 信号三态隔离

每个信号携带 `signal_type` 字段贯穿全链路：

| signal_type | 来源 | 仲裁 | 推送 | 前端标识 |
|-------------|------|------|------|---------|
| `live` | 实盘轨未闭合bar | `mode="live"` | ✅ 仅HIGH | 绿色"实时" |
| `frozen` | 已闭合bar固化 | `mode="live"` | ❌ | 蓝色"固化" |
| `backtest` | 回测引擎 | `mode="backtest"` | ❌ | 橙色"回测" |
| `warmup` | 回测预热期 | `mode="backtest"` | ❌ | 灰色"预热" |

仲裁引擎的双层安全闸门：
```python
def arbitrate(self, signal, mode):
    signal_type = signal.get("signal_type", "live")
    # 第一层: signal_type 断言
    assert signal_type == mode or (mode == "live" and signal_type == "frozen") or (mode == "backtest" and signal_type in ("warmup",))
    # 第二层: 推送过滤
    if self._should_push and signal_type != "live":
        return BLOCKED
```

## 防重绘机制

1. **`FrozenSignalStore`**: 已确认bar的信号永久固化，`freeze()` 写入 `rts_core/_frozen_signals/{symbol}.json`
2. **`_is_bar_confirmed()`**: K线闭合后加30秒静默期(`_BAR_CONFIRM_GRACE=30`)
3. **`_signal_dedup_cache`**: TTL=300秒，key=`{symbol}|{date}|{indicator}|{direction}|{period}`
4. **`_long_period_scanner`**: 长周期(1d/1w/1M)独立线程，每5分钟一次，不拥堵主扫描器

## 扫描器行为

| 时段 | 活跃周期 | 扫描间隔 |
|------|---------|---------|
| 盘中(9:30-11:30/13:00-15:00) | 1m/5m/15m/30m/60m | 10-15秒 |
| 盘后 | 1d(长周期分离) | 15-30秒 |
| 长周期扫描 | 1d/1w/1M | 300秒 |

周/月信号仅在边界日(周五/月末交易日)生成。

## 核心原则

1. **K线收盘定生死，历史信号永不改**
2. **增量计算 + 收盘确认**，杜绝全量重算导致的重绘
3. **回测信号必须点状时间掩码(Point-in-Time)**，复权因子截止到回测日期
4. **实盘和回测信号流物理隔离**，回测在独立子进程运行
5. **仲裁结果随信号类型分流**：live→推送，backtest→仅绩效
