# CFA Agent 故障排查手册

## 1. Agent 启动失败

### 症状
- 计划任务注册后 Agent 未启动
- 日志文件未生成（`C:\Temp\cfa\cfa_agent.log` 不存在）
- `Get-ScheduledTask CFA_Agent` 显示 State: Ready（未运行）

### 诊断流程（P1-P7）

#### P1. 现象确认
```powershell
# 检查日志
type C:\Temp\cfa\cfa_agent.log

# 检查任务状态
Get-ScheduledTask -TaskName "CFA_Agent" | Select-Object TaskName, State
```

#### P2. 手动运行看报错
```powershell
# 直接运行 Agent 脚本
D:\workspace\_memory_\deps_tools\python\python.exe D:\workspace\_memory_\tools\cfa_agent.py
```

常见报错：
- `ModuleNotFoundError: No module named 'zmq'` → 缺 pyzmq
- `ModuleNotFoundError: No module named 'psutil'` → 缺 psutil
- `ModuleNotFoundError: No module named 'watchdog'` → 缺 watchdog

#### P3. 检查 Python 路径
```powershell
# 查看计划任务指向的 Python
Get-ScheduledTask -TaskName "CFA_Agent" | Select-Object -ExpandProperty Actions | Select-Object Execute

# 正确路径应该是：D:\workspace\_memory_\deps_tools\python\python.exe
# 错误示例：C:\Users\Administrator\.local\bin\python3.14.exe（系统 Python，无依赖）
```

#### P4. 检查依赖
```powershell
# 验证嵌入式 Python 依赖
D:\workspace\_memory_\deps_tools\python\python.exe -c "import zmq; import psutil; import watchdog; print('ALL DEPS OK')"
```

#### P5. 修复依赖
```powershell
# 安装缺失的依赖到嵌入式 Python
D:\workspace\_memory_\deps_tools\python\python.exe -m pip install pyzmq psutil watchdog
```

#### P6. 修复计划任务
```powershell
# 删除旧任务
Unregister-ScheduledTask -TaskName "CFA_Agent" -Confirm:$false

# 重新注册（指向嵌入式 Python）
$action = New-ScheduledTaskAction -Execute "D:\workspace\_memory_\deps_tools\python\python.exe" -Argument "D:\workspace\_memory_\tools\cfa_agent.py" -WorkingDirectory "D:\workspace\_memory_\tools"
$trigger = New-ScheduledTaskTrigger -AtLogon
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit 0 -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1)
Register-ScheduledTask -TaskName "CFA_Agent" -Action $action -Trigger $trigger -Settings $settings -RunLevel Highest -Force
```

#### P7. 验证
```powershell
# 手动触发
Start-ScheduledTask -TaskName "CFA_Agent"
Start-Sleep -Seconds 5

# 检查状态
Get-ScheduledTask -TaskName "CFA_Agent" | Select-Object TaskName, State

# 检查日志
Get-Content C:\Temp\cfa\cfa_agent.log -Tail 10
```

---

## 2. 子进程未启动

### 症状
- Agent 运行中，但 gate_daemon 或 _lazy_sync 未运行
- `Get-Process python` 只看到 cfa_agent.py

### 诊断
```powershell
# 查看 Agent 日志
Get-Content C:\Temp\cfa\cfa_agent.log | Select-String "gate_daemon|_lazy_sync"

# 检查脚本是否存在
Test-Path D:\workspace\_memory_\tools\gate_daemon.py
Test-Path D:\workspace\_memory_\tools\_lazy_sync.py
```

### 修复
```powershell
# 重启 Agent（会自动拉起子进程）
Stop-ScheduledTask -TaskName "CFA_Agent"
Start-ScheduledTask -TaskName "CFA_Agent"
```

---

## 3. ZeroMQ 端口占用

### 症状
- 日志显示 `Address already in use` 或 `ZMQError`
- Agent 启动失败

### 诊断
```powershell
# 检查端口占用
netstat -ano | findstr "5555"
netstat -ano | findstr "5556"

# 查看占用进程
Get-Process -Id <PID> | Select-Object Name, Id, Path
```

### 修复
```powershell
# 杀掉占用端口的进程
Stop-Process -Id <PID> -Force

# 重启 Agent
Stop-ScheduledTask -TaskName "CFA_Agent"
Start-ScheduledTask -TaskName "CFA_Agent"
```

---

