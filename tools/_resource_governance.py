#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
_resource_governance.py — CFA 全域资源治理层
===========================================
系统性解决向量库无限膨胀、备份过度堆积、源数据不回收的问题。

核心原则：
  1. 硬配额：每类资源设硬上限，超过即强制清理
  2. 级联清理：清向量库必须联动清源数据，防懒同步死循环
  3. 备份治理：按资源可重建性分级，不可重建的保、可重建的不备
"""
import json, time, logging, shutil, os, sys, stat, threading
from pathlib import Path
from typing import Dict, List, Optional

logger = logging.getLogger("cfa.governance")

BASE = Path(__file__).resolve().parent.parent
CACHE = BASE / "_cache"
BACKUP_DIR = BASE / "backups"
VECTOR_DB = BASE / "vector_db"
RTS_CORE = BASE / "rts_core"
FROZEN_SIGNALS = RTS_CORE / "_frozen_signants"
FUQUAN_PIT = RTS_CORE / "_fuquan_pit"

# ── 资源配额 ───────────────────────────────────────────
QUOTAS = {
    "vector_db_max_records": 100_000,      # 向量库硬上限10万条
    "vector_db_clean_trigger": 80_000,     # 达到8万就开始主动清理
    "backup_max_age_days": 14,             # 备份保留14天
    "backup_min_interval_hours": 168,      # 向量库备份最小间隔7天
    "signal_history_max_age_days": 30,     # 量化源数据保留30天
    "frozen_signals_max_age_days": 90,     # 固化信号保留90天
    # ── 日志维护配额（遗忘机制） ──
    "log_max_size_mb": 5,                # 单日志文件超 5MB 轮转
    "log_archive_max_files": 14,         # 保留最近 14 个归档
    "log_archive_max_days": 30,          # 归档保留 30 天
    "log_chain_hash": True,              # WriteIntent 链式哈希日志写 anchor
}

_cleanup_lock = threading.Lock()


def check_vector_db_quota() -> dict:
    """检查向量库是否超配额，超限则触发强制清理"""
    with _cleanup_lock:
        try:
            total = _count_vector_db()
            result = {
                "total": total,
                "quota": QUOTAS["vector_db_max_records"],
                "trigger": QUOTAS["vector_db_clean_trigger"],
                "over_quota": total > QUOTAS["vector_db_max_records"],
                "needs_cleanup": total > QUOTAS["vector_db_clean_trigger"],
            }
            
            if result["over_quota"] or result["needs_cleanup"]:
                logger.warning(f"向量库 {total} 条, 触发线 {QUOTAS['vector_db_clean_trigger']}, 执行级联清理")
                _cascade_cleanup()
                result["cleaned"] = True
                result["total_after"] = _count_vector_db()
            
            return result
        except Exception as e:
            logger.error(f"配额检查失败: {e}")
            return {"error": str(e)}


def _count_vector_db() -> int:
    """统计向量库总记录数"""
    try:
        from _chroma_concurrent import get_chroma_client
        client = get_chroma_client()
        with client.read_lock():
            collections = client.get_client().list_collections()
            total = 0
            for col in collections:
                try:
                    total += col.count()
                except Exception:
                    continue
            return total
    except Exception:
        return 0


def _cascade_cleanup():
    """级联清理三部曲"""
    logger.info("[治理] 开始级联清理")
    
    # 第一部：清向量库（最旧的非核心数据）
    _clean_vector_db()
    
    # 第二部：清量化源数据（防懒同步循环）
    _clean_quant_source_data()
    
    # 第三部：更新清理标记（让懒同步跳过已清数据）
    _mark_cleanup_timestamp()
    
    logger.info("[治理] 级联清理完成")


def _clean_vector_db():
    """清理向量库中最旧的量化信号和非重要数据"""
    try:
        from _chroma_concurrent import get_chroma_client
        client = get_chroma_client()
        
        # 只清理 cfa_signals 和 rts_recycle_bin 集合
        # documents 和 knowledge_base 保留
        with client.write_lock():
            for name in ["cfa_signals", "rts_recycle_bin"]:
                try:
                    col = client.get_or_create_collection(name)
                    count_before = col.count()
                    if count_before > 0:
                        # 获取所有记录ID，删除最旧的一半
                        all_data = col.get(limit=count_before)
                        ids = all_data.get("ids", [])
                        if ids:
                            # 按ID排序，删除前一半（最旧的）
                            ids.sort()
                            delete_ids = ids[:len(ids)//2]
                            if delete_ids:
                                col.delete(ids=delete_ids)
                                logger.info(f"[治理] {name}: {count_before}→{col.count()} 条")
                except Exception as e:
                    logger.warning(f"[治理] 清理 {name} 失败: {e}")
    except Exception as e:
        logger.warning(f"[治理] 向量库清理失败: {e}")


def _clean_quant_source_data():
    """清理量化源数据（防懒同步重新索引已清理的数据）"""
    try:
        # 清理固化信号存储（只保留近期的）
        if FROZEN_SIGNALS.exists():
            cutoff = time.time() - QUOTAS["frozen_signals_max_age_days"] * 86400
            for fp in FROZEN_SIGNALS.glob("*.json"):
                try:
                    if fp.stat().st_mtime < cutoff:
                        fp.unlink()
                        logger.info(f"[治理] 清理过期固化信号: {fp.name}")
                except Exception:
                    pass
        
        # 清理复权因子PIT快照（只保留近期的）
        if FUQUAN_PIT.exists():
            for fp in FUQUAN_PIT.glob("*.json"):
                try:
                    if fp.stat().st_mtime < cutoff:
                        fp.unlink()
                        logger.info(f"[治理] 清理过期复权PIT: {fp.name}")
                except Exception:
                    pass
        
        # 清理 data_server 的信号历史文件和缓存
        for cache_file in CACHE.glob("rts_*"):
            try:
                if cache_file.stat().st_mtime < cutoff:
                    cache_file.unlink()
            except Exception:
                pass
                
    except Exception as e:
        logger.warning(f"[治理] 源数据清理失败: {e}")


def _mark_cleanup_timestamp():
    """记录清理时间戳，懒同步据此跳过已清数据的重新索引"""
    try:
        ts_file = CACHE / "governance_last_cleanup.json"
        ts_file.write_text(json.dumps({
            "last_cleanup": time.time(),
            "collections_cleaned": ["cfa_signals", "rts_recycle_bin"],
        }), encoding="utf-8")
        logger.info(f"[治理] 清理时间戳已记录")
    except Exception as e:
        logger.warning(f"[治理] 时间戳记录失败: {e}")


# ── 备份治理 ───────────────────────────────────────────

def governance_backup_vector_db() -> bool:
    """向量库备份已禁用（可重建，无需备份）"""
    logger.info("[备份] 向量库备份已禁用（可重建，无需备份）")
    return True


def _clean_old_backups():
    """清理超过保留期的备份目录"""
    try:
        cutoff = time.time() - QUOTAS["backup_max_age_days"] * 86400
        if not BACKUP_DIR.exists():
            return
        count = 0
        for d in BACKUP_DIR.iterdir():
            if d.is_dir() and d.name.startswith("backup_"):
                try:
                    mtime = d.stat().st_mtime
                    if mtime < cutoff:
                        shutil.rmtree(str(d))
                        count += 1
                except Exception:
                    pass
        if count > 0:
            logger.info(f"[备份] 已清理 {count} 个过期备份目录")
    except Exception as e:
        logger.warning(f"[备份] 清理旧备份失败: {e}")


# ══════════════════════════════════════════════════════════════════════
# 日志维护（遗忘机制）—— 复用资源治理的配额+清理模式
# 所有 CFA 日志文件统一在此维护，确保无单文件无限增长
# ══════════════════════════════════════════════════════════════════════

_LOG_REGISTRY = [
    # (path_glob, description, chain_hash)
    ("_cache/write_intent_audit.log",              "WriteIntent审计日志", True),
    ("tools/logs/gui_server.log",                  "GUI服务器日志",      False),
    ("rts_core/debug.log",                         "RTS调试日志",        False),
    ("rts_core/signals.log",                       "RTS信号日志",        False),
    ("signals.log",                                "Agent信号日志",      False),
    ("tools/cnx_chroma.log",                       "ChromaDB日志",       False),
    ("tools/qwenpaw.log",                          "QwenPaw日志",        False),
    ("logs/self_observation.log",                  "自我观察日志",       False),
    ("logs/rts_parse_errors.log",                  "RTS解析错误日志",    False),
    ("logs/knowledge_archive.log",                 "知识归档日志",       False),
    ("_cache/gui_err.log",                         "GUI stderr缓存",     False),
    ("_cache/gui_out.log",                         "GUI stdout缓存",     False),
    ("buffer/_gui_err.log",                        "Buffer GUI stderr",  False),
    ("buffer/_gui_err2.log",                       "Buffer GUI stderr2", False),
    ("buffer/_gui_out.log",                        "Buffer GUI stdout",  False),
    ("buffer/_gui_out2.log",                       "Buffer GUI stdout2", False),
]


def _log_chain_anchor(archive_name: str, file_path: Path) -> bool:
    """WriteIntent 链式哈希日志的 chain anchor 写入

    从原文件末尾取最后一条的 seq 和 record_hash，
    在新文件中写入 __chain_anchor__ 记录维护链连续性。
    """
    import hashlib as _hl
    from _write_intent import GENESIS_HASH

    last_seq = 0
    last_hash = GENESIS_HASH
    try:
        file_size = file_path.stat().st_size
        chunk = min(8192, file_size)
        with open(file_path, 'rb') as f:
            f.seek(file_size - chunk)
            tail = f.read(chunk)
            if chunk < file_size:
                first_nl = tail.find(b'\n')
                if first_nl >= 0:
                    tail = tail[first_nl + 1:]
            for line in reversed(tail.decode('utf-8', errors='replace').splitlines()):
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                    last_seq = rec.get('seq', 0)
                    last_hash = rec.get('record_hash', GENESIS_HASH)
                    break
                except json.JSONDecodeError:
                    continue
    except Exception:
        return False

    if last_hash == GENESIS_HASH and last_seq == 0:
        return False

    anchor_data = {"archive": archive_name}
    anchor_ts = time.time()
    anchor_dt = time.strftime("%Y-%m-%d %H:%M:%S.") + f"{int((anchor_ts % 1) * 1000000):06d}"
    data_hash = _hl.sha256(json.dumps(anchor_data, sort_keys=True, ensure_ascii=False).encode('utf-8')).hexdigest()
    anchor_seq = last_seq + 1
    payload = f"{anchor_seq}|{anchor_ts}|__chain_anchor__|system|{data_hash}|{last_hash}"
    record_hash = _hl.sha256(payload.encode('utf-8')).hexdigest()

    record = {
        "seq": anchor_seq, "ts": anchor_ts, "datetime": anchor_dt,
        "operation": "__chain_anchor__", "actor": "system",
        "data_hash": data_hash, "prev_hash": last_hash,
        "record_hash": record_hash, "data": anchor_data,
    }
    try:
        with open(file_path, 'a', encoding='utf-8') as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
        return True
    except Exception:
        return False


def rotate_cfa_logs():
    """扫描并轮转所有 CFA 日志文件

    对 _LOG_REGISTRY 中的每个文件：
      1. 检查是否超过 log_max_size_mb
      2. 超限则重命名当前文件为归档，创建新空文件
      3. 链式哈希日志写入 chain anchor
      4. 清理过期归档
    """
    max_bytes = QUOTAS["log_max_size_mb"] * 1024 * 1024
    rotated = 0
    cleaned = 0

    for path_glob, desc, chain_hash in _LOG_REGISTRY:
        try:
            file_path = BASE / path_glob
            if '*' in path_glob:
                matched = sorted(BASE.glob(path_glob), key=lambda p: p.stat().st_mtime if p.exists() else 0)
                if not matched:
                    continue
                file_path = matched[-1]  # 最新的那个

            if not file_path.exists():
                continue

            fsize = file_path.stat().st_size
            if fsize < max_bytes:
                # 不轮转，但清理该文件的归档
                _clean_log_archives(file_path)
                cleaned += 1
                continue

            # ── 执行轮转 ──
            ts_str = time.strftime("%Y%m%d_%H%M%S")
            archive_name = f"{file_path.stem}_{ts_str}{file_path.suffix}"
            archive_path = file_path.with_name(archive_name)

            # Windows 只读保护
            if sys.platform == 'win32':
                try:
                    os.chmod(str(file_path), stat.S_IREAD | stat.S_IWRITE)
                except Exception:
                    pass

            # 尝试 rename，若文件被锁定则改用 copy+truncate
            try:
                os.rename(str(file_path), str(archive_path))
            except OSError as _re:
                if sys.platform == 'win32' and getattr(_re, 'winerror', 0) == 32:
                    import shutil
                    shutil.copy2(str(file_path), str(archive_path))
                    with open(file_path, 'w') as _f:
                        _f.truncate(0)
                else:
                    raise
            file_path.touch()

            if chain_hash:
                _log_chain_anchor(archive_name, file_path)

            rotated += 1
            logger.info(f"[日志维护] 已轮转: {desc} ({fsize / max_bytes * 100:.0f}% → {archive_name})")

            # 归档清理
            _clean_log_archives(file_path)
            cleaned += 1

        except Exception as e:
            logger.warning(f"[日志维护] {desc} 处理失败: {e}")

    if rotated:
        logger.info(f"[日志维护] 完成: {rotated} 个文件轮转, {cleaned} 个归档清理")


def _clean_log_archives(file_path: Path):
    """清理单个日志文件的过期归档

    策略（双保险）：
      1. 超 log_archive_max_days 天 → 删除
      2. 超 log_archive_max_files 个 → 删除旧的
    """
    max_days = QUOTAS["log_archive_max_days"]
    max_files = QUOTAS["log_archive_max_files"]
    pattern = f"{file_path.stem}_2*{file_path.suffix}"
    now = time.time()

    archives = sorted(
        file_path.parent.glob(pattern),
        key=lambda p: p.stat().st_mtime if p.exists() else 0
    )
    deleted = 0

    # 策略 1：天数过期
    for f in archives:
        try:
            age_days = (now - f.stat().st_mtime) / 86400
            if age_days > max_days:
                f.unlink()
                deleted += 1
                logger.info(f"[日志维护] 删除过期归档: {f.name} ({age_days:.1f}d)")
        except Exception:
            pass

    # 策略 2：保留最近 max_files 个
    remaining = sorted(
        file_path.parent.glob(pattern),
        key=lambda p: p.stat().st_mtime if p.exists() else 0
    )
    if len(remaining) > max_files:
        for f in remaining[:-max_files]:
            try:
                f.unlink()
                deleted += 1
                logger.info(f"[日志维护] 删除超额归档: {f.name}")
            except Exception:
                pass

    if deleted:
        logger.info(f"[日志维护] {file_path.name}: 清理 {deleted} 个归档")


def get_governance_status() -> dict:
    """资源治理状态总览"""
    try:
        total = _count_vector_db()
        backup_last = None
        last_file = CACHE / "last_vector_backup.json"
        if last_file.exists():
            backup_last = json.loads(last_file.read_text(encoding="utf-8"))
        
        # 磁盘空间
        disk = {}
        try:
            usage = shutil.disk_usage(str(BASE))
            disk = {
                "total_gb": round(usage.total / (1024**3), 1),
                "used_gb": round(usage.used / (1024**3), 1),
                "free_gb": round(usage.free / (1024**3), 1),
                "free_pct": round(usage.free / usage.total * 100, 1),
            }
        except Exception:
            pass
        
        # 备份目录大小
        backup_size_mb = 0
        if BACKUP_DIR.exists():
            backup_size_mb = round(sum(f.stat().st_size for f in BACKUP_DIR.rglob("*") if f.is_file()) / (1024**2), 1)
        
        return {
            "vector_db": {
                "records": total,
                "quota": QUOTAS["vector_db_max_records"],
                "trigger": QUOTAS["vector_db_clean_trigger"],
                "usage_pct": round(total / QUOTAS["vector_db_max_records"] * 100, 1) if QUOTAS["vector_db_max_records"] > 0 else 0,
            },
            "disk": disk,
            "backup": {
                "last_backup": backup_last,
                "max_age_days": QUOTAS["backup_max_age_days"],
                "min_interval_hours": QUOTAS["backup_min_interval_hours"],
                "backup_dir_size_mb": backup_size_mb,
            },
        }
    except Exception as e:
        return {"error": str(e)}
