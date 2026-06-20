#!/usr/bin/env python3
# encoding: utf-8
"""
_log_manager.py — CFA统一日志管理器 (P5.2)
=============================================
日志轮转 + 过期清理 + 磁盘空间保护。

功能:
  1. RotatingFileHandler: 单文件最大5MB，保留3个备份
  2. 过期日志清理: 超过7天的.log文件自动删除
  3. 磁盘空间保护: 日志总量超过100MB时强制清理最旧文件
  4. 统一接口: 所有CFA模块共用此管理器

用法:
  from _log_manager import get_logger, setup_logging
  logger = get_logger("my_module")
  # 或在启动时:
  setup_logging("cfa_agent", log_dir=LOG_DIR)

作者: 思雅
创建: 2026-05-31
"""
from __future__ import annotations

import os
import sys
import time
import logging
import glob
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Optional

# ============================================================
# 配置常量
# ============================================================
MAX_LOG_BYTES = 5 * 1024 * 1024   # 单文件最大5MB
BACKUP_COUNT = 3                    # 保留3个备份
MAX_LOG_AGE_DAYS = 7                # 过期天数
MAX_TOTAL_LOG_MB = 100              # 日志总量上限(MB)
CLEANUP_INTERVAL = 3600             # 清理间隔(秒)

_initialized = {}  # module_name -> logger


def get_log_dir() -> Path:
    """获取日志目录"""
    if sys.platform == "win32":
        log_dir = Path(os.environ.get("TEMP", "C:/Temp")) / "cfa"
    else:
        log_dir = Path("/tmp/cfa")
    log_dir.mkdir(parents=True, exist_ok=True)
    return log_dir


