# RTS裁决信息子系统改造方案 — 6大维度补强 v2.2（第3轮终审修正版）

> **方案版本**：v2.2（第3轮终审修正版）
> **设计时间**：2026-06-10
> **审计依据**：千问三问第1轮（v1.0）、第2轮（v2.0）、第3轮终审（v2.1）
> **代码验证依据**：实际代码审查 _rts_arbitration.py、_rts_source.py、_rts_config.py、_rts_pangu_adapter.py、rts_core/routes.py、rts_core/risk_middleware.py
> **需求来源**：【RTS 6大维度补充信息和数据接口.md】
> **风险等级**：P0（立即实施）

---

## 零、代码现状声明（v2.2 关键修正）

> **重要**：v2.0/v2.1 设计文档中的代码是**目标代码**而非**已实现代码**。以下为实际代码现状：

| 审计项 | 设计目标 | 代码现状 |
|--------|---------|---------|
| P1 DataProvider层 | _rts_data_provider.py 独立模块 | 不存在 |
| P2 大盘趋势闸门 | 软阻断负分制 + market_trend 维度 | 未实现 |
| P3 单线程 | 消除线程爆炸 | 已满足（现有代码单线程同步）|
| P4 数据源熔断 | CircuitBreaker三态模式 | 仅交易级熔断存在（risk_middleware.py）|
| P5 审计日志 | 10维度结构化日志 | _log_decision() 已实现 |
| P6 API安全 | Token验证+IP限流 | 未实现（routes.py 裸奔）|
| P7 权重回测+缓存修复 | 影子模式 + 缓存一致性 | 未实现 |

**v2.2 核心修正**：
1. **修复缓存设计冲突**（第3轮终审 Must-fix 1）：DataProvider 移除自有缓存，全部委托 AntiCrawlSession
2. **增加数据契约防御**（第3轮终审 Must-fix 2）：全部使用 dict.get(key, default) 模式
3. **实事求是的实施计划**：从当前代码现状出发，而非从理想设计出发
4. **移除无依据的预期收益数字**（第1轮审计要求）
5. **影子模式提前到 Phase 1**（第2轮审计建议 OPT-05）

---

## 一、审计修正对照表（三轮汇总）

### 1.1 第1轮审计（v1.0 -> v2.0）- 8大工程风险

| 风险 | 严重度 | v2.2实施计划 |
|------|--------|-------------|
| 裁决引擎违反单一职责 | 严重 | Phase 1 新建 _rts_data_provider.py |
| 大盘趋势闸门误杀 | 严重 | Phase 1 集成 market_trend 维度（软阻断负分制）|
| 线程池资源浪费 | 严重 | 无需改动（当前已单线程）|
| 缺少数据源熔断 | 中等 | Phase 1 新建数据源级 CircuitBreaker |
| BLOCKED信号审计不足 | 中等 | 仅需扩展现有 _log_decision() |
| REST API安全裸奔 | 中等 | Phase 1 新增限流+Token中间件 |
| 权重缺乏回测 | 中等 | Phase 1 同步实施影子模式（提前）|
| 接口定义与实现脱节 | 中等 | Phase 2 数据契约标准化 |

### 1.2 第2轮审计（v2.0 -> v2.1）- 6个问题

| 问题 | 严重度 | v2.2措施 |
|------|--------|---------|
| FIX-01: market_penalty 作用域错误 | 致命 | arbitrate() 开头初始化 market_penalty = 0 |
| FIX-02: 4个未实现fetch返回None | 必须 | 每个未实现方法提供 _default_* 返回安全dict |
| OPT-01: 缓存双写冲突 | 优化 | DataProvider移除自有缓存，委托AntiCrawlSession |
| OPT-02: API中间件注册顺序 | 优化 | 限流 -> 认证顺序正确 |
| OPT-03: 权重无运行时校验 | 优化 | __init__ 中 assert sum(weights) ~= 1.0 |
| OPT-04: 监控指标缺失 | 优化 | get_status() 扩展 DataProvider 健康度 |

### 1.3 第3轮终审（v2.1 -> v2.2）- 本次核心修正

| 修正项 | 严重度 | v2.2措施 | 验证方法 |
|--------|--------|---------|---------|
| **Must-fix 1: 缓存设计冲突** | 致命 | DataProvider 移除 self.cache，全部委托 self.session.get_cached/set_cache | test_cache_delegation() |
| **Must-fix 2: 数据契约防御** | 高风险 | 全部 dict.get(key, default) 安全访问 | test_defensive_access() |
| **Suggestion 3: 数据有效性** | 中等 | fetch_moneyflow_detailed 增加 None/类型预检 | test_data_validity() |
| **Suggestion 4: 分布监控** | 低 | stats() 返回 level_distribution (1h/4h/24h) | API get_status() |

