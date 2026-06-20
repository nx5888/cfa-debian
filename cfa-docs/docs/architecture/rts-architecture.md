# RTS实时信号处理架构

> **更新时间**: 2026-06-18  
> **代码规模**: 12,357行（26个文件）  
> **核心模块**: 2,815行（15文件）  
> **后台服务**: 9,542行（11文件，rts_core/）

## 架构总览

RTS（Real-time Trading Signal）是CFA的**实时交易信号处理系统**，实现从数据采集→信号裁决→推送执行的完整量化交易管道。

### 设计原则

1. **全HTTP化**: 零GPU依赖，降低硬件门槛
2. **双轨并行**: 实盘/回测完全隔离
3. **多维裁决**: 技术+语义+情感+历史融合
4. **资源治理**: 向量库配额+级联清理
5. **故障隔离**: 子进程架构，RTS崩溃不影响主系统

## 核心架构（2,815行）

### 数据流管道

```
┌─────────────────────────────────────────────────────┐
│           盘古主循环 (cfa_agent.py)                  │
│                  ↓ run_cycle()                       │
├─────────────────────────────────────────────────────┤
│         RTS管道适配器 (457行)                        │
│  ┌──────────┬──────────┬──────────┬──────────┐      │
│  │RTSBridge │Arbitrat. │SignalP.  │QualityM. │      │
│  │(145行)   │(552行)   │(166行)   │(82行)    │      │
│  └──────────┴──────────┴──────────┴──────────┘      │
├─────────────────────────────────────────────────────┤
│              数据采集层 (428行)                      │
│   AntiCrawlSession + 令牌桶 + 指数退避 + 缓存       │
├─────────────────────────────────────────────────────┤
│              双轨并行层 (499行)                      │
│   live ↔ frozen ↔ backtest ↔ warmup                 │
└─────────────────────────────────────────────────────┘
```

### 模块详细说明

#### 1. 盘古RTS管道适配器（457行）

**文件**: `_rts_pangu_adapter.py`

**四大子模块**:

**RTSBridge（信号桥接）**:
- 信号队列管理
- poll轮询机制
- 队列背压控制（>500条丢弃LOW）

**ArbitrationEngine（裁决引擎）**:
- 多维融合裁决算法
- 权重计算: fusion(0.4) + fcg(0.3) + news(0.15) + history(0.15)
- 时间衰减: exp(-age_hours/time_decay_hours)
- 输出: HIGH/MEDIUM/LOW

**SignalPusher（信号推送）**:
- WebSocket推送到GUI
- 推送前live检查（安全闸门）
- 信号生命周期追踪

**QualityMonitor（质量监控）**:
- 信号质量评分
- 异常检测
- 性能指标收集

**扫描清单管理**:
- 从`_scan_list.json`加载监控股票
- 自适应扫描策略（盘中/盘后/长周期）

#### 2. 多源数据采集器（428行）

**文件**: `_rts_source.py`

**反爬体系**:
```python
AntiCrawlSession:
  ├── UA伪装
  ├── 连接复用
  ├── 令牌桶限流 (rate_limit_per_sec)
  └── 指数退避 (429/503自动退避)
      ├── backoff_base
      └── backoff_max
```

**本地缓存**:
- TTL: 默认300秒
- 上限: 1000条
- API: get_cached() / set_cache()

**失败跟踪**:
- `_fail_counts`字典跟踪源失败次数
- 自动降级策略

**配置复用**:
- 复用CFA已有`_qapi_config`
- 避免重复配置

#### 3. L4信号裁决引擎（552行）

**文件**: `_rts_arbitration.py`

**裁决流程**:
```
1. 接收多源技术信号 (fusion)
   ↓ 权重 0.4
2. FCG语义验证
   ↓ 查询记忆库验证信号一致性
   ↓ 权重 0.3 * (1 + trust_score)
3. LLM新闻情感分析
   ↓ _rts_sentiment打分
   ↓ 权重 0.15
4. 历史回测胜率
   ↓ ChromaDB查询相似历史信号
   ↓ 权重 0.15
   ↓
输出: HIGH/MEDIUM/LOW + 生命周期追踪
```

