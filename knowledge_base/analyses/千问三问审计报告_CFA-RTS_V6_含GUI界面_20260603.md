# 千问三问审计报告：CFA-RTS V6 全域数据加工厂（含GUI界面+自进化机制）

> **验证对象**：`CFA-RTS全域数据加工厂V6_送审方案_含GUI界面_20260603.md`  
> **验证时间**：2026-06-03  
> **验证模型**：思雅（CFA Agent）- 手动三问验证  
> **基于**：真正RTS项目代码验证（data_server.py 3231行 + indicators.py 2349行）  
> **审计范围**：完整方案（含GUI界面设计+自进化机制）

---

## Q1 方案审查（找新工程风险）

### 审查结果：⚠️ **有条件通过**（3个新工程风险）

| 问题ID | 问题描述 | 严重度 | 修复建议 |
|--------|---------|--------|---------|
| **Q1-1** | **自进化引擎触发时机不明确**：每日/每周/月具体何时触发？是否需要系统停机？ | 🟡 **中** | 明确触发时间（如每日18:00收盘后），采用异步执行，不阻塞主流程 |
| **Q1-2** | **signal_id关联为可选**：用户不关联时如何回溯验证？多信号组合如何确定失败源？ | 🟡 **中** | 增加智能匹配逻辑（时间窗口+价格匹配），无关联时标记"无法回溯" |
| **Q1-3** | **失败案例库与成功案例混存**：ChromaDB检索时如何区分？是否影响检索性能？ | 🟡 **中** | 增加metadata字段`case_type: success/failure`，检索时可选择性过滤 |

### Q1-1 详细说明：自进化引擎触发时机不明确

**方案描述**（送审方案 L6.2）：
- indicator_weight：每日执行
- time_decay：每周执行
- fcg_multiplier：每月执行

**问题**：
1. 具体什么时间触发？收盘后？午夜？随机时间？
2. 触发时是否需要暂停信号处理？
3. 如果用户正在录入交易，是否会中断？

**修复建议**：
```python
# 明确触发时间
EVOLUTION_SCHEDULE = {
    "indicator_weight": "18:30",  # A股收盘后30分钟
    "time_decay": "Sunday 20:00",  # 周日晚上
    "fcg_multiplier": "1st of month 20:00"  # 每月1号晚上
}

# 异步执行，不阻塞主流程
async def schedule_evolution():
    """定时调度自进化任务"""
    scheduler = AsyncIOScheduler()
    scheduler.add_job(daily_evolution, 'cron', hour=18, minute=30)
    scheduler.add_job(weekly_evolution, 'cron', day_of_week='sun', hour=20)
    scheduler.add_job(monthly_evolution, 'cron', day=1, hour=20)
    scheduler.start()
```

### Q1-2 详细说明：signal_id关联为可选

**方案描述**（送审方案 L3.3）：
```html
<select id="signal-id">
  <option value="">选择信号（可选）</option>
</select>
```

**问题**：
1. 用户可能不选择signal_id，直接提交交易
2. 同一时间段可能有多个信号，如何确定用户交易的是哪个？
3. 无法回溯验证，自进化机制失效

**修复建议**：
```python
def match_signal_to_trade(trade: dict, signals: List[dict]) -> Optional[str]:
    """智能匹配信号与交易"""
    trade_time = trade['timestamp']
    trade_price = trade['buy_price']
    trade_direction = trade['direction']  # buy/sell
    
    # 时间窗口匹配（前后30分钟）
    time_window = [s for s in signals if 
                   abs((s['timestamp'] - trade_time).total_seconds()) <= 1800]
    
    if not time_window:
        return None  # 无法匹配
    
    # 价格匹配（最接近的价格）
    matched = min(time_window, key=lambda s: abs(s['price'] - trade_price))
    
    # 方向匹配
    if matched['direction'] == trade_direction:
        return matched['signal_id']
    
    return None  # 方向不匹配
```

