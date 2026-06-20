# CFA-RTS 全域数据加工厂 V6 送审方案（含GUI界面+自进化机制）

> **版本**：V6-R3（送审版）  
> **创建时间**：2026-06-03  
> **送审时间**：2026-06-03（待千问三问审计）  
> **基于**：真正RTS项目代码（data_server.py 3231行 + indicators.py 2349行）  
> **P1-P7分析**：已通过（基于真正代码验证）  
> **状态**：⭐ **待千问三问审计（含GUI界面+自进化机制）**

---

## 一、核心设计原则

### 1.1 RTS 已成熟，CFA 做减法

**RTS 输出已完善**：
- ✅ stars（3星/2星/1星）
- ✅ level（强3/中2/弱1）
- ✅ indicator（MACD/RSI/KDJ/BOLL）
- ✅ direction（buy/sell）
- ✅ memo（快速口诀）
- ✅ price（价格）

**CFA 不需要**：
- ❌ 格式转换层（rts_adapter.py）
- ❌ 重新计算指标
- ❌ 修改 RTS 输出

**CFA 只需要**：
- ✅ 直接解析 RTS 字段
- ✅ 多维信号融合
- ✅ FCG 语义验证
- ✅ 历史回测优化
- ✅ 实盘交易反馈
- ✅ 自进化、自修正

---

## 二、系统架构

```
┌─────────────────────────────────────────────────────────┐
│                    RTS 信号源 (已成熟)                   │
│  D:\workspace\RTS-reference\rts-monitor                  │
│  Output: stars + level + indicator + memo + price        │
│  Status: ✅ 已运行，无需改动                              │
└────────────────────────┬────────────────────────────────┘
                         │ ZeroMQ / HTTP
                         ▼
┌─────────────────────────────────────────────────────────┐
│                    CFA 仲裁大厅                           │
│  D:\workspace\_memory_\tools\                            │
│                                                          │
│  ┌──────────────────────────────────────────────────┐   │
│  │  Phase 1: 直接解析（Day 1-2）                     │   │
│  │  - cfa_agent.py 直接读取 stars, level, direction  │   │
│  │  - 无需 Adapter，字段映射在解析函数中完成          │   │
│  └──────────────────────────────────────────────────┘   │
│                          │                                │
│  ┌──────────────────────────────────────────────────┐   │
│  │  Phase 2: 多维融合（Day 3-5）                     │   │
│  │  - 按 indicator 加权（MACD 0.4, RSI 0.3...）      │   │
│  │  - level 作为强度修正因子                          │   │
│  │  - 融合公式：Σ(stars × weight × strength)          │   │
│  └──────────────────────────────────────────────────┘   │
│                          │                                │
│  ┌──────────────────────────────────────────────────┐   │
│  │  Phase 3: FCG语义验证（Day 6-8）                  │   │
│  │  - memo 关键词提取（金叉/死叉/背离/超卖...）      │   │
│  │  - 语义匹配增加信任度                              │   │
│  │  - FCG trust_score = 0.5 + keyword_boost          │   │
│  └──────────────────────────────────────────────────┘   │
│                          │                                │
│  ┌──────────────────────────────────────────────────┐   │
│  │  Phase 4: 历史回测（Day 9-12）                    │   │
│  │  - ChromaDB 检索类似信号组合                       │   │
│  │  - 计算历史胜率                                    │   │
│  │  - 优化权重参数                                    │   │
│  └──────────────────────────────────────────────────┘   │
│                          │                                │
│  ┌──────────────────────────────────────────────────┐   │
│  │  Phase 5: GUI + 实盘（Day 13-18）                 │   │
│  │  - 股票量化系统TAB（完整GUI界面）                  │   │
│  │  - 实盘交易反馈录入                                │   │
│  │  - 信号回溯验证                                    │   │
│  └──────────────────────────────────────────────────┘   │
│                          │                                │
│  ┌──────────────────────────────────────────────────┐   │
│  │  Phase 6: 自进化机制（Day 19-22）⭐新增           │   │
│  │  - 每日自动调整indicator_weight                   │   │
│  │  - 每周优化time_decay                             │   │
│  │  - 每月优化fcg_multiplier                         │   │
│  │  - 失败案例库（ChromaDB）                          │   │
│  └──────────────────────────────────────────────────┘   │
└────────────────────────┬────────────────────────────────┘
                         │
                         ▼
┌─────────────────────────────────────────────────────────┐
│                    展示与反馈层                           │
│  - GUI 8899端口（股票量化系统TAB）                       │
│  - 路径a：复制审批悬浮窗（买卖信号推送）                  │
│  - 路径b：复用webhook（安全警告渠道）                    │
│  - 实盘交易反馈 → 自进化闭环                             │
└─────────────────────────────────────────────────────────┘
```

