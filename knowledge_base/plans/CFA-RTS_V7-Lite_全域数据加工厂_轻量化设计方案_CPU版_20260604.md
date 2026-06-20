# CFA-RTS V7-Lite 全域数据加工厂 轻量化设计方案（CPU版）

> **版本**：V7-Lite-CPU（轻量化降级版）  
> **创建时间**：2026-06-04  
> **适用硬件**：超极本 i5-1035G4 + 无独显 + 16GB内存  
> **设计原则**：全API化 + 零本地大模型 + 零GPU依赖  
> **审计状态**：✅ 基于Qwen3.7-Max审查意见重构  
> **工期评估**：20天MVP闭环（原32天→45-60天完整版）  
> **文档性质**：正式设计方案（可直接指导编码）

---

## 📋 降级背景

### 🚨 致命问题：硬件-软件错位

**原V7设计假设**：
- ❌ GPU服务器（显存>4GB）
- ❌ 本地FinBERT+BGE-M3双模型（3.5GB）
- ❌ 32天工期（基于代码已有30%+GPU就绪）

**实际物理环境**：
- ✅ 超极本 i5-1035G4（4核8线程，1.1GHz）
- ✅ 无独立显卡（仅Intel UHD集成显卡）
- ✅ 16GB内存（ChromaDB+ZMQ+LLM代理+CFA已占用较多）
- ✅ 代码完成度约20%（L3 RTS成熟，L4逻辑空）

**结论**：原V7方案**完全不可行**，必须进行**轻量化降级**。

---

## 一、V7-Lite核心调整

### 1.1 设计原则

| 原则 | 说明 | 优先级 |
|------|------|--------|
| **全API化** | 所有AI推理走DeepSeek/GLM API，零本地大模型 | P0 |
| **零GPU依赖** | 移除所有GPU监控/显存管理代码 | P0 |
| **最小闭环** | 通达信→RTS→CFA基础仲裁→企微推送 | P0 |
| **解耦新闻依赖** | news_sentiment_score默认0.5，L2 API化后再增强 | P1 |
| **缓存优先** | 利用_open_accel.py缓存代理降低API延迟 | P0 |

### 1.2 P1-P7适配性修正矩阵

| 层级 | 原设计 (V7) | 实际情况 | 修正后执行方案 (V7-Lite) | 优先级 |
|------|------------|---------|------------------------|--------|
| **P1 L1** | 通达信+新浪+故障切换 | 通达信成熟，新浪为零 | ✅ 仅保留通达信。新浪接入移至Phase 9。故障切换复用TDX连接池。 | P0 |
| **P2 L2** | FinBERT+BGE-M3 (GPU) | 零代码+无独显 | ✅ 砍掉本地模型。情感分析改用DeepSeek/GLM API；向量化用ChromaDB默认。移除所有GPU监控代码。 | P1 |
| **P3 L3** | RTS成熟模块 | 2208行指标+3007行服务 | ✅ 直接复用。无需修改，作为V7的稳固基座。 | ✅ 已完成 |
| **P4 L4** | 裁决公式+FCG+回测 | Schema就位，逻辑空 | ✅ 最高优先级。先实现fusion+history基础版，news项暂用API结果填充，fcg_semantic用关键词匹配兜底。 | P0 |
| **P5 L5** | 5大模块+实盘反馈 | GUI框架在，TAB空壳 | ✅ 最小化展示。先打通RTS→CFA→企微推送链路，GUI TAB开发后置。 | P1 |
| **P6 基建** | PG+Redis+Supervisor | ChromaDB+ZMQ+TaskSch | ✅ 维持现状。ZeroMQ替代Redis Streams，Windows任务计划替代Supervisor，不引入PG/Redis。 | ✅ 已适配 |
| **P7 模型** | 本地双模型 (3.5GB) | LLM代理可用，无GPU | ✅ 全API化。利用_open_accel.py缓存代理降低API延迟，替代本地推理。 | P0 |

---

## 二、L2信息加工层（重构版）

### 2.1 情感分析（API化）