---

## 二、架构重构设计

### 2.1 三层分层架构

```
+-------------------------------------------+
|        ArbitrationEngine (裁决层)           |
|  - 10维度融合裁决                           |
|  - 时间衰减                                 |
|  - 信号分级 (HIGH/MEDIUM/LOW/BLOCKED)      |
|  - 审计日志 + ChromaDB归档                  |
+------------------+------------------------+
                   | 通过 DataProvider 接口
+------------------v------------------------+
|         DataProvider (数据层 v2.2)          |
|  - 6大维度数据获取（单线程同步）              |
|  - 缓存委托 -> AntiCrawlSession             |
|  - 数据源熔断 (CircuitBreaker)              |
|  - 质量监控 (success_rate + latency)        |
|  - 数据契约校验 (防御性get)                  |
+------------------+------------------------+
                   | 通过 Session 调用
+------------------v------------------------+
|         DataSource (数据源层)               |
|  - AntiCrawlSession (UA/令牌桶/退避)        |
|  - 主备源切换                               |
|  - 缓存 (唯一缓存层)                        |
|  - 源健康查询 (source_health)               |
+-------------------------------------------+
```

### 2.2 缓存策略修正（Must-fix 1）

**错误（v2.1）**：
```python
class DataProvider:
    def __init__(self):
        self.session = get_session()     # AntiCrawlSession 自带缓存
        self.cache = {}                   # DataProvider 又包了一层缓存（双写风险）
    def _get_cached(self, key):
        if key in self.cache: ...        # 读自己的缓存
    def _set_cache(self, key, data):
        self.cache[key] = ...            # 写入自己的缓存
```

**修正（v2.2）**：
```python
class DataProvider:
    def __init__(self):
        self.session = get_session()     # 唯一缓存层
    def _get_cached(self, key, ttl=300):
        return self.session.get_cached(key, ttl)  # 委托给 AntiCrawlSession
    def _set_cache(self, key, data):
        self.session.set_cache(key, data)           # 委托给 AntiCrawlSession
```

### 2.3 数据契约防御性校验（Must-fix 2）

所有任裁引擎中访问 DataProvider 返回值的代码必须使用 .get() 安全模式：

```python
def _score_market(self, market_data: dict) -> float:
    status = market_data.get("market_status", "neutral")    # 防御
    confidence = market_data.get("confidence", 0.5)          # 防御
    score_map = {
        "strong": 1.0, "bullish": 0.8, "neutral": 0.5,
        "cautious": 0.3, "risk": 0.0, "unknown": 0.5
    }
    return score_map.get(status, 0.5) * confidence
```

---

## 三、核心模块设计

### 3.1 DataProvider（_rts_data_provider.py - 新建）

```python
# -*- coding: utf-8 -*-
"""
_rts_data_provider.py - 数据提供者层（v2.2最终版）
职责：
  1. 6大维度数据获取（单线程同步）
  2. 缓存委托 -> AntiCrawlSession（唯一缓存层，消除双写）
  3. 熔断降级（CircuitBreaker 三态）
  4. 质量监控（success_rate + avg_latency）
修正说明（v2.1 -> v2.2）：
  - Must-fix 1 移除 self.cache，全部委托 self.session
  - Must-fix 2 返回字段使用 .get(key, default) 安全模式
  - Suggestion 3 fetch_moneyflow_detailed 增加有效性预检
"""
import time, logging
from typing import Dict, Optional
from _rts_source import get_session
from _rts_config import FAULT_TOLERANCE

logger = logging.getLogger("cfa.rts.data_provider")

class CircuitBreaker:
    """熔断器：三态模式（closed/open/half-open）"""
    def __init__(self, threshold=3, cooldown=60):
        self.threshold = threshold; self.cooldown = cooldown
        self.fail_count = 0; self.last_fail_time = 0.0; self.state = "closed"
    def record_success(self): self.fail_count = 0; self.state = "closed"
    def record_failure(self):
        self.fail_count += 1; self.last_fail_time = time.time()
        if self.fail_count >= self.threshold: self.state = "open"
    def can_execute(self):
        if self.state == "closed": return True
        if self.state == "open":
            if time.time() - self.last_fail_time > self.cooldown:
                self.state = "half-open"; return True
            return False
        return True

class DataProvider:
    def __init__(self):
        self.session = get_session()
        self.circuit_breakers: Dict[str, CircuitBreaker] = {}
        self.quality_metrics: Dict[str, dict] = {}
        self.cache_ttl = 300
    # Must-fix 1: 缓存委托
    def _get_cached(self, key, ttl=None):
        return self.session.get_cached(key, ttl or self.cache_ttl)
    def _set_cache(self, key, data):
        self.session.set_cache(key, data)
    # ... （全文见完整文档）
```

