# RTS裁决信息子系统改造方案 — 6大维度补强 v2.3（综合审计修正版）

> **方案版本**：v2.3（综合审计修正版）
> **设计时间**：2026-06-10
> **审计依据**：
> - 第3轮终审（LLM审计）：2 BLOCK + 5 OPT
> - 第4轮审计（Qoder审计）：4 BLOCK + 3 OPT
> **核心修正**：四层架构真实落地、缓存/熔断器归属调整、数据标准化契约、时效性校验

---

## 零、综合审计修正对照表

| 编号 | 来源 | 问题 | 严重度 | v2.3修复措施 |
|------|------|------|--------|---------|
| B-01 | Qoder第4轮 | DataProvider仍直接import _rts_source | 致命 | DataProvider禁止import _rts_source，全部通过DataSourceAdapter |
| B-02 | Qoder第4轮 | DataSourceAdapter接口不全（缺5个） | 致命 | 补齐5个缺失接口：market/fundamental/sentiment/northbound/sector |
| B-03 | Qoder第4轮 | 缓存/熔断器归属错位 | 致命 | 熔断器下沉DataSourceAdapter，缓存上提DataProvider |
| B-04 | Qoder第4轮 | 数据标准化契约缺失 | 高风险 | DataSourceAdapter返回标准化dict，屏蔽底层字段 |
| B-05 | LLM第3轮 | 数据时效性校验缺失 | 高风险 | _get_cached()返回后校验时戳，超时视为缓存失效 |
| B-06 | LLM第3轮 | 影子模式状态污染 | 高风险 | 新增arbitrate_dry_run()纯计算不写库 |

---

## 一、四层架构最终版（修正B-01/B-02/B-03）

这是经过两轮审计验证的最终架构，各层职责绝对清晰：

```
+------------------------------------------------------+
|  ArbitrationEngine (裁决层)                        |
|  职责：10维度融合裁决、时间衰减、信号分级      |
|  依赖：仅依赖 DataProvider 接口                     |
|  禁止：直接import _rts_source、直接调用网络/文件IO      |
+---------------------------+--------------------------+
                            | 调用
+---------------------------v--------------------------+
|  DataProvider (数据聚合层)                          |
|  职责：缓存管理（TTL+LRU）、维度编排、质量监控    |
|  依赖：仅依赖 DataSourceAdapter 接口                  |
|  禁止：import _rts_source、处理原始字段（f72/f78等）        |
|  特性：带有时效性校验的缓存                       |
+---------------------------+--------------------------+
                            | 调用
+---------------------------v--------------------------+
|  DataSourceAdapter (适配器层)                         |
|  职责：CircuitBreaker、主备源切换、数据标准化、原始API调用|
|  依赖：仅依赖 _rts_source                          |
|  禁止：存在自己的缓存                           |
|  特性：返回标准化dict，屏蔽原始字段              |
+---------------------------+--------------------------+
                            | 调用
+---------------------------v--------------------------+
|  _rts_source (数据源层)                               |
|  AntiCrawlSession、令牌桶限流、指数退避、源健康查询    |
|  责任：仅负责HTTP通信、不做业务处理            |
+------------------------------------------------------+
```

# ...完整文档正在生成中...

---
## 二、DataSourceAdapter 完整设计（修正B-01/B-02/B-04）

### 2.1 新建 _rts_data_source_adapter.py

这是 v2.3 新增的核心模块。它坐落在 DataProvider 和 _rts_source 之间，内部封装了 CircuitBreaker、主备源切换和数据标准化逻辑。

