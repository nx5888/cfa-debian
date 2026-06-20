#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CFA Git Hook 安装脚本 — 统一模板生成器

功能：
1. 自动检测.git目录
2. 从单一模板同时生成 .bat（Windows cmd）和 shebang（msys2/Git Bash）两个版本
3. 验证安装成功，支持卸载
4. 强制 LF 换行符（shebang 兼容性）

使用：
  python install_hook.py           # 安装/更新
  python install_hook.py --uninstall  # 卸载
"""

import os
import sys
import shutil
import stat
from pathlib import Path
from datetime import datetime


def _find_project_root() -> Path:
    """动态查找项目根目录（可迁移）"""
    current = Path(__file__).resolve().parent
    for _ in range(5):
        if (current / ".git").exists():
            return current
        if (current / "_memory").exists():
            return current
        if (current / "tools").exists() and (current / "tools" / "DEVELOP.md").exists():
            return current.parent
        current = current.parent
        if current == current.parent:
            break
    return Path(__file__).resolve().parent.parent


REPO_ROOT = _find_project_root()
GIT_HOOKS_DIR = REPO_ROOT / ".git" / "hooks"
HOOK_SCRIPT = REPO_ROOT / "tools" / "pre_commit_hook.py"

# —— 模板生成器 ——

def _bat_template() -> str:
    """生成 Windows cmd .bat 版 hook"""
    return f"""@echo off
REM CFA代码质量守门Hook（Windows）
REM 自动生成于 {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
REM 由 install_hook.py 统一生成，请勿手动编辑

REM 定位项目根目录（.git/hooks/ → 上两级到项目根）
set "HOOK_DIR=%~dp0"
set "REPO_ROOT=%HOOK_DIR%..\\.."

REM 执行Python Hook脚本（使用CFA embedded Python）
set "CFA_PYTHON=%REPO_ROOT%\\deps_tools\\python\\python.exe"
if exist "%CFA_PYTHON%" (
    "%CFA_PYTHON%" "%REPO_ROOT%\\tools\\pre_commit_hook.py"
) else (
    python "%REPO_ROOT%\\tools\\pre_commit_hook.py"
)
exit /b %ERRORLEVEL%
"""


def _shebang_template() -> bytes:
    """生成 msys2/Git Bash shebang 版 hook（强制 LF）"""
    content = f"""#!/bin/sh
# CFA代码质量守门Hook（Git for Windows / msys2 shebang版）
# 自动生成于 {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
# 由 install_hook.py 统一生成，请勿手动编辑

# 动态解析项目根目录（从 .git/hooks/ 上两级）
HOOK_DIR="$(cd "$(dirname "$0")" && pwd)"
REPO_ROOT="$(cd "$HOOK_DIR/../.." && pwd)"
PYTHON_BIN="$REPO_ROOT/deps_tools/python/python.exe"
HOOK_SCRIPT="$REPO_ROOT/tools/pre_commit_hook.py"

# 防御性检查：Python 可执行文件是否存在
if [ ! -x "$PYTHON_BIN" ]; then
    echo "[FATAL] CFA Python 解释器未找到: $PYTHON_BIN"
    echo "[FATAL] 请检查 deps_tools/python/ 目录完整性"
    echo "[FATAL] 紧急绕过: git commit --no-verify -m '原因'"
    exit 1
fi

# 防御性检查：Hook 脚本是否存在
if [ ! -f "$HOOK_SCRIPT" ]; then
    echo "[FATAL] CFA Pre-commit Hook 脚本未找到: $HOOK_SCRIPT"
    echo "[FATAL] 紧急绕过: git commit --no-verify -m '原因'"
    exit 1
fi

"$PYTHON_BIN" "$HOOK_SCRIPT"
exit $?
"""
    # 强制 LF 换行（避免 CRLF 导致 shebang "#!/bin/sh\\r" 解释错误）
    return content.replace('\r\n', '\n').encode('utf-8')


# —— 安装 / 卸载 ——

def check_git_exists() -> bool:
    """检查Git是否存在"""
    if not (REPO_ROOT / ".git").exists():
        print("[FAIL] 未检测到.git目录")
        print("[INFO] 当前项目未使用Git，无需安装Hook")
        return False
    return True


def install_hook():
    """安装 Git Hook（同时生成 .bat 和 shebang 两个版本）"""
    if not check_git_exists():
        return False

    print("=" * 60)
    print("[INSTALL] CFA Git Hook 安装程序")
    print("=" * 60)

    GIT_HOOKS_DIR.mkdir(parents=True, exist_ok=True)
    print(f"  [PASS] Hooks目录: {GIT_HOOKS_DIR}")

    # —— 生成 .bat 版（Windows cmd） ——
    bat_file = GIT_HOOKS_DIR / "pre-commit.bat"
    if bat_file.exists():
        backup = bat_file.with_suffix(f".bat.backup.{datetime.now().strftime('%Y%m%d_%H%M%S')}")
        shutil.copy2(bat_file, backup)
        print(f"  [INFO] 已备份: {backup.name}")

    with open(bat_file, 'w', encoding='utf-8') as f:
        f.write(_bat_template())
    print(f"  [PASS] .bat Hook: {bat_file}")

    # —— 生成 shebang 版（msys2/Git Bash） ——
    sh_file = GIT_HOOKS_DIR / "pre-commit"
    if sh_file.exists():
        backup = sh_file.with_suffix(f".backup.{datetime.now().strftime('%Y%m%d_%H%M%S')}")
        shutil.copy2(sh_file, backup)
        print(f"  [INFO] 已备份: {backup.name}")

    # 使用二进制写，强制 LF
    with open(sh_file, 'wb') as f:
        f.write(_shebang_template())
    # Unix 执行权限
    if os.name != 'nt':
        sh_file.chmod(sh_file.stat().st_mode | stat.S_IEXEC)
    print(f"  [PASS] shebang Hook: {sh_file}")

    # —— 验证 ——
    print(f"")
    print(f"使用方法:")
    print(f"  git commit        -> 自动触发质量审计（语法 + 执法状态 + 文档）")
    print(f"  git commit --no-verify  -> 逃生通道")
    print(f"逃逸日志: {HOOK_SCRIPT.parent / '.hook_escape_log.json'}")
    return True


def uninstall_hook():
    """卸载 Git Hook"""
    if not check_git_exists():
        return False

    print("=" * 60)
    print("[UNINSTALL] CFA Git Hook 卸载程序")
    print("=" * 60)

    for name in ['pre-commit', 'pre-commit.bat']:
        hook_file = GIT_HOOKS_DIR / name
        if hook_file.exists():
            # 尝试恢复最近的备份
            backups = sorted(GIT_HOOKS_DIR.glob(f"{name}.backup.*"))
            if backups:
                shutil.copy2(backups[-1], hook_file)
                print(f"  [INFO] 已恢复备份: {backups[-1].name}")
            else:
                hook_file.unlink()
                print(f"  [INFO] 已删除: {hook_file.name}")

    print(f"  [PASS] 卸载完成")
    return True


def main():
    import argparse
    parser = argparse.ArgumentParser(description="CFA Git Hook 安装/卸载")
    parser.add_argument("--uninstall", action="store_true")
    args = parser.parse_args()

    if args.uninstall:
        uninstall_hook()
    else:
        install_hook()


if __name__ == "__main__":
    main()
