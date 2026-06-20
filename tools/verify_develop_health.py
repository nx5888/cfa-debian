#!/usr/bin/env python3
"""
verify_develop_health.py — DEVELOP.md健康度验证
================================================
每次Git commit前自动运行，确保DEVELOP.md完好无损

检查项：
1. 文件存在性
2. 文件大小（不能<10KB，不能>50MB）
3. UTF-8编码完整性
4. Markdown结构完整性（标题层级）
5. 关键章节存在性
6. 备份文件时效性

用法：
  python verify_develop_health.py [--backup]
"""

import os
import sys
import json
from pathlib import Path
from datetime import datetime

# 配置
DEVELOP_FILE = Path(__file__).parent.parent / "DEVELOP.md"
BACKUP_DIR = Path(__file__).parent.parent / "_cache" / "develop_backups"
HEALTH_LOG = Path(__file__).parent.parent / "_cache" / "develop_health.log"

# 关键章节列表（必须存在）
REQUIRED_SECTIONS = [
    "系统概览",
    "目录结构",
    "工具链详解",
    "CFA GUI 系统",
    "依赖管理体系",
]

# 文件大小限制
MIN_SIZE = 10 * 1024       # 10KB
MAX_SIZE = 50 * 1024 * 1024  # 50MB


def log_message(msg: str, level: str = "INFO"):
    """记录日志"""
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    log_line = f"[{timestamp}] [{level}] {msg}\n"
    
    os.makedirs(HEALTH_LOG.parent, exist_ok=True)
    with open(HEALTH_LOG, "a", encoding="utf-8") as f:
        f.write(log_line)
    
    print(log_line.strip())


def check_file_exists() -> bool:
    """检查1: 文件存在性"""
    if not DEVELOP_FILE.exists():
        log_message(f"DEVELOP.md不存在: {DEVELOP_FILE}", "ERROR")
        return False
    
    log_message(f"文件存在: {DEVELOP_FILE}")
    return True


def check_file_size() -> bool:
    """检查2: 文件大小"""
    size = DEVELOP_FILE.stat().st_size
    
    if size < MIN_SIZE:
        log_message(f"文件太小: {size}字节 < {MIN_SIZE}字节", "ERROR")
        return False
    
    if size > MAX_SIZE:
        log_message(f"文件太大: {size}字节 > {MAX_SIZE}字节", "WARNING")
        # 不阻止commit，但警告
    
    log_message(f"文件大小正常: {size/1024:.1f}KB")
    return True


def check_encoding() -> bool:
    """检查3: UTF-8编码完整性"""
    try:
        with open(DEVELOP_FILE, "r", encoding="utf-8") as f:
            content = f.read()
        
        # 检查是否有替换字符（编码错误标志）
        if "\ufffd" in content:
            log_message("发现UTF-8编码错误（替换字符）", "ERROR")
            return False
        
        log_message("UTF-8编码正常")
        return True
    
    except UnicodeDecodeError as e:
        log_message(f"UTF-8解码失败: {e}", "ERROR")
        return False


def check_markdown_structure() -> bool:
    """检查4: Markdown结构完整性"""
    with open(DEVELOP_FILE, "r", encoding="utf-8") as f:
        lines = f.readlines()
    
    # 检查标题层级
    h1_count = 0
    h2_count = 0
    has_toc = False
    
    for i, line in enumerate(lines[:100], 1):  # 只检查前100行
        if line.startswith("# ") and not line.startswith("## "):
            h1_count += 1
        if line.startswith("## "):
            h2_count += 1
        if "目录" in line or "TOC" in line or "Table of Contents" in line:
            has_toc = True
    
    if h1_count == 0:
        log_message("缺少H1标题", "ERROR")
        return False
    
    if h2_count < 3:
        log_message(f"H2标题太少: {h2_count}个", "WARNING")
    
    if not has_toc:
        log_message("缺少目录（TOC）", "WARNING")
    
    log_message(f"Markdown结构正常: H1={h1_count}, H2={h2_count}")
    return True


def check_required_sections() -> bool:
    """检查5: 关键章节存在性"""
    with open(DEVELOP_FILE, "r", encoding="utf-8") as f:
        content = f.read()
    
    missing = []
    for section in REQUIRED_SECTIONS:
        if section not in content:
            missing.append(section)
    
    if missing:
        log_message(f"缺少关键章节: {', '.join(missing)}", "ERROR")
        return False
    
    log_message(f"关键章节完整: {len(REQUIRED_SECTIONS)}个")
    return True


def create_backup() -> bool:
    """创建备份"""
    try:
        os.makedirs(BACKUP_DIR, exist_ok=True)
        
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_file = BACKUP_DIR / f"DEVELOP_{timestamp}.md"
        
        # 复制文件
        import shutil
        shutil.copy2(DEVELOP_FILE, backup_file)
        
        # 清理旧备份（保留最近10个）
        backups = sorted(BACKUP_DIR.glob("DEVELOP_*.md"))
        if len(backups) > 10:
            for old in backups[:-10]:
                old.unlink()
        
        log_message(f"备份创建: {backup_file.name}")
        return True
    
    except Exception as e:
        log_message(f"备份失败: {e}", "ERROR")
        return False


def check_backup_freshness() -> bool:
    """检查6: 备份文件时效性"""
    if not BACKUP_DIR.exists():
        log_message("备份目录不存在", "WARNING")
        return True  # 不阻止
    
    backups = sorted(BACKUP_DIR.glob("DEVELOP_*.md"))
    if not backups:
        log_message("没有备份文件", "WARNING")
        return True
    
    latest = backups[-1]
    age_hours = (datetime.now() - datetime.fromtimestamp(latest.stat().st_mtime)).total_seconds() / 3600
    
    if age_hours > 168:  # 7天
        log_message(f"备份过期: {age_hours:.0f}小时", "WARNING")
    else:
        log_message(f"备份新鲜: {age_hours:.0f}小时前")
    
    return True


def main():
    """主函数"""
    print("=" * 60)
    print("DEVELOP.md 健康度验证")
    print("=" * 60)
    
    checks = [
        ("文件存在性", check_file_exists),
        ("文件大小", check_file_size),
        ("UTF-8编码", check_encoding),
        ("Markdown结构", check_markdown_structure),
        ("关键章节", check_required_sections),
    ]
    
    # 执行检查
    failed = []
    for name, check_func in checks:
        try:
            if not check_func():
                failed.append(name)
        except Exception as e:
            log_message(f"检查异常 [{name}]: {e}", "ERROR")
            failed.append(name)
    
    # 备份
    if "--backup" in sys.argv:
        create_backup()
    check_backup_freshness()
    
    # 结果
    print("\n" + "=" * 60)
    if failed:
        print(f"[FAIL] 验证失败: {', '.join(failed)}")
        log_message(f"验证失败: {', '.join(failed)}", "ERROR")
        sys.exit(1)
    else:
        print("[PASS] 验证通过：DEVELOP.md健康度良好")
        log_message("验证通过", "INFO")
        sys.exit(0)


if __name__ == "__main__":
    main()