```python
# ❌ 旧设计（有GPU依赖）
class NewsSentimentAnalyzer:
    def __init__(self):
        self.finbert = AutoModelForSequenceClassification.from_pretrained("ProsusAI/finbert")

# ✅ 新设计（全API化）
class LLMSentimentAnalyzer:
    """
    基于LLM API的新闻情感分析器
    
    调用方式：通过Chat2API调用DeepSeek/GLM
    输出格式：JSON {"score": 0.8, "label": "positive"}
    延迟：1-3秒（需设置超时熔断）
    缓存：利用_open_accel.py缓存相同请求
    """
    
    def __init__(self):
        self.api_client = Chat2APIClient()
        self.cache = {}  # 缓存：{stock_code+date: sentiment}
    
    def analyze_sentiment(self, news_list: List[NewsArticle]) -> float:
        """
        分析新闻情感
        
        流程：
        1. 检查缓存
        2. 构造Prompt
        3. 调用LLM API
        4. 解析JSON输出
        5. 归一化到[0,1]
        """
        # 1. 检查缓存
        cache_key = f"{news_list[0].stock_code}_{news_list[0].date}"
        if cache_key in self.cache:
            return self.cache[cache_key]
        
        # 2. 构造Prompt
        news_text = "\n".join([n.title for n in news_list[:5]])
        prompt = f"""
        请分析以下股票新闻的情感倾向，返回JSON格式：
        {{"score": 0.0-1.0, "label": "positive/neutral/negative"}}
        
        新闻：
        {news_text}
        
        评分标准：
        - 1.0: 极度利好
        - 0.5: 中性
        - 0.0: 极度利空
        """
        
        # 3. 调用LLM API（设置超时5秒）
        try:
            response = self.api_client.chat(
                messages=[{"role": "user", "content": prompt}],
                timeout=5
            )
            
            # 4. 解析JSON
            result = json.loads(response.choices[0].message.content)
            score = result["score"]
            
        except Exception as e:
            logger.warning(f"LLM API调用失败，返回中性值: {e}")
            score = 0.5  # 超时熔断
        
        # 5. 归一化到[0,1]（API已返回[0,1]，无需再次归一化）
        score = max(0.0, min(1.0, score))
        
        # 6. 缓存
        self.cache[cache_key] = score
        
        return score
```

### 2.2 向量化（轻量模型）

```python
# ❌ 旧设计（BGE-M3，3GB显存）
class NewsEmbedder:
    def __init__(self):
        self.bge_embedder = SentenceTransformer('BAAI/bge-m3')  # 3GB

# ✅ 新设计（轻量模型，<100MB CPU友好）
class LightEmbedder:
    """
    轻量级向量化器
    
    模型选择：
    - 选项1：bge-small-zh-v1.5（<100MB，CPU友好）
    - 选项2：all-MiniLM-L6-v2（80MB，CPU友好）
    - 选项3：保留ChromaDB默认embedding函数
    
    显存占用：0（纯CPU）
    内存占用：<200MB
    """
    
    def __init__(self):
        # 检查ChromaDB当前使用的embedding函数
        # 若是CPU友好模型则保留，否则替换
        self.embedder = SentenceTransformer(
            'BAAI/bge-small-zh-v1.5',  # <100MB
            device='cpu'  # 强制CPU
        )
    
    def embed_news(self, news_list: List[NewsArticle]) -> List[List[float]]:
        """新闻向量化（纯CPU）"""
        texts = [f"{news.title} {news.content}" for news in news_list]
        embeddings = self.embedder.encode(texts)
        return embeddings.tolist()
```

### 2.3 数据清洗（保留）

```python
# ✅ 保留原设计（纯CPU运算，不受硬件限制）
class DataCleaner:
    """数据清洗器（纯CPU，无GPU依赖）"""
    
    def remove_duplicates(self, data: pd.DataFrame) -> pd.DataFrame:
        return data.drop_duplicates(subset=['timestamp', 'stock_code'], keep='last')
    
    def fill_missing(self, data: pd.DataFrame, method: str='ffill') -> pd.DataFrame:
        return data.fillna(method='ffill')
    
    def detect_anomalies(self, data: pd.DataFrame) -> pd.DataFrame:
        data['anomaly_flag'] = False
        data['price_change'] = data['close'].pct_change()
        data.loc[data['price_change'].abs() > 0.1, 'anomaly_flag'] = True
        return data
```

---

## 三、L4仲裁层（解耦新闻依赖）

### 3.1 裁决公式（降级版）

```python
# V7-Lite 裁决公式（解耦新闻依赖）
final_score = (
    fusion_score * 0.55 +                    # 多维信号融合（权重增加）
    fcg_semantic * (0.3 + fcg_trust_factor)  # FCG语义信任（关键词兜底）
    news_sentiment_score * 0.05              # 新闻情绪（默认0.5，可选增强）
) * time_decay + history_win_rate * 0.1      # 历史胜率
```

**降级说明**：
- ✅ news_sentiment_score默认0.5（中性值），不阻塞主流程
- ✅ fcg_semantic使用关键词匹配逻辑（已有_fcg_engine.py）
- ✅ 新闻项权重降至0.05（原0.1），API化后可提升至0.1

### 3.2 新闻情绪默认值策略

