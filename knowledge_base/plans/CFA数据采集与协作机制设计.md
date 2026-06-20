# CFA数据采集与协作机制设计

> **核心问题**：CFA进行多维度验证需要大量数据，这些数据从何而来？
> 
> 设计时间：2026-05-28
> 实施阶段：Phase 2-3

---

## 一、数据需求清单

### 1.1 CFA验证所需数据

| 数据类型 | 用途 | 来源 | 更新频率 |
|---------|------|------|---------|
| **历史信号记录** | 模式匹配、胜率计算 | RTS历史导出 + 人工标注结果 | 实时 |
| **交易执行记录** | 盈亏计算、策略回测 | 交易平台API / 手动录入 | 交易后 |
| **技术指标快照** | 信号特征向量 | RTS实时采集 | 每K线 |
| **市场环境数据** | 环境评估 | osquery监控 + 外部API | 每分钟 |
| **知识库文件** | FCG污染检测 | 本地文件系统 | 变更时 |
| **新闻情绪数据** | 市场情绪评估 | AI爬虫 + 人工标注 | 每小时 |
| **链上数据** | 资金流向分析 | 区块链API | 每5分钟 |
| **宏观经济数据** | 大趋势判断 | 公开API | 每日 |

### 1.2 数据缺口分析

**当前已有**：
- ✅ 知识库文件（_memory/knowledge_base/）
- ✅ ChromaDB向量库
- ✅ FCG评分数据

**需要采集**：
- ❌ RTS信号历史记录（带结果标注）
- ❌ 实际交易执行记录
- ❌ 外部市场数据（新闻、链上、宏观）
- ❌ 技术指标历史快照

---

## 二、数据采集架构（符合宪法原则2）

### 2.1 三层采集机制 + 自动降级协议

```
┌─────────────────────────────────────────────────────────┐
│              第一层：自动化采集（70%）                    │
│                                                         │
│  1. RTS信号监听器                                       │
│     - 实时捕获RTS生成的所有信号                          │
│     - 自动存储到知识库 + ChromaDB                        │
│     - 标记为"待验证"状态                                 │
│                                                         │
│  2. osquery系统监控                                     │
│     - 进程/端口/网络状态                                 │
│     - 文件变更事件（知识库完整性）                        │
│     - 自动推送到CFA Agent                                │
│                                                         │
│  3. 外部API轮询（⚠️ 非硬依赖，宪法原则2）                 │
│     - 新闻聚合API（CryptoPanic等）                       │
│     - 链上数据API（Glassnode等）                         │
│     - 宏观经济API（FRED等）                              │
│     - 定时任务，自动更新                                 │
│     - ⚠️ 维护DataSourceResilienceScore                  │
│     - ⚠️ 成功率<80%自动触发降级预案                      │
└────────────────────┬────────────────────────────────────┘
                     │
┌────────────────────▼────────────────────────────────────┐
│           第二层：AI辅助采集（20%）                       │
│                                                         │
│  1. AI爬虫引擎                                          │
│     - 自动抓取指定网站/论坛                              │
│     - NLP提取关键信息                                    │
│     - 情感分析标注                                       │
│     - ⚠️ 标记verification_status=ai_unverified          │
│     - ⚠️ 权重系数0.5（宪法原则3）                        │
│                                                         │
│  2. AI数据清洗                                          │
│     - 去重、标准化                                       │
│     - 异常值检测                                         │
│     - 缺失值填充                                         │
│                                                         │
│  3. AI特征工程                                          │
│     - 从原始数据提取特征向量                             │
│     - 生成ChromaDB索引                                   │
│     - 关联历史模式                                       │
└────────────────────┬────────────────────────────────────┘
                     │
┌────────────────────▼────────────────────────────────────┐
│            第三层：人工协作（10%）                        │
│                                                         │
│  1. 交易结果标注（⚠️ 宪法原则4）                          │
│     - ⚠️ 禁止专门标注页面                                │
│     - GUI信号展示页集成一键反馈 ✅/❌                     │
│     - 批量导入交易记录                                   │
│                                                         │
│  2. 知识库维护                                          │
│     - 人工审核AI采集的数据质量                           │
│     - 修正错误标注                                       │
│     - 添加领域知识（特殊事件标记）                        │
│                                                         │
│  3. 策略调参                                            │
│     - 人工调整验证权重                                   │
│     - 根据市场变化更新规则                               │
│     - 标注"黑天鹅"事件                                   │
└─────────────────────────────────────────────────────────┘
```

### 2.2 数据源健康度监控（新增）

