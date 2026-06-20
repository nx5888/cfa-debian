
# 教训：Pytdx全量接入 DataSourceAdapter 四个维度

> 时间：2026-06-18  
> 状态：已验证通过  
> 关联：`_rts_data_source_adapter.py` v3.0

---

## 现象

`_rts_data_source_adapter.py` 原来依赖 `_rts_source.py` → eastmoney API 获取市场数据。随着 eastmoney 域名永久失效（HTTP 404/TLS 超时），大盘趋势、基本面、资金流、板块轮动四个维度全部断路。

## 根因

eastmoney API 已被服务端永久废弃，无可修复前景。

## 修复

将 pytdx 作为 **primary source** 全量接入 DataSourceAdapter，覆盖 4 个维度：

| 维度 | pytdx API | 计算方式 |
|------|-----------|----------|
| 大盘趋势 | `get_index_bars` | 取SH(1:000001)/SZ(0:399001)/CY(0:399006)两根日线计算涨跌幅 |
| 基本面 | `get_finance_info` + `get_security_quotes` | 从财务数据计算PE/PB/ROE/利润率/EPS |
| 资金流 | `get_history_transaction_data` | 分笔成交 buyorsell=0（买）/1（卖）分类统计流入比 |
| 板块轮动 | `get_and_parse_block_info` + 批量 `get_security_quotes` | 行业/概念板块分组，取样5只计算板块平均涨跌 |

## 新增组件

### `_tdx_query(method_name, *args, **kwargs)` — 通用查询助手
- 自动从 `rts_core/tdx_servers.json` 加载所有服务器
- 遍历列表，连接成功则查询，失败自动切换下一台
- 查询完毕自动断开
- 已内置 `threading.Lock` + 缓存避免重复读配置

### `tdx_servers.json` 升级
- 原 50+ IP → **84 个服务器**
- 新增：长城国瑞、上证云、华泰证券(5地)、安信(10+)、广发(12)、国泰君安(20+)、国信、海通、华林等
- **10 个已验证可用**（60.191.117.167:7709 首选，43ms）
- 排序列：已验证靠前按延时升序，未验证排后

## 关键设计

1. **pytdx 连接池复用**：`_tdx_query` 每次查询独立连接/断开（TCP开销约 0.2s），简化了状态管理。如需更高吞吐，可改用全局连接池。

2. **Sina 降级保留**：大盘趋向和基本面仍有 Sina HTTP 备份（`hq.sinajs.cn`），但速度慢 ~5s，可靠性低于 pytdx。

3. **板块批量优化**：50只/批 `get_security_queries`，15个板块×5只=最多75只分批查，避免单次查询过大返回None。

4. **不变接口**：`fetch_market_trend()` / `fetch_fundamental(symbol)` / `fetch_moneyflow(symbol)` / `fetch_sector_rotation()` 签名不变，`DataProvider` 层零修改。

## 验证结果（8/8 通过）

```
market_trend: neutral (1.2s)  — SH+0.43% SZ-0.93% CY-2.01%
fundamental(600519): PE=5.58 PB=5.62 ROE=10.06% (0.6s)
moneyflow(000001): inflow_ratio=0.59 net=8860 (0.3s)
sector_rotation: divergent 6sectors avg=-0.98% (2.3s)
```

## M/H/P 三体连接架构（2026-06-18 17:50 实施）

根据元宝建议，将原有的"遍历连接"模型重构为 **M/H/P 三体架构**：

| 角色 | 说明 | 连接状态 | 当前实例 |
|------|------|----------|----------|
| **M (Main)** | 主连接，所有查询走此通道 | **持续在线**，TCP 保持 | `60.191.117.167:7709` |
| **H (Hot standby)** | 热备连接，心跳保持 | **持续在线**，30s 心跳 | `115.238.90.165:7709` |
| **P (Pool)** | 备选池，速度排序 | 不保持连接，300s 重排 | 82 台 |

**关键行为**：
- M 失效 → 自动 `promote(H→M)` + `promote(P[0]→H)`
- H 失效 → 自动 `promote(P[0]→H)`，心跳线程 30s 检测
- P 每 5 分钟 TCP 速度测试前 20 台，按延迟排序
- H 心跳：每 30s `get_security_quotes` 确认连接存活

**性能提升**：
- 消除 TCP 三次握手（~0.2s/次）
- 重复查询：200ms → **57ms**（3.5x）
- 大盘趋势：1200ms → **168ms**（7x）
- 基本面：600ms → **114ms**（5x）
- 资金流：300ms → **62ms**（5x）

**实现**：`TdxSessionManager` 单例类，全局 `_tdx_query()` API 不变（零修改 DataProvider 层）。

## 后续优化（外部元宝建议，已实施 2026-06-18 17:30）

### 优化 1：_tdx_query 黑名单机制（P1）
- 连续 3 次失败的服务器加入 300 秒黑名单，避免"遍历风暴"（死服务器反复 TCP 连接耗时）
- 10 个已验证 IP 在 `_TDX_BLACKLIST_WHITELIST` 中，永不进黑名单
- 成功后自动清除黑名单记录
- 验证：3 次失败后 True → 成功后 False → 白名单 5 次失败仍 False

### 优化 2：板块轮动混合采样（幸存者偏差修复）
- 原 `codes[:5]` 只有权重龙头 → 虚假强势
- 改为 **2 权重股 + 3 中位股**（len≥23 时取 `[20:23]`，len≥10 时取 `[mid:mid+3]`）
- 实测效果：趋势从"divergent"变为"convergent"，更真实反映板块整体热度

### 优化 3：资金流符号校准
- 添加 `RTS_MONEYFLOW_SIGN_REVERSE=1` 环境变量
- 某些券商版本的 buyorsell 标识（0=买/1=卖）可能相反
- 验证：反转前后 ratio 从 0.5893→0.4107（互补验证通过）

## 经验教训

1. **`get_security_quotes` 对非股票代码返回 None**：399xxx 指数代码不能用 `get_security_quotes` 查，需用 `get_index_bars`。板块数据中混有指数代码需过滤。

2. **批量查询上限 ~50 只**：超过此数量 `get_security_quotes` 可能返回 None。应分批 + `except: continue` 容错。

3. **`get_finance_info` 返回 OrderedDict 而非 list**：与 `get_security_quotes`（list[OrderedDict]）格式不同。注意区分处理和 `get()` 调用。

4. **板块 block.dat 383737 条数据**：遍历需 O(n)。建议后续增加缓存/定期刷新机制。

5. **pytdx TCP 连接耗时 ~0.2s/次**：批量查询比分次查询快 3-5x。板块多批次总耗时 2-3s 在当前场景可接受。

## 后续可优化

- 增加 `_tdx_query` 连接池复用模式（`with TdxSession() as api:`），减少 TCP 开销
- 板块数据增量更新（监听 block.dat 修改时间，非全量重解析）
- `get_company_info_content` 可读取公司公告等深度文本
- `get_security_bars` 历史K线可用于回测
