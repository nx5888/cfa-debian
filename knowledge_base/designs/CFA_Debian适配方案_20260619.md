# CFA Debian 移植报告

> 创建日期：2026-06-19
> 状态：已完成 ✅
> 作者：工作狂魔

---

## 一、最终结果

**CFA 认知操作系统已成功移植到 Debian Linux。**

```
cfa_agent.py   ✅  主进程管理器
gate_daemon.py ✅  门控守护进程  
start_gui.py   ✅  GUI 前端 (:8899)
```

**健康评分: 100% 🟢** — Agent 在线、记忆系统正常、向量库正常、缓存正常、FCG 活跃

---

## 二、清理的 Windows 残留（~12 GB）

| 项目 | 大小 | 说明 |
|------|------|------|
| `deps_tools/python/` | 4.5 GB | Windows 嵌入式 Python 3.10 |
| `deps_tools/_site/` | 3.5 GB | Windows .pyd 编译包 |
| `tools/dist/CFA-GUI/` | 4.0 GB | PyInstaller 打包的 exe + .dll |
| `tools/plink.exe` | 1 MB | Windows SSH 工具 |
| 22 个 `.bat` 文件 | - | 批处理脚本 |

---

## 三、核心修复

### 3.1 ZMQ 通信地址不匹配 ⭐（最关键）

**现象：** Agent 运行时 GUI 始终显示 "离线"
**根因：** `cfa_agent.py` Linux 分支用 `ipc://` 地址，`_gui_server.py` 的 `AgentClient` 写死 `tcp://`

| 组件 | Windows | Linux (改前→改后) |
|------|---------|-------------------|
| `cfa_agent.py` | `tcp://127.0.0.1:5555` | `ipc:///tmp/cfa_agent_rep` ✅ 本来正常 |
| `_gui_server.py AgentClient` | `tcp://127.0.0.1:5555` | **`tcp://`→`ipc://`** ✅ 修复 |

**修复：** `_gui_server.py` 第 241 行加平台判断

```python
if sys.platform == "win32":
    self._rep_addr = "tcp://127.0.0.1:5555"
else:
    self._rep_addr = "ipc:///tmp/cfa_agent_rep"
```

### 3.2 `num_handles()` → `num_fds()` （2处）

| 文件 | 行号 | 修复 |
|------|------|------|
| `cfa_agent.py` | 1905 | `num_handles() if os.name == 'nt' else num_fds()` |
| `_gui_server.py` | 1006 | 同上 |

### 3.3 `start_gui.py` 硬编码 `_site/` 路径

- 原：`_deps_site = _deps_tools / "_site"`
- 修：Linux 下指向 `_site/`（原名 `_site_debian/` 已合并）

### 3.4 代码精简

| 文件 | 改法 |
|------|------|
| `_bootstrap.py` | 移除 embedded Python 重定向、平台分支 |
| `_ensure.sh` | 移除双模式（embedded Python / system Python） |
| `cfa-ctl.sh` | 路径修正，移除 `_debian` 标记 |

---

## 四、目录结构（最终）

```
_memory_/
├── deps_tools/
│   ├── _site/              # Linux 依赖（仅 pyzmq，其余复用系统包）
│   ├── _bootstrap.py       # 精简版 Linux 自举
│   ├── _ensure.sh          # Linux 安装脚本
│   ├── cfa-ctl.sh          # 控制脚本 {start|stop|status|restart|install}
│   ├── cfa-agent.service   # systemd 服务（cfa_agent 主进程）
│   ├── cfa-gui.service     # systemd 服务（GUI 兜底）
│   ├── cfa.env             # 环境变量
│   └── requirements.txt    # 依赖清单
├── tools/
│   ├── cfa_agent.py        # 主进程管理器
│   ├── gate_daemon.py      # 门控守护进程
│   ├── start_gui.py        # GUI 启动脚本
│   ├── _gui_server.py      # FastAPI GUI 服务
│   └── ...                 # 其它 60+ 脚本（零改动）
├── logs/
│   └── cfa-agent.log
└── knowledge_base/
```

## 六、Session 2：API 端点和模型链优化（2026-06-19）

### 6.1 API 主端点迁移

| 项目 | 改前 | 改后 |
|------|------|------|
| 主 API 主机 | `127.0.0.1:8080` (本地 Chat2API) | `10.0.0.11:8080` (VM Chat2API) |
| API Key | `sk-QpaJZdctziX4dRI7hndzrSH...` | `sk-Pt4v9XsKk0cVH7DyrzCt3ztb...` |
| Fallback | `100.118.135.19:8080` | `100.118.135.19:8080` (不变) |
| `127.0.0.1` 兜底 | ✅ 存在 | ❌ 完全移除 |

**涉及文件**：`_qapi_config.py`, `_fcg_gate.py`, `_code_review_gateway.py`, `_language_module.py`, `_open_accel.py`, `_rts_config.py`, `_ripple.py`, `DEVELOP.md`

