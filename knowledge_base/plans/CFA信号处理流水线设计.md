# CFA信号处理流水线设计

> **核心定位**：将RTS纯理论信号加工成真实交易机会
> 
> 设计时间：2026-05-28
> 实现阶段：Phase 2

---

## 一、信号处理流程（符合宪法原则）

```
┌─────────────────────────────────────────────────────────┐
│                    RTS 信号生成器                        │
│  输入：技术指标（MA/MACD/RSI等）                         │
│  处理：公式计算                                          │
│  输出：纯理论信号（待验证假设）                           │
│  ⚠️ 宪法原则1：仅为触发器，非可执行指令                   │
└────────────────────┬────────────────────────────────────┘
                     │ ZeroMQ / Socket / File
                     ▼
┌─────────────────────────────────────────────────────────┐
│              CFA Agent 信号验证引擎                      │
│                                                         │
│  Step 1: 信号接收                                       │
│    - 解析RTS信号格式                                    │
│    - 记录接收时间戳                                     │
│    - 加入待验证队列                                     │
│                                                         │
│  Step 2: 知识库历史模式匹配                             │
│    - 查询ChromaDB：类似信号的历史表现                   │
│    - 计算历史胜率                                       │
│    - 输出：history_score (0-1)                          │
│                                                         │
│  Step 3: FCG认知污染检测                                │
│    - 检查知识库完整性                                   │
│    - 计算FCG污染分数                                    │
│    - 输出：fcg_trust_score (0-1)                        │
│                                                         │
│  Step 4: 市场环境评估（psutil系统状态）               │
│    - psutil查询：监控进程/端口/网络状态              │
│    - ⚠️ 非硬依赖，缺失时自动降级                         │
│    - 输出：market_env_score (0-1) 或 None               │
│                                                         │
│  Step 5: 多维度交叉验证 + 动态权重                       │
│    - 根据DataCompletenessTag调整权重                    │
│    - 完整数据：confidence = history*0.4 + fcg*0.3 +    │
│                                    market*0.3           │
│    - 新闻缺失：confidence = history*0.6 + fcg*0.4      │
│    - 应用verification_status权重系数（宪法原则3）        │
│    - 输出：final_confidence (0-1)                       │
│                                                         │
│  Step 6: 决策分类 + 完整性标签                           │
│    - final_confidence >= 0.8 → HIGH（弹窗推送）         │
│    - 0.5 <= final_confidence < 0.8 → MEDIUM（记录）    │
│    - final_confidence < 0.5 → LOW（过滤丢弃）           │
│    - 附加DataCompletenessTag（FULL/PARTIAL/MINIMAL）   │
│    - 附加验证链路说明（可追溯）                          │
│                                                         │
└────────────────────┬────────────────────────────────────┘
                     │ ZeroMQ PUB/SUB
                     ▼
┌─────────────────────────────────────────────────────────┐
│                    CFA GUI 展示层                        │
│  - HIGH信号：立即弹窗+声音提醒                           │
│  - 显示DataCompletenessTag（宪法原则2）                  │
│  - 显示验证链路说明（宪法原则1）                         │
│  - 一键反馈按钮 ✅/❌（宪法原则4）                       │
└────────────────────┬────────────────────────────────────┘
                     │ 用户判断
                     ▼
┌─────────────────────────────────────────────────────────┐
│                  交易平台（手动执行）                     │
│  - 用户根据CFA提示在交易平台下单                         │
│  - 本系统不自动执行交易                                  │
└─────────────────────────────────────────────────────────┘
```

---

## 二、信号数据结构

### 2.1 RTS原始信号格式

```python
# RTS → CFA Agent
rts_signal = {
    "signal_id": "rts_20260528_001",
    "timestamp": 1716864000.123,
    "type": "BUY",  # BUY/SELL/RESONANCE
    "symbol": "BTC/USD",
    "price": 50000.0,
    "indicators": {
        "ma_cross": "golden",  # 金叉
        "macd": "bullish",
        "rsi": 45.2,
        "volume_ratio": 1.5
    },
    "timeframe": "1h",
    "raw_confidence": 0.85  # RTS计算的原始置信度（仅基于指标）
}
```

### 2.2 CFA决策后信号格式

