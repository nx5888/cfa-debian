# CFA Agent - Phase 1 快速启动指南

> **创建时间**：2026-05-28 02:45
> **当前状态**：Phase 1 骨架代码完成

---

## 一、快速启动

### 1.1 前置要求

```bash
# 安装ZeroMQ Python库
pip install pyzmq
```

### 1.2 启动Agent

```bash
# 进入tools目录
cd d:\workspace\_memory_\tools

# 启动Agent（前台运行）
python cfa_agent.py

# 应该看到类似输出：
# 2026-05-28 02:45:00 - cfa_agent - INFO - Authority state machine initialized (AUTONOMOUS)
# 2026-05-28 02:45:00 - cfa_agent - INFO - ZeroMQ REP socket bound to ipc:///tmp/cfa_agent_rep
# 2026-05-28 02:45:00 - cfa_agent - INFO - ZeroMQ PUB socket bound to ipc:///tmp/cfa_agent_pub
# 2026-05-28 02:45:00 - cfa_agent - INFO - CFA Decision Engine initialized
# 2026-05-28 02:45:00 - cfa_agent - INFO - Starting decision engine main loop...
```

### 1.3 测试通信

另开一个终端：

```bash
# Windows PowerShell
cd d:\workspace\_memory_\tools

# 运行测试（待创建）
python test_cfa_agent.py
```

### 1.4 停止Agent

```bash
# Ctrl+C 优雅退出
# 应该看到：
# 2026-05-28 02:50:00 - cfa_agent - INFO - Received signal 2
# 2026-05-28 02:50:00 - cfa_agent - INFO - Stopping decision engine...
# 2026-05-28 02:50:00 - cfa_agent - INFO - Decision engine stopped
```

---

## 二、文件说明

### 2.1 核心文件

```
tools/
├── cfa_agent.py              # CFA决策引擎（常驻后台进程）
├── test_cfa_agent.py         # 测试脚本（待创建）
├── _gui_server.py            # GUI后端（Phase 1需修改集成ZeroMQ）
└── CFA-GUI.spec              # PyInstaller打包配置
```

### 2.2 日志文件

```
/tmp/cfa/
├── cfa_agent.log             # Agent运行日志
└── audit_20260528.jsonl      # 操作审计日志（Phase 2）
```

---

## 三、Phase 1 当前功能

### ✅ 已实现

- [x] 控制权状态机（AUTONOMOUS/HUMAN_OVERRIDE/EMERGENCY_STOP）
- [x] ZeroMQ REQ/REP通信（GUI查询）
- [x] ZeroMQ PUB/SUB通信（Agent推送）
- [x] 心跳机制（GUI连接管理）
- [x] 优雅退出（SIGTERM/SIGINT处理）
- [x] 日志系统（文件+控制台）

### ⏳ Phase 2实现

- [ ] osquery查询集成
- [ ] FCG认知污染检测
- [ ] 交易信号生成
- [ ] 知识库状态监控
- [ ] 操作审计日志
- [ ] 资源锁机制

---

## 四、架构定位

### RTS vs CFA Agent

| 组件 | 职责 | 是否执行交易 |
|------|------|-------------|
| **RTS** | 信号生成软件 | ❌ 不执行交易 |
| **CFA Agent** | 信号管理+策略调度 | ❌ 不执行交易 |
| **交易平台** | 实际交易执行 | ✅ 用户手动操作 |

### 紧急熔断机制

```
EMERGENCY_STOP触发：
  1. 暂停信号生成（停止osquery查询）
  2. 停止策略计算（停止FCG检测）
  3. 推送告警到GUI
  
⚠️ 不涉及：
  - 取消订单（RTS不执行交易）
  - 冻结交易平台（用户独立操作）
```

---

## 五、下一步计划

### Week 1（当前）

- [ ] 创建 `test_cfa_agent.py` 测试脚本
- [ ] 验证ZeroMQ通信正常
- [ ] 验证控制权状态机切换
- [ ] 验证心跳超时机制

### Week 2

- [ ] 修改 `_gui_server.py` 集成ZeroMQ
- [ ] GUI添加控制权状态显示
- [ ] GUI添加"接管控制"按钮
- [ ] 端到端测试

---

## 六、常见问题

### Q1: ZeroMQ 跨平台绑定

**Windows**（自动使用TCP）：
```python
rep_socket.bind("tcp://127.0.0.1:5555")
pub_socket.bind("tcp://127.0.0.1:5556")
```

**Linux/macOS**（自动使用Unix Socket，性能更优）：
```python
rep_socket.bind("ipc:///tmp/cfa_agent_rep")
pub_socket.bind("ipc:///tmp/cfa_agent_pub")
```

> cfa_agent.py 已内置平台判断，无需手动配置。

### Q2: 日志目录

- **Windows**: `%TEMP%\cfa\`（如 `C:\Users\Admin\AppData\Local\Temp\cfa\`）
- **Linux/macOS**: `/tmp/cfa/`

### Q3: 端口占用

如果提示地址已占用，检查是否有旧的Agent进程：

```bash
# Linux/macOS
ps aux | grep cfa_agent
kill -9 <PID>

# Windows
tasklist | findstr python
taskkill /F /PID <PID>
```

---

**文档版本**：v1.0  
**最后更新**：2026-05-28 02:45  
**负责人**：CFA Agent Team
