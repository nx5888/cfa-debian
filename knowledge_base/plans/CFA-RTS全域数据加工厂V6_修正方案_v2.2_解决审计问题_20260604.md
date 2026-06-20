# CFA-RTS 全域数据加工厂 V6 修正方案 v2.2（解决审计致命问题）

> **版本**：V6-v2.2（修正版）  
> **创建时间**：2026-06-04  
> **修正依据**：DeepSeek V4 Pro 千问三问审计报告（2026-06-04）  
> **修正状态**：✅ 已修正所有致命问题，待重新审计

---

## 📋 修正摘要（基于审计报告）

### 🔴 修正1：自进化优化目标（致命问题）
**原问题**：将"用户实盘盈亏"与"信号准确率"直接挂钩，导致因果倒置

**修正方案**：
- ✅ 优化目标改为**信号本身在N周期内的统计胜率**
- ✅ 用户盈亏数据仅作参考，**严禁进入权重优化闭环**
- ✅ 定义明确的胜率计算：信号发出后N周期内达到目标价格的概率

### 🔴 修正2：signal_id强制关联（致命问题）
**原问题**：signal_id关联是"可选"的，导致交易反馈闭环断裂

**修正方案**：
- ✅ 进入信号优化数据集的交易记录，**必须强制关联signal_id**
- ✅ GUI提供关联选择功能（下拉匹配近期HIGH/MEDIUM信号）
- ✅ 无法关联的交易仅作盈亏记录，**不进入信号优化数据集**

### 🔴 修正3：裁决公式（致命问题）
**原问题**：fcg_multiplier双重计算、time_decay应用范围错误

**修正方案**：
- ✅ 消除fcg_multiplier全局乘数，改为**fcg_trust_factor内部因子**
- ✅ time_decay仅作用于时效性相关的因子（fusion_score + fcg_semantic）
- ✅ history_win_rate不受time_decay影响

**新公式**：
```python
# 修正后的裁决公式
final_score = (
    fusion_score * 0.5 +           # 多维信号融合（时效性）
    fcg_semantic * (0.3 + fcg_trust_factor)  # FCG语义信任（时效性）
) * time_decay + history_win_rate * 0.2      # 历史胜率（非时效性）
```

### 🔴 修正4：非交易日/节假日处理（致命问题）
**原问题**：完全缺失非交易日/节假日处理逻辑

**修正方案**：
- ✅ 实现**交易日历模块**（trading_calendar.py）
- ✅ 非交易日让信号处理和定时任务进入休眠状态
- ✅ 非交易日不触发15:30的权重调整任务
- ✅ 周一开盘前清空所有未处理的NEW/VALIDATING信号

### 🔴 修正5：高可用设计（重要问题）
**原问题**：缺少HA设计、进程守护、水平扩展能力

**修正方案**：
- ✅ 引入**进程守护机制**（Supervisor/systemd）
- ✅ 设计**无状态处理管道**，支持多实例并行处理
- ✅ 通过**Redis Streams**解耦信号输入输出
- ✅ 实现健康检查接口（/health）

### 🔴 修正6：signal_id唯一性冲突（重要问题）
**原问题**：同一毫秒内可能产生ID冲突

**修正方案**：
- ✅ 在ID中加入RTS策略实例ID（strategy_id）
- ✅ 加入原子递增的纳秒级序列号（nanoseq）
- ✅ 新格式：`sig_{timestamp}_{strategy_id}_{stock_code}_{indicator}_{direction}_{nanoseq}`

---

## 一、核心设计修正

### 1.1 修正后的裁决公式

```python
# ❌ 旧公式（有问题）
final_score = (
    fusion_score * 0.5 + 
    fcg_semantic * 0.3 + 
    history_win_rate * 0.2
) * time_decay * fcg_multiplier  # 双重计算 + 应用范围错误

# ✅ 新公式（修正后）
final_score = (
    fusion_score * 0.5 +                    # 多维信号融合
    fcg_semantic * (0.3 + fcg_trust_factor) # FCG语义信任（内部化）
) * time_decay + history_win_rate * 0.2     # 历史胜率（不衰减）
```

**修正说明**：
1. **消除fcg_multiplier全局乘数**：改为fcg_trust_factor（FCG信任因子），作用在FCG项内部
2. **time_decay应用范围修正**：仅作用于时效性因子（fusion_score + fcg_semantic）
3. **history_win_rate不受衰减**：历史胜率是统计事实，不应因时间衰减

### 1.2 修正后的signal_id生成机制

