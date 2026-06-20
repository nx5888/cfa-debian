# Windows 服务管理
> **来源**: Microsoft SCM API 文档, sc.exe 命令参考, CFA _self_healing.py 实现
> **分类**: windows
> **P-Pass**: P1? P2? P3? P4? P5? P6? P7?
> **日期**: 2026-06-11

## 概述

Windows 服务控制管理器架构、服务生命周期管理、恢复配置、依赖顺序、服务帐户安全性以及 CFA 用于管理代理服务的工具。涵盖 SCM API、sc.exe、PowerShell 服务 cmdlet 和程序化服务控制。

## 内容

### 1. SCM（服务控制管理器）API

SCM（services.exe）管理所有服务状态。关键 API：

```
OpenSCManagerW        -> 打开 SCM 句柄
CreateServiceW        -> 注册新服务
OpenServiceW          -> 打开现有服务句柄
StartServiceW         -> 启动已停止的服务
ControlService        -> 停止/暂停/继续/关闭
ChangeServiceConfigW  -> 修改服务参数
DeleteService         -> 从 SCM 数据库中删除服务
QueryServiceStatusEx  -> 查询当前状态
```

在 PowerShell 中，这些映射到 `New-Service`、`Get-Service`、`Start-Service`、`Stop-Service`、`Set-Service`、`Remove-Service`。

### 2. 服务状态

| 状态 | 值 | 描述 |
|-------|-------|-------------|
| SERVICE_STOPPED | 1 | 服务未运行 |
| SERVICE_START_PENDING | 2 | 服务正在启动 |
| SERVICE_STOP_PENDING | 3 | 服务正在停止 |
| SERVICE_RUNNING | 4 | 服务正在运行 |
| SERVICE_CONTINUE_PENDING | 5 | 继续进行中 |
| SERVICE_PAUSE_PENDING | 6 | 暂停进行中 |
| SERVICE_PAUSED | 7 | 已暂停 |

### 3. 恢复操作

通过 `sc.exe` 或 PowerShell 配置服务故障响应：

```powershell
# sc.exe 语法：sc failure <service> reset=<秒> actions=restart/5000/restart/10000/reboot/60000
sc.exe failure CfAAgent reset=86400 actions=restart/5000/restart/30000/reboot/60000

# PowerShell 等效操作（需要 CIM）
Set-CimInstance -Query "SELECT * FROM Win32_Service WHERE Name='CfAAgent'" `
    -Property @{StartName='LocalSystem'; DesktopInteract=$false}
```

恢复选项：`restart`（重启服务）、`run`（运行命令）、`reboot`（重启机器）。

### 4. 依赖顺序

服务声明依赖关系，以便 SCM 按正确顺序启动它们：

```powershell
sc.exe config CfAAgent depend= RpcSs/Tcpip/eventlog
```

这确保 RPC、TCP/IP 和事件日志服务在 CfAAgent 之前启动。使用 `sc.exe qc <名称>` 查询依赖关系。

### 5. 服务帐户

| 帐户 | 描述 |
|---------|-------------|
| LocalSystem | 本地计算机上权限最高 |
| NetworkService | 以计算机帐户身份使用网络凭据 |
| LocalService | 权限降低，匿名网络访问 |
| 托管服务帐户（gMSA） | 域管理，密码自动轮换 |
| 虚拟帐户 | 每个服务自动管理的帐户 |

CFA 服务以 LocalSystem 身份运行，以获得对性能计数器、事件日志和进程检查的最大访问权限。对于生产环境部署，应转换为 gMSA。

### 6. InstallUtil 和 .NET 服务安装

对于 .NET Windows 服务：

```powershell
C:\Windows\Microsoft.NET\Framework64\v4.0.30319\InstallUtil.exe CfaService.exe
```

CFA 使用原生 PowerShell cmdlet（`New-Service`）而非 InstallUtil，因为所有代理组件都是 Python/PowerShell 脚本。

### 7. sc.exe 命令参考

| 命令 | 示例 | 描述 |
|---------|---------|-------------|
| `sc create` | `sc create CfAAgent binPath="python.exe cfa_agent.py"` | 创建服务 |
| `sc start` | `sc start CfAAgent` | 启动服务 |
| `sc stop` | `sc stop CfAAgent` | 停止服务 |
| `sc delete` | `sc delete CfAAgent` | 删除服务 |
| `sc query` | `sc query CfAAgent` | 显示状态 |
| `sc qc` | `sc qc CfAAgent` | 显示配置 |
| `sc failure` | `sc failure CfAAgent reset=86400 actions=restart/5000` | 设置恢复 |
| `sc sdshow` | `sc sdshow CfAAgent` | 显示安全描述符 |
| `sc setsd` | `sc setsd CfAAgent <SDDL>` | 设置安全描述符 |
| `sc triggerinfo` | `sc triggerinfo CfAAgent start/networkon` | 在网络事件时启动 |

## 对CFA的适用性

- `_self_healing.py` 使用 `sc query` 和 `sc start` 重启代理组件
- `start_dashboard.bat` 封装 sc.exe 实现 9 服务的启动/停止/重启菜单
- CFA 通过事件 ID 7036 监控 `CfAAgent`、`MpsSvc`（防火墙）、`WinDefend`、`BITS` 的服务状态变化
- 设置恢复策略，使关键服务在 5 秒内自动重启

## 参考

- [Service Control Manager](https://learn.microsoft.com/en-us/windows/win32/services/service-control-manager)
- [sc.exe Command Reference](https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/sc-query)
- [Win32_Service WMI Class](https://learn.microsoft.com/en-us/windows/win32/cimwin32provider/win32-service)
- [Service Recovery Actions](https://learn.microsoft.com/en-us/windows/win32/services/recovery-actions)