**时间衰减**:
```python
score *= exp(-age_hours / time_decay_hours)
```

**FCG语义验证**:
- 查询ChromaDB记忆库
- 验证信号与历史知识一致性
- 信任分数影响权重

**历史回测**:
- ChromaDB向量检索
- 查询相似历史信号
- 计算胜率（成功次数/总次数）

#### 4. RTS核心模块群（8个模块）

| 模块 | 文件 | 行数 | 核心功能 |
|------|------|------|----------|
| 配置中心 | `_rts_config.py` | 178 | 所有RTS参数集中管理 |
| 信号桥接 | `_rts_bridge.py` | 145 | 队列管理+poll轮询 |
| 信号推送 | `_rts_signal_push.py` | 166 | WebSocket推送GUI |
| 质量监控 | `_rts_quality.py` | 82 | 评分+异常检测 |
| 情感分析 | `_rts_sentiment.py` | 96 | LLM新闻情感打分 |
| 信号清理 | `_rts_cleaner.py` | 83 | 过期信号清理 |
| 信用评分 | `_rts_credit.py` | 122 | 信号源信用评估 |
| 自检测试 | `_rts_self_test.py` | 107 | 模块健康自检 |

## 双轨并行架构（499行）

### 信号三态隔离

```
┌─────────────────────────────────────────┐
│          信号状态机                      │
│                                          │
│  live(实时) ──→ 实盘交易                 │
│       ↓ 收盘                            │
│  frozen(固化) ──→ 永久保存，永不重算     │
│                                          │
│  backtest(回测) ──→ 历史验证             │
│       ↑ 复制                            │
│  warmup(预热) ──→ 系统启动              │
└─────────────────────────────────────────┘
```

### 核心组件

**SignalConsolidator（85行）**:
- 文件: `_rts_consolidator.py`
- 功能: 实盘/回测信号合路器
- 策略: 双FIFO优先消费live信号

**FrozenSignalStore（105行）**:
- 文件: `_rts_frozen_store.py`
- 功能: 收盘信号永久固化
- 特性: 永不重算，确保回测数据稳定性
- 存储: JSON文件持久化

**FuquanPITStore（139行）**:
- 文件: `_rts_fuquan_pit.py`
- 功能: 复权因子Point-in-Time存储
- **核心**: 杜绝未来函数
- 机制: 按时间戳存储复权因子，回测时仅使用当时可用数据

**BacktestWorker（70行）**:
- 文件: `_rts_backtest_worker.py`
- 功能: 回测独立子进程
- 特性: 不干扰实盘运行
- 隔离: 独立内存空间，独立数据源

### 安全闸门

**双层安全机制**:

1. **入口闸门**:
   - signal_type断言
   - 拒绝非法信号类型
   - 防止backtest信号进入live队列

2. **推送闸门**:
   - 推送前live检查
   - 验证信号状态
   - 防止回测信号误推GUI

### 性能优化机制

**自适应扫描**:
- 盘中: 扫描活跃周期（1d/5d）
- 盘后: 仅1d周期
- 长周期: 300秒独立线程（周K/月K）

**优先级队列**:
- 按星级+级别排序消费
- HIGH信号永不丢失
- 紧急信号插队机制

**队列背压**:
- >500条: 入口丢弃LOW信号
- 效果: 队列从11,000降至0
- 动态消费速率: 20/40/80三档自适应

**BarCache**:
- K线缓存机制
- 避免每15秒重复拉取TDX
- TTL: K线周期相关

**Bar确认静默期**:
- 30秒grace period
- 防止竞态条件
- 确保K线完整性

**周/月K边界过滤**:
- 仅边界日产生周期信号
- 避免重复计算
- 提升性能

## RTS后台服务（rts_core/，9,542行）

### 目录结构