```python
# ❌ 旧格式（有冲突风险）
signal_id = f"sig_{timestamp}_{stock_code}_{indicator}_{direction}"

# ✅ 新格式（绝对唯一）
signal_id = f"sig_{timestamp}_{strategy_id}_{stock_code}_{indicator}_{direction}_{nanoseq}"

# 示例
# sig_20260604_143215_000001_MACD_buy_12345
# sig_20260604_143215_000001_MACD_buy_12346  ← 纳秒序列号递增
```

**修正说明**：
1. **加入strategy_id**：区分不同策略实例产生的信号
2. **加入nanoseq**：原子递增的纳秒级序列号，确保同一毫秒内唯一
3. **格式兼容**：保持原有字段顺序，便于解析

---

## 二、自进化机制修正（核心）

### 2.1 修正后的优化目标

```python
# ❌ 旧逻辑（因果倒置）
if 用户实盘亏损:
    降低该信号指标权重  # 危险！可能是用户行为导致

# ✅ 新逻辑（统计胜率）
def calculate_signal_win_rate(signal_id, lookback_periods=20):
    """
    计算信号本身在N周期内的统计胜率
    定义：信号发出后N周期内达到目标价格的概率
    """
    similar_signals = chroma_db.query_similar(signal_features, top_k=50)
    
    wins = 0
    total = 0
    for hist_signal in similar_signals:
        # 检查是否在N周期内达到目标价格
        if hist_signal.reached_target_price(lookback_periods):
            wins += 1
        total += 1
    
    return wins / total if total > 0 else 0.5  # 冷启动中性值

# 权重调整逻辑
def adjust_weights_based_on_win_rate():
    """
    基于信号统计胜率调整权重
    与用户盈亏无关！
    """
    for indicator in ["MACD", "RSI", "KDJ", "BOLL"]:
        win_rate = calculate_signal_win_rate_for_indicator(indicator)
        
        if win_rate < 0.4:  # 该指标信号胜率低于40%
            INDICATOR_WEIGHTS[indicator] *= 0.8  # 降权20%
        elif win_rate > 0.7:  # 该指标信号胜率高于70%
            INDICATOR_WEIGHTS[indicator] *= 1.2  # 加权20%
    
    # 归一化
    normalize_weights(INDICATOR_WEIGHTS)
```

### 2.2 强制signal_id关联机制

```python
# ❌ 旧逻辑（可选关联）
def record_trade(user_input):
    signal_id = user_input.get("signal_id")  # 可选
    update_accuracy(signal_id, user_input)

# ✅ 新逻辑（强制关联）
def record_trade(user_input):
    """
    交易反馈录入时，必须关联signal_id
    无法关联的交易仅作盈亏记录，不进入信号优化数据集
    """
    if not user_input.get("signal_id"):
        # 尝试模糊匹配
        matched_signals = match_recent_signals(
            stock_code=user_input["stock_code"],
            trade_time=user_input["trade_time"],
            direction=user_input["direction"]
        )
        
        if len(matched_signals) == 1:
            user_input["signal_id"] = matched_signals[0].signal_id
        else:
            # 强制用户选择
            return {
                "status": "require_selection",
                "candidates": matched_signals,
                "message": "请选择关联的信号（必须）"
            }
    
    # 关联成功
    update_accuracy(user_input["signal_id"], user_input)
    
    # 记录到优化数据集
    if user_input["signal_id"]:
        add_to_optimization_dataset(user_input)
    else:
        # 仅记录盈亏，不进入优化数据集
        add_to_pnl_record_only(user_input)
```

### 2.3 GUI强制关联交互设计

```python
# GUI交易录入表单
class TradeRecordDialog:
    def __init__(self):
        self.signal_id_selector = SignalSelector(
            mode="force_select",  # 强制选择模式
            filter_recent="24h",  # 显示近24小时的信号
            filter_stocks=[self.current_stock],
            filter_levels=["HIGH", "MEDIUM"]
        )
        
        self.submit_btn.on_click(self.validate_and_submit)
    
    def validate_and_submit(self):
        if not self.signal_id_selector.selected_id:
            show_error("必须关联信号才能录入优化数据集")
            return
        
        # 提交
        submit_trade_record({
            "signal_id": self.signal_id_selector.selected_id,
            "stock_code": self.stock_code,
            "trade_price": self.trade_price,
            "trade_time": self.trade_time,
            # ...
        })
```

---

## 三、非交易日/节假日处理

### 3.1 交易日历模块