```python
# CFA Agent → GUI
cfa_decision = {
    "signal_id": "rts_20260528_001",
    "rts_signal": {...},  # 原始RTS信号
    
    # CFA分析结果
    "analysis": {
        "history_score": 0.78,  # 历史模式匹配得分
        "history_matches": 15,  # 匹配的历史信号数
        "historical_win_rate": 0.73,  # 历史胜率73%
        "historical_avg_pnl": 2.5,  # 平均盈亏比2.5:1
        
        "fcg_trust_score": 0.92,  # FCG知识库可信度
        "fcg_contamination": "CLEAN",  # 无污染
        
        "market_env_score": 0.88,  # 市场环境评分
        "api_connected": True,
        "system_health": "good",
        
        "final_confidence": 0.83  # 最终置信度
    },
    
    # 决策结果
    "decision": {
        "level": "HIGH",  # HIGH/MEDIUM/LOW
        "action": "PUSH_ALERT",  # PUSH_ALERT/LOG_ONLY/FILTER_OUT
        "reason": "历史胜率73%，知识库可信，市场环境良好",
        "recommendation": "建议关注，设置止损49500"
    },
    
    "processed_at": 1716864001.456,
    "processing_time_ms": 1333
}
```

---

## 三、核心算法设计

### 3.1 知识库历史模式匹配

```python
class HistoryPatternMatcher:
    """历史模式匹配引擎"""
    
    def __init__(self, chroma_client):
        self.chroma = chroma_client
    
    def match(self, rts_signal: dict) -> dict:
        """
        查询知识库，寻找类似历史信号
        
        Returns:
            {
                "score": 0.78,
                "matches": 15,
                "win_rate": 0.73,
                "avg_pnl": 2.5
            }
        """
        # 1. 构建查询向量（基于技术指标）
        query_vector = self._build_query_vector(rts_signal)
        
        # 2. 查询ChromaDB（相似度搜索）
        results = self.chroma.query(
            n_results=20,
            where={
                "symbol": rts_signal["symbol"],
                "timeframe": rts_signal["timeframe"]
            }
        )
        
        # 3. 计算加权胜率
        total_weight = 0
        weighted_wins = 0
        weighted_pnl = 0
        
        for match in results['metadatas'][0]:
            similarity = match['similarity']
            was_profitable = match['was_profitable']  # 1 or 0
            pnl_ratio = match['pnl_ratio']
            
            total_weight += similarity
            weighted_wins += similarity * was_profitable
            weighted_pnl += similarity * pnl_ratio
        
        # 4. 计算得分
        match_count = len(results['metadatas'][0])
        win_rate = weighted_wins / total_weight if total_weight > 0 else 0
        avg_pnl = weighted_pnl / total_weight if total_weight > 0 else 0
        
        # 5. 综合评分（考虑匹配数量）
        score = win_rate * min(1.0, match_count / 10.0)
        
        return {
            "score": score,
            "matches": match_count,
            "win_rate": win_rate,
            "avg_pnl": avg_pnl
        }
```

### 3.2 多维度交叉验证

```python
class SignalValidator:
    """信号验证引擎"""
    
    def __init__(self):
        self.history_matcher = HistoryPatternMatcher(chroma_client)
        self.fcg_engine = FCGEngine()
        self.market_monitor = MarketEnvironmentMonitor()
    
    def validate(self, rts_signal: dict) -> dict:
        """
        完整验证流程
        
        Returns:
            CFA决策结果字典
        """
        start_time = time.time()
        
        # Step 1: 历史模式匹配
        history_result = self.history_matcher.match(rts_signal)
        
        # Step 2: FCG认知污染检测
        fcg_result = self.fcg_engine.check_knowledge_integrity()
        
        # Step 3: 市场环境评估
        market_result = self.market_monitor.assess()
        
        # Step 4: 综合评分
        final_confidence = (
            history_result['score'] * 0.4 +
            fcg_result['trust_score'] * 0.3 +
            market_result['score'] * 0.3
        )
        
        # 应用时间衰减（信号越新权重越高）
        signal_age = time.time() - rts_signal['timestamp']
        time_decay = max(0.5, 1.0 - (signal_age / 3600))  # 1小时后衰减到50%
        final_confidence *= time_decay
        
        # Step 5: 决策分类
        decision = self._classify_decision(
            final_confidence,
            history_result,
            fcg_result,
            market_result
        )
        
        processing_time = (time.time() - start_time) * 1000
        
        return {
            "signal_id": rts_signal['signal_id'],
            "rts_signal": rts_signal,
            "analysis": {
                "history_score": history_result['score'],
                "history_matches": history_result['matches'],
                "historical_win_rate": history_result['win_rate'],
                "historical_avg_pnl": history_result['avg_pnl'],
                "fcg_trust_score": fcg_result['trust_score'],
                "fcg_contamination": fcg_result['status'],
                "market_env_score": market_result['score'],
                "api_connected": market_result['api_connected'],
                "system_health": market_result['health'],
                "final_confidence": final_confidence
            },
            "decision": decision,
            "processed_at": time.time(),
            "processing_time_ms": processing_time
        }
    
    def _classify_decision(self, confidence, history, fcg, market) -> dict:
        """决策分类"""
        
        if confidence >= 0.8:
            return {
                "level": "HIGH",
                "action": "PUSH_ALERT",
                "reason": f"高置信度信号（{confidence:.2f}），"
                         f"历史胜率{history['win_rate']:.0%}，"
                         f"知识库{fcg['status']}",
                "recommendation": "建议立即关注，设置合理止损"
            }
        
        elif confidence >= 0.5:
            return {
                "level": "MEDIUM",
                "action": "LOG_ONLY",
                "reason": f"中等置信度信号（{confidence:.2f}），"
                         f"需要更多确认",
                "recommendation": "加入观察列表，等待更多确认信号"
            }
        
        else:
            return {
                "level": "LOW",
                "action": "FILTER_OUT",
                "reason": f"低置信度信号（{confidence:.2f}），"
                         f"不满足推送条件",
                "recommendation": "过滤丢弃，不建议操作"
            }
```