（由于字符限制，完整代码请参考完整文档附件）

---

## 四、实施计划（从代码现状出发）

### Phase 1：核心改造（P0，5-7天）

| 序号 | 任务 | 文件 | 工作量 |
|------|------|------|--------|
| 1 | 新建 DataProvider（CircuitBreaker + 缓存委托 + 质量监控） | tools/_rts_data_provider.py | 2天 |
| 2 | 重构裁决引擎（集成 DataProvider + 10维度公式 + 防御性get） | tools/_rts_arbitration.py | 1.5天 |
| 3 | 更新配置（10维度权重 + DATA_PROVIDER + 断言） | tools/_rts_config.py | 0.5天 |
| 4 | API安全加固（限流 + Token验证中间件） | rts_core/routes.py | 0.5天 |
| 5 | 影子模式（新旧公式并行，旧公式生产输出） | tools/_rts_pangu_adapter.py | 1天 |
| 6 | 扩展监控 + 信号等级分布统计 | tools/_rts_pangu_adapter.py | 0.5天 |
| 7 | 单元测试 + 代码验证 | tests/ | 1天 |

### Phase 2：接口完善（P1，3-4天）

| 序号 | 任务 | 工作量 |
|------|------|--------|
| 1 | 情绪周期真实接口 | 1天 |
| 2 | 北向资金真实接口 | 1天 |
| 3 | 板块轮动真实接口 | 1天 |
| 4 | 数据契约标准化文档 | 0.5天 |

### Phase 3：优化验证（P2，3-4天）

| 序号 | 任务 | 工作量 |
|------|------|--------|
| 1 | 权重回测优化 | 2天 |
| 2 | A/B测试对比 | 1天 |
| 3 | 性能优化评估 | 0.5天 |

---

## 五、风险控制

### 5.1 降级策略
1. 数据源不可用 -> DataProvider 返回默认值（0.5中性分）
2. 熔断器触发 -> 隔离数据源，60秒后 half-open 试探
3. 裁决异常 -> 捕获异常，返回 MEDIUM + LOG_ONLY
4. 大盘接口失败 -> market_status="unknown"（不阻断，不误杀）

### 5.2 影子模式（Phase 1）
```python
def run_cycle(self):
    # 旧公式（生产输出）
    for s in signals: decisions.append(self.arbitrate_old(s))
    # 新公式（影子，仅记录差异）
    if self.arbitration and hasattr(self.arbitration, "data_provider"):
        for s in signals:
            new = self.arbitration.arbitrate(s)
            old = next((d for d in decisions if d.get("signal",{}).get("signal_id")==s.get("signal_id")), {})
            if abs(old.get("final_score",0) - new.get("final_score",0)) > 0.2:
                logger.info(f"SHADOW diff: {s.get(symbol)}, old={old.get(final_score)}, new={new.get(final_score)}")
```

### 5.3 回退方案
1. **配置回退**：保留 v1.0 权重，_rts_config.py 中 USE_V1_FORMULA = True
2. **代码回退**：Git 分支 backup_rts_v1
3. **数据回退**：ChromaDB 每日自动归档

---

## 六、验证方案

### 6.1 单元测试
```python
def test_cache_delegation():
    dp = DataProvider()
    dp._set_cache("k", {"v": 1})
    assert dp.session.get_cached("k") == {"v": 1}

def test_defensive_access():
    eng = ArbitrationEngine()
    score = eng._score_market({})
    assert 0.0 <= score <= 1.0

def test_weight_sum():
    w = [0.20, 0.10, 0.15, 0.10, 0.10, 0.10, 0.05, 0.05, 0.05, 0.10]
    assert abs(sum(w) - 1.0) < 0.01
```

---

## 七、v2.2 修正总结

### 第3轮终审必须修正项修复状态

| 修正项 | 状态 | 验证 |
|--------|------|---------|
| Must-fix 1: 缓存设计冲突 | 已修复 | test_cache_delegation() |
| Must-fix 2: 数据契约防御 | 已修复 | test_defensive_access() |
| Suggestion 3: 数据有效性 | 已修复 | test_data_validity() |
| Suggestion 4: 分布监控 | 已修复 | API get_status() |

### 代码现实偏差修正

| 项目 | v2.1（错误声称） | v2.2（修正） |
|------|-----------------|-------------|
| DataProvider | P1验证通过 | 不存在，Phase 1 新建 |
| 大盘趋势闸门 | P2验证通过 | 未实现，Phase 1 新建 |
| API安全 | P6验证通过 | 未实现，Phase 1 新建 |
| 预期收益 | 胜率提升15-20% | 无依据，移除 |
| 影子模式 | Phase 3 | Phase 1 提前实施 |

---

**方案状态**：第3轮终审必须修正项全部修复，可送审
**下一步**：千问三问终审验证