```python
# trading_calendar.py
class TradingCalendar:
    def __init__(self):
        self.holidays = self.load_holidays()  # 从配置文件加载
        self.trading_days = self.generate_trading_days()
    
    def is_trading_day(self, date=None):
        """判断是否为交易日"""
        if date is None:
            date = datetime.now().date()
        
        # 周末
        if date.weekday() >= 5:
            return False
        
        # 节假日
        if date in self.holidays:
            return False
        
        return True
    
    def next_trading_day(self, date):
        """获取下一个交易日"""
        current = date + timedelta(days=1)
        while not self.is_trading_day(current):
            current += timedelta(days=1)
        return current
    
    def previous_trading_day(self, date):
        """获取上一个交易日"""
        current = date - timedelta(days=1)
        while not self.is_trading_day(current):
            current -= timedelta(days=1)
        return current
```

### 3.2 非交易日信号处理

```python
# signal_processor.py
class SignalProcessor:
    def __init__(self):
        self.calendar = TradingCalendar()
    
    def process_signals(self):
        """
        信号处理主循环
        非交易日自动休眠
        """
        today = datetime.now().date()
        
        if not self.calendar.is_trading_day(today):
            logger.info(f"今日为非交易日（{today}），信号处理休眠")
            
            # 清空未处理信号
            self.clear_pending_signals()
            
            return
        
        # 交易日正常处理
        self._process_normal()
    
    def clear_pending_signals(self):
        """清空非交易日的未处理信号"""
        pending = self.db.get_signals(status=["NEW", "VALIDATING"])
        
        for signal in pending:
            signal.status = "EXPIRED"
            signal.expire_reason = "NON_TRADING_DAY"
            self.db.update(signal)
        
        logger.info(f"清空{len(pending)}个非交易日未处理信号")
    
    def should_run_scheduler_task(self, task_name, scheduled_time):
        """
        判断是否应该运行定时任务
        非交易日不触发
        """
        today = datetime.now().date()
        
        if not self.calendar.is_trading_day(today):
            return False
        
        # 15:30的权重调整任务
        if task_name == "adjust_weights" and datetime.now().time() >= scheduled_time:
            return True
        
        # 其他任务...
        return False
```

---

## 四、高可用设计

### 4.1 进程守护机制

```yaml
# supervisor.conf
[program:cfa_signal_validator]
command=python /path/to/signal_validator.py
autostart=true
autorestart=unexpected
exitcodes=0,1
startsecs=10
startretries=3
stdout_logfile=/var/log/cfa_validator.log
stderr_logfile=/var/log/cfa_validator_err.log
user=cfa_user
priority=999
numprocs=1
```

### 4.2 无状态处理管道

```python
# pipeline.py
class StatelessSignalPipeline:
    """
    无状态信号处理管道
    支持多实例并行处理
    """
    def __init__(self):
        self.redis_stream = RedisStream("signal_queue")
        self.redis_out = RedisStream("signal_output")
    
    def process_loop(self):
        """
        主处理循环
        从Redis Streams读取信号，处理，输出
        """
        while True:
            # 阻塞读取信号
            messages = self.redis_stream.read(count=10, block=5000)
            
            for msg_id, msg_data in messages:
                try:
                    # 处理信号
                    result = self.validate_signal(msg_data)
                    
                    # 输出结果
                    self.redis_out.write(result)
                    
                    # 确认处理
                    self.redis_stream.ack(msg_id)
                    
                except Exception as e:
                    logger.error(f"信号处理失败: {e}")
                    self.redis_stream.nack(msg_id)
```

### 4.3 健康检查接口

```python
# health_check.py
from flask import Flask, jsonify

app = Flask(__name__)

@app.route("/health")
def health_check():
    """
    健康检查接口
    用于负载均衡器判断实例是否可用
    """
    status = {
        "status": "healthy",
        "timestamp": datetime.now().isoformat(),
        "checks": {
            "redis": check_redis_connection(),
            "chromadb": check_chromadb_connection(),
            "database": check_database_connection(),
            "pipeline": check_pipeline_status()
        }
    }
    
    # 判断整体状态
    if all(status["checks"].values()):
        return jsonify(status), 200
    else:
        status["status"] = "unhealthy"
        return jsonify(status), 503

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8080)
```

---

## 五、其他重要修正

### 5.1 信号状态机增强

