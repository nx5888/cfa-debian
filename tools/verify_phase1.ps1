# CFA Agent Phase 1 Verification Script
# Run after reboot: cd d:\workspace\_memory_\tools; .\verify_phase1.ps1

Write-Host "========================================" -ForegroundColor Cyan
Write-Host "CFA Agent Phase 1 Verification" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""

# 1. Check Scheduled Task
Write-Host "[1/6] Checking scheduled task..." -ForegroundColor Yellow
$result = schtasks /Query /TN "CFA-Agent-Startup" /V /FO CSV 2>$null
if ($LASTEXITCODE -eq 0) {
    Write-Host "PASS: Scheduled task registered" -ForegroundColor Green
    $result | ConvertFrom-Csv | Select-Object TaskName, Status, "Next Run Time" | Format-List
} else {
    Write-Host "FAIL: Scheduled task not found" -ForegroundColor Red
    Write-Host "   Run: python register_agent_task.py (as Administrator)" -ForegroundColor Yellow
}

# 2. Check Agent Process
Write-Host "[2/6] Checking Agent process..." -ForegroundColor Yellow
$agentProcess = Get-Process python -ErrorAction SilentlyContinue | Where-Object {
    $_.CommandLine -like "*cfa_agent*"
}

if ($agentProcess) {
    Write-Host "PASS: Agent running (PID: $($agentProcess.Id))" -ForegroundColor Green
} else {
    Write-Host "WARN: Agent not running" -ForegroundColor Yellow
    Write-Host "   Wait 1-2 minutes after boot, then retry" -ForegroundColor Yellow
}

# 3. Check Subprocesses
Write-Host "[3/6] Checking subprocesses..." -ForegroundColor Yellow
$gateDaemon = Get-Process python -ErrorAction SilentlyContinue | Where-Object {
    $_.CommandLine -like "*gate_daemon*"
}
$lazySync = Get-Process python -ErrorAction SilentlyContinue | Where-Object {
    $_.CommandLine -like "*_lazy_sync*"
}

if ($gateDaemon) {
    Write-Host "PASS: gate_daemon running (PID: $($gateDaemon.Id))" -ForegroundColor Green
} else {
    Write-Host "WARN: gate_daemon not running" -ForegroundColor Yellow
}

if ($lazySync) {
    Write-Host "PASS: _lazy_sync running (PID: $($lazySync.Id))" -ForegroundColor Green
} else {
    Write-Host "WARN: _lazy_sync not running" -ForegroundColor Yellow
}

# 4. Check Agent Log
Write-Host "[4/6] Checking Agent log..." -ForegroundColor Yellow
$logFile = "C:\Temp\cfa\cfa_agent.log"
if (Test-Path $logFile) {
    $lastLines = Get-Content $logFile -Tail 5
    Write-Host "PASS: Log file exists" -ForegroundColor Green
    Write-Host "   Last 5 lines:" -ForegroundColor Gray
    $lastLines | ForEach-Object { Write-Host "   $_" -ForegroundColor Gray }
} else {
    Write-Host "WARN: Log file not found (may not be written yet)" -ForegroundColor Yellow
}

# 5. Check GUI Connection
Write-Host "[5/6] Checking GUI to Agent connection..." -ForegroundColor Yellow
try {
    $response = Invoke-RestMethod -Uri "http://127.0.0.1:8899/api/agent/status" -TimeoutSec 5 -ErrorAction Stop
    if ($response.connected) {
        Write-Host "PASS: Agent connected" -ForegroundColor Green
        Write-Host "   Status: $($response.status)" -ForegroundColor Gray
        Write-Host "   Uptime: $([math]::Round($response.uptime, 0)) seconds" -ForegroundColor Gray
    } else {
        Write-Host "WARN: Agent not connected: $($response.message)" -ForegroundColor Yellow
    }
} catch {
    Write-Host "WARN: GUI service not running or Agent not started" -ForegroundColor Yellow
    Write-Host "   Start GUI: python _gui_server.py" -ForegroundColor Yellow
}

# 6. Check Subprocess Status (via API)
Write-Host "[6/6] Checking subprocess status (API)..." -ForegroundColor Yellow
try {
    $response = Invoke-RestMethod -Uri "http://127.0.0.1:8899/api/agent/status" -TimeoutSec 5 -ErrorAction Stop
    if ($response.subprocesses) {
        foreach ($daemon in $response.subprocesses.PSObject.Properties) {
            $name = $daemon.Name
            $status = $daemon.Value
            if ($status.running) {
                Write-Host "PASS: $name running (PID: $($status.pid))" -ForegroundColor Green
            } else {
                Write-Host "WARN: $name not running" -ForegroundColor Yellow
            }
        }
    }
} catch {
    Write-Host "WARN: Cannot get subprocess status" -ForegroundColor Yellow
}

# Summary
Write-Host ""
Write-Host "========================================" -ForegroundColor Cyan
Write-Host "Verification Summary" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""
Write-Host "Acceptance Criteria:" -ForegroundColor White
Write-Host "  1. Agent auto-starts after boot (scheduled task)" -ForegroundColor Gray
Write-Host "  2. Agent continues running after GUI closes" -ForegroundColor Gray
Write-Host "  3. GUI reconnects seamlessly to Agent" -ForegroundColor Gray
Write-Host "  4. MG gate approval forwarded via GUI to Agent" -ForegroundColor Gray
Write-Host ""
Write-Host "Manual Verification Steps:" -ForegroundColor White
Write-Host "  1. Close GUI process" -ForegroundColor Gray
Write-Host "  2. Run: curl http://127.0.0.1:8899/api/agent/status" -ForegroundColor Gray
Write-Host "  3. Confirm Agent still running" -ForegroundColor Gray
Write-Host "  4. Reopen GUI" -ForegroundColor Gray
Write-Host "  5. Refresh page, confirm state restored seamlessly" -ForegroundColor Gray
