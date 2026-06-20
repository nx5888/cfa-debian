# RTS-monitor 项目开发文档

> 项目根：`D:\workspace\RTS-reference\rts-monitor`
> 数据后台：`data_server.py`（HTTP :8765）
> 智能体框架：`agent_server/`（HTTP :8877）
> 搜索缓存：`gen_search_cache.py` → `search_cache.json`

---

## 目录

1. [项目概览](#1-项目概览)
2. [数据后台 data_server.py](#2-数据后台-dataserverpy)
3. [搜索系统](#3-搜索系统)
4. [通用智能体框架](#4-通用智能体框架)
    - [4.1 架构总览](#41-架构总览)
    - [4.2 快速开始](#42-快速开始)
    - [4.3 行业插件接口](#43-行业插件接口)
    - [4.4 开发新行业插件](#44-开发新行业插件)
    - [4.5 框架协议](#45-框架协议)
    - [4.6 配置说明](#46-配置说明)
    - [4.7 部署与运维](#47-部署与运维)
    - [4.8 从旧版迁移](#48-从旧版迁移)
5. [依赖管理](#5-依赖管理)
6. [变更记录](#6-变更记录)

---

## 1. 项目概览

```
D:\workspace\RTS-reference\rts-monitor/
├── data_server.py                # 主数据服务器（行情/搜索/选股/指标）
├── gen_search_cache.py           # 搜索缓存种子生成器
├── search_cache.json             # 全量 A 股搜索缓存（13244 条，含拼音）
├── indicators.py                 # 技术指标计算
├── tdx_servers.json              # Pytdx 服务器列表
│
├── agent_server/                 # 通用智能体框架
│   ├── __main__.py               # 入口：python -m agent_server
│   ├── core.py                   # HTTP/WS 服务、插件加载
│   ├── config.json               # 框架配置
│   ├── DEVELOP.md                # ← 本文档
│   ├── SKILL.md                  # 使用文档
│   ├── industry/interface.py     # IndustryPlugin ABC
│   ├── plugins/position_monitor.py  # 持仓监控插件
│   └── data/stock/               # 运行时数据
│
├── memory/                       # 项目级记忆（日常日志/TASK）
│   ├── TASK.md
│   └── YYYY-MM-DD.md
│
└── thirdparty_libs/              # 第三方库（pytdx 等）
    └── pytdx/
```

### 端口分配

| 服务 | 端口 | 启动方式 |
|------|------|---------|
| 数据后台 (data_server) | 8765 | `python data_server.py` |
| 智能体框架 (agent_server) | 8877 / 8878 (WS) | `python -m agent_server` |

### 核心依赖

| 依赖 | 用途 | 安装位置 |
|------|------|---------|
| `pytdx` | 通达信行情协议 | `thirdparty_libs/pytdx` |
| `pypinyin` | 拼音首字母搜索 | `D:\Python312\Lib\site-packages\` |

---

## 2. 数据后台 data_server.py

> 位置：`data_server.py`
> 端口：8765（HTTP）
> 启动：`python data_server.py`

### API 概览

| 端点 | 方法 | 说明 |
|------|------|------|
| `/quotes` | GET | 实时行情（多股票） |
| `/kline` | GET | 历史K线 |
| `/intraday` | GET | 分钟K线 |
| `/search` | GET | **股票搜索（拼音+评分）** |
| `/screen` | GET | 智能选股 |
| `/indicators` | GET | 技术指标+信号 |
| `/indicators_multi` | GET | 多周期共振 |
| `/moneyflow` | GET | 资金流向 |
| `/tdx/servers` | GET | 服务器列表 |
| `/tdx/switch` | POST | 切换服务器 |
| `/tdx/scan` | POST | 扫描服务器 |

### 数据源架构（三层降级）

1. **Pytdx**（主）：直连券商TCP，84个内置IP
2. **TDXQuant**（补）：通过通达信客户端DLL
3. **NeoData**（按需）：资金流向

---

## 3. 搜索系统

### 3.1 search_cache.json

全量 A 股搜索缓存，13244 条，每条约 4 元素：

```json
["sz000001", "平安银行", 0, "PAYH"]
```

| 字段 | 类型 | 说明 |
|------|------|------|
| `[0]` | str | 内部 symbol（`sz`/`sh` + 6位代码） |
| `[1]` | str | 股票名称 |
| `[2]` | int | TDX 市场编号（0=深交所/北交所，1=上交所） |
| `[3]` | str | **拼音首字母**（大写，如 `PAYH`） |

**构建方式**：
- `gen_search_cache.py`：种子生成器，独立运行
- `data_server.py` `_build_cache_async()`：后台异步构建，首次搜索触发，持久化到磁盘

**去重**：`set()` 符号集合，防止 pytdx 跨页重复。

### 3.2 api_search() — 拼音搜索 + 评分排行

**函数位置**：`data_server.py` `def api_search(keyword, limit=20)`

**搜索范围**：
1. **Watchlist**（扫描列表）：优先匹配，支持拼音实时计算（+50 权重）
2. **全量缓存**：13244 条，含拼音首字母索引
3. **后台构建**：首次搜索触发，不阻塞

**评分排序**：

| 匹配类型 | 分数 | 示例 |
|---------|------|------|
| 代码精确 | 1000 | `000001`→平安银行 |
| 代码无前缀 | 950 | `600519`→贵州茅台 |
| 名称精确 | 900 | `平安银行`→平安银行 |
| **拼音精确** | **850** | `PAYH`→平安银行 |
| 代码前缀 | 800 | `600`→所有沪市A股 |
| 名称前缀 | 700 | `招商`→招商银行/招商港口等 |
| **拼音前缀** | **650** | `ZS`→中山公用/中色股份等 |
| 代码子串 | 500 | `000`→所有000开头股票 |
| 名称子串 | 400 | `平安`→平安银行/平安电工 |
| **拼音子串** | **350** | `YH`→平安银行(pAYh)等 |

**Watchlist 额外权重**：所有以上分数 +50。

### 3.3 搜索结果格式

```json
[
  {"symbol": "sz000001", "name": "平安银行", "market": "watchlist"},
  {"symbol": "sz001359", "name": "平安电工", "market": "tdx"}
]
```

### 3.4 pypinyin 部署

| Python 环境 | 状态 | 验证 |
|------------|------|------|
| D:\\Python312 | ✅ 已安装 | `from pypinyin import lazy_pinyin, Style` |
| deps_tools/\_site/ | ✅ 已拷贝 | 同上 |

### 3.5 配置开关

```python
_HAS_PINYIN = True   # False → 降级为纯子串匹配
```

---

## 4. 通用智能体框架

> 位置：`agent_server/`
> 框架核心：`core.py` + `industry/interface.py`
> 插件目录：`plugins/`
> 启动：`python -m agent_server`

### 4.1 架构总览

```
                    ┌───────────────┐
                    │   HTTP 8877    │  Tauri AI Tools 协议
                    │  /tools        │  GET  → 工具清单
                    │  /state        │  GET  → 状态快照
                    │  /action       │  POST → 执行操作
                    │  /health       │  GET  → 健康检查
                    └───────┬───────┘
                            │
                    ┌───────┴───────┐
                    │    core.py     │  ← 框架核心
                    │  插件加载/路由  │     自动扫描 plugins/*.py
                    │   WS 广播      │     后台监控线程调度
                    │   通知分发      │     qwenpaw / log
                    └───────┬───────┘
                            │
              ┌─────────────┼─────────────┐
              │             │             │
     ┌────────┴───┐ ┌──────┴──────┐ ┌────┴────┐
     │ stock      │ │ realestate  │ │ energy  │  ← 行业插件
     │ 持仓监控    │ │ (预留)      │ │ (预留)   │    自动发现
     └────────────┘ └─────────────┘ └─────────┘
              │
     ┌────────┴────────┐
     │ data/stock/      │  ← 各插件独立数据目录
     │ positions.json   │    data/<plugin_name>/
     │ alerts.json      │
     └─────────────────┘
```

### 设计原则

- **纯 Python 标准库**：零外部依赖，`pip install` 都不需要
- **行业隔离**：每个插件独立数据目录、独立状态、独立监控周期
- **插件即文件**：在 `plugins/` 下新建一个 `.py` 文件实现 `IndustryPlugin` 即完成注册
- **Tauri AI Tools 协议**：所有能力通过 `/api/ai/tools` 发现，主系统（QwenPaw/其他Agent）无需硬编码

### 文件说明

| 文件 | 职责 | 通用/项目特有 |
|------|------|:----------:|
| `__main__.py` | 启动入口 `python -m agent_server` | 通用 |
| `core.py` | HTTP/WS 服务、插件加载、通知分发、监控调度 | 通用 |
| `industry/interface.py` | `IndustryPlugin` ABC 抽象基类 | 通用 |
| `plugins/position_monitor.py` | 证券持仓监控（stock 行业） | 项目特有 |
| `config.json` | 全局配置 | 项目特有 |
| `data/` | 运行时持久化数据（.gitignore） | 运行时 |
| `SKILL.md` | 使用文档（面向用户/Agent） | 通用+项目 |

---

## 2. 快速开始

```bash
# 开发环境启动
cd D:\workspace\RTS-reference\rts-monitor
python -m agent_server

# 指定 data_server 地址（rts 行情后端）
set DATA_SERVER=http://127.0.0.1:8765
python -m agent_server

# 指定端口
set AGENT_HTTP_PORT=8877
set AGENT_WS_PORT=8878
python -m agent_server
```

启动后验证：

```bash
curl http://127.0.0.1:8877/health
# → {"status":"ok","plugins":["stock"],"uptime":...}

curl http://127.0.0.1:8877/api/ai/tools
# → {"agent":"agent_server","tools":[...7个工具...]}

curl -X POST http://127.0.0.1:8877/api/ai/action \
  -H "Content-Type: application/json" \
  -d '{"action":"stock.list_positions","params":{}}'
# → {"success":true,"data":[...]}
```

---

## 3. 行业插件接口

通过 `agent_server.industry.interface.IndustryPlugin` 抽象基类定义。

### 元信息

```python
class MyPlugin(IndustryPlugin):
    @property
    def name(self) -> str:
        """行业标识符，用于路由和目录命名"""
        return "my_industry"

    @property
    def display_name(self) -> str:
        """人类可读的名称"""
        return "我的行业"

    @property
    def description(self) -> str:
        """工具描述"""
        return "XX行业监控 — 功能说明"
```

### 生命周期

```python
def init(self, config: dict, data_dir: str, notify_func: Callable)
    """初始化：框架传入配置、数据目录、通知函数"""
    # config: config.json 中 plugins.<name> 下的专属配置
    # data_dir: data/<name>/ 目录（已创建）
    # notify_func: self._notify("消息") 推送通知

def load(self) -> None:
    """从 data_dir 加载持久化数据（启动时框架调用）"""
    # 读取 data/my_industry/xxx.json

def save(self) -> None:
    """持久化数据到 data_dir（框架退出时调用）"""
    # 写入 data/my_industry/xxx.json
```

### Tauri AI Tools 协议

```python
def get_tools(self) -> List[Dict]:
    """返回工具定义列表"""
    return [
        {
            "type": "backend",
            "name": "my_industry.do_something",
            "description": "执行某项操作",
            "params": {
                "param1": {"type": "string", "required": True, "desc": "参数说明"},
                "param2": {"type": "number", "required": False, "desc": "可选参数"},
            },
        },
    ]

def get_state(self) -> Dict:
    """返回当前运行状态"""
    return {"status": "running", "count": 42}

def handle_action(self, action: str, params: dict) -> dict:
    """执行动作

    action 已去掉前缀（如 "add_position" 而非 "stock.add_position"）
    框架已根据 action 前缀路由到对应插件

    Returns:
        {"success": True, "data": ...} 或
        {"success": False, "error": "错误信息"}
    """
    if action == "do_something":
        return {"success": True, "data": self._do_something(params)}
    raise PluginError(f"unknown action: {action}")
```

### 监控周期

```python
def on_monitor_cycle(self) -> Optional[Dict[str, Any]]:
    """后台监控周期回调（默认 5s 一次）

    Returns:
        dict  → WS 广播给所有客户端
        None  → 跳过本次广播
    """
    # 在此处执行周期性任务：拉数据、检查条件、发通知
    result = self._check_something()
    if result:
        self._notify("条件触发！")
    return {"my_data": result}
```

### 错误处理

```python
from agent_server.industry.interface import PluginError

# handle_action 中抛出 PluginError → 框架自动返回 400
raise PluginError("参数无效：xxx")
```

---

## 4. 开发新行业插件

### 四步走

**第一步：在 `plugins/` 下新建文件**

位置：`agent_server/plugins/my_industry.py`

**第二步：实现 IndustryPlugin**

```python
from typing import Any, Callable, Dict, List, Optional
from agent_server.industry.interface import IndustryPlugin, PluginError

class MyIndustry(IndustryPlugin):
    @property
    def name(self) -> str:
        return "my_industry"

    @property
    def display_name(self) -> str:
        return "我的行业"

    @property
    def description(self) -> str:
        return "XX行业监控系统"

    # ……实现全部抽象方法……
```

**第三步：在 config.json 注册配置**

```json
{
  "plugins": {
    "my_industry": {
      "enabled": true,
      "monitor_interval": 5
    }
  }
}
```

**第四步：启动验证**

```bash
python -m agent_server
# 启动日志应看到：
# [插件] 已加载: 我的行业 (my_industry)
```

### 插件开发模板

```python
#!/usr/bin/env python3
"""plugins/my_industry.py — 新行业插件模板"""

import json
import os
import time
from typing import Any, Callable, Dict, List, Optional
from agent_server.industry.interface import IndustryPlugin, PluginError


class MyIndustry(IndustryPlugin):
    """XX行业监控"""

    @property
    def name(self) -> str:
        return "my_industry"

    @property
    def display_name(self) -> str:
        return "我的行业"

    @property
    def description(self) -> str:
        return "XX行业监控 — 功能说明"

    def __init__(self):
        super().__init__()
        self._config: dict = {}
        self._data_dir: str = ""
        self._notify: Callable = lambda msg: None
        self._data: List[Dict] = []

    def init(self, config: dict, data_dir: str, notify_func: Callable[[str], None]) -> None:
        self._config = config
        self._data_dir = data_dir
        self._notify = notify_func

    def load(self) -> None:
        path = os.path.join(self._data_dir, "data.json")
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                self._data = json.load(f)

    def save(self) -> None:
        path = os.path.join(self._data_dir, "data.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(self._data, f, ensure_ascii=False, indent=2)

    def get_tools(self) -> List[Dict]:
        return [
            {
                "type": "backend",
                "name": "my_industry.list_items",
                "description": "列出所有项目",
                "params": {},
            },
        ]

    def get_state(self) -> Dict:
        return {"count": len(self._data)}

    def handle_action(self, action: str, params: dict) -> dict:
        if action == "list_items":
            return {"success": True, "data": self._data}
        raise PluginError(f"unknown action: {action}")

    def on_monitor_cycle(self) -> Optional[Dict[str, Any]]:
        # 周期性任务逻辑
        return None
```

### 数据持久化约定

- 每个插件的数据放在 `data/<plugin_name>/` 下
- 文件名自定，建议用 `data.json`、`config.json` 等
- 框架在退出时调用 `save()`，插件应在此方法中保存所有状态
- 框架在启动时调用 `load()`，插件应在此方法中恢复所有状态

---

## 5. 框架协议

### HTTP 端点

| 路径 | 方法 | 说明 |
|------|------|------|
| `/api/ai/tools` | GET | 聚合所有插件的工具清单 |
| `/api/ai/state` | GET | 聚合所有插件的状态快照 |
| `/api/ai/action` | POST | 执行操作（路由到对应插件） |
| `/health` | GET | 健康检查 |

### 动作路由

动作命名格式：`<plugin_name>.<action_name>`

例如 `stock.add_position`：
1. 框架解析前缀 `stock` → 找到 `StockPositionMonitor` 插件
2. 调用 `handle_action("add_position", params)`
3. 插件内部根据 `action` 分发到具体方法

### WebSocket 协议

**连接**：`ws://<host>:8878`

**消息格式**：
```json
{
  "type": "monitor",
  "plugin": "stock",
  "data": { ... }
}
```

**触发时机**：每个插件的 `on_monitor_cycle()` 返回非 None 时自动广播。

### 通知接口

框架通过 `notify_func` 回调将通知发送给插件。
配置支持两种模式：

```json
{
  "notification": {
    "type": "qwenpaw_channels_send",
    "channel": "qq",
    "target_session": "qq:xxx"
  }
}
```

或日志模式：

```json
{
  "notification": {
    "type": "log",
    "log_file": "notifications.log"
  }
}
```

插件内调用方式：`self._notify("告警消息内容")`

---

## 6. 配置说明

`config.json` 全文：

```json
{
  "agent_id": "agent_server",
  "description": "通用智能体框架 — 多行业插件支持",

  "http_port": 8877,
  "ws_port": 8878,
  "monitor_interval": 5,

  "data_dir": "data",

  "notification": {
    "type": "qwenpaw_channels_send",
    "channel": "qq",
    "target_user": "76DD826E686B3DF8989D65390DD11F8A",
    "target_session": "qq:76DD826E686B3DF8989D65390DD11F8A",
    "agent_id": "agent_server"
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

### 环境变量覆盖

| 环境变量 | 覆盖配置项 |
|---------|-----------|
| `AGENT_HTTP_PORT` | `http_port` |
| `AGENT_WS_PORT` | `ws_port` |
| `AGENT_DATA_DIR` | `data_dir` |
| `DATA_SERVER` | `data_server` |
| `AGENT_CONFIG` | 配置文件路径（默认 `config.json`） |

### 插件级别配置

每个插件在 `plugins.<name>` 下可定义：
- `enabled`: `true` / `false`
- `monitor_interval`: 监控周期秒数（默认为框架级 `monitor_interval`）
- 其他自定义参数（插件自行解析）

---

## 7. 部署与运维

### 启动方式

```bash
# 开发
python -m agent_server

# 后台运行（Windows）
start /B python -m agent_server > agent.log 2>&1

# 后台运行（Linux/macOS）
nohup python -m agent_server > agent.log 2>&1 &
```

### systemd 服务（Linux）

```ini
[Unit]
Description=Agent Server
After=network.target

[Service]
ExecStart=/usr/bin/python3 -m agent_server
WorkingDirectory=/path/to/project
Environment=DATA_SERVER=http://127.0.0.1:8765
Restart=always
User=debian

[Install]
WantedBy=multi-user.target
```

### 日志

框架使用 `print()` 输出日志到 stdout。重定向到文件即可。

### 健康检查

```bash
# 定时健康检查
curl http://127.0.0.1:8877/health
# 返回 {"status":"ok","plugins":["stock"],"uptime":12345.67}
```

### 数据安全

- `data/` 目录包含运行时持久化数据，建议定期备份
- `data/` 应加入 `.gitignore`
- 配置文件中可能包含通知渠道的用户标识，注意保密

---

## 8. 从旧版迁移

旧版 `rts_agent_server.py`（仍在项目根目录，但已标记为 `DEPRECATED`）是单体文件，现已被拆分为：

| 旧版（单体） | 新版（框架+插件） |
|-------------|----------------|
| `rts_agent_server.py` 全部逻辑 | `core.py` 框架 + `plugins/position_monitor.py` 插件 |
| 硬编码 `AGENT_ID = "position_monitor"` | `config.json` 中配置 `agent_id` |
| 硬编码 QQ 频道通知 | `config.json` 中配置 `notification` |
| 数据文件 `agent_positions.json` / `agent_alerts.json` | `data/stock/positions.json` / `data/stock/alerts.json` |
| 无法复用做其他监控 | `plugins/*.py` 即新行业 |

### 数据迁移

旧版数据文件（`agent_positions.json` / `agent_alerts.json`）需要手动复制到 `data/stock/` 目录：

```bash
copy agent_positions.json agent_server\data\stock\positions.json
copy agent_alerts.json agent_server\data\stock\alerts.json
```

然后启动新版验证：

```bash
curl http://127.0.0.1:8877/api/ai/action \
  -H "Content-Type: application/json" \
  -d '{"action":"stock.list_positions","params":{}}'
```

---

## 9. CFA 认知织物集成

> CFA（Cognition Fabric Architecture）是中央记忆系统，位于 `_memory/`。
> 监工系统（agent_server）与 CFA 是两个正交的系统，但可以集成使用。

### 当前状态

- **CFA**：`D:\workspace\_memory\` — 独立于项目目录，跨项目共享
- **agent_server**：`D:\workspace\RTS-reference\rts-monitor\agent_server\` — 项目本地

两者目前通过**手动触发**关联：
- Agent 会话根据 AGENTS.md 检索链，在回答问题前自动查询 CFA
- agent_server 本身不直接依赖 CFA

### 可能的集成点

1. **记忆增强**：agent_server 的监控周期结果可写入 CFA daily log
2. **决策引用**：agent_server 的告警触发可查询 CFA 历史决策
3. **工具扩展**：注册 `cfa.query` 工具到 agent_server 的 Tauri AI Tools

### 环境变量

agent_server 如需引用 CFA 依赖（如 chromadb），可使用 `deps_tools`：

```python
import sys, os
# CFA 依赖自举
sys.path.insert(0, r'D:\workspace\_memory\deps_tools\_site')
```

---

## 附录

### 完整的 IndustryPlugin 接口签名

```python
class IndustryPlugin(ABC):
    # 元信息
    @property
    def name(self) -> str: ...
    @property
    def display_name(self) -> str: ...
    @property
    def description(self) -> str: ...

    # 生命周期
    def init(self, config: dict, data_dir: str, notify_func: Callable[[str], None]) -> None: ...
    def load(self) -> None: ...
    def save(self) -> None: ...

    # Tauri AI Tools
    def get_tools(self) -> List[Dict]: ...
    def get_state(self) -> Dict: ...
    def handle_action(self, action: str, params: dict) -> dict: ...

    # 可选
    def on_monitor_cycle(self) -> Optional[Dict[str, Any]]: ...
```

### 文件清单

```
agent_server/
├── __init__.py
├── __main__.py                  # 入口
├── DEVELOP.md                   # ← 本文档
├── SKILL.md                     # 使用文档
├── core.py                      # 框架核心
├── config.json                  # 配置
├── industry/
│   ├── __init__.py
│   └── interface.py             # ABC 接口
├── plugins/
│   ├── __init__.py
│   └── position_monitor.py      # 证券持仓监控
└── data/
    └── stock/
        ├── positions.json
        └── alerts.json
```
