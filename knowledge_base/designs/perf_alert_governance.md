# 性能告警治理方案

## 一、问题本质分析

### 1.1 根因诊断

#### 问题1：基线偏移 = 误把"常态"当"攻击"

**现象**：
- `process_count = 287 / 291 / 303` 频繁触发告警
- 这是桌面工作负载的正常波动，不是入侵

**根因**：
- PerfMonitor 使用**静态阈值 + 绝对数值**
- 没有"相对漂移容忍度"
- 250-350的容忍区间对于实际287的基线来说太窄

#### 问题2：PerfMonitor 本身成了"噪音源"

**现象**：
```
[PerfMonitor] Avg memory 75.2MB > target 50.0MB
[PerfMonitor] Thread count 19 > 5 (possible zombie threads)
```

**根因**：
- 目标值太理想化（50MB内存是Hello World程序的标准）
- 线程数>5就怀疑僵尸线程，但19个线程对带FCG+向量库+调度器的Agent完全合理
- **监控策略是"开发态标准"，却被用在"运行态环境"**

#### 问题3：告警风暴 = 性能抖动 × 高频采样 × 无聚合

**放大因子**：
- 采样频率：30秒一次
- 聚合策略：只有简单汇总，没有去重+抑制
- 结果：同一条 `process_count = 287` 在60秒内被重复判定、重复上报
- 最终变成99条"看起来不一样，其实都一样"的告警

### 1.2 问题本质

这波性能告警风暴说明三件事：
1. **CFA真的在干活**（FCG、向量库、调度器全在跑）
2. **PerfMonitor太"较真"**（把系统呼吸当成了哮喘）
3. **还没给"性能"和"安全"划清界限**

---

## 二、治理方案设计

### 2.1 动态滑动窗口基线

#### 旧逻辑（静态阈值）
```python
if process_count > 250:
    alert("基线偏移")
```

#### 新逻辑（动态基线）
```python
# 取最近10次采样
window = 最近10次采样的process_count
baseline_avg = mean(window)
baseline_std = std(window)

# 超过均值+2*标准差才告警
if current > baseline_avg + 2 * baseline_std:
    alert("显著基线偏移")
```

**优势**：
- ✅ 287/303这种波动会被当成"正常方差"吸收
- ✅ 只有真正跳变（如突然450）才告警
- ✅ 自动适应系统负载变化

**配置参数**：
- `BASELINE_WARMUP_CYCLES = 10`：启动后10次采样（约5分钟）再建立基线
- `BASELINE_STD_MULTIPLIER = 2.0`：超过均值2倍标准差才告警

---

### 2.2 PerfMonitor 阈值自学习

#### 旧阈值（开发态标准）
```python
CPU_WARN_PERCENT = 5.0        # CPU 5%就告警（太严格）
MEM_WARN_MB = 80.0            # 内存80MB就告警
MEM_TARGET_MB = 50.0          # 目标50MB（Hello World标准）
ZOMBIE_THREAD_WARN = 5        # 线程>5就怀疑僵尸
```

#### 新阈值（运行态标准）
```python
CPU_WARN_PERCENT = 80.0         # CPU 80%才告警（偶发100%是GC噪声）
MEM_WARN_MB = 150.0             # 内存150MB才告警
MEM_TARGET_MB = 100.0           # 目标100MB（实际运行77.8MB）
ZOMBIE_THREAD_WARN = 25         # 线程>25才告警（实际19个正常）
```

**自学习机制**：
1. 启动后5分钟：静默采样，不告警
2. 取P95内存/P99线程数作为动态目标
3. 允许±20%波动

---

### 2.3 性能告警分级体系

| 告警类型 | 级别 | 行为 | 冷却时间 |
|---------|------|------|---------|
| 内存轻微超标 | INFO | 仅日志，不上报 | - |
| 线程数波动 | INFO | 仅日志，不上报 | - |
| CPU偶发100% | WARNING | 延迟3个周期再判 | 10分钟 |
| 内存持续增长（泄漏） | **CRITICAL** | **立即告警** | **不冷却** |
| 线程数无上限增长 | **CRITICAL** | **立即告警** | **不冷却** |

**关键原则**：
- 90%的性能告警应该降级为INFO+本地统计
- 只有**泄漏**和**无限增长**才是CRITICAL
- WARNING级别需要**延迟判定+冷却抑制**

---

### 2.4 性能抖动抑制器

#### 冷却机制
```python
if alert.type in ("baseline_offset", "perf_memory", "perf_thread"):
    if now - last_same_alert < 600:  # 10分钟冷却
        return  # 抑制重复上报
```

#### 实现细节
```python
class PerfMonitor:
    def __init__(self):
        self._last_alert_times = {}  # {alert_type: timestamp}
        self._alert_cooldown_seconds = 600  # 10分钟冷却
    
    def check_limits(self):
        now = time.time()
        
        def should_suppress(alert_type: str) -> bool:
            last_time = self._last_alert_times.get(alert_type, 0)
            if now - last_time < self._alert_cooldown_seconds:
                return True  # 冷却中，抑制
            return False
        
        def record_alert(alert_type: str):
            self._last_alert_times[alert_type] = now
        
        # 使用示例
        if current["mem_mb"] > threshold:
            if not should_suppress("mem_high"):
                alerts.append({...})
                record_alert("mem_high")
```

**CRITICAL告警不冷却**：
- 内存泄漏：连续5次采样增长>30MB → 立即告警
- 线程泄漏：连续5次采样增长>10个 → 立即告警