```python
def get_news_sentiment_fallback(stock_code: str) -> float:
    """
    获取新闻情绪（降级策略）
    
    优先级：
    1. 检查LLM API缓存
    2. 调用LLM API（超时5秒）
    3. 返回默认值0.5（中性）
    """
    # 1. 检查缓存
    if stock_code in sentiment_cache:
        return sentiment_cache[stock_code]
    
    # 2. 调用LLM API
    try:
        analyzer = LLMSentimentAnalyzer()
        score = analyzer.analyze_sentiment(query_news(stock_code))
        sentiment_cache[stock_code] = score
        return score
    except Exception as e:
        logger.warning(f"新闻情感分析失败，返回中性值: {e}")
        return 0.5  # 超时熔断
```

### 3.3 FCG语义验证（关键词兜底）

```python
def compute_fcg_semantic_fallback(memo: str) -> float:
    """
    FCG语义验证（关键词匹配兜底）
    
    优先级：
    1. 使用_fcg_engine.py已有关键词匹配逻辑
    2. API语义相似度（后续增强）
    """
    # 已有逻辑：关键词匹配
    keyword_score = _fcg_engine.keyword_matching(memo)
    
    # 后续增强：API语义相似度
    # similarity_score = llm_semantic_similarity(memo, news_context)
    # fcg_semantic = keyword_score * 0.6 + similarity_score * 0.4
    
    # 当前：仅使用关键词匹配
    return keyword_score
```

### 3.4 历史回测（立即启动）

```python
class HistoryBacktester:
    """
    历史回测引擎（纯数据库操作，可立即启动）
    
    数据源：ChromaDB 4554条向量
    功能：检索相似信号，统计胜率
    """
    
    def backtest_win_rate(self, signal: Signal) -> float:
        """
        回测历史胜率
        
        流程：
        1. 向量化当前信号
        2. ChromaDB检索Top-K相似信号
        3. 统计胜率
        4. 返回胜率
        """
        # 1. 向量化
        embedding = self.embed_signal(signal)
        
        # 2. 检索Top-K
        results = self.chroma_collection.query(
            query_embeddings=[embedding],
            n_results=50
        )
        
        # 3. 统计胜率
        total = len(results['metadatas'][0])
        wins = sum(1 for m in results['metadatas'][0] if m.get('result') == 'win')
        
        win_rate = wins / total if total > 0 else 0.5
        
        return win_rate
```

---

## 四、L1数据源层（最小化）

### 4.1 通达信行情（保留）

```python
# ✅ 保留现有通达信接入（已成熟）
class TDXClient:
    """通达信行情客户端（已成熟，直接复用）"""
    
    def get_realtime_quote(self, stock_code: str) -> Quote:
        # 已有实现，无需修改
        pass
```

### 4.2 新浪财经（降级）

```python
# ❌ 旧设计：Phase 0接入（3天）
# ✅ 新设计：移至Phase 9（非阻塞）

# 原因：
# 1. 当前新浪接入代码为零
# 2. 爬虫反爬策略调试耗时
# 3. 不影响最小闭环验证
```

### 4.3 故障切换（简化）

```python
# 简化版：仅保留TDX连接池复用
class SimpleFailoverManager:
    """简化故障切换管理器"""
    
    def get_quote(self, stock_code: str) -> Quote:
        """获取行情（单源，无切换）"""
        tdx = TDXClient()
        return tdx.get_realtime_quote(stock_code)
        
        # 后续增强：多源切换
        # if tdx失败:
        #     return sina.get_quote(stock_code)
```

---

## 4.5 从V6恢复的关键设计（待审）

> **背景**：以下四个设计在V6中完整存在，V7-Lite因"轻量化"被砍。经评估，这些设计不增加资源消耗（纯逻辑层），但显著提升系统完整性。

### 4.5.1 信号状态机（含SUSPENDED）

```python
class SignalState(Enum):
    NEW = "new"            # 新产生信号，等待裁决
    PROCESSING = "processing"  # 裁决中
    COMPLETED = "completed"    # 裁决完成
    SUSPENDED = "suspended"    # 跨交易日/非交易时段挂起
    EXPIRED = "expired"        # 超时过期
    ARCHIVED = "archived"      # 已归档

class SignalLifecycle:
    """
    V6设计的信号生命周期管理。
    不依赖PostgreSQL——用ChromaDB metadata + 内存状态机实现。
    """
    
    VALID_TRANSITIONS = {
        SignalState.NEW:        [SignalState.PROCESSING, SignalState.SUSPENDED, SignalState.EXPIRED],
        SignalState.PROCESSING: [SignalState.COMPLETED, SignalState.EXPIRED],
        SignalState.SUSPENDED:  [SignalState.PROCESSING, SignalState.EXPIRED],
        SignalState.COMPLETED:  [SignalState.ARCHIVED],
    }
    
    def transition(self, signal_id: str, new_state: SignalState) -> bool:
        """状态转换（含合法性校验）"""
        if new_state in self.VALID_TRANSITIONS.get(self.current_state, []):
            self.current_state = new_state
            self._log_transition(signal_id, new_state)
            return True
        return False
```

