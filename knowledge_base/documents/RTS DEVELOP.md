# RTS Monitor 开发文档 v9.9

> 股票实时监控桌面应用 — Tauri 2.0 + React 19 + Python + Rust
> 最后更新: 2026-05-22

---

## 技术架构

```
┌─────────────────────────────────────────────────────────────────────┐
│                        Tauri Desktop App (exe)                      │
│  ┌──────────────────────────────────────────────────────────────┐  │
│  │                    React 19 Frontend (WebView2)               │  │
│  │  ┌──────────┐  ┌──────────┐  ┌──────────────────────────┐  │  │
│  │  │ WatchList│  │KLineChart│  │        RightPanel         │  │  │
│  │  │  自选股   │  │  K线图   │  │    指标/盘口/资金/详情    │  │  │
│  │  └────┬─────┘  └────┬─────┘  └────────────┬───────────────┘  │  │
│  │  ┌──────────┐  ┌──────────────────────┐  ┌──────────────┐   │  │
│  │  │ScreenDlg │  │     SignalLogRow     │  │ CooldownModal│   │  │
│  │  │ 智能选股  │  │ [⚡手动共振] 信号卡片 │  │ 冷却参数配置  │   │  │
│  │  └──────────┘  │  + 共振时间显示      │  │ + 买入/卖出   │   │  │
│  │                └──────────────────────┘  └──────────────┘   │  │
│  └───────────────────────────────────────────────────────────────┘  │
│                            │ invoke() (IPC)               ↑ WebSocket│
│  ┌─────────────────────────┼──────────────────────────────┼──────┐ │
│  │              Rust Backend (src-tauri/)                  │8766  │ │
│  │  ┌─────────────────┐  ┌────────────────────┐  ┌──────┐ │      │ │
│  │  │  proxy.rs (22) │  │  tdx_client.rs (4) │  │trade │ │      │ │
│  │  │  HTTP → 8765   │  │   通达信窗口控制    │  │_risk │ │      │ │
│  │  └────────┬────────┘  └────────────────────┘  └──────┘ │      │ │
│  └───────────┼──────────────────────────────────────────────┼──────┘ │
└───────────────┼───────────────────────────────────────↑─────┼───────┘
                │ HTTP (localhost:8765)                 │     │
                ▼                                       │     │
┌──────────────────────────────────────────────────────────────┐
│                 Python Backend                                │
│  ┌──────────────────┐     ┌──────────────┐                  │
│  │   routes.py      │     │ data_server  │                  │
│  │   路由分发层      │────▶│    .py       │                  │
│  │  GET 31 + POST 10│     │   实际业务    │                  │
│  └──────────────────┘     └──────┬───────┘                  │
│                                  │                          │
│                    ┌──────────────▼──────────────┐          │
│                    │    Pytdx    │  indicators  │          │
│                    │  唯一数据源  │   技术指标    │          │
│                    │  + 自算复权  │   + 共振     │          │
│                    └──────────────┴──────────────┘          │
│  K线数据流：                                                  │
│  api_kline/api_intraday                                       │
│    ① Pytdx 原始K线 → _apply_qianfuquan() → 前复权K线 ✅      │
│    （TDXQuant 已剥离，唯一路径）                              │
│                                                               │
│        │                                                      │
│        ▼                                                      │
│  TDX Server: 84个内置IP (自动选择最快 + 持久化)                │
│  配置持久化: tdx_servers.json                                  │
└──────────────────────────────────────────────────────────────┘
```

---

## 技术栈详情

