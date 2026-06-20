# build_agent.ps1 - CFA Agent Build Script
# ===================================
# Package CFA Agent as Windows executable using PyInstaller
# CRITICAL: Must use project embedded Python 3.10.11
#
# 与 build_exe.ps1 (GUI) 的差异:
#   - 入口: cfa_agent.py (非 _gui_server.py)
#   - 输出: CFA-Agent (非 CFA-GUI)
#   - 模式: --console (非 --windowed, Agent是后台服务)
#   - 不含GUI依赖 (pystray, PIL, jinja2)

$PYTHON_EXE = "$PSScriptRoot\..\deps_tools\python\python.exe"

# Verify Python exists and is correct version
if (-not (Test-Path $PYTHON_EXE)) {
    Write-Host "[ERROR] Embedded Python not found: $PYTHON_EXE" -ForegroundColor Red
    Write-Host "[ERROR] Violation of dependency bootstrap principle!" -ForegroundColor Red
    Read-Host "Press Enter to exit"
    exit 1
}

$pythonVersion = & $PYTHON_EXE --version 2>&1
if ($pythonVersion -notmatch "3\.10") {
    Write-Host "[ERROR] Wrong Python version: $pythonVersion" -ForegroundColor Red
    Write-Host "[ERROR] Required: Python 3.10.11 (embedded)" -ForegroundColor Red
    Read-Host "Press Enter to exit"
    exit 1
}

Write-Host "======================================================================" -ForegroundColor Cyan
Write-Host "CFA Agent Build Tool (PowerShell)" -ForegroundColor Cyan
Write-Host "======================================================================" -ForegroundColor Cyan
Write-Host "[INFO] Using embedded Python: $pythonVersion" -ForegroundColor Green
Write-Host "[INFO] Python path: $PYTHON_EXE" -ForegroundColor Green
Write-Host ""

Write-Host "[INFO] Starting build..." -ForegroundColor Green
Write-Host ""

# Check PyInstaller
$pyinstallerCheck = & $PYTHON_EXE -m pip show pyinstaller 2>&1
if ($LASTEXITCODE -ne 0) {
    Write-Host "[INFO] Installing PyInstaller (embedded Python)..." -ForegroundColor Yellow
    & $PYTHON_EXE -m pip install pyinstaller
    if ($LASTEXITCODE -ne 0) {
        Write-Host "[ERROR] PyInstaller installation failed" -ForegroundColor Red
        Read-Host "Press Enter to exit"
        exit 1
    }
}

# Clean old Agent build
Write-Host "[INFO] Cleaning old CFA-Agent build files..." -ForegroundColor Yellow
if (Test-Path "build") { Remove-Item -Recurse -Force "build" -ErrorAction SilentlyContinue }
if (Test-Path "CFA-Agent.spec") { Remove-Item -Force "CFA-Agent.spec" -ErrorAction SilentlyContinue }
if (Test-Path "dist\CFA-Agent") { Remove-Item -Recurse -Force "dist\CFA-Agent" -ErrorAction SilentlyContinue }
Write-Host "[INFO] Old build cleaned" -ForegroundColor Green
Write-Host ""

# Check dependencies
if (-not (Test-Path "..\deps_tools\_site")) {
    Write-Host "[ERROR] Dependencies not found (..\deps_tools\_site)" -ForegroundColor Red
    Write-Host "[INFO] Please run: ..\deps_tools\_ensure.bat" -ForegroundColor Yellow
    Read-Host "Press Enter to exit"
    exit 1
}
Write-Host "[INFO] Dependencies found: ..\deps_tools\_site" -ForegroundColor Green
Write-Host ""