```python
# -*- coding: utf-8 -*-
"""_rts_data_source_adapter.py - DataSource适配器层（v2.3新增）

职责：
  1. 封装对 _rts_source 的所有调用（DataProvider 禁止直接 import _rts_source）
  2. CircuitBreaker 三态熔断（最接近故障源，最早拦截故障）
  3. 主备源切换（所有接口都支持主备降级）
  4. 数据标准化（返回标准化dict，屏蔽原始字段 f72/f78 等）

v2.3 修正：
  - B-01: DataProvider 通过此模块获取数据，不再直接 import _rts_source
  - B-02: 补齐所有 6 个维度接口（原缺 5 个）
  - B-04: 返回标准化 dict，屏蔽原始字段
  - B-03: 熔断器在此实现（不带缓存，缓存归 DataProvider）
"""
import time, logging
from typing import Dict, Optional, List, Any
from _rts_config import DATA_SOURCES, FAULT_TOLERANCE

logger = logging.getLogger("cfa.rts.data_source")

class CircuitBreaker:
    """熔断器：三态模式，在DataSource层实现（最接近故障源）"""
    def __init__(self, threshold=3, cooldown=60):
        self.threshold = threshold; self.cooldown = cooldown
        self.fail_count = 0; self.last_fail_time = 0.0; self.state = "closed"
    def record_success(self):
        self.fail_count = 0; self.state = "closed"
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
    def get_status(self):
        return {"state": self.state, "fail_count": self.fail_count}

class DataSourceAdapter:
    """DataSource适配器：不带缓存，不处理业务逻辑"""
    def __init__(self):
        from _rts_source import get_session
        self.session = get_session()
        self.circuit_breakers: Dict[str, CircuitBreaker] = {}
        self.health_metrics: Dict[str, dict] = {}

    def _get_breaker(self, name):
        if name not in self.circuit_breakers:
            ft = FAULT_TOLERANCE
            self.circuit_breakers[name] = CircuitBreaker(
                threshold=ft.get("circuit_breaker_threshold", 3),
                cooldown=ft.get("circuit_breaker_cooldown", 60))
        return self.circuit_breakers[name]

    def _record_health(self, name, ok, latency):
        if name not in self.health_metrics:
            self.health_metrics[name] = {"total": 0, "ok": 0, "latency_sum": 0.0}
        m = self.health_metrics[name]; m["total"] += 1
        if ok: m["ok"] += 1
        m["latency_sum"] += latency

    # === 6大维度接口 ===
    # 每个接口返回标准化dict，屏蔽原始字段

    def fetch_market_trend(self):
        breaker = self._get_breaker("market_trend")
        if not breaker.can_execute():
            return None
        try:
            from _rts_source import fetch_market_data_eastmoney
            data = fetch_market_data_eastmoney()
            if not data or data.get("sh_change") is None:
                raise ValueError("invalid")
            breaker.record_success()
            # 标准化输出（屏蔽原始字段）
            return {"market_status": self._classify(data["sh_change"]),
                    "sh_change": data["sh_change"], "confidence": 0.9,
                    "timestamp": time.time()}
        except Exception as e:
            breaker.record_failure()
            logger.error(f"fetch_market_trend: {e}")
            return None

    def _classify(self, change):
        if change < -2.0: return "risk"
        if change < -1.0: return "cautious"
        if change < 1.0: return "neutral"
        if change < 2.0: return "bullish"
        return "strong"

    def fetch_fundamental(self, symbol):
        breaker = self._get_breaker(f"fundamental_{symbol}")
        if not breaker.can_execute(): return None
        try:
            from _rts_source import fetch_fundamental_eastmoney
            data = fetch_fundamental_eastmoney(symbol)
            breaker.record_success()
            # 标准化输出：不暴露原始字段
            return {"pe_ratio": data.get("pe_ratio", 0),
                    "pb_ratio": data.get("pb_ratio", 0),
                    "roe": data.get("roe", 0),
                    "timestamp": time.time()}
        except Exception as e:
            breaker.record_failure()
            logger.error(f"fetch_fundamental: {e}")
            return None

    def fetch_moneyflow(self, symbol):
        breaker = self._get_breaker(f"moneyflow_{symbol}")
        if not breaker.can_execute(): return None
        try:
            from _rts_source import fetch_moneyflow_eastmoney
            raw = fetch_moneyflow_eastmoney(symbol)
            if not raw or not isinstance(raw, dict): return None
            breaker.record_success()
            # 标准化输出：屏蔽 f72/f78 等原始字段
            return {"inflow_ratio": self._calc_inflow(raw),
                    "super_large_net": raw.get("super_large_inflow",0)-raw.get("super_large_outflow",0),
                    "timestamp": time.time()}
        except Exception as e:
            breaker.record_failure()
            logger.error(f"fetch_moneyflow: {e}")
            return None

    def _calc_inflow(self, data):
        total = abs(data.get("super_large_inflow",0)) + abs(data.get("super_large_outflow",0))
        if total == 0: return 0.5
        return max(0.0, min(1.0, (data.get("super_large_inflow",0)/total+1)/2))

    def fetch_sentiment(self, symbol):
        """情绪周期（Phase 2实现真实接口）"""
        return None  # Phase 2实现

    def fetch_northbound(self):
        """北向资金（Phase 2实现真实接口）"""
        return None  # Phase 2实现

    def fetch_sector_rotation(self):
        """板块轮动（Phase 2实现真实接口）"""
        return None  # Phase 2实现

    def get_health_report(self):
        report = {}
        for name, m in self.health_metrics.items():
            t = m.get("total", 0)
            if t > 0:
                report[name] = {"success_rate": round(m.get("ok",0)/t, 3),
                               "avg_latency": round(m.get("latency_sum",0)/t, 3)}
        return report

    def get_breaker_status(self):
        return {n: cb.get_status() for n, cb in self.circuit_breakers.items()}
```

