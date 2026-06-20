# MEMORY PROJECTS

> 从MEMORY.md拆分，204行

## 项目知识库 [有效]

### 数据流架构

#### 信号写入路径
```
后端扫描线程 (8周期×63股票)
  → api_intraday / api_kline (fuquan=True)
  → _make_signal_key → _signal_dedup_cache (TtlSet, 50000条, 300s TTL)
  → push_signal_to_history (含timestamp) → broadcast_event("SIGNAL_DETECTED")

前端 WS handler (SIGNAL_DETECTED)
  → sinceRef.current = 0（下次全量补偿）
  → 不触发K线刷新

前端固定轮询 pollSignals (5s)
  → GET /api/signals?since=${sinceRef.current} (ms)
  → 后端 since_sec = since/1000 → get_incremental_signals(since_sec)
  → mergeDedup(prev, incoming) → Map<signalKey> 去重
  → sinceRef.current = max(timestamps) * 1000
```

#### 信号去重
- 后端：`_signal_dedup_cache`（TtlSet, 50000条, 300s TTL）
- 前端：`mergeDedup` 使用 `Map<signalKey>`（`symbol|period|date|indicator|direction`）
- 清空日志 / 手动共振时：`sinceRef = 0` + `POST /scan/trigger`（清空去重缓存）

#### 信号截断策略
`signalLog` 超 20000 条时截断，保留当前自选股全部 + 其他股最多 5000 条。

#### 信号过滤规则
- 已存在的信号不再重复写入（分时：按时间；长周期：按天）
- 收盘确认：信号时间 >= 最后一根K线时间
- 同向防抖：同方向只保留第一个，直到出现反向信号

### 分钟 K 线缓存（IntradayCache）
纯内存 LRU + TTL：盘中 10s，盘后 120s。TDX 请求减少 ~95%。

### 搜索端点
结构级保护：独立于 if-elif 链，放在 `do_GET` 最顶端用 `return` 提前退出。缓存持久化到 `search_cache.json`。

### K线复权（前复权）
- 统一 cat=4（原始日线）+ `_apply_qianfuquan()` 自算前复权
- xdxr 事件缓存 1h，SQLite + 内存 L1 双缓存
- 公式：`除权参考价 = (前收盘 - 每股分红 + 配股数×配股价) / (1 + 送转数 + 配股数)`
- pytdx cat=9 不执行复权，已废弃（v9.4）

### 关键配置数字
- 自选股上限 50、UNIVERSE 63（57+6）、默认共振周期 8个
- 扫描 K 线 count=500、`_signal_history` maxlen=100000
- 信号轮询 5s、K线刷新 10s

### 关键代码位置
| 功能 | 文件 |
|------|------|
| K线信号刷新 | src/App.tsx ~684 |
| 长周期共振刷新 | src/App.tsx ~775 |
| 信号通知 | src/App.tsx ~830 |
| K线图表 | src/components/chart/KLineChart.tsx |
| 信号日志 | src/components/chart/SignalLogRow.tsx |
| IndexedDB封装 | src/lib/db.ts |
| WS handler AI_ACTION | src/App.tsx handleAIAction |
| 前端状态上报 | src/lib/api.ts sendWsMessage |

---

## TDX 数据连接 [有效]

### 线程安全铁律
**pytdx TCP 连接不是线程安全的。所有操作必须持锁执行。**
- ✅ 正确：`with lock: obj.do_something()`
- ❌ 错误：`with lock: ref = obj` + 锁外调用
- 健康检查线程、后台搜索缓存线程容易游离在锁保护之外

### 连接池（tdx_pool.py）
- 分批探测（5个/批，3s超时，shuffle）
- 连接池化（3~8个，acquire/release/discard）
- 健康检查只标记 DEAD 不 disconnect()
- ConnectionRefused 黑名单（连续3次，TTL 300s）
- `_get_tdx()` 4条路径：0.线程局部 → 1.全局 → 2.池acquire → 3.池probe保底

### count 硬限制
通达信单次最多 800 条。超 800 需分页（利用 start 参数）。

### 诊断
```bash
curl "http://127.0.0.1:8765/log/tail?count=20"
curl "http://127.0.0.1:8765/log/tail?count=50&level=WARNING"
```

---

## 项目知识库 [有效]

### 数据流架构

#### 信号写入路径
```
后端扫描线程 (8周期×63股票)
  → api_intraday / api_kline (fuquan=True)
  → _make_signal_key → _signal_dedup_cache (TtlSet, 50000条, 300s TTL)
  → push_signal_to_history (含timestamp) → broadcast_event("SIGNAL_DETECTED")

前端 WS handler (SIGNAL_DETECTED)
  → sinceRef.current = 0（下次全量补偿）
  → 不触发K线刷新

前端固定轮询 pollSignals (5s)
  → GET /api/signals?since=${sinceRef.current} (ms)
  → 后端 since_sec = since/1000 → get_incremental_signals(since_sec)
  → mergeDedup(prev, incoming) → Map<signalKey> 去重
  → sinceRef.current = max(timestamps) * 1000
```