# Build pyinstaller command
$pyinstallerCmd = @(
    "--name", "CFA-Agent",
    "--onedir",
    "--console",
    "--noconfirm",
    "--icon=NONE",
    "--add-data", "../deps_tools/_site;deps_tools/_site",
    "--paths", "../deps_tools/_site",
    # ZeroMQ
    "--hidden-import=zmq",
    "--hidden-import=zmq.backend",
    "--hidden-import=zmq.backend.cython",
    "--hidden-import=zmq.sugar",
    # psutil (感知层)
    "--hidden-import=psutil",
    "--hidden-import=psutil._pswindows",
    # watchdog (文件监控)
    "--hidden-import=watchdog",
    "--hidden-import=watchdog.observers",
    "--hidden-import=watchdog.events",
    # ChromaDB
    "--hidden-import=chromadb",
    "--hidden-import=chromadb.config",
    "--hidden-import=chromadb.api",
    "--hidden-import=chromadb.db",
    "--hidden-import=chromadb.api.models",
    "--hidden-import=chromadb.api.types",
    "--hidden-import=chromadb.telemetry",
    "--hidden-import=chromadb.utils",
    "--hidden-import=chromadb.errors",
    "--hidden-import=chromadb.api.default",
    # CFA内部模块
    "--hidden-import=_perception",
    "--hidden-import=_event_bus",
    "--hidden-import=_fault_isolation",
    "--hidden-import=_write_intent",
    "--hidden-import=_pattern_matcher",
    "--hidden-import=_signal_validator",
    "--hidden-import=_signal_pipeline",
    "--hidden-import=_baseline_learner",
    "--hidden-import=_voice_approval",
    "--hidden-import=_wechat_approval",
    "--hidden-import=_agent_config",
    "--hidden-import=_perf_monitor",
    "--hidden-import=_log_manager",
    "--hidden-import=_action_layer",
    "--hidden-import=_file_watcher",
    "--hidden-import=_wild_architect",
    "--hidden-import=_cfa_lock",
    "--hidden-import=_config_manager",
    "--hidden-import=_meta_monitor",
    "--hidden-import=_lazy_sync",
    "--hidden-import=gate_daemon",
    "--hidden-import=redline_gate",
    "--hidden-import=signal_models",
    "--hidden-import=rts_signal_receiver",
    "--hidden-import=cnx_chroma",
    "--hidden-import=_chroma_concurrent",
    # 排除
    "--exclude-module=pkg_resources",
    "--exclude-module=setuptools"
)

# Add subprocess scripts (must be available as files for subprocess.run)
$pyinstallerCmd += "--add-data", "gate_daemon.py;."
$pyinstallerCmd += "--add-data", "redline_gate.py;."
$pyinstallerCmd += "--add-data", "cnx_chroma.py;."
$pyinstallerCmd += "--add-data", "_sync_documents.py;."
$pyinstallerCmd += "--add-data", "_auto_index.py;."

# Add main script
$pyinstallerCmd += "cfa_agent.py"

# Execute build
Write-Host "[INFO] Running PyInstaller..." -ForegroundColor Green
& $PYTHON_EXE -m PyInstaller $pyinstallerCmd

if ($LASTEXITCODE -ne 0) {
    Write-Host ""
    Write-Host "[ERROR] Build failed!" -ForegroundColor Red
    Read-Host "Press Enter to exit"
    exit 1
}

Write-Host ""
Write-Host "======================================================================" -ForegroundColor Green
Write-Host "[SUCCESS] CFA-Agent build completed!" -ForegroundColor Green
Write-Host "======================================================================" -ForegroundColor Green
Write-Host ""
Write-Host "Output: dist\CFA-Agent\CFA-Agent.exe" -ForegroundColor Cyan
Write-Host ""

# Check output
if (Test-Path "dist\CFA-Agent\CFA-Agent.exe") {
    $fileSize = (Get-Item "dist\CFA-Agent\CFA-Agent.exe").Length
    Write-Host "EXE size: $([math]::Round($fileSize / 1MB, 2)) MB" -ForegroundColor Cyan
    
    $dirSize = (Get-ChildItem "dist\CFA-Agent" -Recurse | Measure-Object -Property Length -Sum).Sum
    Write-Host "Total size: $([math]::Round($dirSize / 1MB, 2)) MB" -ForegroundColor Cyan
}

Write-Host ""
Write-Host "Usage:" -ForegroundColor Cyan
Write-Host "  dist\CFA-Agent\CFA-Agent.exe        # 生产模式" -ForegroundColor White
Write-Host "  cfa_agent.py                         # 开发模式" -ForegroundColor White
Write-Host ""
Write-Host "Agent通信端口:" -ForegroundColor Cyan
Write-Host "  REQ/REP: tcp://127.0.0.1:5555        # GUI查询" -ForegroundColor White
Write-Host "  PUB:     tcp://127.0.0.1:5556        # 状态广播" -ForegroundColor White
Write-Host "  PULL:    tcp://127.0.0.1:5558        # 事件总线" -ForegroundColor White
Write-Host ""
Write-Host "======================================================================" -ForegroundColor Green
Read-Host "Press Enter to exit"