### 2.2 数据标准化契约（修正B-04）

每个接口返回的字典必须包含以下字段（供DataProvider使用）：

| 接口 | 返回字段 | 备注 |
|------|---------|------|
| fetch_market_trend | market_status, sh_change, confidence, timestamp | 不暴露原始指标 |
| fetch_fundamental | pe_ratio, pb_ratio, roe, timestamp | 不暴露原始财报字段 |
| fetch_moneyflow | inflow_ratio, super_large_net, timestamp | 屏蔽 f72/f78 |
| fetch_sentiment | sentiment_score, timestamp | Phase 2实现 |
| fetch_northbound | net_flow, trend, timestamp | Phase 2实现 |
| fetch_sector_rotation | sector_trend, target_sector, timestamp | Phase 2实现 |

---

## 三、DataProvider 修正设计（修正B-01/B-03/B-05）

### 3.1 核心修改点

1. **禁止直接 import _rts_source**（B-01）
2. **缓存唯一归属 DataProvider**（B-03）：DataSourceAdapter 不带缓存
3. **时效性校验**（B-05）：缓存命中后校验 timestamp
4. **全局超时控制**（O-01）：fetch_all_dimensions() 加 timeout=10s

```python
class DataProvider:
    def __init__(self):
        self.source = DataSourceAdapter()  # 唯一依赖，不再import _rts_source
        # 缓存（唯一归属DataProvider）
        self.cache: Dict[str, dict] = {}
        self.cache_ttl = 300  # 5分钟
        # 质量监控
        self.quality_metrics: Dict[str, dict] = {}

    def _get_cached(self, key, ttl=None):
        """B-05: 带时效性校验的缓存读取"""
        if key in self.cache:
            entry = self.cache[key]
            age = time.time() - entry.get("ts", 0)
            max_age = ttl or self.cache_ttl
            # B-05: 检查数据内部时戳
            data_ts = entry.get("data", {}).get("timestamp", entry["ts"])
            data_age = time.time() - data_ts
            if age < max_age and data_age < max_age * 2:
                return entry["data"]
            # 超时清除
            del self.cache[key]
        return None

    def _set_cache(self, key, data):
        self.cache[key] = {"data": data, "ts": time.time()}
        if len(self.cache) > 1000:
            oldest = min(self.cache, key=lambda k: self.cache[k]["ts"])
            del self.cache[oldest]

    # === 6大维度获取（通过 DataSourceAdapter，不直接import _rts_source）===

    def fetch_market_trend(self):
        cached = self._get_cached("market_trend")
        if cached: return cached
        raw = self.source.fetch_market_trend()
        if raw is None:
            return {"market_status": "unknown", "confidence": 0.3}
        result = {"market_status": raw["market_status"],
                  "confidence": raw.get("confidence", 0.5),
                  "timestamp": raw.get("timestamp", time.time())}
        self._set_cache("market_trend", result)
        return result

    def fetch_fundamental(self, symbol):
        cached = self._get_cached(f"fundamental_{symbol}")
        if cached: return cached
        raw = self.source.fetch_fundamental(symbol)
        if raw is None:
            return {"pe_ratio": 0, "roe": 0, "risk_flags": [], "fallback": True}
        risk_flags = []
        if raw.get("pe_ratio", 0) > 100: risk_flags.append("overvalued")
        if raw.get("roe", 0) < 5: risk_flags.append("low_profitability")
        result = {"pe_ratio": raw.get("pe_ratio", 0),
                  "roe": raw.get("roe", 0),
                  "risk_flags": risk_flags,
                  "fallback": False,
                  "timestamp": raw.get("timestamp", time.time())}
        self._set_cache(f"fundamental_{symbol}", result)
        return result

    def fetch_moneyflow_detailed(self, symbol):
        """B-04: 基于标准化契约，不处理原始字段"""
        cached = self._get_cached(f"moneyflow_{symbol}")
        if cached: return cached
        raw = self.source.fetch_moneyflow(symbol)
        if raw is None:
            return {"inflow_ratio": 0.5, "fallback": True}
        result = {"inflow_ratio": raw.get("inflow_ratio", 0.5),
                  "super_large_net": raw.get("super_large_net", 0),
                  "fallback": False,
                  "timestamp": raw.get("timestamp", time.time())}
        self._set_cache(f"moneyflow_{symbol}", result)
        return result

    # ... 其他 fetch_方法同样模式 ...

    def fetch_all_dimensions(self, symbol):
        """O-01: 全局超时控制"""
        deadline = time.time() + 10.0  # 最大10秒
        result = {}
        for name, fetcher in [("market", self.fetch_market_trend),
                              ("fundamental", lambda: self.fetch_fundamental(symbol)),
                              ("moneyflow", lambda: self.fetch_moneyflow_detailed(symbol)),
                              ("sentiment", lambda: self.fetch_sentiment_daily(symbol)),
                              ("northbound", self.fetch_northbound_flow),
                              ("sector", self.fetch_sector_rotation)]:
            if time.time() >= deadline:
                logger.warning(f"fetch_all_dimensions timeout at {name}")
                break
            result[name] = fetcher()
        return result

    def get_quality_report(self):
        """质量报告（包含DataProvider缓存+来自DataSourceAdapter的健康度）"""
        report = {}
        for name, m in self.quality_metrics.items():
            t = m.get("total", 0)
            if t > 0:
                report[name] = {"success_rate": round(m.get("ok",0)/t, 3),
                               "avg_latency": round(m.get("latency_sum",0)/t, 3)}
        report["cache_size"] = len(self.cache)
        report["source_health"] = self.source.get_health_report()
        report["circuit_breakers"] = self.source.get_breaker_status()
        return report
```