---

## 三、GUI操作界面设计

### 3.1 模块定位

在 agent.html TAB导航栏中的位置：
```
概览 | 对话 | 认证 | 进程 | 修复 | 性能 | 模式 | 安全 | 破解 | 📈 股票量化系统
                                                              ↑ 替换"功能开发中"占位符
```

### 3.2 核心功能模块

**1. 实时信号流展示**
- RTS检测到的买卖信号（stars + level + indicator + memo）
- CFA裁决结果（final_confidence + 裁决状态）
- 信号过滤（按置信度：HIGH/MEDIUM/LOW；按指标：MACD/RSI/KDJ/BOLL）

**2. 实盘交易反馈**（复制RTS冷却弹窗）
- 交易录入表单（买入金额、卖出金额、关联信号ID、交易备注）
- 盈亏自动计算
- 风控状态面板（今日盈亏、连续亏损、胜率、风控等级）

**3. 信号回溯验证**
- 根据实盘结果更新信号准确率
- 分析不准确原因（指标权重？市场环境？）
- 记录失败案例到ChromaDB

**4. 自进化监控面板**（⭐新增）
- 最后进化时间
- 进化维度（indicator_weight / time_decay / fcg_multiplier）
- 调整前后准确率对比
- 权重变化历史
- 累计进化次数、进化成功率
- 操作按钮：查看进化历史、回滚、禁用自进化

**5. 信号推送历史**
- 已推送的信号记录（悬浮窗推送 + Webhook推送）
- 推送状态标记（已推送/待推送/失败）

### 3.3 界面布局

