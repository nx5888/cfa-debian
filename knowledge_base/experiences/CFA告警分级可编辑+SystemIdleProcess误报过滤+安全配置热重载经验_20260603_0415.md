# CFA告警分级可编辑 + System Idle Process误报过滤 + 安全配置热重载经验

> **归档时间**: 2026-06-03 04:15
> **重要性**: high
> **标签**: 告警分级, alert_levels, 误报过滤, System Idle Process, 热重载, SelfAwareness, 感知层
> **摘要**: 修复安全Tab告警分级配置只读不可编辑、System Idle Process空闲率误报为高CPU、self_awareness.json修改需重启Agent才生效三个问题

---

## 问题一：System Idle Process CPU 误报

### 症状
Agent持续推送"进程异常：System Idle Process CPU=674.7%"告警。

### 根因
- `_perception.py` 的 `detect_anomalous_processes()` 对任何 `cpu_percent > 80` 的进程都标记为 `high_cpu`
- Windows 的 System Idle Process 的 CPU 值实际表示**空闲时间百分比**（多核最高 800%），不是真正的 CPU 占用
- 感知层没有对该进程做任何豁免

### 修复
`_perception.py:179` 在 high_cpu 检测中加入跳过逻辑：
```python
if name.lower() in ('system idle process', 'idle'):
    continue
```

### 教训
`detect_anomalous_processes()` 没有任何进程白名单/豁免机制。所有进程一视同仁触发告警。建议后续加上通用豁免列表（可从 `self_awareness.json` 读取），而不是硬编码特定进程名。

---

## 问题二：告警分级配置 UI 只读不可编辑

### 症状
安全管理系统 Tab 的「告警分级配置」卡片只显示 tag 标签（如「🔇 静默」「📢 推送」），没有任何编辑控件。用户无法通过 UI 调整告警等级。

### 根因
`agent.html` 的告警分级渲染代码（`loadSecurity()` 中）是纯展示逻辑：
```javascript
// 只读展示
lHtml += `<span class="tag ...">${levelNames[level]}</span>`;
```
没有下拉框、没有复选框、没有保存按钮。

### 修复
1. 将 tag 标签替换为 `<select>` 下拉框（🔇 静默/📝 本地/📢 推送/🚨 断网）
2. 每个告警类型加推送复选框
3. 变更即调用 `saveFullConfig()` 写入 `self_awareness.json`
4. 顶部提示文字：「修改后自动保存，60秒内热生效（或点立即重载）」

### 教训
所有配置项必须遵循 **读写对称** 原则：能显示的必须能编辑。只读展示而不提供编辑入口，等于功能不存在。

---

## 问题三：安全配置修改需重启 Agent 才生效

### 症状
即使用户手动编辑 `self_awareness.json` 或通过 API 保存，`alert_levels` 的变化不会影响告警路由。Agent 依然按旧配置推送。

### 根因
- `SelfAwareness` 类在 `__init__` 时调用一次 `_load_config()`，**永不再读磁盘**
- `_get_alert_level()` 读取的是 `self._self_awareness.config['alert_levels']['rules']`，这个引用从未更新
- Agent 虽然每 60 秒有一个配置热更新循环（`AgentConfigManager.reload_from_file()`），但它读的是 `_cache/agent_config.json`，**不是** `self_awareness.json`

### 修复链（3层）

| 层 | 文件 | 修改 |
|----|------|------|
| 数据层 | `_self_awareness.py` | 新增 `reload()` 方法，重新调用 `_load_config()` |
| Agent层 | `cfa_agent.py` | 60秒热循环中联动 `self._self_awareness.reload()`；新增 `reload_security_config` 命令处理器 |
| API层 | `_gui_server.py` | 新增 `POST /api/security/config/reload` 端点；`POST /api/security/config` 保存后自动通知 Agent 重载 |

### 教训
**配置系统最常犯的错误：启动时加载一次就当作永远。** 任何 JSON 配置文件只要有运行时修改的可能，就必须提供热重载机制。最佳实践：

1. 保存时通知 -> 即时重载（`saveFullConfig()` → `reload_security_config`）
2. 定时检查 -> 保底重载（60秒循环）
3. 用户手动 -> 强制重载（`POST /api/security/config/reload`）

---

## 相关文件

- `D:\workspace\_memory_\tools\_perception.py` — System Idle Process 过滤（第179行）
- `D:\workspace\_memory_\tools\_self_awareness.py` — `reload()` 方法（第65行）
- `D:\workspace\_memory_\tools\cfa_agent.py` — 热循环联动 + 重载命令（第835行、2003行）
- `D:\workspace\_memory_\tools\_gui_server.py` — `/api/security/config/reload` 端点（第1164行）
- `D:\workspace\_memory_\tools\dist\gui\agent.html` — 告警分级下拉框 + 推送复选框 + 立即重载链接
