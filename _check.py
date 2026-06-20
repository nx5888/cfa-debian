#!/usr/bin/env python3
"""
_memory/ integrity check script (v2 — migration-aware)
Cross-platform (Python 3.7+). Replaces _check.ps1 and _check.bat.
Verifies key files have L0_CHECK markers, auto-restores from .backup.
--full: run comprehensive migration diagnostics.
"""

import os
import sys
import shutil
import json
import subprocess

MEMORY_DIR = os.path.dirname(os.path.abspath(__file__))
BACKUP_DIR = os.path.join(MEMORY_DIR, ".backup")

KEY_FILES = {
    "CHEATSHEET.md": "L0_CHECK",
    "MEMORY.md": "L0_CHECK",
    "PROFILE.md": "L0_CHECK",
    "AGENTS.md": "L0_CHECK",
}


def check_file(filename, marker):
    filepath = os.path.join(MEMORY_DIR, filename)
    backuppath = os.path.join(BACKUP_DIR, filename)

    if not os.path.exists(filepath):
        print(f"[!! MISSING] {filename} — file not found")
        if os.path.exists(backuppath):
            shutil.copy2(backuppath, filepath)
            print(f"    Restored from .backup")
            return False
        else:
            print(f"    No backup available")
            return False

    with open(filepath, "r", encoding="utf-8") as f:
        first_line = f.readline()

    if marker not in first_line:
        print(f"[!! CORRUPT] {filename} — header mismatch")
        print(f"    Expected marker: {marker}")
        print(f"    First line: {first_line.strip()}")
        if os.path.exists(backuppath):
            shutil.copy2(backuppath, filepath)
            print(f"    Restored from .backup")
            return False
        else:
            print(f"    No backup available")
            return False

    print(f"[OK] {filename}")
    return True


def safe_path_exists(p):
    try:
        return os.path.exists(p)
    except OSError:
        return False