### 6.2 模型链实测更新

VM `10.0.0.11:8080` 上线 23 个模型，实测可用 14 个：

| 状态 | 模型 | 速度 |
|------|------|------|
| ✅ | deepseek-v4-pro | **1.0s** ⭐盘古首选 |
| ✅ | deepseek-v4-flash | **2.1s** ⭐盘古次选 |
| ✅ | deepseek-v4-pro-think | **1.2s** |
| ✅ | deepseek-v4-flash-search | **1.0s** |
| ✅ | Qwen3.5-Flash | **1.8s** |
| ✅ | Qwen3.7-Max | 主力强推理 |
| ✅ | Qwen3.6, Qwen3-Max, Qwen3-Coder | 全部可用 |
| ✅ | GLM-5.1 | 可用 |
| ❌ | Kimi-K2.6 / MiMo 全系 | 超时/500 |
| ❌ | GLM-5-Turbo / GLM-4.7 | 返回错误 |

**模型链优先级**：`deepseek-v4-pro` → `deepseek-v4-flash` → `Qwen3.7-Max` → `Qwen3.6` → `GLM-5.1`

### 6.3 蜜罐 8080 端口移除

Chat2API 已占用 8080 端口，蜜罐监听冲突 → 从 3 处移除：

| 位置 | 类型 |
|------|------|
| `config/self_awareness.json` `honeypot_ports` | 运行时配置 |
| `tools/_honeypot.py` `DEFAULT_PORTS` | 默认端口列表 |
| `tools/_honeypot.py` `_fallback_ports` | 绑定失败降级列表 |

### 6.4 前端认证 Bug 修复

**现象**：对话页发送「认证」后显示"连接错误: Cannot set properties of null"
**根因**：`sendChat()` 成功后调用 `updateAuthBadge()`，该函数访问 `doc('authStatus')` / `doc('authDetail')`，但授权 tab 懒加载未展开时 DOM 元素不存在
**修复**：`agent-auth.html:updateAuthBadge()` 所有 `doc()` 调用加 `if (el)` 空值保护；`agent.html:sendChat() catch` 加 `if (_bubble)` 保护

### 6.5 自启动配置（supervisord）

容器使用 supervisord（非 systemd），已添加：

```
/etc/supervisor/conf.d/supervisord.conf
└── [program:cfa-agent]
    ├── command: /app/venv/bin/python3 tools/cfa_agent.py
    ├── autostart: true
    ├── autorestart: true
    └── priority: 15
```

容器重启后自动拉起 cfa_agent，由其内部管理 gate_daemon + gui 子进程。

### 6.6 全部改动清单

| 文件 | 改动 |
|------|------|
| `tools/_qapi_config.py` | 主 API → 10.0.0.11，API key 统一，模型链重配，AVAILABLE_MODELS 实测更新 |
| `tools/_fcg_gate.py` | 默认 host → 10.0.0.11 |
| `tools/_code_review_gateway.py` | 默认 host → 10.0.0.11 |
| `tools/_language_module.py` | 硬编码 fallback tuple → 10.0.0.11 |
| `tools/_open_accel.py` | 代理后端 → 10.0.0.11:8080 |
| `tools/_rts_config.py` | fallback URL → 10.0.0.11:8080 |
| `tools/_ripple.py` | 注释更新 |
| `.opencode/skills/dual_brain_repair/SKILL.md` | 互搏对象 → 10.0.0.11:8080 |
| `skills/qwen_api/SKILL.md` | 去掉 127.0.0.1 兜底行，模型链更新 |
| `config/self_awareness.json` | 蜜罐端口去掉 8080 |
| `tools/_honeypot.py` | 默认端口/降级端口去掉 8080 |
| `tools/dist/gui/agent-auth.html` | `updateAuthBadge()` 加空值保护 |
| `tools/dist/gui/agent.html` | `sendChat()` catch 加空值保护 |
| `DEVELOP.md` | API 主机历史记录修正 |
| `/etc/supervisor/conf.d/supervisord.conf` | 新增 `[program:cfa-agent]` 自启动 |

## 七、验证记录 (Session 2)

| 时间 | 步骤 | 结果 |
|------|------|------|
| 19:11 | 首次启动，三进程跑起 | ✅ gate+agent+gui |
| 19:11 | ZMQ 地址不对，GUI 搜不到 agent | ❌ agent 离线 |
| 19:20 | 修复 IPC 地址，重启 | ❌ 路径写错丢掉了 agent_metrics |
| 19:24 | 修复 num_handles，再次重启 | ✅ 100% 健康，Agent 在线 |

**最终健康检查确认：**

```
健康分: 100
Agent内存: 15/15 ('124MB')
Agent在线: 10/10 ('在线')
向量命中: 20/20 ('命中率 100.0%')
缓存命中: 15/15 ('命中率 100%')
运行态: 10/10 ('FULL')
FCG活跃: 10/10 ('健康')
```