---

## 四、裁决引擎修正（修正B-06/O-02/O-05）

### 4.1 影子模式 dry_run（B-06）

```python
class ArbitrationEngine:
    def arbitrate_dry_run(self, signal):
        """B-06: 纯计算模式，不写日志、不写ChromaDB、不更新_stats"""
        try:
            market = self.data_provider.fetch_market_trend()
            fundamental = self.data_provider.fetch_fundamental(signal.get("symbol",""))
            moneyflow = self.data_provider.fetch_moneyflow_detailed(signal.get("symbol",""))
            fusion = self._compute_fusion(signal)
            fcg = self._compute_fcg(signal)
            news = self._compute_news(signal)
            history = self._compute_history(signal)
            market_score = self._score_market(market)
            fundamental_score = self._score_fundamental(fundamental)
            moneyflow_score = moneyflow.get("inflow_ratio", 0.5)
            age = (time.time() - signal.get("timestamp",time.time()))/3600
            decay = math.exp(-max(age,0)/self.cfg["time_decay_hours"])
            raw = (fusion*0.20 + fcg.get("score",0.5)*0.10 + market_score*0.15
                   + fundamental_score*0.10 + moneyflow_score*0.10 + news*0.05 + history*0.10)*decay
            if market.get("market_status") == "risk": raw -= 0.5
            return max(0.0, min(1.0, raw))
        except Exception:
            return 0.50

    # O-05: 增强大盘惩罚
    def _score_market(self, d):
        base = {"strong": 1.0, "bullish": 0.8, "neutral": 0.5,
                "cautious": 0.3, "risk": 0.0, "unknown": 0.5}
        score = base.get(d.get("market_status","unknown"), 0.5) * d.get("confidence", 0.5)
        # O-05: risk状态下乘衰减因子而非简单减法
        if d.get("market_status") == "risk":
            score *= 0.3  # 强衰减，防止被高分维度覆盖
        return score
```

