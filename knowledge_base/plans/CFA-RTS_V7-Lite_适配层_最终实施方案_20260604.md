# CFA-RTS V7-Lite 适配层 — 最终实施方案

> **版本**: v3.0-final
> **日期**: 2026-06-04
> **性质**: 最终审核稿。批准后按 §六 步骤编码。
> **硬件**: 超极本 i5-1035G4 / 无独显 / 16GB / Windows
> **约束**: 零新pip依赖 / 零GPU / 全API化 / 复用CFA15个已有组件

---

## 一、系统定位

CFA-RTS V7 是全域数据加工厂。Lite版将完整版中依赖GPU的部分API化，其余完整保留。

```
外部信息源 → 信息加工 → 信号生成 → 信号验证仲裁 → GUI展示与推送
   ↓            ↓           ↓             ↓              ↓
 行情(Pytdx+东财)  清洗+去重   RTS指标计算    多维融合        企微推送+悬浮窗
 新闻(东财+LLM)    向量化      信号输出       FCG验证         交易反馈
 资金流(东财)      质量监控    stars/level   历史回测         自进化
 宏观(东财) ←P2   ←P2         direction     最终裁决
```

---

## 二、新增模块（7个Python + 1个JS）

### 2.1 `_rts_config.py` — 集中配置

| 配置段 | 内容 |
|--------|------|
| `DATA_SOURCES` | 每类数据的主/备源映射 |
| `ANTI_CRAWL` | UA伪装、速率限制3次/秒、指数退避基数1s、最大4次重试 |
| `ARBITRATION` | fusion_weight=0.45、fcg=0.25、news=0.10、history=0.20、HIGH≥0.80、MEDIUM≥0.50 |
| `SENTIMENT` | API地址(经8089加速代理)、模型deepseek-v4-flash、超时5s、缓存TTL=1h |
| `FAULT_TOLERANCE` | 重试3次、连续5次失败→熔断60s、兜底值0.50 |
| `PANGU` | 巡检间隔30s、最大处理信号20条/次、信号过期300s |
| `SIGNAL_LIFECYCLE` | 5个状态: CREATED→RECEIVED→ARBITRATED→PUSHED→FEEDBACK_RECEIVED |
| `PUSH` | 企微webhook(从self_awareness.json读) + 桌面悬浮窗路径 |

---

### 2.2 `_rts_source.py` — 多源数据采集

**接口**:

```
fetch_quote_eastmoney(symbols)                → List[Quote]         实时行情备份
fetch_news_eastmoney(symbol, days=3)          → List[NewsArticle]   个股新闻主源
fetch_news_llm(symbol)                        → List[NewsArticle]   新闻LLM备源
fetch_moneyflow_eastmoney(symbol)             → MoneyFlow           资金流向
fetch_billboard_eastmoney()                   → List[Billboard]     龙虎榜
```

**反爬**: Chrome 125 UA + requests.Session单例复用 + 令牌桶(3次/秒) + 429/503指数退避1s→2s→4s→8s→放弃

**降级**: 主源失败→切备源→备源失败→返回缓存值→缓存无→返回空(不阻塞管线)

**依赖**: requests(标准库) + hashlib(标准库) + _rts_config

---

### 2.3 `_rts_cleaner.py` — 数据清洗管线

**处理**:

```
clean_quotes(df)    → 去重(timestamp+symbol) + 缺失ffill + 异常检测(pct_change>10%标flag)
clean_news(news)    → 标题hash去重 + 空内容过滤 + 日期标准化
clean_signals(sigs) → symbol+timestamp+indicator去重 + stars合法性(1-3) + direction有效性(BUY/SELL)
```

**容错**: 清洗失败→返回原始数据 + 日志告警，不中断管线。

**依赖**: pandas(CFA已有) + hashlib(标准库)

---

### 2.4 `_rts_quality.py` — 数据质量监控

**三维监控**:

