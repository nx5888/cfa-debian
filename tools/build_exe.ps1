# build_exe.ps1 - CFA GUI Build Script (PowerShell version)
# ===================================
# Package CFA GUI as Windows executable using PyInstaller
# CRITICAL: Must use project embedded Python 3.10.11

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
    Write-Host "[ERROR] Violation of dependency bootstrap principle!" -ForegroundColor Red
    Read-Host "Press Enter to exit"
    exit 1
}

Write-Host "======================================================================" -ForegroundColor Cyan
Write-Host "CFA GUI Build Tool (PowerShell)" -ForegroundColor Cyan
Write-Host "======================================================================" -ForegroundColor Cyan
Write-Host "[INFO] Using embedded Python: $pythonVersion" -ForegroundColor Green
Write-Host "[INFO] Python path: $PYTHON_EXE" -ForegroundColor Green
Write-Host ""

Write-Host "[INFO] Starting build..." -ForegroundColor Green
Write-Host ""

# Check PyInstaller (using embedded Python)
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

# Clean old build (只清理CFA-GUI相关，保留注册机等其他文件)
Write-Host "[INFO] Cleaning old CFA-GUI build files..." -ForegroundColor Yellow
if (Test-Path "build") { Remove-Item -Recurse -Force "build" -ErrorAction SilentlyContinue }
if (Test-Path "CFA-GUI.spec") { Remove-Item -Force "CFA-GUI.spec" -ErrorAction SilentlyContinue }
if (Test-Path "dist\CFA-GUI") { Remove-Item -Recurse -Force "dist\CFA-GUI" -ErrorAction SilentlyContinue }
if (Test-Path "dist\CFA-GUI.exe") { Remove-Item -Force "dist\CFA-GUI.exe" -ErrorAction SilentlyContinue }
Write-Host "[INFO] Preserved: CFA-License-Issuer.exe and other files in dist/" -ForegroundColor Green
Write-Host ""

# Check if frontend files exist
$guiData = ""
if (Test-Path "dist\gui") {
    $guiData = '--add-data "dist/gui;dist/gui"'
} else {
    Write-Host "[WARNING] Frontend files not found (dist\gui)" -ForegroundColor Yellow
    Write-Host "[INFO] Will only package backend API service" -ForegroundColor Yellow
}

# Check if dependencies exist
if (-not (Test-Path "..\deps_tools\_site")) {
    Write-Host "[ERROR] Dependencies not found (..\deps_tools\_site)" -ForegroundColor Red
    Write-Host "[INFO] Please install dependencies first:" -ForegroundColor Yellow
    Write-Host "   pip install -t ..\deps_tools\_site fastapi uvicorn websockets jinja2 pydantic" -ForegroundColor Yellow
    Read-Host "Press Enter to exit"
    exit 1
}
Write-Host "[INFO] Dependencies found: ..\deps_tools\_site" -ForegroundColor Green
Write-Host ""

# Build pyinstaller command
$pyinstallerCmd = @(
    "--name", "CFA-GUI",
    "--onedir",
    "--windowed",
    "--noconfirm",
    "--icon=NONE",
    "--add-data", "../deps_tools/_site;deps_tools/_site",
    "--paths", "../deps_tools/_site",
    "--hidden-import=fastapi",
    "--hidden-import=uvicorn",
    "--hidden-import=websockets",
    "--hidden-import=jinja2",
    "--hidden-import=pydantic",
    "--hidden-import=starlette",
    "--hidden-import=click",
    "--hidden-import=h11",
    "--hidden-import=httpcore",
    "--hidden-import=httpx",
    "--hidden-import=anyio",
    "--hidden-import=sniffio",
    "--hidden-import=pystray",
    "--hidden-import=PIL",
    "--hidden-import=PIL.Image",
    "--hidden-import=PIL.ImageDraw",
    "--hidden-import=pystray._win32",
    "--hidden-import=chromadb",
    "--hidden-import=chromadb.config",
    "--hidden-import=chromadb.api",
    "--hidden-import=chromadb.db",
    "--hidden-import=chromadb.api.models",
    "--hidden-import=chromadb.api.types",
    "--hidden-import=chromadb.telemetry",
    "--hidden-import=chromadb.telemetry.product",
    "--hidden-import=chromadb.telemetry.product.posthog",
    "--hidden-import=chromadb.telemetry.product.events",
    "--hidden-import=chromadb.utils",
    "--hidden-import=chromadb.errors",
    "--hidden-import=chromadb.api.default",
    "--hidden-import=chromadb.api.rust",
    "--hidden-import=_chroma_concurrent",
    "--hidden-import=_cfa_lock",
    "--hidden-import=_config_manager",
    "--hidden-import=_wild_architect",
    "--hidden-import=_gate_checker",
    "--hidden-import=_cfa_monitor",
    "--hidden-import=_lazy_sync",
    "--hidden-import=_sync_documents",
    "--exclude-module=pkg_resources",
    "--exclude-module=setuptools"  # 修复：跳过setuptools hook避免版本比较TypeError
)

# Add gui data if exists
if ($guiData) {
    $pyinstallerCmd += "--add-data", "dist/gui;gui"
}

# Add subprocess scripts (must be available as files for subprocess.run)
$pyinstallerCmd += "--add-data", "_sync_documents.py;."
$pyinstallerCmd += "--add-data", "cnx_chroma.py;."
$pyinstallerCmd += "--add-data", "_auto_index.py;."

# Add main script
$pyinstallerCmd += "_gui_server.py"

# Execute build using embedded Python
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
Write-Host "[SUCCESS] Build completed!" -ForegroundColor Green
Write-Host "======================================================================" -ForegroundColor Green
Write-Host ""
Write-Host "Executable location: dist\CFA-GUI.exe" -ForegroundColor Cyan
Write-Host ""

# Check file size
if (Test-Path "dist\CFA-GUI.exe") {
    $fileSize = (Get-Item "dist\CFA-GUI.exe").Length
    Write-Host "File size: $([math]::Round($fileSize / 1MB, 2)) MB ($fileSize bytes)" -ForegroundColor Cyan
}

Write-Host ""
Write-Host "[INFO] Dependencies are bundled into exe, no external environment needed" -ForegroundColor Green
Write-Host ""
Write-Host "Usage:" -ForegroundColor Cyan
Write-Host "  1. Double-click CFA-GUI.exe to start service" -ForegroundColor White
Write-Host "  2. Open browser: http://localhost:8899" -ForegroundColor White
Write-Host "  3. Service runs in system tray, right-click to exit" -ForegroundColor White
Write-Host ""
Write-Host "Test suggestions:" -ForegroundColor Cyan
Write-Host "  1. Check logs: logs\gui_server.log" -ForegroundColor White
Write-Host "  2. Verify API: http://localhost:8899/api/health" -ForegroundColor White
Write-Host "  3. If issues occur, check log file for troubleshooting" -ForegroundColor White
Write-Host ""
Write-Host "======================================================================" -ForegroundColor Green
Read-Host "Press Enter to exit"
