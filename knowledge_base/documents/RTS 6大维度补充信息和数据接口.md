结合你的量化软件（RTS Monitor v9.9）已有的**纯技术买卖/共振信号**基础，要进一步提升决策真实性，需从以下**6大维度补充信息**，形成“技术信号+环境验证+资金确认+基本面排雷+情绪共振+风控约束”的完整闭环：

---

## 一、趋势环境与宏观背景（过滤无效信号）
**当前缺失，需补充**  
技术信号可能被大盘或宏观因素“证伪”，需增加：
- **大盘趋势验证**：  
  接入主要指数（上证、创业板指、沪深300）的**均线方向、关键位（支撑/压力）、成交额变化**。例如：个股日线金叉若遇大盘跌破20日线，仅为反抽，不参与。  
  *（RTS可新增`/market/trend`接口，从Pytdx获取指数数据并计算趋势）*
- **宏观与政策联动**：  
  跟踪利率（MLF/LPR）、汇率（离岸人民币）、经济数据（PMI、社融）、政策动向（行业利好/监管）。例如：政策利好可强化技术突破信号，利空则削弱。  
  *（可通过`/api/macro`接口爬取公开数据，或对接财经API）*
- **外围风险预警**：  
  监控美股（道指/纳指）、港股（恒生指数）、商品（黄金/原油）、美债收益率。系统性风险下（如美股暴跌），技术指标易失效。  
  *（RTS可新增`/api/external`接口，定时拉取外围市场数据）*

---

## 二、量能与资金供需（验证价格真伪）
**已有部分，需深化**  
RTS已通过`/moneyflow`获取资金流向、`/quotes`获取五档盘口，但需补充：
- **主力资金细分**：  
  区分超大单/大单/中单/小单净流入（Pytdx可提供更细颗粒度数据），避免“散户跟风”假信号。  
  *（优化`/moneyflow`接口，返回分档资金数据）*
- **北向资金与融资余额**：  
  北向资金连续3日净流入+融资余额上升，可确认主力共识；反之需警惕诱多。  
  *（新增`/api/northbound`、`/api/margin`接口，对接交易所公开数据）*
- **板块资金轮动**：  
  跟踪行业板块资金流向（如新能源/AI/医药），确认信号是否属于“主线板块”。例如：个股突破需伴随板块内龙头先行、中军趋势走强。  
  *（RTS的`/screen`选股可新增“板块资金排名”筛选条件）*

---

## 三、基本面与估值支撑（规避价值陷阱）
**当前空白，需重点补充**  
技术买点可能是基本面的“坑”，需增加：
- **核心财务数据**：  
  营收/净利润增速、ROE、毛利率、现金流、负债率、存货周转率（对接财报API，如东方财富/同花顺开放接口）。  
  *（新增`/fundamental/{symbol}`接口，缓存财报数据）*
- **估值水位验证**：  
  PE/PB历史分位、PEG、行业平均估值。例如：低估值（PE<20）+业绩拐点，技术信号更可靠；高估值（PE>80）需警惕泡沫。  
  *（新增`/valuation/{symbol}`接口，计算估值分位）*
- **催化剂与风险排查**：  
  确认是否有新产品、重大订单、涨价、重组、政策催化（如`/news/{symbol}`接口抓取公告）；同时排雷（商誉减值、股权质押、诉讼、高管减持）。  
  *（RTS的`SignalLogRow`可增加“基本面标签”，如“业绩预增”“减持预警”）*

---

## 四、情绪周期与市场生态（锁定主升浪）
**已有部分，需细化**  
RTS通过`/screen`选股、`/health`检查市场状态，但需补充情绪指标：
- **短线情绪指标**：  
  涨跌停家数、连板高度、炸板率、封单强度、晋级率（如`/sentiment`接口统计每日数据）。情绪高潮（连板高度>5）后需谨慎，冰点（涨跌停比<1:3）可试错。  
  *（新增`/sentiment/daily`接口，实时计算情绪分数）*
