# ⚙️ 基础配置 - CFA配置管理

## 功能说明

CFA系统的基础配置项，包括API密钥、端口、日志等核心参数。

## 配置项

- **API配置**: chat2api地址、端口、API Key
- **系统参数**: 日志级别、数据目录、缓存大小
- **网络设置**: 代理、超时时间、重试次数

## 对应源码

- **前端**: `dist/gui/config.html` (tab-basic区域)
- **后端**: `tools/_gui_server.py` (/api/config/basic)