### Q1-3 详细说明：失败案例库与成功案例混存

**方案描述**（送审方案 L6.3）：
```python
{
    "signal_id": "sig_20260603_143215",
    "indicator": "MACD",
    "actual_result": "loss",  # 实盘亏损
    ...
}
```

**问题**：
1. 失败案例与成功案例都存在ChromaDB中
2. 检索历史相似信号时，是否应该排除失败案例？
3. 失败案例积累过多是否影响检索性能？

**修复建议**：
```python
# 增加metadata字段
chroma_db.add_failure_case({
    "signal_id": "sig_20260603_143215",
    "indicator": "MACD",
    "case_type": "failure",  # 标记为失败案例
    "failure_reason": "MACD近期失效率高",
    ...
})

# 检索时可选择性过滤
def search_similar_signals(query: dict, include_failures: bool = False):
    """检索相似信号"""
    where_clause = {"case_type": "success"} if not include_failures else {}
    results = chroma_db.query(
        query_embedding=query,
        where=where_clause,
        n_results=10
    )
    return results
```

---

## Q2 盲点检测（发现遗漏）

### 审查结果：❌ **发现 5 个盲点**

| 盲点ID | 描述 | 严重度 | 修复建议 |
|--------|------|--------|---------|
| **Q2-1** | **自进化效果监控指标缺失**：如何量化"准确率提升>5%"的基准？ | 🟡 **中** | 定义基准准确率（最近30天平均），滚动计算 |
| **Q2-2** | **权重调整边界未定义**：indicator_weight最小/最大值是多少？会降到0吗？ | 🟡 **中** | 设置权重边界：0.05 ≤ weight ≤ 0.6 |
| **Q2-3** | **GUI自进化面板API未定义**：前端如何获取进化历史、执行回滚？ | 🟡 **中** | 增加3个API：/api/evolution/history, /api/evolution/rollback, /api/evolution/status |
| **Q2-4** | **风控等级与信号推送的关系未明确**：Locked状态是否暂停所有推送？ | 🟡 **中** | 明确规则：Locked状态下暂停HIGH推送，仅记录 |
| **Q2-5** | **过拟合风险**：对历史数据优化，对未来无效怎么办？ | 🔴 **高** | 增加交叉验证（训练集70% + 验证集30%），验证集准确率也需>5% |

### Q2-1 详细说明：自进化效果监控指标缺失

**方案描述**（送审方案 L6.4）：
```
新权重必须通过回测验证（准确率提升>5%）
```

**问题**：
1. "准确率提升>5%"的基准是什么？
2. 是相对于昨天？上周？还是初始权重？
3. 如何避免基准漂移导致误判？

**修复建议**：
```python
def calculate_baseline_accuracy(days: int = 30) -> float:
    """计算基准准确率（最近N天平均）"""
    recent_trades = get_trades_in_last_days(days)
    
    correct_predictions = 0
    total_predictions = 0
    
    for trade in recent_trades:
        if trade.signal_id:
            signal = get_signal(trade.signal_id)
            if signal.cfa_score >= 0.8 and trade.profit > 0:
                correct_predictions += 1
            elif signal.cfa_score < 0.5 and trade.profit < 0:
                correct_predictions += 1
            total_predictions += 1
    
    return correct_predictions / total_predictions if total_predictions > 0 else 0.5

def validate_evolution(new_weights: dict) -> bool:
    """验证新权重效果"""
    baseline = calculate_baseline_accuracy(30)  # 基准：最近30天
    new_accuracy = backtest_with_weights(new_weights, days=30)
    
    improvement = new_accuracy - baseline
    
    if improvement > 0.05:  # 提升>5%
        return True
    else:
        return False
```

### Q2-2 详细说明：权重调整边界未定义

**方案描述**（送审方案 L6.2）：
```
MACD失效率>60% → 权重降低20%
RSI失效率<30% → 权重增加20%
```

