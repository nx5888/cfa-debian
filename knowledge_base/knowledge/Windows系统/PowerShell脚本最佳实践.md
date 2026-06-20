# PowerShell 脚本最佳实践
> **来源**: Microsoft PSScriptAnalyzer 规则, Daniel Streefkerk 企业指南
> **分类**: windows
> **P-Pass**: P1? P2? P3? P4? P5? P6? P7?
> **日期**: 2026-06-11

## 概述

本文档定义了 CFA 项目采用的 PowerShell 脚本编写标准。涵盖结构化日志记录、错误处理偏好、PSScriptAnalyzer 代码检查、模块结构约定、基于注释的帮助以及强类型强制要求。

## 内容

### 1. 结构化日志记录

所有 CFA PowerShell 脚本均使用统一的日志记录函数，而非内联的 Write-Output / Write-Host：

```powershell
function Write-CfaLog {
    param(
        [string]$Message,
        [ValidateSet('INFO','WARN','ERROR','DEBUG')][string]$Level = 'INFO'
    )
    $timestamp = Get-Date -Format 'yyyy-MM-dd HH:mm:ss.fff'
    "$timestamp [$Level] $Message" | Out-File -FilePath $global:CfaLogPath -Encoding utf8 -Append
}
```

日志写入 `_memory_/_cache/cfa.log`，日志文件达到 10 MB 时自动轮替。

### 2. 错误处理 —— $ErrorActionPreference

- 脚本级默认：生产环境使用 `$ErrorActionPreference = 'Stop'`
- 在需要终止错误的单个 cmdlet 上使用 `-ErrorAction Stop`
- 仅在紧随其后显式检查 `$?` 或 `$LASTEXITCODE` 时，才使用 `-ErrorAction SilentlyContinue`

```powershell
$ErrorActionPreference = 'Stop'
try {
    Get-Service -Name 'CfaAgent' -ErrorAction Stop
} catch {
    Write-CfaLog "服务检查失败: $_" -Level ERROR
    throw
}
```

### 3. PSScriptAnalyzer

所有 PowerShell 代码必须通过 Invoke-ScriptAnalyzer 检查，强制执行内置的 `PSAvoidUsingWriteHost` 和 `PSUseDeclaredVarsMoreThanAssignments` 规则。运行方式：

```powershell
Invoke-ScriptAnalyzer -Path .\tools\ -Severity Error
```

CFA 流水线会阻止引入分析器错误的提交。

### 4. 模块结构（公共/私有约定）

```
ModuleName/
  ModuleName.psm1          # 模块清单，仅重新导出公共函数
  Public/                  # 导出的函数
    Get-Target.ps1
    Set-Target.ps1
  Private/                # 内部未导出的函数
    Invoke-Helper.ps1
```

模块清单（`.psd1`）的 `FunctionsToExport` 中仅列出 `Public/*` 函数。

### 5. 基于注释的帮助

每个导出的函数必须包含：

```powershell
<#
.SYNOPSIS
    一行描述。
.DESCRIPTION
    多行描述，说明用途和副作用。
.PARAMETER Path
    参数描述。
.EXAMPLE
    Get-Target -Path 'C:\test'
    示例调用及预期输出。
#>
```

### 6. 强类型

参数必须声明类型。避免使用 `[object]` 或无类型参数：

```powershell
function Get-ProcessMetrics {
    [CmdletBinding()]
    param(
        [Parameter(Mandatory)]
        [string[]]$ProcessNames,

        [ValidateRange(1, [int]::MaxValue)]
        [int]$SampleIntervalSeconds = 5
    )
}
```

### 7. 附加规则

- 除交互式辅助脚本外，不得使用 `Write-Host`；应使用 `Write-Output` 或日志函数。
- 所有路径使用 `Join-Path`，绝不使用字符串拼接。
- 避免对大数据集使用 `Select-Object -Last` / `-First`；改用集合索引或 `[System.Collections.Generic.Queue[T]]`。

## 对CFA的适用性

`_memory_/tools/` 下的 CFA 模块树采用公共/私有约定。`cfa_agent.py` 通过 `subprocess` 调用 PowerShell 辅助脚本；所有辅助脚本通过 `Write-CfaLog` 记录日志，以便 Python 代理程序可以跟踪日志文件以注入事件总线。

## 参考

- [PSScriptAnalyzer GitHub](https://github.com/PowerShell/PSScriptAnalyzer)
- [Daniel Streefkerk -- Enterprise PowerShell Best Practices](https://danielstreefkerk.com/)
- [Microsoft PowerShell Module Best Practices](https://learn.microsoft.com/en-us/powershell/scripting/developer/module/best-practices)
