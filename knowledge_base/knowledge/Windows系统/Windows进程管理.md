# Windows 进程管理
> **来源**: Microsoft Win32 API 文档, Windows Internals (Mark Russinovich), CFA 项目源码
> **分类**: windows
> **P-Pass**: P1? P2? P3? P4? P5? P6? P7?
> **日期**: 2026-06-11

## 概述

Windows 进程创建、管理和监控基础知识。涵盖 CreateProcess API、用于进程隔离的作业对象、性能指标收集、WMI/WinRM 查询，以及 CFA 子进程管理器与 Windows 进程原语的集成。

## 内容

### 1. CreateProcess 内部流程

`CreateProcess` 是每个进程启动所依赖的 Windows API。关键步骤：

1. 验证参数并打开可执行文件
2. 在内核内存中创建 Windows 进程对象（EPROCESS）
3. 创建初始线程（ETHREAD），包含堆栈和 TEB
4. 通知 Windows 子系统（csrss.exe）
5. 从映像入口点启动线程

在 PowerShell 中，每个 `Start-Process`、`&` 或 `Invoke-Expression` 底层都映射到 `CreateProcess`。CFA Python 代理使用 `subprocess.Popen`，后者通过 `_winapi.CreateProcess` 调用 `CreateProcessW`。

### 2. 作业对象

作业对象允许操作系统将一组进程作为一个单元进行管理：

```powershell
# 创建作业对象
$job = [System.Diagnostics.Process]::Start("powershell", "-NoProfile -File task.ps1")

# 通过 Win32 API（C# 内联）设置限制
Add-Type @"
using System;
using System.Runtime.InteropServices;
public class JobApi {
    [DllImport("kernel32.dll")]
    public static extern IntPtr CreateJobObject(IntPtr lpJobAttributes, string lpName);
    [DllImport("kernel32.dll")]
    public static extern bool SetInformationJobObject(IntPtr hJob, int JobObjectInfoClass, IntPtr lpJobObjectInfo, uint cbJobObjectInfoLength);
    [DllImport("kernel32.dll")]
    public static extern bool AssignProcessToJobObject(IntPtr hJob, IntPtr hProcess);
}
"@
```

CFA 在 `_fault_isolation.py` 中使用作业对象，以确保生成的进程不会比其父代理周期存活更久，并且可以原子化终止。

### 3. 进程指标收集

```powershell
function Get-CfaProcessMetrics {
    param([string[]]$Names)
    Get-Process -Name $Names -ErrorAction SilentlyContinue | Select-Object Name, Id,
        @{N='CPU(s)';E={$_.TotalProcessorTime.TotalSeconds}},
        @{N='MemMB';E={[math]::Round($_.WorkingSet64 / 1MB, 2)}},
        @{N='Handles';E={$_.HandleCount}},
        @{N='Threads';E={$_.Threads.Count}},
        @{N='StartTime';E={$_.StartTime}}
}
```

这映射到性能计数器：`\Process(*)\Working Set`、`\Process(*)\Handle Count`、`\Process(*)\Thread Count`。

### 4. WMI/WinRM 查询

使用 WMI 进行远程或跨会话进程枚举：

```powershell
Get-CimInstance -ClassName Win32_Process -Filter "Name LIKE '%powershell%'" |
    Select-Object ProcessId, Name, WorkingSetSize, CommandLine
```

WinRM 通过 `-ComputerName` 参数支持远程查询。CFA 使用此方式对受监控的 Windows 目标进行无代理进程发现。

### 5. Get-Process 内部原理

`Get-Process` 从 `ntdll.dll` 中的 `NtQuerySystemInformation`（SystemProcessInformation）读取数据。它提供所有正在运行进程的近乎零成本快照。CFA 的 `_perception.py` 模块每 5 秒调用一次 `Get-Process -Name` 以检测新威胁和意外生成。

### 6. 进程退出与清理

进程退出会发送 `PROCESS_EXIT` 内核事件。CFA 通过 `RegisterWaitForSingleObject`（通过 Python 的 `subprocess.Popen.wait`）在进程句柄上注册等待。通过进程和线程句柄上的 `CloseHandle` 释放资源。

## 对CFA的适用性

- `_perception.py` 每 5 秒调用 `Get-Process` 进行异常检测
- `_fault_isolation.py` 使用作业对象限制子进程生命周期
- `_self_healing.py` 通过 `CreateProcess` 生成新进程以重启代理组件
- 所有生成的进程将其 PID 记录到 `_cache/` 以实现可追溯性

## 参考

- [Windows Internals, Part 1 (Russinovich)](https://www.microsoftpressstore.com/store/windows-internals-part-1-system-architecture-processes-9780134862002)
- [CreateProcessW API](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-createprocessw)
- [Job Objects](https://learn.microsoft.com/en-us/windows/win32/procthread/job-objects)
- [Win32_Process WMI Class](https://learn.microsoft.com/en-us/windows/win32/cimwin32provider/win32-process)