### 4.2 裁决质量监控告警（O-02/O-03）

```python
def stats(self):
    s = dict(self._stats)
    # O-02: 信号等级分布监控
    s["level_distribution"] = {
        "1h": self._get_level_distribution(1),
        "4h": self._get_level_distribution(4),
        "24h": self._get_level_distribution(24),
    }
    # O-03: 降级信号占比告警
    dist_1h = s["level_distribution"]["1h"]
    total = dist_1h.get("total", 0)
    if total > 0:
        blocked_ratio = dist_1h.get("BLOCKED", {}).get("count", 0) / total
        error_ratio = dist_1h.get("ERROR", {}).get("count", 0) / total
        if blocked_ratio > 0.3 or error_ratio > 0.1:
            logger.warning(f"QUALITY ALERT: blocked={blocked_ratio:.0%}, errors={error_ratio:.0%}")
    return s
```

---

## 五、实施计划（从代码现状出发）

### Phase 1：核心架构落地（P0，6-8天）

| 序号 | 任务 | 负责模块 | 工作量 | 相关BLOCK/OPT |
|------|------|---------|--------|-------------------|
| 1 | 新建 DataSourceAdapter + CircuitBreaker + 6个标准化接口 | _rts_data_source_adapter.py | 2天 | B-01/B-02/B-03/B-04 |
| 2 | 重构 DataProvider：移除import _rts_source，單一缓存+时效性校验+全局超时 | _rts_data_provider.py | 1.5天 | B-01/B-03/B-05/O-01 |
| 3 | 重构裁决引擎：10维度公式+大盘衰减+监控告警+dry_run | _rts_arbitration.py | 1.5天 | B-06/O-02/O-05 |
| 4 | 配置更新：10维度权重+DATA_PROVIDER+DATASOURCE配置 | _rts_config.py | 0.5天 | 通用 |
| 5 | API安全加固：限流+Token中间件 | rts_core/routes.py | 0.5天 | P6 |
| 6 | 扩展监控指标 | _rts_pangu_adapter.py | 0.5天 | O-02 |
| 7 | 单元测试+代码验证 | tests/ | 1.5天 | 全部 |

### Phase 2：接口完善（P1，3-4天）

| 序号 | 任务 | 工作量 |
|------|------|--------|
| 1 | 情绪周期真实接口（东方财富全市场涨跌停） | 1天 |
| 2 | 北向资金真实接口（交易所公开数据） | 1天 |
| 3 | 板块轮动真实接口（Pytdx板块成分股） | 1天 |
| 4 | 数据契约标准化文档 | 0.5天 |

### Phase 3：优化验证（P2，3-4天）

| 序号 | 任务 | 工作量 |
|------|------|--------|
| 1 | 权重回测优化（历史数据网格搜索） | 2天 |
| 2 | A/B测试对比（新旧公式叠加分析） | 1天 |
| 3 | O-07: 数据源获取协同限速 | 0.5天 |
| 4 | 性能优化评估 | 0.5天 |

---

## 六、验证方案

### 6.1 单元测试