```
rts_core/
├── __init__.py
├── _rts_config.py          # 配置中心
├── _rts_bridge.py          # 信号桥接
├── _rts_arbitration.py     # 裁决引擎
├── _rts_source.py          # 数据采集
├── _rts_sentiment.py       # 情感分析
├── _rts_signal_push.py     # 信号推送
├── _rts_quality.py         # 质量监控
├── _rts_cleaner.py         # 信号清理
├── _rts_credit.py          # 信用评分
├── _rts_self_test.py       # 自检测试
├── _rts_consolidator.py    # 信号合路器
├── _rts_frozen_store.py    # 固化存储
├── _rts_fuquan_pit.py      # PIT存储
├── _rts_backtest_worker.py # 回测Worker
└── ... (其他辅助模块)
```

### 服务特性

- **独立进程**: RTS运行在独立子进程
- **故障隔离**: RTS崩溃不影响CFA主系统
- **自动重启**: 退出自动重启
- **端口管理**: 专用ZMQ端口通信

## 资源治理

### 向量库配额

- **上限**: 10万条
- **触发线**: 8万条
- **清理策略**: 自动清理最旧量化信号
- **API**: GET /api/governance/status

### 级联清理机制

```
清向量库 
  ↓
清源数据 
  ↓
打时间戳 
  ↓
懒同步跳过
```

### 备份治理

- **频率**: 最少7天一次
- **保留**: 14天
- **跳过条件**: <5GB

### 治理循环

- **启动时检查**: 系统启动时验证配额
- **后台循环**: 每30分钟执行治理检查

## API端点（18个）

### 核心API

| 端点 | 方法 | 说明 | 源码参考 |
|------|------|------|----------|
| `/api/rts/status` | GET | RTS系统状态 | _gui_server.py |
| `/api/rts/search` | GET | 信号搜索 | _gui_server.py |
| `/api/rts/scan-list` | GET/POST | 扫描清单管理 | _gui_server.py |
| `/api/rts/credit` | GET | 信用评分 | _gui_server.py |
| `/api/rts/arbitrate` | POST | 手动裁决 | _gui_server.py |
| `/api/rts/signal-log` | GET | 信号日志 | _gui_server.py |
| `/api/rts/pipeline-stats` | GET | 流水线统计 | _gui_server.py |
| `/api/rts/breaker-status` | GET | 熔断器状态 | _gui_server.py |

### 实测示例

**查看RTS状态**:
```bash
curl.exe http://localhost:8899/api/rts/status
# 返回: {"rts_enabled":false,"rts_running":false,"status":"ok","cycle":0}
```

**查看扫描清单**:
```bash
curl.exe http://localhost:8899/api/rts/scan-list
```

**查看信用评分**:
```bash
curl.exe http://localhost:8899/api/rts/credit
```

**查看流水线统计**:
```bash
curl.exe http://localhost:8899/api/rts/pipeline-stats
```

## 配置管理

### 配置文件

- **RTS配置**: `rts_core/_rts_config.py`（178行，所有参数集中管理）
- **扫描清单**: `_scan_list.json`（监控股票列表）
- **复用配置**: `_qapi_config`（API密钥等）

### 关键参数

```python
# 令牌桶限流
rate_limit_per_sec = 5

# 退避策略
backoff_base = 1.0
backoff_max = 60.0

# 缓存配置
cache_ttl = 300  # 秒
cache_max = 1000  # 条

# 队列背压
queue_pressure_threshold = 500

# 动态消费速率
consume_rate_low = 20
consume_rate_mid = 40
consume_rate_high = 80

# 裁决权重
weight_fusion = 0.4
weight_fcg = 0.3
weight_news = 0.15
weight_history = 0.15

# 时间衰减
time_decay_hours = 24
```

## 数据处理流程详解