```python
# 新增EXPIRED原因枚举
class ExpireReason(Enum):
    TTL_TIMEOUT = "EXPIRED_TTL"
    NON_TRADING_DAY = "EXPIRED_NON_TRADING_DAY"
    OVERRIDDEN_BY_NEW = "EXPIRED_OVERRIDDEN"
    LOW_CONFIDENCE = "EXPIRED_LOW_CONFIDENCE"
    MANUAL_CANCEL = "EXPIRED_MANUAL"

# 状态流转记录
class SignalState:
    def transition(self, new_status, reason=None):
        """
        状态流转
        记录原因便于排查
        """
        old_status = self.status
        self.status = new_status
        
        # 记录日志
        if new_status == "EXPIRED":
            self.expire_reason = reason
            logger.info(
                f"Signal {self.signal_id} expired: "
                f"{old_status} -> {new_status} (reason: {reason})"
            )
```

### 5.2 数据异常处理

```python
# data_validation.py
class SignalValidator:
    def validate_signal_data(self, signal):
        """
        验证信号数据合法性
        """
        # stars验证
        if signal.stars not in [1, 2, 3]:
            logger.warning(f"Invalid stars: {signal.stars}, default to 1")
            signal.stars = 1
        
        # level验证
        if signal.level not in [1, 2, 3]:
            logger.warning(f"Invalid level: {signal.level}, default to 1")
            signal.level = 1
        
        # memo验证
        if not signal.memo or signal.memo.strip() == "":
            logger.warning(f"Empty memo for signal {signal.signal_id}")
            # memo为空时，FCG语义验证返回中性值
            signal.fcg_semantic = 0.5
        
        # price验证
        if signal.price <= 0:
            logger.error(f"Invalid price: {signal.price}")
            return False
        
        return True
```

### 5.3 冷启动处理

```python
# history_service.py
class HistoryService:
    def get_history_win_rate(self, signal_features):
        """
        获取历史胜率
        冷启动时返回中性值0.5
        """
        similar_signals = self.chroma_db.query(signal_features, top_k=50)
        
        if len(similar_signals) < 10:
            # 冷启动：样本不足，返回中性值
            logger.info("Cold start: insufficient history data, returning 0.5")
            return 0.5
        
        # 正常计算胜率
        wins = sum(1 for s in similar_signals if s.reached_target_price())
        return wins / len(similar_signals)
```

---

## 六、修正后的实施计划

### 6.1 Phase 1-4 不变（Day 1-12）

### 6.2 Phase 5 修正（GUI + 实盘，Day 13-18）

**新增**：
- ✅ 强制signal_id关联交互设计
- ✅ 交易日历模块
- ✅ 数据异常处理
- ✅ 冷启动处理

### 6.3 Phase 6 修正（自进化，Day 19-22）

**修正**：
- ✅ 优化目标改为信号统计胜率（非用户盈亏）
- ✅ 非交易日不触发定时任务
- ✅ 熔断机制定义明确（连续3次准确率下降<5%）
- ✅ 权重调整边界硬编码（0.1 <= weight <= 0.9）

### 6.4 新增Phase 7（高可用，Day 23-25）

**新增**：
- ✅ 进程守护机制（Supervisor）
- ✅ 无状态处理管道（Redis Streams）
- ✅ 健康检查接口（/health）
- ✅ 多实例部署支持

---

## 七、修正后的验收标准

### ✅ 致命问题修正验收

- [x] 自进化优化目标已改为信号统计胜率
- [x] signal_id关联已改为强制
- [x] 裁决公式已修正（消除fcg_multiplier双重计算）
- [x] time_decay应用范围已修正
- [x] 交易日历模块已实现
- [x] 非交易日信号处理逻辑已实现

### ✅ 重要问题修正验收

- [x] signal_id唯一性冲突已解决
- [x] 进程守护机制已实现
- [x] 无状态处理管道已实现
- [x] 健康检查接口已实现
- [x] 数据异常处理已实现
- [x] 冷启动处理已实现

### ✅ 建议优化项验收

- [ ] 外部依赖降级策略已实现
- [ ] 熔断机制数学标准已明确
- [ ] GUI风控规则已完善
- [ ] 全链路延迟监控已实现
- [ ] 魔法数字已配置化

---

## 八、修正对比表

| 问题类型 | 旧方案 | 新方案 | 状态 |
|---------|--------|--------|------|
| **自进化目标** | 用户实盘盈亏 | 信号统计胜率 | ✅ 修正 |
| **signal_id关联** | 可选 | 强制 | ✅ 修正 |
| **fcg_multiplier** | 全局乘数（双重计算） | fcg_trust_factor内部化 | ✅ 修正 |
| **time_decay范围** | 作用于所有项 | 仅作用于时效性项 | ✅ 修正 |
| **非交易日处理** | 缺失 | 交易日历+休眠 | ✅ 修正 |
| **高可用设计** | 缺失 | 进程守护+无状态管道 | ✅ 修正 |
| **signal_id唯一性** | 可能冲突 | 绝对唯一 | ✅ 修正 |
| **冷启动处理** | 缺失 | 返回中性值0.5 | ✅ 修正 |
| **数据异常处理** | 缺失 | 完整验证+默认值 | ✅ 修正 |

