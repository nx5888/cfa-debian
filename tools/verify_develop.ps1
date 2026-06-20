# DEVELOP.md健康度验证 - PowerShell版本
# ======================================
# 用法：
#   .\verify_develop.ps1
#   .\verify_develop.ps1 -Backup  # 创建备份

param(
    [switch]$Backup
)

$ErrorActionPreference = "Stop"

Write-Host "==========================================" -ForegroundColor Cyan
Write-Host "DEVELOP.md 健康度验证" -ForegroundColor Cyan
Write-Host "==========================================" -ForegroundColor Cyan

$DevelopFile = Join-Path $PSScriptRoot "..\DEVELOP.md"
$BackupDir = Join-Path $PSScriptRoot "..\_cache\develop_backups"
$HealthLog = Join-Path $PSScriptRoot "..\_cache\develop_health.log"

$FailedChecks = @()

# 辅助函数：记录日志
function Log-Message {
    param(
        [string]$Message,
        [string]$Level = "INFO"
    )
    
    $Timestamp = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
    $LogLine = "[$Timestamp] [$Level] $Message"
    
    # 创建日志目录
    $LogDir = Split-Path $HealthLog -Parent
    if (-not (Test-Path $LogDir)) {
        New-Item -ItemType Directory -Path $LogDir -Force | Out-Null
    }
    
    # 写入日志
    Add-Content -Path $HealthLog -Value $LogLine -Encoding UTF8
    
    # 控制台输出
    switch ($Level) {
        "ERROR" { Write-Host $LogLine -ForegroundColor Red }
        "WARNING" { Write-Host $LogLine -ForegroundColor Yellow }
        default { Write-Host $LogLine -ForegroundColor Green }
    }
}

# 检查1: 文件存在性
Write-Host "`n[1/6] 检查文件存在性..." -ForegroundColor Yellow
if (-not (Test-Path $DevelopFile)) {
    Log-Message "DEVELOP.md不存在: $DevelopFile" "ERROR"
    $FailedChecks += "文件存在性"
} else {
    Log-Message "文件存在: $DevelopFile"
}

# 检查2: 文件大小
Write-Host "`n[2/6] 检查文件大小..." -ForegroundColor Yellow
if (Test-Path $DevelopFile) {
    $Size = (Get-Item $DevelopFile).Length
    
    if ($Size -lt 10KB) {
        Log-Message "文件太小: $Size 字节 < 10KB" "ERROR"
        $FailedChecks += "文件大小"
    } elseif ($Size -gt 50MB) {
        Log-Message "文件太大: $Size 字节 > 50MB" "WARNING"
    } else {
        Log-Message "文件大小正常: $([math]::Round($Size/1KB, 1))KB"
    }
}

# 检查3: UTF-8编码
Write-Host "`n[3/6] 检查UTF-8编码..." -ForegroundColor Yellow
if (Test-Path $DevelopFile) {
    try {
        $Content = Get-Content $DevelopFile -Raw -Encoding UTF8
        
        # 检查替换字符
        if ($Content -contains "`u{FFFD}") {
            Log-Message "发现UTF-8编码错误（替换字符）" "ERROR"
            $FailedChecks += "UTF-8编码"
        } else {
            Log-Message "UTF-8编码正常"
        }
    } catch {
        Log-Message "UTF-8解码失败: $_" "ERROR"
        $FailedChecks += "UTF-8编码"
    }
}

