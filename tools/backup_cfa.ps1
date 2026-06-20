# backup_cfa.ps1 - CFA Memory Backup Script
# ==========================================
# Uses CFA's embedded Python to execute backup with progress display
# 
# Usage:
#   .\backup_cfa.ps1              # Execute backup

[CmdletBinding()]
param()

# === Configuration ===
$PYTHON_EXE = "$PSScriptRoot\..\deps_tools\python\python.exe"
$BACKUP_SCRIPT = "$PSScriptRoot\..\_backup_copy.py"
$SRC_DIR = "$PSScriptRoot\.."
$DST_DIR = "D:\CFA_bak"

# === Color Output Function ===
function Write-ColorOutput {
    param(
        [string]$Message,
        [string]$Color = "White",
        [string]$Prefix = ""
    )
    Write-Host "$Prefix$Message" -ForegroundColor $Color
}

# === Validate Environment ===
Write-ColorOutput "=" "Cyan"
Write-ColorOutput "CFA Memory Backup Tool" "Cyan"
Write-ColorOutput "=" "Cyan"
Write-Host ""

# 1. Validate Python exists
if (-not (Test-Path $PYTHON_EXE)) {
    Write-ColorOutput "[ERROR] CFA Python not found: $PYTHON_EXE" "Red"
    Write-ColorOutput "Please verify deps_tools/python/python.exe exists" "Yellow"
    Read-Host "Press Enter to exit"
    exit 1
}

# 2. Validate Python version
$PythonVersion = & $PYTHON_EXE --version 2>&1
Write-ColorOutput "[OK] Using CFA Python: $PythonVersion" "Green"

# 3. Validate backup script exists
if (-not (Test-Path $BACKUP_SCRIPT)) {
    Write-ColorOutput "[ERROR] Backup script not found: $BACKUP_SCRIPT" "Red"
    Read-Host "Press Enter to exit"
    exit 1
}

Write-ColorOutput "[OK] Backup script: $BACKUP_SCRIPT" "Green"
Write-Host ""

# === Display Backup Info ===
Write-ColorOutput "-" "Yellow"
Write-ColorOutput "Backup Information:" "Yellow"
Write-ColorOutput "-" "Yellow"
Write-Host "  Source: $SRC_DIR"
Write-Host "  Target: $DST_DIR"
Write-Host "  Mode: Mirror sync (auto-cleanup residuals)"
Write-Host "  Exclude: __pycache__, .git, vector_db/*.sqlite3*"
Write-Host ""

# === Confirm Execution ===
Write-ColorOutput "Ready to start backup..." "Cyan"
Write-Host ""

# === Execute Backup ===
$StartTime = Get-Date

Write-ColorOutput "> Backing up..." "Green"
Write-ColorOutput "  (Using robocopy mirror sync, may take a few minutes)" "Gray"
Write-Host ""

# Create progress bar
$ProgressId = 1
$ProgressActivity = "CFA Memory Backup"
$ProgressStatus = "Syncing files..."

# Show initial progress
Write-Progress -Id $ProgressId -Activity $ProgressActivity -Status $ProgressStatus -PercentComplete 0

try {
    # Execute Python backup script (real-time output)
    $Process = Start-Process -FilePath $PYTHON_EXE `
        -ArgumentList $BACKUP_SCRIPT `
        -NoNewWindow `
        -RedirectStandardOutput "$env:TEMP\cfa_backup_stdout.txt" `
        -RedirectStandardError "$env:TEMP\cfa_backup_stderr.txt" `
        -Wait `
        -PassThru

    $EndTime = Get-Date
    $Elapsed = ($EndTime - $StartTime).TotalSeconds

    # Update progress bar
    Write-Progress -Id $ProgressId -Activity $ProgressActivity -Status "Backup complete" -PercentComplete 100
    Start-Sleep -Milliseconds 500
    Write-Progress -Id $ProgressId -Activity $ProgressActivity -Completed

    # Read output
    if (Test-Path "$env:TEMP\cfa_backup_stdout.txt") {
        $Output = Get-Content "$env:TEMP\cfa_backup_stdout.txt" -Raw -Encoding UTF8
        Write-Host ""
        Write-ColorOutput "=" "Cyan"
        Write-ColorOutput "Backup Output:" "Cyan"
        Write-ColorOutput "=" "Cyan"
        Write-Host $Output
    }

    # Check errors
    if (Test-Path "$env:TEMP\cfa_backup_stderr.txt") {
        $ErrorOutput = Get-Content "$env:TEMP\cfa_backup_stderr.txt" -Raw -Encoding UTF8
        if ($ErrorOutput -and $ErrorOutput.Trim()) {
            Write-Host ""
            Write-ColorOutput "[WARNING] Warnings during backup:" "Yellow"
            Write-Host $ErrorOutput
        }
    }

    # Cleanup temp files
    Remove-Item "$env:TEMP\cfa_backup_stdout.txt" -ErrorAction SilentlyContinue
    Remove-Item "$env:TEMP\cfa_backup_stderr.txt" -ErrorAction SilentlyContinue

    # Check exit code
    if ($Process.ExitCode -ge 8) {
        Write-Host ""
        Write-ColorOutput "[FAILED] Backup failed (Exit code: $($Process.ExitCode))" "Red"
        Read-Host "Press Enter to exit"
        exit $Process.ExitCode
    }

    # === Display Results ===
    Write-Host ""
    Write-ColorOutput "=" "Green"
    Write-ColorOutput "SUCCESS: Backup completed!" "Green"
    Write-ColorOutput "=" "Green"
    Write-Host ""
    Write-Host "  Elapsed: $([math]::Round($Elapsed, 1)) seconds"
    Write-Host "  Backup location: $DST_DIR"
    Write-Host ""

    # Show backup size
    if (Test-Path $DST_DIR) {
        $BackupSize = (Get-ChildItem $DST_DIR -Recurse -File | Measure-Object -Property Length -Sum).Sum
        $SizeMB = [math]::Round($BackupSize / 1MB, 2)
        Write-ColorOutput "  Backup size: $SizeMB MB" "Cyan"
    }

    Write-Host ""
    Write-ColorOutput "=" "Cyan"
    Write-Host ""

} catch {
    Write-Host ""
    Write-ColorOutput "[ERROR] Error during backup: $_" "Red"
    Read-Host "Press Enter to exit"
    exit 1
}
