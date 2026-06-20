# CFA知识工程体系设计

> **核心认知**：CFA不是信号转发器，而是持续进化的量化知识引擎
> 
> 设计时间：2026-05-28
> 战略定位：CFA系统的核心竞争力所在

---

## 一、知识工程的战略意义

### 1.1 为什么这是"大工程"？

**传统量化软件的致命缺陷**：
- ❌ 静态策略：编写后不再进化
- ❌ 孤立信号：不考虑市场变化
- ❌ 无记忆能力：重复犯同样错误
- ❌ 黑盒决策：无法解释为什么

**CFA知识引擎的核心优势**：
- ✅ 持续学习：每次交易都变成经验
- ✅ 上下文感知：结合市场大环境
- ✅ 记忆与进化：知识库自我完善
- ✅ 可解释决策：每个建议都有依据

### 1.2 知识工程的ROI

```
投入：
  - 数据源建设（公共API + 付费数据）
  - AI处理管道（Qwen API调用成本）
  - 存储成本（ChromaDB + 文件系统）
  - 人工审核时间（每天30分钟）

产出：
  - 信号质量提升：误报率下降60%+
  - 决策置信度：从50%提升到80%+
  - 历史经验复用：类似场景胜率+15%
  - 黑天鹅预警：提前识别异常模式

ROI: 3-6个月收回投入，长期持续增值
```

---

## 二、知识来源全景图

### 2.1 专业知识分类体系

```
量化知识体系
├── 第一层：市场数据（硬知识）
│   ├── 价格数据（OHLCV）
│   ├── 订单簿深度
│   ├── 资金费率
│   ├── 持仓量变化
│   └── 链上数据流向
│
├── 第二层：技术指标（计算知识）
│   ├── 趋势指标（MA/EMA/MACD）
│   ├── 震荡指标（RSI/Stochastic/CCI）
│   ├── 成交量指标（OBV/VWAP/MFI）
│   ├── 波动率指标（Bollinger/ATR/Keltner）
│   └── 自定义指标（RTS特有算法）
│
├── 第三层：市场情绪（软知识）
│   ├── 新闻情绪（正面/负面/中性）
│   ├── 社交媒体热度（Twitter/Reddit/微博）
│   ├── 恐惧贪婪指数
│   ├── Google Trends搜索热度
│   └── 大额异动监控（鲸鱼钱包）
│
├── 第四层：历史经验（记忆知识）
│   ├── 信号历史记录（带结果标注）
│   ├── 策略回测结果
│   ├── 黑天鹅事件案例
│   ├── 市场周期特征
│   └── 失败案例教训
│
├── 第五层：专业知识（领域知识）
│   ├── 交易策略文献（论文/书籍）
│   ├── 专家观点整理
│   ├── 技术分析理论
│   ├── 宏观经济框架
│   └── 行业研究报告
│
└── 第六层：系统知识（运维知识）
    ├── 系统性能数据
    ├── 故障案例库
    ├── 配置最佳实践
    ├── 安全事件记录
    └── FCG污染案例
```

### 2.2 数据源渠道矩阵

| 数据类型 | 免费来源 | 付费来源 | 可靠性 | 反爬难度 | 更新频率 |
|---------|---------|---------|--------|---------|---------|
| **价格数据** | Binance API, CoinGecko | Kaiko, CryptoCompare | ⭐⭐⭐⭐⭐ | 低 | 实时 |
| **链上数据** | Etherscan, Blockchain.com | Glassnode, Nansen | ⭐⭐⭐⭐⭐ | 中 | 5分钟 |
| **新闻数据** | CryptoPanic, RSS | Bloomberg Terminal | ⭐⭐⭐⭐ | 高 | 分钟级 |
| **社交数据** | Twitter API (有限) | LunarCrush, Santiment | ⭐⭐⭐ | 极高 | 实时 |
| **宏观数据** | FRED, World Bank | Wind, CEIC | ⭐⭐⭐⭐⭐ | 低 | 日/周 |
| **技术文献** | arXiv, SSRN | 付费数据库 | ⭐⭐⭐⭐ | 无 | 不定期 |