```html
<div class="container">
  <!-- 状态栏 -->
  <div class="status-bar">
    <div class="status-item"><span class="status-dot green"></span>RTS连接正常</div>
    <div class="status-item"><span class="status-dot green"></span>CFA加工厂在线</div>
    <div class="status-item">📊 今日信号: <strong>12</strong></div>
    <div class="status-item">✅ 裁决通过: <strong>8</strong></div>
  </div>

  <!-- 信号过滤栏 -->
  <div class="filter-bar">
    <button class="filter-btn active" data-level="all">全部</button>
    <button class="filter-btn" data-level="high">🔴 高置信度</button>
    <button class="filter-btn" data-level="medium">🟡 中置信度</button>
    <button class="filter-btn" data-level="low">🟢 低置信度</button>
    <select class="filter-select">
      <option value="all">全部指标</option>
      <option value="MACD">MACD</option>
      <option value="RSI">RSI</option>
      <option value="KDJ">KDJ</option>
      <option value="BOLL">BOLL</option>
    </select>
  </div>

  <!-- 实时信号流 -->
  <div class="section">
    <div class="section-title">实时信号流 <span class="count" id="signal-count">0</span></div>
    <div id="signal-list">
      <!-- 信号卡片动态渲染 -->
    </div>
  </div>

  <!-- 实盘交易反馈 -->
  <div class="section">
    <div class="section-title">实盘交易反馈</div>
    
    <!-- 风控状态面板 -->
    <div class="risk-status-panel">
      <div class="risk-header">
        <span class="risk-title">🛡️ 交易风控系统</span>
        <span class="risk-level normal" id="risk-level">✅ 正常</span>
      </div>
      <div class="risk-metrics">
        <div class="risk-metric">
          <div class="risk-metric-label">今日盈亏</div>
          <div class="risk-metric-value positive" id="today-pnl">+0元 (0%)</div>
        </div>
        <div class="risk-metric">
          <div class="risk-metric-label">连续亏损</div>
          <div class="risk-metric-value" id="consecutive-losses">0次</div>
        </div>
        <div class="risk-metric">
          <div class="risk-metric-label">胜率</div>
          <div class="risk-metric-value" id="win-rate">0%</div>
        </div>
        <div class="risk-metric">
          <div class="risk-metric-label">近期交易</div>
          <div class="risk-metric-value" id="total-trades">0笔</div>
        </div>
      </div>
      <div class="risk-message" id="risk-message">正常交易，注意风险控制</div>
    </div>

    <!-- 交易录入表单 -->
    <div class="trade-feedback-form">
      <div class="form-title">📝 录入交易结果</div>
      <div class="form-row">
        <div class="form-group">
          <label>买入金额（元）</label>
          <input type="number" id="buy-amount" placeholder="0" min="0" />
        </div>
        <div class="form-group">
          <label>卖出金额（元）</label>
          <input type="number" id="sell-amount" placeholder="0" min="0" />
        </div>
        <div class="form-group">
          <label>关联信号ID</label>
          <select id="signal-id">
            <option value="">选择信号（可选）</option>
          </select>
        </div>
      </div>
      <div class="form-row">
        <div class="form-group full-width">
          <label>交易备注（可选）</label>
          <input type="text" id="trade-note" placeholder="如：追高买入、止损卖出等" />
        </div>
      </div>
      <div class="form-actions">
        <button class="btn btn-primary" onclick="submitTrade()">提交交易</button>
        <button class="btn btn-secondary" onclick="resetRisk()">重置风控</button>
      </div>
      <div class="trade-preview" id="trade-preview" style="display:none;">
        盈亏：<span id="trade-profit">0元</span>
      </div>
    </div>

    <!-- 近期交易记录 -->
    <div class="recent-trades">
      <div class="section-subtitle">近期交易记录</div>
      <div id="recent-trades-list">
        <div class="empty">暂无交易记录</div>
      </div>
    </div>
  </div>

  <!-- 自进化监控面板（⭐新增） -->
  <div class="section">
    <div class="section-title">自进化状态监控</div>
    <div class="evolution-panel">
      <div class="evolution-status">
        <div class="evo-item">
          <span class="evo-label">最后进化时间</span>
          <span class="evo-value" id="last-evolution">2026-06-03 18:00</span>
        </div>
        <div class="evo-item">
          <span class="evo-label">进化维度</span>
          <span class="evo-value" id="evo-dimension">indicator_weight</span>
        </div>
        <div class="evo-item">
          <span class="evo-label">调整前准确率</span>
          <span class="evo-value" id="evo-before">72.3%</span>
        </div>
        <div class="evo-item">
          <span class="evo-label">调整后准确率</span>
          <span class="evo-value positive" id="evo-after">78.1% (+5.8%) ✅</span>
        </div>
      </div>
      <div class="evo-weights">
        <div class="evo-weights-title">权重变化</div>
        <div class="evo-weights-list" id="evo-weights">
          MACD 0.40→0.32, RSI 0.30→0.36
        </div>
      </div>
      <div class="evo-stats">
        <div class="evo-stat-item">
          <span class="evo-stat-label">累计进化次数</span>
          <span class="evo-stat-value" id="evo-total">12次</span>
        </div>
        <div class="evo-stat-item">
          <span class="evo-stat-label">进化成功率</span>
          <span class="evo-stat-value" id="evo-success">83.3% (10/12)</span>
        </div>
      </div>
      <div class="evo-actions">
        <button class="btn btn-secondary" onclick="showEvolutionHistory()">查看进化历史</button>
        <button class="btn btn-warning" onclick="rollbackEvolution()">回滚</button>
        <button class="btn btn-danger" onclick="disableEvolution()">禁用自进化</button>
      </div>
    </div>
  </div>

  <!-- 推送历史 -->
  <div class="section">
    <div class="section-title">推送历史</div>
    <div id="push-history-list">
      <!-- 推送记录动态渲染 -->
    </div>
  </div>
</div>
```

### 3.4 信号卡片设计

