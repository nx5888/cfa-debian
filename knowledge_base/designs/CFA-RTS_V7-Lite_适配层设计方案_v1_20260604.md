# CFA-RTS V7-Lite 适配层设计方案

> **版本**: v3.0
> **日期**: 2026-06-04
> **修订**: v1草案→v2补回多源冗余+反爬→v3补回清洗管线+质量监控+自进化闭环+AI tools
> **性质**: 待审核设计方案（批准后启动编码）

---

## 一、设计原则

| 原则 | 说明 |
|------|------|
| **复用优先** | CFA已有组件+H5接口，不重复造轮子 |
| **依赖自举** | 零新增pip依赖，纯requests+CFA内建 |
| **多源冗余** | 每类数据至少主+备两个来源，自动切换 |
| **反爬防护** | Chrome UA伪装+单连接复用+令牌桶限速+指数退避 |
| **零硬编码** | 所有配置从`_rts_config.py`集中读取 |
| **容错优先** | 三层保护：超时→熔断→兜底默认值 |
| **白箱操作** | 全链路WriteIntent审计+结构化日志 |

---

## 二、数据源体系（从V7完整版还原）

### 2.1 四类数据源冗余矩阵

Lite版自宫时砍掉了大量不需要GPU的数据源。以下从完整版还原，全部零新依赖：

| 数据类型 | 主源 | 备源 | 方案 | 就绪度 |
|---------|------|------|------|--------|
| **实时行情** | Pytdx TCP协议 | 东方财富 HTTP | RTS已有+HTTP GET备份 | ✅ 90% |
| **K线历史** | Pytdx TCP协议 | 东方财富 HTTP | RTS已有+批量GET | ✅ 90% |
| **个股新闻** | 东方财富 HTTP | DeepSeek/GLM API | 爬取+LLM提取 | 🟢 新写 |
| **资金流向** | 东方财富 HTTP | — | HTTP GET解析 | 🟢 新写 |
| **龙虎榜** | 东方财富 HTTP | — | HTTP GET解析 | 🟢 新写 |
| **宏观经济** | 东方财富 HTTP | — | GDP/CPI/M2批量GET | ⏸ P2 |
| **社交媒体** | — | — | 雪球/股吧反爬复杂，P2 | ⏸ P2 |

**行情双保险**: Pytdx为主(已成熟)，东方财富HTTP为备(同接口可拉批量股票实时报价)。任一路断了自动切另一路。

### 2.2 反爬防护策略

东方财富不是交易所级别风控，但裸奔请求仍会被封IP。所有HTTP数据源统一走三层防护：

| 层级 | 措施 | 实现 |
|------|------|------|
| **身份伪装** | Chrome 最新UA + 完整Accept/Referer/Sec-Ch-Ua头 | `_rts_source.py` 构造请求前自动注入 |
| **连接管理** | HTTP Session复用，不每次新建TCP连接 | `requests.Session()` 单例 |
| **频率控制** | 令牌桶，默认每秒≤3次 | 从`ANTI_CRAWL`配置段读取 |
| **指数退避** | 429/503/超时 → 等1s→2s→4s→8s→放弃 | `_exponential_backoff()` 装饰器 |
| **IP轮换** | 预留接口，当前环境无代理池则跳过 | 配置段留`proxy_list`字段 |

### 2.3 数据源备份与降级链

```
行情请求:
  Pytdx TCP → [失败] → 东方财富HTTP → [失败] → 返回最后缓存值

新闻请求:
  东方财富HTTP → [失败] → DeepSeek/GLM API ("XX股票今日新闻") → [失败] → 空列表(不影响裁决)

资金流请求:
  东方财富HTTP → [失败] → 跳过(资金流非裁决核心输入)
```

每个数据源的失败独立计数。连续失败超阈值触发告警但不阻塞整体管道。

---

## 三、架构总览