```
check_source_health()     → 各源成功率、平均延迟、最新数据时间
check_arbitration_quality() → HIGH信号占比、fusion_score分布、裁决不通过率
check_pipeline_latency()   → source→bridge→arbitration→push各段耗时(ms)
```

**告警**: 任一指标连续3次超阈值 → push ZMQ event + 盘古触发恢复。

**依赖**: _rts_config + _event_bus + time(标准库)

---

### 2.5 `_rts_bridge.py` — 信号桥接

**流程**: ZMQ SUB(5557) / HTTP Poll(8765) → 双通道接收 → 去重(LRU 2000) → 信号生命周期标记(RECEIVED状态) → 写入事件队列

**复用**: `rts_signal_receiver.py`(CFA已有) + `signal_models.py`(CFA已有数据类)

**容错**: ZMQ超时→HTTP降级→指数退避重连

---

### 2.6 `_rts_arbitration.py` — L4裁决引擎

**裁决公式**:

```
final_score = (
    fusion_score * 0.45 +
    fcg_semantic * (0.25 + fcg_trust_factor) +
    news_sentiment * 0.10
) * e^(-age_hours/4) + history_win_rate * 0.20

HIGH(≥0.80) → PUSH_ALERT
MEDIUM(0.50-0.80) → LOG_ONLY
LOW(<0.50) → FILTER_OUT
```

**子项实现**:
- `fusion_score`: RTS字段(stars/level/indicator)直接加权计算
- `fcg_semantic`: memo关键词匹配(复用`_fcg_engine.py`)
- `fcg_trust_factor`: 从ChromaDB读取自进化值，默认0.30
- `news_sentiment`: 调`_rts_sentiment.analyze()`，默认0.50
- `history_win_rate`: ChromaDB检索Top-50相似信号→统计胜率
- `time_decay`: 基于memo时间戳的指数衰减

**信号生命周期**: 裁决后标记ARBITRATED状态→写入ChromaDB归档

**容错**: 每子项独立try/except，单子项失败取默认值；整体异常→返回MEDIUM(不丢弃信号)

**依赖**: ChromaDB + _fcg_engine + _rts_sentiment + _event_bus + _write_intent

---

### 2.7 `_rts_sentiment.py` — LLM情感分析

**调用链**: 本地缓存(md5 hash) → 加速代理(8089) → Chat2API(8080) → DeepSeek/GLM

**Prompt**: 含3条Few-shot示例 + 强制JSON输出 + 正则兜底提取

**三层容错**: 超时5s→熔断(5次失败/60s)→默认0.50

**缓存**: key=`{stock_code}_{date}_{content_hash[:8]}` + TTL 1h

**依赖**: _qapi_config(模型链) + _open_accel(加速) + _write_intent(审计)

---

### 2.8 `_rts_signal_push.py` — 信号推送

**双通道**:

| 通道 | 触发 | 内容 |
|------|------|------|
| 企业微信 | HIGH信号 | `[symbol] direction score memo` |
| 桌面悬浮窗 | HIGH信号 | `rts-signal-notify.js` 复用approval-notify.js结构 |

**悬浮窗**: 复用现有审批浮窗的定位/拖动/透明度/始终可见代码，替换内容为股票信号格式

**依赖**: _wechat_approval + _event_bus + rts-signal-notify.js

---

### 2.9 `_rts_pangu_adapter.py` — 盘古适配

盘古(思雅)是24x7在线的CFA Agent，五重角色：

| 角色 | 行为 | 触发 |
|------|------|------|
| 管道调度者 | bridge→arbitration→push全自动 | 每30秒 |
| 质量守门人 | 裁决质量+数据源健康报告 | 每轮后 |
| 自进化驱动 | 收反馈→调FCG因子→写ChromaDB | 用户反馈后 |
| AI tools端点 | `/api/rts/*` 6个查询接口 | GUI/手动 |
| 应急响应者 | 故障自恢复+重启子进程 | gate_daemon异常 |

**AI tools端点**(复用_gui_server.py):