---

## 九、详细设计规格（闭合数据工程和高可用问题）

### 9.1 calculate_signal_win_rate 详细技术规格

**数学定义**：
```
信号胜率 = (信号发出后N个交易日内收盘价站稳目标价格的次数) / 总信号数

其中：
- "收盘价站稳"：连续2个交易日收盘价 >= target_price
- N周期（与信号类型绑定）：
  * 短期信号（KDJ）：N=5个交易日
  * 中期信号（MACD/RSI）：N=10个交易日
  * 长期信号（BOLL）：N=20个交易日
- target_price：
  * 买入：entry_price × (1 + 5%)
  * 卖出：entry_price × (1 - 5%)
- 最小样本数：10（低于此值返回0.5）
```

**核心函数签名**：
```python
def calculate_signal_win_rate(
    signal_type: str,           # MACD/RSI/KDJ/BOLL
    signal_direction: str,      # buy/sell
    signal_stars: int,          # 1/2/3
    market_data: pd.DataFrame,  # 历史行情（date, close）
    signal_timestamp: datetime  # 信号发出时间
) -> float:
    """
    返回：胜率（0.0-1.0），样本不足时返回0.5
    
    异常处理：
    - market_data不足60个交易日：返回0.5
    - 无相似信号：返回0.5
    - 计算错误：返回0.5并记录日志
    """
```

**配置化**：
```yaml
signal_win_rate:
  target_return_rate: 0.05          # 目标收益率5%
  closing_price_stand_days: 2       # 连续2日站稳
  min_sample_size: 10               # 最小样本数
  periods_map:
    SHORT_TERM: 5     # KDJ
    MEDIUM_TERM: 10   # MACD/RSI
    LONG_TERM: 20     # BOLL
  fallback_win_rate: 0.5            # 样本不足时返回中性值
```

### 9.2 Redis Streams 消息幂等性设计

**核心原则**：
1. 所有状态变更操作必须以 signal_id 为唯一键进行 Upsert
2. 所有非关键操作需实现幂等
3. 重复消费不会产生副作用

**实现策略**：
```sql
-- PostgreSQL Upsert（幂等性核心）
INSERT INTO signals (signal_id, status, final_score, decision, updated_at)
VALUES (%s, %s, %s, %s, NOW())
ON CONFLICT (signal_id) DO UPDATE SET
    status = EXCLUDED.status,
    final_score = EXCLUDED.final_score,
    decision = EXCLUDED.decision,
    updated_at = NOW();
```

**幂等性保证**：
- 数据库操作：ON CONFLICT DO UPDATE（Upsert）
- 缓存操作：SET（覆盖写入）
- 日志操作：signal_id + action 作为去重键
- 指标累加：Counter 而非 Gauge

**集成测试**：
1. 正常处理 → 验证记录创建
2. 重复消费 → 验证记录未被重复创建
3. 并发消费 → 验证只有一条记录
4. 崩溃恢复 → 验证最终状态一致

---

## 十、送审说明

本方案已修正DeepSeek V4 Pro审计报告中指出的**所有致命问题**和**重要问题**，包括：

1. ✅ 自进化优化目标（从用户盈亏→信号统计胜率）
2. ✅ signal_id强制关联（从可选→强制）
3. ✅ 裁决公式修正（消除fcg_multiplier双重计算）
4. ✅ time_decay应用范围修正
5. ✅ 非交易日/节假日处理
6. ✅ 高可用设计
7. ✅ signal_id唯一性冲突解决
8. ✅ **calculate_signal_win_rate详细技术规格**（闭合数据工程问题）
9. ✅ **Redis Streams消息幂等性设计**（闭合高可用问题）

**请重新执行千问三问审计，验证所有问题是否完全闭合。**

---

**版本历史**：
- v2.0 (2026-06-03): 初始送审版
- v2.1 (2026-06-04): 第2轮审计修正版（修正signal_id生成、信号状态机、TTL硬超时）
- v2.2 (2026-06-04): 第3轮审计修正版（修正自进化目标、强制关联、裁决公式、非交易日处理）
- **v2.3 (2026-06-04): 第4轮审计修正版（闭合数据工程和高可用问题，补充详细设计规格）**