### 4.5.2 非交易日处理逻辑

```python
class TradingCalendar:
    """
    交易日历（不依赖外部API，硬编码中国节假日）
    兼容V7-Lite：零依赖，启动时从JSON文件加载
    """
    
    def __init__(self):
        self.holidays = self._load_holidays()  # _cache/trading_calendar.json
    
    def is_trading_day(self, dt: datetime) -> bool:
        """判断是否为交易日"""
        if dt.weekday() >= 5:  # 周六日
            return False
        if dt.strftime("%Y-%m-%d") in self.holidays:
            return False
        return True
    
    def next_trading_day(self, dt: datetime) -> datetime:
        """获取下一个交易日"""
        next_day = dt + timedelta(days=1)
        while not self.is_trading_day(next_day):
            next_day += timedelta(days=1)
        return next_day

# 信号处理：非交易时段产生的信号自动SUSPENDED
# 周一开盘时批量RESUME → PROCESSING
```

### 4.5.3 自进化熔断机制（从V6恢复）

```python
class EvolutionCircuitBreaker:
    """
    三大自进化维度的熔断保护。
    V6详细设计，V7只保留了简单描述。
    """
    
    def __init__(self):
        self.breakers = {
            "indicator_weight": {"failures": 0, "max_failures": 3, "cooldown_hours": 24},
            "time_decay":       {"failures": 0, "max_failures": 5, "cooldown_hours": 72},
            "fcg_trust_factor": {"failures": 0, "max_failures": 2, "cooldown_hours": 168},  # 最敏感
        }
        self.last_triggered = {}
    
    def check(self, dimension: str) -> bool:
        """熔断检查：是否允许本次进化"""
        cb = self.breakers.get(dimension)
        if not cb: return True
        
        # 超时自动恢复
        last = self.last_triggered.get(dimension, 0)
        if time.time() - last > cb["cooldown_hours"] * 3600:
            cb["failures"] = 0
        
        return cb["failures"] < cb["max_failures"]
    
    def record_result(self, dimension: str, win_rate_after: float, win_rate_before: float):
        """记录进化结果——变差则累计失败次数"""
        if win_rate_after < win_rate_before * 0.9:  # 胜率下降超10%
            self.breakers[dimension]["failures"] += 1
            self.last_triggered[dimension] = time.time()
```

### 4.5.4 信号准确率统计算法（支撑GUI交易反馈模块）

```python
class SignalAccuracyTracker:
    """
    信号准确率统计（V6详细规格）。
    数据存储：ChromaDB metadata（不需要PostgreSQL）。
    """
    
    def __init__(self, chroma_collection):
        self.collection = chroma_collection
    
    def calculate_win_rate(self, symbol: str = None, signal_level: str = None, 
                           days: int = 30) -> dict:
        """
        计算胜率。
        公式：win_rate = verified_wins / total_verified_signals
        
        Args:
            symbol: 股票代码（None=全部）
            signal_level: HIGH/MEDIUM/LOW（None=全部）
            days: 回溯天数
        """
        cutoff = time.time() - days * 86400
        filters = {"_ts": {"$gte": cutoff}, "verified": True}
        if symbol: filters["symbol"] = symbol
        if signal_level: filters["level"] = signal_level
        
        results = self.collection.get(where=filters)
        
        wins = sum(1 for r in results.get("metadatas", []) 
                   if r.get("pnl", 0) > 0)
        total = len(results.get("ids", []))
        
        return {
            "win_rate": round(wins / total * 100, 1) if total > 0 else 0,
            "total_verified": total,
            "verified_wins": wins,
            "period_days": days
        }
    
    def mark_signal_result(self, signal_id: str, pnl: float, verified: bool = True):
        """标记信号的实际交易结果（GUI交易反馈调用）"""
        self.collection.update(
            ids=[signal_id],
            metadatas=[{"pnl": pnl, "verified": verified, "verified_at": time.time()}]
        )

### 5.1 企微推送（优先 P0）

```python
# ✅ 优先实现：RTS→CFA→企微推送
class WeComPusher:
    """企业微信推送（最小化实现）"""
    
    def push_signal(self, signal: Signal, final_score: float):
        """推送信号到企业微信"""
        if final_score >= 0.8:
            message = f"🔴 HIGH信号\n{signal.display_id}\n得分：{final_score:.2f}"
            self.send_wechat(message)