```html
<!-- 高置信度信号卡片示例 -->
<div class="signal-card" data-level="high" data-indicator="MACD">
  <div class="signal-header">
    <div class="signal-meta">
      <span class="signal-stars">⭐⭐⭐</span>
      <span class="signal-level high">强信号</span>
      <span class="signal-time">14:32:15</span>
    </div>
    <div class="signal-confidence">
      <span class="confidence-badge high">92.5%</span>
    </div>
  </div>

  <div class="signal-body">
    <div class="signal-row">
      <div class="signal-label">方向</div>
      <div class="signal-value buy">🟢 买入</div>
    </div>
    <div class="signal-row">
      <div class="signal-label">指标</div>
      <div class="signal-value">MACD金叉</div>
    </div>
    <div class="signal-row">
      <div class="signal-label">价格</div>
      <div class="signal-value">¥123.45</div>
    </div>
    <div class="signal-row">
      <div class="signal-label">口诀</div>
      <div class="signal-memo">MACD金叉，DIF上穿DEA，红柱放大看多</div>
    </div>
  </div>

  <div class="signal-cfa">
    <div class="cfa-title">CFA加工厂裁决</div>
    <div class="cfa-scores">
      <div class="cfa-score-item">
        <div class="cfa-score-label">历史胜率</div>
        <div class="cfa-score-value">85.2%</div>
      </div>
      <div class="cfa-score-item">
        <div class="cfa-score-label">FCG信任</div>
        <div class="cfa-score-value">78.0%</div>
      </div>
      <div class="cfa-score-item">
        <div class="cfa-score-label">市场环境</div>
        <div class="cfa-score-value">65.3%</div>
      </div>
    </div>
    <div class="cfa-result">
      <span class="cfa-status approved">✅ 裁决通过</span>
      <span class="cfa-final">最终置信度: 92.5%</span>
    </div>
  </div>

  <div class="signal-push-status">
    <span class="push-badge success">✅ 已推送悬浮窗</span>
    <span class="push-badge success">✅ 已推送Webhook</span>
  </div>
</div>
```

---

## 四、实施路径（22天）

### Phase 1：直接对接与字段映射（Day 1-2）

**目标**：cfa_agent.py 直接解析 RTS 输出，无需 Adapter

| 天 | 任务 | 具体动作 | 交付物 | 验收标准 |
|----|------|---------|--------|---------|
| 1 | 字段解析 | 1. 删除 rts_adapter.py 计划<br>2. 在 cfa_agent.py 添加解析函数<br>3. 直接读取 stars, level, direction | cfa_agent_v6.py | 能解析RTS信号 |
| 2 | 联调测试 | 1. 对接 rts_signal_receiver<br>2. 验证字段映射<br>3. 测试边界值 | 联调报告 | 解析正确率100% |

**核心代码**：
```python
# cfa_agent.py
def parse_rts_signal(rts_signal: dict) -> dict:
    """直接解析RTS信号，无需Adapter"""
    return {
        "star_level": rts_signal["stars"],
        "direction": rts_signal["direction"].upper(),
        "indicator": rts_signal["indicator"],
        "strength": rts_signal["level"] / 3.0,
        "memo": rts_signal["memo"],
        "price": rts_signal["price"]
    }
```

### Phase 2：多维信号融合（Day 3-5）

**目标**：按 indicator 加权，level 作为强度修正

| 天 | 任务 | 具体动作 | 交付物 | 验收标准 |
|----|------|---------|--------|---------|
| 3 | 指标权重定义 | 1. 定义 INDICATOR_WEIGHTS<br>2. MACD 0.4, RSI 0.3, KDJ 0.2, BOLL 0.1 | signal_weights.py | 权重配置合理 |
| 4 | 融合公式 | 1. 实现 fuse_signals()<br>2. Σ(stars × weight × strength) | fusion_engine.py | 融合结果正确 |
| 5 | 测试优化 | 1. 测试多信号组合<br>2. 验证加权逻辑 | 测试报告 | 融合准确率>90% |

**核心代码**：
```python
INDICATOR_WEIGHTS = {
    "MACD": 0.4,
    "RSI": 0.3,
    "KDJ": 0.2,
    "BOLL": 0.1,
}

def fuse_signals(signals: List[dict]) -> float:
    """多维信号融合"""
    total_score = 0
    total_weight = 0
    
    for sig in signals:
        indicator = sig["indicator"]
        stars = sig["stars"]
        level = sig["level"]
        
        weight = INDICATOR_WEIGHTS.get(indicator, 0.2)
        strength = level / 3.0
        
        total_score += (stars / 3.0) * weight * strength
        total_weight += weight
    
    return total_score / total_weight if total_weight > 0 else 0
```

### Phase 3：FCG 与自然语言验证（Day 6-8）

**目标**：memo 语义匹配，增加信任度

