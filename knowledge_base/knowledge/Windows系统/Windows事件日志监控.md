# Windows 事件日志监控
> **来源**: Microsoft 安全事件日志参考, CFA 项目实现
> **分类**: windows
> **P-Pass**: P1? P2? P3? P4? P5? P6? P7?
> **日期**: 2026-06-11

## 概述

CFA 安全栈所使用的 Windows 事件日志监控综合参考。涵盖关键事件 ID（4624、4625、4688、4697、1102、7036）、Windows 事件跟踪（ETW）基础知识、基于 PowerShell 的事件转发以及集中式安全监控的收集策略。

## 内容

### 1. 基本安全事件 ID

| 事件 ID | 日志名称 | 描述 | 严重级别 |
|----------|----------|-------------|----------|
| 4624 | Security | 成功登录 | 信息 |
| 4625 | Security | 失败登录（审核） | 高 |
| 4634 | Security | 注销 | 信息 |
| 4648 | Security | 使用显式凭据登录 | 中 |
| 4672 | Security | 为新登录分配特殊权限 | 中 |
| 4688 | Security | 创建新进程（审核） | 高 |
| 4697 | Security | 安装服务 | 严重 |
| 4700/4701 | Security | 计划任务启用/禁用 | 中 |
| 4719 | Security | 审核策略更改 | 严重 |
| 1102 | Security | 审核日志被清除 | 严重 |
| 7036 | System | 服务状态更改（启动/停止） | 中 |

#### 4624 —— 成功登录

```powershell
Get-WinEvent -FilterHashtable @{LogName='Security'; Id=4624} -MaxEvents 10 |
    Select-Object TimeCreated,
        @{N='User';E={$_.Properties[5].Value}},
        @{N='LogonType';E={$_.Properties[8].Value}},
        @{N='SourceIP';E={$_.Properties[18].Value}}
```

登录类型：2=交互式、3=网络、4=批处理、5=服务、7=解锁、8=网络明文、9=新凭据、10=远程交互式、11=缓存交互式。

#### 4625 —— 失败登录

检测暴力破解：在 5 分钟窗口内按 `SourceIP` 分组，计数超过 10 次。

#### 4688 —— 进程创建

需要启用"审核进程创建"策略（GPO：高级审核策略 > 详细跟踪）。如果启用了"在进程创建事件中包含命令行"，则会包含命令行信息。

#### 4697 —— 服务安装

任何 `sc create`、`New-Service` 或注册 Windows 服务的安装程序都会触发此事件。CFA 将其视为 P4/P5 警报。

#### 1102 —— 日志被清除

表示攻击者正在清理痕迹。CFA 立即升级为 P1。

### 2. Windows 事件跟踪（ETW）

ETW 提供低开销的内核级跟踪。CFA 尚未直接使用 ETW，但通过以下方式间接使用：

- PowerShell 的 `Get-WinEvent`（基于 ETW）
- 通过安全日志进行进程跟踪（4688）
- 性能计数器收集（以 ETW 作为传输层）

关键安全相关的 ETW 提供程序：

```
Microsoft-Windows-Kernel-Process           # 进程创建/终止
Microsoft-Windows-Kernel-File              # 文件 I/O 操作
Microsoft-Windows-Kernel-Network           # TCP/UDP 发送/接收
Microsoft-Windows-TCPIP                    # 网络栈事件
Microsoft-Windows-Sysmon                   # Sysinternals Sysmon（如已安装）
```

### 3. PowerShell 事件转发

```powershell
# 源计算机：配置 WinRM 并设置转发订阅
wecutil qc   # 配置 Windows 事件收集器服务

# 创建订阅（拉取模式）
$subscription = @"
<Subscription xmlns="http://schemas.microsoft.com/2006/03/windows/events/subscription">
    <SubscriptionId>CfaSecurityEvents</SubscriptionId>
    <Query><![CDATA[
        <QueryList>
            <Query Id="0">
                <Select Path="Security">*[System[(EventID=4624 or EventID=4625 or EventID=4688)]]</Select>
            </Query>
        </QueryList>
    ]]></Query>
    <Delivery Mode="Pull">
        <Batching>
            <MaxItems>50</MaxItems>
            <MaxLatencyTime>30000</MaxLatencyTime>
        </Batching>
    </Delivery>
</Subscription>
"@

$subscription | Out-File -FilePath "$env:TEMP\sub.xml" -Encoding utf8
wecutil cs "$env:TEMP\sub.xml"
```

### 4. CFA 中的收集策略

CFA 通过两个层级收集事件：

- **轮询**（每 30 秒）：`Get-WinEvent -FilterHashtable @{LogName='Security'; StartTime=$lastPoll}` —— 轻量级，无需代理。
- **推送**（实时）：基于订阅的转发到端口 8899 上的 CFA 收集器服务。

事件会被丰富以下信息：主机名、收集时间戳、进程祖先链以及 CFA 严重级别评级（P1--P7）。

| 事件 | CFA 操作 |
|-------|-----------|
| 1102（日志被清除） | 立即 P1 警报，写入 WriteIntent 日志 |
| 4625 在 5 分钟内超过 10 次 | P2 —— 检测到暴力破解，触发蜜罐 |
| 4697 | P4 —— 新服务，标记为需审查 |
| 4688 带有已知恶意哈希 | P1 —— 恶意进程 |
| 7036（服务停止） | P5 —— 检查服务是否在允许列表中 |

## 对CFA的适用性

CFA 的 `_perception.py` 模块包含一个日志监控线程，用于监视安全日志中的关键事件。`_honeypot.py` 模块检查 4625 事件以检测扫描活动。事件收集会馈送到与 `_fcg_engine.py` 用于认知周期处理的同一事件总线中。

## 参考

- [Microsoft Security Audit Events](https://learn.microsoft.com/en-us/windows/security/threat-protection/auditing/security-auditing-overview)
- [Advanced Audit Policy Configuration](https://learn.microsoft.com/en-us/windows/security/threat-protection/auditing/advanced-security-auditing)
- [ETW Documentation](https://learn.microsoft.com/en-us/windows/win32/etw/event-tracing-portal)
- [Windows Event Collector](https://learn.microsoft.com/en-us/windows/win32/wec/windows-event-collector)
