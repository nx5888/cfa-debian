# CFA-RTS V7-Lite P1-P7 适配性验证报告

> **验证日期**: 2026-06-04 21:45
> **验证对象**: CFA-RTS_V7-Lite_全域数据加工厂_轻量化设计方案_CPU版
> **验证方法**: P1-P7 逐层对照实际代码

---

## P1: L1 数据源层

| 设计 | 实际 | 判定 |
|------|------|------|
| 通达信行情（已成熟，复用） | `tdx_pool.py`(748行) + `tdx_servers.json`(50+IP) + `data_server.py`(3007行) ← RTS已成熟 | ✅ 完全适配 |
| 新浪财经移至Phase 9 | 当前零代码 ← 设计已承认 | ✅ 无冲突 |
| 故障切换复用TDX连接池 | `tdx_connection_pool.py`(566行) 多IP自动切换 | ✅ 已就绪 |

## P2: L2 信息加工层

| 设计 | 实际 | 判定 |
|------|------|------|
| 情感分析 → DeepSeek/GLM API | `_qapi_config.py` + Chat2API 127.0.0.1:8080 已通 | ✅ API可用 |
| 向量化 → bge-small-zh CPU版 | ChromaDB自带embedding可用，需评估是否够用 | ⚠️ 需验证质量 |
| 数据清洗（纯CPU） | 零代码 ← 需从零写 | ⚠️ 设计已确认，待实现 |
| 缓存加速 | `_open_accel.py` 8089端口智能缓存已就绪 | ✅ 已就绪 |
| **零GPU依赖** | i5-1035G4无独显 ← 设计正确 | ✅ |

## P3: L3 信号生成层

| 设计 | 实际 | 判定 |
|------|------|------|
| RTS成熟模块直接复用 | `indicators.py`(2208行) 15+指标 + `data_server.py`(3007行) 实时行情 | ✅ 完全就绪 |
| stars/level/direction/memo/price | RTS输出格式完整，`risk_middleware.py`(317行) 冷却+熔断 | ✅ |
| RTS→CFA接口契约 | `rts_signal_receiver.py`已在CFA tools/内，ZMQ+HTTP双通道 | ✅ 已对接 |

## P4: L4 仲裁层

| 设计 | 实际 | 判定 |
|------|------|------|
| fusion_score * 0.55 | `signal_models.py` 有 `CFADecision` schema | ⚠️ Schema在，逻辑空 |
| fcg_semantic 关键词兜底 | `_fcg_engine.py` 全是 `time.sleep(0.5)` TODO | ⚠️ 骨架在，无逻辑 |
| history_win_rate ChromaDB检索 | ChromaDB 4554条向量可用 | ✅ 数据就绪 |
| news默认0.5中性值 | 设计正确——L2 API化后增强 | ✅ 策略合理 |
| 总延迟<100ms（不含API） | Python + ChromaDB检索可实现 | ✅ 可实现 |

## P5: L5 展示与推送

| 设计 | 实际 | 判定 |
|------|------|------|
| 企微推送优先 | `_wechat_approval.py` webhook已就绪 | ✅ |
| GUI TAB后置 | `agent.html` 占位符 `<div class="placeholder-box">` | ⚠️ 空壳待填 |

## P6: 基础设施

| 设计 | 实际 | 判定 |
|------|------|------|
| ChromaDB | `cnx_chroma.py`(965行) + `_chroma_concurrent.py` 并发管理 | ✅ |
| ZeroMQ | 4端口总线（REP/PUB/PULL/event bus） | ✅ |
| Windows任务计划 | `启动\CFA_Agent` 已注册 | ✅ |
| 不引入PG/Redis | 当前无PG/Redis ← 设计正确 | ✅ |
| 内存监控（替代GPU监控） | 设计文档已给出完整代码 ← 待实现 | ⚠️ |

## P7: 模型与API链

| 设计 | 实际 | 判定 |
|------|------|------|
| DeepSeek/GLM API情感分析 | Chat2API 127.0.0.1:8080 deepseek-v4-pro + GLM-5 已通 | ✅ |
| API缓存降延迟 | `_open_accel.py` 两级缓存（精确+模糊） | ✅ |
| 超时熔断 | 需实现（设计已有） | ⚠️ |
| 零本地大模型 | 当前无加载本地模型 ← 设计正确 | ✅ |

---

## 总结: 七层适配度矩阵

| 层 | 适配度 | 状态 | 风险 |
|----|--------|------|------|
| P1-L1 数据源 | 90% | 通达信已成熟 | 极低 |
| P2-L2 信息加工 | 40% | API可用，逻辑零 | 中（需全写） |
| P3-L3 信号生成 | 95% | 完全就绪 | 极低 |
| P4-L4 仲裁层 | 25% | Schema在，逻辑空 | 高（20天内的核心工作量） |
| P5-L5 展示 | 50% | 企微可通，GUI空壳 | 低 |
| P6-基础设施 | 85% | ChromaDB+ZMQ+TaskSch | 极低 |
| P7-模型链 | 70% | API可用，熔断待写 | 低 |

**整体适配度**: 65% — 硬件假设闭合，核心空缺在L4仲裁逻辑和L2实现。

## 与V7(Final)对比

| 维度 | V7 GPU版 | V7-Lite CPU版 |
|------|---------|---------------|
| 硬件匹配 | ❌ 致命错位 | ✅ 完全匹配 |
| GPU依赖 | ❌ 双模型3.5GB | ✅ 零 |
| 本地模型 | ❌ FinBERT+BGE-M3 | ✅ API替代 |
| 工期 | ❌ 32天（不现实）| ✅ 20天MVP可行 |
| 核心风险 | 🔴 无法启动 | 🟡 L4逻辑+熔断待写 |

## 实施建议

1. **Day 1-2**: 验证RTS→CFA接口契约（`rts_signal_receiver.py` ↔ `signal_models.py`）
2. **Day 3-8**: L4仲裁逻辑是20天计划的核心瓶颈，优先投入
3. **L2 API化前**: 先用 `_open_accel.py` 压测 DeepSeek API 延迟，确认<3秒可行
4. **内存监控**: 从V7-Lite设计文档直接复制代码，优先于L2
