# 生产环境 PowerShell 错误处理
> **来源**: PowerShell Tips 生产指南, CFA 运维经验
> **分类**: windows
> **P-Pass**: P1? P2? P3? P4? P5? P6? P7?
> **日期**: 2026-06-11

## 概述

CFA 生态系统中 PowerShell 脚本的生产级错误处理模式。涵盖 try/catch/finally 模式、结构化日志函数、带退避的重试、Write-Error vs throw、清理模式以及脚本失败的告警。

## 内容

### 1. Try / Catch / Finally —— 黄金标准

每个 CFA 生产脚本必须在入口点使用此结构：

```powershell
$ErrorActionPreference = 'Stop'
try {
    # 主要执行逻辑
    Invoke-CfaTask -Name 'FileScan'

} catch [System.UnauthorizedAccessException] {
    Write-CfaLog "访问被拒绝: $_" -Level ERROR
    throw  # 记录后重新抛出

} catch [System.TimeoutException] {
    Write-CfaLog "操作超时: $_" -Level WARN
    # 非致命，不重新抛出

} catch {
    Write-CfaLog "未处理的异常: $_" -Level ERROR
    # 发送告警
    Send-CfaAlert -Message $_ -Severity High
    throw

} finally {
    # 始终执行，即使在 Ctrl+C 或 throw 后
    Cleanup-CfaResources
}
```

### 2. Write-Error 与 throw 的对比

| 方法 | 行为 | 使用场景 |
|--------|----------|----------|
| `Write-Error -ErrorAction Stop` | 写入错误流，非 Stop 则继续 | 交互式脚本，用户反馈 |
| `throw` | 终止错误，被 catch 捕获 | 生产脚本，失败时中止 |
| `throw $_` | 重新抛出现有错误，保留完整上下文 | catch 块记录日志后使用 |

规则：在 CFA 调用的脚本中，对于不可恢复的错误使用 `throw`。仅在返回给用户的交互式函数中使用 `Write-Error`。

### 3. 指数退避重试

```powershell
function Invoke-CfaWithRetry {
    param(
        [scriptblock]$ScriptBlock,
        [int]$MaxRetries = 3,
        [int]$InitialDelayMs = 1000,
        [double]$BackoffFactor = 2.0
    )
    $attempt = 0
    $delay = $InitialDelayMs
    while ($true) {
        $attempt++
        try {
            return & $ScriptBlock
        } catch {
            if ($attempt -ge $MaxRetries) {
                Write-CfaLog "在 $MaxRetries 次尝试后失败: $_" -Level ERROR
                throw
            }
            Write-CfaLog "第 $attempt 次尝试失败，${delay}ms 后重试: $_" -Level WARN
            Start-Sleep -Milliseconds $delay
            $delay = [math]::Round($delay * $BackoffFactor)
        }
    }
}

# 用法
Invoke-CfaWithRetry -ScriptBlock {
    Get-Service -Name 'CfAAgent' -ErrorAction Stop
} -MaxRetries 3 -InitialDelayMs 500
```

### 4. 结构化错误日志