```python
# 宪法原则2要求：数据源健康度仪表盘
class DataSourceHealthMonitor:
    """数据源健康度监控 + 自动降级"""
    
    def __init__(self):
        self.source_stats = {
            'cryptopanic': {'success_count': 0, 'fail_count': 0, 'window': 7*24*3600},
            'coingecko': {'success_count': 0, 'fail_count': 0, 'window': 7*24*3600},
            'etherscan': {'success_count': 0, 'fail_count': 0, 'window': 7*24*3600}
        }
    
    def calculate_resilience_score(self, source: str) -> float:
        """计算滑动窗口成功率（过去7天）"""
        stats = self.source_stats[source]
        total = stats['success_count'] + stats['fail_count']
        if total == 0:
            return 1.0  # 默认健康
        
        return stats['success_count'] / total
    
    def check_and_degrade(self, source: str) -> dict:
        """
        检查数据源健康度，触发自动降级
        
        宪法原则2：降级不是"换一个源"，而是"在缺少该源的情况下，
                   CFA仍能给出有置信度标注的决策"
        """
        resilience = self.calculate_resilience_score(source)
        
        if resilience < 0.8:
            # 触发降级预案
            degradation_plan = self.get_degradation_plan(source)
            
            logger.warning(
                f"数据源 {source} 健康度 {resilience:.2%} < 80%，"
                f"触发自动降级: {degradation_plan['action']}"
            )
            
            return {
                "status": "degraded",
                "source": source,
                "resilience_score": resilience,
                "action": degradation_plan['action'],
                "weight_adjustment": degradation_plan['weight_adjustment'],
                "completeness_tag": degradation_plan['completeness_tag'],
                "gui_notification": degradation_plan['notification']
            }
        
        return {"status": "healthy", "resilience_score": resilience}
    
    def get_degradation_plan(self, source: str) -> dict:
        """获取降级预案"""
        plans = {
            'cryptopanic': {
                "action": "移除新闻情绪权重，提升历史模式权重",
                "weight_adjustment": {
                    "history_pattern": 0.4 -> 0.6,
                    "fcg_trust": 0.3 -> 0.4,
                    "market_sentiment": 0.3 -> 0.0
                },
                "completeness_tag": "PARTIAL_NEWS_MISSING",
                "notification": "本次决策未包含情绪数据，置信度可能偏低"
            },
            'coingecko': {
                "action": "使用备用价格源",
                "weight_adjustment": {},  # 不影响权重
                "completeness_tag": "FULL",  # 有备用源，不降级
                "notification": ""
            }
        }
        
        return plans.get(source, {
            "action": "未知数据源降级",
            "weight_adjustment": {},
            "completeness_tag": "PARTIAL_UNKNOWN",
            "notification": "部分数据源不可用"
        })
```

---

## 三、人工协作工具设计

### 3.1 GUI数据标注界面

```python
# _gui_server.py 新增路由

@app.get("/api/signals/pending_review")
async def get_pending_signals():
    """获取待标注的信号列表"""
    # 查询知识库中未标注结果的信号
    signals = knowledge_base.query("status=pending_review")
    return signals

@app.post("/api/signals/{signal_id}/annotate")
async def annotate_signal(signal_id: str, annotation: dict):
    """
    人工标注信号结果
    
    annotation: {
        "result": "profit" | "loss" | "break_even",
        "pnl_ratio": 0.15,  # 盈亏比
        "hold_duration_hours": 4.5,
        "notes": "市场情绪突然转变"
    }
    """
    # 更新知识库
    knowledge_base.update(signal_id, {
        "status": "annotated",
        "annotated_by": "human",
        "annotated_at": time.time(),
        **annotation
    })
    
    # 重新训练ChromaDB索引
    chroma_client.reindex(signal_id)
    
    return {"status": "ok", "message": "Signal annotated"}

@app.post("/api/signals/batch_import")
async def batch_import_trades(file: UploadFile):
    """
    批量导入交易记录（CSV/Excel）
    
    文件格式：
    signal_id, symbol, entry_price, exit_price, pnl, duration, notes
    rts_001, BTC/USD, 50000, 51500, 0.03, 4.5, 正常盈利
    """
    df = pd.read_csv(file.file)
    
    imported_count = 0
    for _, row in df.iterrows():
        signal_id = row['signal_id']
        
        # 查找对应信号
        signal = knowledge_base.get(signal_id)
        if signal:
            # 更新结果
            knowledge_base.update(signal_id, {
                "status": "annotated",
                "result": "profit" if row['pnl'] > 0 else "loss",
                "pnl_ratio": row['pnl'],
                "hold_duration_hours": row['duration'],
                "notes": row.get('notes', ''),
                "annotated_by": "batch_import",
                "annotated_at": time.time()
            })
            imported_count += 1
    
    # 重新索引
    chroma_client.reindex_all()
    
    return {
        "status": "ok",
        "imported": imported_count,
        "total": len(df)
    }
```