```
┌─── 外部数据源 (L1+L2) ─────────────────────────────────────────┐
│                                                                  │
│  行情: Pytdx(TCP) [主] + 东方财富(HTTP) [备]                    │
│  新闻: 东方财富(HTTP) [主] + DeepSeek API [备]                  │
│  资金: 东方财富(HTTP) [主]                                      │
│                                                                  │
│  _rts_source.py ← 多源采集 + 反爬 + 降级 + 缓存                │
└──────────────────┬───────────────────────────────────────────────┘
                   │ 标准化数据流
                   ▼
┌─── RTS 信号生成 (L3) ───────────────────────────────────────────┐
│  indicators.py → data_server.py → ZMQ:5557 / HTTP:8765          │
│  已有，直接复用                                                  │
└──────────────────┬───────────────────────────────────────────────┘
                   │ RTS信号
                   ▼
┌─── CFA 适配层 (L4+L5, 新增) ────────────────────────────────────┐
│                                                                  │
│  _rts_bridge.py          → 信号接收+去重+入队列                 │
│  _rts_arbitration.py     → L4裁决 fusion+FCG+history+news       │
│  _rts_sentiment.py       → LLM情感分析(复用_qapi_config)        │
│  _rts_signal_push.py     → 企微+桌面悬浮窗双通道                │
│  _rts_pangu_adapter.py   → 盘古24x7管道调度+异常恢复            │
│                                                                  │
│  全链路 → WriteIntent审计 → gate_daemon巡检 → auto_recover      │
└──────────────────┬───────────────────────────────────────────────┘
                   │ 裁决结果
                   ▼
┌─── 展示与推送 (L5) ─────────────────────────────────────────────┐
│  HIGH信号 → 企微webhook + 桌面悬浮窗(rts-signal-notify.js)       │
│  MEDIUM/LOW → ChromaDB归档 + API日志                            │
└──────────────────────────────────────────────────────────────────┘
```

---

## 四、新增模块详细设计

### 4.1 `_rts_source.py` — 多源数据采集（v2新增）

**职责**: 封装所有外部HTTP数据源，统一接口，内置反爬+降级+缓存。

**数据源接口**(每个源都是一对`fetch_xxx`函数，主备版本):

```
fetch_quote_eastmoney(symbols) → List[Quote]         # 东方财富实时行情（备）
fetch_news_eastmoney(symbol, days=3) → List[News]    # 东方财富个股新闻（主）
fetch_news_llm(symbol) → List[News]                  # DeepSeek API问新闻（备）
fetch_moneyflow_eastmoney(symbol) → MoneyFlow        # 东方财富资金流向（主）
fetch_billboard_eastmoney() → List[Billboard]        # 东方财富龙虎榜（主）
```

**反爬实现**:
```python
class AntiCrawlSession:
    HEADERS = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/125.0.0.0 Safari/537.36",
        "Accept": "text/html,application/json, application/xhtml+xml,*/*",
        "Accept-Language": "zh-CN,zh;q=0.9",
        "Referer": "https://quote.eastmoney.com/",
        "Sec-Ch-Ua": '"Chromium";v="125","Google Chrome";v="125"',
    }

    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update(self.HEADERS)
        self.token_bucket = TokenBucket(rate=3.0)  # 每秒≤3次
        self._fail_counts = {}

    def get(self, url, source_name):
        self.token_bucket.consume()  # 阻塞直到令牌可用
        for attempt in exponential_backoff():
            try:
                resp = self.session.get(url, timeout=10)
                if resp.status_code == 200:
                    self._fail_counts[source_name] = 0
                    return resp.json()
                if resp.status_code in (429, 503):
                    raise RateLimitError
            except (RateLimitError, RequestException):
                continue
        raise SourceUnavailableError
```

### 4.2 `_rts_config.py` — 集中配置

**新增段**:
```python
ANTI_CRAWL = {
    "ua": "Chrome 125.0.0.0 / Win10 x64",
    "rate_limit": 3.0,              # 每秒最大请求数
    "backoff_base": 1.0,            # 退避基数(秒)
    "backoff_max": 16.0,            # 退避上限(秒)
    "backoff_attempts": 4,          # 最大重试次数
    "proxy_list": [],               # IP代理池(可选)
    "cookie_cache_enabled": True,
}

DATA_SOURCES = {
    "quote": {"primary": "pytdx", "backup": "eastmoney_http"},
    "news":  {"primary": "eastmoney_http", "backup": "llm_api"},
    "moneyflow": {"primary": "eastmoney_http", "backup": None},
    "billboard": {"primary": "eastmoney_http", "backup": None},
}
```

### 4.3 `_rts_bridge.py` — 信号桥接

不变，从V1保留。

### 4.4 `_rts_arbitration.py` — L4裁决引擎

从V1保留，权重恢复V7完整版（LLM API替代了FinBERT，新闻权重可回到0.10）：

