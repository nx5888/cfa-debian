#!/usr/bin/env python3
# encoding: utf-8
"""
_log_standard.py — CFA 统一日志标准化层
========================================
在 _log_manager.py 之上提供结构化日志、标准化级别和一致接口。

设计原则:
  - 不替代 _log_manager.py，而是在其之上封装
  - 完全向后兼容：原有 logging.getLogger(x) 调用不受影响
  - 结构化日志：每个日志条目可携带额外 context 字典
  - 标准化级别：统一使用 CFA_LOG_LEVELS 定义的级别
  - 零开销：未使用的功能不产生任何性能成本

用法:
  from _log_standard import get_logger, CFA_LOG_LEVELS
  log = get_logger("my_module")
  log.info("操作完成", extra={"elapsed_ms": 42, "items": 100})
  log.warning("配置异常", extra={"key": "timeout", "value": 0})
  log.error("操作失败", exc_info=True)

标准化级别:
  CFA_LOG_LEVELS.TRACE = 5    (极详细调试)
  CFA_LOG_LEVELS.DEBUG = 10   (常规调试)
  CFA_LOG_LEVELS.INFO = 20    (信息)
  CFA_LOG_LEVELS.WARN = 30    (警告)
  CFA_LOG_LEVELS.ERROR = 40   (错误)
  CFA_LOG_LEVELS.FATAL = 50   (致命错误)

作者: 思雅
创建: 2026-06-08
"""
from __future__ import annotations

import logging
import sys
import threading
import json
import time
from pathlib import Path
from typing import Any, Dict, Optional, Union
from datetime import datetime

# ============================================================
# 标准化日志级别
# ============================================================

class _CFALevels:
    """CFA 标准化日志级别"""
    TRACE = 5
    DEBUG = 10
    INFO = 20
    WARN = 30
    ERROR = 40
    FATAL = 50

CFA_LOG_LEVELS = _CFALevels()

# 注册 TRACE 级别（Python 标准 logging 没有）
logging.addLevelName(CFA_LOG_LEVELS.TRACE, "TRACE")

# ============================================================
# 结构化日志 Formatter
# ============================================================

class StructuredFormatter(logging.Formatter):
    """结构化日志格式化器

    格式: [时间] [级别] [模块] [会话] 消息 {额外字段}
    时间: ISO 8601 格式
    级别: 5 字符定宽 (TRACE/DEBUG/INFO /WARN /ERROR/FATAL)
    模块: 20 字符定宽
    会话: 会话标识（如存在）
    额外字段: JSON 格式的结构化数据
    """

    def __init__(self, fmt: Optional[str] = None, session_id: str = ""):
        if fmt is None:
            fmt = "[%(asctime)s] [%(levelname)-5s] [%(name)-20s] %(message)s"
        super().__init__(fmt, datefmt="%Y-%m-%d %H:%M:%S")
        self._session_id = session_id

    def format(self, record: logging.LogRecord) -> str:
        # 添加标准化字段
        if self._session_id:
            record.__dict__.setdefault("session_id", self._session_id)

        # 格式化消息（包含额外结构数据）
        msg = super().format(record)

        # 如果 record 有 extra_data，追加 JSON 到行尾
        extra = getattr(record, "extra_data", None)
        if extra and isinstance(extra, dict):
            try:
                # 过滤掉 None 值
                clean = {k: v for k, v in extra.items() if v is not None}
                if clean:
                    msg += f" {json.dumps(clean, ensure_ascii=False)}"
            except (TypeError, ValueError):
                pass

        return msg


# ============================================================
# CFA Logger 包装器
# ============================================================

_loggers: Dict[str, logging.Logger] = {}
_lock = threading.Lock()
_global_session_id: str = ""
_global_app_name: str = "cfa"