### 3.2 快速标注界面（前端）

```html
<!-- signal_annotation.html -->
<div class="annotation-panel">
  <h2>信号标注工作台</h2>
  
  <div id="signal-list">
    <!-- 待标注信号列表 -->
  </div>
  
  <div id="annotation-form" style="display:none;">
    <h3>标注信号: <span id="signal-id"></span></h3>
    
    <div class="form-group">
      <label>结果：</label>
      <select id="result">
        <option value="profit">✅ 盈利</option>
        <option value="loss">❌ 亏损</option>
        <option value="break_even">➖ 持平</option>
      </select>
    </div>
    
    <div class="form-group">
      <label>盈亏比：</label>
      <input type="number" id="pnl-ratio" step="0.01" placeholder="0.15">
    </div>
    
    <div class="form-group">
      <label>持仓时长（小时）：</label>
      <input type="number" id="duration" step="0.1" placeholder="4.5">
    </div>
    
    <div class="form-group">
      <label>备注：</label>
      <textarea id="notes" rows="3" placeholder="市场情绪突然转变..."></textarea>
    </div>
    
    <button onclick="submitAnnotation()">提交标注</button>
    <button onclick="skipSignal()">跳过</button>
  </div>
  
  <div class="batch-import">
    <h3>批量导入</h3>
    <input type="file" id="csv-file" accept=".csv,.xlsx">
    <button onclick="importCSV()">导入</button>
  </div>
</div>

<script>
async function loadPendingSignals() {
  const response = await fetch('/api/signals/pending_review');
  const signals = await response.json();
  
  const listEl = document.getElementById('signal-list');
  listEl.innerHTML = '';
  
  signals.forEach(signal => {
    const item = document.createElement('div');
    item.className = 'signal-item';
    item.innerHTML = `
      <span>${signal.symbol} - ${signal.type}</span>
      <span>@ ${signal.price}</span>
      <button onclick="annotateSignal('${signal.signal_id}')">标注</button>
    `;
    listEl.appendChild(item);
  });
}

async function annotateSignal(signalId) {
  const signal = await fetch(`/api/signals/${signalId}`).then(r => r.json());
  
  document.getElementById('signal-id').textContent = signalId;
  document.getElementById('annotation-form').style.display = 'block';
  
  // 存储当前信号ID
  window.currentSignalId = signalId;
}

async function submitAnnotation() {
  const annotation = {
    result: document.getElementById('result').value,
    pnl_ratio: parseFloat(document.getElementById('pnl-ratio').value),
    hold_duration_hours: parseFloat(document.getElementById('duration').value),
    notes: document.getElementById('notes').value
  };
  
  const response = await fetch(
    `/api/signals/${window.currentSignalId}/annotate`,
    {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(annotation)
    }
  );
  
  const result = await response.json();
  if (result.status === 'ok') {
    alert('标注成功！');
    document.getElementById('annotation-form').style.display = 'none';
    loadPendingSignals();  // 刷新列表
  }
}

async function importCSV() {
  const fileInput = document.getElementById('csv-file');
  const formData = new FormData();
  formData.append('file', fileInput.files[0]);
  
  const response = await fetch('/api/signals/batch_import', {
    method: 'POST',
    body: formData
  });
  
  const result = await response.json();
  alert(`导入完成：${result.imported}/${result.total}`);
  loadPendingSignals();
}

// 页面加载时获取待标注信号
loadPendingSignals();
</script>
```

---

## 四、AI辅助采集实现

### 4.1 AI爬虫引擎

