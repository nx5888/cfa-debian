# RTS Tauri Build - Tauri/Rust 构建、打包、部署

> Tauri 构建和部署技能

## 构建流程

### 方式一：完整构建（推荐）

```bash
cd D:\workspace\RTS-reference\rts-monitor
build_tauri.bat
```

### 方式二：分步构建

```bash
# 1. 构建前端
npm run build

# 2. 构建 Python 后端
build_data_server.bat

# 3. 构建 Tauri
npm run tauri build --no-bundle
```

## 产物位置

| 产物 | 位置 |
|------|------|
| 前端 dist | `dist/` |
| Python exe | `dist-pyinstaller/rts-data-server/rts-data-server.exe` |
| Tauri exe | `src-tauri/target/release/rts-reference.exe` |

## 部署结构

```
rts-monitor/
├── rts-reference.exe          # 主程序
├── rts-data-server/         # Python 后端
│   └── rts-data-server.exe
└── resources/              # 静态资源
```

## Rust 模块

| 文件 | 功能 |
|------|------|
| `src-tauri/src/main.rs` | 入口 |
| `src-tauri/src/lib.rs` | 库定义 |
| `src-tauri/src/commands/` | Tauri Commands |
| `src-tauri/src/tdx_client.rs` | 通达信窗口控制 |

## Tauri Commands (22个)

- proxy_quotes - 行情
- proxy_kline - K线
- proxy_intraday - 分钟K
- proxy_search - 搜索
- proxy_indicators - 指标
- proxy_indicators_multi - 多周期
- proxy_screen - 选股
- proxy_tdx_servers - 服务器列表
- proxy_tdx_switch - 切换服务器
- proxy_tdx_scan - 扫描
- proxy_tdx_ping - Ping
- proxy_net_check - 网络检测
- ...其他

## 常见问题

### Q: 构建失败？
- 检查 Rust 工具链版本
- 确保端口 8765 未被占用

### Q: 运行时白屏？
- 检查 WebView2 是否安装
- 检查 `rts-data-server/` 是否存在

### Q: 打包后无法运行？
- 确保 Python 环境安装 pytdx、numpy、requests