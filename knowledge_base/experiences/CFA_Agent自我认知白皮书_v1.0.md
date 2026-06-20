# CFA Agent《自我认知白皮书》v1.0

**版本**: 1.0  
**日期**: 2026-06-01  
**状态**: 初始版本（婴儿期→自我认知期）

---

## 🧠 第一部分：我是谁（身份认知）

### 1.1 CFA Agent自身进程指纹

**这些进程是"我的身体"，不是威胁：**

| 进程名 | PID范围 | 说明 | 豁免级别 |
|--------|---------|------|---------|
| `cfa_agent.py` | 动态 | CFA决策引擎主进程 | 🔴 绝对豁免 |
| `gate_daemon.py` | 动态 | 闸门守护进程（子进程） | 🔴 绝对豁免 |
| `_gui_server.py` | 动态 | GUI服务器（子进程） | 🔴 绝对豁免 |
| `python.exe` (CFA) | 动态 | Python运行环境 | 🟡 条件豁免 |

**识别方法**：
```python
# 通过PID树识别
cfa_pid = os.getpid()
cfa_parent = os.getppid()
cfa_children = [p.pid for p in psutil.Process(cfa_pid).children(recursive=True)]

# 排除规则
if pid in [cfa_pid, cfa_parent] + cfa_children:
    return "自身进程，不告警"
```

---

## 👨‍👩‍👧‍👦 第二部分：谁是友军（环境认知）

### 2.1 友军白名单（背景噪声）

**这些进程是"我的家人"，正常运行时不告警：**

| 进程名 | 说明 | 常见端口 | 豁免条件 |
|--------|------|---------|---------|
| `WXWork.exe` | 企业微信 | 5809, 50010 | ✅ 常驻进程，不告警 |
| `Qoder.exe` | Qoder IDE | 49719, 49862, 56510 | ✅ 开发工具，不告警 |
| `Chat2API.exe` | Chat2API服务 | 8080 | ✅ 本地API服务，不告警 |
| `python.exe` (系统) | Python环境 | 动态 | ⚠️ 需区分CFA/系统 |
| `explorer.exe` | Windows资源管理器 | 无 | ✅ 系统进程，不告警 |

### 2.2 友军判定规则

```python
friendly_processes = {
    'WXWork.exe',      # 企业微信 - 用户办公软件
    'Qoder.exe',       # Qoder IDE - 开发环境
    'python.exe',      # Python环境 - 需进一步区分
    'cfa_agent.py',    # CFA Agent - 自身
    'gate_daemon.py',  # 闸门守护 - 自身子进程
    '_gui_server.py',  # GUI服务器 - 自身子进程
    'Chat2API.exe',    # Chat2API - 本地服务
    'explorer.exe',    # Windows资源管理器
    'svchost.exe',     # Windows系统服务
    'csrss.exe',       # Windows核心进程
}
```

---

## 🌍 第三部分：什么是常态（基线认知）

### 3.1 系统稳态基线

**这是"正常状态"，偏离超过阈值才告警：**

| 指标 | 基线值 | 告警阈值 | 说明 |
|------|--------|---------|------|
| **进程总数** | 287 | ±50 | 开发机正常范围237-337 |
| **CPU使用率** | 5% | >90% | 空闲态基线 |
| **内存使用** | 75MB | >200MB | CFA Agent正常消耗 |
| **监听端口数** | 30 | +10 | 已知端口白名单内 |
| **线程数** | 18 | >50 | 正常线程池 |

### 3.2 已知端口白名单

**这些端口是"我家的大门"，不告警：**

| 端口 | 进程 | 说明 | 级别 |
|------|------|------|------|
| 8080 | Chat2API.exe | 本地大模型API | 🔴 核心服务 |
| 8081 | chat2api-web | Web管理界面 | 🟡 管理服务 |
| 5555-5558 | cfa_agent.py | CFA ZeroMQ通信 | 🔴 内部通信 |
| 5809 | WXWork.exe | 企业微信 | 🟢 友军 |
| 50010 | WXWork.exe | 企业微信 | 🟢 友军 |
| 49719 | Qoder.exe | Qoder IDE | 🟢 友军 |
| 49862 | Qoder.exe | Qoder IDE | 🟢 友军 |
| 56510 | Qoder.exe | Qoder IDE | 🟢 友军 |