| 天 | 任务 | 具体动作 | 交付物 | 验收标准 |
|----|------|---------|--------|---------|
| 6 | 关键词定义 | 1. 定义 FCG_KEYWORDS<br>2. 金叉/死叉/背离/超卖/超买 | fcg_keywords.py | 关键词覆盖全面 |
| 7 | 语义匹配 | 1. 实现 fcg_semantic_check()<br>2. 提取 memo 关键词 | fcg_semantic.py | 匹配准确率>85% |
| 8 | 信任度融合 | 1. FCG trust_score 融入最终公式<br>2. 测试效果 | 测试报告 | 信任度合理 |

**核心代码**：
```python
FCG_KEYWORDS = {
    "金叉": {"trust_boost": 0.1, "action": "BUY"},
    "死叉": {"trust_boost": -0.1, "action": "SELL"},
    "背离": {"trust_boost": 0.15, "action": "REVERSAL"},
    "超卖": {"trust_boost": 0.1, "action": "BUY"},
    "超买": {"trust_boost": -0.1, "action": "SELL"},
    "突破": {"trust_boost": 0.12, "action": "BUY"},
}

def fcg_semantic_check(memo: str) -> float:
    """FCG 语义验证"""
    trust_score = 0.5  # 基础信任度
    
    for keyword, effect in FCG_KEYWORDS.items():
        if keyword in memo:
            trust_score += effect["trust_boost"]
    
    return max(0.0, min(1.0, trust_score))
```

### Phase 4：历史回测与优化（Day 9-12）

**目标**：ChromaDB 回测，优化权重

| 天 | 任务 | 具体动作 | 交付物 | 验收标准 |
|----|------|---------|--------|---------|
| 9-10 | ChromaDB 回测 | 1. 基于 stars+level+indicator 检索<br>2. 计算历史胜率 | backtest_engine.py | 能检索历史信号 |
| 11 | 权重优化 | 1. 调整 INDICATOR_WEIGHTS<br>2. 找出最优组合 | optimization_report.py | 胜率提升 |
| 12 | 验证测试 | 1. 回测验证<br>2. 参数固化 | 回测报告 | 准确率>75% |

### Phase 5：GUI 与实盘交易反馈（Day 13-18）

**目标**：上线GUI界面，实现实盘交易反馈闭环

| 天 | 任务 | 具体动作 | 交付物 | 验收标准 |
|----|------|---------|--------|---------|
| 13-14 | GUI界面开发 | 1. 替换"功能开发中"占位符<br>2. 实现信号卡片展示<br>3. 实现交易反馈表单 | quant_tab.html | 界面完整清晰 |
| 15 | 交易反馈录入 | 1. 买入/卖出金额输入<br>2. 关联signal_id<br>3. 盈亏自动计算 | trade_feedback.py | 能录入交易 |
| 16 | 风控引擎 | 1. 复制RTS的trade_risk.rs逻辑<br>2. 四级风控：Normal→Caution→Warning→Locked | risk_engine.py | 风控触发正确 |
| 17 | 信号回溯验证 | 1. 根据实盘结果更新信号准确率<br>2. 分析失败原因<br>3. 记录失败案例 | signal_backtest.py | 能回溯验证 |
| 18 | 灰度测试 | 1. 日志模式运行<br>2. 人工观察裁决<br>3. 录入实盘交易验证 | 观察日志 | 裁决合理 |

### Phase 6：自进化与自修正（Day 19-22）⭐ **新增**

**目标**：实盘交易反馈 → 自动优化权重 → 系统自进化

| 天 | 任务 | 具体动作 | 交付物 | 验收标准 |
|----|------|---------|--------|---------|
| 19 | 自进化引擎 | 1. 实现daily_evolution()<br>2. 收集今日实盘交易<br>3. 回溯验证每个信号 | evolution_engine.py | 能执行自进化 |
| 20 | 权重自动调整 | 1. 根据失败案例调整INDICATOR_WEIGHTS<br>2. 优化time_decay<br>3. 优化fcg_multiplier | auto_optimize.py | 权重自动优化 |
| 21 | 安全机制验证 | 1. 渐进式调整≤20%<br>2. 回测验证>5%<br>3. 熔断机制测试 | safety_test.py | 安全机制生效 |
| 22 | 自进化监控 | 1. GUI展示进化状态<br>2. 进化历史记录<br>3. 回滚功能 | evolution_monitor.py | 监控面板完整 |