def configure(app_name: str = "cfa", session_id: str = "",
              log_dir: Optional[Union[str, Path]] = None,
              level: int = CFA_LOG_LEVELS.INFO) -> None:
    """全局配置CFA日志系统

    Args:
        app_name: 应用名称，用于日志文件名
        session_id: 会话标识（跨模块追踪）
        log_dir: 日志目录（默认使用 _log_manager 的 get_log_dir）
        level: 全局日志级别
    """
    global _global_app_name, _global_session_id
    _global_app_name = app_name
    _global_session_id = session_id

    # 异步导入 _log_manager 以避免循环依赖
    if log_dir:
        _setup_logging(app_name, log_dir, level)


def _setup_logging(app_name: str, log_dir: Union[str, Path], level: int) -> None:
    """使用 _log_manager 设置文件日志"""
    try:
        from _log_manager import setup_logging
        log_dir = Path(log_dir) if isinstance(log_dir, str) else log_dir
        root_logger = setup_logging(app_name, log_dir=log_dir, level=level)
        # 替换已有 handler 的 formatter 为结构化格式
        for h in root_logger.handlers:
            h.setFormatter(StructuredFormatter(session_id=_global_session_id))
    except ImportError:
        # _log_manager 不可用时回退到 basicConfig
        logging.basicConfig(
            level=level,
            format="[%(asctime)s] [%(levelname)-5s] [%(name)-20s] %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S"
        )


def get_logger(name: str) -> logging.Logger:
    """获取标准化 CFA 日志器

    与 logging.getLogger(name) 接口兼容，但确保：
      1. 使用结构化 Formatter
      2. 一致的消息格式
      3. 支持 extra_data 结构化日志

    Args:
        name: 模块名称（通常用 __name__ 或模块文件名）

    Returns:
        配置好的 Logger 实例
    """
    global _loggers

    with _lock:
        if name in _loggers:
            return _loggers[name]

        logger = logging.getLogger(name)

        # 仅当 logger 没有 handler 时配置默认 handler
        if not logger.handlers:
            logger.setLevel(logging.DEBUG)

            # 控制台 handler（结构化格式）
            console = logging.StreamHandler(sys.stdout)
            console.setLevel(logging.DEBUG)
            console.setFormatter(StructuredFormatter(session_id=_global_session_id))
            logger.addHandler(console)

        # 启用 TRACE 级别的支持
        logger.trace = lambda msg, *args, **kwargs: logger.log(CFA_LOG_LEVELS.TRACE, msg, *args, **kwargs)

        _loggers[name] = logger
        return logger


# ============================================================
# 结构化日志辅助函数
# ============================================================

def _log_extra(logger: logging.Logger, level: int, msg: str,
               extra: Optional[Dict[str, Any]] = None,
               exc_info: bool = False) -> None:
    """结构化日志写入

    Args:
        logger: Logger 实例
        level: 日志级别
        msg: 日志消息
        extra: 结构化额外数据（字典）
        exc_info: 是否包含异常堆栈
    """
    if extra:
        # 将 extra 数据注入到 LogRecord
        old_factory = logging.getLogRecordFactory()

        def make_record(*args, **kwargs):
            record = old_factory(*args, **kwargs)
            record.extra_data = extra
            return record

        logging.setLogRecordFactory(make_record)
        try:
            logger.log(level, msg, exc_info=exc_info)
        finally:
            logging.setLogRecordFactory(old_factory)
    else:
        logger.log(level, msg, exc_info=exc_info)


# ============================================================
# 便捷函数（与现有代码兼容）
# ============================================================

def info(logger: logging.Logger, msg: str,
         extra: Optional[Dict[str, Any]] = None) -> None:
    """结构化 INFO 日志"""
    _log_extra(logger, CFA_LOG_LEVELS.INFO, msg, extra)


def debug(logger: logging.Logger, msg: str,
          extra: Optional[Dict[str, Any]] = None) -> None:
    """结构化 DEBUG 日志"""
    _log_extra(logger, CFA_LOG_LEVELS.DEBUG, msg, extra)


def warn(logger: logging.Logger, msg: str,
         extra: Optional[Dict[str, Any]] = None) -> None:
    """结构化 WARN 日志"""
    _log_extra(logger, CFA_LOG_LEVELS.WARN, msg, extra)


