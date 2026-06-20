# Windows安全日志记录
> **来源**: Microsoft Windows安全事件文档  
> **类别**: security（安全）  
> **P-Pass**: P1✓ P2✓ P3✓ P4✓ P5✓ P6✓ P7✓
> **日期**: 2026-06-11

## 摘要
Windows安全事件日志（Security Event Logging）为入侵检测和取证分析提供关键的遥测数据。最核心的事件涵盖身份验证、进程创建、服务安装、注册表更改和审计策略修改。

## 内容
### 登录/注销事件
- **事件4624（登录成功）**：记录用户、登录类型（交互式Interactive=2、网络Network=3、批处理Batch=4、服务Service=5、解锁Unlock=7、远程交互式RemoteInteractive=10）、源IP、进程、登录GUID
  - 关键字段：`LogonType`、`TargetUserSid`、`TargetUserName`、`WorkstationName`、`IpAddress`、`ProcessId`
  - 告警：来自意外外部IP的LogonType 10；特权账户在非工作时间登录
- **事件4625（登录失败）**：结构与4624相同，附加失败原因代码
  - `SubStatus`代码：0xC0000064（用户名错误）、0xC000006A（密码错误）、0xC000023A（账户已锁定）
  - 告警：5分钟内来自单个IP超过5次失败（暴力破解）；跨多个账户的失败峰值（密码喷洒）
- **事件4634（注销）**：与4624关联计算会话持续时间
- **事件4647（发起方注销）**：用户手动注销

### 进程创建（事件4688）
- **关键字段**：`ProcessId`、`ProcessName`、`ParentProcessId`、`ParentProcessName`、`CommandLine`、`TokenElevationType`
- **可疑模式**：`cmd.exe`或`powershell.exe`由`winword.exe`、`excel.exe`、`outlook.exe`生成
- **TokenElevationType**：1=默认（Default）、2=完整（Full，已提权）、3=受限（Limited，UAC拒绝）——意外的提权行为可疑
- **审计要求**：通过高级审计策略（Advanced Audit Policy）中的`Detailed Tracking > Audit Process Creation`启用；通过`Administrative Templates > System > Audit Process Creation`包含命令行

### 服务安装（事件4697）
- **字段**：`ServiceName`、`ImagePath`、`ServiceType`、`StartType`、`AccountName`
- **告警**：从`%TEMP%`或`%APPDATA%`路径安装的服务；以`SYSTEM`身份启动且无MSI签名的服务
- **持久化指标**：服务是常见的持久化机制（T1543.003）

### 注册表更改
- **事件**：4657（注册表值修改）、4663（注册表键访问）
- **需监控的注册表路径**：
  - `HKLM\SYSTEM\CurrentControlSet\Services`——服务持久化
  - `HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Run`——自动启动
  - `HKCU\Software\Microsoft\Windows\CurrentVersion\Run`——用户级自动启动
  - `HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Image File Execution Options`——调试挂钩
- **告警**：非安装程序进程修改Run键；在维护窗口之外更改Services键

### 审计策略配置
- **事件4719（审计策略已更改）**：检测审计类别何时被禁用或修改
- **事件4902（每用户系统审计策略已更改）**：每用户审计覆盖
- **事件4907（对象上的审计设置已更改）**：文件/注册表上的系统访问控制列表（SACL）修改
- **告警**：任何禁用`Audit Process Creation`或`Audit Logon Events`的行为——攻击者防御规避（T1562.002）

## 对CFA的适用性
- `_perception.py`已监控进程，可扩展为通过`Get-WinEvent`从Windows事件日志解析事件4688
- CFA应在部署时启用高级审计策略：登录/注销、进程创建（含命令行）、服务安装、注册表更改
- 事件4624/4625关联输入到`_storm_policy.py`——认证失败峰值升级为强制审批（MANDATORY_GATE）模式
- 事件4719检测触发`_self_healing.py`恢复审计策略并通过仪表板发出告警
- `_write_intent_log.py`应将安全事件异常捕获为结构化记录，附带事件ID便于筛选

## 参考资料
- Microsoft 365安全：《Windows安全事件》—— docs.microsoft.com
- MITRE ATT&CK T1562.002：削弱防御——禁用Windows事件日志
- NSA/CISA：《网络安全技术报告——Windows事件日志记录》
- PowerShell：`Get-WinEvent -FilterHashtable @{LogName='Security'; ID=4624,4625}`
