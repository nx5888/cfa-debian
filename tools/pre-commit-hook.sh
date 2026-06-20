#!/bin/bash
# Git pre-commit hook - 闸门检查
# 
# 安装方式：
# 1. 复制此文件到 .git/hooks/pre-commit
# 2. 赋予执行权限：chmod +x .git/hooks/pre-commit
#
# 功能：
# - 代码提交前自动检查闸门状态
# - 如果闸门未通过，阻止提交
# - 支持 user-override 跳过检查

# 闸门检查器路径
GATE_CHECKER="D:/workspace/_memory_/tools/_gate_checker.py"

# 检查是否有代码变更
CHANGED_FILES=$(git diff --cached --name-only --diff-filter=ACM)

if [ -z "$CHANGED_FILES" ]; then
    echo "[INFO] 没有代码变更，跳过闸门检查"
    exit 0
fi

# 检查是否有代码文件变更（.py/.js/.ts/.jsx/.tsx）
CODE_FILES=$(echo "$CHANGED_FILES" | grep -E '\.(py|js|ts|jsx|tsx)$' || true)

if [ -z "$CODE_FILES" ]; then
    echo "[INFO] 没有代码文件变更，跳过闸门检查"
    exit 0
fi

echo "=== 闸门检查（Git Pre-Commit Hook）==="
echo ""
echo "检测到代码变更："
echo "$CODE_FILES"
echo ""

# 检查闸门状态
python "$GATE_CHECKER" --check --operation "Git commit" --type code_change

# 检查返回值
if [ $? -eq 0 ]; then
    echo ""
    echo "[OK] 闸门检查通过，允许提交"
    exit 0
else
    echo ""
    echo "[ERROR] 闸门检查未通过，禁止提交！"
    echo ""
    echo "解决方式："
    echo "1. 完成缺失的闸门检查"
    echo "2. 或使用 user-override 跳过：python _gate_checker.py --user-override --reason '原因'"
    echo "3. 或使用 --no-verify 跳过钩子：git commit --no-verify -m '提交信息'"
    echo ""
    exit 1
fi
