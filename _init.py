#!/usr/bin/env python3
"""
_memory/ initialization and system detection script.
Run after copying _memory to a new system/install.

Detects OS, validates paths, generates platform-specific config,
and creates the .backup/ directory if missing.

Usage:
    python _init.py          # Interactive check
    python _init.py --quiet  # Silent, exit code only
"""

import os
import sys
import shutil
import platform
import json

MEMORY_DIR = os.path.dirname(os.path.abspath(__file__))
BACKUP_DIR = os.path.join(MEMORY_DIR, ".backup")
CACHE_DIR = os.path.join(MEMORY_DIR, "_cache")

REQUIRED_DIRS = [BACKUP_DIR, CACHE_DIR]
REQUIRED_FILES = [
    "CHEATSHEET.md",
    "MEMORY.md",
    "PROFILE.md",
    "AGENTS.md",
    "_check.py",
]
CACHE_FILES = [
    "HOT_CACHE.md",
    "FCG_LOOP.md",
]
REQUIRED_SKILLS = [
    "ask_qwen", "browser_cdp", "browser_visible", "channel_message",
    "chat_with_agent", "cron", "dingtalk_channel", "docx", "file_reader",
    "guidance", "himalaya", "make_plan", "multi_agent_collaboration",
    "news", "pdf", "pptx", "QA_source_index", "qwen_api",
    "rts_debug", "rts_project", "rts_python_backend", "rts_stock_data",
    "rts_tauri_build", "tauri_ai_tools", "xlsx",
    "fndepot",
]


def detect_os():
    """Detect OS and return normalized name + common commands."""
    system = platform.system().lower()
    if system == "windows":
        return {
            "os": "windows",
            "path_sep": "\\",
            "python_cmd": "python",
            "kill_by_port": 'netstat -ano | findstr ":PORT"',
            "kill_by_name": "taskkill /f /im NAME.exe",
            "shell_ext": ".bat",
            "shell_comment": "rem",
        }
    elif system == "linux":
        return {
            "os": "linux",
            "path_sep": "/",
            "python_cmd": "python3",
            "kill_by_port": "ss -tulpn | grep :PORT",
            "kill_by_name": "pkill NAME",
            "shell_ext": ".sh",
            "shell_comment": "#",
        }
    elif system == "darwin":
        return {
            "os": "macos",
            "path_sep": "/",
            "python_cmd": "python3",
            "kill_by_port": "lsof -i :PORT",
            "kill_by_name": "pkill NAME",
            "shell_ext": ".sh",
            "shell_comment": "#",
        }
    else:
        return {
            "os": system,
            "path_sep": "/",
            "python_cmd": "python3",
            "kill_by_port": "lsof -i :PORT",
            "kill_by_name": "pkill NAME",
            "shell_ext": ".sh",
            "shell_comment": "#",
        }


def init_backup():
    """Ensure .backup/ exists and has current versions of key files."""
    os.makedirs(BACKUP_DIR, exist_ok=True)
    for fname in REQUIRED_FILES:
        src = os.path.join(MEMORY_DIR, fname)
        dst = os.path.join(BACKUP_DIR, fname)
        if os.path.exists(src):
            if not os.path.exists(dst) or (
                os.path.getmtime(src) > os.path.getmtime(dst)
            ):
                shutil.copy2(src, dst)
                yield f"  Backup created: {fname}"
        else:
            yield f"  [WARN] Missing source: {fname}"


def init_cache():
    """Ensure _cache/ exists."""
    os.makedirs(CACHE_DIR, exist_ok=True)
    for fname in CACHE_FILES:
        fpath = os.path.join(CACHE_DIR, fname)
        if not os.path.exists(fpath):
            yield f"  [WARN] Missing cache file: {fname}"


def verify_structure():
    """Verify all required directories and files exist."""
    issues = []
    for d in REQUIRED_DIRS:
        if not os.path.exists(d):
            issues.append(f"Missing directory: {d}")

    for f in REQUIRED_FILES:
        if not os.path.exists(os.path.join(MEMORY_DIR, f)):
            issues.append(f"Missing file: {f}")

    for s in REQUIRED_SKILLS:
        skill_dir = os.path.join(MEMORY_DIR, "skills", s)
        if not os.path.exists(skill_dir):
            issues.append(f"Missing skill: {s} (expected: {skill_dir})")

    return issues


def write_manifest(os_info):
    """Write system manifest for agent to read on startup."""
    manifest = {
        "version": "1.0",
        "init_date": None,  # filled below
        "os": os_info["os"],
        "path_separator": os_info["path_sep"],
        "python_command": os_info["python_cmd"],
        "paths": {
            "memory_root": ".",
            "backup_dir": ".backup",
            "cache_dir": "_cache",
            "skills_dir": "skills",
            "check_script": "_check.py",
            "init_script": "_init.py",
        },
        "required_files": REQUIRED_FILES,
        "required_skills": REQUIRED_SKILLS,
        "status": "initialized",
    }

    from datetime import datetime

    manifest["init_date"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    manifest_path = os.path.join(MEMORY_DIR, "_manifest.json")

    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False)

    return manifest_path


def main():
    quiet = "--quiet" in sys.argv

    if not quiet:
        print("=" * 50)
        print(" _memory/ System Initialization")
        print("=" * 50)
        print()
        print(f"  Memory root: {MEMORY_DIR}")
        print()

    # Detect OS
    os_info = detect_os()
    if not quiet:
        print(f"[1/5] Detected OS: {os_info['os']}")
        print(f"      Python: {os_info['python_cmd']}")
        print(f"      Path separator: {os_info['path_sep']}")

    # Verify structure
    issues = verify_structure()
    if not quiet:
        print(f"\n[2/5] Structure check: ", end="")
        if issues:
            print(f"{len(issues)} issues")
            for i in issues:
                print(f"      {i}")
        else:
            print("OK")

    # Init backup
    backup_results = list(init_backup())
    if not quiet:
        print(f"\n[3/5] Backup init: {len(backup_results)} actions")
        for r in backup_results:
            print(f"      {r}")

    # Init cache
    cache_results = list(init_cache())
    if not quiet:
        print(f"\n[4/5] Cache init: {len(cache_results)} actions")
        for r in cache_results:
            print(f"      {r}")

    # Write manifest
    manifest_path = write_manifest(os_info)
    if not quiet:
        print(f"\n[5/5] Manifest written: {manifest_path}")

    # Init vault (encrypted credentials store)
    vault_ok = False
    vault_init_path = os.path.join(MEMORY_DIR, "skills", "fndepot", "vault.py")
    if os.path.exists(vault_init_path):
        try:
            sys.path.insert(0, os.path.join(MEMORY_DIR, "skills", "fndepot"))
            import vault
            vault.init_vault()
            vault_ok = True
            if not quiet:
                print(f"\n[6/6] Vault initialized: encrypted credential store ready")
        except Exception as e:
            if not quiet:
                print(f"\n[6/6] Vault init skipped: {e}")
    else:
        if not quiet:
            print(f"\n[6/6] Vault not available (fndepot skill missing)")

    # Summary
    if not quiet:
        print()
        if issues:
            print(f"[WARN] {len(issues)} issues found. See above.")
            print("       Run 'python _check.py' for integrity verification.")
        else:
            print("[OK] System initialized. Ready for integration.")
            print("       Run 'python _check.py' to verify file integrity.")
        print()

    return 0 if not issues else 1


if __name__ == "__main__":
    sys.exit(main())