```python
final_score = (
    fusion_score * 0.45 +
    fcg_semantic * (0.25 + fcg_trust_factor) +
    news_sentiment * 0.10             # ← 恢复V7原权重(0.05→0.10)
) * time_decay + history_win_rate * 0.20
```

### 4.5 `_rts_sentiment.py` — LLM情感分析

从V1保留。

### 4.6 `_rts_signal_push.py` — 信号推送

从V1保留。

### 4.7 `_rts_pangu_adapter.py` — 盘古适配（补全版）

盘古(思雅)作为24x7在线Agent，是全域加工厂的**调度中枢+守夜人**。V7完整版已明确定位，Lite自宫时未删但描述不足——补全。

**五重角色**:

| 角色 | 行为 | 触发 | 依赖 |
|------|------|------|------|
| **管道调度者** | 拉取信号→裁决→推送，全自动化 | 每30秒 | bridge+arbitration+push |
| **质量守门人** | 裁决结果异常检测、数据源健康报告 | 每轮裁决不通过率>30%告警 | quality+enforcement |
| **自进化驱动** | 收集实盘反馈→调整FCG信任因子→写MEMORY | 用户标记买卖结果后 | ChromaDB+write_intent |
| **AI tools 端点** | 提供 `/api/rts/*` 查询接口，复用_gui_server已有AI tools模式 | GUI查询/手动触发 | _gui_server |
| **应急响应者** | 管道任意环节故障→自动重启子进程→写审计 | gate_daemon巡检异常 | gate+self_healing |

**AI tools端点**(复用_gui_server.py现有AI tools体系):
```
GET  /api/rts/status         → 管道状态(signals_pending, last_arbitration, source_health, errors)
POST /api/rts/arbitrate      → 手动触发一次裁决
GET  /api/rts/signal-log     → 查询最近裁决历史
POST /api/rts/feedback       → 用户提交交易反馈(符号/结果/备注) → 写入ChromaDB + 更新FCG信任因子
GET  /api/rts/source-status   → 各数据源健康状态(主/备)
POST /api/rts/source-switch  → 手动切换数据源(主↔备)
```

### 4.8 `_rts_cleaner.py` — 数据清洗管线（v3补回）

**职责**: 从V7完整版还原L2信息加工层的数据清洗管线。纯CPU运算，Lite版误删。

**复用**: RTS已有16个指标输出格式，ChromaDB数据模式

**清洗管线**:
```python
class DataCleaner:
    def clean_quotes(self, raw: pd.DataFrame) -> pd.DataFrame:
        """行情清洗: 去重(timestamp+symbol) + 缺失填充(ffill) + 异常检测(pct_change>10%)"""

    def clean_news(self, news: List[dict]) -> List[dict]:
        """新闻清洗: 去重(title_hash) + 空内容过滤 + 日期格式化"""

    def clean_signals(self, signals: List[RTSSignal]) -> List[RTSSignal]:
        """信号清洗: 去重(symbol+timestamp+indicator) + stars合法性校验 + direction有效性"""
```

**容错**: 清洗失败→输出原始数据，不阻断管线。异常标记写入日志。

### 4.9 `_rts_quality.py` — 数据质量监控（v3补回）

**职责**: 监控数据源质量、裁决准确率、管道延迟。纯CPU，零新依赖。

**监控维度**:
```python
class QualityMonitor:
    def check_source_health(self) -> dict:
        """各数据源: 成功率、延迟、数据新鲜度"""

    def check_arbitration_quality(self) -> dict:
        """裁决质量: HIGH信号占比、fusion_score分布、time_decay均值"""

    def check_pipeline_latency(self) -> dict:
        """管道延迟: source→bridge→arbitration→push 各段耗时"""
```

**告警规则**: 任一指标连续3次超阈值 → 推事件总线 + 盘古介入恢复

### 4.10 信号生命周期追踪（集成到arbitration）

**职责**: 每个信号从生成到用户反馈的完整生命周期，V7完整版设计已含，Lite误删。

```python
class SignalLifecycle:
    CREATED → RECEIVED → ARBITRATED → PUSHED → FEEDBACK_RECEIVED

    def track(self, signal_id, stage, metadata):
        """记录信号状态变更 → WriteIntent审计 + ChromaDB归档"""

    def get_history(self, signal_id) -> dict:
        """查询信号完整历史"""
```

### 4.11 交易反馈闭环（集成到pangu）

**职责**: 用户标记买卖结果→更新FCG信任因子→ChromaDB写回→自进化。