```

### 5.2 GUI TAB（从V6继承5大模块，适配V7-Lite）

> **设计原则**：V6的5大模块全部保留，不砍功能。V7-Lite只做工程适配（去除GPU依赖、API化、内存约束），不做功能减法。

#### 模块1：实时信号流

```
RTS原始信号 → CFA仲裁过程 → 最终裁决 → GUI实时刷新（1秒）
```

- 展示字段：signal_id、symbol、方向、融合得分、FCG语义、新闻情绪、最终得分、信号级别
- 信号级别颜色：HIGH(红) / MEDIUM(橙) / LOW(灰)
- 实现：复用现有 quant TAB 的信号管道状态 + 卡牌网格布局，新增实时信号流列表

#### 模块2：实盘交易反馈

```
交易录入 → 强制关联signal_id → 盈亏计算 → 信号准确率统计
```

- 强制signal_id关联：录入交易时自动填充最近24小时候选信号，不允许手动输入
- 盈亏展示：买入价/卖出价/盈亏金额/盈亏百分比
- 信号准确率：按symbol统计胜率，按signal级别统计命中率
- 实现：quant TAB 新增"交易反馈"卡片，表单 + 统计表格

#### 模块3：信号回溯验证

```
历史信号查询 → 准确率回溯 → 失败案例分析
```

- 日期选择器 + symbol筛选
- 回溯展示：信号时间、方向、得分、是否实盘验证、盈亏结果
- 失败案例标记：标记为"假信号"并记录原因
- 实现：quant TAB 新增"信号回溯"卡片，日期筛选 + 列表展示

#### 模块4：自进化监控面板

```
indicator_weight调整日志 → time_decay优化记录 → fcg_trust_factor优化记录 → 准确率趋势图
```

- 三大自进化维度实时展示当前值和调整方向
- 准确率趋势图：7日/30日/90日滑动窗口
- 模型版本管理：记录每次自进化前后的参数快照
- 实现：quant TAB 新增"进化监控"卡片，折线图 + 参数表

#### 模块5：推送历史

```
HIGH/MEDIUM/LOW信号列表 → 推送时间 → 推送渠道 → 用户确认状态
```

- 企微推送记录：推送时间、信号内容、用户是否已读/确认
- 桌面悬浮窗推送记录（如有）
- 实现：quant TAB 新增"推送历史"卡片，与企微推送联动

### 5.3 GUI实现优先级

| 优先级 | 模块 | 说明 |
|--------|------|------|
| P0 | 企微推送 | RTS→CFA→企微，打通推送链路 |
| P1 | 信号流 + 推送历史 | 基础可视化，quant TAB 现有管道状态升级 |
| P2 | 交易反馈 + 信号回溯 | 实盘闭环，需signal_id关联机制 |
| P3 | 自进化监控 | 依赖积累足够实盘数据 |

---

## 六、基础设施（维持现状）

### 6.1 数据库与中间件

| 组件 | 原设计 | V7-Lite | 说明 |
|------|--------|---------|------|
| **ChromaDB** | 向量数据库 | ✅ 保留 | 4554条向量已就位 |
| **ZeroMQ** | 进程通信 | ✅ 保留 | 已适配 |
| **Windows任务计划** | 进程调度 | ✅ 保留 | 替代Supervisor |
| **PostgreSQL** | 关系数据库 | ❌ 不引入 | 超极本资源有限 |
| **Redis** | 缓存 | ❌ 不引入 | 用字典缓存替代 |
| **Supervisor** | 进程守护 | ❌ 不引入 | 用Windows任务计划 |

### 6.2 内存水位监控

```python
class MemoryMonitor:
    """内存水位监控（超极本保护）"""
    
    WARNING_THRESHOLD = 12.0  # GB
    CRITICAL_THRESHOLD = 14.0  # GB
    
    @staticmethod
    def check_memory():
        """检查内存占用"""
        import psutil
        mem = psutil.virtual_memory()
        mem_used_gb = mem.used / 1024**3
        
        if mem_used_gb > MemoryMonitor.CRITICAL_THRESHOLD:
            logger.critical(f"内存占用超过临界值: {mem_used_gb:.2f}GB")
            send_alert("MEMORY_CRITICAL")
            emergency_pause_non_core_processes()
        
        elif mem_used_gb > MemoryMonitor.WARNING_THRESHOLD:
            logger.warning(f"内存占用超过警告值: {mem_used_gb:.2f}GB")
            send_alert("MEMORY_WARNING")
        
        return mem_used_gb


def emergency_pause_non_core_processes():
    """紧急暂停非核心子进程"""
    # 暂停：新闻情感分析、向量化
    # 保留：RTS信号生成、CFA仲裁、企微推送
    pass
