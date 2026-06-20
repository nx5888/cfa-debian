# DEVELOP.md紧急恢复脚本
# ========================
# 用法：
#   .\rescue_develop.ps1              # 列出所有备份
#   .\rescue_develop.ps1 -Latest      # 恢复最新备份
#   .\rescue_develop.ps1 -Timestamp "20260527_220000"  # 恢复指定备份

param(
    [switch]$Latest,
    [string]$Timestamp
)

$ErrorActionPreference = "Stop"

$DevelopFile = Join-Path $PSScriptRoot "..\DEVELOP.md"
$BackupDir = Join-Path $PSScriptRoot "..\_cache\develop_backups"

Write-Host "==========================================" -ForegroundColor Cyan
Write-Host "DEVELOP.md 紧急恢复" -ForegroundColor Cyan
Write-Host "==========================================" -ForegroundColor Cyan

# 检查备份目录
if (-not (Test-Path $BackupDir)) {
    Write-Host "[ERROR] 备份目录不存在: $BackupDir" -ForegroundColor Red
    exit 1
}

# 获取备份列表
$Backups = Get-ChildItem -Path $BackupDir -Filter "DEVELOP_*.md" | Sort-Object Name -Descending

if ($Backups.Count -eq 0) {
    Write-Host "[ERROR] 没有可用的备份文件" -ForegroundColor Red
    exit 1
}

# 模式1: 列出所有备份
if (-not $Latest -and -not $Timestamp) {
    Write-Host "`n可用备份列表：" -ForegroundColor Yellow
    Write-Host ""
    
    for ($i = 0; $i -lt $Backups.Count; $i++) {
        $Backup = $Backups[$i]
        $AgeHours = ((Get-Date) - $Backup.LastWriteTime).TotalHours
        $SizeKB = [math]::Round($Backup.Length / 1KB, 1)
        
        $Marker = if ($i -eq 0) " ← 最新" else ""
        Write-Host "  $($i+1). $($Backup.Name)$Marker" -ForegroundColor White
        Write-Host "     大小: $SizeKB KB | 时间: $([math]::Round($AgeHours))小时前" -ForegroundColor Gray
    }
    
    Write-Host "`n用法：" -ForegroundColor Yellow
    Write-Host "  .\rescue_develop.ps1 -Latest              # 恢复最新备份" -ForegroundColor Cyan
    Write-Host "  .\rescue_develop.ps1 -Timestamp '20260527_220000'  # 恢复指定备份" -ForegroundColor Cyan
    exit 0
}

# 选择要恢复的备份
$SelectedBackup = $null

if ($Latest) {
    $SelectedBackup = $Backups[0]
    Write-Host "`n[选择] 最新备份: $($SelectedBackup.Name)" -ForegroundColor Green
} elseif ($Timestamp) {
    $SelectedBackup = $Backups | Where-Object { $_.Name -match $Timestamp } | Select-Object -First 1
    
    if (-not $SelectedBackup) {
        Write-Host "[ERROR] 未找到包含时间戳 '$Timestamp' 的备份" -ForegroundColor Red
        exit 1
    }
    
    Write-Host "`n[选择] 备份: $($SelectedBackup.Name)" -ForegroundColor Green
}

# 确认恢复
Write-Host "`n⚠️  警告：此操作将覆盖当前的DEVELOP.md！" -ForegroundColor Red
Write-Host ""
Write-Host "当前文件: $DevelopFile" -ForegroundColor White

if (Test-Path $DevelopFile) {
    $CurrentSize = (Get-Item $DevelopFile).Length
    Write-Host "当前大小: $([math]::Round($CurrentSize/1KB, 1))KB" -ForegroundColor White
} else {
    Write-Host "当前状态: 文件不存在" -ForegroundColor Yellow
}

Write-Host "备份文件: $($SelectedBackup.FullName)" -ForegroundColor White
Write-Host "备份大小: $([math]::Round($SelectedBackup.Length/1KB, 1))KB" -ForegroundColor White
Write-Host ""

$Confirm = Read-Host "确认恢复？(y/N)"

if ($Confirm -ne "y" -and $Confirm -ne "Y") {
    Write-Host "[取消] 恢复已取消" -ForegroundColor Yellow
    exit 0
}

# 创建当前文件的临时备份
if (Test-Path $DevelopFile) {
    $TempBackup = $DevelopFile + ".pre_rescue_backup"
    Copy-Item -Path $DevelopFile -Destination $TempBackup -Force
    Write-Host "[备份] 已创建临时备份: $(Split-Path $TempBackup -Leaf)" -ForegroundColor Yellow
}

# 执行恢复
try {
    Copy-Item -Path $SelectedBackup.FullName -Destination $DevelopFile -Force
    
    Write-Host "`n✅ 恢复成功！" -ForegroundColor Green
    Write-Host "   已从: $($SelectedBackup.Name)" -ForegroundColor Green
    Write-Host "   恢复到: $DevelopFile" -ForegroundColor Green
    
    # 验证恢复
    $RestoredSize = (Get-Item $DevelopFile).Length
    Write-Host "`n验证：" -ForegroundColor Yellow
    Write-Host "  恢复后大小: $([math]::Round($RestoredSize/1KB, 1))KB" -ForegroundColor White
    
    if ($RestoredSize -ge 10KB) {
        Write-Host "  ✅ 大小正常" -ForegroundColor Green
    } else {
        Write-Host "  ⚠️  文件可能不完整" -ForegroundColor Red
    }
    
    Write-Host "`n建议：" -ForegroundColor Cyan
    Write-Host "  1. 打开DEVELOP.md检查内容" -ForegroundColor White
    Write-Host "  2. 运行: .\verify_develop.ps1" -ForegroundColor White
    Write-Host "  3. 如需要，可以从临时备份恢复: $TempBackup" -ForegroundColor White
    
} catch {
    Write-Host "`n❌ 恢复失败: $_" -ForegroundColor Red
    exit 1
}
