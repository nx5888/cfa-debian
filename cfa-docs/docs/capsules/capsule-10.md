# 认知胶囊 10：RTS Monitor 开发文档

> **源文件**: documents/RTS DEVELOP.md (1,000+ 行)
> **蒸馏时间**: 2026-06-01
> **用途**: 盘古了解 RTS 量化监控系统架构——信号管道、授权验证、风控引擎

---

## 一、技术栈

| 层 | 技术 | 用途 |
|---|------|------|
| 桌面 | Tauri 2.0 + WebView2 | 轻量桌面壳 |
| 前端 | React 19 + TypeScript + Vite | UI 组件 + K线图 |
| 图表 | TradingView Lightweight Charts | K线渲染 |
| 后端 | Python 3.12 + pytdx | 数据服务 (8765) |
| 底层 | Rust + reqwest | IPC + HTTP 代理 |

## 二、信号系统架构

### 数据流
```
pytdx (通达信协议) → K线数据 → 前复权 → 技术指标 (21个) → 买卖信号
    ↘ 多周期共振 (日/周/月/分时) → 星级评定 → 信号日志 → WebSocket 推送
```

### 信号分层
- **交易信号** (`sig_type=signal`, level≥2)：事件型，参与共振
- **状态标签** (`sig_type=state`, level≤1)：持续型，不参与共振

### 5 大信号维度
1. 趋势：MACD, MA, SAR, DMI
2. 动量：RSI, KDJ, CCI, WR
3. 量能：VOL, OBV, MONEYFLOW
4. 波动：BOLL
5. 共振：≥2 不同维度 + ≥2 不同周期

### 冷却三重防闪烁
- K线冷却：日/周/月，同方向 N 根K线内不重复
- 共振冷却：交易日级别，cooldown_same=5, cooldown_opp=3
- 信号日志去重：`{symbol}|{date}|{indicator}|{direction}|{period}`

### 收盘确认
K线收盘定生死，信号按 K 线日期范围过滤，防止未来函数干扰。

## 三、授权验证系统（Ed25519）

编译期决定验证策略，发布版不含运行时后门：
- `#[cfg(debug_assertions)]` 跳过（dev 版无限制）
- Release 全程验签，无文件跳过途径
- 失败走软失效（不 crash），按层切断数据

### 状态机
Trial → TrialExpired → Invalid(签名/指纹/过期) → **Cracked(时间回拨)**
- Proxy 层每条命令检查 AtomicBool 标记
- 行情可见但信号切断（Invalid/TrialExpired）
- 全部切断（Cracked）

### 设备指纹
wmic CPU + 硬盘序列号 + MAC → SHA-256

## 四、风控引擎（交易行为分析）

人工数据埋点机制（系统无内置交易模块）：
- 用户输入买入/卖出金额 → 自动计算盈亏
- 连续亏损 ≥2 次 → Caution(冷静)
- 当日回撤 ≥3% → Warning(预警)
- 连续亏损 ≥3 次或回撤 ≥5% → Locked(锁定)
- 7 档快捷标记：大盈+3% ~ 大亏-3%

## 五、API 端点（41 个）

Python 后端端口 8765，路由分发层 `routes.py`：
- 系统：health, time, log
- 行情：kline, intraday, quotes, moneyflow
- 指标：indicators, indicators_multi, resonance
- 搜索/筛选：search, screen
- TDX 服务器管理：servers, scan, ping
- 冷却配置：cooldown/bars
- 风控：record_trade, risk_status, reset_circuit_breaker