def check_migration():
    """扩展迁移诊断：检测新 Agent 挂载时的常见问题"""
    issues = []
    warnings = []

    # 1. 目录命名混淆检测
    parent = os.path.dirname(MEMORY_DIR)
    wrong1 = os.path.join(parent, "_memory")  # 无下划线
    wrong2 = os.path.join(os.path.dirname(parent), "_memory")  # 上一级
    for suspect, desc in [(wrong1, "无尾划线 _memory"), (wrong2, "项目级 _memory")]:
        if safe_path_exists(suspect) and os.path.isdir(suspect):
            # 检查是否也有 AGENTS.md，说明是另一个记忆库
            if safe_path_exists(os.path.join(suspect, "AGENTS.md")):
                warnings.append(f"发现疑似旧记忆库: {suspect} ({desc})")

    # 2. deps_tools 完整性
    deps_dir = os.path.join(MEMORY_DIR, "deps_tools")
    deps_site = os.path.join(deps_dir, "_site")
    deps_python = os.path.join(deps_dir, "python", "python.exe")
    deps_bootstrap = os.path.join(deps_dir, "_bootstrap.py")
    deps_ensure = os.path.join(deps_dir, "_ensure.bat")
    deps_models = os.path.join(deps_dir, "models", "bge-small-zh-v1.5")

    if not safe_path_exists(deps_dir):
        issues.append(f"deps_tools/ 缺失 — 重装后需还原或运行 _ensure.bat")
    else:
        if not safe_path_exists(deps_site):
            issues.append(f"deps_tools/_site/ 缺失 — 运行 _ensure.bat 安装依赖")
        if not safe_path_exists(deps_python):
            issues.append(f"deps_tools/python/python.exe 缺失 — 独立 Python 环境未就绪")
        if not safe_path_exists(deps_bootstrap):
            issues.append(f"deps_tools/_bootstrap.py 缺失 — 依赖自举模块丢失")
        if not safe_path_exists(deps_ensure):
            warnings.append(f"deps_tools/_ensure.bat 缺失 — 一键修复脚本丢失")
        if not safe_path_exists(deps_models):
            warnings.append(f"BGE 模型缺失: {deps_models} — 检索可能降级")

    # 3. 向量库
    vdb = os.path.join(MEMORY_DIR, "vector_db")
    if not safe_path_exists(vdb):
        issues.append(f"vector_db/ 不存在 — 需运行 cnx_chroma.py --init")
    elif not safe_path_exists(os.path.join(vdb, "chroma.sqlite3")):
        warnings.append(f"vector_db/ 无 chroma.sqlite3 — 向量库可能不完整")

    # 4. Manifest 一致性
    manifest = os.path.join(MEMORY_DIR, "_manifest.json")
    if not safe_path_exists(manifest):
        issues.append(f"_manifest.json 缺失 — 需运行 _init.py")
    else:
        try:
            with open(manifest, "r", encoding="utf-8") as f:
                m = json.load(f)
            manifest_os = m.get("os", "")
            current_os = sys.platform
            is_mismatch = False
            if manifest_os == "windows" and current_os not in ("win32", "cygwin"):
                is_mismatch = True
            elif manifest_os == "linux" and "linux" not in current_os:
                is_mismatch = True
            elif manifest_os == "darwin" and "darwin" not in current_os:
                is_mismatch = True
            if is_mismatch:
                warnings.append(f"Manifest OS={manifest_os} 但当前系统={current_os} — 跨平台迁移，建议运行 _init.py")
            # 检查必需技能
            required = m.get("required_skills", [])
            skills_dir = os.path.join(MEMORY_DIR, "skills")
            missing_skills = []
            for sk in required:
                if not safe_path_exists(os.path.join(skills_dir, sk)):
                    missing_skills.append(sk)
            if missing_skills:
                issues.append(f"缺失技能模块: {', '.join(missing_skills[:5])}")
        except (json.JSONDecodeError, OSError) as e:
            issues.append(f"_manifest.json 解析失败: {e}")

    # 5. 缓存文件完整性
    cache_dir = os.path.join(MEMORY_DIR, "_cache")
    expected_cache = ["HOT_CACHE.md", "FCG_LOOP.md", "ARCHITECTURE.md",
                       "ASSOCIATIVE_INDEX.json", "KEYWORD_INDEX.json"]
    for cf in expected_cache:
        if not safe_path_exists(os.path.join(cache_dir, cf)):
            warnings.append(f"_cache/{cf} 缺失 — 可能会降低检索效率")

    # 6. .backup/ 健康
    if not safe_path_exists(BACKUP_DIR):
        warnings.append(f".backup/ 不存在 — 自动恢复机制不可用")
    else:
        backup_files = os.listdir(BACKUP_DIR)
        if len(backup_files) < 3:
            warnings.append(f".backup/ 仅 {len(backup_files)} 个文件 — 备份可能不完整")

    # 7. 项目 AGENTS.md 路径引用检测
    for root, dirs, files in os.walk(MEMORY_DIR):
        for f in files:
            if f == "AGENTS.md":
                fp = os.path.join(root, f)
                try:
                    with open(fp, "r", encoding="utf-8") as fh:
                        content = fh.read(2000)
                    if "_memory\\" in content and "_memory_\\" not in content:
                        warnings.append(f"{fp}: 引用 `_memory\\` 可能应为 `_memory_\\`")
                    if "../_memory/" in content:
                        pass  # 中央库 AGENTS.md 本身使用 `_memory/` 自引用是正常的
                except Exception:
                    pass
            if len(warnings) > 8:  # 避免过多
                break

    # === 输出 ===
    print()
    print("=== 迁移诊断 ===")
    if issues:
        print(f"  [ERR] 需修复 ({len(issues)} 项):")
        for i, msg in enumerate(issues, 1):
            print(f"    {i}. {msg}")
    else:
        print("  [OK] 无阻断性问题")

    if warnings:
        print(f"  [WARN] 建议关注 ({len(warnings)} 项):")
        for i, msg in enumerate(warnings, 1):
            print(f"    {i}. {msg}")
    else:
        print("  [OK] 无警告")

    return len(issues), len(warnings)


def main():
    do_full = "--full" in sys.argv or "-f" in sys.argv

    print(f"[Integrity Check] _memory/ key files")
    print(f"  Location: {MEMORY_DIR}")
    print()

    all_ok = True
    for filename, marker in KEY_FILES.items():
        if not check_file(filename, marker):
            all_ok = False

    print()

    issue_count, warn_count = 0, 0
    if do_full:
        issue_count, warn_count = check_migration()

    if all_ok and issue_count == 0:
        print("[All OK] All memory files intact.")
        return 0
    elif all_ok and issue_count > 0:
        print(f"[WARN] Core files OK, but {issue_count} migration issues found.")
        return 1
    else:
        print("[WARN] Some files were restored from backup. Check daily log.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