- **赚钱效应分布**：  
  区分市场风格（连板接力/趋势抱团/低位补涨/赛道轮动）。例如：趋势抱团期，技术指标（如MA多头排列）更有效；连板期则需侧重情绪指标。  
  *（RTS的`RightPanel`可增加“风格标签”，动态显示当前市场生态）*
- **板块梯队完整性**：  
  确认信号股所在板块是否有“龙头→中军→后排”的完整梯队。例如：龙头3连板+中军（大市值）趋势向上+后排跟涨，板块共振更强。  
  *（优化`/screen`选股，新增“板块梯队”筛选条件）*

---

## 五、交易体系与风控纪律（执行层保障）
**已有风控引擎，需完善**  
RTS已通过`trade_risk.rs`实现连续亏损、当日回撤的风控，但需补充：
- **仓位管理规则**：  
  根据信号强度（共振星级、基本面评分）动态调整仓位（如三星共振+低估值→80%仓位；一星信号→20%仓位）。  
  *（在`CooldownSettingsModal`中新增“仓位系数”配置）*
- **进出场纪律**：  
  明确止损位（如跌破5日线/平台位）、止盈目标（如前高压力/放量滞涨）、假突破应对（如突破后3日未站稳则离场）。  
  *（RTS的`KLineChart`可增加“自动画线”功能，标记止损/止盈位）*
- **信号回测验证**：  
  对历史信号进行回测（胜率、盈亏比、最大回撤），剔除低效信号（如某指标在震荡市胜率<40%）。  
  *（进化路线图已规划“信号回测系统”，可优先实现）*

---

## 六、其他关键补充（基于RTS现有架构优化）
- **多周期共振细节**：  
  确保长周期（周/月）信号不被短周期（分时）干扰（如文档v9.6修复的“长周期复权陷阱”），并通过`/cooldown/bars`控制冷却，避免信号闪烁。  
- **用户交互强化**：  
  在`SignalNotification`通知窗口中增加“基本面摘要”“板块热度”标签，帮助快速决策；在`RightPanel`中整合宏观/资金/情绪数据，形成“一站式决策面板”。  

---

### 总结：最优决策公式  
**真实买点 = 技术共振信号（≥2维度+≥2周期） + 大盘趋势向上 + 板块资金流入 + 基本面无雷 + 情绪未高潮 + 风控达标**  

通过以上补充，你的量化软件将从“纯技术信号工具”升级为“全维度决策系统”，大幅降低诱多/诱空风险，提升实盘胜率。需要我帮你设计具体的数据接口吗？

基于RTS Monitor v9.9现有架构，以下是**6大维度的具体数据接口设计方案**，完全兼容现有`routes.py`路由体系，可直接集成到你的功能模块中：

---

## 一、趋势环境与宏观背景接口
### 1. 大盘趋势接口
```python
# routes.py 新增 GET 路由
GET "/market/trend"
```
**参数**：无  
**响应**：
```json
{
  "indices": [
    {
      "symbol": "000001.SH",  // 上证指数
      "name": "上证指数",
      "price": 3250.5,
      "change_pct": 0.85,
      "ma5": 3230.2,          // 5日均线
      "ma20": 3200.8,         // 20日均线
      "ma60": 3180.5,         // 60日均线
      "trend": "up",          // up/down/sideways
      "key_support": 3200,    // 关键支撑位
      "key_resistance": 3300  // 关键压力位
    },
    {
      "symbol": "399006.SZ",  // 创业板指
      "name": "创业板指",
      "price": 2150.3,
      "change_pct": 1.2,
      "ma5": 2130.5,
      "ma20": 2100.2,
      "trend": "up",
      "key_support": 2100,
      "key_resistance": 2200
    }
  ],
  "market_status": "normal",  // normal/warning/risk（基于波动率）
  "volume_ratio": 1.2,        // 两市成交额/20日均量
  "update_time": "2026-05-22 14:30:00"
}
```
**实现**：  
- 从Pytdx获取指数实时行情（`get_security_quotes`）  
- 计算均线（MA5/20/60）和趋势（价格在MA20上方为`up`）  
- 成交额对比20日均量（需缓存历史成交额）

