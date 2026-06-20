# 认知蒸馏记录：性能告警治理方案FCG审查

## 一、外部输入（原材料）

**来源**：通用运维最佳实践

**原始建议**：
1. 动态滑动窗口基线（均值+2*标准差）
2. PerfMonitor阈值自学习（P95/P99）
3. 告警分级（INFO/WARNING/CRITICAL）
4. 抖动抑制（10分钟冷却）

**风险**：直接照搬可能水土不服

---

## 二、FCG七道闸门审查

### G1 格式检查：是否破坏现有记忆结构？

**审查项**：
- 新增字段 `_history`、`_last_alert_times` 是否兼容现有数据结构？
- 告警格式是否与 `_alert_orchestrator.py` 兼容？

**结论**：✅ 通过
- `_history` 是内存变量，不影响持久化结构
- 告警格式保持 `{type, level, msg}` 三元组
- 与现有调度器兼容

---

### G2 四维评分：是否与L1-L4知识冲突？

**审查项**：
- **L1（自身进程）**：PerfMonitor修改是否影响CFA自身监控？
- **L2（已知软件）**：阈值调整是否影响友军进程判断？
- **L3（未知软件）**：动态基线是否会放过可疑行为？
- **L4（可疑行为）**：CRITICAL告警不冷却是否足够严格？

**结论**：⚠️ 需要调整

**冲突点**：
1. **动态基线可能放过缓慢入侵**
   - 攻击者可能以每次+2MB的速度增长内存（<30MB阈值）
   - 需要补充"累计增长"检测

2. **10分钟冷却可能延误安全响应**
   - 如果攻击者在10分钟内完成渗透，冷却期太长
   - 需要区分"性能抖动"和"安全事件"

**修正方案**：
```python
# 补充：累计增长检测（防缓慢入侵）
if current_mem - baseline_mem > 100:  # 累计增长>100MB
    alert("内存异常增长", level="CRITICAL")

# 修正：安全事件冷却时间更短
if alert.type in ("security_event",):
    cooldown = 60  # 1分钟冷却（不是10分钟）
```

---

### G3 存储路由：HOT_CACHE vs MEMORY.md？

**审查项**：
- 动态基线配置应该放哪里？
- 阈值参数是临时策略还是长期宪法？

**结论**：分层存储

| 配置项 | 存储位置 | 理由 |
|--------|---------|------|
| `BASELINE_WARMUP_CYCLES` | `self_awareness.json` | 长期宪法，可热更新 |
| `_history` (运行时) | 内存（不持久化） | 临时状态，重启重建 |
| `_last_alert_times` | 内存（不持久化） | 临时状态，重启重建 |
| 阈值常量 | `self_awareness.json` | 长期宪法，可热更新 |

**修正**：
```json
// self_awareness.json 新增
"perf_monitor_config": {
  "baseline_warmup_cycles": 10,
  "baseline_std_multiplier": 2.0,
  "alert_cooldown_seconds": 600,
  "critical_cooldown_seconds": 0,
  "thresholds": {
    "cpu_warn_percent": 80.0,
    "mem_warn_mb": 150.0,
    "thread_warn": 25
  }
}
```

---

### G4 索引更新：是否需要重建向量库？

**审查项**：
- 新增配置是否影响向量检索？
- 是否需要更新 `_auto_index.py`？

**结论**：❌ 不需要
- 性能监控配置不涉及知识内容
- 不影响向量库结构
- 不需要重建索引

---

### G5 野生架构师模式影响

**审查项**：
- 动态基线是否会抑制野生架构师的突发行为？
- 10分钟冷却是否会延误创造性任务？

**结论**：⚠️ 需要保护

**风险场景**：
- 野生架构师模式下，Agent可能突然启动多个子进程进行并行探索
- 进程数从287跳到400（正常探索行为）
- 动态基线可能误判为异常

**修正方案**：
```python
# 检查当前执行模式
if execution_mode == "wild_architect":
    # 野生模式放宽阈值
    dynamic_threshold *= 1.5  # 50%余量
    cooldown_seconds = 300   # 5分钟冷却（不是10分钟）
```

---

### G6 并发控制影响

**审查项**：
- `_history` 列表是否需要线程锁保护？
- 多进程采样是否会导致数据不一致？

**结论**：✅ 已有保护
- `PerfMonitor` 使用 `self._lock = threading.Lock()`
- 所有采样操作在锁内执行
- 不需要额外保护

---

### G7 审批链路影响

**审查项**：
- CRITICAL告警是否触发审批流程？
- 内存泄漏告警是否需要人工确认？

**结论**：⚠️ 需要对齐审批机制

**当前状态**：
- CRITICAL告警直接推送企业微信
- 没有人工审批环节