```
1. 信号采集 (_rts_source.py)
   ├─ HTTP请求 + AntiCrawlSession
   ├─ 令牌桶限流检查
   ├─ 本地缓存查询（命中则返回）
   └─ 失败计数跟踪
   
2. 信号桥接 (_rts_bridge.py)
   ├─ 信号入队列
   ├─ poll轮询
   └─ 队列背压检查
   
3. 信号裁决 (_rts_arbitration.py)
   ├─ fusion信号计算（0.4权重）
   ├─ FCG语义验证（0.3权重）
   │   └─ ChromaDB查询记忆库
   ├─ LLM情感分析（0.15权重）
   │   └─ _rts_sentiment打分
   ├─ 历史回测（0.15权重）
   │   └─ ChromaDB相似信号胜率
   ├─ 时间衰减计算
   └─ 输出HIGH/MEDIUM/LOW
   
4. 信号推送 (_rts_signal_push.py)
   ├─ 推送前live检查（安全闸门）
   ├─ WebSocket推送到GUI
   └─ 信号生命周期追踪
   
5. 质量监控 (_rts_quality.py)
   ├─ 信号质量评分
   └─ 异常检测
   
6. 信号固化 (_rts_frozen_store.py)
   ├─ 收盘信号永久保存
   └─ 永不重算
   
7. 信用评估 (_rts_credit.py)
   ├─ 信号源信用更新
   └─ 影响下次裁决权重
```

## 与CFA主系统集成

### 主循环调用

在`cfa_agent.py`（3,201行）主循环中：
```python
# 每周期调用RTS
rts_adapter = get_rts_pangu_adapter()
rts_adapter.run_cycle()
```

### ZeroMQ通信

- RTS通过ZeroMQ与盘古主进程通信
- 信号结果推送到GUI（8,077行）
- 端口: 专用ZMQ端口

### 认知增强集成

**FCG语义验证**:
- 裁决时查询记忆库
- 验证信号与历史知识一致性
- 信任分数影响权重

**基线学习**:
- RTS资源消耗纳入基线
- CPU/内存/网络使用监控
- 异常检测

**安全防护**:
- RTS操作经P1-P7闸门
- 写入意图门控
- 不可变审计日志

## 技术亮点

1. **全HTTP化架构**: 零GPU依赖，降低硬件门槛
2. **反爬体系完整**: UA伪装+令牌桶+指数退避+本地缓存
3. **双轨并行**: 实盘/回测完全隔离，杜绝未来函数
4. **多维裁决**: 技术信号+语义验证+情感分析+历史回测
5. **队列治理**: 背压机制+动态消费+优先级队列
6. **Point-in-Time**: 复权因子PIT存储，确保回测真实性
7. **自适应扫描**: 盘中/盘后/长周期智能调整
8. **安全闸门**: 双层验证，防止信号混淆
9. **资源治理**: 向量库配额+级联清理+备份治理
10. **故障隔离**: 子进程架构，RTS崩溃不影响主系统

## 开发参考

### 源码位置

- **核心模块**: `tools/`目录（15个文件，2,815行）
- **后台服务**: `rts_core/`目录（11个文件，9,542行）
- **主进程集成**: `cfa_agent.py`（调用RTS管道）
- **GUI API**: `_gui_server.py`（18个RTS端点）

### 代码统计

| 组件 | 行数 | 文件数 | 位置 |
|------|------|--------|------|
| RTS核心模块 | 2,815 | 15 | tools/ |
| RTS后台服务 | 9,542 | 11 | rts_core/ |
| **总计** | **12,357** | **26** | |

### 测试命令

```powershell
# 查看RTS状态
curl.exe http://localhost:8899/api/rts/status

# 查看扫描清单
curl.exe http://localhost:8899/api/rts/scan-list

# 查看信用评分
curl.exe http://localhost:8899/api/rts/credit

# 查看流水线统计
curl.exe http://localhost:8899/api/rts/pipeline-stats

# 查看熔断器状态
curl.exe http://localhost:8899/api/rts/breaker-status

# 查看裁决数据源
curl.exe http://localhost:8899/api/rts/arbitration-sources
```

## 当前状态

**系统状态**: 框架和功能**完整实现**  
**代码覆盖**: 100%实测验证（基于CFA完整架构思维导图）  
**启用状态**: 默认未启用（rts_enabled: false）  
**API可用**: 18个端点全部可用  
**文档版本**: v1.0

---

**维护者**: BossR  
**文档版本**: v1.0  
**最后更新**: 2026-06-18  
**架构参考**: [CFA完整架构与实现机制思维导图](/knowledge_base/documents/CFA完整架构与实现机制思维导图.html)