def error(logger: logging.Logger, msg: str,
          extra: Optional[Dict[str, Any]] = None,
          exc_info: bool = False) -> None:
    """结构化 ERROR 日志"""
    _log_extra(logger, CFA_LOG_LEVELS.ERROR, msg, extra, exc_info)


def fatal(logger: logging.Logger, msg: str,
          extra: Optional[Dict[str, Any]] = None) -> None:
    """结构化 FATAL 日志"""
    _log_extra(logger, CFA_LOG_LEVELS.FATAL, msg, extra)


# ============================================================
# 性能追踪装饰器
# ============================================================

def log_duration(logger: Optional[logging.Logger] = None,
                 level: int = CFA_LOG_LEVELS.DEBUG):
    """函数执行时长日志装饰器

    用法:
        @log_duration()
        def my_function():
            ...

        @log_duration(level=CFA_LOG_LEVELS.INFO)
        def important_function():
            ...

    每次调用自动记录函数名和执行耗时。
    """
    import functools

    def decorator(func):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            nonlocal logger
            if logger is None:
                logger = get_logger(func.__module__ or func.__name__)
            start = time.perf_counter()
            try:
                result = func(*args, **kwargs)
                elapsed = (time.perf_counter() - start) * 1000
                logger.log(level, f"{func.__name__} 完成 ({elapsed:.1f}ms)",
                          extra={"function": func.__name__, "duration_ms": round(elapsed, 1)})
                return result
            except Exception as e:
                elapsed = (time.perf_counter() - start) * 1000
                logger.error(f"{func.__name__} 异常 ({elapsed:.1f}ms): {e}",
                            extra={"function": func.__name__, "duration_ms": round(elapsed, 1)})
                raise
        return wrapper
    return decorator


# ============================================================
# 自测
# ============================================================

if __name__ == "__main__":
    print("=" * 60)
    print("  _log_standard.py — 自测")
    print("=" * 60)

    passed = 0
    failed = 0

    # T1: get_logger
    log1 = get_logger("test_module")
    assert log1 is not None
    passed += 1
    print(f"  [PASS] T1: get_logger")

    # T2: get_logger 缓存
    log2 = get_logger("test_module")
    assert log1 is log2
    passed += 1
    print(f"  [PASS] T2: logger 缓存")

    # T3: TRACE 级别可用
    log1.trace("This is a trace message")
    passed += 1
    print(f"  [PASS] T3: TRACE 级别")

    # T4: 结构化日志（使用 info 便捷函数）
    try:
        info(log1, "test structured log", extra={"key": "value", "count": 42})
        passed += 1
        print(f"  [PASS] T4: 结构化日志 (see line above for JSON extra)")
    except Exception as e:
        failed += 1
        print(f"  [FAIL] T4: 结构化日志 — {e}")

    # T5: CFA_LOG_LEVELS
    assert CFA_LOG_LEVELS.TRACE == 5
    assert CFA_LOG_LEVELS.INFO == 20
    assert CFA_LOG_LEVELS.FATAL == 50
    passed += 1
    print(f"  [PASS] T5: 日志级别常量")

    # T6: 两个不同模块名
    log_a = get_logger("module_a")
    log_b = get_logger("module_b")
    assert log_a is not log_b
    passed += 1
    print(f"  [PASS] T6: 多模块隔离")

    # T7: configure 不崩溃
    configure("test_cfa", "session_1")
    passed += 1
    print(f"  [PASS] T7: configure")

    # T8: log_duration 装饰器
    @log_duration()
    def test_func():
        return 42
    result = test_func()
    assert result == 42
    passed += 1
    print(f"  [PASS] T8: log_duration 装饰器")

    total = passed + failed
    print(f"\n{'='*60}")
    print(f"  结果: {passed}/{total} PASS" + (f", {failed} FAIL" if failed else ""))
    print(f"{'='*60}")
    sys.exit(1 if failed else 0)