| 端点 | 方法 | 用途 |
|------|------|------|
| `/api/rts/status` | GET | 管道状态 |
| `/api/rts/arbitrate` | POST | 手动裁决 |
| `/api/rts/signal-log` | GET | 裁决历史 |
| `/api/rts/feedback` | POST | 交易反馈→自进化 |
| `/api/rts/source-status` | GET | 数据源健康 |
| `/api/rts/source-switch` | POST | 主备切换 |

---

## 三、复用CFA已有组件

| 组件 | 复用模块 | 方式 |
|------|---------|------|
| `rts_signal_receiver.py` | bridge | import |
| `signal_models.py` | bridge, arbitration | 数据类 |
| `_fcg_engine.py` | arbitration | 关键词匹配 |
| `_qapi_config.py` | sentiment, source(LLM备源) | API配置 |
| `_open_accel.py` | sentiment | 缓存代理 |
| `_event_bus.py` | quality, arbitration, push, pangu | 事件广播 |
| `_write_intent.py` | 全部7模块 | 审计 |
| `_wechat_approval.py` | push | webhook |
| `approval-notify.js` | push(P5) | 悬浮窗UI |
| `ChromaDB` | arbitration, pangu(反馈) | 历史检索+归档 |
| `_enforcement_monitor.py` | pangu, quality | 健康巡检 |
| `gate_daemon.py` | pangu | 异常锁定+恢复 |
| `_backup_all.py` | pangu | 故障前快照 |
| `_gui_server.py` | pangu(端点) | API注册 |
| `_perception.py` | pangu | 资源监控 |
| `requests`(标准库) | source | HTTP反爬 |
| `hashlib/md5`(标准库) | source, cleaner, sentiment | 去重+缓存键 |

**总计: 7个新模块 → 复用15个CFA组件 + 2个标准库。零新pip依赖。**

---

## 四、数据源冗余矩阵

| 数据类型 | 主源 | 备源 | 备源方案 | 就绪 |
|---------|------|------|---------|------|
| 实时行情 | Pytdx TCP | 东方财富HTTP | GET批量报价 | ✅ |
| K线 | Pytdx TCP | 东方财富HTTP | GET日K/周K | ✅ |
| 个股新闻 | 东方财富HTTP | DeepSeek/GLM API | Prompt问新闻 | 🟢 |
| 资金流向 | 东方财富HTTP | — | — | 🟢 |
| 龙虎榜 | 东方财富HTTP | — | — | 🟢 |
| 宏观经济 | 东方财富HTTP | — | GDP/CPI/M2 | ⏸P2 |
| 社交媒体 | — | — | 反爬复杂 | ⏸P2 |

**降级链**: 主源失败→备源→缓存值→空(不阻塞)

---

## 五、反爬防护层

所有HTTP数据源统一走 `AntiCrawlSession`:

| 措施 | 实现 |
|------|------|
| Chrome UA + Accept/Referer/Sec-Ch-Ua | 构造请求前自动注入 |
| HTTP Session复用 | `requests.Session()` 单例 |
| 令牌桶限速 | 默认3次/秒，从config可调 |
| 429/503指数退避 | 1s→2s→4s→8s→放弃 |
| IP代理池预留 | config留接口，当前环境无代理则跳过 |

---

## 六、实施步骤

**总工期**: 10个步骤，预估12天（并行约6天）

### Step 1: `_rts_config.py` (0.5天)
集中配置模块，所有模块共享。
- 输出: `tools/_rts_config.py`
- 验证: `verify_config()` 返回ok

### Step 2: `_rts_source.py` (1.5天)
多源数据采集+反爬+降级。
- 输出: `tools/_rts_source.py`
- 验证: `fetch_news_eastmoney("000001")` 返回有效数据

### Step 3: `_rts_cleaner.py` + `_rts_quality.py` (1天)
清洗管线+质量监控。
- 输出: `tools/_rts_cleaner.py`, `tools/_rts_quality.py`
- 验证: 输入脏数据→输出清洗结果+质量报告

