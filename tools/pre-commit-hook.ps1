# Git pre-commit hook - 闸门检查 (PowerShell 版本)
# 
# 安装方式：
# 1. 复制此文件到 .git/hooks/pre-commit.ps1
# 2. 配置 Git 使用 PowerShell：git config core.hooksPath .git/hooks
#
# 功能：
# - 代码提交前自动检查闸门状态
# - 如果闸门未通过，阻止提交
# - 支持 user-override 跳过检查

# 闸门检查器路径
$GateChecker = "$PSScriptRoot\_gate_checker.py"

# 检查是否有代码变更
$ChangedFiles = git diff --cached --name-only --diff-filter=ACM

if (-not $ChangedFiles) {
    Write-Host "[INFO] 没有代码变更，跳过闸门检查"
    exit 0
}

# 检查是否有代码文件变更（.py/.js/.ts/.jsx/.tsx）
$CodeFiles = $ChangedFiles | Where-Object { $_ -match '\.(py|js|ts|jsx|tsx)$' }

if (-not $CodeFiles) {
    Write-Host "[INFO] 没有代码文件变更，跳过闸门检查"
    exit 0
}

Write-Host "=== 闸门检查（Git Pre-Commit Hook）==="
Write-Host ""
Write-Host "检测到代码变更："
$CodeFiles | ForEach-Object { Write-Host "  $_" }
Write-Host ""

# 检查闸门状态
$Process = Start-Process -FilePath "python" -ArgumentList @("`"$GateChecker`"", "--check", "--operation", "Git commit", "--type", "code_change") -NoNewWindow -Wait -PassThru

# 检查返回值
if ($Process.ExitCode -eq 0) {
    Write-Host ""
    Write-Host "[OK] 闸门检查通过，允许提交"
    exit 0
} else {
    Write-Host ""
    Write-Host "[ERROR] 闸门检查未通过，禁止提交！"
    Write-Host ""
    Write-Host "解决方式："
    Write-Host "1. 完成缺失的闸门检查"
    Write-Host "2. 或使用 user-override 跳过：python _gate_checker.py --user-override --reason '原因'"
    Write-Host "3. 或使用 --no-verify 跳过钩子：git commit --no-verify -m '提交信息'"
    Write-Host ""
    exit 1
}
