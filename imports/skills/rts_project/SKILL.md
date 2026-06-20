# RTS Project - 项目结构、维护指南、开发规范

> RTS Monitor 股票实时监控桌面应用技能

## 项目位置

- **工作目录**: `D:\workspace\RTS-reference\rts-monitor`

## 技术栈

| 层 | 技术 |
|---|------|
| 桌面框架 | Tauri 2.10 |
| 前端 | React 19 + TypeScript + Vite 8 + Tailwind CSS 3.4 |
| 状态管理 | Zustand 5.0 |
| 图表 | Lightweight Charts 4.2 |
| 后端(Rust) | Tauri Commands + reqwest |
| 数据服务 | Python 3.12 + pytdx |

## 目录结构

```
rts-monitor/
├── src/                  # React 前端
│   ├── App.tsx           # 主组件（含 AI Action WS handler）
│   ├── lib/
│   │   └── api.ts        # API 层 + WebSocket 客户端
│   ├── components/
│   │   ├── chart/        # K线 / 信号 / 指标
│   │   ├── stock/        # 搜索 / 自选
│   │   ├── panel/        # 右侧面板
│   │   └── settings/     # 设置弹窗
│   └── stores/
│       └── stockStore.ts # Zustand 状态
├── src-tauri/            # Rust Tauri 后端
├── data_server.py        # Python HTTP + WS 服务 (port 8765/8766)
├── .ai-tools.md          # AI 操作工具清单
├── build_data_server.bat # Python 后端构建
└── build_tauri.bat       # 前端 + Tauri 构建
```

## 通信架构

```
Python data_server (8765/8766)
  ├─ HTTP API ←── AI Agent / React (via Tauri invoke)
  └─ WebSocket ──→ React 前端（信号推送 + AI Action 桥接）
```

> **AI 操作系统**（2026-05-08 新增）：AI Agent 可通过 HTTP API + WS Action Bridge 直接操作程序，无需浏览器鼠标模拟。详见 `.ai-tools.md`。
> **通用技能**：此模式已提取为可复用的通用技能 `skills/tauri_ai_tools/SKILL.md`，可直接应用于其他 Tauri 项目。

```
rts-monitor/
├── src/                          # React 前端
│   ├── App.tsx                   # 主应用
│   ├── main.tsx                   # 入口
│   ├── components/
│   │   ├── chart/               # K线图、信号日志
│   │   ├── panel/               # 右侧面板、调试日志
│   │   ├── settings/            # 数据中心设置
│   │   └── stock/              # 自选股、选股器
│   ├── lib/                    # API 层
│   ├── stores/                 # Zustand 状态
│   └── vite-env.d.ts
├── src-tauri/                     # Rust 后端
│   ├── src/
│   │   ├── main.rs
│   │   ├── lib.rs
│   │   ├── commands/           # Tauri Commands
│   │   └── tdx_client.rs      # 通达信窗口控制
│   └── tauri.conf.json
├── data_server.py                 # Python 数据服务
├── indicators.py                # 技术指标计算
├── 开发文档.md
├── 使用说明.md
├── build_data_server.bat         # Python 打包脚本
└── build_tauri.bat            # Tauri 打包脚本
```

## 常用命令

```bash
# 开发模式（前端热重载）
cd D:\workspace\RTS-reference\rts-monitor
npm run tauri dev

# 构建前端
npm run build

# 构建 Tauri
npm run tauri build

# 构建 Python 后端
build_data_server.bat
```

## 配置文件

- `src-tauri/tauri.conf.json` - Tauri 配置
- `tdx_servers.json` - Pytdx 服务器列表（含数据源设置）
- `localStorage` - 前端状态持久化

## 开发规范

1. **分支命名**: 功能用特征前缀，如 `feature/webhook`、`fix/bug`
2. **提交信息**: 中文描述，如 `添加企业微信推送功能`
3. **版本号**: 遵守语义化，如 v8.30
4. **文档**: 同步更新开发文档.md和使用说明.md