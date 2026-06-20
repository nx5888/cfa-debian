# CFA配置外部化迁移指南

## 概述

CFA系统已完成配置外部化改造，所有硬编码配置集中到 `config/settings.json`。

## 配置文件位置

```
_memory_/
├── config/
│   ├── settings.json          # 统一配置文件（新增）
│   ├── wild_architect.json    # 野生架构师配置
│   └── backup_path.json       # 备份路径配置（可选）
```

## 迁移内容

### 1. Agent配置

**之前（agent_worker.py硬编码）**：
```python
TARGET_AGENT_ID = os.environ.get("QWENPAW_AGENT_ID", "rts20260428")
FROM_AGENT_ID = "cfa_supervisor"
```

**现在（settings.json）**：
```json
{
  "agent": {
    "target_agent_id": "rts20260428",
    "from_agent_id": "cfa_supervisor"
  }
}
```

### 2. 路径配置

**之前（硬编码Windows路径）**：
```python
QWENPAW_CMD = r"D:\Program Files\QwenPaw\qwenpaw.cmd"
```

**现在（跨平台支持）**：
```json
{
  "paths": {
    "qwenpaw_cmd": "D:\\Program Files\\QwenPaw\\qwenpaw.cmd",
    "qwenpaw_cmd_linux": "/usr/local/bin/qwenpaw",
    "qwenpaw_cmd_macos": "/Applications/QwenPaw/qwenpaw.sh"
  }
}
```

### 3. 其他配置

已外部化的配置项：
- ✅ 备份策略（路径、保留天数、大小限制）
- ✅ 向量库配置（类型、路径、同步间隔）
- ✅ 监控体系（健康检查间隔、告警阈值）
- ✅ 记忆系统（每日条目上限、FCG循环间隔）
- ✅ GUI服务器（主机、端口、托盘设置）
- ✅ 平台兼容性（操作系统、编码、Emoji）

## 使用方法

### Python代码中读取配置

```python
from _settings import get_value, get_platform_path, get_config

# 获取单个值
agent_id = get_value('agent.target_agent_id')
port = get_value('gui.port')

# 获取跨平台路径
qwenpaw_cmd = get_platform_path('qwenpaw_cmd')

# 获取完整配置
config = get_config()
```

### 环境变量覆盖

配置文件支持环境变量覆盖（优先级更高）：

```bash
# Linux/macOS
export QWENPAW_AGENT_ID="custom_agent"
export CFA_GUI_PORT=9000
export QWENPAW_CMD="/usr/local/bin/qwenpaw"

# Windows PowerShell
$env:QWENPAW_AGENT_ID="custom_agent"
$env:CFA_GUI_PORT=9000
```

### 配置验证

```python
from _settings import validate_config

errors = validate_config()
if errors:
    for error in errors:
        print(f"配置错误: {error}")
else:
    print("配置验证通过")
```

## 跨平台部署

### Windows

```json
{
  "platform": {
    "os_type": "windows",
    "terminal_encoding": "gbk",
    "use_emoji": false
  },
  "paths": {
    "qwenpaw_cmd": "D:\\Program Files\\QwenPaw\\qwenpaw.cmd"
  }
}
```

### Linux

```json
{
  "platform": {
    "os_type": "linux",
    "terminal_encoding": "utf-8",
    "use_emoji": true
  },
  "paths": {
    "qwenpaw_cmd": "/usr/local/bin/qwenpaw"
  }
}
```

### macOS

```json
{
  "platform": {
    "os_type": "macos",
    "terminal_encoding": "utf-8",
    "use_emoji": true
  },
  "paths": {
    "qwenpaw_cmd": "/Applications/QwenPaw/qwenpaw.sh"
  }
}
```

## 回退机制

如果 `settings.json` 加载失败，系统会自动回退到：
1. 环境变量（如果设置）
2. 硬编码默认值（旧版本兼容）

这确保了向后兼容性。

## 配置更新

修改 `settings.json` 后：
- 无需重启服务（大部分配置热加载）
- 调用 `reload_config()` 强制重新加载
- GUI配置修改需重启GUI服务器

## 注意事项

1. **路径使用双反斜杠**（Windows）：`"D:\\Program Files"`
2. **不要提交敏感信息**到配置文件（如API密钥）
3. **备份配置文件**：修改前先备份
4. **验证配置**：修改后运行 `python _settings.py` 验证

## 迁移检查清单

- [x] 创建 `config/settings.json`
- [x] 创建 `_settings.py` 配置加载器
- [x] 修改 `agent_worker.py` 使用统一配置
- [ ] 修改其他工具脚本（待完成）
  - `_auto_index.py`
  - `_backup_all.py`
  - `_gui_server.py`
  - `cfamonitor.py`

## 未来规划

- [ ] P1: 配置GUI编辑界面
- [ ] P1: 配置版本管理和回滚
- [ ] P2: 配置模板系统（开发/生产/测试）
- [ ] P2: 配置加密（敏感信息保护）