```powershell
function Write-CfaErrorLog {
    param(
        [Parameter(Mandatory)][string]$Message,
        [string]$FunctionName = (Get-PSCallStack)[0].FunctionName,
        [string]$ScriptName = $MyInvocation.ScriptName,
        [int]$ErrorCode = 0,
        [string]$StackTrace = (Get-PSCallStack).ScriptStackTrace
    )
    $logEntry = @{
        Timestamp   = (Get-Date -Format 'yyyy-MM-dd HH:mm:ss.fff')
        Level       = 'ERROR'
        Script      = $ScriptName
        Function    = $FunctionName
        ErrorCode   = $ErrorCode
        Message     = $Message
        StackTrace  = $StackTrace -replace "`n", ' | '
    }
    # JSON 格式，便于结构化解析
    $logEntry | ConvertTo-Json -Compress | Out-File -FilePath $global:CfaLogPath -Encoding utf8 -Append
}
```

### 5. Finally 块中的清理

```powershell
function Invoke-CfaTempOperation {
    $tempFile = Join-Path $env:TEMP "cfa_$(Get-Random).tmp"
    $stream = $null
    try {
        $stream = [System.IO.StreamWriter]::new($tempFile, $false, [System.Text.UTF8Encoding]::new($false))
        $stream.Write('测试数据')
        # ... 操作 ...

    } finally {
        if ($stream) { $stream.Dispose() }
        if (Test-Path -LiteralPath $tempFile) {
            Remove-Item -LiteralPath $tempFile -Force -ErrorAction SilentlyContinue
        }
    }
}
```

关键清理操作：关闭文件句柄、释放 COM 对象、恢复 $ErrorActionPreference、释放互斥锁、停止临时服务。

### 6. 失败时的电子邮件/Slack 告警

```powershell
function Send-CfaFailureAlert {
    param(
        [string]$TaskName,
        [string]$ErrorMessage,
        [ValidateSet('Low','Medium','High','Critical')][string]$Severity = 'High'
    )
    $body = @"
CFA 告警: $Severity
任务: $TaskName
时间: $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')
错误: $ErrorMessage
主机: $env:COMPUTERNAME
"@

    # 通过 Send-MailMessage 发送电子邮件（或使用 mailkit 处理 TLS 1.2）
    try {
        Send-MailMessage -To 'admin@cfa.local' -From "cfa@$env:COMPUTERNAME" `
            -Subject "[CFA] $Severity - $TaskName 失败" `
            -Body $body `
            -SmtpServer $global:CfaSmtpServer
    } catch {
        # 回退：将告警写入磁盘文件
        $alertPath = Join-Path $global:CfaAlertDir "alert_$(Get-Date -Format 'yyyyMMddHHmmss').json"
        @{Task=$TaskName; Error=$ErrorMessage; Severity=$Severity; Timestamp=(Get-Date)} |
            ConvertTo-Json | Out-File -FilePath $alertPath -Encoding utf8
    }
}
```

CFA 中的告警渠道：电子邮件、Slack webhook（`$global:CfaSlackWebhook`）以及通过 REST 端点 `POST /api/alert` 的本地 GUI 通知。

### 7. 错误处理反模式

| 反模式 | 失败原因 | 正确做法 |
|-------------|-------------|-----------------|
| 脚本范围内 `$ErrorActionPreference = 'SilentlyContinue'` | 掩盖所有错误，静默失败 | 使用 `'Stop'` 配合有目标的 `-ErrorAction SilentlyContinue` |
| `catch { Write-Host $_ }` | 无日志记录，无重新抛出 | 记录日志，若不可恢复则重新抛出 |
| 空 `catch {}` | 吞噬错误，无法调试 | 至少记录错误 |
| 无 `finally` | 资源泄漏，僵尸进程 | 始终进行清理 |
| `throw "自定义消息"` | 丢失原始异常上下文 | 使用 `throw $_` 或在包装后使用 `throw $_` |
| 无退避的重试 | 恢复时的惊群效应 | 使用带抖动的指数退避 |

## 对CFA的适用性

- `_memory_/tools/` 中的所有 PowerShell 脚本对网络操作使用 `Invoke-CfaWithRetry`
- `_self_healing.py` 解析结构化 JSON 错误日志以确定要重启的服务
- 写入门控（`_cfa_write.py`）使用 try/finally 释放文件锁并在失败时恢复原始内容
- 告警直接馈送到 GUI 仪表板通知系统

## 参考

- [PowerShell Tips -- Error Handling](https://powershell.tips/)
- [about_Try_Catch_Finally](https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.core/about/about_try_catch_finally)
- [PowerShell Best Practices -- Error Handling](https://learn.microsoft.com/en-us/powershell/scripting/learn/deep-dives/everything-about-exceptions)