## 4. GUI 无法连接 Agent

### 症状
- GUI 显示 "Agent 未连接"
- `http://127.0.0.1:8899/api/agent/status` 返回 `{"connected": false}`

### 诊断
```powershell
# 检查 Agent 是否运行
Get-ScheduledTask -TaskName "CFA_Agent" | Select-Object TaskName, State

# 检查 ZeroMQ 端口
netstat -ano | findstr "5555"

# 测试 ZeroMQ 连接
python -c "import zmq; ctx=zmq.Context(); s=ctx.socket(zmq.REQ); s.connect('tcp://127.0.0.1:5555'); s.send_json({'action':'ping'}); print(s.recv_json())"
```

### 修复
```powershell
# 重启 Agent
Stop-ScheduledTask -TaskName "CFA_Agent"
Start-ScheduledTask -TaskName "CFA_Agent"

# 重启 GUI
# 关闭当前 GUI 进程，重新启动
python D:\workspace\_memory_\tools\_gui_server.py
```

---

## 5. 计划任务未注册成功

### 症状
- `schtasks /Query /TN "CFA_Agent"` 返回 "系统找不到指定的文件"
- 注册脚本执行后无输出

### 常见原因
1. **无管理员权限** → 必须以管理员身份运行 PowerShell
2. **火绒拦截** → 关闭火绒系统加固或添加信任
3. **Python 路径错误** → 使用绝对路径
4. **PowerShell 输出被吞** → 用 Python 脚本替代

### 修复
```powershell
# 方案 1：PowerShell 原生 cmdlet（推荐）
$action = New-ScheduledTaskAction -Execute "D:\workspace\_memory_\deps_tools\python\python.exe" -Argument "D:\workspace\_memory_\tools\cfa_agent.py" -WorkingDirectory "D:\workspace\_memory_\tools"
$trigger = New-ScheduledTaskTrigger -AtLogon
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit 0 -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1)
Register-ScheduledTask -TaskName "CFA_Agent" -Action $action -Trigger $trigger -Settings $settings -RunLevel Highest -Force

# 方案 2：Python 脚本
cd D:\workspace\_memory_\tools
python register_admin.py
```

---

## 6. Python 环境混乱

### 症状
- 多个 Python 版本共存
- 依赖装错了 Python
- 计划任务指向错误的 Python

### 诊断
```powershell
# 查看所有 Python 路径
where python
where python3
Get-Command python* -ErrorAction SilentlyContinue | Select-Object Source

# 查看运行中的 Python 进程
Get-Process python* | Select-Object Name, Id, Path, CommandLine

# 查看计划任务指向的 Python
Get-ScheduledTask -TaskName "CFA_Agent" | Select-Object -ExpandProperty Actions | Select-Object Execute
```

### 修复原则
**铁律：CFA 始终使用嵌入式 Python**
- 路径：`D:\workspace\_memory_\deps_tools\python\python.exe`
- 不依赖系统 Python
- 不依赖 uv 管理的 Python
- 所有依赖装到嵌入式 Python

```powershell
# 安装依赖到嵌入式 Python
D:\workspace\_memory_\deps_tools\python\python.exe -m pip install pyzmq psutil watchdog chromadb

# 验证
D:\workspace\_memory_\deps_tools\python\python.exe -c "import zmq; import psutil; import watchdog; import chromadb; print('ALL DEPS OK')"
```

---

## 附录：常用诊断命令

```powershell
# 1. 检查 Agent 状态
Get-ScheduledTask -TaskName "CFA_Agent" | Select-Object TaskName, State

# 2. 查看 Agent 日志
Get-Content C:\Temp\cfa\cfa_agent.log -Tail 20

# 3. 查看 Python 进程
Get-Process python* | Select-Object Id, Path, CommandLine

# 4. 检查端口
netstat -ano | findstr "5555"
netstat -ano | findstr "5556"
netstat -ano | findstr "8899"

# 5. 测试 ZeroMQ
python -c "import zmq; ctx=zmq.Context(); s=ctx.socket(zmq.REQ); s.connect('tcp://127.0.0.1:5555'); s.send_json({'action':'get_status'}); print(s.recv_json())"

# 6. 测试 GUI API
curl http://127.0.0.1:8899/api/agent/status

# 7. 检查依赖
D:\workspace\_memory_\deps_tools\python\python.exe -c "import zmq; import psutil; import watchdog; print('OK')"
```
