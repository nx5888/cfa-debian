#!/bin/bash
# ==========================================
# CFA启动协议一键修复脚本（Linux/macOS）
# ==========================================
# 用法：
#   chmod +x 修复.sh
#   ./修复.sh              - 交互式修复
#   ./修复.sh --auto       - 自动修复
#   ./修复.sh --check      - 仅检查
# ==========================================

echo "============================================================"
echo "CFA启动协议一键修复工具（Linux/macOS）"
echo "============================================================"
echo

# 切换到_memory_目录
cd "$(dirname "$0")"

# 检查Python是否可用
if ! command -v python3 &> /dev/null; then
    echo "❌ Python3未安装或不在PATH中"
    echo
    echo "请安装Python 3.8+并添加到系统PATH"
    exit 1
fi

# 解析参数
MODE=""
if [ "$1" = "--auto" ]; then
    MODE="--auto"
elif [ "$1" = "--check" ]; then
    MODE="--check-only"
fi

# 执行修复脚本
echo "🚀 启动修复工具..."
echo
python3 tools/quick_fix.py $MODE

# 保留退出码
exit $?