```
用户点击"买入成功"/"买入失败" 
  → POST /api/rts/feedback {signal_id, result, note}
  → ChromaDB更新该信号的metadata.result
  → 重新计算该signal类型的history_win_rate
  → 调整fcg_trust_factor(±0.05)
  → 写WriteIntent记录
```

---

## 五、复用清单（修订）

| 已有组件 | 被哪些新模块复用 | 方式 |
|---------|----------------|------|
| `rts_signal_receiver.py` | bridge | import |
| `signal_models.py` | bridge, arbitration | 数据类 |
| `_fcg_engine.py` | arbitration | 关键词匹配 |
| `_qapi_config.py` | sentiment, source(LLM备源) | API配置 |
| `_open_accel.py` | sentiment | 缓存代理 |
| `_event_bus.py` | arbitration, push, pangu | 事件广播 |
| `_write_intent.py` | 全部模块 | 审计 |
| `_wechat_approval.py` | push | webhook |
| `approval-notify.js` | push(P5) | 悬浮窗UI |
| `ChromaDB` | arbitration | 历史检索 |
| `_enforcement_monitor.py` | pangu | 健康巡检 |
| `gate_daemon.py` | pangu | 异常锁定 |
| `_backup_all.py` | pangu | 故障前快照 |
| `_gui_server.py` | 全部 | API端点 |
| `_perception.py` | pangu | 资源监控 |
| `requests` (标准库) | source(反爬) | HTTP客户端 |
| `hashlib/md5` (标准库) | source/sentiment | 缓存键 |

**零新增pip依赖。**

---

## 六、文件清单（修订）

| 文件 | 类型 | 行数 | 说明 |
|------|------|------|------|
| `_rts_config.py` | 配置 | ~220 | +ANTI_CRAWL+DATA_SOURCES+SIGNAL_LIFECYCLE段 |
| `_rts_source.py` | 数据源 | ~300 | 多源采集+反爬+降级+缓存 |
| `_rts_cleaner.py` | 清洗 | ~150 | **v3补回** 行情/新闻/信号清洗管线 |
| `_rts_quality.py` | 质量 | ~120 | **v3补回** 数据源/裁决/管道质量监控 |
| `_rts_bridge.py` | 桥接 | ~180 | 信号接收+去重+生命周期追踪 |
| `_rts_arbitration.py` | 裁决 | ~300 | fusion+FCG+history+news+signal_lifecycle |
| `_rts_sentiment.py` | 情感 | ~150 | LLM API情感分析 |
| `_rts_signal_push.py` | 推送 | ~120 | 企微+悬浮窗 |
| `_rts_pangu_adapter.py` | 盘古 | ~280 | **补全** 管道调度+质量+自进化+AI tools+反馈 |
| `rts-signal-notify.js` | 前端 | ~100 | 信号推送悬浮窗 |
| **合计** | | **~1920行** | |

修改已有文件:
- `_gui_server.py` → 新增4个API端点(~40行)
- `cfa_agent.py` → 新增`_rts_pipeline_cycle()`(~30行)

---

## 七、待审核决策点

| # | 问题 | 建议 |
|---|------|------|
| 1 | 盘古适配器独立模块还是集成主循环？ | 独立模块，cfa_agent调`run_cycle()` |
| 2 | 熔断阈值 | 5次失败/60秒冷却 |
| 3 | fcg_semantic 关键词 vs LLM API？ | 关键词兜底，API增强后期加 |
| 4 | 历史回测频率 | 每次裁决检索Top-50 |
| 5 | 信号悬浮窗 | 新建`rts-signal-notify.js`，复用approval-notify.js结构 |
| 6 | 东方财富反爬——无代理池时的兜底 | 被限流→等退避→仍失败→Pytdx备源顶上 |
| 7 | Pytdx DLL备份要不要恢复 | Pytdx IP池+东方财富HTTP备源已够用，不恢复DLL |
| 8 | 信号生命周期追踪粒度 | 5个状态(CREATED→RECEIVED→ARBITRATED→PUSHED→FEEDBACK) |
| 9 | 交易反馈闭环——用户不反馈怎么办 | 30天后未反馈→标记TIMEOUT→history_win_rate不更新 |
| 10 | AI tools端点总数量 | 6个(GET status/ POST arbitrate/ GET signal-log/ POST feedback/ GET source-status/ POST source-switch) |

---

> **状态**: 待用户审核v2.0。批准后按此方案编码。