### Step 4: `_rts_sentiment.py` (1天)
LLM情感分析。
- 输出: `tools/_rts_sentiment.py`
- 验证: `analyze("000001", ["利好消息"])` 返回[0,1]分数

### Step 5: `_rts_bridge.py` (1天)
信号桥接+生命周期。
- 输出: `tools/_rts_bridge.py`
- 验证: 从ZMQ/HTTP双通道接收信号→去重入队列

### Step 6: `_rts_arbitration.py` (2天)
L4裁决引擎(核心)。
- 输出: `tools/_rts_arbitration.py`
- 验证: 输入RTSSignal→输出CFADecision(HIGH/MEDIUM/LOW)

### Step 7: `_rts_signal_push.py` + `rts-signal-notify.js` (1天)
信号推送+悬浮窗。
- 输出: `tools/_rts_signal_push.py`, `dist/gui/rts-signal-notify.js`
- 验证: HIGH信号→企微收到+桌面弹窗

### Step 8: `_rts_pangu_adapter.py` + 注册端点 (1.5天)
盘古适配+AI tools端点+集成到cfa_agent。
- 输出: `tools/_rts_pangu_adapter.py`, _gui_server.py(新增6端点), cfa_agent.py(新增_rts_pipeline_cycle)
- 验证: Agent自主巡检30秒→拉取→裁决→推送→反馈闭环

### Step 9: GUI信号流+推送历史（从V6继承）(1天)
在quant TAB实现信号流展示+推送历史。
- 基于V6五大模块设计规格，适配V7-Lite的CPU约束
- 输出: agent.html quant TAB升级（实时信号流卡片 + 推送历史卡片）
- 复用: 现有 rtsPipelineStatus / rtsSignalLog / scanListDisplay
- 验证: 信号到达→GUI实时更新+历史可追溯

### Step 10: GUI交易反馈+回溯+进化监控（从V6继承）(1.5天)
实盘闭环三大模块。
- 信号回溯：日期筛选 + symbol搜索 + 准确率统计
- 交易反馈：交易录入表单 + signal_id强制关联 + 盈亏展示
- 进化监控：indicator_weight/time_decay/fcg_trust参数面板 + 趋势图
- 输出: agent.html quant TAB扩展（新增3个卡片区）
- 验证: 录入模拟交易→盈亏计算正确→信号准确率统计更新

---

## 七、验收标准

| 检查项 | 标准 |
|--------|------|
| 零新pip依赖 | `pip freeze` 无新增 |
| 零GPU | 启动时无CUDA/cuDNN加载 |
| 容错 | 任一数据源挂→管道不崩溃 |
| 白箱 | 每步操作有WriteIntent审计 |
| 配置完整 | 所有参数可调，无硬编码 |
| 信号生命周期 | CREATED→RECEIVED→ARBITRATED→PUSHED→FEEDBACK全追踪 |
| 反馈闭环 | POST feedback→fcg_trust因子变化→下次裁决生效 |
| 内存 | CFA+RTS进程总RSS < 8GB |

---

## 八、待审核

| # | 决策 | 建议 |
|---|------|------|
| 1 | 盘古适配器独立or集成 | 独立模块 |
| 2 | 熔断阈值 | 5次/60s |
| 3 | fcg_semantic 关键词or LLM | 关键词(已有) |
| 4 | 历史回测频率 | 每次裁决 |
| 5 | 信号悬浮窗 | 新建JS |
| 6 | 东方财富限流兜底 | 退避→Pytdx顶上 |
| 7 | TDX DLL恢复 | 不恢复 |
| 8 | 信号生命周期粒度 | 5状态 |
| 9 | 无反馈超时 | 30天→标记TIMEOUT |
| 10 | AI tools端点数量 | 6个 |
| 11 | 实施顺序 | 配置→数据源→清洗→情感→桥接→裁决→推送→盘古 |

---

> **状态**: 最终审核稿。11个决策点确认后，按 §六 Step 1→8 编码。