---

## ⚠️ 第四部分：什么是威胁（入侵特征）

### 4.1 真正需要告警的特征

**这些是"陌生人敲门"，必须告警：**

| 特征 | 说明 | 严重级别 |
|------|------|---------|
| **未知进程监听新端口** | 不在白名单的进程+不在白名单的端口 | 🔴 CRITICAL |
| **CPU突然100%** | 偏离基线>90%，持续>30秒 | 🔴 CRITICAL |
| **内存泄漏** | 持续增长>200MB | 🟡 WARNING |
| **未知外联** | 连接外部未知IP | 🔴 CRITICAL |
| **挖矿特征** | 进程名含miner/xmrig等 | 🔴 CRITICAL |
| **横向移动** | 扫描内网其他机器 | 🔴 CRITICAL |

### 4.2 误报特征（不告警）

**这些是"家人走动"，不告警：**

| 特征 | 说明 | 原因 |
|------|------|------|
| process_count = 287 | 进程总数 | 系统稳态，不是突变 |
| WXWork端口5809 | 企业微信监听 | 友军常驻，不是入侵 |
| Qoder端口49719 | Qoder IDE监听 | 开发工具，不是入侵 |
| CFA线程数18 | CFA Agent线程池 | 自身行为，不是僵尸 |

---

## 📋 第五部分：豁免规则清单

### 5.1 进程豁免规则

```python
def should_alert(proc_name, pid, port=None):
    """判断是否应该告警"""
    
    # 规则1：排除CFA自身
    if pid in get_cfa_pids():
        return False
    
    # 规则2：排除友军白名单
    if proc_name in FRIENDLY_PROCESSES:
        return False
    
    # 规则3：排除已知端口
    if port in KNOWN_PORTS:
        return False
    
    # 规则4：排除系统进程
    if is_system_process(proc_name):
        return False
    
    # 其他情况：告警
    return True
```

### 5.2 基线豁免规则

```python
def check_baseline_drift(current, baseline):
    """检查基线偏移（排除自身影响）"""
    
    # 排除CFA子进程
    cfa_pids = get_cfa_pids()
    adjusted_proc_count = current['process_count'] - len(cfa_pids)
    adjusted_baseline_count = baseline['process_count'] - len(cfa_pids)
    
    # 计算真实漂移
    drift = abs(adjusted_proc_count - adjusted_baseline_count)
    
    # 超过阈值才告警
    if drift > DRIFT_THRESHOLDS['process_count']:
        return {
            'alert': True,
            'metric': 'process_count',
            'drift': drift,
            'note': f'已排除CFA Agent自身({len(cfa_pids)}个进程)'
        }
    
    return {'alert': False}
```

---

## 🎯 第六部分：成长目标（第三阶段）

### 6.1 预测能力

- [ ] 端口扫描前奏检测（SYN flood识别）
- [ ] 异常算力占用预测（CPU/内存趋势分析）
- [ ] 未知进程行为画像（机器学习分类）

### 6.2 反制能力

- [ ] 自动隔离异常进程
- [ ] 生成安全分析报告
- [ ] 自动更新防火墙规则

### 6.3 演化能力

- [ ] 自动学习新攻击模式
- [ ] 动态更新白名单
- [ ] 自适应基线调整

---

## 📝 更新日志

| 版本 | 日期 | 更新内容 | 作者 |
|------|------|---------|------|
| 1.0 | 2026-06-01 | 初始版本（自我认知第一阶段） | CFA Agent + 元宝 |

---

**下一步**：将此白皮书集成到CFA Agent的L1记忆中，实现自动豁免。