---

## 三、反爬与数据获取策略

### 3.1 反爬技术矩阵

```python
# anti_scraping_strategy.py

class DataAcquisitionManager:
    """数据采集管理器（含反爬策略）"""
    
    def __init__(self):
        self.strategies = {
            'rate_limiting': self.rate_limiting_strategy,
            'proxy_rotation': self.proxy_rotation_strategy,
            'user_agent_rotation': self.ua_rotation_strategy,
            'captcha_solving': self.captcha_solving_strategy,
            'api_fallback': self.api_fallback_strategy
        }
    
    def rate_limiting_strategy(self, source: str) -> dict:
        """
        频率限制策略
        
        不同源的限制规则：
        - Binance: 1200请求/分钟
        - CoinGecko: 50请求/分钟（免费）
        - Etherscan: 5请求/秒
        - Twitter: 300请求/15分钟
        """
        rules = {
            'binance': {'max_requests': 1200, 'window': 60},
            'coingecko': {'max_requests': 50, 'window': 60},
            'etherscan': {'max_requests': 5, 'window': 1},
            'twitter': {'max_requests': 300, 'window': 900}
        }
        
        return rules.get(source, {'max_requests': 10, 'window': 60})
    
    def proxy_rotation_strategy(self) -> list:
        """代理轮换策略"""
        return [
            # 自建代理池
            {"type": "residential", "provider": "自建", "cost": "低"},
            # 付费代理服务
            {"type": "datacenter", "provider": "BrightData", "cost": "中"},
            {"type": "residential", "provider": "Oxylabs", "cost": "高"}
        ]
    
    def ua_rotation_strategy(self) -> list:
        """User-Agent轮换"""
        return [
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) ...",
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) ...",
            "Mozilla/5.0 (X11; Linux x86_64) ...",
            # 生成100+个不同UA
        ]
    
    def captcha_solving_strategy(self, captcha_type: str) -> dict:
        """验证码解决策略"""
        solutions = {
            'recaptcha_v2': {
                'service': '2Captcha API',
                'cost_per_solve': 0.002,  # USD
                'success_rate': 0.95
            },
            'cloudflare_challenge': {
                'service': 'Flaresolverr',
                'cost_per_solve': 0,  # 开源
                'success_rate': 0.80
            }
        }
        return solutions.get(captcha_type)
    
    def api_fallback_strategy(self, primary: str) -> list:
        """API降级策略"""
        fallbacks = {
            'coingecko': ['coinmarketcap', 'cryptocompare', 'binance'],
            'etherscan': ['blockchain_info', 'blockchair'],
            'twitter': ['lunarcush', 'santiment', 'manual_check']
        }
        return fallbacks.get(primary, [])
```

### 3.2 可靠数据源评估框架

```python
class DataSourceEvaluator:
    """数据源评估器"""
    
    def evaluate_source(self, source: dict) -> dict:
        """
        评估数据源可靠性
        
        source: {
            "name": "Glassnode",
            "type": "on_chain",
            "cost_monthly": 99,
            "api_quality": 0.9,
            "uptime_sla": 0.999,
            "documentation": 0.95,
            "support_quality": 0.85
        }
        """
        # 可靠性评分
        reliability_score = (
            source['api_quality'] * 0.3 +
            source['uptime_sla'] * 0.3 +
            source['documentation'] * 0.2 +
            source['support_quality'] * 0.2
        )
        
        # 成本效益分析
        cost_effectiveness = self.calculate_cost_effectiveness(source)
        
        # 综合推荐
        recommendation = {
            "name": source['name'],
            "reliability_score": reliability_score,
            "cost_effectiveness": cost_effectiveness,
            "recommendation": "HIGH" if reliability_score > 0.85 else 
                             "MEDIUM" if reliability_score > 0.7 else "LOW"
        }
        
        return recommendation
    
    def calculate_cost_effectiveness(self, source: dict) -> float:
        """计算成本效益比"""
        # 简化模型：质量/成本
        quality = source.get('api_quality', 0.5)
        cost = source.get('cost_monthly', 100)
        
        return quality / (cost / 100)  # 归一化
```

