# Windows 文件系统监控
> **来源**: Microsoft NTFS 文档, FileSystemWatcher API, CFA 文件完整性监控实现
> **分类**: windows
> **P-Pass**: P1? P2? P3? P4? P5? P6? P7?
> **日期**: 2026-06-11

## 概述

CFA 用于文件完整性监控的 Windows 文件系统变更检测技术。涵盖 NTFS USN 日志、.NET FileSystemWatcher、通过 SACL 进行 ACL 审核、用于备份和取证的卷影副本，以及监控 9386 个文件的 CFA 文件监控架构。

## 内容

### 1. NTFS USN 日志

更新序列号（USN）日志是每个卷的 NTFS 功能，在文件系统驱动程序级别记录每个文件变更。

```powershell
# 通过 fsutil 查询 USN 日志
fsutil usn enumdata 1 0 1 C:
fsutil usn readjournal C:

# PowerShell —— 通过 WMI 读取日志（有限制）
Get-CimInstance -Namespace root\cimv2 -ClassName Win32_Volume |
    Select-Object DriveLetter, SerialNumber, @{N='USN';E={$_.DeviceId}}
```

USN 记录包含：USN、FileReferenceNumber、原因标志（DATA_EXTEND+FILE_CREATE、DATA_OVERWRITE、RENAME_NEW_NAME、SECURITY_CHANGE 等）、时间戳、FileName。

CFA 在 FileSystemWatcher 事件因高负载而丢失时，使用 USN 日志作为后备验证源。

### 2. FileSystemWatcher（.NET）

CFA 的 `_file_watch.py` 封装了 `System.IO.FileSystemWatcher` 以实现实时变更通知：

```powershell
$watcher = New-Object System.IO.FileSystemWatcher
$watcher.Path = 'D:\workspace\_memory_'
$watcher.IncludeSubdirectories = $true
$watcher.NotifyFilter = [System.IO.NotifyFilters]::FileName -bor [System.IO.NotifyFilters]::LastWrite
$watcher.Changed += { Write-Host "变更: $($Event.SourceEventArgs.Name)" }
$watcher.EnableRaisingEvents = $true
```

限制：
- 缓冲区溢出可能导致事件丢失（默认 8 KB 缓冲区）
- 无法可靠监控网络共享
- 不支持 Unix 套接字或命名管道
- 需要监控进程持续运行

CFA 通过将 `InternalBufferSize` 增加到 64 KB 并维护独立的 USN 日志轮询器来缓解缓冲区溢出问题。

### 3. ACL 审核（SACL）

通过 SACL（系统访问控制列表）配置文件系统审核策略：

```powershell
# 启用目录的审核
$path = 'D:\workspace\_memory_\knowledge_base'
$acl = Get-Acl -Path $path -Audit
$rule = New-Object System.Security.AccessControl.FileSystemAuditRule(
    'Everyone', 'Write, Delete, ChangePermissions', 'ContainerInherit,ObjectInherit', 'None', 'Success,Failure'
)
$acl.AddAuditRule($rule)
Set-Acl -Path $path -AclObject $acl

# 通过 GPO 或 secpol.msc 启用审核策略
# 计算机配置 > Windows 设置 > 安全设置 > 本地策略 > 审核策略
# 审核对象访问：成功，失败
```

SACL 事件以事件 ID 4663（对象访问）出现在安全日志中。CFA 监控这些事件以检测未授权的文件修改。

### 4. 卷影副本（VSS）

VSS 提供时间点快照：

```powershell
# 列出现有卷影副本
vssadmin list shadows

# 创建卷影副本（需要管理员权限）
vssadmin create shadow /for=C:

# 通过卷影副本路径隐藏共享访问
Get-CimInstance -ClassName Win32_ShadowCopy |
    Select-Object ID, Volume, DeviceObject, @{N='Created';E={$_.InstallDate}}
```

CFA 在应用配置更改之前触发 VSS 快照，以便回滚。

### 5. CFA 文件监控架构

`_file_watch.py` 监控两个范围内的 9386 个文件：

1. **CFA 工作空间**（`_memory_`）：`tools/`、`config/`、`knowledge_base/`、`buffer/`、`_cache/` 下的所有文件
2. **System32 驱动程序**（`C:\Windows\System32\drivers/`）：监控恶意驱动程序投放（`*.sys`）

关键设计参数：

| 参数 | 值 |
|-----------|-------|
| 监控文件数 | 9386 |
| 缓冲区大小 | 64 KB |
| 轮询间隔 | 5 秒（看门狗后备） |
| 节流 | 批量事件去抖动 200 ms |
| 记录的事件 | 创建、修改、删除、重命名 |

### 6. 变更检测对比

| 方法 | 延迟 | 开销 | 可靠性 |
|--------|---------|----------|-------------|
| FileSystemWatcher | 实时 | 低 | 中（缓冲区丢失） |
| USN 日志 | 约 1 秒 | 低 | 高（内核级） |
| SACL 审核 | 依赖日志 | 中 | 高 |
| 轮询（Get-ChildItem） | 轮询间隔 | 高 | 非常高 |
| VSS 差异 | 快照间隔 | 非常高 | 非常高 |

## 对CFA的适用性

- 通过交叉比对 FileSystemWatcher 事件与 USN 日志记录来验证文件完整性
- 对 `_memory_/config/` 的未授权更改触发立即 P2 警报
- 门控守护程序在检测到损坏时从 git 自动恢复损坏的文件
- WriteIntent 日志通过链式哈希验证记录所有文件修改

## 参考

- [NTFS USN Journal](https://learn.microsoft.com/en-us/windows/win32/fileio/change-journals)
- [FileSystemWatcher Class](https://learn.microsoft.com/en-us/dotnet/api/system.io.filesystemwatcher)
- [File Auditing (SACL)](https://learn.microsoft.com/en-us/windows/security/threat-protection/auditing/apply-a-basic-audit-policy-on-a-file-or-folder)
- [Volume Shadow Copy Service](https://learn.microsoft.com/en-us/windows/win32/vss/volume-shadow-copy-service-portal)