| 层 | 技术 | 版本 | 用途 |
|---|------|------|------|
| 桌面框架 | Tauri | 2.10 | 轻量桌面应用，WebView2 渲染 |
| 前端 | React | 19.2 | UI 组件化 |
| 类型 | TypeScript | 6.0 | 类型安全 |
| 构建 | Vite | 8.0 | 快速构建 + HMR |
| 样式 | Tailwind CSS | 3.4 | 深色主题 (#0d1117) |
| 状态管理 | Zustand | 5.0 | 轻量状态管理 + persist |
| 数据请求 | TanStack Query | 5.99 | 声明式数据获取 |
| 图表 | Lightweight Charts | 4.2 | TradingView K线图引擎 |
| 图标 | Lucide React | 0.460 | 矢量图标 |
| 日期 | date-fns | 4.1 | 日期处理 |
| 后端(Rust) | Rust + Tauri Commands | 1.77+ | IPC + HTTP 代理 |
| HTTP 客户端 | reqwest | 0.12 | 连接池复用，rustls-tls |
| 实时推送 | WebSocket | — | 端口 8766，行情实时推送（需后端 ws 服务） |
| 数据服务 | Python | 3.12 | Pytdx + 技术指标计算 |
| 股票数据 | pytdx | wxyzZ fork | 通达信协议直连券商 |

---

## 路由架构

### 核心模块：routes.py

已将 data_server.py 的 HTTP 路由处理拆分为独立模块 `routes.py`，统一管理所有 API 端点。

### 路由表

| 路由表 | 方法 | 数量 | 路径示例 |
|--------|------|------|----------|
| `ROUTE_TABLE` | GET | 31 | `/health`, `/search`, `/kline`, `/quotes`, `/screen` |
| `POST_ROUTE_TABLE` | POST | 10 | `/tdx/servers`, `/resonance/calc`, `/cooldown/bars` |

### Handler 签名

```python
# GET: (handler, path, qs: Dict[str, List[str]]) -> None
# POST: (handler, path, data: dict) -> None
```

### 设计原则

- **懒导入**：handler 内部使用 `from data_server import XXX` 避免循环引用
- **handler.send_json()**：统一响应发送方法
- **性能**：dict 路由查找 ~0.3μs，8 线程并发 ~970 万 ops/s
- **可测试**：每个 handler 可独立 mock 测试（参见 `test_routes.py` 23 项测试）

### 测试与基准

```bash
python test_routes.py              # 23 test cases (路由表完整性 + handler 逻辑)
python benchmark_routes.py          # 路由性能基准（~970万 ops/s）
python _full_integration_test.py    # 全链路集成测试 v3.0（28/28 通过）
```

**全链路集成测试** `_full_integration_test.py` v3.0 覆盖全部 41 个端点（31 GET + 10 POST），含 WebSocket 实时推送和长周期稳定性测试（30s）。详见 `全链路集成测试报告.md`。

---

## 目录结构

```
rts-monitor/
├── src/                              # React 前端
│   ├── App.tsx                       # 主应用（行情轮询、自选股管理、周期切换、共振请求、信号驱动刷新、WebSocket）
│   ├── main.tsx                      # 入口（检测窗口 label 分发渲染：主界面 vs 通知窗口）
│   ├── AuthModal.tsx                 # 授权弹窗（状态显示/文件选择激活/指纹采集）
│   ├── CooldownSettingsModal.tsx     # 冷却参数配置弹窗（K线冷却日/周/月 + 共振冷却分钟 + 买入/卖出金额）
│   ├── notification/
│   │   └── SignalNotification.tsx    # 独立信号通知窗口组件（右上角滑入、堆叠卡片、折叠、自动消失、拖拽）
│   ├── components/
│   │   ├── chart/
│   │   │   ├── KLineChart.tsx        # K线图 + MA + 买卖信号箭头 + 共振标记
│   │   │   ├── SignalLogRow.tsx      # 信号横滚日志 + [⚡手动共振]按钮 + 共振时间显示
│   │   │   ├── SignalPanel.tsx       # 信号面板（多周期共振）
│   │   │   └── IndicatorMini.tsx      # 指标迷你块展示
│   │   ├── panel/
│   │   │   ├── RightPanel.tsx        # 右侧面板（五档盘口/资金流向/技术指标/详情弹窗）
│   │   │   └── DebugLogPanel.tsx     # 调试日志面板（虚拟滚动/模块开关/复制/导出）
│   │   ├── settings/
│   │   │   └── TdxSettings.tsx       # 数据中心设置（IP扫描/添加/切换/延迟测试/数据源切换）
│   │   └── stock/
│   │       ├── WatchList.tsx         # 自选股列表（搜索添加/删除/名称同步）
│   │       ├── ScreenDialog.tsx       # 智能选股对话框（7条件筛选）
│   │       └── SearchBar.tsx          # 搜索栏
│   ├── lib/
│   │   ├── api.ts                    # 核心类型定义 + Tauri invoke 封装
│   │   │                             # 交易风控接口：recordTradeProfitV2, getRiskStatus, resetCircuitBreaker
│   │   ├── notificationManager.ts    # 信号通知窗口管理器（WebviewWindow 创建/事件通信/位置计算）
│   │   ├── api_screen.ts             # 筛选类型定义 + ScreenParams
│   │   └── db.ts                     # IndexedDB 信号持久化
│   └── stores/
│       └── stockStore.ts             # Zustand 状态管理
├── src-tauri/                        # Tauri/Rust 后端
│   ├── src/
│   │   ├── lib.rs                    # Tauri Builder 注册
│   │   ├── license.rs                # 授权验证（Ed25519验签/10天试用/AtomicBool切断标记）
│   │   ├── tdx_client.rs             # 通达信客户端（进程管理 + Win32 API）
│   │   └── commands/
│   │       ├── proxy.rs              # HTTP 代理层（22个 Tauri Command）+ 数据切断检查
│   │       └── trade_risk.rs         # 交易风控引擎（人工数据埋点机制）
├── scripts/                          # 工具脚本
│   ├── issue_license.py              # 授权签发（gen-key/sign/inspect）
│   └── license_gui.py               # 注册机 GUI（PyQt5）
├── build_license_gui.bat              # 注册机打包脚本
├── data_server.py                   # Python HTTP 服务 (端口 8765)
├── indicators.py                     # 技术指标计算（21指标 + 信号检测 + 维度共振）
├── routes.py                         # HTTP 路由分发层（GET 31 + POST 10 handler）
├── tdx_pool.py                       # TDX 连接池管理
├── tdx_connection_pool.py            # 连接池核心实现
├── token_crypto.py                   # Token 加密存储
├── debug_log.py                      # 环形缓冲区日志系统
├── risk_middleware.py                # HTTP 中间件
├── build_all.bat                     # 一键完整构建（PyInstaller + Tauri）
├── build_data_server.bat             # 数据服务独立构建（含 routes.py 存在性检查）
├── build_tauri.bat                   # Tauri 独立构建
├── _build_tauri.bat                  # 用户自用 Tauri 构建（防止内存泄漏）
├── test_routes.py                    # 路由单元测试（23 项）
├── benchmark_routes.py               # 路由性能基准测试
├── _full_integration_test.py         # 全链路集成测试（28 项）
├── _probe_api.py                     # API 响应快速探测
├── rts-data-server.spec              # PyInstaller 打包配置文件
└── tdx_servers.json                  # TDX 服务器配置持久化
```

---

## 构建指南

### 环境要求

| 工具 | 版本 | 说明 |
|---|------|------|
| Node.js | 22.12.0 | 未全局安装，使用 build_tauri.bat 中的路径 |
| Python | 3.12 | 全局安装 |
| Rust/Cargo | 1.77+ | 全局安装 |
| WebView2 Runtime | 147+ | Windows 内置 |
| PyInstaller | 6.20+ | `pip install pyinstaller` |

### 构建命令

```powershell
cd D:\workspace\RTS-reference\rts-monitor
cmd /c "build_all.bat"    # 一键完整构建（数据服务PyInstaller + Tauri桌面端）
cmd /c "build_data_server.bat"  # 仅构建数据服务（单独更新数据服务器）
cmd /c "build_tauri.bat"   # 仅构建 Tauri 桌面端（可能因 Rust 编译导致内存高占用）
cmd /c "_build_tauri.bat"  # 用户自用 Tauri 构建（推荐，防止内存泄漏卡顿）
npm run dev               # 前端开发模式
npm run build             # 仅构建前端
```

### 重要注意事项

1. **必须使用 `npx tauri build`**：不能用 `cargo build --release`
2. **Node.js 路径**：`build_tauri.bat` 中已配置
3. **PyInstaller 输出**：`dist\rts-data-server\`（由 spec 文件 rts-data-server.spec 控制）
4. **Tauri 构建输出**：`src-tauri/target/release/rts-reference.exe`
5. **构建时内存泄漏**：Rust 编译（链接阶段）可能出现内存泄漏导致卡顿，建议使用 `_build_tauri.bat` 并关闭其他占用内存的进程
6. **CSP 配置**：`tauri.conf.json` 的 `security.csp` 必须包含 `connect-src ws://127.0.0.1:8766 ws://localhost:8766`，否则 WebSocket 连接会被拦截导致黑屏

---

## 授权验证系统（Ed25519 + Rust层 + 编译期决定）v9.7

### 核心设计原则

**编译期决定验证策略，发布版不含运行时后门**
- `#[cfg(debug_assertions)]` 跳过验证（dev 模式无限制）
- Release 编译全程验签，无 `dev.txt` 等文件跳过途径
- 验证失败走软失效（不直接 crash），按层切断信号/数据

### 架构总览

```
┌────────────────────────────────────────────────────────────┐
│                  Tauri Desktop App (release)               │
│  ┌─────────────────────────────────────────────┐           │
│  │           React Frontend (AuthModal.tsx)     │           │
│  │  ├─ 授权状态显示 (Valid/Invalid/Cracked/…)　│           │
│  │  ├─ 激活区：文件选择器(.lic) + 粘贴fallback │           │
│  │  ├─ 设备指纹采集/复制                      │           │
│  │  └─ 导入后自动调用 save_license_file        │           │
│  └─────────────────┬───────────────────────────┘           │
│                    │ invoke()                               │
│  ┌─────────────────▼───────────────────────────┐           │
│  │           Rust 层 (license.rs)              │           │
│  │  ├─ verify_license(): debug 跳过, release 验签│         │
│  │  ├─ AuthStatus: Valid/Invalid/Cracked/…     │           │
│  │  ├─ check_license(): 首次验证 + 后台定时验证 │           │
│  │  ├─ CRACKED/SIGNALS_CUT: AtomicBool 标记    │           │
│  │  └─ get_fingerprint(): wmic → SHA-256       │           │
│  └─────────────────┬───────────────────────────┘           │
│                    │ 读 .lic 文件                            │
│  ┌─────────────────▼───────────────────────────┐           │
│  │           本地授权文件 license.lic           │           │
│  │  JSON: { license_id, issue_date, …          │           │
│  │    fingerprint, signature: Ed25519 sign }   │           │
│  └─────────────────────────────────────────────┘           │
│                                                             │
│  Proxy 层在每条数据命令顶部检查标记：                         │
│  cut_if_cracked! → 行情/K线/信号全部返空                    │
│  cut_if_signals_cut! → 仅信号指标返空                       │
└────────────────────────────────────────────────────────────┘

         注册机（独立 exe，授权方使用）
         scripts/license_gui.py / build_license_gui.bat
         ├─ 输入客户端指纹 → Ed25519 签名 → 输出 .lic
         └─ 通过 issue_license.py sign 生成
```

### 三层验证失败策略

| 状态 | 触发条件 | React 弹窗 | CRACKED | SIGNALS_CUT | 数据表现 |
|------|----------|-----------|:-------:|:-----------:|---------|
| Trial | 首次启动无授权文件 | 显示剩余天数 + 激活入口 | ❌ | ❌ | 全正常 |
| TrialExpired | 10天试用到期 | 显示"试用过期" + 激活入口 | ❌ | ✅ | 行情可见，信号切断 |
| Invalid | 指纹不对/签名无效/过期/文件损坏 | 显示"授权验证失败" + 引导激活 | ❌ | ✅ | 行情可见，信号切断 |
| **Cracked** | 时间回拨检测（≥1h） | 🚨 醒目警告，无激活入口 | **✅** | **✅** | 信号切断 |
| Valid | 验证通过 | 不显示弹窗 | ❌ | ❌ | 全正常 |
| DebugBypass | `#[cfg(debug_assertions)]` | 显示"开发模式"标签 | ❌ | ❌ | 全正常 |

**设计要点**（v9.8 调整）：
- **仅时间回拨判 Cracked**：签名错误、过期、指纹不匹配统统只判 Invalid（可能只是授权文件不对，不是破解）
- 过期/普通失败用户仍可看行情信号（基础数据不切），仅不生成新信号
- `CRACKED`/`SIGNALS_CUT` AtomicBool 标记已在 Rust 层设好，但**数据切断的 proxy 拦截层尚未实现**（设计中有 `cut_if_cracked!` 宏，待补充）
- Invalid 状态下激活入口始终显示，支持更换授权

### `license.rs` 核心结构

```rust
pub enum AuthStatus {
    Valid { fingerprint: String, expires_at: Option<i64> },
    Invalid { reason: String },
    Trial { days_remaining: u32 },
    TrialExpired,
    Cracked,
    DebugBypass,
}

pub struct LicenseFile {
    license_id: String,
    issue_date: String,
    expires_at: Option<i64>,
    fingerprint: String,
    signature: Vec<u8>,  // Ed25519 签名
    // 隐匿锚点（防篡改检测）
    // 发布版含 3 个随机位置 anchor，启动时验证完整性
}

// 全局授权状态标记
pub static CRACKED: AtomicBool = AtomicBool::new(false);
pub static SIGNALS_CUT: AtomicBool = AtomicBool::new(false);
```

**`verify_license()` 流程**：
```
#[cfg(debug_assertions)] → 返回 DebugBypass
↓
读取 license.lic → 不存在 → Trial 检测
    ↓                    ↓
  文件损坏/格式错        检查 trial_start（LocalStorage）
  → Invalid               ↓
                         首次启动 → 写入 Trial 开始时间
                         未过期 → Trial
                         已过期 → TrialExpired
↓
Ed25519 验签 → 失败 → Invalid { reason: "签名验证失败" }
↓
指纹比对 → 不匹配 → Invalid { reason: "设备指纹不匹配" }
↓
过期检查 → 已过期 → Invalid { reason: "授权已过期" }
↓
隐匿锚点检查 → 被篡改 → Cracked
↓
→ Valid
```

### Proxy 层数据切断（设计待实现）

`proxy.rs` 中设计的宏检查（已设计但尚未实现）：

```rust
macro_rules! cut_if_cracked {
    ($cmd:ident) => {{
        if crate::license::is_cracked() {
            return Ok(json_response("[]"));
        }
    }};
}

macro_rules! cut_if_signals_cut {
    ($cmd:ident) => {{
        if crate::license::is_signals_cut() {
            return Ok(json_response("[]"));
        }
    }};
}
```

> **⚠️ 注意**：`CRACKED`/`SIGNALS_CUT` AtomicBool 标记已设，所有 proxy 命令入口的宏检查已接入。
> 各命令的切断策略见下方表格，`license.rs` 中的 `save_license_file`/`get_fingerprint` 不经过 proxy，无需切断。

**实现状态**（v9.9）：

| 命令 | 检查 | 状态 |
|------|------|------|
| `proxy_quotes` / `proxy_kline` / `proxy_intraday` / `proxy_search` / `proxy_screen` / `proxy_names` | `cut_if_cracked!` | ✅ **已接入** `proxy.rs` L72/L80/L94/L106/L384/L503 |
| `proxy_indicators` / `proxy_indicators_multi` / `proxy_moneyflow` | `cut_if_signals_cut!` | ✅ **已接入** `proxy.rs` L182/L201/L356 |
| `proxy_health` / `proxy_time` / `proxy_tdx_*` / `proxy_net_check` / `proxy_datasource_*` / `proxy_log_poll` / `proxy_cooldown_bars_*` / `proxy_ip_location` / `proxy_webhook_send` 等 | — | ✅ 不切断（基础功能） |

### 10天试用机制

- **启动时无 `license.lic`** → 检查 LocalStorage 中 `trial_start`
- 首次启动 → 写入当前时间戳 → `Trial`
- 每次启动 → `当前时间 - trial_start > 10天` → `TrialExpired` → 设 `SIGNALS_CUT`
- 覆盖试用天数：`trial_days` 参数（可配）
- 技术实现：`license.rs` `check_trial()` 函数，时间戳比较

### 授权激活 UX（AuthModal.tsx）

| 条件 | 激活入口 | 说明 |
|------|---------|------|
| Valid | ✅ 显示"更换授权文件" | 已授权用户可更换（续期/变更功能） |
| Trial / TrialExpired / Invalid | ✅ 显示文件选择器 + 粘贴 | 激活引导 |
| DebugBypass | ✅ 显示"开发模式" | 激活操作仍可用 |
| Cracked | ✅ 显示"授权异常" | 激活入口仍可用（允许重新激活修复异常） |

**设计原则**（v9.8）：激活入口**始终显示**，不同状态显示不同提示文案。
- 入口隐藏意味着用户无法自主解决授权问题
- 更换授权始终可用：`Valid` 状态下显示"更换授权文件"按钮

**激活流程**：
```
用户选择 .lic 文件或粘贴内容
  ↓
doActivate(json) → invoke('save_license_file', { content })
  ↓
Rust 层写入 license.lic → 重新验证
  ↓
验证结果通过 IPC 传回前端 → AuthModal 更新状态
```

### 前端授权组件（AuthModal.tsx）

- **左边框授权按钮**：`className="absolute bottom-0 left-0 w-8 h-8 ..."`
- **弹窗显示**：
  - 授权状态（Valid: 显示指纹+到期日 / Invalid: 原因+引导激活 / Cracked: 🚨警告 / Trial: 剩余天数）
  - `Cracked` 状态：`"🚨 授权环境异常，数据已失真"`，不提供激活入口
  - 激活区：`<input type="file" accept=".lic,application/json">` 为主 + 文本粘贴 `<details>` 折叠 fallback
- **设备指纹**：采集按钮 + 复制按钮

### 注册机 + 签发脚本

**`scripts/issue_license.py`**：
```bash
# 生成密钥对
python scripts/issue_license.py gen-key
# 输出到 ./keys/ 目录（ed25519_private.pem + ed25519_public.pem）

# 签发授权
python scripts/issue_license.py sign --fp "设备指纹" --days 365 --id "LIC-001"
# 输出 .lic 文件

# 查看授权
python scripts/issue_license.py inspect license.lic
```

**`scripts/license_gui.py`** — 带 UI 的注册机（PyQt5）：
- 输入框：许可证ID、到期天数、指纹（粘贴客户端复制的指纹）
- 输出路径选择
- 生成按钮 → 调用 `issue_license.py` 逻辑 → 输出 `.lic`
- 打包命令：`build_license_gui.bat` → `dist_lic/license_gui.exe`

### 设备指纹采集

**方法**：Windows `wmic` 命令

```rust
fn collect_fingerprint() -> Result<String> {
    let cpu = Command::new("wmic")
        .args(["cpu", "get", "ProcessorId"])
        .output()?;
    let disk = Command::new("wmic")
        .args(["diskdrive", "get", "SerialNumber"])
        .output()?;
    let mac = ...; // 网卡 MAC

    // SHA-256(cpu_id + "|" + disk_sn + "|" + mac)
    Ok(hash)
}
```

> **注意**：指纹在客户端（AuthModal）采集，注册机不采本机指纹。

### 编译构建

```bash
# 开发模式（自动跳过验证）
npm run dev

# Release 构建（带完整验签）
cmd /c "_build_tauri.bat"

# 注册机 GUI 打包
cmd /c "build_license_gui.bat"   # → dist_lic/license_gui.exe
```

> **密钥管理**：私钥 `keys/ed25519_private.pem` 仅用于签发，不打包进应用。公钥硬编码在 `license.rs` 中。

### 核心设计原则

**"系统负责管纪律，用户负责做决策"**

由于系统无内置交易模块，采用人工数据埋点机制：
1. 用户在外部交易软件（通达信/券商APP）完成交易后
2. 在冷却参数弹窗中输入买入金额和卖出金额（或点击快捷盈亏按钮）
3. 系统自动计算盈亏，根据累计数据给出风控提示（⚠️冷静/🚨预警/🛑锁定）

### Rust 风控引擎 (`trade_risk.rs`)

```rust
// ── 风控等级 ─────────────────────────────────────
enum RiskLevel {
    Normal,   // ✅ 正常
    Caution,  // ⚠️ 冷静期（连续亏损≥2次）
    Warning,  // 🚨 预警（当日回撤≥3%）
    Locked,   // 🛑 锁定（连续亏损≥3次 或 回撤≥5%）
}

// ── 风控状态 ─────────────────────────────────────
struct RiskStatus {
    level: RiskLevel,
    level_message: String,
    consecutive_losses: u32,    // 连续亏损次数
    is_frozen: bool,
    freeze_end_time: Option<u64>,
    total_trades: u32,          // 总交易笔数
    total_profits: u32,         // 盈利笔数
    total_losses: u32,           // 亏损笔数
    today_pnl: f64,              // 当日累计盈亏（元）
    today_pnl_pct: f64,          // 当日累计盈亏百分比（%）
    win_rate: f64,               // 近期胜率（%）
    recent_trades: Vec<TradeRecord>,  // 最近交易记录（最多20笔）
    suggestions: Vec<String>,   // 操作建议
}

// ── Tauri Commands ───────────────────────────────
proxy_record_trade(profit, profit_pct)     // 记录盈亏（金额+百分比）
proxy_risk_status()                        // 获取风控状态
proxy_reset_circuit_breaker()              // 重置风控
```

### 触发条件

| 等级 | 触发条件 | 系统行为 | 建议 |
|------|----------|----------|------|
| ⚠️ Caution | 连续亏损 ≥ 2次 | 蓝色边框提示 | 暂停开新仓，休息15分钟 |
| 🚨 Warning | 当日回撤 ≥ 3% | 橙色边框警告 | 触及日内风控线，停止交易 |
| 🛑 Locked | 连续亏损 ≥ 3次 或 回撤 ≥ 5% | 红色边框锁定 | 禁止任何开仓信号 |

### 前端 API (`lib/api.ts`)

```typescript
// 记录盈亏（由 CooldownSettingsModal 中买入/卖出金额自动计算调用）
await recordTradeProfitV2(profit: number, profitPct: number)

// 获取风控状态
const status = await getRiskStatus()
// status.level: 'Normal' | 'Caution' | 'Warning' | 'Locked'
// status.consecutive_losses: number
// status.win_rate: number
// status.today_pnl: number

// 重置风控
await resetCircuitBreaker()
```

### 交易反馈（`CooldownSettingsModal.tsx` 内嵌）

⚠️ **v9.1 变更：从信号日志工具栏移除，迁入冷却参数弹窗**

原工具栏中的 `ProfitPanel` 已删除，改为在冷却参数弹窗内通过 **买入金额 + 卖出金额** 自动计算盈亏：

```
┌── 交易反馈 ──────────────────────────────────────────────┐
│ 买入金额: [________] 元  卖出金额: [________] 元          │
│ [提交交易]                                              │
│                                                          │
│ 当前风控: ✅ 正常                                         │
│ 累计盈亏: +1520.00元 (+3.2%)                              │
│ 连续亏损: 0次                                            │
│ 胜率: 75.0%                                              │
│                                                          │
│ 快捷标记: [大盈+3%] [止盈+2%] [小盈+1%] [保本±0]        │
│           [小亏-1%] [中亏-2%] [大亏-3%]                  │
│ [重置风控]                                               │
└──────────────────────────────────────────────────────────┘
```

**操作流程**：
1. 在通达信/券商APP完成一笔交易
2. 点击 "⚙️ 冷却配置" 打开弹窗
3. 输入买入金额和卖出金额，点击"提交交易"
4. 系统自动计算盈亏，若填了金额还能计算盈亏百分比
5. 或直接点击快捷按钮快速标记（+3% ~ -3%）

**功能**：
- 买入/卖出金额输入：自动计算 `profit = 卖出 - 买入`，`profitPct = (卖出 - 买入) / 买入 × 100%`
- 7档快捷按钮：大盈+3% / 止盈+2% / 小盈+1% / 保本±0 / 小亏-1% / 中亏-2% / 大亏-3%
- 实时显示风控状态：等级、今日盈亏、连续亏损、胜率
- 重置风控按钮

### 冷却参数配置弹窗 (`CooldownSettingsModal.tsx`)

**v9.6 布局变更：K线冷却仅保留日/周/月（走后端 API），共振冷却恢复双列（K线根数 + 分钟）**

```
┌── 冷却参数配置 ─────────────────────────────────────────────────┐
│                                                                │
│  ┌── K线冷却（CooldownGuard）── 长周期防信号闪烁 ────────┐      │
│  │  日线: [3] 根 ≈3天  |  周线: [4] 根 ≈4周  |  月线: [3] 根≈3月│
│  │  (⚠ 未保存)                                            │    │
│  └────────────────────────────────────────────────────────┘    │
│                                                                │
│  ┌── 共振冷却 ── 分时共振信号冷却间隔 ─────────────────────┐      │
│  │  ┌─ 基于 K线根数 ─────┐  ┌─ 基于分钟 ────────────┐  │      │
│  │  │ 同向冷却: [5] 根    │  │ 同方向:   [5] 分钟   │  │      │
│  │  │ 反向冷却: [3] 根    │  │ 反方向:   [3] 分钟   │  │      │
│  │  └──────────────────────┘  └──────────────────────┘  │      │
│  └────────────────────────────────────────────────────────┘      │
│                                                                │
│  ┌── 交易反馈 ──────────────────────────────────┐              │
│  │ 买入金额: [________] 元  卖出金额: [________] 元│            │
│  │ [提交交易]  [大盈+3%] [止盈+2%] ...  [重置风控]│            │
│  └────────────────────────────────────────────────┘             │
└────────────────────────────────────────────────────────────────┘
```

**包含三个配置区域**：

1. **K线冷却**（CooldownGuard）
   - 基于K线根数的冷却，防止信号闪烁
   - **仅限日/周/月**（1d/1w/1M），分时周期不走此冷却
   - 配置值通过 `GET/POST /cooldown/bars` API 读写，不存 localStorage

2. **共振冷却**
   - 双列：左列基于 K线根数（存 localStorage），右列基于分钟（通过 props 传入）
   - 基于分钟的参数走全链路到后端共振计算

3. **交易反馈**（人工数据埋点）
   - 买入金额/卖出金额输入 → 自动计算盈亏
   - 7档快捷标记：大盈+3% / 止盈+2% / 小盈+1% / 保本±0 / 小亏-1% / 中亏-2% / 大亏-3%
   - 显示当前风控状态（等级/今日盈亏/连续亏损/胜率）
   - 重置风控按钮

---

## 信号系统详解

### 核心设计原则
**K线收盘定生死，历史信号永不改**

### 信号抑制与冷却机制

#### 1. 收盘确认过滤（前端）
`filterConfirmedSignals()` — **v9.7 修复：参数类型错误 + 改为范围过滤**：

| 版本 | 策略 | 问题 |
|------|------|------|
| v9.1（旧） | 所有周期整批过滤，只保留日期 ≥ 最后根K线时间的信号 | 长周期（周/月）最后一根未闭合K线信号全丢 |
| v9.1.1（旧） | 长周期不做过滤，短周期（分时/日）仍整批过滤 | 盘中交易时段信号被"未来函数"误杀 |
| **v9.4→v9.6（旧）** | **仅过滤最后一根未闭合K线** | 参数类型 `{ time: string }[]` 但 KLine 字段是 `date`，`k.time` 永远 undefined，过滤函数形同虚设 |
| **v9.7（当前）** | **按K线日期范围过滤**：信号日期不在 K 线数据范围内则丢弃 | 信号同 K 线数据范围对齐，避免过旧信号干扰最新图表 |

**核心逻辑**（`App.tsx` `filterConfirmedSignals()`）：
```typescript
function filterConfirmedSignals(signals: Signal[], klines: KLine[]): Signal[] {
  if (!klines.length) return signals;
  const firstDate = klines[0]?.date || '';
  const lastDate = klines[klines.length - 1]?.date || '';
  return signals.filter(s => {
    if (!s.date) return true;
    // 信号日期在 K 线数据范围内则保留
    if (lastDate && s.date < firstDate) return false;  // 信号在 K 线范围之前 → 丢弃
    if (firstDate && s.date > lastDate) return false;   // 信号在 K 线范围之后 → 丢弃
    return true;
  });
}
```

#### 2. 信号日志去重（signalLog dedup key）
`signalKey(s) = {symbol}|{date}|{indicator}|{direction}|{period}`

**关键行为**：
- **不同指标 → 不同 key**：同一时间 MACD 买入 + RSI 买入 → **全部保留**（各自独立卡片）
- **同指标同方向同周期 → 合并**：只有完全相同的 key 才会覆盖
- **无星级筛选**：信号日志不做"只保留最高星级"的筛选，所有不同指标信号都保留
- **UI 显示**：信号日志列表按 signalLog 数组顺序显示所有信号，用户通过周期筛选/关键词搜索过滤

```typescript
// 合并逻辑：只在旧信号缺少 period 且新信号有 period 时覆盖
if (!old || (s.period && !old.period)) {
  prevMap.set(k, s);
}
```

#### 3. 共振计算去重（calc_resonance 内部）

在 `indicators.py` 的 `calc_resonance` 中，**对同一自然日 + 同一方向** 执行维度级别的去重：

| 场景 | 行为 |
|------|------|
| 同维度指标（如 RSI + KDJ 同为动量） | 只保留 level 最高的那个参与共振 |
| 不同维度指标（如 MACD[趋势] + VOL[量能]） | 各自保留，可组合为共振信号 |

```python
# 同维度同方向去重：每个 dimension 只保留 level 最高的信号
best_by_dim[dimension] = (sig, period_key)  # level 高者胜出
```

#### 4. K线冷却（CooldownGuard）
基于K线根数的冷却，同指标同方向 N 根K线内不重复触发。
**仅限日/周/月周期**，分时周期不走此冷却。
配置通过 `GET/POST /cooldown/bars` API 读写，运行时动态可调。

```python
# 模块级变量（indicators.py）
_COOLDOWN_BARS = {
    "1d":  3,    # 3根K线 ≈ 3天
    "1w":  4,    # 4根K线 ≈ 4周
    "1M":  3,    # 3根K线 ≈ 3月
}
# 线程安全：get_cooldown_bars() / set_cooldown_bars()
```

#### 5. 共振冷却（交易日）
`cooldown_same` / `cooldown_opp` - 可配置冷却天数，仅限制共振信号生成，不影响原始信号入日志

| 参数 | 默认值 | 说明 |
|------|--------|------|
| cooldown_same | 5 交易日 | 同方向共振触发后，N 个交易日内不再生成该方向共振 |
| cooldown_opp | 3 交易日 | 反方向共振冷却，允许较快反转但增加提示 |

```python
# 共振冷却计算（跳过周末）
last_trigger[direction] = _add_trading_days(day, cooldown_same)
# 冷却中 → continue 跳过该共振信号
if same_dir_expire and day <= same_dir_expire:
    continue
```

### 信号分层

| 类型 | sig_type | level | 特征 | 参与评级 | 参与共振 |
|------|----------|-------|------|----------|----------|
| 交易信号 | `signal` | ≥2 | 事件型 | ✅ | ✅ |
| 状态标签 | `state` | ≤1 | 持续型 | ❌ | ❌ |

### 信号维度分类

| 维度 | 包含指标 | 说明 |
|------|---------|------|
| 趋势 | MACD, MA, SAR, DMI | 判断市场方向 |
| 动量 | RSI, KDJ, CCI, WR | 判断超买超卖 |
| 量能 | VOL, OBV, MONEYFLOW | 判断资金参与度 |
| 波动 | BOLL | 判断价格波动范围 |

### 共振条件

1. ≥2 个**不同维度**的信号参与
2. ≥2 个**不同周期**的信号参与
3. 只有交易信号（sig_type=signal）参与

### 共振评级

| 条件 | 星级 |
|------|------|
| 2维度 + 2周期 | ★★ |
| 3+维度 + 2周期 | ★★★ |
| 2维度 + 3+周期 | ★★★ |

---

## API 接口说明

### 数据服务器
所有接口运行在 `http://127.0.0.1:8765`。路由由 `routes.py` 统一分发。

#### GET 路由（共31条）

| 分类 | 端点 | 参数 | 说明 |
|------|------|------|------|
| **系统** | `/health` | - | 健康检查，返回TDX服务器/自选股状态 |
| | `/time` | - | 服务器时间（含 weekday） |
| **行情** | `/kline` | `symbol, period, count, fuquan` | K线数据（日/周/月，前复权可配） |
| | `/intraday` | `symbol, period, count` | 分钟K线（1m/5m/15m/30m/60m） |
| | `/quotes` | `symbols`（逗号分隔） | 批量实时行情（含五档盘口） |
| | `/moneyflow` | `symbol` | NeoData 资金流向 |
| **搜索** | `/search` | `q, limit` | 拼音首字母 + 评分排序 |
| | `/names` | `symbols`（逗号分隔） | 批量获取股票中文名称 |
| **指标** | `/indicators` | `symbol, period, count, fuquan, params_json` | 技术指标 + 买卖信号 |
| | `/indicators_multi` | `symbol, periods, cooldown_same, cooldown_opp, count, fuquan, params_json` | 多周期共振 |
| | `/indicators/incremental` | `symbol, period, last_date, count, mode, fuquan, params_json` | 增量指标计算 |
| | `/indicators/mode` | `symbol, period, set` | 增量模式查询/设置 |
| **筛选** | `/screen` | 7条件筛选参数 | 智能选股 |
| | `/scan/status` | - | 扫描状态查询 |
| **TDX** | `/tdx/servers` | - | 服务器列表 |
| | `/tdx/scan` | `timeout, max_workers` | 扫描可用服务器 |
| | `/tdx/ping` | - | 延迟测试 |
| | `/tdx/batch_add` | [读取body] | 批量添加服务器 |
| **数据源** | `/datasource/status` | - | 数据源/Pytdx状态 |
| **日志** | `/log` | - | SSE 实时推送 |
| | `/log/poll` | `since_idx, level, search` | 一次性日志拉取 |
| | `/log/tail` | `count, level, search` | 文本格式日志（curl友好） |
| **名称** | `/refresh_names` | - | 触发名称缓存刷新 |
| | `/refresh_names_progress` | - | 名称同步进度查询 |
| **信号** | `/api/signals` | `since`（毫秒时间戳） | 增量信号查询 |
| | `/api/signals/debug` | - | 信号缓存/状态诊断 |
| **AI** | `/api/ai/tools` | - | AI 工具发现 |
| | `/api/ai/state` | - | AI 前端状态快照 |
| **推送** | `/webhook/send` | `url, msg` | 企业微信推送 |
| **IP** | `/api/ip_location` | `ip` | IP归属地查询 |
| **冷却** | `/cooldown/bars` | - | K线根数冷却配置查询 |

#### POST 路由（共10条）

| 分类 | 端点 | Body 参数 | 说明 |
|------|------|-----------|------|
| **TDX** | `/tdx/servers` | `{"host","port"}` | 添加服务器 |
| | `/tdx/servers/delete` | `{"host","port"}` | 删除服务器 |
| | `/tdx/servers/switch` | `{"host","port","force"}` | 切换服务器（force默认true） |
| **共振** | `/resonance/calc` | `{"symbol","cooldown_same","cooldown_opp","signals"}` | 共振计算 + WS广播 |
| | `/debug/broadcast-signal` | `{"symbol","signals"}` | 调试广播信号 |
| **冷却** | `/cooldown/bars` | `{"1d":3,"1w":4,"1M":3}` | 更新K线根数冷却 |
| **数据源** | `/datasource/switch` | `{"source":"pytdx"}` | 切换数据源（仅pytdx） |
| **自选股** | `/watchlist` | `{"symbols":[],"names":{}}` | 更新自选股列表 |
| **扫描** | `/scan/trigger` | - | 手动触发全量信号扫描 |
| **AI** | `/api/ai/action` | `{"action","params"}` | AI 操作前端界面 |

**说明**：
- 所有 POST 请求 Content-Type 为 `application/json`
- POST `/scan/trigger` 同时清空信号去重缓存
- POST `/datasource/switch` 仅接受 `"pytdx"`（TDXQuant 已剥离）
- `/tdx/batch_add` 虽在 GET 路由表，但会读取请求 body
- 不存在 `/log/level` 端点（无需动态日志级别切换）

#### K线前复权

RTS Monitor 对 K 线数据 **始终强制输出前复权**，避免除权除息造成的价格断层影响技术指标（MA、MACD、KDJ 等）。

**数据流：**

```
api_kline/api_intraday → Pytdx 原始K线 → _apply_qianfuquan() → 前复权K线 ✅
```

（TDXQuant 已于 v9.3 剥离，Pytdx 自算前复权为唯一路径）

**核心函数：**

| 函数 | 说明 |
|------|------|
| `_fetch_xdxr_info(market, code)` | 获取除权除息数据，仅取 `category=1`（分红送转配股），1小时缓存（`_xdxr_cache`），锁线程安全 |
| `_apply_qianfuquan(symbol, bars)` | 对 K 线列表依次往前回算：`ex_price=(prev_close - 分红 + 配股×配股价)/(1+送转+配股)` → `factor=ex_price/prev_close` → 累计连乘，调整 open/high/low/close/volume |

**实现要点：**

- 事件日期比较用 **严格小于**（`<`），保证事件当日 K 线不被调整

---

## 股票搜索系统

搜索缓存文件：`search_cache.json`（13244 条 A 股，含拼音首字母索引）

### 评分排行（`api_search`）

搜索按得分降序输出，Watchlist 额外 +50 权重：

| 匹配类型 | 得分 | 示例 |
|---------|------|------|
| 符号精确 | 1000 | `000001`→平安银行 |
| 代码无前缀 | 950 | `600519`→贵州茅台 |
| 名称精确 | 900 | `平安银行` |
| **拼音首字母精确** | **850** | `PAYH`/`payh`→平安银行 |
| 代码前缀 | 800 | `600`→600xxx |
| 名称前缀 | 700 | `招商`→招商银行/招商港口 |
| **拼音前缀** | **650** | `ZS`→中山公用/中色股份 |
| 代码子串 | 500 | `036`→600036 |
| 名称子串 | 400 | `平安`→平安银行/平安电工 |
| 拼音子串 | 350 |

### 搜索数据流

```
用户输入 q
  ↓
① Watchlist（get_scan_list）→ 精确/前缀/拼音/子串 打分 → +50 权重
  ↓
② _SEARCH_CACHE（13244 条磁盘缓存）
     遍历每条：符号匹配 + 名称匹配 + 拼音首字母匹配 → 得分取 max
     拼音字段：预计算首字母（pypinyin），大写存储
  ↓
③ 按得分降序排序 → 返回前 limit 条
  ↓
④ 缓存未就绪 → 异步 _build_cache_async() 从 Pytdx 拉取（深交所+上交所+北交所，含去重）
```

### 缓存构建

| 步骤 | 说明 |
|------|------|
| 构建时机 | 首次搜索且无磁盘缓存时触发后台线程 |
| 数据源 | Pytdx `get_security_list`（分页 100 条/页） |
| 市场 | 深交所(market=0) → 上交所(market=1) |
| A 股过滤 | 代码前缀 `00`/`30`/`002`/`003`/`300` + `60`/`68`/`600`/`601`/`688` + 北交所 `8`/`43`/`83`/`87`/`88` |
| 去重 | `set()` 按 symbol 去重（pytdx 分页可能跨页重复） |
| 持久化 | 构建完成写入 `search_cache.json`，下次启动直接加载 |
| 拼音 | 运行时 `pypinyin` 计算首字母写入缓存 |

### 依赖

- `pypinyin` 0.55.0（已部署到 `D:\Python312\Lib\site-packages\`）
- `search_cache.json`（种子文件由 `gen_search_cache.py` 或 `_build_cache_async()` 生成）
- 前复权公式是 **乘以因子**（`bars[i].close *= cumulative_factor`），而非除以因子
- 成交量（volume）仅用循环调整
- 数据源仅 Pytdx（TDXQuant 已于 v9.3 剥离）

#### 长周期K线（周K/月K）复权陷阱

⚠️ **重要**：周K/月K不能直接在 pytdx 返回的原始周K/月K上做前复权。

**原因**：当除权除息发生在周中（如周三），该周K线的 O/H 取自除权前（≈100），C/L 取自除权后（≈50）。复权判断 `bd < evt_date` 对整根周K线不成立（周K日期≥事件日期），导致 O/H 未被调整。

**修复方案（v9.3）**：`api_kline("1w"/"1M")` 改为先获取 **足够数量的日线** → 日线级别前复权 → `_resample_to_ohlc()` 重采样为周K/月K。

```
pytdx 日线(count*7+30) → _apply_qianfuquan(日线级别) → _resample_to_ohlc() → 周K/月K ✅
```

**`_resample_to_ohlc(daily_bars, period)` 函数**：
- 周K：按 ISO 周分组（Mon~Sun），用最后交易日做日期
- 月K：按自然月分组
- 聚合规则：Open=首日开盘、High=周期内最高、Low=周期内最低、Close=末日收盘、Volume=总成交量
- 返回最后 `count` 根长周期K线

---

## 前端组件说明

### App.tsx

主应用组件，管理：
- 当前股票 `activeSymbol` / 当前周期 `selectedPeriod`
- 信号日志 `signalLog`（最多10000条，IndexedDB 持久化）
- 风控状态回调 `onRiskLevelChange`
- **WebSocket 行情推送**（端口 8766，通过 `connectWebSocket` 连接）
- **防重入锁** `isRefreshingRef`：三个共振/刷新 effect 共用，阻止并发 API 请求
- **后端模式切换**：全量模式（30s定时刷新）vs 增量模式（降频兜底）

### SignalLogRow.tsx

**v9.1 变更：手动共振按钮从左侧边栏移至工具栏最左边，删除 ProfitPanel**

工具栏布局（从左到右）：

```
[⚡手动共振] 刷新时间 | 买卖信号 (N) | 通知消息 | 信号推送 | 搜索... | 筛选 | 自动滚动 | 导出 | 清空
```

包含：
- ⚡ **手动共振按钮**：点击触发立即共振刷新，过程中显示"刷新中..."紫色状态
- 🔄 **共振时间显示**：显示最后一次分时共振的时间戳
- 信号卡片横向滚动列表（最新在右）
  - 状态信号（`sig_type='state'`）：灰色虚线边框，显示「状态」标签，**不显示星级**
  - 普通信号（`sig_type='signal'`）：按方向着色边框，显示星级（`★`）
  - 共振信号：紫色/琥珀色边框，⚡ 图标，三星
- 工具栏：周期筛选、关键词搜索、自动滚动、导出、清空、通知消息设置、Webhook推送
- ★★★ 三星信号触发：CSS 闪烁动画

### KLineChart.tsx

K线图表组件：
- TradingView Lightweight Charts
- **`React.memo` + `areEqual` 浅比较**（v9.7）：防止因 `klines` 数组引用变化触发的无效全量重建，确保 RAF 持续渲染循环稳定工作，K线缩放时信号标记正确跟随
- 信号标记（HTML overlay + RAF 持续渲染）
  - 买入信号：▲ 绿色箭头 + 指标名称 + 星级
  - 卖出信号：▼ 橙色箭头 + 指标名称 + 星级
  - 共振信号：⚡ 紫色闪电 + 指标名称（不重复显示星级）
  - **状态信号**（`sig_type='state'`）：仅有指标名称，**不显示星级**，使用虚线边框 + 低透明度区分
  - 按 level 降级样式：level=0 透明度 30% / level=1 透明度 60% / level≥2 正常
- 十字线详情

### RightPanel.tsx

右侧面板：
- 五档盘口（买1-5 / 卖1-5）
- 资金流向（净流入/外盘/内盘）
- 技术指标迷你块（RSI/KDJ/CCI/WR/DMI/BRAR/VR/ROC/SAR/BOLL）

### TdxSettings.tsx

数据中心设置：
- 服务器列表（内置84个 + 手动添加）
- IP扫描（并发测试）
- 数据源固定为 Pytdx（TDXQuant 已剥离）

### DebugLogPanel.tsx

调试日志面板：
- 虚拟滚动（性能优化）
- 模块级开关
- 复制/导出功能

---

## WebSocket 实时推送 + 事件驱动架构 + 独立信号通知窗口（v9.5→v9.6）

### v9.6 变更概览（2026-05-11）

#### 4个回归问题修复

| 问题 | 根因 | 修复 |
|------|------|------|
| **共振全部失效** | `filterConfirmedSignals` 过滤了 `resonance: true` 的信号；共振数据未正确进入 signalLog | 放行共振信号；`data.resonance` 合并到 `signalLog`，标记 `resonance: true`；删除从未消费的 `_resonanceSignals` 死状态 |
| **K线缩放记忆重置** | `subscribeVisibleLogicalRangeChange` 在 auto-fit 完成前就记录了初始范围 | 双层 `requestAnimationFrame` 嵌套 + `try/catch` fallback，`zoomRestored` 标志位只读不写 |
| **标题栏滚动文字布局** | 固定宽度 `w-[340px]` 导致不同分辨率下溢出 | `flex-1 min-w-0` 自适应 + 内容3份 `translateX(-33.33%)` 15s 平滑滚动 + hover 暂停 |
| **K线和信号视觉同步** | 共振数据未进入 signalLog，K线图和日志框均不可见 | 随共振修复一并解决 |

#### 字段名一致性修复

通知 effect 使用 `(s as any).resonance === true` 检测共振信号，但最初写法用了 `isResonance: true`（驼峰），导致共振信号被当作普通信号触发提示音。
- 统一为 `resonance: true`
- `Signal` 接口添加 `resonance?: boolean`，去除 `as any`
- **铁律**：新增信号标记字段必须 grep 所有引用 pattern（记入 MEMORY.md #21）

#### CooldownGuard 重构

| 改动 | 说明 |
|------|------|
| `_COOLDOWN_BARS` 提升到模块级 | 从 `indicators.py` 函数内部移到模块作用域，线程安全 get/set |
| 仅保留日/周/月 | 移除 1m/5m/15m/30m/60m，这些周期不走CooldownGuard |
| `GET /cooldown/bars` | 返回当前配置 `{"1d":3,"1w":4,"1M":3}` |
| `POST /cooldown/bars` | 更新配置，前端不再走 localStorage |
| 前端死UI删除 | 弹窗左列（K线根数版共振冷却）移除 |

#### CFA 架构集成

- **改前备份协议 v1.2**（TCOR组件）：改重要文件前备份到 `backup_pre_mod/`，写 daily log
- **认知架构文档**：`_memory/_cache/ARCHITECTURE.md` + `_memory/DEVELOPMENT.md`
- **版本迭代规范**：SemVer，三子系统独立版本

#### 增量模式冷却参数读取修复

`/resonance/calc` 的 `cooldown_same`/`cooldown_opp` 只从 POST body 读取，但 Rust proxy 放 URL query string。
修复：先读 `data` 再回退到 `qs`。

#### 确认窗口只读

`confirm_window` 固定为 1（防未来函数），前端改为 `<span>` + `(锁定)` 标记，不可编辑。

---

**端口**: 8766（数据服务器旁路端口，独立于 HTTP 8765）

### 架构演进

```
v9.1 ~ v9.3（定时轮询）
  Python 后端 ──HTTP──→ React 前端
    每 N 秒轮询一次 K线 + 指标，定时器驱动

v9.4（事件驱动）
  Python 后端 ──WebSocket──→ React 前端
    增量信号推送 → 触发 K 线 + 指标更新，事件驱动
                          ↑
                    不再需要定时轮询
```

### 核心流程

```
WebSocket 收到增量信号
  ├─ setManualResonanceTrigger(+1)       → 刷新共振信号列表
  ├─ setSignalLog(追加增量信号)           → 信号日志即时显示
  └─ refreshKlineRef.current?.()         → 立即获取最新K线+指标信号
       │
       ├─ 防重入锁 (klineBusyMapRef)     按 symbol|period 粒度
       ├─ 快照校验 (snap symbol/period/fuquan) 返回后对比当前值
       │   不一致 → 丢弃（防竞态）
       └─ setKlines + setIndicatorCurrents + setSignalLog
```

### 关键实现

#### 1. 所有定时器禁用（v9.4 核心变化）

```typescript
const getKlineInterval  = (_period: string, _mode: string) => 0;
const getResonanceInterval      = (_mode: string) => 0;
const getLongResonanceInterval  = (_mode: string) => 0;
```

增量模式不再需要"兜底定时器"，K 线更新完全由 WebSocket 增量信号事件驱动。

#### 2. useRef 桥接刷新函数

```typescript
const refreshKlineRef = useRef<(() => Promise<void>) | null>(null);

// K线刷新 useEffect 中赋值（每次依赖变化后更新闭包）
refreshKlineRef.current = refreshKlineAndIndicators;

// WebSocket 回调中调用（接收增量信号后）
refreshKlineRef.current?.();
```

#### 3. 防重入锁（细粒度 + 快照校验）

```typescript
const klineBusyMapRef = useRef<Map<string, boolean>>(new Map());

const refreshKlineAndIndicators = async () => {
  // ① 细粒度锁
  const lockKey = `${activeSymbol}|${selectedPeriod}`;
  if (klineBusyMapRef.current.get(lockKey)) return;
  klineBusyMapRef.current.set(lockKey, true);

  // ② 快照当前参数
  const snap = { symbol: activeSymbol, period: selectedPeriod, fuquan: fuquanEnabled };

  try {
    const klineData = await getKline(snap.symbol, snap.period, snap.fuquan);
    // ③ 返回后校验，过期丢弃
    if (snap.symbol !== activeSymbol || snap.period !== selectedPeriod || snap.fuquan !== fuquanEnabled) return;
    setKlines(snap.symbol, klineData);

    const indData = await getIndicators(snap.symbol, snap.period, snap.fuquan);
    if (snap.symbol !== activeSymbol || snap.period !== selectedPeriod || snap.fuquan !== fuquanEnabled) return;
    setIndicatorCurrents(indData.indicators?.current ?? null);
    // 追加信号日志...
  } finally {
    klineBusyMapRef.current.delete(lockKey);  // 释放锁
  }
};
```

> **为什么用 Map 而不是全局布尔锁？** 多只股票运行时，A 股票的刷新不应该阻塞 B 股票。以 `symbol|period` 作为 key，各标的各自独立。

> **为什么返回后还要校验？** 当用户切换周期、切换股票或关闭复权时，`refreshKlineAndIndicators` 可能已经在执行中，返回的数据使用的还是旧参数，直接更新会覆盖正确数据。快照校验让这种情况自动丢弃过期结果。

### 用户切换周期时的更新路径

```
用户点击 "5m" 周期标签
  └→ setSelectedPeriod('5m')
       ├→ K线初始加载 useEffect 触发（依赖 selectedPeriod 变化）
       │    └→ getHistoryKline → setKlines → setError
       │
       └→ 指标加载 useEffect 触发（依赖 activeKlines 变化）
            └→ getIndicators → setIndicatorCurrents → setSignalLog

（同时 WebSocket 推送的 refreshKlineRef.current?.() 因锁+快照校验
  不会干扰初始加载，若快照过期则自动丢弃）
```

### CSP 配置

```json
{
  "security": {
    "csp": "default-src 'self'; connect-src 'self' ws://127.0.0.1:8766 ws://localhost:8766 http://127.0.0.1:8765 http://localhost:8765"
  }
}
```

### 注意事项

⚠️ **历史黑屏根因仍在**：`connectWebSocket()` 依赖 `activeQuote` 对象引用 → 已通过 `useRef` 存储引用修复
⚠️ **依赖信号推送频率**：如果后端增量信号推送间隔过长，K线更新也会相应延迟（无定时器兜底）
⚠️ **WebSocket 自动重连**：断线触发 `onclose` 自动重连，指数退避 `3s→6s→...→30s(max)`，连接成功后重置。断线期间数据暂停更新，无 HTTP 轮询降级（如有需要可追加降级逻辑）

---

### 独立信号通知窗口（v9.5）

**问题**：Windows 系统 Toast 通知在部分机器上被"专注助手"或通知队列拦截，导致信号不弹出。

**方案**：使用 Tauri `WebviewWindow` 创建独立无边框窗口替代系统 Toast。

#### 架构

```
App.tsx（主窗口）
  │ 信号通过通知过滤 → import('./notificationManager').then(m => m.showNotification(...))
  │
  ▼
notificationManager.ts（管理器）
  │ openNotificationWindow() 创建/复用 WebviewWindow(signal-noti)
  │ emit('sig-notify', data) 推送信号数据
  │
  ▼
main.tsx 检测 getWindowLabel() 返回 'signal-noti'
  │ → 渲染 <SignalNotification /> 而非 <App />
  │
  ▼
SignalNotification.tsx（通知窗口）
  │ listen('sig-notify') 实时接收信号
  │ 堆叠卡片、折叠同类、自动消失、拖拽定位
  │ 点击卡片 → emit('sig-notify-click') → 主窗口切换股票
```

#### 文件清单

| 文件 | 作用 |
|------|------|
| `src/lib/notificationManager.ts` | 窗口管理器：创建/复用通知窗口、事件通信、默认右上角定位（x=screenWidth-420, y=60） |
| `src/notification/SignalNotification.tsx` | 通知窗口 UI：堆叠卡片、分组折叠、拖拽、P0/P1/P2 自动消失、排序、点击切股票 |
| `src/main.tsx` | 窗口 label 检测：`getWindowLabel() === 'signal-noti'` 时渲染通知组件 |
| `src-tauri/capabilities/default.json` | 新增 `"windows": ["main", "signal-noti"]` + `core:window:allow-create` 等核心权限 |

#### 通知窗口交互流程

```
信号到达 App.tsx 循环处理
  ├─ 检查 notificationSettings: stars=三星/二星、共振、普通
  ├─ 播放音效
  └─ 异步 import → showNotification(data)
       │
       ├─ 通知窗口不存在 → WebviewWindow 自动创建
       ├─ 通知窗口存在 → show() + setFocus()
       └─ emit('sig-notify', data) 推送信号

SignalNotification.tsx 监听事件
  ├─ 生成 SignalCard（id 含 symbol|date|indicator|direction|period|timestamp）
  ├─ 去重：同 symbol+date+indicator+direction+period 替换旧条目
  ├─ 按优先级 P0 > P1 > P2 排序，同级按时间倒序
  ├─ 同 symbol+indicator+direction 大于1条时折叠显示
  ├─ 悬停暂停消失计时，离开恢复剩余时间
  ├─ 点击卡片 → 切换主窗口股票/周期
  └─ 消失：P0(共振/三星) 180s / P1(三星交易) 180s / P2(二星) 15s
```

#### 优先级定义

| 等级 | 条件 | 消失时间 | 图标 |
|------|------|---------|------|
| P0 | `isResonance \|\| stars >= 3` | 180 秒 | 📈/📉 + ⚡ |
| P1 | `stars >= 2 && sig_type === 'signal'` | 180 秒 | ▲/▼ |
| P2 | `stars >= 2` 其余 | 15 秒 | ▲/▼ |

**注意**：一星信号在 `SignalNotification.tsx` 中直接跳过（`if (d.stars < 2 ...) return`），App.tsx 侧的 `notificationSettings` 也默认排除一星。

#### 窗口权限（capabilities）

```json
{
  "identifier": "default",
  "windows": ["main", "signal-noti"],
  "permissions": [
    "core:default",
    "core:window:allow-create",
    "core:window:allow-close",
    "core:window:allow-show",
    "core:window:allow-set-focus",
    "core:window:allow-start-dragging",
    "core:event:default",
    ...
  ]
}
```

## 通达信客户端集成

### Rust 模块: `tdx_client.rs`

使用 Win32 API：
- `FindWindowW` / `ShowWindow` / `SetForegroundWindow`
- `PostMessageW` 模拟键盘登录

### Tauri Commands（4个）

```rust
cmd_tdx_show()     // 显示通达信窗口
cmd_tdx_hide()     // 隐藏通达信窗口
cmd_tdx_toggle()   // 切换可见性
cmd_tdx_status()   // 获取状态
```

---

## 🗺️ 进化路线图 (Evolution Roadmap)

> **重要性**: 本文档定义RTS Monitor的演进方向、已实现机制和待开发功能。
> **所有新Agent启动时必须检索此章节**，了解系统当前状态和未来规划。

### ✅ 已实现的核心机制 (2026-05-21 确认)

#### 1. 认知架构 (Cognitive Architecture)
- **CFA架构**: Context → Forecast → Action 三阶段认知循环
- **预测驱动**: 从被动检索升级为主动预测（Proactive Cognition）
<!-- 已删除旧版启动协议引用: - **Phase化启动协议**: Phase 1(<3s必做) / Phase 2(首次工作命令)... -->
<!-- 已删除旧版启动协议引用: - **BGE延迟加载**: 向量检索推迟到Phase 3，消除冷启动延迟... -->
- **文档位置**: `ARCHITECTURE.md`, `DEVELOPMENT.md`, `AGENTS.md`

#### 2. 信号系统 (Signal System)
- **4维度分类**: 趋势/动量/量能/形态
- **信号分层**: signal(交易信号) + state(状态信号)
- **维度共振**: ≥2维度同时触发视为共振信号
- **优先级系统**: P0(共振/三星180s) / P1(三星180s) / P2(二星15s)
- **独立通知窗口**: SignalNotification.tsx WebviewWindow，解决Windows专注助手问题
- **去重机制**: symbol+date+indicator+direction+period 唯一键
- **文档位置**: `DEVELOP.md` 信号通知窗口章节

#### 3. 数据架构 (Data Architecture)
- **TDXQuant完全剥离**: 仅使用pytdx数据源
- **前复权自算**: `_apply_qianfuquan()` 唯一路径
- **事件驱动**: WebSocket实时推送替代定时轮询
- **防重入锁**: `klineBusyMapRef` 细粒度并发控制
- **快照校验**: symbol/period/fuquan 三重验证
- **文档位置**: `DEVELOP.md` 技术架构章节

#### 4. 授权系统 (Licensing)
- **Ed25519签名**: Rust层验证，编译期决定
- **10天试用**: 首次运行自动开始
- **设备指纹**: wmic → SHA-256
- **授权GUI**: `scripts/license_gui.py`
- **两级标记**: `CRACKED`/`SIGNALS_CUT` 数据切断
- **文档位置**: `DEVELOP.md` v9.7版本历史

#### 5. 路由架构 (Routing)
- **routes.py独立模块**: GET 31 + POST 10 路由统一管理
- **全链路测试**: `_full_integration_test.py` 28/28通过
- **构建验证**: `build_data_server.bat` 增加routes.py检查
- **文档位置**: `DEVELOP.md` 路由架构章节

### 🔄 待开发/优化功能

#### 高优先级 (P0)
- [ ] **向量库持久化优化**: 当前会话间向量库重建，考虑增量更新
- [ ] **信号回测系统**: 基于历史信号统计胜率/盈亏比
- [ ] **多屏支持**: 主屏监控 + 副屏K线详情
- [ ] **移动端通知**: 企业微信Webhook增强（图片/图表推送）

#### 中优先级 (P1)
- [ ] **指标自定义**: 用户可添加自定义技术指标
- [ ] **策略编辑器**: 可视化策略组合工具
- [ ] **数据导出增强**: 导出信号日志为Excel/PDF
- [ ] **主题切换**: 浅色/深色主题动态切换

#### 低优先级 (P2)
- [ ] **多市场支持**: 港股/美股数据接入
- [ ] **AI预测模型**: 基于历史数据的机器学习预测
- [ ] **社交功能**: 信号分享/策略讨论社区
- [ ] **云同步**: 配置/自选股云端备份

### 📊 技术债务

| 项目 | 影响 | 工作量 | 状态 |
|------|------|--------|------|
| TypeScript严格模式 | 类型安全 | 2天 | 待排期 |
| Rust错误处理统一 | 错误追踪 | 3天 | 待排期 |
| Python异步化 | 性能提升 | 5天 | 调研中 |
| 前端组件拆分 | 可维护性 | 4天 | 待排期 |

### 🔑 关键决策记录 (ADR)

1. **ADR-001**: 选择pytdx而非TDXQuant作为唯一数据源（v9.3）
   - 原因: TDXQuant依赖复杂，pytdx更轻量可控
   - 影响: 所有K线数据通过pytdx获取

2. **ADR-002**: 事件驱动替代轮询（v9.4）
   - 原因: 轮询浪费资源，延迟高
   - 影响: 所有实时数据通过WebSocket推送

<!-- 已删除旧版启动协议引用: 3. **ADR-003**: Phase化启动协议（v9.9+）... -->
   - 原因: BGE冷启动8-15s影响用户体验
   - 影响: 向量检索延迟到Phase 3

4. **ADR-004**: 独立信号通知窗口（v9.5）
   - 原因: Windows专注助手拦截Toast通知
   - 影响: 通知系统改用WebviewWindow

---

## 版本历史

| 版本 | 日期 | 变更 |
|------|------|------|
| **v9.9** | **05-22** | **🗺️ 进化路线图 + 路由架构独立 + 全链路集成测试**（新增进化路线图章节：已实现5大核心机制+待开发功能+技术债务+ADR决策记录；`routes.py` 独立模块，GET 31 + POST 10 路由统一管理；构建脚本验证与优化；`build_data_server.bat` 增加 `routes.py` 存在性检查；全链路集成测试 `_full_integration_test.py` v3.0 28/28 通过；DEVELOP.md 全面同步路由架构/API表/目录结构/测试文档/Proxy数据切断实现状态） |
| **v9.8** | **05-16** | **🔍 BS搜索增强**（拼音首字母匹配 + 评分排行: `PAYH`→平安银行/`ZS`→中山公用等；Watchlist 拼音实时计算；缓存去重 `set()`；`gen_search_cache.py` 同步更新） |
| **v9.7** | **05-12** | **🔐 授权验证系统**（Ed25519+Rust层+编译期决定+10天试用）/ **[休眠授权?] / [授权激活文件选择]** + **proxy层数据切断**（`CRACKED`/`SIGNALS_CUT` 两级原子标记 + 宏检查） + **`filterConfirmedSignals` 修复**（参数类型 `{time}`→`KLine[]`，修复日期范围过滤 + **`KLineChart` `React.memo`**（`areEqual` 浅比较阻止无效全量重建，K线缩放信号跟随） + **授权注册机GUI**（`scripts/license_gui.py` + `build_license_gui.bat`） + **设备指纹采集**（wmic → SHA-256）|
| **v9.6** | **05-11** | **4回归修复**（共振全失效、K线缩放记忆、标题栏滚动文字、K线信号视觉同步）+ **字段名一致性修复**（`isResonance`→`resonance` Signal接口声明）+ **CooldownGuard重构**（`_COOLDOWN_BARS` 提升到模块级 + `GET/POST /cooldown/bars` API + 前端死UI左列删除）+ **增量冷却参数读取修复**（先读data再回退qs）+ **确认窗口前端只读** + **CFA架构集成 v2.2 TCOR v1.2 改前备份协议** + **认知架构文档建立（ARCHITECTURE.md / DEVELOPMENT.md）** |
| **v9.5** | **05-06** | **📟 独立信号通知窗口**：新增 `SignalNotification.tsx` 独立 WebviewWindow 替代系统 Toast 通知，解决 Windows 专注助手/Toast 队列拦截问题；`notificationManager.ts` 窗口管理器（自动创建/右上角定位/事件通信）；`main.tsx` 检测窗口 label 分发渲染（主界面 vs 通知窗口）；**capabilities 权限**：添加 `signal-noti` 窗口权限、`core:window:allow-create`/`allow-set-focus`/`allow-start-dragging`；**通知交互**：右上角滑入、P0 共振/三星 3 分钟自动消失、P2 二星 15 秒、同信号替换、按优先+时间排序、折叠同类信号；卡片点击可切换股票；**信号处理流更新**：App.tsx 信号循环中移除 `toastAgg` 聚合（死代码），改为动态导入 `showNotification` 发送到通知窗口；启动批次保留 `sendToast` 作为降级 |
| **v9.4** | **05-06** | **🔁 事件驱动架构重构**：全面禁用定时轮询（`getKlineInterval`/`getResonanceInterval`/`getLongResonanceInterval` 全部返回0），K线+信号更新改为 WebSocket 增量信号事件驱动；`useRef` 桥接 `refreshKlineAndIndicators` 到 WebSocket 回调；**细粒度防重入锁** `klineBusyMapRef<Map<symbol\|period>>` + **快照校验**（返回后对比 snap symbol/period/fuquan，过期自动丢弃）；**后端模式默认值改为 `incremental`**；**共振周期默认包含月K `'1M'`**；**前复权开关 UI 优化**（文字改为"前复权开关"，紧挨布局）；**信号过滤策略调整**：不再整批过滤，仅丢弃与最后一根未闭合K线日期相同的信号（盘中信号保留）；**跨版本 localStorage 污染修复**：`ensureVersionSync()` 同步版本检查，版本不匹配时清空配置 + IndexedDB，`backendMode` 默认全量 → 增量；**冻结模式修复**：`_THIRDPARTY = None` 避免 pandas 加载冲突；**NeoData token 打包修复**：`.neodata_token` 加入 PyInstaller datas，解决资金流向"token not found" |
| v9.3 | 05-05 | **TDXQuant 完全剥离**：移除后端所有 `tdxquant_bridge` 导入、`_tdxquant_healthy` 健康检查、`/tq/*` 全部端点、TDXQuant 启动初始化线程；`api_kline`/`api_intraday` 简化（仅 pytdx 自算复权无兜底）；`/datasource/status` 不再返回 `tdxquant_available`；`/datasource/switch` 恒置为 pytdx；**前端同步精简**：`App.tsx` 数据源标签改为静态 "PYtdx数据源"；`TdxSettings.tsx` 移除数据源切换按钮和 TDXQuant 状态；`DebugLogPanel.tsx` 移除 `rts.tdxquant` 日志映射；**`tdx_client.rs` 删除**：通达信客户端进程/窗口管理（535行）；**长周期K线复权修复**：`api_kline("1w"/"1M")` 改为日线复权+重采样，避免"除权事件在周中导致O/H未闭合"问题；**文档同步**：开发文档、使用说明、README 更新 |
| v9.1.1 | 05-04 | **信号日志去重机制修正文档**：clarify signalLog dedup key=indicator+date+period+direction，不同指标全保留，无星级筛选； **共振去重 vs 日志去重** 分节说明； **通知推送修复**：防重入锁+待推送队列避免并发循环穿插； **日期排序修复**：日K无时间自动补 15:00； **build_all.bat 修复**：ROBOCOPY 退出码归零避免前端构建被跳过； **应用图标更换**（四周椭圆角） |
| v9.1 | 05-04 | **WebSocket 实时推送**（8766端口）； **黑屏修复**（CSP + activeQuoteRef）； **手动共振按钮迁移**（左侧边栏 → 信号工具栏最左边）； **交易反馈重构**（工具栏ProfitPanel删除 → 冷却弹窗买入/卖出金额输入）； **冷却弹窗重构**（共振冷却和分钟冷却横向两列布局）； **周K信号修复**（indicators.py 收盘确认过滤对1w/1M长周期太激进）； **共振信号修复**（data_server.py /resonance/calc 未定义变量 all_bars）； **定时刷新依赖优化**（移除 manualResonanceTrigger）； **防重入锁** isRefreshingRef； **增量模式降频**（分时120s/长周期300s兜底）； **build_all.bat 一键构建** |
| v9.0 | 05-03 | 人工数据埋点风控系统：ProfitPanel盈亏反馈面板、四级风控等级(Caution/Warning/Locked)、冷却参数配置弹窗简化(移除无效熔断器配置)、交易反馈7档快捷标记 |
| v8.32 | 04-30 | 左侧面板整合：手动共振+后端模式切换一行 |
| v8.31 | 04-30 | 信号系统全面检修：filterConfirmedSignals修复、去重函数加period、冷却机制基于K线根数、IndicatorState增量计算架构 |
| v8.30 | 04-29 | 共振刷新优化：分时周期15秒+长周期60秒；手动共振按钮；后端模式切换（全量/增量）；服务器时间下方显示共振刷新时间 |
| v8.29 | 04-28 | 后台共振刷新：每30秒自动刷新共振周期信号+自动追加日志+企业微信Webhook推送 |
| v8.28 | 04-28 | 信号驱动刷新机制：1分钟定时+共振周期信号驱动+冷却+串行排队+启动全量刷新+信号触发共振 |
| v8.27 | 04-28 | 信号系统重构：维度分类(4维度)+信号分层(signal/state)+维度共振(≥2维度)+共振冷却(可配置)+股票名称同步A股过滤+北交所代码映射修复 |
| v8.25 | 04-27 | 信号日志关键词检索、数据源切换持久化、Pytdx连接持久化、TDXQuant分支money_flow+五档数据修复、股票名称接口、服务器时间显示(`/time`)、技术指标排版(BOLL移辅助区)、Webhook推送自定义(星级别多选+共振过滤)、通知消息弹窗 |
| v8.24 | 04-25 | 系统（环形缓冲区+SSE+tail端点）、模块子logger、Pytdx线程安全、TDXQuant断连重连 |
| v8.22 | 04-24 | 信号日志周期标记、CSV导出、日志10000条 |
| v8.13 | 04-24 | 股价/振幅/换手率筛选条件 |
| v8.9 | 04-23 | 回滚冷却机制、日志模块强化 |
| v8.7 | 04-25 | 通达信客户端集成（内嵌显示、自动登录）、生命周期管理 |
| v8.6 | 04-24 | 信号系统全面升级、新增8个信号指标、信号共振、周期自适应冷却 |
| v8.5 | 04-24 | NeoData 资金流向、`/moneyflow` 接口 |
| v8.4 | 04-24 | TDXQuant 补充数据源、板块列表、选股器 |
| v8.3 | 04-23 | 技术指标模块、信号分级、资金流向 |
| v8.2 | 04-22 | 修复1分钟K线 cat 映射、服务器切换 |
| v8.1 | 04-21 | 增强搜索、修复分钟K时间戳 |

---

*RTS Monitor v9.9 — 股票实时监控与数据分析*
*最后更新: 2026-05-22*
*进化路线图已添加，包含5大已实现核心机制、待开发功能、技术债务和ADR决策记录*