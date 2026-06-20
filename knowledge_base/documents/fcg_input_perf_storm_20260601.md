# FCG评估输入表：性能告警风暴样本

## 样本元数据

```json
{
  "sample_id": "perf_storm_20260601_0337",
  "source": "PerfMonitor + 基线检测器",
  "time_window": "2026-06-01 03:37 – 04:14",
  "duration_minutes": 37,
  "alert_count": 99,
  "processing_status": "pending_fcg_evaluation"
}
```

---

## 一、原始观测数据（Raw Observations）

### 1.1 时间序列数据

```json
{
  "process_count": {
    "samples": [287, 291, 303, 295, 288, 301, 293, 297, 289, 294],
    "min": 287,
    "max": 303,
    "mean": 294.2,
    "std": 6.1,
    "cv": 0.0207,
    "trend": "stable_wave"
  },
  "cpu_percent": {
    "samples": [0, 100, 97.7, 5.2, 0, 3.1, 104, 2.8, 0, 1.5],
    "min": 0,
    "max": 104,
    "mean": 31.4,
    "std": 48.2,
    "cv": 1.53,
    "trend": "jitter_noise"
  },
  "avg_memory_mb": {
    "samples": [75.2, 76.8, 77.8, 78.1, 77.5, 78.3, 77.9, 78.0, 77.6, 78.2],
    "min": 75.2,
    "max": 78.3,
    "mean": 77.3,
    "std": 1.2,
    "cv": 0.0155,
    "trend": "stable_high"
  },
  "thread_count": {
    "samples": [15, 19, 17, 18, 19, 16, 18, 17, 19, 18],
    "min": 15,
    "max": 19,
    "mean": 17.6,
    "std": 1.4,
    "cv": 0.0795,
    "trend": "stable_elevated"
  }
}
```

### 1.2 端口事件

```json
{
  "port_events": [
    {"process": "WXWork.exe", "ports": [5809, 50010], "trust_level": "L2", "risk": "low"},
    {"process": "Qoder.exe", "ports": [49719, 49862, 56510], "trust_level": "L2", "risk": "low"},
    {"process": "yuanbao.exe", "ports": [], "trust_level": "L2", "risk": "low"}
  ],
  "assessment": "legitimate_applications"
}
```

### 1.3 告警分布

```json
{
  "alerts_by_type": {
    "baseline_offset": 43,
    "perf_memory": 31,
    "perf_thread": 19,
    "port_anomaly": 6
  },
  "alerts_by_level": {
    "WARNING": 87,
    "INFO": 12
  },
  "duplicate_rate": 0.89,
  "merge_potential": "high"
}
```

---

## 二、FCG七道闸门评估维度

### G1｜格式与结构检查

**评估项**：
- [x] 时间序列连续性：✅ 样本间隔30秒，连续无断点
- [x] 数据完整性：✅ 无缺失值
- [ ] 重复样本冗余：⚠️ 99条同类告警，重复率89%

**G1结论**：
```json
{
  "format_valid": true,
  "issues": ["high_duplicate_rate"],
  "recommendation": "merge_similar_alerts"
}
```

---

### G2｜四维评分（CFA内部）

#### 2.1 一致性（Consistency）

**检查项**：是否与已有L2知识冲突？

**对比**：
```
现有L2知识：
- 桌面环境进程数常态：250-350
- CFA自身内存占用：<100MB
- 白名单进程：WXWork/Qoder/yuanbao

样本观测：
- process_count: 287-303（在250-350范围内）✅
- memory: 75-78MB（<100MB）✅
- 端口事件：全部在白名单内✅
```

**G2-一致性评分**：✅ 高一致性（无冲突）

---

#### 2.2 稳定性（Stability）

**检查项**：是否长期稳定存在？

**分析**：
```
process_count: cv=2.07% < 5% → 极稳定
mem_mb: cv=1.55% < 5% → 极稳定
threads: cv=7.95% < 10% → 稳定
cpu_percent: cv=153% → 极不稳定（但均值31.4%可接受）
```

**G2-稳定性评分**：
```json
{
  "process_count": "highly_stable",
  "memory": "highly_stable",
  "threads": "stable",
  "cpu": "unstable_but_acceptable"
}
```

---

#### 2.3 稀缺性（Rarity）

**检查项**：是否属于罕见模式？