**问题**：
1. 如果MACD连续10天失效率>60%，权重会降到0吗？
2. 权重为0后，该指标彻底失效？
3. 如果所有指标权重都极端化（某个0.8，其他0.05），系统是否还可靠？

**修复建议**：
```python
# 设置权重边界
WEIGHT_BOUNDS = {
    "min": 0.05,  # 最低权重5%
    "max": 0.6,   # 最高权重60%
}

def adjust_weight(indicator: str, current_weight: float, adjustment: float) -> float:
    """调整权重（带边界保护）"""
    new_weight = current_weight * (1 + adjustment)
    
    # 边界保护
    new_weight = max(WEIGHT_BOUNDS["min"], new_weight)
    new_weight = min(WEIGHT_BOUNDS["max"], new_weight)
    
    # 归一化
    all_weights = get_current_weights()
    all_weights[indicator] = new_weight
    total = sum(all_weights.values())
    all_weights = {k: v/total for k, v in all_weights.items()}
    
    return all_weights[indicator]
```

### Q2-3 详细说明：GUI自进化面板API未定义

**方案描述**（送审方案 L3.3）：
```html
<button class="btn btn-secondary" onclick="showEvolutionHistory()">查看进化历史</button>
<button class="btn btn-warning" onclick="rollbackEvolution()">回滚</button>
```

**问题**：
1. 前端如何获取进化历史？
2. 回滚API是什么？
3. 如何获取当前进化状态？

**修复建议**：
```python
# 新增API端点

@app.get("/api/evolution/history")
async def get_evolution_history(limit: int = 50):
    """获取进化历史"""
    # 从SQLite/ChromaDB读取进化记录
    # 返回: {history: [{timestamp, dimension, before_weights, after_weights, 
    #                   before_accuracy, after_accuracy, improvement}]}
    pass

@app.post("/api/evolution/rollback")
async def rollback_evolution(evolution_id: str):
    """回滚到指定进化版本"""
    # 恢复指定版本的权重
    # 返回: {success: true, message: "已回滚到2026-06-03的版本"}
    pass

@app.get("/api/evolution/status")
async def get_evolution_status():
    """获取当前进化状态"""
    # 返回: {
    #   last_evolution_time: "2026-06-03 18:30",
    #   current_dimension: "indicator_weight",
    #   total_evolutions: 12,
    #   success_rate: 0.833,
    #   is_enabled: true,
    #   current_weights: {"MACD": 0.32, "RSI": 0.36, ...}
    # }
    pass
```

### Q2-4 详细说明：风控等级与信号推送的关系未明确

**方案描述**（送审方案 L3.3）：
```
风控等级：Normal → Caution → Warning → Locked
```

**问题**：
1. Locked状态下是否还推送HIGH信号？
2. 如果用户强制交易，系统如何处理？
3. 风控等级是否影响自进化引擎？

**修复建议**：
```python
# 明确风控等级与推送的关系
RISK_LEVEL_PUSH_RULES = {
    "Normal": {
        "HIGH": "push_gui + push_webhook",
        "MEDIUM": "record_only",
        "LOW": "discard"
    },
    "Caution": {
        "HIGH": "push_gui + push_webhook + add_warning",
        "MEDIUM": "record_only + add_note",
        "LOW": "discard"
    },
    "Warning": {
        "HIGH": "push_gui_only + strong_warning",
        "MEDIUM": "discard",
        "LOW": "discard"
    },
    "Locked": {
        "HIGH": "record_only + no_push",  # 暂停所有推送
        "MEDIUM": "discard",
        "LOW": "discard"
    }
}

def push_signal(signal: dict, risk_level: str):
    """根据风控等级推送信号"""
    rules = RISK_LEVEL_PUSH_RULES.get(risk_level, RISK_LEVEL_PUSH_RULES["Normal"])
    action = rules.get(signal['decision'], "discard")
    
    if "push_gui" in action:
        push_to_gui(signal)
    if "push_webhook" in action:
        push_to_webhook(signal)
    if "record_only" in action:
        record_signal(signal)
    if "add_warning" in action:
        add_warning_to_signal(signal, "当前处于冷静期，请注意风险控制")
```