```

---

## 七、实施计划（20天MVP闭环）

### 7.1 Phase 0-4：最小闭环（Day 1-20）

| Phase | 天数 | 任务 | 交付物 | 优先级 |
|-------|------|------|--------|--------|
| **Phase 0** | Day 1-2 | 通达信行情接入（已成熟） | tdx_client.py（复用） | P0 |
| **Phase 1** | Day 3-8 | L4基础仲裁（fusion+history） | signal_fusion.py<br>history_backtest.py | **P0** |
| **Phase 2** | Day 9-12 | FCG语义验证（关键词兜底） | fcg_semantic.py | P0 |
| **Phase 3** | Day 13-15 | L2 API化（情感分析） | llm_sentiment_analyzer.py | P1 |
| **Phase 4** | Day 16-20 | 端到端联调+企微推送 | wecom_pusher.py<br>integration_test.py | **P0** |

**MVP闭环**：
```
通达信行情 → RTS信号 → CFA基础仲裁（无新闻） → 企微推送
```

**验收标准**：
- [ ] 通达信行情延迟<3秒
- [ ] RTS信号正常输出
- [ ] CFA仲裁延迟<100ms
- [ ] 历史回测胜率统计正常
- [ ] 企微推送延迟<1秒
- [ ] 内存占用<12GB

### 7.2 Phase 5-8：增强功能（Day 21-45）

| Phase | 天数 | 任务 | 交付物 | 优先级 |
|-------|------|------|--------|--------|
| **Phase 5** | Day 21-25 | 新闻情绪API化（DeepSeek/GLM） | llm_sentiment_v2.py | P1 |
| **Phase 6** | Day 26-30 | 裁决公式增强（加入新闻项） |裁决公式权重调整 | P1 |
| **Phase 7** | Day 31-38 | GUI TAB开发 | gui_tab_*.html | P1 |
| **Phase 8** | Day 39-45 | 实盘交易反馈闭环 | trade_feedback.py | P1 |

### 7.3 Phase 9：完整版（Day 46-60）

| Phase | 天数 | 任务 | 交付物 | 优先级 |
|-------|------|------|--------|--------|
| **Phase 9** | Day 46-60 | 完整数据源+高级功能 | sina_news.py<br>social_media.py | P2 |

---

## 八、风险与应对

### 8.1 API延迟风险

| 风险 | 影响 | 应对措施 |
|------|------|---------|
| DeepSeek/GLM API响应1-3秒 | 阻塞RTS实时信号流 | ✅ 设置超时熔断（5秒），返回中性值0.5 |
| API调用频繁 | 产生费用 | ✅ 利用_open_accel.py缓存相同请求 |
| API不可用 | 情感分析失败 | ✅ 降级返回默认值0.5 |

### 8.2 内存风险

| 风险 | 影响 | 应对措施 |
|------|------|---------|
| ChromaDB+ZMQ+LLM代理+CFA占用过多 | 超极本内存不足 | ✅ 内存水位监控（12GB告警，14GB紧急暂停） |
| 本地大模型加载 | OOM | ✅ 严禁运行>500MB模型，全API化 |

### 8.3 数据一致性风险

| 风险 | 影响 | 应对措施 |
|------|------|---------|
| API返回情感分数分布不同 | 归一化错误 | ✅ L2输出端做归一化校准，确保[0,1]区间 |
| 缓存过期 | 使用旧数据 | ✅ 设置缓存TTL（如1小时） |

---

## 九、验收标准（V7-Lite）

### 9.1 MVP闭环验收（Day 1-20）

- [ ] 通达信行情延迟<3秒
- [ ] RTS信号正常输出
- [ ] CFA仲裁延迟<100ms（不含API调用）
- [ ] 历史回测胜率统计正常（ChromaDB 4554条向量）
- [ ] 企微推送延迟<1秒
- [ ] ✅ 内存占用<12GB
- [ ] ✅ 零GPU依赖
- [ ] ✅ 零本地大模型（>500MB）

### 9.2 增强功能验收（Day 21-45）

- [ ] L2 API化完成（DeepSeek/GLM情感分析）
- [ ] 新闻情绪API延迟<3秒
- [ ] 裁决公式加入新闻项（权重0.05）
- [ ] API缓存命中率>50%
- [ ] GUI TAB基础功能可用
- [ ] 实盘交易反馈录入正常

### 9.3 完整版验收（Day 46-60）

- [ ] 新浪财经接入
- [ ] 雪球/东方财富接入
- [ ] 数据质量监控增强
- [ ] 完整信号生命周期测试通过

---

## 十、版本历史

| 版本 | 日期 | 说明 | 审查状态 |
|------|------|------|---------|
| V7-Complete | 2026-06-04 | 完整全域数据加工厂（GPU版） | ❌ 硬件不匹配 |
| V7-Final | 2026-06-04 | 正式送审终版（GPU版） | ❌ 硬件不匹配 |
| **V7-Lite-CPU** | **2026-06-04** | **轻量化降级版（全API化）** | ✅ **可启动MVP** |

---

## 十一、终审结论

### ✅ Qwen3.7-Max审查意见（2026-06-04）

**审查结论**：V7设计方案与当前物理环境存在致命"硬件-软件"错位，需进行轻量化降级。

**核心建议**：
1. ✅ 全API化：零本地大模型，所有AI推理走API
2. ✅ 最小闭环：通达信→RTS→CFA基础仲裁→企微推送（20天）
3. ✅ 解耦新闻依赖：news_sentiment_score默认0.5
4. ✅ 内存保护：严禁运行>500MB模型，内存水位监控12GB

### 💡 实施备忘（Non-blocking，开发时注意）

**备忘1：LLM情感分析Prompt工程加固**

> `LLMSentimentAnalyzer` 中直接要求 LLM 返回 JSON 存在解析失败风险（模型可能输出额外文字）。建议：
> 1. Prompt 末尾追加："仅返回JSON，不要包含任何其他文字、解释或markdown标记。"
> 2. 解析时使用正则提取第一个 `{...}` 块，而非直接 `json.loads(response)`，提高容错率。
> 3. 准备 3-5 条 Few-shot 示例嵌入 Prompt，显著提升输出格式稳定性。

**执行动作**：
```python
def analyze_sentiment(self, news_list: List[NewsArticle]) -> float:
    # 1. 构造Prompt（含Few-shot示例）
    prompt = """
    请分析以下股票新闻的情感倾向，返回JSON格式：
    {"score": 0.0-1.0, "label": "positive/neutral/negative"}
    
    示例1：
    新闻："公司发布利好消息，业绩大幅增长"
    返回：{"score": 0.85, "label": "positive"}
    
    示例2：
    新闻："市场平稳，无明显波动"
    返回：{"score": 0.50, "label": "neutral"}
    
    示例3：
    新闻："公司面临监管处罚，股价下跌"
    返回：{"score": 0.15, "label": "negative"}
    
  新闻：
    {news_text}
    
    仅返回JSON，不要包含任何其他文字、解释或markdown标记。
    """
    
    # 2. 调用LLM API
    response = self.api_client.chat(...)
    
    # 3. 正则提取JSON（提高容错率）
    import re
    json_match = re.search(r'\{.*?\}', response.choices[0].message.content, re.DOTALL)
    if json_match:
        result = json.loads(json_match.group())
        score = result["score"]
    else:
        logger.warning("JSON解析失败，返回中性值")
        score = 0.5