**核心机制**：
```python
# 自进化循环（每日执行）
def daily_evolution():
    """每日实盘反馈驱动的参数自进化"""
    
    # 1. 收集今日实盘交易记录
    today_trades = get_today_trades()
    
    # 2. 回溯验证每个信号
    for trade in today_trades:
        signal_id = trade.signal_id
        actual_profit = trade.profit  # 实盘真实盈亏
        
        # 2.1 更新信号准确率
        update_signal_accuracy(signal_id, actual_profit)
        
        # 2.2 分析失败原因
        if actual_profit < 0:  # 亏损交易
            signal = get_signal_by_id(signal_id)
            failure_reason = analyze_failure(signal)
            
            # 记录到ChromaDB失败案例库
            chroma_db.add_failure_case({
                "indicator": signal.indicator,
                "stars": signal.stars,
                "level": signal.level,
                "memo": signal.memo,
                "failure_reason": failure_reason,
                "actual_loss": actual_profit
            })
    
    # 3. 自动调整权重（基于失败案例统计）
    new_weights = optimize_weights()
    
    # 4. 验证新权重效果
    improvement = backtest_with_new_weights(new_weights)
    
    if improvement > 0.05:  # 准确率提升>5%
        # 固化新权重
        save_weights(new_weights)
        log_evolution(f"权重已优化，准确率提升{improvement*100:.1f}%")
    else:
        log_evolution("新权重未显著改善，保持现有参数")
```

---

## 五、最终裁决公式

### 5.1 保留现有加权求和公式

**现有公式**（_signal_validator.py L272-287）：
```python
# 加权求和
raw_confidence = (
    history_score * 0.5 +      # 历史胜率
    fcg_trust * 0.3 +          # FCG信任
    market_score * 0.2         # 市场环境
)

# 时间衰减 + FCG污染乘数
final_confidence = raw_confidence * time_decay * fcg_multiplier
```

### 5.2 V6 新增：多维融合 + 语义验证

```python
# Phase 2: 多维融合
fusion_score = fuse_signals(rts_signals)  # 0.0-1.0

# Phase 3: FCG语义验证
fcg_semantic = fcg_semantic_check(memo)  # 0.0-1.0

# 最终裁决
final_score = (
    fusion_score * 0.5 +           # 多维信号融合
    fcg_semantic * 0.3 +           # FCG语义信任
    history_win_rate * 0.2         # 历史胜率
) * time_decay * fcg_multiplier
```

### 5.3 决策路由

```python
if final_score >= 0.8:
    decision = "HIGH"      # 弹窗推送
elif final_score >= 0.5:
    decision = "MEDIUM"    # 记录观察
else:
    decision = "LOW"       # 过滤丢弃
```

---

## 六、自进化、自修正机制 ⭐ **核心新增**

### 6.1 实盘交易反馈闭环

```
用户根据CFA高纯度信号实盘交易
            ↓
    录入买入/卖出金额 → 计算盈亏
            ↓
    关联signal_id（可选）→ 回溯验证
            ↓
    更新信号准确率 → 记录失败案例
            ↓
    分析失败原因 → 自动调整权重
            ↓
    验证新权重效果 → 准确率提升>5%
            ↓
    固化新参数 → 系统自进化完成
```

### 6.2 三大自进化维度

#### 维度1：indicator_weight 自优化

**触发条件**：每日收盘后自动执行

**优化逻辑**：
- MACD近期失效率>60% → 权重降低20%
- RSI近期失效率<30% → 权重增加20%
- 归一化权重，确保总和=1.0

**示例**：
```python
# 初始权重
INDICATOR_WEIGHTS = {"MACD": 0.4, "RSI": 0.3, "KDJ": 0.2, "BOLL": 0.1}

# 某日统计：MACD失效率70%，RSI失效率25%
# 自动调整后
NEW_WEIGHTS = {"MACD": 0.32, "RSI": 0.36, "KDJ": 0.20, "BOLL": 0.12}
# MACD权重降低，RSI权重增加
```

#### 维度2：time_decay 自优化

**触发条件**：每周执行一次

**优化逻辑**：
- 统计不同time_decay参数下的信号准确率
- 找出最优的衰减系数（0.90-0.99）

**示例**：
```python
# 初始：0.95^hours
time_decay = 0.95 ** hours

# 回测发现：0.97^hours 准确率更高
# 自动调整为
time_decay = 0.97 ** hours
```