### Q2-5 详细说明：过拟合风险

**问题**：
1. 自进化机制对历史数据优化，可能过拟合
2. 对历史数据准确率提升>5%，但对未来新数据无效
3. 如何避免过拟合？

**修复建议**：
```python
def validate_evolution_with_cross_validation(new_weights: dict) -> bool:
    """交叉验证新权重效果"""
    
    # 分割数据集：70%训练，30%验证
    train_trades, test_trades = split_trades(ratio=0.7)
    
    # 训练集准确率
    train_accuracy = backtest_with_weights(new_weights, trades=train_trades)
    
    # 验证集准确率
    test_accuracy = backtest_with_weights(new_weights, trades=test_trades)
    
    # 基准准确率
    baseline = calculate_baseline_accuracy(30)
    
    # 双重要求：训练集和验证集都需提升>3%
    train_improvement = train_accuracy - baseline
    test_improvement = test_accuracy - baseline
    
    if train_improvement > 0.03 and test_improvement > 0.03:
        return True  # 通过交叉验证
    else:
        return False  # 可能过拟合，拒绝应用
```

---

## Q3 最终验证（风险评估）

### 审查结果：✅ **通过**（风险等级：**中**）

### 残余风险

| 风险ID | 描述 | 风险等级 | 缓解措施 |
|--------|------|---------|---------|
| **R1** | 自进化引擎触发时机不明确 | 🟡 **中** | 明确触发时间，异步执行 |
| **R2** | signal_id关联为可选，可能无法回溯 | 🟡 **中** | 增加智能匹配逻辑 |
| **R3** | 失败案例库与成功案例混存 | 🟡 **中** | 增加case_type字段过滤 |
| **R4** | 自进化效果基准不明确 | 🟡 **中** | 定义30天滚动基准 |
| **R5** | 权重调整边界未定义 | 🟡 **中** | 设置0.05-0.6边界 |
| **R6** | GUI自进化面板API缺失 | 🟡 **中** | 增加3个API端点 |
| **R7** | 风控等级与推送关系不明确 | 🟡 **中** | 定义RISK_LEVEL_PUSH_RULES |
| **R8** | 过拟合风险 | 🔴 **高** | 增加交叉验证 |

### 总体评估

| 维度 | 评分 | 说明 |
|------|------|------|
| **架构合理性** | ✅ 优秀 | RTS成熟，CFA对接合理，自进化机制完善 |
| **公式正确性** | ✅ 正确 | 保留现有加权求和，time_decay/fcg_multiplier完整 |
| **GUI完整性** | ✅ 完整 | 5大模块齐全，参照审批悬浮窗架构 |
| **自进化可行性** | ⚠️ 中 | 需增加交叉验证、边界保护、异步执行 |
| **风险控制** | ⚠️ 中 | 需明确风控等级与推送关系、过拟合防护 |

### 最终结论

**✅ 批准实施，但必须先修正以下问题**：

1. 🔴 **必须修正**（阻塞实施）：
   - 增加交叉验证机制（防止过拟合）
   - 设置权重调整边界（0.05-0.6）
   - 明确风控等级与推送关系（RISK_LEVEL_PUSH_RULES）

2. 🟡 **建议优化**（不阻塞实施）：
   - 明确自进化触发时间（每日18:30）
   - 增加智能信号匹配逻辑（signal_id可选时）
   - 失败案例库增加case_type字段
   - 定义自进化效果基准（30天滚动）
   - 增加GUI自进化API（history/rollback/status）

---

## 修正后的 V6 方案（实施版本）

### 核心修正1：交叉验证机制