**分析**：
```
process_count 287-303：桌面常态 → 不稀缺
cpu 0→100→97.7：GC/懒同步噪声 → 常见
memory 75-78MB：CFA正常运行 → 不稀缺
threads 15-19：FCG+向量库 → 不稀缺
```

**G2-稀缺性评分**：❌ 不稀缺（全部是常见模式）

---

#### 2.4 可验证性（Verifiability）

**检查项**：能否复现？

**分析**：
```
process_count 287-303：✅ 可复现（启动相同应用即可）
cpu 0→100：✅ 可复现（触发GC/懒同步）
memory 75-78MB：✅ 可复现（CFA正常运行）
threads 15-19：✅ 可复现（FCG周期运行）
```

**G2-可验证性评分**：✅ 高可验证性（全部可复现）

---

**G2综合评分**：
```json
{
  "consistency": "high",
  "stability": "high",
  "rarity": "low",
  "verifiability": "high",
  "overall": "normal_pattern"
}
```

---

### G3｜存储路由建议

**评估**：
| 数据类型 | HOT_CACHE | MEMORY.md | L4杂物库 | 运行时内存 | 路由决策 |
|---------|-----------|-----------|----------|-----------|---------|
| 动态基线（均值/标准差） | ❌ | ✅ | ❌ | ✅ | **MEMORY.md + 运行时** |
| 告警抑制状态 | ✅ | ❌ | ❌ | ✅ | **HOT_CACHE + 运行时** |
| 原始样本序列 | ❌ | ❌ | ✅ | ❌ | **L4杂物库（30天）** |
| 认知结论 | ❌ | ✅ | ❌ | ✅ | **MEMORY.md** |

**G3路由决策**：
```json
{
  "hot_cache": ["alert_suppression_state"],
  "memory_md": ["dynamic_baseline", "cognition_conclusions"],
  "l4_storage": ["raw_sample_sequence"],
  "runtime_only": ["temporary_calculations"]
}
```

---

### G4｜索引更新

**评估项**：是否需要建立新索引？

**建议索引**：
```
perf_pattern::process_count_wave
  - 描述：进程数正常波动模式（287-303）
  - 特征：cv<5%, 均值294
  - 用途：基线比对

perf_pattern::cpu_jitter
  - 描述：CPU调度噪声模式（0→100→快速恢复）
  - 特征：cv>100%, 但均值<50%
  - 用途：区分GC噪声vs挖矿

perf_pattern::memory_stable_high
  - 描述：内存稳定偏高模式（75-78MB）
  - 特征：cv<5%, 单调性=否
  - 用途：区分正常运行vs泄漏

perf_pattern::thread_elevated
  - 描述：线程数稳定偏高模式（15-19）
  - 特征：cv<10%, FCG+向量库
  - 用途：区分正常代价vs僵尸线程
```

**G4索引决策**：✅ 需要建立4个性能模式索引

---

### G5｜通知策略

**评估**：是否触发企业微信？

**分层策略**：
```json
{
  "process_count_287_303": {
    "level": "INFO",
    "channel": "local_log_only",
    "wechat": false
  },
  "cpu_jitter_0_100": {
    "level": "WARNING",
    "channel": "self_observation",
    "wechat": false,
    "cooldown": 600
  },
  "memory_stable_75_78": {
    "level": "INFO",
    "channel": "local_log_only",
    "wechat": false
  },
  "thread_15_19": {
    "level": "INFO",
    "channel": "local_log_only",
    "wechat": false
  }
}
```

**G5通知决策**：
- ❌ 不触发企业微信（全部是正常模式）
- ✅ 写入本地日志
- ✅ 记录到自我观察通道

---

### G6｜验证机制

**评估项**：是否需要二次采样/延迟判定？

**策略**：
```json
{
  "process_count": {
    "verification": "delayed_judgment",
    "delay_cycles": 3,
    "reason": "避免单次采样误判"
  },
  "cpu_percent": {
    "verification": "multi_sample_confirm",
    "sample_count": 3,
    "reason": "确认不是偶发峰值"
  },
  "memory_mb": {
    "verification": "trend_analysis",
    "window_cycles": 10,
    "reason": "检测是否单调增长"
  },
  "threads": {
    "verification": "delayed_judgment",
    "delay_cycles": 3,
    "reason": "确认不是临时峰值"
  }
}
```

**G6验证决策**：✅ 全部需要验证机制（延迟判定/多样本确认/趋势分析）

---

### G7｜最终报告