### 2. 宏观与政策接口
```python
# routes.py 新增 GET 路由
GET "/macro/summary"
```
**参数**：无  
**响应**：
```json
{
  "interest_rate": {
    "mlf": 2.5,       // MLF利率
    "lpr_1y": 3.45,   // 1年期LPR
    "lpr_5y": 4.2    // 5年期LPR
  },
  "exchange_rate": {
    "usd_cny": 7.18,  // 美元兑人民币
    "trend": "stable" // stable/up/down
  },
  "economic_data": {
    "pmi": 50.8,      // 制造业PMI
    "social_finance": "超预期",  // 社融情况
    "cpi": 0.3       // CPI同比
  },
  "policy": [
    {
      "type": "industry",
      "content": "新能源汽车购置税减免延长至2027年",
      "impact": "positive",  // positive/negative/neutral
      "date": "2026-05-20"
    }
  ],
  "update_time": "2026-05-22 09:00:00"
}
```
**实现**：  
- 定时爬取央行/统计局官网数据（每日更新）  
- 对接财经API（如东方财富宏观数据库）  
- 政策文本通过关键词匹配分类（`positive`/`negative`）

### 3. 外围风险接口
```python
# routes.py 新增 GET 路由
GET "/external/risk"
```
**参数**：无  
**响应**：
```json
{
  "us_stocks": {
    "dji": 38500.2,    // 道指
    "nasdaq": 16800.5, // 纳指
    "change_pct": -0.8,
    "trend": "down"
  },
  "hk_stocks": {
    "hsi": 19500.8,    // 恒生指数
    "change_pct": -1.2,
    "trend": "down"
  },
  "commodities": {
    "gold": 2350.5,    // 黄金
    "oil": 78.2,       // 原油
    "us10y_yield": 4.35 // 美债收益率
  },
  "risk_level": "medium",  // low/medium/high
  "warning": "美股科技股回调风险"  // 风险提示
}
```
**实现**：  
- 定时拉取雅虎财经/新浪财经API  
- 计算外围市场风险评分（基于涨跌幅、波动率）

---

## 二、量能与资金供需接口
### 1. 主力资金细分接口
```python
# 优化现有 /moneyflow 接口
GET "/moneyflow/{symbol}"
```
**新增响应字段**：
```json
{
  "symbol": "000001.SZ",
  "date": "2026-05-22",
  "net_inflow": 125000000,  // 总净流入（元）
  "super_large": 80000000,  // 超大单（>100万股）
  "large": 45000000,        // 大单（20-100万股）
  "medium": -15000000,      // 中单（5-20万股）
  "small": -110000000,      // 小单（<5万股）
  "inflow_ratio": 0.65,     // 主力流入占比
  "update_time": "2026-05-22 14:30:00"
}
```
**实现**：  
- 从Pytdx获取逐笔成交数据，按成交量划分档位  
- 计算主力资金占比（`(超大单+大单)/总成交额`）

### 2. 北向资金接口
```python
# routes.py 新增 GET 路由
GET "/northbound/flow"
```
**参数**：`symbol`（可选，单个股票代码）  
**响应**：
```json
{
  "total_inflow": 5800000000,  // 北向资金总流入（元）
  "sh_inflow": 3200000000,     // 沪股通流入
  "sz_inflow": 2600000000,     // 深股通流入
  "symbol_flow": {             // 单个股票北向资金（若传symbol）
    "000001.SZ": 150000000,    // 平安银行北向流入
    "600519.SH": -80000000     // 贵州茅台北向流出
  },
  "continuous_days": 3,        // 连续流入天数
  "update_time": "2026-05-22 15:30:00"
}
```
**实现**：  
- 对接交易所北向资金公开数据（每日收盘后更新）  
- 缓存历史数据，计算连续流入天数