```python
def validate_evolution_with_cross_validation(new_weights: dict) -> bool:
    """交叉验证新权重效果（防止过拟合）"""
    
    # 分割数据集：70%训练，30%验证
    train_trades, test_trades = split_trades(ratio=0.7)
    
    # 训练集准确率
    train_accuracy = backtest_with_weights(new_weights, trades=train_trades)
    
    # 验证集准确率
    test_accuracy = backtest_with_weights(new_weights, trades=test_trades)
    
    # 基准准确率
    baseline = calculate_baseline_accuracy(30)
    
    # 双重要求：训练集和验证集都需提升>3%
    train_improvement = train_accuracy - baseline
    test_improvement = test_accuracy - baseline
    
    if train_improvement > 0.03 and test_improvement > 0.03:
        return True  # 通过交叉验证
    else:
        return False  # 可能过拟合，拒绝应用
```

### 核心修正2：权重调整边界

```python
# 设置权重边界
WEIGHT_BOUNDS = {
    "min": 0.05,  # 最低权重5%
    "max": 0.6,   # 最高权重60%
}

def adjust_weight(indicator: str, current_weight: float, adjustment: float) -> float:
    """调整权重（带边界保护）"""
    new_weight = current_weight * (1 + adjustment)
    
    # 边界保护
    new_weight = max(WEIGHT_BOUNDS["min"], new_weight)
    new_weight = min(WEIGHT_BOUNDS["max"], new_weight)
    
    # 归一化
    all_weights = get_current_weights()
    all_weights[indicator] = new_weight
    total = sum(all_weights.values())
    all_weights = {k: v/total for k, v in all_weights.items()}
    
    return all_weights[indicator]
```

### 核心修正3：风控等级与推送规则

```python
# 明确风控等级与推送的关系
RISK_LEVEL_PUSH_RULES = {
    "Normal": {
        "HIGH": "push_gui + push_webhook",
        "MEDIUM": "record_only",
        "LOW": "discard"
    },
    "Caution": {
        "HIGH": "push_gui + push_webhook + add_warning",
        "MEDIUM": "record_only + add_note",
        "LOW": "discard"
    },
    "Warning": {
        "HIGH": "push_gui_only + strong_warning",
        "MEDIUM": "discard",
        "LOW": "discard"
    },
    "Locked": {
        "HIGH": "record_only + no_push",  # 暂停所有推送
        "MEDIUM": "discard",
        "LOW": "discard"
    }
}
```

### 实施路径调整

| Phase | 原计划 | 修正后 | 变化 |
|-------|--------|--------|------|
| Phase 1-4 | 不变 | 不变 | - |
| Phase 5 | GUI+实盘 | +风控等级推送规则 | 增加RISK_LEVEL_PUSH_RULES |
| Phase 6 | 自进化 | +交叉验证+边界保护 | 增加防过拟合机制 |

**修正后实施周期**：22天（原计划不变）

---

## 审计结论

| 项目 | 结果 |
|------|------|
| **Q1 方案审查** | ⚠️ 有条件通过（3个新工程风险） |
| **Q2 盲点检测** | ❌ 发现 5 个盲点 |
| **Q3 最终验证** | ✅ 通过（风险等级：中） |
| **总体风险等级** | **中** |
| **是否批准实施** | ✅ **批准**（必须先修正3个必须修正项） |

### 必须修正项（阻塞实施）

1. ✅ 增加交叉验证机制（防止过拟合）
2. ✅ 设置权重调整边界（0.05-0.6）
3. ✅ 明确风控等级与推送关系（RISK_LEVEL_PUSH_RULES）

### 建议优化项（不阻塞实施）

1. 明确自进化触发时间（每日18:30）
2. 增加智能信号匹配逻辑
3. 失败案例库增加case_type字段
4. 定义自进化效果基准（30天滚动）
5. 增加GUI自进化API

---

**审计者**：思雅（CFA Agent）  
**审计时间**：2026-06-03  
**验证方法**：基于真正RTS项目代码手动三问验证  
**批准状态**：待修正3个必须修正项后实施