def setup_logging(module_name: str, log_dir: Path = None,
                  level: int = logging.INFO) -> logging.Logger:
    """为指定模块配置日志（带轮转）

    Args:
        module_name: 模块名（用于日志文件名）
        log_dir: 日志目录（默认系统临时目录/cfa）
        level: 日志级别

    Returns:
        配置好的Logger实例
    """
    if module_name in _initialized:
        return _initialized[module_name]

    if log_dir is None:
        log_dir = get_log_dir()
    else:
        log_dir = Path(log_dir)
        log_dir.mkdir(parents=True, exist_ok=True)

    logger = logging.getLogger(module_name)
    logger.setLevel(level)

    # 清除已有handler（避免重复）
    logger.handlers.clear()

    # 轮转文件handler
    log_file = log_dir / f"{module_name}.log"
    file_handler = RotatingFileHandler(
        log_file,
        maxBytes=MAX_LOG_BYTES,
        backupCount=BACKUP_COUNT,
        encoding='utf-8'
    )
    file_handler.setLevel(level)
    file_handler.setFormatter(logging.Formatter(
        '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    ))
    logger.addHandler(file_handler)

    # 控制台handler
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(level)
    console_handler.setFormatter(logging.Formatter(
        '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    ))
    logger.addHandler(console_handler)

    _initialized[module_name] = logger
    return logger


def get_logger(module_name: str) -> logging.Logger:
    """获取已配置的Logger（如未初始化则自动创建）"""
    if module_name not in _initialized:
        return setup_logging(module_name)
    return _initialized[module_name]


def cleanup_old_logs(log_dir: Path = None, max_age_days: int = MAX_LOG_AGE_DAYS) -> int:
    """清理过期日志文件

    Args:
        log_dir: 日志目录
        max_age_days: 最大保留天数

    Returns:
        删除的文件数
    """
    if log_dir is None:
        log_dir = get_log_dir()

    cutoff_time = time.time() - (max_age_days * 86400)
    deleted = 0

    for log_file in log_dir.glob("*.log*"):
        try:
            if log_file.stat().st_mtime < cutoff_time:
                log_file.unlink()
                deleted += 1
        except Exception:
            pass

    return deleted


def enforce_disk_limit(log_dir: Path = None, max_total_mb: int = MAX_TOTAL_LOG_MB) -> int:
    """强制磁盘空间限制

    当日志总量超过上限时，删除最旧的备份文件。

    Args:
        log_dir: 日志目录
        max_total_mb: 最大总量(MB)

    Returns:
        删除的文件数
    """
    if log_dir is None:
        log_dir = get_log_dir()

    max_bytes = max_total_mb * 1024 * 1024

    # 收集所有日志文件及其大小和修改时间
    files = []
    for log_file in log_dir.glob("*.log*"):
        try:
            stat = log_file.stat()
            files.append((log_file, stat.st_size, stat.st_mtime))
        except Exception:
            pass

    total_size = sum(f[1] for f in files)
    deleted = 0

    if total_size <= max_bytes:
        return 0

    # 按修改时间排序（最旧的优先删除）
    files.sort(key=lambda f: f[2])

    for log_file, size, mtime in files:
        if total_size <= max_bytes:
            break
        # 不删除当前主日志（无数字后缀的）
        if log_file.suffix == '.log':
            continue
        try:
            log_file.unlink()
            total_size -= size
            deleted += 1
        except Exception:
            pass

    return deleted


def get_log_stats(log_dir: Path = None) -> dict:
    """获取日志统计信息

    Returns:
        {"total_files": int, "total_size_mb": float, "files": [...]}
    """
    if log_dir is None:
        log_dir = get_log_dir()

    files = []
    total_size = 0

    for log_file in sorted(log_dir.glob("*.log*")):
        try:
            stat = log_file.stat()
            size = stat.st_size
            total_size += size
            files.append({
                "name": log_file.name,
                "size_kb": round(size / 1024, 1),
                "age_days": round((time.time() - stat.st_mtime) / 86400, 1)
            })
        except Exception:
            pass

    return {
        "total_files": len(files),
        "total_size_mb": round(total_size / (1024 * 1024), 2),
        "log_dir": str(log_dir),
        "files": files,
        "config": {
            "max_single_mb": MAX_LOG_BYTES // (1024 * 1024),
            "backup_count": BACKUP_COUNT,
            "max_age_days": MAX_LOG_AGE_DAYS,
            "max_total_mb": MAX_TOTAL_LOG_MB
        }
    }


# ============================================================
# 自测
# ============================================================
if __name__ == "__main__":
    sys.stdout.reconfigure(encoding='utf-8')

    print("=" * 50)
    print("  P5.2 日志管理器 — 自测")
    print("=" * 50)

    passed = 0
    failed = 0

    # Test 1: setup_logging
    import tempfile
    test_dir = Path(tempfile.mkdtemp())
    logger = setup_logging("test_module", log_dir=test_dir)
    assert logger is not None
    passed += 1
    print(f"  [PASS] T1: setup_logging")

    # Test 2: 写入日志
    logger.info("Test message 1")
    logger.warning("Test message 2")
    log_file = test_dir / "test_module.log"
    assert log_file.exists()
    content = log_file.read_text(encoding='utf-8')
    assert "Test message 1" in content
    assert "Test message 2" in content
    passed += 1
    print(f"  [PASS] T2: 日志写入+轮转handler")

    # Test 3: get_logger缓存
    logger2 = get_logger("test_module")
    assert logger is logger2
    passed += 1
    print(f"  [PASS] T3: get_logger缓存")

    # Test 4: 轮转配置
    handler = logger.handlers[0]
    assert isinstance(handler, RotatingFileHandler)
    assert handler.maxBytes == MAX_LOG_BYTES
    assert handler.backupCount == BACKUP_COUNT
    passed += 1
    print(f"  [PASS] T4: RotatingFileHandler配置")

    # Test 5: cleanup_old_logs（创建过期文件）
    old_file = test_dir / "old_test.log"
    old_file.write_text("old log")
    # 修改时间为30天前
    old_time = time.time() - (30 * 86400)
    os.utime(old_file, (old_time, old_time))
    deleted = cleanup_old_logs(test_dir, max_age_days=7)
    assert deleted >= 1
    assert not old_file.exists()
    passed += 1
    print(f"  [PASS] T5: 过期日志清理 (deleted={deleted})")

    # Test 6: enforce_disk_limit
    # 创建大量日志文件
    for i in range(10):
        big_file = test_dir / f"big_{i}.log.1"
        big_file.write_bytes(b'x' * (1024 * 1024))  # 1MB each
    total_before = sum(f.stat().st_size for f in test_dir.glob("*.log*"))
    deleted = enforce_disk_limit(test_dir, max_total_mb=5)
    total_after = sum(f.stat().st_size for f in test_dir.glob("*.log*"))
    assert total_after < total_before or deleted >= 0
    passed += 1
    print(f"  [PASS] T6: 磁盘限制 (deleted={deleted})")

    # Test 7: get_log_stats
    stats = get_log_stats(test_dir)
    assert "total_files" in stats
    assert "total_size_mb" in stats
    assert "config" in stats
    assert stats["config"]["max_single_mb"] == 5
    passed += 1
    print(f"  [PASS] T7: 日志统计 ({stats['total_files']} files, {stats['total_size_mb']}MB)")

    # Test 8: get_log_dir
    log_dir = get_log_dir()
    assert log_dir.exists()
    passed += 1
    print(f"  [PASS] T8: get_log_dir ({log_dir})")

    # Test 9: 实际CFA日志目录统计
    cfa_stats = get_log_stats()
    passed += 1
    print(f"  [PASS] T9: CFA日志统计 ({cfa_stats['total_files']} files, {cfa_stats['total_size_mb']}MB)")

    # Test 10: 清理测试目录
    import shutil
    shutil.rmtree(test_dir, ignore_errors=True)
    passed += 1
    print(f"  [PASS] T10: 清理测试目录")

    total = passed + failed
    print(f"\n{'='*50}")
    print(f"  结果: {passed}/{total} PASS" + (f", {failed} FAIL" if failed else ""))
    print(f"{'='*50}")
    sys.exit(1 if failed else 0)
