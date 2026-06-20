# FnDepot 技能 — fpk 打包 & 应用源管理

## 概述

为 FnOS (飞牛OS) 打包第三方应用的标准化方案。通过 FnDepot 客户端安装管理，一套流程适配所有软件。

### 核心流程
```
应用源码/二进制 → 构建 fpk → 推送 GitHub FnDepot 仓库 → FnDepot 客户端同步 → 安装
```

### 凭据安全
所有敏感信息（GitHub token、NAS 密码）加密存储在 `vault.py` 的保险库中，
派生密钥基于 Agent ID + 随机盐，加密算法为 AES-GCM (Fernet)。
**明文不得出现在任何记忆文件、日志中。**

---

## 仓库结构规范

GitHub 仓库名必须为 `FnDepot`，公开仓库，main 分支。

```
FnDepot/
├── fnpack.json               # 全局索引（必需）
└── {app_name}/               # 每个应用一个目录
    ├── ICON.PNG              # 图标（强制全大写）
    ├── {app_name}_{arch}.fpk # 架构包 (x86/arm)
    ├── {app_name}.fpk        # 兼容包
    ├── README.md             # 详情
    └── Preview/              # 预览图
        ├── 01.png
        └── 02.jpg
```

### fnpack.json 格式

```json
{
  "chat2api": {
    "display_name": "Chat2API",
    "platform": "x86",
    "version": "1.3.0",
    "desc": "统一管理多个AI服务商...",
    "labels": "AI,代理,API",
    "author": "nx5888",
    "author_url": "https://github.com/nx5888",
    "bug_report_url": "https://github.com/nx5888/FnDepot/issues",
    "install_type": "存储空间",
    "size": "12345",
    "home_page": "",
    "source": "",
    "changelog": "适配 FnOS",
    "arch_diff": {}
  }
}
```

---

## FPK 包格式

fpk 是 **tar.gz** 压缩包，内部结构：

```
app.tgz              # 应用本体（tar.gz 嵌套）
cmd/                 # 生命周期脚本
├── install_init     # 安装前
├── install_callback # 安装后
├── uninstall_init   # 卸载前
├── uninstall_callback # 卸载后
├── upgrade_init     # 升级前
├── upgrade_callback # 升级后
├── config_init      # 配置前
├── config_callback  # 配置后
└── main             # 主脚本（服务管理）
config/              # 权限
├── privilege        # {"defaults":{"run-as":"root"}}
└── resource         # 资源描述
ICON.PNG             # 图标 256x256
ICON_256.PNG         # 大图标
manifest             # 元数据（JSON）
wizard/              # 安装向导
├── config           # 配置页面（HTML）
├── install          # 安装进度页面
└── uninstall        # 卸载页面
```

### manifest 示例
```json
{
  "package": "{app_name}",
  "version": "{version}",
  "description": "...",
  "arch": ["x86"],
  "icon": "ICON.PNG",
  "main": "cmd/main",
  "dependencies": []
}
```

### cmd/main 脚本示例（Chat2API）
```bash
#!/bin/bash
# FnDepot 服务管理主脚本
# 参数: start|stop|restart|status

APP_DIR="/vol2/@appcenter/chat2api"
CHAT2API_BIN="$APP_DIR/bin/chat2api"
PID_FILE="$APP_DIR/run/chat2api.pid"
LOG_FILE="$APP_DIR/logs/chat2api.log"

case "$1" in
    start)
        nohup xvfb-run -a "$CHAT2API_BIN" --no-sandbox --disable-gpu > "$LOG_FILE" 2>&1 &
        echo $! > "$PID_FILE"
        ;;
    stop)
        kill $(cat "$PID_FILE" 2>/dev/null) 2>/dev/null
        rm -f "$PID_FILE"
        ;;
    restart)
        $0 stop; sleep 1; $0 start
        ;;
    status)
        [ -f "$PID_FILE" ] && kill -0 $(cat "$PID_FILE") 2>/dev/null && echo running || echo stopped
        ;;
esac
```

---

## 凭据使用（vault）

所有敏感操作通过 vault.py 获取凭据，**不得硬编码**：

```python
from vault import vault_get

token = vault_get('github_token')       # GitHub API token
repo  = vault_get('github_repo')         # "nx5888/FnDepot"
nas   = vault_get('nas_host')            # NAS IP
user  = vault_get('nas_user')            # SSH user
pwd   = vault_get('nas_password')        # SSH password
root  = vault_get('nas_root_password')   # SSH root password
```

### vault 命令
```bash
python vault.py init                    # 初始化（首次）
python vault.py set <key> <value>       # 存入凭据
python vault.py get <key>               # 读取凭据
python vault.py list                    # 列出所有 key
```

---

## 构建命令速查

### 构建 fpk
```bash
# 从目录构建 fpk
python build_fpk.py chat2api/

# 生成 app.tgz
cd app_src && tar czf ../app.tgz . && cd ..
```

### 推送 GitHub
```bash
git add .
git commit -m "chat2api: initial fpk package"
git push
```

---

## 模板目录说明

`template/` 下包含标准 fpk 骨架：
- `template/manifest` — manifest 模板
- `template/cmd/` — 脚本模板
- `template/config/` — 权限模板
- `template/wizard/` — 向导页面模板

---

## 已适配应用清单

| 应用 | 目录 | 状态 | 端口 |
|------|------|------|------|
| Chat2API | `chat2api/` | 适配中 | 8080 |

---

## FnOS 架构信息

- OS: Debian 12 (bookworm) + FnOS Web GUI
- 架构: x86_64 (amd64)
- 应用中心: `/vol2/@appcenter/`
- 系统目录: `/usr/trim/www/`
- ssh: `admin@{nas_ip}` / vault 存密码
- su root: vault 存密码