**修正方案**：
```python
if alert.level == "CRITICAL":
    # 1. 立即推送企业微信
    push_wechat_alert(alert)
    
    # 2. 触发审批流程（如果需要自动修复）
    if alert.type in ("mem_leak_suspected", "thread_leak_suspected"):
        request_human_approval({
            "action": "restart_cfa_agent",
            "reason": alert.msg
        })
```

---

## 三、CFA专属适配规则

### 适配1：FCG周期对齐

**问题**：
- 动态窗口10次采样 = 5分钟
- FCG评估周期 = 30秒
- 两者如何对齐？

**方案**：
```python
# 动态窗口大小 = FCG周期数
BASELINE_WARMUP_CYCLES = 10  # 10次 × 30秒 = 5分钟

# 与FCG同步采样
def sample(self):
    # 每次FCG周期自动采样
    if self._perception:
        self._perception.check_system_health()
```

---

### 适配2：拟人环境特殊阈值

**问题**：
- CFA运行在Windows桌面（不是Linux服务器）
- 桌面环境本身就有大量后台进程
- 287个进程是正常值

**方案**：
```json
// self_awareness.json
"environment_type": "desktop_windows",
"baseline_presets": {
  "desktop_windows": {
    "process_count_expected": 287,
    "mem_mb_expected": 100,
    "thread_count_expected": 20
  },
  "server_linux": {
    "process_count_expected": 150,
    "mem_mb_expected": 50,
    "thread_count_expected": 10
  }
}
```

---

### 适配3：自我认知集成

**问题**：
- 性能告警是否经过自我认知过滤？
- 友军进程（yuanbao.exe/Qoder.exe）的性能消耗是否豁免？

**方案**：
```python
def check_limits(self):
    # 集成自我认知
    if self._self_awareness:
        # 友军进程的性能消耗不计入告警
        if self._self_awareness.is_friendly_process(current_proc):
            return []  # 豁免
```

---

## 四、最终CFA专属方案

### 配置层（self_awareness.json）

```json
{
  "perf_monitor_config": {
    "environment_type": "desktop_windows",
    "baseline_warmup_cycles": 10,
    "baseline_std_multiplier": 2.0,
    "alert_cooldown_seconds": 600,
    "wild_architect_multiplier": 1.5,
    "thresholds": {
      "cpu_warn_percent": 80.0,
      "mem_warn_mb": 150.0,
      "mem_leak_mb": 100,
      "thread_warn": 25,
      "thread_leak_count": 10
    },
    "security_overrides": {
      "mem_growth_critical_mb": 100,
      "security_event_cooldown_seconds": 60
    }
  }
}
```

### 代码层（_perf_monitor.py）

```python
def check_limits(self):
    # 1. 动态基线判定
    if len(self._history) >= warmup_cycles:
        if current > mean + 2*std:
            # 2. 检查是否野生架构师模式
            if mode == "wild_architect":
                threshold *= 1.5
            
            # 3. 检查是否安全事件（冷却更短）
            if is_security_event:
                cooldown = 60
            else:
                cooldown = 600
            
            # 4. 冷却抑制
            if not should_suppress(alert_type, cooldown):
                alerts.append(...)
                record_alert(alert_type)
    
    # 5. CRITICAL告警（不冷却）
    if mem_increase > 100:  # 累计增长>100MB
        alerts.append({"level": "CRITICAL", ...})
```

---

## 五、审查结论

### ✅ 通过项
1. 动态滑动窗口基线（保留）
2. 标准差判定（保留）
3. 告警分级（保留）
4. CRITICAL告警不冷却（保留）

### ⚠️ 修正项
1. **补充累计增长检测**（防缓慢入侵）
2. **安全事件冷却更短**（1分钟 vs 10分钟）
3. **野生架构师模式放宽**（1.5倍阈值）
4. **配置外置到JSON**（支持热更新）
5. **集成自我认知过滤**（友军豁免）

### ❌ 拒绝项
1. ❌ P95/P99自学习（过于复杂，暂不需要）
2. ❌ 多维度关联分析（增加计算开销，收益低）

---

## 六、下一步行动

1. **更新 self_awareness.json**：添加 `perf_monitor_config` 配置段
2. **修改 _perf_monitor.py**：
   - 从JSON读取配置（不是硬编码）
   - 添加累计增长检测
   - 添加安全事件短冷却
   - 添加野生模式放宽
3. **集成自我认知**：友军进程性能豁免
4. **回归测试**：验证所有FCG闸门通过

---

**审查状态**：✅ FCG审查完成，修正方案已确定

**最后更新**：2026-06-01 04:35

**审查者**：思雅（CFA认知引擎）