```

**备忘2：缓存键设计需包含内容哈希**

> 当前缓存键为 `{stock_code}_{date}`，同一股票同日多条不同新闻会命中同一缓存，导致情感分数被首次结果覆盖。建议改为包含内容哈希的缓存键。

**执行动作**：
```python
import hashlib

def analyze_sentiment(self, news_list: List[NewsArticle]) -> float:
    # 1. 构造新闻文本
    news_text = "\n".join([n.title for n in news_list[:5]])
    
    # 2. 计算内容哈希（8位）
    content_hash = hashlib.md5(news_text.encode()).hexdigest()[:8]
    
    # 3. 构造缓存键（包含内容哈希）
    stock_code = news_list[0].stock_code
    date = news_list[0].date
    cache_key = f"{stock_code}_{date}_{content_hash}"
    
    # 4. 检查缓存
    if cache_key in self.cache:
        return self.cache[cache_key]
    
    # 5. 调用API并缓存
    score = self._call_llm_api(news_text)
    self.cache[cache_key] = score
    
    return score
```

**效果**：
- ✅ 确保不同新闻内容获得独立的情感分析结果
- ✅ 仍能有效去重完全相同的请求
- ✅ 缓存命中率更准确，避免误命中

**备忘3：内存监控的进程级精细化**

> `MemoryMonitor` 使用系统级内存占用判断，但超极本上 Chrome/VSCode 等外部程序可能触发误告警。建议增加进程组白名单机制：仅统计 CFA 相关进程（RTS、CFA、ZMQ、ChromaDB）的 RSS 总和作为决策依据，系统级内存仅作为二级参考。

**执行动作**：
```python
import psutil
import os