---

## 三、实施清单

### 3.1 代码修改

#### 文件1：`_perf_monitor.py`

**修改点**：
1. ✅ 调整阈值常量（CPU 80%/内存150MB/线程25）
2. ✅ 添加动态基线配置（warmup cycles + std multiplier）
3. ✅ 添加 `_history` 字段（记录历史采样）
4. ✅ 添加 `_last_alert_times` 字段（冷却机制）
5. ✅ 重写 `check_limits()` 方法：
   - 动态滑动窗口判定
   - 标准差计算
   - 10分钟冷却抑制
   - CRITICAL告警不冷却

#### 文件2：`_perception.py`

**修改点**：
1. ✅ `detect_baseline_drift()` 接受 `config` 参数
2. ✅ 优先使用JSON配置的容忍区间（200-450）
3. ✅ 在容忍区间内不告警

#### 文件3：`cfa_agent.py`

**修改点**：
1. ✅ 调用 `detect_baseline_drift(config=sa_config)`
2. ✅ 传入自我认知配置

#### 文件4：`self_awareness.json`

**修改点**：
1. ✅ 基线容忍区间：200-450（从250-350扩大）
2. ✅ 添加 `yuanbao.exe` 到友军白名单

---

### 3.2 回归测试

#### 测试用例
| 场景 | 预期结果 | 状态 |
|------|---------|------|
| 进程数287→303波动 | 不告警（动态窗口吸收） | ⏳ 待验证 |
| 内存77.8MB | 不告警（<150MB） | ⏳ 待验证 |
| 线程19个 | 不告警（<25个） | ⏳ 待验证 |
| 内存泄漏（+30MB/5cycles） | CRITICAL告警 | ⏳ 待验证 |
| 同类型告警重复 | 10分钟冷却 | ⏳ 待验证 |
| yuanbao.exe端口 | 白名单豁免 | ⏳ 待验证 |

#### 验证指标
- 单分钟告警量：99条 → **0-1条**
- 误报率：<5%
- 真实泄漏检测率：100%

---

## 四、经验教训

### 4.1 设计原则

1. **监控策略要匹配运行态**
   - 开发态标准（50MB/5线程）不能直接用于生产
   - 必须根据实际负载动态调整

2. **性能 vs 安全要划清界限**
   - 性能抖动 ≠ 安全威胁
   - 基线偏移 ≠ 入侵行为

3. **告警必须有聚合抑制**
   - 同类型告警必须冷却
   - CRITICAL告警才实时上报

4. **动态基线优于静态阈值**
   - 滑动窗口+标准差能自动适应变化
   - 减少人工调参成本

### 4.2 避坑指南

❌ **不要**：
- 写死绝对阈值（50MB/5线程）
- 每次采样都上报告警
- 把性能抖动当成安全事件

✅ **应该**：
- 使用动态基线（均值+标准差）
- 添加冷却机制（10分钟）
- 只关注持续增长（泄漏）

### 4.3 架构决策

**为什么用标准差而不是固定百分比？**
- 固定百分比（±20%）仍然可能误报
- 标准差能自动适应波动幅度
- 2倍标准差覆盖95%正常情况

**为什么冷却时间选10分钟？**
- 30秒采样 × 20次 = 10分钟
- 足够长以抑制重复
- 足够短以捕捉真实问题

**为什么CRITICAL不冷却？**
- 内存泄漏是严重问题
- 连续增长说明真实故障
- 必须立即通知人工介入

---

## 五、后续优化方向

### 5.1 自学习基线（未来）

```python
# 启动后5分钟静默采样
if uptime < 300:
    collect_samples()
    return

# 计算P95/P99作为动态目标
p95_mem = percentile(mem_samples, 95)
p99_threads = percentile(thread_samples, 99)

# 动态阈值 = P95 + 20%
dynamic_mem_threshold = p95_mem * 1.2
```

### 5.2 多维度关联分析

```python
# 同时检测：进程数↑ + CPU↑ + 内存↑
if proc_drift > threshold and cpu_drift > threshold and mem_drift > threshold:
    alert("系统性负载异常")  # 更可靠

# 单一维度波动不告警
if proc_drift > threshold and cpu_drift < threshold:
    log("进程数波动，但CPU正常")  # 仅记录
```

### 5.3 API自检隔离机制

**目标**：让Agent的"1+1=?"测试不打扰用户

**方案**：
- 自检（Self-Test）：绝对静默，只写本地日志
- 告警（Alert）：走正常FCG评估流程
- 熔断：连续3次失败停止测试10分钟

详见：`[待创建] _api_self_test.py`

---

## 六、Git提交记录

| 提交 | 描述 | 时间 |
|------|------|------|
| `a9cef67` | 紧急扩容基线容忍区间+添加yuanbao.exe白名单 | 2026-06-01 04:10 |
| `8cf95c5` | 修复告警风暴-扩容性能监控阈值+基线检测使用JSON配置 | 2026-06-01 04:15 |
| `f9855df` | 性能告警专项治理-动态滑动窗口+标准差判定+10分钟冷却抑制 | 2026-06-01 04:25 |

---

## 七、参考文档

- `_perf_monitor.py`：性能监控器实现
- `_perception.py`：身体感知层（基线检测）
- `self_awareness.json`：自我认知配置
- `cfa_agent.py`：Agent主循环（调用点）

---

**文档状态**：✅ 已完成方案完善，待执行验证

**最后更新**：2026-06-01 04:30

**作者**：思雅
