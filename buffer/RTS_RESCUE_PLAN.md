# RTS 急救方案 — 外部方案 P1-P7 清洗适配

## 元宝方案 → P1-P7 适配

| 元宝建议 | P1 | P2 | P3 | P4 | 适配后决策 |
|:---------|:--:|:--:|:--:|:--:|:-----------|
| Eastmoney 标记 DEPRECATED 剔除 | ✅ | ✅ | ✅ | ✅ | **采纳**：移除失效域名 + 熔断器不再重试 |
| pytdx 扩展至资金流/板块 | ✅ | ✅ | ✅ | ✅ | **采纳**：扩展 DataSourceAdapter |
| 新浪扩展至其他维度 | ✅ | ✅ | ✅ | ✅ | **采纳**：实现通用的新浪 HTTP 抓取 |
| Half-Open 熔断器 | ✅ | ✅ | ✅ | ✅ | **采纳**：冷却后先探测再恢复 |
| 最低数据密度校验 | ✅ | ✅ | ✅ | ✅ | **采纳**：有效权重 < 0.7 → SUSPENDED |
| 前端有效权重进度条 | ✅ | ✅ | ✅ | ✅ | **采纳**：顶部新增 Data Density 进度条 |
| 情绪维度由 FCG 接管 | ⚠️ | — | — | — | **暂缓**：FCG 是独立子系统，耦合需评估 |

## 改动清单

### 1. `_rts_source.py` — Eastmoney 熔断器改为 Half-Open
- 冷却期后进入 half-open 状态
- half-open 只允许 1 次探测请求
- 探测成功 → closed；失败 → 重新冷却

### 2. `_rts_config.py` — Eastmoney 域名移除
- 从 `ANTI_CRAWL` 和相关域名列表中移除失效域名

### 3. `_rts_data_source_adapter.py` — pytdx + 新浪扩展
- 资金流维度增加 pytdx 备源
- 板块维度增加 pytdx 备源
- 新浪作为通用 HTTP 备源

### 4. `_rts_arbitration.py` — 最低数据密度校验
- 计算有效权重和
- 有效权重 < 0.7 → 输出 SUSPENDED
- 前端显示红色告警

### 5. `agent-quant.html` — 有效权重进度条
- 顶部新增 Data Density 进度条
- 6 维度状态颜色修正（废弃/熔断 → 灰色）