---

## 四、知识加工管道（符合宪法原则3）

### 4.1 五层加工流水线 + 验证门控

```
原始数据
  ↓
[Layer 1] 数据采集与清洗
  - 去重、格式化、缺失值处理
  - 异常值检测与修正
  - 时间戳对齐
  ↓
[Layer 2] 特征提取与标注
  - 技术指标计算
  - NLP情绪分析
  - 模式识别
  - 元数据标注
  ↓
[Layer 3] 知识关联与整合
  - 跨数据源关联
  - 时间序列对齐
  - 因果关系推断
  - 图谱构建
  ↓
[Layer 4] AI提炼与压缩
  - Qwen API摘要生成
  - 关键信息提取
  - 冗余信息过滤
  - 知识蒸馏
  - ⚠️ 标记verification_status=ai_unverified（宪法原则3）
  ↓
[⚠️ 新增] 交叉校验门控（宪法原则3）
  - AI加工结果默认status: ai_generated_unverified
  - 升级为verified的条件（满足任一）：
    * 与≥3条其他独立来源信息一致
    * 人工在GUI中标注"确认"
    * 72小时无矛盾反馈（时间验证）
  ↓
[Layer 5] 存储与索引
  - ChromaDB向量化
  - ⚠️ 强制字段：verification_status（宪法原则3）
  - 文件系统归档
  - 元数据更新
  - FCG完整性校验
  - ⚠️ 禁止AI直接覆盖已验证知识（新增版本+标记旧版失效）
```

### 4.2 AI知识加工实现