class MemoryMonitor:
    """内存水位监控（进程级精细化）"""
    
    # 进程级阈值（CFA相关进程RSS总和）
    PROCESS_WARNING_THRESHOLD = 8.0  # GB
    PROCESS_CRITICAL_THRESHOLD = 10.0  # GB
    
    # 系统级阈值（二级参考）
    SYSTEM_WARNING_THRESHOLD = 12.0  # GB
    SYSTEM_CRITICAL_THRESHOLD = 14.0  # GB
    
    # CFA进程白名单
    CFA_PROCESS_KEYWORDS = ['rts', 'cfa', 'zmq', 'chroma', 'python']
    
    @staticmethod
    def get_cfa_process_memory() -> float:
        """获取CFA相关进程RSS总和"""
        total_rss = 0.0
        current_pid = os.getpid()
        
        for proc in psutil.process_iter(['pid', 'name', 'cmdline']):
            try:
                # 跳过自身
                if proc.info['pid'] == current_pid:
                    continue
                
                # 检查进程名是否在白名单中
                proc_name = proc.info['name'].lower()
                cmdline = ' '.join(proc.info['cmdline'] or []).lower()
                
                if any(keyword in proc_name or keyword in cmdline 
                       for keyword in MemoryMonitor.CFA_PROCESS_KEYWORDS):
                    mem_info = proc.memory_info()
                    total_rss += mem_info.rss / 1024**3  # 转换为GB
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
        
        return total_rss
    
    @staticmethod
    def check_memory():
        """检查内存占用（进程级+系统级）"""
        # 1. 进程级内存检查（主要决策依据）
        cfa_mem = MemoryMonitor.get_cfa_process_memory()
        
        if cfa_mem > MemoryMonitor.PROCESS_CRITICAL_THRESHOLD:
            logger.critical(f"CFA进程内存超过临界值: {cfa_mem:.2f}GB")
            send_alert("CFA_MEMORY_CRITICAL")
            emergency_pause_non_core_processes()
            return
        
        elif cfa_mem > MemoryMonitor.PROCESS_WARNING_THRESHOLD:
            logger.warning(f"CFA进程内存超过警告值: {cfa_mem:.2f}GB")
            send_alert("CFA_MEMORY_WARNING")
        
        # 2. 系统级内存检查（二级参考）
        system_mem = psutil.virtual_memory()
        system_mem_used_gb = system_mem.used / 1024**3
        
        if system_mem_used_gb > MemoryMonitor.SYSTEM_CRITICAL_THRESHOLD:
            logger.warning(f"系统内存超过临界值（二级参考）: {system_mem_used_gb:.2f}GB")
            # 不触发紧急暂停，仅告警
```

**效果**：
- ✅ 避免Chrome/VSCode等外部程序触发误告警
- ✅ 仅统计CFA相关进程的RSS总和作为决策依据
- ✅ 系统级内存仅作为二级参考
- ✅ 核心交易链路不会被误暂停

### 🚀 Phase 0 MVP 启动确认

| 检查项 | 状态 |
|--------|------|
| 硬件-软件错位问题已闭合 | ✅ 全API化，零GPU依赖 |
| MVP 最小闭环范围明确 | ✅ 通达信→RTS→CFA基础仲裁→企微推送 |
| L2 新闻依赖已解耦 | ✅ 默认0.5中性值，不阻塞主流程 |
| 内存保护机制已设计 | ✅ 12GB告警 / 14GB紧急暂停 |
| 20天工期与验收标准量化 | ✅ 已确认 |
| 基础设施维持现状（无PG/Redis） | ✅ ZeroMQ + ChromaDB + TaskScheduler |

### ✅ 终审结论

**审查结论**：✅ V7-Lite-CPU 设计完备、降级合理、风险可控。

**审查意见**：
> 同意按 20 天 MVP 计划启动 Phase 0（Day 1-2：通达信行情接入复用验证）编码。建议今日优先完成 L3 RTS 模块的健康检查与接口契约确认，为 Day 3 启动 L4 仲裁逻辑扫清障碍。祝开发顺利！🚀

### 🚀 下一步行动

**立即启动**：Phase 0-4 MVP闭环（Day 1-20）

**今日优先任务**：
1. ✅ L3 RTS 模块健康检查
2. ✅ RTS 接口契约确认
3. ✅ 为 Day 3 启动 L4 仲裁逻辑扫清障碍

**预计完成**：
- MVP闭环：Day 1-20（2026-06-05至2026-06-24）
- 增强功能：Day 21-45（2026-06-25至2026-07-19）
- 完整版：Day 46-60（2026-07-20至2026-08-03）

**完整V7-Lite交付**：2026-08-03

---

**文档状态**：✅ 轻量化降级完成，可启动MVP编码  
**适用硬件**：超极本 i5-1035G4 + 无独显 + 16GB内存  
**设计原则**：全API化 + 零本地大模型 + 零GPU依赖  
**预计工期**：20天MVP闭环，45-60天完整版

**V7-Lite全域数据加工厂，正式启动！** 🚀


---

## Qwen3.7-Max评审补充 (2026-06-06)

### AVX2兼容性验证

**Qwen关切**: i5-1035G4 (Ice Lake) 缺失AVX2指令集，numpy>=1.20强制调用AVX2可能导致ChromaDB向量加载时Python进程卡死10-15秒。

**实测结果**: numpy 2.2.6 + i5-1035G4，1000×1000 dot = 23.4ms，ChromaDB连接 = 1.3s。**未发现AVX2相关性能问题**。NumPy 2.x版本已内置指令集降级，无需额外处理。

**结论**: 无需降级NumPy。但设计文档保留此检查点，以便迁移到其他Ice Lake机器时快速验证。