#### 信号去重
- 后端：`_signal_dedup_cache`（TtlSet, 50000条, 300s TTL）
- 前端：`mergeDedup` 使用 `Map<signalKey>`（`symbol|period|date|indicator|direction`）
- 清空日志 / 手动共振时：`sinceRef = 0` + `POST /scan/trigger`（清空去重缓存）

#### 信号截断策略
`signalLog` 超 20000 条时截断，保留当前自选股全部 + 其他股最多 5000 条。

#### 信号过滤规则
1. 已存在的信号不再重复写入（分时：按时间；长周期：按天）
2. 收盘确认：信号时间 >= 最后一根K线时间
3. 同向防抖：同方向只保留第一个，直到出现反向信号
4. **共振信号放行**：标记 `isResonance: true` 的信号跳过收盘确认检查，不被 `filterConfirmedSignals` 过滤（共振信号 date 可能在历史，但应显示在K线图上）

#### 共振机制
- 单一 effect `refreshAllResonance`：所有周期一次请求（`resonancePeriods.join(',')`）
- 同时更新共振面板（`setResonanceSignals`）+ 合并信号到 signalLog
- **15s 定时兜底**刷新（`window.setInterval`）
- WS 敲门 `manualResonanceTrigger` 作为增量触发
- 单 Ref 锁 `resonanceRefreshingRef` 防重入
- `isActive` 模式 + `window.clearInterval` 清理

**共振信号两套传递路径**：
| 路径 | 机制 | 更新内容 | 及时性 |
|------|------|---------|--------|
| **Path A** | pollSignals 5s 轮询 `/api/signals` | signalLog → K线标记 + 提示音 + `signals` 灯闪 | ≤5s ✅ |
| **Path B** | 共振 effect `getMultiPeriodIndicators` | 共振面板视觉数据 + `minute`/`long` 灯闪 | 仅挂载/手动触发 ❌ |

Path A 保证共振信号的功能性及时传递（K线标记、提示音）。Path B（共振面板数据）仅在挂载和手动触发时刷新，无定时或 WS 触发。

### 分钟 K 线缓存（IntradayCache）
纯内存 LRU + TTL：盘中 10s，盘后 120s。TDX 请求减少 ~95%。

### 搜索端点
结构级保护：独立于 if-elif 链，放在 `do_GET` 最顶端用 `return` 提前退出。缓存持久化到 `search_cache.json`。

### K线复权（前复权）
- 统一 cat=4（原始日线）+ `_apply_qianfuquan()` 自算前复权
- xdxr 事件缓存 1h，SQLite + 内存 L1 双缓存
- 公式：`除权参考价 = (前收盘 - 每股分红 + 配股数×配股价) / (1 + 送转数 + 配股数)`
- pytdx cat=9 不执行复权，已废弃（v9.4）
- **fuquan 参数全链路透传**：前端 localStorage（`fuquanEnabled`）→ App.tsx `getMultiPeriodIndicators(..., fuquanEnabled)` → Tauri invoke `proxy_indicators_multi(..., fuquan)` → Rust proxy URL `&fuquan=1/0` → Python `/indicators/incremental?fuquan=1/0` → `api_kline(symbol, period, count, fuquan)`
- 分钟周期（5m/15m/30m/60m）走 `api_intraday`，不接受 fuquan 参数（自然正确，不复权）

### 关键配置数字
- 自选股上限 50、UNIVERSE 63（57+6）、默认共振周期 8个
- 扫描 K 线 count=500、`_signal_history` maxlen=100000
- 信号轮询 5s、K线刷新 10s、**共振刷新 15s**
- 状态条灯闪烁持续时间 600ms

### 关键代码位置
| 功能 | 文件 |
|------|------|
| K线信号刷新 | src/App.tsx ~684 |
| 长周期共振刷新 | src/App.tsx ~775 |
| 信号通知 | src/App.tsx ~830 |
| K线图表 | src/components/chart/KLineChart.tsx |
| 信号日志 | src/components/chart/SignalLogRow.tsx |
| IndexedDB封装 | src/lib/db.ts |
| WS handler AI_ACTION | src/App.tsx handleAIAction |
| 前端状态上报 | src/lib/api.ts sendWsMessage |

---

## TDX 数据连接 [有效]

### 线程安全铁律
**pytdx TCP 连接不是线程安全的。所有操作必须持锁执行。**
- ✅ 正确：`with lock: obj.do_something()`
- ❌ 错误：`with lock: ref = obj` + 锁外调用
- 健康检查线程、后台搜索缓存线程容易游离在锁保护之外

### 连接池（tdx_pool.py）
- 分批探测（5个/批，3s超时，shuffle）
- 连接池化（3~8个，acquire/release/discard）
- 健康检查只标记 DEAD 不 disconnect()
- ConnectionRefused 黑名单（连续3次，TTL 300s）
- `_get_tdx()` 4条路径：0.线程局部 → 1.全局 → 2.池acquire → 3.池probe保底

### count 硬限制
通达信单次最多 800 条。超 800 需分页（利用 start 参数）。

### 诊断
```bash
curl "http://127.0.0.1:8765/log/tail?count=20"
curl "http://127.0.0.1:8765/log/tail?count=50&level=WARNING"
```

---