```python
# ai_knowledge_processor.py

class AIKnowledgeProcessor:
    """AI知识加工引擎"""
    
    def __init__(self, qwen_api_key):
        self.client = OpenAI(api_key=qwen_api_key)
        self.chroma = chroma_client
    
    def process_news_article(self, article: dict) -> dict:
        """
        加工新闻文章为结构化知识
        
        输入：原始新闻文本
        输出：结构化知识条目
        """
        # Step 1: 提取关键信息
        extraction_prompt = f"""
        从以下新闻中提取关键信息：
        
        {article['content'][:3000]}
        
        返回JSON格式：
        {{
            "title": "标题",
            "summary": "50字以内摘要",
            "entities": ["实体1", "实体2"],
            "sentiment": "positive/negative/neutral",
            "sentiment_score": -1.0到1.0,
            "impact_level": "high/medium/low",
            "categories": ["监管", "技术", "市场"],
            "key_points": ["要点1", "要点2", "要点3"],
            "related_symbols": ["BTC", "ETH"]
        }}
        """
        
        response = self.client.chat.completions.create(
            model="qwen3.5-plus",
            messages=[{"role": "user", "content": extraction_prompt}],
            response_format={"type": "json_object"}
        )
        
        extracted = json.loads(response.choices[0].message.content)
        
        # Step 2: 生成知识摘要
        summary_prompt = f"""
        基于提取的信息，生成一句话知识摘要：
        
        标题：{extracted['title']}
        要点：{', '.join(extracted['key_points'])}
        影响：{extracted['impact_level']}
        
        摘要格式：
        "[时间] [事件] 影响 [标的]，情绪[正面/负面]，可能[导致什么]"
        """
        
        summary_response = self.client.chat.completions.create(
            model="qwen3.5-plus",
            messages=[{"role": "user", "content": summary_prompt}]
        )
        
        knowledge_entry = {
            "source": article['url'],
            "published_at": article['published_at'],
            "processed_at": time.time(),
            "raw_content": article['content'],
            "extracted": extracted,
            "summary": summary_response.choices[0].message.content,
            "vector_ready": True,
            # 宪法原则3：AI加工知识默认未验证
            "verification_status": "ai_unverified",
            "verification_coefficient": 0.5,  # 降权50%
            "verified_by": None,
            "verified_at": None
        }
        
        # Step 3: 存储到知识库
        self.save_knowledge_entry(knowledge_entry)
        
        return knowledge_entry
    
    def process_historical_signal(self, signal: dict) -> dict:
        """
        加工历史信号为经验知识
        
        输入：信号记录（带结果）
        输出：可复用的经验知识
        """
        # 提取模式特征
        pattern = {
            "market_condition": signal['market_context'],
            "signal_characteristics": signal['indicators'],
            "outcome": signal['result'],
            "pnl": signal['pnl_ratio'],
            "duration": signal['hold_duration_hours']
        }
        
        # AI提炼经验教训
        lesson_prompt = f"""
        基于以下交易记录，提炼可复用的经验教训：
        
        市场环境：{pattern['market_condition']}
        信号特征：{pattern['signal_characteristics']}
        结果：{pattern['outcome']}
        盈亏：{pattern['pnl']*100:.1f}%
        持仓：{pattern['duration']}小时
        
        提炼：
        1. 成功/失败的关键因素
        2. 类似场景下的建议
        3. 需要警惕的信号
        """
        
        lesson_response = self.client.chat.completions.create(
            model="qwen3.5-plus",
            messages=[{"role": "user", "content": lesson_prompt}]
        )
        
        experience_knowledge = {
            "signal_id": signal['signal_id'],
            "pattern": pattern,
            "lesson": lesson_response.choices[0].message.content,
            "confidence_boost": 0.1 if pattern['outcome'] == 'profit' else -0.1,
            "indexed_at": time.time()
        }
        
        return experience_knowledge
    
    def process_research_paper(self, paper: dict) -> dict:
        """
        加工研究论文为实战知识
        
        输入：学术论文/技术文章
        输出：可操作的知识要点
        """
        # 长文档分段处理
        sections = self.split_into_sections(paper['content'])
        
        processed_sections = []
        for section in sections:
            summary_prompt = f"""
            总结以下论文章节的核心观点，并提取可操作的量化交易知识：
            
            {section[:4000]}
            
            返回：
            1. 核心观点（3句话）
            2. 可操作知识（具体规则/公式/策略）
            3. 适用场景
            4. 局限性与风险
            """
            
            response = self.client.chat.completions.create(
                model="qwen3.5-plus",
                messages=[{"role": "user", "content": summary_prompt}]
            )
            
            processed_sections.append(response.choices[0].message.content)
        
        # 整合为完整知识条目
        research_knowledge = {
            "title": paper['title'],
            "authors": paper['authors'],
            "publication_date": paper['date'],
            "key_insights": "\n\n".join(processed_sections),
            "practical_rules": self.extract_practical_rules(processed_sections),
            "indexed_at": time.time()
        }
        
        return research_knowledge
    
    def save_knowledge_entry(self, entry: dict):
        """保存知识条目到ChromaDB和文件系统"""
        # 宪法原则3：强制verification_status字段
        if 'verification_status' not in entry:
            entry['verification_status'] = 'ai_unverified'
            entry['verification_coefficient'] = 0.5
        
        # 1. 写入文件（长期存储）
        timestamp = int(entry.get('processed_at', entry.get('indexed_at', time.time())))
        filename = f"knowledge_{timestamp}.md"
        filepath = KNOWLEDGE_BASE_DIR / "processed" / filename
        
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write(f"# {entry.get('summary', entry.get('title', 'Knowledge Entry'))}\n\n")
            f.write(f"处理时间: {entry.get('processed_at', entry.get('indexed_at'))}\n")
            f.write(f"验证状态: {entry['verification_status']}\n")
            f.write(f"权重系数: {entry.get('verification_coefficient', 0.5)}\n\n")
            f.write(json.dumps(entry, ensure_ascii=False, indent=2))
        
        # 2. 写入ChromaDB（向量检索）
        self.chroma.add(
            collection="processed_knowledge",
            documents=[entry.get('summary', '')[:1000]],
            metadatas=[{
                "type": entry.get('type', 'general'),
                "source": entry.get('source', 'unknown'),
                "timestamp": entry.get('processed_at', entry.get('indexed_at')),
                # 宪法原则3：强制字段
                "verification_status": entry['verification_status'],
                "verification_coefficient": entry.get('verification_coefficient', 0.5)
            }],
            ids=[f"knowledge_{timestamp}"]
        )
        
        logger.info(f"Knowledge entry saved: {filename} (status={entry['verification_status']})")
    
    def update_knowledge_entry(self, old_entry_id: str, new_content: dict):
        """
        更新知识条目（宪法原则3：禁止直接覆盖）
        
        正确方式：新增版本 + 标记旧版失效
        """
        # 1. 标记旧版本失效
        self.chroma.update(old_entry_id, {
            "status": "deprecated",
            "deprecated_at": time.time(),
            "replaced_by": None  # 稍后更新
        })
        
        # 2. 创建新版本（重新验证）
        new_entry = {
            **new_content,
            "verification_status": "ai_unverified",  # 重新验证
            "verification_coefficient": 0.5,
            "replaces": old_entry_id,
            "created_at": time.time()
        }
        
        new_timestamp = int(time.time())
        new_id = f"knowledge_{new_timestamp}"
        
        self.save_knowledge_entry(new_entry)
        
        # 3. 更新旧版本的replaced_by字段
        self.chroma.update(old_entry_id, {
            "replaced_by": new_id
        })
        
        logger.info(f"Knowledge entry updated: {old_entry_id} -> {new_id}")
```

