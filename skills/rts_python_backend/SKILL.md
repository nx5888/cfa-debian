# RTS Python Backend - Python 后端 API、数据源、指标计算

> Python 数据服务器技能

## 启动方式

```bash
cd D:\workspace\RTS-reference\rts-monitor
python data_server.py
```

## 端口

- **HTTP**: `http://127.0.0.1:8765`

## 核心 API

### 行情与K线

| 端点 | 说明 |
|------|------|
| `/quotes` | 实时行情（多股票） |
| `/kline` | 历史K线 |
| `/intraday` | 分钟K线 |
| `/search` | 股票搜索 |

### 技术指标与信号

| 端点 | 说明 |
|------|------|
| `/indicators` | 技术指标+信号（单周期） |
| `/indicators_multi` | 多周期共振 |

### 选股

| 端点 | 说明 |
|------|------|
| `/screen` | 智能选股 |

### 资金流向

| 端点 | 说明 |
|------|------|
| `/moneyflow` | NeoData 资金流向 |

### 服务器管理

| 端点 | 说明 |
|------|------|
| `/tdx/servers` | 服务器列表 |
| `/tdx/switch` | 切换服务器 |
| `/tdx/scan` | 扫描服务器 |
| `/datasource` | 数据源切换 |

## 数据源架构

### 三层降级

1. **Pytdx**（主）: 直连券商TCP，84个内置IP
2. **TDXQuant**（补）: 通过通达信客户端DLL
3. **NeoData**（按需）: 资金流向

### 数据源配置

- 自动持久化到 `tdx_servers.json`
- 支持 pytdx / tdxquant / auto 三种模式

## 指标计算

- **文件**: `indicators.py`
- **函数**: `detect_signals(bars, params, period, ...)`
- **信号类型**: 交易信号（sig_type=signal）+ 状态标签（sig_type=state）

## 常见问题

### Q: 行情不刷新？
- 检查网络连接
- 尝试切换 Pytdx 服务器

### Q: TDXQuant 初始化失败？
- 检查 `D:\new_tdx_mock` 路径
- 确保通达信客户端已安装