#### 维度3：fcg_multiplier 自优化

**触发条件**：每月执行一次

**优化逻辑**：
- 统计FCG信任度对信号准确率的影响
- 调整FCG在最终公式中的权重占比

**示例**：
```python
# 初始：fcg_semantic * 0.3
final_score = fusion_score * 0.5 + fcg_semantic * 0.3 + history * 0.2

# 回测发现：FCG信任度对准确率影响更大
# 自动调整为
final_score = fusion_score * 0.4 + fcg_semantic * 0.4 + history * 0.2
```

### 6.3 失败案例库（ChromaDB）

**存储结构**：
```python
{
    "signal_id": "sig_20260603_143215",
    "indicator": "MACD",
    "stars": 3,
    "level": 3,
    "memo": "MACD金叉，DIF上穿DEA，红柱放大看多",
    "direction": "buy",
    "cfa_score": 0.85,
    "actual_result": "loss",  # 实盘亏损
    "actual_loss": -1500,  # 亏损1500元
    "failure_reason": "MACD近期失效率高(70%); 市场环境恶劣，信号可靠性低",
    "timestamp": "2026-06-03 14:32:15"
}
```

**用途**：
1. 统计各指标失效率
2. 分析失败模式（指标失效？市场环境？语义误判？）
3. 驱动自动权重调整
4. 训练FCG关键词库（新增/删除关键词）

### 6.4 自进化安全机制

#### 安全规则1：渐进式调整
- 单次权重调整幅度 ≤ 20%
- 避免剧烈波动导致系统不稳定

#### 安全规则2：回测验证
- 新权重必须通过回测验证（准确率提升>5%）
- 未通过验证的权重调整不生效

#### 安全规则3：人工审核
- GUI显示权重调整日志
- 用户可手动回滚到历史权重
- 用户可禁用自进化功能

#### 安全规则4：熔断机制
- 连续3次权重调整导致准确率下降 → 暂停自进化
- 触发人工介入审查

---

## 七、验收标准

### ✅ Phase 1-2 验收

- [ ] CFA 能直接读取并理解 RTS 的 stars, level, direction
- [ ] CFA 能根据 indicator 对信号进行差异化加权
- [ ] 融合公式正确，无逻辑错误

### ✅ Phase 3 验收

- [ ] CFA 能利用 memo 进行 FCG 知识库匹配
- [ ] 关键词提取准确率 >85%
- [ ] 信任度计算合理

### ✅ Phase 4-5 验收

- [ ] 系统延迟 < 100ms
- [ ] 准确率 > 75%
- [ ] GUI 展示清晰
- [ ] 实盘交易反馈录入正常
- [ ] 风控系统触发正确
- [ ] 信号回溯验证生效

### ✅ Phase 6 验收（自进化）

- [ ] 用户能录入实盘交易（买入/卖出金额）
- [ ] 系统能回溯验证信号准确性
- [ ] 失败案例能记录到ChromaDB
- [ ] 自动权重调整逻辑正确
- [ ] 新权重通过回测验证（准确率提升>5%）
- [ ] GUI能展示自进化状态和历史
- [ ] 安全机制生效（渐进式调整、熔断）

---

## 八、风险评估

### 优势
1. ✅ **RTS 已成熟**：无需改动，直接对接
2. ✅ **字段完整**：stars/level/indicator/memo 都有
3. ✅ **公式保留**：不破坏现有加权求和逻辑
4. ✅ **自进化机制**：系统可持续优化
5. ✅ **GUI完整设计**：参照审批悬浮窗架构

### 风险
1. 🟡 **ChromaDB 数据量**：需验证 4647 条来源
2. 🟡 **外部环境数据**：需验证 API 可用性
3. 🟡 **权重参数**：需回测优化
4. 🟡 **自进化稳定性**：自动调整可能导致系统波动

### 应对
1. Phase 4 专门做回测优化
2. Phase 3 先做关键词 PoC（1天）
3. Phase 5 灰度测试验证
4. Phase 6 增加安全机制（渐进式调整、熔断）

---

**设计者**：思雅（CFA Agent）  
**设计时间**：2026-06-03  
**基于**：真正RTS项目代码验证  
**状态**：⭐ **待千问三问审计（含GUI界面+自进化机制）**  
**核心新增**：实盘交易反馈驱动的自进化、自修正机制（Phase 6）