# 检查4: Markdown结构
Write-Host "`n[4/6] 检查Markdown结构..." -ForegroundColor Yellow
if (Test-Path $DevelopFile) {
    $Lines = Get-Content $DevelopFile -Encoding UTF8
    $First100Lines = $Lines | Select-Object -First 100
    
    $H1Count = ($First100Lines | Where-Object { $_ -match "^# " -and $_ -notmatch "^## " }).Count
    $H2Count = ($First100Lines | Where-Object { $_ -match "^## " }).Count
    $HasTOC = $First100Lines | Where-Object { $_ -match "目录|TOC|Table of Contents" }
    
    if ($H1Count -eq 0) {
        Log-Message "缺少H1标题" "ERROR"
        $FailedChecks += "Markdown结构"
    } elseif ($H2Count -lt 3) {
        Log-Message "H2标题太少: $H2Count个" "WARNING"
    } else {
        Log-Message "Markdown结构正常: H1=$H1Count, H2=$H2Count"
    }
}

# 检查5: 关键章节
Write-Host "`n[5/6] 检查关键章节..." -ForegroundColor Yellow
if (Test-Path $DevelopFile) {
    $Content = Get-Content $DevelopFile -Raw -Encoding UTF8
    
    $RequiredSections = @(
        "系统概览",
        "目录结构",
        "工具链详解",
        "CFA GUI 系统",
        "依赖管理体系",
        "面试官三问"
    )
    
    $Missing = @()
    foreach ($Section in $RequiredSections) {
        if ($Content -notmatch $Section) {
            $Missing += $Section
        }
    }
    
    if ($Missing.Count -gt 0) {
        Log-Message "缺少关键章节: $($Missing -join ', ')" "ERROR"
        $FailedChecks += "关键章节"
    } else {
        Log-Message "关键章节完整: $($RequiredSections.Count)个"
    }
}

# 检查6: 备份新鲜度
Write-Host "`n[6/6] 检查备份..." -ForegroundColor Yellow
if (Test-Path $BackupDir) {
    $Backups = Get-ChildItem -Path $BackupDir -Filter "DEVELOP_*.md" | Sort-Object Name
    
    if ($Backups.Count -eq 0) {
        Log-Message "没有备份文件" "WARNING"
    } else {
        $Latest = $Backups[-1]
        $AgeHours = ((Get-Date) - $Latest.LastWriteTime).TotalHours
        
        if ($AgeHours -gt 168) {  # 7天
            Log-Message "备份过期: $([math]::Round($AgeHours))小时前" "WARNING"
        } else {
            Log-Message "备份新鲜: $([math]::Round($AgeHours))小时前"
        }
    }
} else {
    Log-Message "备份目录不存在" "WARNING"
}

# 创建备份
if ($Backup) {
    Write-Host "`n创建备份..." -ForegroundColor Yellow
    
    if (Test-Path $DevelopFile) {
        try {
            # 创建备份目录
            if (-not (Test-Path $BackupDir)) {
                New-Item -ItemType Directory -Path $BackupDir -Force | Out-Null
            }
            
            # 生成备份文件名
            $Timestamp = Get-Date -Format "yyyyMMdd_HHmmss"
            $BackupFile = Join-Path $BackupDir "DEVELOP_$Timestamp.md"
            
            # 复制文件
            Copy-Item -Path $DevelopFile -Destination $BackupFile -Force
            
            # 清理旧备份（保留10个）
            $Backups = Get-ChildItem -Path $BackupDir -Filter "DEVELOP_*.md" | Sort-Object Name
            if ($Backups.Count -gt 10) {
                $Backups[0..($Backups.Count-11)] | Remove-Item -Force
            }
            
            Log-Message "备份创建: $(Split-Path $BackupFile -Leaf)"
        } catch {
            Log-Message "备份失败: $_" "ERROR"
        }
    }
}

# 结果
Write-Host "`n==========================================" -ForegroundColor Cyan
if ($FailedChecks.Count -gt 0) {
    Write-Host "❌ 验证失败: $($FailedChecks -join ', ')" -ForegroundColor Red
    Log-Message "验证失败: $($FailedChecks -join ', ')" "ERROR"
    exit 1
} else {
    Write-Host "✅ 验证通过：DEVELOP.md健康度良好" -ForegroundColor Green
    Log-Message "验证通过"
    exit 0
}