---

## 五、知识利用机制

### 5.1 知识检索与匹配

```python
class KnowledgeRetrievalEngine:
    """知识检索引擎"""
    
    def __init__(self):
        self.chroma = chroma_client
        self.knowledge_base = KnowledgeBase()
    
    def retrieve_relevant_knowledge(self, rts_signal: dict, top_k: int = 10) -> list:
        """
        为RTS信号检索相关知识
        
        返回：按相关性排序的知识列表
        """
        relevant_knowledge = []
        
        # 1. 检索历史类似信号
        historical_matches = self.find_similar_signals(rts_signal, top_k=5)
        relevant_knowledge.extend(historical_matches)
        
        # 2. 检索相关市场新闻
        news_matches = self.find_related_news(rts_signal, top_k=3)
        relevant_knowledge.extend(news_matches)
        
        # 3. 检索相关研究文献
        research_matches = self.find_related_research(rts_signal, top_k=2)
        relevant_knowledge.extend(research_matches)
        
        # 4. 按相关性排序
        relevant_knowledge.sort(key=lambda x: x['relevance_score'], reverse=True)
        
        return relevant_knowledge[:top_k]
    
    def find_similar_signals(self, signal: dict, top_k: int = 5) -> list:
        """查找历史类似信号"""
        # 构建查询向量
        query_vector = self.build_signal_vector(signal)
        
        # ChromaDB相似度搜索
        results = self.chroma.query(
            collection="historical_signals",
            query_embeddings=[query_vector],
            n_results=top_k,
            where={
                "symbol": signal['symbol'],
                "timeframe": signal['timeframe']
            }
        )
        
        matches = []
        for i, metadata in enumerate(results['metadatas'][0]):
            matches.append({
                "type": "historical_signal",
                "signal_id": metadata['signal_id'],
                "similarity": results['distances'][0][i],
                "relevance_score": 1.0 - results['distances'][0][i],
                "outcome": metadata['result'],
                "pnl": metadata['pnl_ratio'],
                "lesson": metadata.get('lesson', '')
            })
        
        return matches
    
    def find_related_news(self, signal: dict, top_k: int = 3) -> list:
        """查找相关新闻"""
        # 基于时间窗口和关键词检索
        time_window = 86400  # 24小时内
        cutoff_time = signal['timestamp'] - time_window
        
        results = self.chroma.query(
            collection="market_sentiment",
            query_texts=[f"{signal['symbol']} market news"],
            n_results=top_k,
            where={
                "published_at": {"$gte": cutoff_time}
            }
        )
        
        news = []
        for i, metadata in enumerate(results['metadatas'][0]):
            news.append({
                "type": "market_news",
                "title": metadata.get('title', ''),
                "sentiment": metadata.get('sentiment', 'neutral'),
                "sentiment_score": metadata.get('sentiment_score', 0),
                "relevance_score": 1.0 - results['distances'][0][i],
                "published_at": metadata.get('published_at')
            })
        
        return news
    
    def find_related_research(self, signal: dict, top_k: int = 2) -> list:
        """查找相关研究"""
        results = self.chroma.query(
            collection="research_papers",
            query_texts=[
                f"{signal['symbol']} trading strategy",
                "technical analysis pattern"
            ],
            n_results=top_k
        )
        
        research = []
        for i, metadata in enumerate(results['metadatas'][0]):
            research.append({
                "type": "research_paper",
                "title": metadata.get('title', ''),
                "key_insights": metadata.get('key_insights', ''),
                "relevance_score": 1.0 - results['distances'][0][i]
            })
        
        return research
```

