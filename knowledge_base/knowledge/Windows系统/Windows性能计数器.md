# Windows 性能计数器
> **来源**: Microsoft 性能计数器参考, CFA _perf_monitor.py 实现
> **分类**: windows
> **P-Pass**: P1? P2? P3? P4? P5? P6? P7?
> **日期**: 2026-06-11

## 概述

Windows 性能计数器提供处理器、内存、磁盘和网络子系统的操作系统级指标。本文档记录了 CFA 用于性能监控、告警阈值以及 PowerShell Get-Counter 集成的计数器清单。

## 内容

### 1. 核心性能计数器

#### 处理器

| 计数器 | 描述 | 阈值 | CFA 告警 |
|---------|-------------|-----------|-----------|
| `\Processor(_Total)\% Processor Time` | 总 CPU 利用率 | 持续 > 80% | P3 |
| `\Processor(_Total)\% User Time` | 用户模式 CPU | > 60% | P5 |
| `\Processor(_Total)\% Privileged Time` | 内核模式 CPU | > 30% | P4 |
| `\Processor(*)\% Interrupt Time` | 中断处理 | > 10% | P4 |
| `\System\Processor Queue Length` | 等待 CPU 的线程数 | > 5 | P2 |

#### 内存

| 计数器 | 描述 | 阈值 | CFA 告警 |
|---------|-------------|-----------|-----------|
| `\Memory\Available MBytes` | 可用物理内存 | < 500 MB | P2 |
| `\Memory\Pages/sec` | 硬页面错误 | > 1000 | P3 |
| `\Memory\Committed Bytes` | 使用的虚拟内存 | 超过限制的 90% | P3 |
| `\Memory\Pool Nonpaged Bytes` | 非分页池 | > 200 MB | P4 |
| `\Process(*)\Working Set` | 每个进程的内存 | 根据服务基线 | P5 |

#### 磁盘

| 计数器 | 描述 | 阈值 | CFA 告警 |
|---------|-------------|-----------|-----------|
| `\PhysicalDisk(_Total)\% Disk Time` | 磁盘利用率 | > 90% | P3 |
| `\PhysicalDisk(_Total)\Avg. Disk Queue Length` | I/O 等待队列 | 每个主轴 > 2 | P3 |
| `\PhysicalDisk(_Total)\Avg. Disk sec/Read` | 读取延迟 | > 20 ms | P4 |
| `\PhysicalDisk(_Total)\Avg. Disk sec/Write` | 写入延迟 | > 20 ms | P4 |
| `\PhysicalDisk(_Total)\Disk Reads/sec` | 读取 IOPS | 基线 + 200% | P5 |

#### 网络

| 计数器 | 描述 | 阈值 | CFA 告警 |
|---------|-------------|-----------|-----------|
| `\Network Interface(*)\Bytes Total/sec` | 网络吞吐量 | 超过链路带宽的 80% | P3 |
| `\Network Interface(*)\Packets Outbound Errors` | 发送错误 | > 0 | P3 |
| `\Network Interface(*)\Output Queue Length` | NIC 缓冲区队列 | > 2 | P4 |
| `\TCPv4\Connections Established` | 活动 TCP 连接数 | > 500 | P4 |

### 2. PowerShell Get-Counter

```powershell
# 采样所有 CFA 相关计数器
$counters = @(
    '\Processor(_Total)\% Processor Time',
    '\Memory\Available MBytes',
    '\Memory\Pages/sec',
    '\PhysicalDisk(_Total)\Avg. Disk sec/Read',
    '\PhysicalDisk(_Total)\Avg. Disk sec/Write',
    '\Network Interface(*)\Bytes Total/sec'
)

# 单次采样
Get-Counter -Counter $counters -SampleInterval 1 -MaxSamples 1

# 持续监控
Get-Counter -Counter $counters -SampleInterval 5 -Continuous |
    ForEach-Object {
        $_.CounterSamples | ForEach-Object {
            Write-CfaLog "$($_.Path) = $($_.CookedValue)" -Level INFO
        }
    }
```

`Get-Counter` 通过注册表 `HKEY_LOCAL_MACHINE\SYSTEM\CurrentControlSet\Services\PerfProc\Performance` 下的性能计数器库（perfhlib.dll）进行查询。

### 3. 计数器日志收集

CFA 使用三种收集模式：

**实时（默认）：** 每 5 秒轮询 Get-Counter，馈送到事件总线。

**循环缓冲区：** 内存中保留最近 1000 个样本，用于趋势分析。

**持久化日志：** CSV 输出，30 秒分辨率，存储在 `_cache/perf_logs/`：

```powershell
Get-Counter -Counter $counters -SampleInterval 30 -MaxSamples 2880 |  # 24 小时
    Export-Csv -Path "$env:TEMP\cfa_perf_24h.csv" -NoTypeInformation
```

### 4. 通过 Python 集成 PerfMon

CFA 的 `_perf_monitor.py` 通过 subprocess 调用 PowerShell Get-Counter：

```python
import subprocess, json

def get_perf_counters():
    script = '''
    Get-Counter @(
        '\\Processor(_Total)\\% Processor Time',
        '\\Memory\\Available MBytes'
    ) -SampleInterval 1 -MaxSamples 1 |
        Select-Object -ExpandProperty CounterSamples |
        ConvertTo-Json
    '''
    result = subprocess.run(
        ['powershell', '-NoProfile', '-Command', script],
        capture_output=True, text=True
    )
    return json.loads(result.stdout)
```

### 5. 告警阈值

CFA 使用两级告警系统：

| 级别 | 条件 | 操作 |
|------|-----------|--------|
| **警告** | 阈值超过持续 < 30 秒 | 记录到事件总线，不通知用户 |
| **严重** | 阈值超过持续 > 60 秒 | 仪表板中 P2/P3 告警，可能激活风暴策略 |

风暴策略触发示例：`\Processor(_Total)\% Processor Time` 连续 3 个采样 > 90% 触发自动风暴模式（丢弃非关键任务）。

### 6. 自定义计数器

CFA 通过 PowerShell 注册代理特定指标的自定义计数器：

```powershell
New-ItemProperty -Path "HKLM:\SYSTEM\CurrentControlSet\Services\CfaAgent\Performance" `
    -Name "Counter Types" -Value @{...} -PropertyType MultiString
```

## 对CFA的适用性

- `_perf_monitor.py` 收集和处理所有性能数据
- 风暴策略（`_storm_policy.py`）使用 CPU/内存计数器决定 AUTO/exempt/drop_with_summary
- 性能异常触发 `_baseline_learner.py` 中的基线偏差检测
- 所有阈值在 `self_awareness.json` 中可配置

## 参考

- [Performance Counters by Category](https://learn.microsoft.com/en-us/windows/win32/perfctrs/performance-counters-by-category)
- [Get-Counter Documentation](https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.diagnostics/get-counter)
- [Performance Counter Collection in .NET](https://learn.microsoft.com/en-us/dotnet/api/system.diagnostics.performancecounter)
- [PerfMon Log Collection](https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/perfmon)