---

## 四、与RTS的对接方案

### 4.1 方案A：ZeroMQ通信（推荐）

```python
# RTS侧（需修改RTS代码）
import zmq

class RTSSignalPublisher:
    def __init__(self):
        self.context = zmq.Context()
        self.pub_socket = self.context.socket(zmq.PUB)
        self.pub_socket.bind("tcp://127.0.0.1:5557")
    
    def publish_signal(self, signal: dict):
        """发布信号到CFA Agent"""
        self.pub_socket.send_json(signal)

# CFA Agent侧
class CFASignalReceiver:
    def __init__(self):
        self.context = zmq.Context()
        self.sub_socket = self.context.socket(zmq.SUB)
        self.sub_socket.connect("tcp://127.0.0.1:5557")
        self.sub_socket.setsockopt_string(zmq.SUBSCRIBE, "")
    
    def receive_signals(self):
        """持续接收RTS信号"""
        while True:
            signal = self.sub_socket.recv_json()
            logger.info(f"Received RTS signal: {signal['signal_id']}")
            
            # 加入验证队列
            self.validation_queue.put(signal)
```

### 4.2 方案B：文件监控（备选）

```python
# RTS写入信号文件
# /tmp/rts_signals/signal_20260528_001.json

# CFA Agent监控目录
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler

class SignalFileHandler(FileSystemEventHandler):
    def on_created(self, event):
        if event.src_path.endswith('.json'):
            with open(event.src_path) as f:
                signal = json.load(f)
            # 处理信号
```

### 4.3 方案C：数据库共享（不推荐）

RTS和CFA共享同一数据库表，通过状态字段协调。

**缺点**：耦合度高，性能差。

---

## 五、Phase 2 实施计划

### Week 3-4：信号接收与验证

- [ ] 实现RTS信号接收接口（ZeroMQ SUB）
- [ ] 实现HistoryPatternMatcher（对接ChromaDB）
- [ ] 实现SignalValidator（多维度验证）
- [ ] 实现决策分类逻辑
- [ ] 单元测试验证

### Week 5-6：GUI集成与推送

- [ ] GUI订阅CFA Agent决策结果（ZeroMQ SUB）
- [ ] 实现HIGH信号弹窗推送
- [ ] 实现信号列表展示
- [ ] 实现声音提醒
- [ ] 端到端测试

### Week 7-8：优化与调参

- [ ] 调整权重参数（history/fcg/market）
- [ ] 优化时间衰减曲线
- [ ] 性能优化（并行验证）
- [ ] 真实数据回测验证

---

## 六、关键指标

### 6.1 信号质量指标

| 指标 | 目标值 | 说明 |
|------|--------|------|
| **历史胜率** | > 65% | 类似信号的历史盈利比例 |
| **平均盈亏比** | > 2:1 | 平均盈利/平均亏损 |
| **FCG可信度** | > 0.8 | 知识库无污染 |
| **最终置信度** | > 0.8 | 才推送给用户 |

### 6.2 性能指标

| 指标 | 目标值 | 说明 |
|------|--------|------|
| **处理延迟** | < 2秒 | 从接收到决策完成 |
| **吞吐量** | > 100信号/分钟 | 高峰期处理能力 |
| **内存占用** | < 200MB | 常驻进程 |
| **CPU占用** | < 5% | 空闲时 |

---

**文档版本**：v1.0  
**最后更新**：2026-05-28 03:00  
**负责人**：CFA Agent Team