### 5.2 知识在决策中的应用

```python
class KnowledgeEnhancedValidator:
    """知识增强的信号验证器"""
    
    def __init__(self):
        self.retrieval_engine = KnowledgeRetrievalEngine()
        self.base_validator = SignalValidator()
    
    def validate_with_knowledge(self, rts_signal: dict) -> dict:
        """
        结合知识进行信号验证
        
        比基础验证器多一步：知识检索与应用
        """
        # Step 1: 基础验证
        base_result = self.base_validator.validate(rts_signal)
        
        # Step 2: 检索相关知识
        relevant_knowledge = self.retrieval_engine.retrieve_relevant_knowledge(
            rts_signal,
            top_k=10
        )
        
        # Step 3: 应用知识调整置信度
        knowledge_adjustment = self.calculate_knowledge_adjustment(
            relevant_knowledge,
            base_result
        )
        
        # Step 4: 最终决策
        adjusted_confidence = base_result['analysis']['final_confidence'] + knowledge_adjustment
        adjusted_confidence = max(0, min(1, adjusted_confidence))  # 限制在0-1
        
        # 更新决策
        if adjusted_confidence >= 0.8:
            decision_level = "HIGH"
        elif adjusted_confidence >= 0.5:
            decision_level = "MEDIUM"
        else:
            decision_level = "LOW"
        
        return {
            **base_result,
            "knowledge_enhancement": {
                "relevant_knowledge_count": len(relevant_knowledge),
                "knowledge_adjustment": knowledge_adjustment,
                "adjusted_confidence": adjusted_confidence,
                "adjusted_decision_level": decision_level,
                "knowledge_sources": [k['type'] for k in relevant_knowledge]
            },
            "decision": {
                "level": decision_level,
                "action": "PUSH_ALERT" if decision_level == "HIGH" else 
                         "LOG_ONLY" if decision_level == "MEDIUM" else "FILTER_OUT",
                "reason": f"基础置信度{base_result['analysis']['final_confidence']:.2f}，"
                         f"知识调整{knowledge_adjustment:+.2f}，"
                         f"最终{adjusted_confidence:.2f}",
                "recommendation": self.generate_recommendation(
                    adjusted_confidence,
                    relevant_knowledge
                )
            }
        }
    
    def calculate_knowledge_adjustment(self, knowledge: list, base_result: dict) -> float:
        """计算知识调整量"""
        adjustment = 0.0
        
        for item in knowledge:
            if item['type'] == 'historical_signal':
                # 历史类似信号：根据胜率和盈亏比调整
                win_rate = item.get('win_rate', 0.5)
                pnl = item.get('pnl', 0)
                
                if win_rate > 0.7 and pnl > 0:
                    adjustment += 0.05 * item['relevance_score']
                elif win_rate < 0.4:
                    adjustment -= 0.05 * item['relevance_score']
            
            elif item['type'] == 'market_news':
                # 市场情绪：根据情绪分数调整
                sentiment = item.get('sentiment_score', 0)
                adjustment += sentiment * 0.03 * item['relevance_score']
            
            elif item['type'] == 'research_paper':
                # 研究文献：如果有关键洞察，小幅调整
                adjustment += 0.02 * item['relevance_score']
        
        # 限制调整范围（-0.15到+0.15）
        return max(-0.15, min(0.15, adjustment))
    
    def generate_recommendation(self, confidence: float, knowledge: list) -> str:
        """生成推荐建议"""
        base_recommendation = "建议关注，设置合理止损"
        
        # 根据知识增强建议
        historical_wins = sum(1 for k in knowledge 
                            if k['type'] == 'historical_signal' and k.get('outcome') == 'profit')
        
        if historical_wins >= 3:
            base_recommendation += f"（历史{historical_wins}次类似信号盈利）"
        
        negative_news = sum(1 for k in knowledge 
                          if k['type'] == 'market_news' and k.get('sentiment_score', 0) < -0.5)
        
        if negative_news > 0:
            base_recommendation += f"（注意：{negative_news}条负面新闻）"
        
        return base_recommendation
```

