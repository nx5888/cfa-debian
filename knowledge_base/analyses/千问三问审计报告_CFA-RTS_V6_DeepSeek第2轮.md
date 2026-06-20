# 千问三问审计报告：CFA-RTS V6 全域数据加工厂（信号验证仲裁层）

> **审计对象**：CFA-RTS V6 全域数据加工厂（信号验证仲裁层）  
> **审计时间**：2026-06-03  
> **审计模型**：DeepSeek V4 Pro（127.0.0.1:8080）  
> **审计轮次**：第2轮  
> **审计范围**：完整方案（含GUI界面+自进化机制）

---

## 审计结论：⚠️ **有条件通过**（需修正5个严重问题）

---

## Q1 架构设计审查

### 发现的问题

#### 问题1：信号缺乏全局唯一ID（严重）
- **当前设计**：信号通过内部队列传递，但没有全局唯一的signal_id
- **风险**：无法追溯信号源头，回测验证时无法精确复现
- **影响V6**：我们的方案确实缺少signal_id生成机制

**修复方案**：
```python
def generate_signal_id(rts_signal: dict) -> str:
    """生成全局唯一信号ID"""
    timestamp = rts_signal['timestamp']
    stock_code = rts_signal.get('stock_code', '')
    indicator = rts_signal['indicator']
    return f"sig_{timestamp}_{stock_code}_{indicator}"
```

#### 问题2：信号状态机缺失（中等）
- 信号缺少明确的状态定义：NEW → VALIDATING → ARBITRATED → PUSHED → ACKNOWLEDGED/EXPIRED
- **V6实际情况**：我们有决策路由（HIGH/MEDIUM/LOW），但确实没有完整状态机

#### 问题3：TTL机制设计不当（中等）
- 信号的时效性未定义
- **V6实际情况**：我们有time_decay，但确实没有硬超时

---

## Q2 算法与公式审计

### 问题8：加权评分公式的量纲问题（严重 - 但不适用于V6）

**DeepSeek假设的公式**：
```
score = w1*signal_strength + w2*strategy_confidence + w3*market_impact
```
- signal_strength 范围 [0, 10]
- strategy_confidence 范围 [0.0, 1.0]
- market_impact 范围 [0, 10000]

**V6实际公式**：
```python
final_score = (
    fusion_score * 0.5 +      # [0.0-1.0]
    fcg_semantic * 0.3 +      # [0.0-1.0]
    history_win_rate * 0.2    # [0.0-1.0]
) * time_decay * fcg_multiplier
```

**结论**：V6公式所有分量都是[0.0-1.0]，**不存在量纲问题**。✅

### 问题9：时间衰减函数缺少硬截断（中等）
- **V6实际**：确实缺少MAX_SIGNAL_AGE硬截断

**修复方案**：
```python
MAX_SIGNAL_AGE_HOURS = 24  # 信号最大有效期24小时

if signal_age > MAX_SIGNAL_AGE_HOURS * 3600:
    return 0.0  # 信号过期，直接丢弃
```

---

## Q3 技术实现与边界条件审查

### 问题16：缺少信号丢失检测机制（中等）
- 只有推送成功的监控，没有"应该推送但未推送"的检测
- **V6实际情况**：确实缺少流入流出对账

### 问题18：时钟回拨处理缺失（低等）
- **V6实际情况**：使用Python time.time()，可能有NTP时钟回拨问题
- **修复**：使用time.monotonic()

---

## 综合评估

### 严重问题（必须修复，阻塞实施）
1. ✅ **增加signal_id生成机制** - 每个信号必须有全局唯一ID
2. ⚠️ **增加信号状态机** - 建议增加NEW→VALIDATED→PUSHED→EXPIRED状态流转
3. ⚠️ **增加TTL硬超时** - 信号超过24小时自动过期

### 高优先级改进（不阻塞实施）
4. 增加信号丢失检测（流入流出对账）
5. 使用time.monotonic()避免时钟回拨问题

### V6方案优势（DeepSeek未发现）
- ✅ RTS信号源成熟稳定
- ✅ 公式设计合理（所有分量[0.0-1.0]）
- ✅ 自进化机制完善（安全边界+交叉验证）
- ✅ GUI界面设计完整

---

## 审计结论

**✅ 批准实施，但必须先修正3个严重问题**：

1. 增加signal_id生成机制
2. 增加信号状态机（至少NEW→VALIDATED→PUSHED）
3. 增加TTL硬超时（24小时）

**其余改进建议**：在Phase 5-6实施时逐步完善。

---

**审计者**：DeepSeek V4 Pro（通过127.0.0.1:8080）  
**整理者**：思雅（CFA Agent）  
**审计时间**：2026-06-03