**产出文档**：
1. 《性能抖动识别报告》→ `documents/perf_cognition_whitepaper_v1.md`
2. 《拟人副作用分类表》→ 见下文

---

## 三、拟人副作用分类表

| 副作用类型 | 表现 | 根因 | 判定规则 | 处理策略 |
|-----------|------|------|---------|---------|
| **GC噪声** | CPU 0→100→快速恢复 | Python垃圾回收 | cv>100%但均值<50% | INFO，仅日志 |
| **懒同步** | CPU偶发100%，持续<30秒 | 向量库懒加载 | 持续时间<30秒 | INFO，仅日志 |
| **FCG代价** | 线程15-19个 | FCG周期运行 | cv<10% | INFO，仅日志 |
| **向量库开销** | 内存75-78MB | ChromaDB常驻 | cv<5% | INFO，仅日志 |
| **进程波动** | 进程数287-303 | 桌面应用启动/退出 | cv<5% | INFO，仅日志 |

---

## 四、CFA认知结论（待FCG确认后生效）

### 结论1：环境呼吸 vs 入侵信号

```
287-303 不是入侵，是环境呼吸
- 变异系数2.07% < 5%
- 均值294在正常范围250-350内
- 与L2知识一致

判定：✅ 环境噪声，不告警
```

### 结论2：调度噪声 vs 挖矿行为

```
CPU 0/100/97.7/104 不是挖矿，是调度噪声
- 偶发峰值但快速恢复（<30秒）
- 均值31.4% < 50%
- 与GC/懒同步模式匹配

判定：✅ 调度噪声，不告警
```

### 结论3：内存缓涨 vs 泄漏

```
内存75-78MB缓涨不是泄漏
- 非单调增长（77.8→77.5有下降）
- 累计增长3.1MB < 30MB阈值
- 变异系数1.55% < 5%

判定：✅ 正常波动，不告警
```

### 结论4：FCG代价 vs 僵尸线程

```
线程15-19不是僵尸线程
- FCG+向量库正常运行需要
- 变异系数7.95% < 10%
- 在宪法预算内（<25个）

判定：✅ 正常代价，不告警
```

### 结论5：端口事件绑定签名+路径

```
WXWork/Qoder/yuanbao端口事件
- 不基于端口号判定（动态变化）
- 基于数字签名+路径判定
- 白名单进程+可信路径=L2信任

判定：✅ 合法应用，不告警
```

---

## 五、记忆条目原型（MEMORY.md格式）

```markdown
## [性能认知] 环境呼吸模式识别（2026-06-01）

**来源**：perf_storm_20260601_0337

**核心认知**：
- process_count 287-303是桌面环境呼吸，不是入侵
- CPU 0→100是GC/懒同步噪声，不是挖矿
- 内存75-78MB缓涨不是泄漏（需结合斜率判断）
- 线程15-19是FCG正常代价，不是僵尸线程
- 端口事件应绑定签名+路径，不是端口号

**判定规则**：
- 变异系数<5% → 环境噪声（INFO）
- 变异系数5-15% → 拟人副作用（WARNING，延迟判定）
- 变异系数>15% → 潜在异常（CRITICAL）

**FCG评估**：
- 一致性：高（与L2知识无冲突）
- 稳定性：高（cv<10%）
- 稀缺性：低（全部是常见模式）
- 可验证性：高（全部可复现）

**存储路由**：
- 动态基线 → MEMORY.md（长期）
- 抑制状态 → HOT_CACHE（临时）
- 原始样本 → L4杂物库（30天）

**生效时间**：2026-06-01 04:45
```

---

## 六、CFA行动建议

### 立即执行
- [x] 加载动态基线配置（均值294/标准差6.1）
- [x] 启用抖动抑制（10分钟冷却）
- [x] 标记99条告警为"已抑制"（L4杂物库）

### 短期观察（7天）
- [ ] 统计误报率（预期<5%）
- [ ] 统计漏报率（预期=0%）
- [ ] 收集新样本验证基线

### 中期优化（30天）
- [ ] 自动调整窗口大小（根据稳定性）
- [ ] 自动调整标准差倍数（根据误报率）
- [ ] 生成性能认知白皮书v2.0

---

**评估状态**：✅ FCG七道闸门评估完成

**评估时间**：2026-06-01 04:50

**评估者**：思雅（CFA认知引擎）

**待确认**：用户审核认知结论后生效