---

## 六、知识工程实施路线图

### Phase 1-2（Week 1-5）：基础建设

- [ ] 搭建数据采集框架
- [ ] 集成3-5个核心数据源（Binance, CoinGecko, Etherscan）
- [ ] 实现反爬策略
- [ ] 建立知识库目录结构
- [ ] 实现基础ChromaDB索引

### Phase 3（Week 6-8）：AI加工管道

- [ ] 实现新闻情绪分析
- [ ] 实现历史信号加工
- [ ] 实现特征工程引擎
- [ ] 建立知识检索系统
- [ ] GUI标注界面

### Phase 4（Week 9-12）：知识利用

- [ ] 实现知识增强验证器
- [ ] 知识检索与匹配优化
- [ ] 决策建议生成
- [ ] 端到端测试

### Phase 5（Week 13-16）：持续优化

- [ ] 扩展数据源（付费API）
- [ ] 优化AI加工质量
- [ ] 知识图谱构建
- [ ] 自动发现新知识模式
- [ ] 性能调优

---

## 七、成本估算

### 7.1 月度运营成本

| 项目 | 免费额度 | 付费成本 | 说明 |
|------|---------|---------|------|
| **Qwen API** | 100万tokens/月 | ¥200-500 | 知识加工 |
| **ChromaDB** | 本地部署 | ¥0 | 仅存储成本 |
| **数据源API** | 基础免费 | ¥0-300 | 付费数据源 |
| **代理服务** | - | ¥100-200 | 反爬 |
| **存储** | - | ¥50 | 文件+向量库 |
| **合计** | - | **¥350-1050/月** | - |

### 7.2 时间投入

| 阶段 | 开发时间 | 维护时间 | 说明 |
|------|---------|---------|------|
| **Phase 1-2** | 80小时 | - | 基础建设 |
| **Phase 3-4** | 120小时 | - | AI加工+利用 |
| **Phase 5** | 80小时 | - | 优化扩展 |
| **日常维护** | - | 5小时/周 | 数据源监控+质量检查 |
| **人工标注** | - | 3.5小时/周 | 交易结果标注 |

---

## 八、风险与应对

### 8.1 技术风险

| 风险 | 影响 | 概率 | 应对 |
|------|------|------|------|
| **数据源API变更** | 高 | 中 | 多源备份+快速适配 |
| **反爬升级** | 高 | 中 | 付费API降级方案 |
| **ChromaDB性能瓶颈** | 中 | 低 | 分片+索引优化 |
| **AI加工质量不稳定** | 中 | 中 | 人工审核+质量监控 |

### 8.2 业务风险

| 风险 | 影响 | 概率 | 应对 |
|------|------|------|------|
| **知识过时** | 高 | 低 | 定期更新+时效性标记 |
| **数据污染** | 高 | 中 | FCG检测+人工审核 |
| **过度依赖历史** | 中 | 中 | 市场环境权重调整 |
| **黑天鹅事件** | 极高 | 低 | 异常检测+紧急熔断 |

---

**文档版本**：v1.0  
**最后更新**：2026-05-28 03:30  
**负责人**：CFA Agent Team

---

## 附录：知识工程全景图

```
┌─────────────────────────────────────────────────────────────┐
│                    CFA知识引擎（持续进化）                     │
│                                                             │
│  采集 ──→ 加工 ──→ 存储 ──→ 检索 ──→ 应用 ──→ 反馈         │
│   ↑                                                    │
│   └────────────────────────────────────────────────────┘
│                    自我强化循环                           │
└─────────────────────────────────────────────────────────────┘
```