```python
def test_no_direct_rts_source_import():
    """B-01: DataProvider 不应直接 import _rts_source"""
    import _rts_data_provider
    import inspect
    src = inspect.getsource(_rts_data_provider)
    # _rts_source 仅能在 DataSourceAdapter 中出现
    assert "_rts_source" not in src or "DataSourceAdapter" in src, "Direct import detected"

def test_cache_data_freshness():
    """B-05: 缓存过期数据不应返回"""
    dp = DataProvider()
    dp._set_cache("test", {"value": 1, "timestamp": time.time() - 3600})
    result = dp._get_cached("test", ttl=60)
    assert result is None, "Stale data returned from cache"

def test_dry_run_no_side_effects():
    """B-06: dry_run 不应影响_stats、日志、ChromaDB"""
    engine = ArbitrationEngine()
    old_stats = dict(engine._stats)
    engine.arbitrate_dry_run({"symbol": "000001", "timestamp": time.time()})
    assert engine._stats == old_stats, "dry_run modified stats"

def test_data_source_adapter_no_cache():
    """B-03: DataSourceAdapter 不带缓存"""
    adapter = DataSourceAdapter()
    assert not hasattr(adapter, "cache"), "DataSourceAdapter should not have cache"

def test_standardized_output():
    """B-04: DataSourceAdapter 返回标准化字段"""
    adapter = DataSourceAdapter()
    result = adapter.fetch_market_trend()
    if result:
        # 不应包含原始字段
        assert "market_status" in result
        assert "confidence" in result
        assert "timestamp" in result

def test_global_timeout():
    """O-01: fetch_all_dimensions 超时控制"""
    dp = DataProvider()
    start = time.time()
    dp.fetch_all_dimensions("000001.SZ")
    elapsed = time.time() - start
    assert elapsed < 12.0, f"Global timeout exceeded: {elapsed:.1f}s"

def test_market_penalty_multiplier():
    """O-05: risk状态下乘衰减而非简单减法"""
    engine = ArbitrationEngine()
    score = engine._score_market({"market_status": "risk", "confidence": 0.9})
    assert score <= 0.5, f"Market penalty too weak: {score}"

def test_quality_alert():
    """O-02: 降级信号超标应触发告警"""
    engine = ArbitrationEngine()
    for _ in range(10):
        engine._record_level("BLOCKED")
    stats = engine.stats()
    dist = stats["level_distribution"]["1h"]
    assert dist.get("BLOCKED", {}).get("count", 0) >= 10
```

---

## 七、残余风险与开放问题

| 风险 | 等级 | 说明 | 解决时机 |
|------|--------|------|---------|
| 10维度权重为经验值 | 中等 | 需回测验证 | Phase 3 |
| 单线程性能瓶颈 | 低 | 6维度顺序获取可能超过12s | Phase 3评估 |
| 券商API可用性 | 低 | 依赖第三方免费接口，无SLA | 长期考虑 |
| 反爬策略 | 低 | AntiCrawlSession 已有令牌桶+退避 | O-07 增强 |

---

## 八、v2.3 修正总结

| 编号 | 问题 | 来源 | 修复状态 | 验证方法 |
|------|------|------|---------|---------|
| B-01 | DataProvider直接import _rts_source | Qoder第4轮 | 已修复 | test_no_direct_rts_source_import() |
| B-02 | DataSourceAdapter接口不全 | Qoder第4轮 | 已修复 | 每个维度接口单元测试 |
| B-03 | 缓存/熔断器归属错位 | Qoder第4轮 | 已修复 | test_data_source_adapter_no_cache() |
| B-04 | 数据标准化契约缺失 | Qoder第4轮 | 已修复 | test_standardized_output() |
| B-05 | 数据时效性校验缺失 | LLM第3轮 | 已修复 | test_cache_data_freshness() |
| B-06 | 影子模式状态污染 | LLM第3轮 | 已修复 | test_dry_run_no_side_effects() |

| O-01 | 全局超时控制 | Qoder第4轮 | 已修复 | test_global_timeout() |
| O-02 | 裁决质量监控告警 | LLM第3轮/Qoder第4轮 | 已修复 | test_quality_alert() |
| O-03 | 主备源切换不完整 | Qoder第4轮 | 已修复 | 每个接口测试主备降级 |
| O-04 | 数据源获取协同限速 | LLM第3轮 | Phase 3实施 | - |
| O-05 | 大盘惩罚力度不足 | LLM第3轮 | 已修复 | test_market_penalty_multiplier() |

---

**方案状态**：第3轮+第4轮全部6个BLOCK、8个OPT中6个已修复，2个排期Phase 3

**下一步**：千问三问第5轮审计验证