```python
# ai_data_collector.py

class AINewsCollector:
    """AI新闻情绪采集器"""
    
    def __init__(self, openai_api_key):
        self.client = OpenAI(api_key=openai_api_key)
        self.sources = [
            "https://cryptopanic.com/api/v1/posts/",
            "https://www.coindesk.com/",
            "https://cointelegraph.com/"
        ]
    
    def collect_and_analyze(self):
        """采集新闻并分析情绪"""
        all_news = []
        
        for source in self.sources:
            # 抓取新闻
            articles = self.fetch_articles(source)
            
            for article in articles:
                # AI情绪分析
                sentiment = self.analyze_sentiment(article['content'])
                
                all_news.append({
                    "title": article['title'],
                    "url": article['url'],
                    "published_at": article['published_at'],
                    "sentiment": sentiment['label'],  # positive/negative/neutral
                    "sentiment_score": sentiment['score'],  # -1 to 1
                    "keywords": sentiment['keywords'],
                    "collected_at": time.time()
                })
        
        # 存储到知识库
        self.save_to_knowledge_base(all_news)
        
        return all_news
    
    def analyze_sentiment(self, text: str) -> dict:
        """使用AI分析文本情绪"""
        prompt = f"""
        分析以下加密货币相关新闻的情绪：
        
        {text[:2000]}  # 限制长度
        
        返回JSON格式：
        {{
            "label": "positive" | "negative" | "neutral",
            "score": -1.0到1.0,
            "keywords": ["关键词1", "关键词2"],
            "confidence": 0.0到1.0
        }}
        """
        
        response = self.client.chat.completions.create(
            model="qwen3.5-plus",
            messages=[{"role": "user", "content": prompt}],
            response_format={"type": "json_object"}
        )
        
        return json.loads(response.choices[0].message.content)
    
    def save_to_knowledge_base(self, news_list):
        """保存到知识库和ChromaDB"""
        for news in news_list:
            # 写入文件
            filename = f"news_{int(news['published_at'])}.md"
            filepath = KNOWLEDGE_BASE_DIR / filename
            
            with open(filepath, 'w') as f:
                f.write(f"# {news['title']}\n\n")
                f.write(f"发布时间: {news['published_at']}\n")
                f.write(f"情绪: {news['sentiment']} ({news['sentiment_score']})\n")
                f.write(f"关键词: {', '.join(news['keywords'])}\n\n")
                f.write(f"[原文链接]({news['url']})\n")
            
            # 写入ChromaDB
            chroma_client.add(
                collection="market_sentiment",
                documents=[news['title']],
                metadatas=[news],
                ids=[f"news_{int(news['published_at'])}"]
            )
```

### 4.2 AI特征工程

```python
class AIFeatureEngineer:
    """AI特征工程引擎"""
    
    def __init__(self):
        self.chroma = chroma_client
        self.knowledge_base = KnowledgeBase()
    
    def generate_signal_features(self, rts_signal: dict) -> dict:
        """
        为RTS信号生成特征向量
        
        用于ChromaDB相似度搜索
        """
        features = {
            # 技术指标特征
            "ma_cross_type": rts_signal['indicators'].get('ma_cross', 'none'),
            "macd_direction": rts_signal['indicators'].get('macd', 'none'),
            "rsi_level": rts_signal['indicators'].get('rsi', 50),
            "volume_ratio": rts_signal['indicators'].get('volume_ratio', 1.0),
            
            # 时间特征
            "hour_of_day": datetime.fromtimestamp(rts_signal['timestamp']).hour,
            "day_of_week": datetime.fromtimestamp(rts_signal['timestamp']).weekday(),
            
            # 市场情绪特征（从知识库查询）
            "recent_sentiment": self.query_recent_sentiment(),
            
            # 环境特征（从osquery查询）
            "system_health": self.query_system_health()
        }
        
        # 转换为向量（使用预训练模型）
        feature_vector = self._encode_features(features)
        
        return {
            "features": features,
            "vector": feature_vector
        }
    
    def _encode_features(self, features: dict) -> list:
        """将特征字典编码为向量"""
        # Phase 2实现：
        # 使用预训练模型（如SentenceTransformer）编码
        # 或手动设计编码规则
        
        vector = []
        vector.append(1.0 if features['ma_cross_type'] == 'golden' else -1.0)
        vector.append(1.0 if features['macd_direction'] == 'bullish' else -1.0)
        vector.append(features['rsi_level'] / 100.0)
        vector.append(features['volume_ratio'])
        vector.append(features['hour_of_day'] / 24.0)
        vector.append(features['day_of_week'] / 7.0)
        vector.append(features['recent_sentiment'])
        vector.append(features['system_health'])
        
        return vector
```

---

## 五、数据流完整示例

### 5.1 从采集到决策的完整流程

