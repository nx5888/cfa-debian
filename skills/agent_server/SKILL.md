---
name: agent_server
description: "通用智能体框架 — 多行业插件支持。HTTP(8877) + WS(8878) + 插件自动发现"
---

# 通用智能体框架

## 架构

```
agent_server/
├── core.py                    ← 框架核心
├── industry/
│   └── interface.py           ← IndustryPlugin ABC（行业插件接口）
├── plugins/
│   ├── position_monitor.py    ← 证券持仓监控（stock）
│   └── ... (新行业插件加在这里)
├── data/
│   └── stock/                 ← 证券插件持久化数据
├── config.json                ← 全局配置
└── SKILL.md
```

## 行业插件接口

任何 `plugins/*.py` 中实现了 `IndustryPlugin` 的类都会被自动发现加载。

```python
from agent_server.industry.interface import IndustryPlugin, PluginError

class MyIndustry(IndustryPlugin):
    @property
    def name(self) -> str:              # 标识符 e.g. "energy"
    @property
    def display_name(self) -> str:      # 显示名 e.g. "能源监控"
    @property
    def description(self) -> str:       # 能力描述

    def init(self, config, data_dir, notify_func)  # 初始化
    def load(self)                      # 加载持久化数据
    def save(self)                      # 保存持久化数据
    
    def get_tools(self) -> List[Dict]   # 工具定义
    def get_state(self) -> Dict         # 状态快照
    def handle_action(self, action, params) -> dict  # 执行动作
    
    def on_monitor_cycle(self) 可选      # 监控周期回调
```

## 启动

```bash
# 默认配置启动
python -m agent_server

# 指定端口
set AGENT_HTTP_PORT=8877
set AGENT_WS_PORT=8878
python -m agent_server

# 指定 data_server
set DATA_SERVER=http://10.0.0.1:8765
python -m agent_server
```

## API

| 端点 | 方法 | 说明 |
|------|------|------|
| `/api/ai/tools` | GET | 聚合所有插件工具清单 |
| `/api/ai/state` | GET | 所有插件状态快照 |
| `/api/ai/action` | POST | 执行动作（`action: "stock.add_position"`） |
| `/health` | GET | 健康检查 |

动作路由格式：`<plugin_name>.<action_name>`

## 当前内置插件

### stock（证券持仓监控）
端口：HTTP 8877 / WS 8878 | 数据：`data/stock/`

| 动作 | 参数 |
|------|------|
| `stock.add_position` | symbol, name, buy_price, qty, [cost, stop_loss, take_profit] |
| `stock.remove_position` | symbol |
| `stock.update_position` | symbol, [cost, stop_loss, take_profit] |
| `stock.list_positions` | (无) |
| `stock.set_alert` | symbol, direction(up/down), price |
| `stock.remove_alert` | alert_id |
| `stock.list_alerts` | (无) |

## 配置说明

```json
{
  "http_port": 8877,
  "ws_port": 8878,
  "monitor_interval": 5,
  "data_dir": "data",
  "notification": {
    "type": "qwenpaw_channels_send",
    "channel": "qq",
    "target_session": "qq:xxx"
  },
  "data_server": "http://127.0.0.1:8765",
  "plugins": {
    "stock": {
      "enabled": true,
      "monitor_interval": 5
    }
  }
}
```

## 添加新行业插件

三步走：
1. 在 `agent_server/plugins/` 下新建 `.py` 文件
2. 实现 `IndustryPlugin` 接口（`name`, `get_tools()`, `handle_action()`, `on_monitor_cycle()`）
3. 在 `config.json` 的 `plugins` 中配置

框架自动发现，无需注册。