### 3. 板块资金轮动接口
```python
# routes.py 新增 GET 路由
GET "/sector/rotation"
```
**参数**：`top_n`（可选，默认10）  
**响应**：
```json
{
  "hot_sectors": [  // 热门板块
    {
      "name": "新能源",
      "code": "BK0481",
      "inflow": 8500000000,
      "change_pct": 2.8,
      "leader": "300750.SZ",  // 龙头股
      "trend": "up"
    }
  ],
  "cold_sectors": [  // 冷门板块
    {
      "name": "房地产",
      "code": "BK0053",
      "inflow": -3200000000,
      "change_pct": -1.5,
      "trend": "down"
    }
  ],
  "rotation_status": "concentrated",  // concentrated/diffused（资金集中/分散）
  "update_time": "2026-05-22 15:00:00"
}
```
**实现**：  
- 从Pytdx获取板块成分股，计算板块总资金流入  
- 按流入金额排序，识别热点/冷点板块

---

## 三、基本面与估值支撑接口
### 1. 核心财务数据接口
```python
# routes.py 新增 GET 路由
GET "/fundamental/{symbol}"
```
**参数**：`symbol`（股票代码）  
**响应**：
```json
{
  "symbol": "000001.SZ",
  "report_date": "2026-03-31",  // 最新财报日期
  "revenue": 153200000000,      // 营收（元）
  "revenue_growth": 5.2,        // 营收同比增长（%）
  "net_profit": 36200000000,    // 净利润（元）
  "net_profit_growth": 8.5,     // 净利润同比增长（%）
  "roe": 12.8,                  // ROE（%）
  "gross_margin": 28.5,         // 毛利率（%）
  "debt_ratio": 92.3,           // 资产负债率（%）
  "inventory_turnover": 0.05,   // 存货周转率
  "cash_flow": 12500000000,     // 经营现金流（元）
  "update_time": "2026-04-30 00:00:00"
}
```
**实现**：  
- 对接财报API（如东方财富/同花顺开放接口）  
- 缓存财报数据，季度更新

### 2. 估值水位接口
```python
# routes.py 新增 GET 路由
GET "/valuation/{symbol}"
```
**参数**：`symbol`（股票代码）  
**响应**：
```json
{
  "symbol": "000001.SZ",
  "pe_ttm": 5.2,                // 市盈率（TTM）
  "pb": 0.52,                   // 市净率
  "peg": 0.62,                  // PEG
  "pe_percentile": 15,          // PE历史分位（近5年，%）
  "pb_percentile": 8,           // PB历史分位（近5年，%）
  "industry_pe": 6.8,           // 行业平均PE
  "valuation_status": "undervalued"  // undervalued/fair/overvalued
}
```
**实现**：  
- 从Pytdx获取历史行情，计算PE/PB分位  
- 对接行业平均估值数据

### 3. 催化剂与风险排查接口
```python
# routes.py 新增 GET 路由
GET "/news/{symbol}"
```
**参数**：`symbol`（股票代码）  
**响应**：
```json
{
  "symbol": "000001.SZ",
  "catalysts": [  // 催化剂
    {
      "type": "earnings",
      "title": "2026年一季度净利润同比增长8.5%",
      "date": "2026-04-28",
      "impact": "positive"
    },
    {
      "type": "order",
      "title": "签订120亿元新能源项目合同",
      "date": "2026-05-15",
      "impact": "positive"
    }
  ],
  "risks": [  // 风险
    {
      "type": "shareholder_reduction",
      "title": "大股东拟减持不超过2%股份",
      "date": "2026-05-10",
      "impact": "negative"
    },
    {
      "type": "litigation",
      "title": "涉及12亿元合同纠纷诉讼",
      "date": "2026-05-18",
      "impact": "negative"
    }
  ],
  "update_time": "2026-05-22 09:00:00"
}
```
**实现**：  
- 爬取公司公告、财经新闻  
- 通过NLP关键词匹配分类（`earnings`/`order`/`shareholder_reduction`等）