```
时间线：2026-05-28 10:00:00

[自动化采集]
10:00:00 - RTS生成信号: BUY BTC/USD @ 50000
         ↓ 自动存储到知识库
         ↓ 状态: pending_review

[AI辅助采集]
10:00:05 - AI爬虫抓取最新新闻
         ↓ 情绪分析: negative (-0.65)
         ↓ 关键词: ["监管", "抛售"]
         ↓ 存储到ChromaDB

10:00:10 - AI特征工程
         ↓ 查询历史类似信号: 15个匹配
         ↓ 历史胜率: 73%
         ↓ 平均盈亏比: 2.5:1

[CFA Agent决策]
10:00:15 - 接收RTS信号
10:00:16 - 知识库历史匹配: score=0.73
10:00:17 - FCG检测: trust_score=0.92 (CLEAN)
10:00:18 - 市场环境: sentiment=-0.65 (负面)
         ↓ market_env_score=0.60 (扣分)
         
10:00:19 - 综合评分:
           confidence = 0.73*0.4 + 0.92*0.3 + 0.60*0.3
                      = 0.292 + 0.276 + 0.18
                      = 0.748
         
10:00:20 - 决策分类:
           confidence=0.748 < 0.8
           → MEDIUM信号
           → 记录不推送

[人工标注]
10:05:00 - 用户在交易平台执行买入
10:30:00 - 价格涨到51000，用户平仓
10:31:00 - 用户在GUI标注:
           result=profit, pnl=0.02, duration=0.5h
           
[知识库更新]
10:31:05 - ChromaDB重新索引
         ↓ 下次类似信号的历史胜率会更新

[下次决策]
11:00:00 - 新信号到来
         ↓ 使用更新后的历史数据
         ↓ 决策更准确
```

---

## 六、Phase 2-3 实施计划

### Phase 2（Week 3-5）：基础数据采集

- [ ] 实现RTS信号监听器（自动存储）
- [ ] 实现osquery监控集成
- [ ] 实现GUI信号标注界面
- [ ] 实现CSV批量导入功能
- [ ] 实现基础ChromaDB索引更新

### Phase 3（Week 6-8）：AI辅助采集

- [ ] 实现AI新闻爬虫
- [ ] 实现情绪分析模块
- [ ] 实现特征工程引擎
- [ ] 实现外部API集成（链上、宏观）
- [ ] 数据质量监控

### Phase 4（Week 9-10）：完整闭环

- [ ] 端到端测试：采集→验证→推送→标注→更新
- [ ] 性能优化（并行采集、缓存）
- [ ] 数据完整性验证
- [ ] 异常处理与告警

---

## 七、数据质量保证

### 7.1 数据验证规则

```python
class DataQualityChecker:
    """数据质量检查器"""
    
    def validate_signal_data(self, signal: dict) -> dict:
        """验证信号数据完整性"""
        issues = []
        
        # 必填字段检查
        required_fields = ['signal_id', 'timestamp', 'symbol', 'price', 'type']
        for field in required_fields:
            if field not in signal:
                issues.append(f"Missing required field: {field}")
        
        # 时间戳合理性检查
        if signal.get('timestamp', 0) > time.time():
            issues.append("Future timestamp detected")
        
        # 价格合理性检查
        price = signal.get('price', 0)
        if price <= 0 or price > 1_000_000:
            issues.append(f"Unreasonable price: {price}")
        
        return {
            "valid": len(issues) == 0,
            "issues": issues
        }
    
    def validate_annotation(self, annotation: dict) -> dict:
        """验证人工标注数据"""
        issues = []
        
        # 结果有效性
        if annotation.get('result') not in ['profit', 'loss', 'break_even']:
            issues.append("Invalid result value")
        
        # 盈亏比合理性
        pnl = annotation.get('pnl_ratio', 0)
        if abs(pnl) > 10:  # 超过1000%盈亏比
            issues.append(f"Unreasonable PnL ratio: {pnl}")
        
        # 持仓时长合理性
        duration = annotation.get('hold_duration_hours', 0)
        if duration < 0 or duration > 720:  # 超过30天
            issues.append(f"Unreasonable duration: {duration}")
        
        return {
            "valid": len(issues) == 0,
            "issues": issues
        }
```

### 7.2 数据完整性监控

```python
class DataCompletenessMonitor:
    """数据完整性监控"""
    
    def check_completeness(self) -> dict:
        """检查数据完整性"""
        stats = {
            "total_signals": self.count_signals(),
            "annotated_signals": self.count_annotated_signals(),
            "annotation_rate": self.annotation_rate(),
            "recent_signals_24h": self.count_recent_signals(86400),
            "data_quality_score": self.calculate_quality_score()
        }
        
        # 告警条件
        alerts = []
        if stats['annotation_rate'] < 0.5:
            alerts.append("标注率低于50%，需要人工介入")
        
        if stats['recent_signals_24h'] == 0:
            alerts.append("过去24小时无新信号，RTS可能异常")
        
        if stats['data_quality_score'] < 0.7:
            alerts.append("数据质量分数低于0.7，需要清洗")
        
        return {
            "stats": stats,
            "alerts": alerts
        }
```

---

**文档版本**：v1.0  
**最后更新**：2026-05-28 03:15  
**负责人**：CFA Agent Team
