# Pytdx 官方文档全量

> 来源：https://rainx.gitbooks.io/pytdx/content/  
> 下载合并时间：2026-06-18

---

## 目录

1. [概述](#1-概述)
2. [安装](#2-安装)
3. [接口列表](#3-接口列表)
4. [标准行情 pytdx.hq](#4-标准行情-pytdxhq)
5. [扩展行情 pytdx.exhq](#5-扩展行情-pytdxexhq)
6. [数据文件读取 pytdx.reader](#6-数据文件读取-pytdxreader)
7. [历史专业财务数据 pytdx.crawler](#7-历史专业财务数据-pytdxcrawler)
8. [交易相关 pytdx.trade](#8-交易相关-pytdxtrade)
9. [连接池 pytdx.pool（M/H/P 三体架构）](#9-连接池-pytdxpoolmhp-三体架构)
10. [命令行工具 hqget](#10-命令行工具-hqget)
11. [命令行工具 hqreader](#11-命令行工具-hqreader)
12. [FAQ：同花顺爬虫获取前后复权因子](#12-faq同花顺爬虫获取前后复权因子)
13. [FAQ：数据的批量完整下载](#13-faq数据的批量完整下载)
14. [FAQ：基金价格问题](#14-faq基金价格问题)

---

## 1. 概述

Pytdx 是一款纯Python语言开发的类似TradeX的行情数据接口的实现。

### 特点

- 纯python实现，无须引入动态连接库`.dll/.so`文件
- 支持`python2.7+`/`3.5+`，以及全平台`Windows/MacOS/Linux`
- 可以通过设置参数提供`线程安全`接口调用
- 实现`心跳包`机制,可以在长时间没有交互的情况下保持不断线
- (试验）支持多连接构成的连接池机制，和failover处理机制，保证稳定性。

### 接口模块

| 模块 | 用途 |
|------|------|
| `pytdx.hq` | 标准行情（股票、指数等） |
| `pytdx.exhq` | 扩展行情（外盘、期权、期货等） |
| `pytdx.reader` | 读取导出的K线数据文件 |
| `pytdx.crawler` | 历史专业财务数据的爬取和解析 |
| `pytdx.trade` | 交易接口（需额外TradeServer） |
| `pytdx.pool` | 连接池 + failover（M/H/P三体架构） |

---

## 2. 安装

```bash
pip install pytdx

# 升级到最新
pip install -U pytdx

# 安装github最新版
pip install git+https://github.com/rainx/pytdx.git

# 或从源码安装
git clone https://github.com/rainx/pytdx.git
cd pytdx
python setup.py install
```

---

## 3. 接口列表

pytdx 通过各子模块提供行情、数据文件读取等多种接口。

---

## 4. 标准行情 pytdx.hq

### 基本用法

```python
from pytdx.hq import TdxHq_API

api = TdxHq_API()

# 方式一：手动连接/断开
if api.connect('119.147.212.81', 7709):
    # ... 查询代码 ...
    api.disconnect()

# 方式二：with 语法（自动 disconnect）
with api.connect('119.147.212.81', 7709):
    # ... 查询代码 ...

# 转 pandas DataFrame
data = api.to_df(api.get_security_bars(9, 0, '000001', 0, 10))
```

### API 方法列表

#### (1) 获取股票行情 — `get_security_quotes`

获取**多**只股票的行情信息。传入列表，每个元素为 `(市场代码, 股票代码)` 元组。

```python
api.get_security_quotes([(0, '000001'), (1, '600300')])
```

> 注意：非股票品种代码（如可转债），获取的价格不是实际价格（可能×10）。TDX为了防止浮点数错误，报价在传输和存储时都保存为整数，然后根据品种进行处理。

#### (2) 获取K线 — `get_security_bars`

```python
api.get_security_bars(category, market, stockcode, start, count)
```

**category K线种类**：

| 值 | 含义 |
|----|------|
| 0 | 5分钟K线 |
| 1 | 15分钟K线 |
| 2 | 30分钟K线 |
| 3 | 1小时K线 |
| 4 | 日K线 |
| 5 | 周K线 |
| 6 | 月K线 |
| 7 | 1分钟 |
| 8 | 1分钟K线 |
| 9 | 日K线 |
| 10 | 季K线 |
| 11 | 年K线 |

- **market**: 0=深圳，1=上海
- **stockcode**: 证券代码
- **start**: 指定的范围开始位置
- **count**: 请求的K线数目，**最大值为 800**

示例：
```python
api.get_security_bars(9, 0, '000001', 4, 3)
```

#### (3) 获取市场股票数量 — `get_security_count`

```python
api.get_security_count(0)  # 0=深圳, 1=上海
```

#### (4) 获取股票列表 — `get_security_list`

```python
api.get_security_list(market, start)
# 如: api.get_security_list(1, 0)  # 上海市场，从0开始
```

返回包含 `code`, `volunit`, `decimal_point`(小数位数), `name`, `pre_close` 等字段。

#### (5) 获取指数K线 — `get_index_bars`

参数同 `get_security_bars`：

```python
api.get_index_bars(9, 1, '000001', 1, 2)
```

#### (6) 查询分时行情 — `get_minute_time_data`

```python
api.get_minute_time_data(1, '600300')  # 市场代码, 股票代码
```

#### (7) 查询历史分时行情 — `get_history_minute_time_data`

```python
api.get_history_minute_time_data(TDXParams.MARKET_SH, '600300', 20161209)
```

#### (8) 查询分笔成交 — `get_transaction_data`

```python
api.get_transaction_data(TDXParams.MARKET_SZ, '000001', 0, 30)
# 参数: 市场, 代码, 起始位置, 数量
```

#### (9) 查询历史分笔成交 — `get_history_transaction_data`

```python
api.get_history_transaction_data(TDXParams.MARKET_SZ, '000001', 0, 10, 20170209)
# 参数: 市场, 代码, 起始位置, 数量, 日期(YYYYMMDD)
```

#### (10) 查询公司信息目录 — `get_company_info_category`

```python
api.get_company_info_category(TDXParams.MARKET_SZ, '000001')
```

返回：文件名列表，包含 `name`, `filename`, `start`, `length`。

#### (11) 读取公司信息详情 — `get_company_info_content`

```python
api.get_company_info_content(0, '000001', '000001.txt', 0, 100)
# 参数: 市场, 代码, 文件名, 起始位置, 数量
# 起始位置和数量参考 get_company_info_category 的返回结果
```

#### (12) 读取除权除息信息 — `get_xdxr_info`

```python
api.get_xdxr_info(1, '600300')
```

#### (13) 读取财务信息 — `get_finance_info`

```python
api.get_finance_info(0, '000001')
```

返回字段包含：market, code, liutongguben(流通股本), zongguben(总股本), jingzichan(净资产), jinglirun(净利润), meigujingzichan(每股净资产), zhuyingshouru(主营收入), yingyelirun(营业利润) 等。

#### (14) 读取K线信息（简化版）— `get_k_data`

```python
get_k_data('000001', '2017-07-03', '2017-07-10')
```

#### (15) 读取板块信息 — `get_and_parse_block_info`

```python
api.get_and_parse_block_info("block.dat")
# 或使用预定义参数：
api.get_and_parse_block_info(TDXParams.BLOCK_SZ)
```

**板块文件参数**：

| 常量 | 文件 |
|------|------|
| `BLOCK_SZ` | block_zs.dat |
| `BLOCK_FG` | block_fg.dat |
| `BLOCK_GN` | block_gn.dat |
| `BLOCK_DEFAULT` | block.dat |

### 多线程支持

```python
api = TdxHq_API(multithread=True)
```

### 心跳包

```python
api = TdxHq_API(heartbeat=True)  # 自动打开 multithread=True
```

### 异常处理

```python
# 默认：失败返回 False/None
api = TdxHq_API(raise_exception=False)

# 失败抛出异常
api = TdxHq_API(raise_exception=True)  # TdxConnectionError / TdxFunctionCallError
```

### 重连机制

```python
api = TdxHq_API(auto_retry=True)
```

默认重试策略（4次，间隔递增）：

```python
class DefaultRetryStrategy(RetryStrategy):
    @classmethod
    def gen(cls):
        for time_interval in [0.1, 0.5, 1, 2]:
            yield time_interval
```

可自定义：

```python
class MyRetryStrategy(RetryStrategy):
    @classmethod
    def gen(cls):
        while True:
            yield 1

api.retry_strategy = MyRetryStrategy()
```

### 调试模式

```bash
TDX_DEBUG=1 hqget -f 1
```

### 行情服务器列表

```python
from pytdx.config.hosts import hq_hosts
# 返回列表，每项为 (名称, ip, port)
```

### 流量统计

```python
api.get_traffic_stats()
# 返回: first_pkg_send_time, recv_bytes_per_second, recv_pkg_bytes, ...
```

---

## 5. 扩展行情 pytdx.exhq

适用于外盘、期权、期货等。

```python
from pytdx.exhq import TdxExHq_API

api = TdxExHq_API()
if api.connect('61.152.107.141', 7727):
    # ... 查询代码 ...
    api.disconnect()

# with 语法
with api.connect('61.152.107.141', 7727):
    # some codes
```

### API 方法列表

#### (1) 获取市场代码 — `get_markets`

获取可用市场列表：

```python
api.get_markets()
api.to_df(api.get_markets())  # 转 DataFrame
```

返回示例：

| market | category | name | short_name |
|--------|----------|------|------------|
| 1 | 1 | 临时股 | TP |
| 4 | 12 | 郑州商品期权 | OZ |
| 27 | 5 | 香港指数 | FH |
| 28 | 3 | 郑州商品 | QZ |
| 31 | 2 | 香港主板 | KH |
| 47 | 3 | 股指期货 | CZ |
| 48 | 2 | 香港创业板 | KG |
| 62 | 5 | 中证指数 | ZZ |
| 71 | 2 | 港股通 | GH |

#### (2) 查询代码列表 — `get_instrument_info`

```python
api.get_instrument_info(0, 100)  # 起始位置, 数量
```

#### (3) 查询市场中商品数量 — `get_instrument_count`

```python
api.get_instrument_count()
```

#### (4) 查询五档行情 — `get_instrument_quote`

```python
api.get_instrument_quote(47, "IF1709")  # 市场ID, 证券代码
```

#### (5) 查询分时行情 — `get_minute_time_data`

```python
api.get_minute_time_data(47, "IF1709")
```

#### (6) 查询历史分时行情 — `get_history_minute_time_data`

```python
api.get_history_minute_time_data(31, "00020", 20170811)
# 市场ID, 证券代码, 日期(YYYYMMDD)
```

#### (7) 查询K线数据 — `get_instrument_bars`

```python
api.get_instrument_bars(TDXParams.KLINE_TYPE_DAILY, 8, "10000843", 0, 100)
# K线周期, 市场ID, 证券代码, 起始位置, 数量
```

#### (8) 查询分笔成交 — `get_transaction_data`

最多返回 1800 条记录。可指定 start 偏移量：

```python
api.get_transaction_data(31, "00020")
api.get_history_transaction_data(47, "IFL0", 20170810, start=1800)
```

#### (9) 查询历史分笔成交 — `get_history_transaction_data`

```python
api.get_history_transaction_data(31, "00020", 20170810)
# 市场ID, 证券代码, 日期(YYYYMMDD)
```

多线程/心跳包/异常处理 同标准行情。

---

## 6. 数据文件读取 pytdx.reader

### 读取日K线 — `TdxDailyBarReader`

```python
from pytdx.reader import TdxDailyBarReader, TdxFileNotFoundException
reader = TdxDailyBarReader()
df = reader.get_df("c:\\new_tdx\\vipdoc\\sz\\lday\\sz000001.day")
```

文件位置：
- `c:\new_tdx\vipdoc\sz\lday\` — 深圳日K线
- `c:\new_tdx\vipdoc\sh\lday\` — 上海日K线

### 读取扩展行情日线 — `TdxExHqDailyBarReader`

```python
from pytdx.reader import TdxExHqDailyBarReader
reader = TdxExHqDailyBarReader()
df = reader.get_df("/path/to/29#A1801.day")
```

### 读取分钟K线 — `TdxMinBarReader`

支持 `.1` / `.5` 后缀文件：

```python
from pytdx.reader import TdxMinBarReader
reader = TdxMinBarReader()
df = reader.get_df("sh000001.5")
```

支持 `.lc1` / `.lc5` 后缀文件：

```python
from pytdx.reader import TdxLCMinBarReader
reader = TdxLCMinBarReader()
df = reader.get_df("sz000001.lc5")
```

### 读取板块信息 — `BlockReader`

```python
from pytdx.reader import BlockReader, BlockReader_TYPE_GROUP

# 扁平格式
df = BlockReader().get_df("block_zs.dat")

# 分组格式（每组含 stock_count + code_list）
df2 = BlockReader().get_df("block_zs.dat", BlockReader_TYPE_GROUP)
```

### 读取自定义板块 — `CustomerBlockReader`

从通达信备份目录 `TdxBak_*/blocknew` 读取：

```python
from pytdx.reader import CustomerBlockReader
df = CustomerBlockReader().get_df('TdxBak_20171011/blocknew')
df = CustomerBlockReader().get_df('TdxBak_20171011/blocknew', BlockReader_TYPE_GROUP)
```

---

## 7. 历史专业财务数据 pytdx.crawler

### 获取财务数据列表 — `HistoryFinancialListCrawler`

```python
from pytdx.crawler.history_financial_crawler import HistoryFinancialListCrawler
crawler = HistoryFinancialListCrawler()
list_data = crawler.fetch_and_parse()
# 返回: filename, filesize, hash
```

### 获取财务数据内容 — `HistoryFinancialCrawler`

```python
from pytdx.crawler.history_financial_crawler import HistoryFinancialCrawler
datacrawler = HistoryFinancialCrawler()
result = datacrawler.fetch_and_parse(
    reporthook=demo_reporthook,
    filename='gpcw19971231.zip',
    path_to_download="/tmp/tmpfile.zip"
)
```

### 通过 Reader 读取本地财务数据

```python
from pytdx.reader import HistoryFinancialReader
print(HistoryFinancialReader().get_df('/tmp/tmpfile.zip'))
print(HistoryFinancialReader().get_df('/tmp/gpcw20170930.dat'))
```

参考：
- https://github.com/rainx/pytdx/issues/133
- [通达信专业财务函数文档](http://www.tdx.com.cn/products/helpfile/tdxw/chm/%E7%AC%AC%E4%B8%89%E7%AB%A0%20%20%20%E5%9F%BA%E7%A1%80%E5%8A%9F%E8%83%BD/3-3/3-3-2/3-3-2-15/3-3-2-15.html)
- [财务指标含义](https://github.com/QUANTAXIS/QUANTAXIS/blob/master/QUANTAXIS/QAData/financial_mean.py)

---

## 8. 交易相关 pytdx.trade

pytdx 本身不直接提供交易功能，通过调用 `trade.dll` 实现。需配合 [TdxTradeServer](https://github.com/rainx/TdxTradeServer) 使用。

```python
from pytdx.trade import TdxTradeApi

api = TdxTradeApi(
    endpoint="http://10.11.5.175:10092/api",
    enc_key=b"4f1cf3fec4c84c84",
    enc_iv=b"0c78abc083b011e7"
)
```

### API

| 方法 | 功能 |
|------|------|
| `ping()` | 检测连通性 |
| `logon(ip, port, version, yyb_id, account_id, trade_account, jy_password, tx_password)` | 登入 |
| `logoff(client_id)` | 登出 |
| `query_data(client_id, category)` | 查询信息 |
| `query_history_data(client_id, category, begin_date, end_date)` | 查询历史 |
| `send_order(client_id, category, price_type, gddm, zqdm, price, quantity)` | 创建订单 |
| `cancel_order(client_id, exchange_id, hth)` | 撤销订单 |
| `get_quote(client_id, code)` | 获取行情 |
| `repay(client_id, amount)` | 融资融券还款 |
| `get_active_clients()` | 获取登录账号列表 |

返回格式统一为 `{"success": true, "data": {...}}` 或 `{"success": false, "error": "..."}`。

---

## 9. 连接池 pytdx.pool（M/H/P 三体架构）

> **这是官方实现的 M/H/P 三体架构**，与我们实现的 `TdxSessionManager` 功能一致。

### 三体架构定义

连接池 API 适用于普通行情和扩展行情。基础逻辑：

- **M (Main)**: 一个正在进行通讯的主连接
- **H (Hot standby)**: 一个热备选连接，通过心跳包和备选服务器连接
- **P (Pool)**: 一组备选连接池，周期性重排顺序（根据连接速度），始终准备替换上面两个连接

### Failover 流程

当 M 的接口调用出现问题时：

1. H 转化为主连接 M，重发主连接的请求
2. 从 P 中选出最快的一个连接，重新成为 H，并通过心跳包维持连接
3. 原 M 回到 P

### 使用示例

```python
from pytdx.hq import TdxHq_API
from pytdx.pool.ippool import AvailableIPPool
from pytdx.config.hosts import hq_hosts
import random

# 获取随机 IP
ips = [(v[1], v[2]) for v in hq_hosts]
random.shuffle(ips)
ips5 = ips[:5]

# 创建 IP 池
ippool = AvailableIPPool(TdxHq_API, ips5)

# 选出 M, H
primary_ip, hot_backup_ip = ippool.sync_get_top_n(2)

# 创建连接池 API
api = TdxHqPool_API(TdxHq_API, ippool)

# connect 参数为 M, H 两组 (ip, port) 元组
with api.connect(primary_ip, hot_backup_ip):
    ret = api.get_xdxr_info(0, '000001')
```

---

## 10. 命令行工具 hqget

安装后直接使用 `hqget` 命令。

### 交互模式

```bash
hqget
# 选择服务器 → 选择功能 → 输入参数 → 获取结果
```

### 单命令模式

```bash
hqget -f 1  # -f/--function 选择功能

# 保存到文件
hqget -o all.csv -s 119.147.212.81:7709 -f 4

# 指定服务器
hqget -f 1 -s 119.147.212.81:7709
```

### 输出格式

默认 pandas DataFrame 格式。可用 `--no-df` 使用原始 OrderedDict 格式。

---

## 11. 命令行工具 hqreader

```bash
hqreader [OPTIONS] INPUT

Options:
  -o, --output TEXT        输出文件
  -d, --datatype TEXT      数据类型:
                              - daily       日K线
                              - ex_daily    扩展行情日线
                              - min         1分钟/5分钟线
                              - lc          lc1/lc5格式分钟线
                              - gbbq        股本变迁文件
                              - block       板块股票列表
                              - customblock 自定义板块列表
                              - history_financial/hf  历史财务数据

示例:
  hqreader -o dt.csv -d daily "c:\new_tdx\vipdoc\sz\lday\sz000001.day"
  hqreader -d hf -o data.csv /tmp/gpcw20170930.dat
```

---

## 12. FAQ：同花顺爬虫获取前后复权因子

通过同花顺 HTTP API 获取复权因子：

```python
import requests
import pandas as pd
import numpy as np

# 00 不复权 01前复权 02后复权
def get_k_data_year(code, year, if_fq):
    data_ = []
    url = 'http://d.10jqka.com.cn/v2/line/hs_%s/%s/%s.js' % (code, if_fq, year)
    for item in requests.get(url).text.split('\"')[3].split(';'):
        data_.append(item.split(','))
    return pd.DataFrame(data_, index=list(np.asarray(data_).T[0]),
                        columns=['date','open','high','low','close','volume','amount','factor'])

# 使用示例
print(get_k_data_year('000001', '2016', '01'))
```

---

## 13. FAQ：数据的批量完整下载

利用位置指针偏移获取完整数据（日线 8000 条覆盖全部历史）：

```python
from pytdx.hq import TdxHq_API
api = TdxHq_API()

with api.connect():
    data = []
    # 指针位置：0=今天, 7999=最远
    for i in range(10):
        data += api.get_security_bars(9, 0, '000001', (9 - i) * 800, 800)

print(api.to_df(data))
```

**原理**：`get_security_bars` 最多返回 800 条。通过偏移指针：
- i=0: start=7200, 获取 7200~7999
- i=1: start=6400, 获取 6400~7199
- ...
- i=9: start=0, 获取 0~799（最新）

---

## 14. FAQ：基金价格问题

基金/ETF 通过 `get_security_quotes`、`get_minute_time_data` 等接口返回的价格会放大 10 倍。

**原因**：TDX 数据存储时将价格保存为整数（根据小数位数），ETF/基金的小数位数为 3 位（普通股票为 2 位），导致价格显示差异。

**解决方案**：`get_security_list` 接口返回 `decimal_point` 字段，可用于价格校正：

```python
api.to_df(api.get_security_list(market=0, start=800))
# 返回包含 decimal_point 列（如 2 或 3）
```