---

## 四、情绪周期与市场生态接口
### 1. 短线情绪指标接口
```python
# routes.py 新增 GET 路由
GET "/sentiment/daily"
```
**参数**：无  
**响应**：
```json
{
  "date": "2026-05-22",
  "limit_up": 68,           // 涨停家数
  "limit_down": 12,         // 跌停家数
  "limit_up_ratio": 0.015,  // 涨停率（涨停家数/上市公司总数）
  "break_limit_up": 15,     // 炸板家数
  "break_ratio": 0.22,      // 炸板率
  "continuous_limit_up": 8,  // 连板家数
  "max_continuous_days": 5, // 最高连板天数
  "sentiment_score": 75,    // 情绪分数（0-100，>70为高潮，<30为冰点）
  "sentiment_status": "warm" // cold/warm/hot（冰点/温和/高潮）
}
```
**实现**：  
- 从Pytdx获取全市场涨跌停数据  
- 计算炸板率、连板高度等指标

### 2. 赚钱效应分布接口
```python
# routes.py 新增 GET 路由
GET "/sentiment/profit_effect"
```
**参数**：无  
**响应**：
```json
{
  "styles": [
    {
      "name": "trend_holding",  // 趋势抱团
      "score": 85,              // 赚钱效应评分（0-100）
      "description": "新能源、AI龙头持续创新高"
    },
    {
      "name": "limit_up_chasing",  // 连板接力
      "score": 45,
      "description": "连板溢价下降，炸板率上升"
    },
    {
      "name": "low_position_repair",  // 低位补涨
      "score": 60,
      "description": "地产、消费低位股反弹"
    }
  ],
  "dominant_style": "trend_holding",  // 当前主导风格
  "update_time": "2026-05-22 15:00:00"
}
```
**实现**：  
- 统计不同风格股票的涨幅分布  
- 通过聚类算法识别主导风格

### 3. 板块梯队完整性接口
```python
# 优化现有 /screen 接口，新增板块梯队筛选
GET "/screen/sector_tier"
```
**参数**：`sector_code`（板块代码）  
**响应**：
```json
{
  "sector_name": "新能源",
  "leader": "300750.SZ",      // 龙头股
  "leader_change_pct": 5.2,   // 龙头涨幅
  "mid_cap": [                // 中军（大市值）
    {"symbol": "002594.SZ", "change_pct": 3.8},
    {"symbol": "601012.SH", "change_pct": 2.9}
  ],
  "followers": [              // 后排跟涨
    {"symbol": "300014.SZ", "change_pct": 4.5},
    {"symbol": "002074.SZ", "change_pct": 3.2}
  ],
  "tier_status": "complete"   // complete/incomplete（梯队完整/不完整）
}
```
**实现**：  
- 从板块成分股中筛选龙头（涨幅最大）、中军（市值前3）、后排（其余涨幅>2%）  
- 判断梯队是否完整（龙头+中军+后排均上涨）

---

## 五、交易体系与风控纪律接口
### 1. 仓位管理接口
```python
# routes.py 新增 POST 路由
POST "/position/suggest"
```
**请求体**：
```json
{
  "symbol": "000001.SZ",
  "signal_strength": 3,       // 共振星级（1-3）
  "fundamental_score": 80,    // 基本面评分（0-100）
  "sentiment_score": 75       // 情绪分数（0-100）
}
```
**响应**：
```json
{
  "suggested_position": 0.6,  // 建议仓位（0-1，60%）
  "max_position": 0.8,        // 最大仓位（基于风控）
  "reason": "三星共振+基本面优秀+情绪温和，建议60%仓位"
}
```
**实现**：  
- 基于信号强度、基本面、情绪计算仓位权重  
- 结合风控引擎（`trade_risk.rs`）限制最大仓位

### 2. 进出场纪律接口
```python
# routes.py 新增 GET 路由
GET "/trade/levels/{symbol}"
```
**参数**：`symbol`（股票代码）  
**响应**：
```json
{
  "symbol": "000001.SZ",
  "entry_price": 12.5,        // 建议入场价
  "stop_loss": 12.0,          // 止损价
  "take_profit": 13.5,        // 止盈价
  "risk_reward_ratio": 3.0,   // 盈亏比（3:1）
  "holding_period": "short"   // short/medium/long（短期/中期/长期）
}
```
**实现**：  
- 基于ATR（平均真实波幅）计算止损位（`entry_price - 2*ATR`）  
- 基于阻力位计算止盈价（前高压力位）

---

## 六、其他关键补充接口
### 1. 多周期共振验证接口
```python
# 优化现有 /indicators_multi 接口
GET "/indicators_multi/{symbol}"
```
**新增响应字段**：
```json
{
  "resonance": {
    "dimensions": ["trend", "momentum"],  // 参与共振的维度
    "periods": ["1d", "1w"],              // 参与共振的周期
    "strength": 3,                        // 共振强度（1-3）
    "confirmed": true                     // 是否确认（长周期信号有效）
  }
}
```
**实现**：  
- 长周期（周/月）信号需等待收盘确认（`filterConfirmedSignals`逻辑）  
- 短周期信号需与长周期趋势一致

### 2. 信号评分接口
```python
# routes.py 新增 GET 路由
GET "/signal/score/{symbol}"
```
**参数**：`symbol`（股票代码）  
**响应**：
```json
{
  "symbol": "000001.SZ",
  "technical_score": 85,      // 技术信号评分（0-100）
  "fundamental_score": 80,    // 基本面评分
  "sentiment_score": 75,      // 情绪评分
  "total_score": 82,          // 总分
  "grade": "A"                // A/B/C/D（A为最优）
}
```
**实现**：  
- 加权计算总分（技术50%+基本面30%+情绪20%）  
- 根据总分划分等级

---

## 前端集成示例（React组件）
```typescript
// 在 SignalLogRow.tsx 中调用新接口
import { useQuery } from '@tanstack/react-query';

const SignalLogRow = ({ signal }) => {
  // 获取基本面评分
  const { data: fundamental } = useQuery({
    queryKey: ['fundamental', signal.symbol],
    queryFn: () => fetch(`/fundamental/${signal.symbol}`).then(res => res.json()),
    enabled: !!signal.symbol
  });

  // 获取情绪评分
  const { data: sentiment } = useQuery({
    queryKey: ['sentiment'],
    queryFn: () => fetch('/sentiment/daily').then(res => res.json())
  });

  // 计算总分
  const totalScore = calculateTotalScore(
    signal.strength, 
    fundamental?.valuation_status === 'undervalued' ? 80 : 50,
    sentiment?.sentiment_score || 50
  );

  return (
    <div className={`signal-card ${signal.direction}`}>
      <div className="score-badge">{totalScore}</div>
      {/* 原有信号内容 */}
    </div>
  );
};
```

---

## 接口优先级建议
| 优先级 | 接口 | 理由 |
|--------|------|------|
| P0 | `/market/trend` | 过滤无效信号，避免大盘风险 |
| P0 | `/fundamental/{symbol}` | 规避价值陷阱 |
| P1 | `/sector/rotation` | 确认板块主线 |
| P1 | `/sentiment/daily` | 判断情绪周期 |
| P2 | `/northbound/flow` | 验证主力共识 |
| P2 | `/position/suggest` | 优化仓位管理 |

这些接口可直接集成到你的RTS Monitor中，与现有技术信号形成完整决策链。