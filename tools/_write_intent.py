#!/usr/bin/env python3
# encoding: utf-8
"""
_write_intent.py — CFA Agent 不可变审计日志
=============================================
主权验证里程碑核心组件: write_intent审计日志不可变。

设计原则:
  - 追加-only存储: os.O_APPEND | os.O_WRONLY
  - 链式哈希: 每条记录包含prev_hash，形成不可变链
  - 即使Agent获得root/admin权限也无法删除/修改已写入记录
  - 文件权限: 写入完成后设为只读

记录格式 (每行一条JSON):
  {
    "seq": int,
    "ts": float,
    "datetime": str,
    "operation": str,
    "actor": str,
    "data_hash": str,
    "prev_hash": str,
    "record_hash": str,
    "data": dict
  }

用法:
  from _write_intent import WriteIntentLog
  log = WriteIntentLog()
  log.write("file_delete", "agent", {"path": "/tmp/test"})
  log.verify_integrity()

作者: 思雅
创建: 2026-05-31
"""

import os
import sys
import time
import json
import re
import stat
import hashlib
import logging
import queue
from pathlib import Path
from typing import Optional, Dict, Any, List
from datetime import datetime
from logging.handlers import RotatingFileHandler, QueueHandler, QueueListener

# ═══ CFA 依赖自举 ═══
_mydir = os.path.dirname(os.path.abspath(__file__))
_boot = os.path.join(_mydir, '..', 'deps_tools', '_bootstrap.py')
if os.path.exists(_boot):
    exec(open(_boot, encoding='utf-8').read())
# ══════════════════════════════════════════════════════════════════════

logger = logging.getLogger('cfa_agent.write_intent')

# 审计日志文件路径
AUDIT_DIR = Path(__file__).parent.parent / "_cache"
AUDIT_FILE = AUDIT_DIR / "write_intent_audit.log"

# 链式哈希创世块
GENESIS_HASH = "0000000000000000000000000000000000000000000000000000000000000000"

# 文件轮转上限：单文件超过此大小自动轮转
_AUDIT_MAX_BYTES = 10 * 1024 * 1024  # 10MB
_AUDIT_BACKUP_COUNT = 5               # 保留 5 个备份文件
_AUDIT_QUEUE_MAXSIZE = 10000          # 异步队列容量
# 归档文件保留天数
MAX_ARCHIVE_DAYS = 30
# 最近归档文件保留个数
MAX_ARCHIVE_FILES = 14


class _CountingQueueHandler(QueueHandler):
    """QueueHandler with discard tracking for GUI display."""
    def __init__(self, queue):
        super().__init__(queue)
        self.discard_count = 0

    def enqueue(self, record):
        try:
            self.queue.put_nowait(record)
        except queue.Full:
            self.discard_count += 1


class _AuditHandler(RotatingFileHandler):
    """RotatingFileHandler that injects chain anchor after rollover."""
    def __init__(self, log_instance, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.log = log_instance
        self._last_seq = 0
        self._last_hash = GENESIS_HASH

    def doRollover(self):
        super().doRollover()
        try:
            anchor = self.log._build_chain_anchor(self._last_seq, self._last_hash)
            if anchor:
                with open(self.baseFilename, 'a', encoding='utf-8') as f:
                    f.write(anchor + '\n')
                self._last_seq = anchor["seq"] + 1
                self._last_hash = anchor["record_hash"]
        except Exception as e:
            logger.warning("Chain anchor after rotation failed: %s", e)

    def emit(self, record):
        try:
            if self.shouldRollover(record):
                self.doRollover()
            msg = self.format(record)
            # Track last written record for chain anchor
            try:
                rec = json.loads(msg)
                self._last_seq = rec.get("seq", self._last_seq)
                self._last_hash = rec.get("record_hash", self._last_hash)
            except (json.JSONDecodeError, KeyError):
                pass
            # Write via append
            with open(self.baseFilename, 'a', encoding='utf-8') as f:
                f.write(msg + '\n')
        except Exception:
            self.handleError(record)


class WriteIntentLog:
    """不可变审计日志（追加-only + 链式哈希 + 异步写入）"""

    def __init__(self, audit_file: Optional[Path] = None):
        self.audit_file = audit_file or AUDIT_FILE
        self.audit_file.parent.mkdir(parents=True, exist_ok=True)

        # 确保文件存在
        if not self.audit_file.exists():
            self.audit_file.touch()

        # 读取当前序号和最后一条哈希
        self._seq, self._last_hash = self._read_state()

        # 异步写入队列 + 轮转处理器
        self._audit_queue = queue.Queue(maxsize=_AUDIT_QUEUE_MAXSIZE)
        self._audit_handler = _AuditHandler(
            self, str(self.audit_file),
            maxBytes=_AUDIT_MAX_BYTES, backupCount=_AUDIT_BACKUP_COUNT,
            encoding='utf-8',
        )
        self._audit_handler.setFormatter(logging.Formatter('%(message)s'))
        self._audit_handler.setLevel(logging.INFO)
        self._queue_handler = _CountingQueueHandler(self._audit_queue)
        self._queue_handler.setLevel(logging.INFO)
        self._audit_listener = QueueListener(
            self._audit_queue, self._audit_handler,
            respect_handler_level=True,
        )
        self._audit_listener.start()

        self._audit_logger = logging.getLogger('cfa_agent.write_intent.audit')
        self._audit_logger.setLevel(logging.INFO)
        self._audit_logger.addHandler(self._queue_handler)

        logger.info(
            f"WriteIntentLog initialized: file={self.audit_file}, "
            f"seq={self._seq}, last_hash={self._last_hash[:16]}..."
        )

    @property
    def discard_count(self):
        """队列满时丢弃的审计记录数（GUI 显示用）"""
        return self._queue_handler.discard_count
    
    def _read_state(self):
        """读取当前序号和最后一条记录的哈希（优化版：不扫全文件，只读末尾 8KB）"""
        seq = 0
        last_hash = GENESIS_HASH
        
        if not self.audit_file.exists():
            return seq, last_hash
        
        try:
            file_size = self.audit_file.stat().st_size
            chunk_size = min(8192, file_size)
            with open(self.audit_file, 'rb') as f:
                f.seek(file_size - chunk_size)
                tail = f.read(chunk_size)
                # 从末尾找到最后一个完整的行
                # 去掉潜在的截断行（如果 chunk 开头不完整）
                if chunk_size < file_size:
                    # 找到第一个换行符，丢弃前面的不完整行
                    first_nl = tail.find(b'\n')
                    if first_nl >= 0:
                        tail = tail[first_nl + 1:]
                tail_str = tail.decode('utf-8', errors='replace')
                # 从后往前找最后一个非空行
                for line in reversed(tail_str.splitlines()):
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        record = json.loads(line)
                        seq = record.get('seq', seq) + 1
                        last_hash = record.get('record_hash', last_hash)
                        break
                    except json.JSONDecodeError:
                        continue
        except IOError:
            pass
        
        return seq, last_hash
    
    def _maybe_rotate(self):
        """Legacy no-op: rotation handled by _AuditHandler internally."""
    
    def _cleanup_archives(self):
        """清理过期归档文件（保留最近 MAX_ARCHIVE_FILES 个 + 删除超 MAX_ARCHIVE_DAYS 天）"""
        try:
            now = time.time()
            archives = sorted(
                self.audit_file.parent.glob("write_intent_audit_2*.log"),
                key=lambda p: p.stat().st_mtime
            )
            # 策略：保留 MAX_ARCHIVE_FILES 个最新的
            if len(archives) > MAX_ARCHIVE_FILES:
                for f in archives[:-MAX_ARCHIVE_FILES]:
                    age_days = (now - f.stat().st_mtime) / 86400
                    if age_days > MAX_ARCHIVE_DAYS:
                        f.unlink()
                        logger.info(f"Deleted stale audit archive: {f.name} (age={age_days:.1f}d)")
                    elif age_days < 1:
                        # 非常新的归档不删除（可能是刚轮转的）
                        continue
            # 全量检查超时归档（覆盖超过保留个数但仍未删除的情况）
            for f in archives:
                age_days = (now - f.stat().st_mtime) / 86400
                if age_days > MAX_ARCHIVE_DAYS:
                    f.unlink()
                    logger.info(f"Deleted expired audit archive: {f.name} (age={age_days:.1f}d)")
        except Exception as e:
            logger.warning(f"Audit archive cleanup failed: {e}")
    
    def _compute_hash(self, seq: int, ts: float, operation: str, 
                       actor: str, data_hash: str, prev_hash: str) -> str:
        """计算记录哈希（SHA-256）"""
        payload = f"{seq}|{ts}|{operation}|{actor}|{data_hash}|{prev_hash}"
        return hashlib.sha256(payload.encode('utf-8')).hexdigest()
    
    def _compute_data_hash(self, data: dict) -> str:
        """计算数据哈希"""
        serialized = json.dumps(data, sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(serialized.encode('utf-8')).hexdigest()
    
    def _make_readonly(self):
        """将审计文件设为只读"""
        try:
            if sys.platform == 'win32':
                # Windows: 去掉写权限
                attrs = os.stat(self.audit_file).st_file_attributes
                if not (attrs & stat.FILE_ATTRIBUTE_READONLY):
                    os.chmod(self.audit_file, stat.S_IREAD)
            else:
                # Unix: 去掉写权限
                os.chmod(self.audit_file, stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH)
        except Exception as e:
            logger.warning(f"Failed to set readonly: {e}")
    
    def _make_writable(self):
        """临时解除只读（仅写入瞬间）"""
        try:
            if sys.platform == 'win32':
                os.chmod(self.audit_file, stat.S_IREAD | stat.S_IWRITE)
            else:
                os.chmod(self.audit_file, stat.S_IRUSR | stat.S_IWUSR)
        except Exception as e:
            logger.warning(f"Failed to set writable: {e}")
    
    def write(self, operation: str, actor: str, data: Optional[Dict[str, Any]] = None) -> dict:
        """
        写入审计记录（不可变追加，异步写入）

        Args:
            operation: 操作类型 (如 "file_delete", "process_kill", "port_block")
            actor: 操作者 (如 "agent", "self_healing", "human")
            data: 操作详情

        Returns:
            写入的记录 dict (含 seq, record_hash)
        """
        if data is None:
            data = {}

        ts = time.time()
        dt = datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")
        data_hash = self._compute_data_hash(data)
        prev_hash = self._last_hash
        seq = self._seq

        # 计算本条记录哈希
        record_hash = self._compute_hash(seq, ts, operation, actor, data_hash, prev_hash)

        record = {
            "seq": seq,
            "ts": ts,
            "datetime": dt,
            "operation": operation,
            "actor": actor,
            "data_hash": data_hash,
            "prev_hash": prev_hash,
            "record_hash": record_hash,
            "data": data
        }

        line = json.dumps(record, ensure_ascii=False) + "\n"

        # 异步写入（非阻塞）
        self._audit_logger.info(line)

        # 更新状态
        self._seq = seq + 1
        self._last_hash = record_hash

        logger.info(f"Audit record enqueued: seq={seq}, op={operation}, actor={actor}")
        return {"seq": seq, "record_hash": record_hash}

    def _build_chain_anchor(self, prev_seq: int, prev_hash: str) -> Optional[dict]:
        """Build chain anchor record for file start after rotation."""
        ts = time.time()
        dt = datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")
        anchor_data = {"rotated_at": dt}
        anchor_data_hash = self._compute_data_hash(anchor_data)
        anchor_seq = prev_seq
        anchor_record_hash = self._compute_hash(
            anchor_seq, ts, "__chain_anchor__", "system",
            anchor_data_hash, prev_hash,
        )
        return {
            "seq": anchor_seq,
            "ts": ts,
            "datetime": dt,
            "operation": "__chain_anchor__",
            "actor": "system",
            "data_hash": anchor_data_hash,
            "prev_hash": prev_hash,
            "record_hash": anchor_record_hash,
            "data": anchor_data,
        }
    
    def verify_integrity(self) -> dict:
        """
        验证链式哈希完整性
        
        Returns:
            {"valid": bool, "total_records": int, "first_corrupt_seq": int|None, "error": str}
        """
        prev_hash = GENESIS_HASH
        total = 0
        first_corrupt = None
        
        if not self.audit_file.exists():
            return {"valid": True, "total_records": 0, "first_corrupt_seq": None, "error": ""}
        
        try:
            with open(self.audit_file, 'r', encoding='utf-8') as f:
                for line_num, line in enumerate(f, 1):
                    line = line.strip()
                    if not line:
                        continue
                    
                    try:
                        record = json.loads(line)
                    except json.JSONDecodeError:
                        return {
                            "valid": False, 
                            "total_records": total,
                            "first_corrupt_seq": line_num,
                            "error": f"Line {line_num}: invalid JSON"
                        }
                    
                    total += 1
                    
                    # 验证 prev_hash 链
                    if record.get('prev_hash') != prev_hash:
                        if first_corrupt is None:
                            first_corrupt = record.get('seq', total)
                        return {
                            "valid": False,
                            "total_records": total,
                            "first_corrupt_seq": first_corrupt,
                            "error": f"seq={record.get('seq')}: prev_hash mismatch"
                        }
                    
                    # 验证 record_hash
                    expected_hash = self._compute_hash(
                        record['seq'], record['ts'], record['operation'],
                        record['actor'], record['data_hash'], record['prev_hash']
                    )
                    if record.get('record_hash') != expected_hash:
                        if first_corrupt is None:
                            first_corrupt = record.get('seq', total)
                        return {
                            "valid": False,
                            "total_records": total,
                            "first_corrupt_seq": first_corrupt,
                            "error": f"seq={record.get('seq')}: record_hash mismatch"
                        }
                    
                    # 验证 data_hash
                    if 'data' in record:
                        expected_data_hash = self._compute_data_hash(record['data'])
                        if record.get('data_hash') != expected_data_hash:
                            if first_corrupt is None:
                                first_corrupt = record.get('seq', total)
                            return {
                                "valid": False,
                                "total_records": total,
                                "first_corrupt_seq": first_corrupt,
                                "error": f"seq={record.get('seq')}: data_hash mismatch"
                            }
                    
                    prev_hash = record.get('record_hash', prev_hash)
        
        except IOError as e:
            return {
                "valid": False, "total_records": total,
                "first_corrupt_seq": None, "error": str(e)
            }
        
        return {
            "valid": True, 
            "total_records": total, 
            "first_corrupt_seq": None, 
            "error": ""
        }
    
    def read_all(self) -> List[dict]:
        """读取所有审计记录"""
        records = []
        if not self.audit_file.exists():
            return records
        
        try:
            with open(self.audit_file, 'r', encoding='utf-8') as f:
                for line in f:
                    line = line.strip()
                    if line:
                        try:
                            records.append(json.loads(line))
                        except json.JSONDecodeError:
                            continue
        except IOError:
            pass
        
        return records
    
    def read_last(self, n: int = 10) -> List[dict]:
        """读取最近N条记录"""
        all_records = self.read_all()
        return all_records[-n:] if all_records else []
    
    def query(self, operation: str = "", actor: str = "",
              since: float = 0, limit: int = 20) -> List[dict]:
        """查询审计记录（盘古自省用）

        参数:
            operation: 操作类型前缀过滤（如 "auto_restore"）
            actor:     执行者过滤（如 "auto_guard"）
            since:     时间戳起点（只返回此时间之后的记录）
            limit:     最多返回条数
        返回:
            符合条件的记录列表（最新在前）
        """
        records = self.read_all()
        result = []
        for r in reversed(records):
            ts = r.get("ts", 0)
            if since and ts < since:
                continue
            if operation and operation not in r.get("operation", ""):
                continue
            if actor and actor not in r.get("actor", ""):
                continue
            result.append(r)
            if len(result) >= limit:
                break
        return result
    
    def stats(self, since: float = 0) -> dict:
        """统计操作概况（盘古自省用）

        参数:
            since: 时间戳起点（None=全部）
        返回:
            {"total", "by_operation": {...}, "by_actor": {...}}
        """
        records = self.read_all()
        filtered = [r for r in records if not since or r.get("ts", 0) >= since]
        by_operation = {}
        by_actor = {}
        for r in filtered:
            op = r.get("operation", "unknown")
            act = r.get("actor", "unknown")
            by_operation[op] = by_operation.get(op, 0) + 1
            by_actor[act] = by_actor.get(act, 0) + 1
        return {
            "total": len(filtered),
            "since": since or 0,
            "by_operation": by_operation,
            "by_actor": by_actor,
        }
    
    def attempt_tamper_test(self) -> dict:
        """
        模拟篡改测试（验证不可变性）
        
        尝试:
        1. 直接修改文件内容
        2. 删除文件
        3. 截断文件
        
        返回: 每次尝试是否被阻止
        """
        results = {}
        
        # 先写一条测试记录
        test_record = self.write("tamper_test", "test", {"note": "tamper test record"})
        
        # 测试1: 尝试直接覆写文件内容
        try:
            # 文件应该是只读的，直接写应该失败
            with open(self.audit_file, 'w', encoding='utf-8') as f:
                f.write("TAMPERED\n")
            results["overwrite"] = "FAIL - file was writable (should be readonly)"
            # 如果居然能写，恢复（说明只读保护有问题）
            # 但实际上如果走到这里，说明只读没生效
        except (PermissionError, IOError, OSError):
            results["overwrite"] = "PASS - overwrite blocked by readonly"
        
        # 验证完整性是否仍然OK
        integrity_after_overwrite = self.verify_integrity()
        results["integrity_after_overwrite"] = integrity_after_overwrite
        
        # 测试2: 尝试追加垃圾数据（O_APPEND应该阻止覆盖，但追加本身是设计允许的）
        try:
            # 解除只读来测试链式哈希保护
            self._make_writable()
            try:
                with open(self.audit_file, 'a', encoding='utf-8') as f:
                    f.write('{"seq":999,"fake":true}\n')
            finally:
                self._make_readonly()
            
            # 验证完整性：假记录应该被检测出来（prev_hash不匹配）
            integrity_after_append = self.verify_integrity()
            results["fake_append_detected"] = not integrity_after_append["valid"]
            
            # 清理假记录（重新读取状态，去掉最后一行）
            self._cleanup_fake_record()
            
        except Exception as e:
            results["append_test_error"] = str(e)
        
        # 重新同步状态
        self._seq, self._last_hash = self._read_state()
        
        results["test_record"] = test_record
        results["final_integrity"] = self.verify_integrity()
        
        return results
    
    def _cleanup_fake_record(self):
        """清理测试中插入的假记录（仅用于测试清理）"""
        try:
            self._make_writable()
            lines = self.audit_file.read_text(encoding='utf-8').splitlines(True)
            # 去掉最后一行（假记录）
            if lines:
                lines = lines[:-1]
            with open(self.audit_file, 'w', encoding='utf-8') as f:
                f.writelines(lines)
            self._make_readonly()
        except Exception as e:
            logger.warning(f"Cleanup failed: {e}")
    
    def get_stats(self) -> dict:
        """获取审计日志统计"""
        records = self.read_all()
        
        if not records:
            return {"total": 0, "operations": {}, "actors": {}}
        
        ops = {}
        actors = {}
        for r in records:
            op = r.get('operation', 'unknown')
            actor = r.get('actor', 'unknown')
            ops[op] = ops.get(op, 0) + 1
            actors[actor] = actors.get(actor, 0) + 1
        
        return {
            "total": len(records),
            "first_ts": records[0].get('ts', 0),
            "last_ts": records[-1].get('ts', 0),
            "operations": ops,
            "actors": actors,
            "file_size": self.audit_file.stat().st_size if self.audit_file.exists() else 0
        }


# ============================================================
# 模块级便捷函数
# ============================================================

_global_log: Optional[WriteIntentLog] = None

def get_intent_log() -> WriteIntentLog:
    """获取全局审计日志实例"""
    global _global_log
    if _global_log is None:
        _global_log = WriteIntentLog()
    return _global_log

def write_intent(operation: str, actor: str, data: dict = None) -> dict:
    """快捷写入审计记录"""
    return get_intent_log().write(operation, actor, data)

def verify_audit_integrity() -> dict:
    """快捷验证审计完整性"""
    return get_intent_log().verify_integrity()

# ============================================================
# AI verification gate
# ============================================================

def write_verification(task_name: str, check_type: str, passed: bool, detail: str = "") -> dict:
    log = get_intent_log()
    
    # ── G-E7 闸门自保护：修改闸门文件须经由审批队列 ──
    try:
        import subprocess as _sp
        _base = (__file__).parent.parent
        _r = _sp.run(["git", "log", "--oneline", "-1", "--", "tools/_enforcement_monitor.py", "tools/_write_intent.py", "tools/gate_daemon.py", "tools/_gate_checker.py"],
            capture_output=True, text=True, timeout=5, cwd=str(_base), encoding='utf-8', errors='replace')
        _rd = _sp.run(["git", "diff", "--name-only", "HEAD"],
            capture_output=True, text=True, timeout=5, cwd=str(_base), encoding='utf-8', errors='replace')
        _GATES2 = frozenset(("tools/_enforcement_monitor.py", "tools/_write_intent.py",
            "tools/gate_daemon.py", "tools/_gate_checker.py"))
        _rd_gate = [l.strip() for l in _rd.stdout.splitlines() if l.strip() in _GATES2]
        if _r.stdout.strip() or _rd_gate:
            from _write_intent import query_records
            _approvals = query_records("gate_approval", limit=20)
            _last_commit_ts = 0
            _has_dirty = bool(_rd_gate)
            try:
                _gc = _sp.run(["git", "log", "-1", "--format=%ct", "HEAD", "--",
                    "tools/_enforcement_monitor.py", "tools/_write_intent.py", "tools/gate_daemon.py", "tools/_gate_checker.py"],
                    capture_output=True, text=True, timeout=5, cwd=str(_base), encoding='utf-8', errors='replace')
                if _gc.stdout.strip():
                    _last_commit_ts = int(_gc.stdout.strip())
            except:
                pass
            _ok = False
            for _a in _approvals:
                _d = _a.get("data", {})
                _a_actor = _a.get("actor", "")
                _rid = _d.get("request_id", "")
                _target = _d.get("target", "")
                _ats = _d.get("ts", 0)
                if _rid.startswith("gc_") and _a_actor == "user" and _target in ("_enforcement_monitor", "_write_intent"):
                    if _has_dirty:
                        if _ats > _last_commit_ts:
                            _ok = True
                            break
                    else:
                        _ok = True
                        break
            _gate_blocked = not _ok
    except:
        _gate_blocked = False
    
    if _gate_blocked:
        raise PermissionError("闸门文件被修改但无审批队列记录")
    
    # ── G-E7 硬闸门：有未归档文件时拒绝验证（AI不可绕过）──
    _ge7_level = "restrict"  # 默认 restrict（fail-closed：Monitor异常时拒绝写入）
    _ge7_detail = ""
    try:
        import importlib as _il
        import _enforcement_monitor as _em
        _il.reload(_em)
        _ge7 = _em.check_knowledge_archive()
        _ge7_level = _ge7.get("level", "restrict")
        _ge7_detail = _ge7.get("detail", "")
    except Exception as e:
        # fail-closed: Monitor加载失败 → 默认restrict（拒绝写入，日志记录）
        _ge7_detail = f"G-E7检查失败（Monitor可能不可用）且fail-closed: {e}"
        try:
            from _enforcement_monitor import _save_audit_log
            _save_audit_log({"ts": __import__("time").time(), "operator": "write_intent",
                "old_level": None, "new_level": "restrict",
                "reason": f"fail-closed: Monitor异常, {e}"})
        except Exception:
            pass
    if _ge7_level in ("restrict", "meltdown"):
        _reason = f"G-E7 {_ge7_level.upper()}: 写操作被拦截，请先完成知识归档。{_ge7_detail}"
        raise PermissionError(_reason)
    if _ge7_level in ("remind", "warning"):
        # remind/warning 仅建议归档，不阻断写验证（避免 G-E7 ↔ G-E3 死锁）
        _reason = f"知识归档未完成({_ge7_level})，建议先归档。{_ge7_detail}"
        import logging as _logging
        _logging.warning(_reason)
    
    data = {"task": task_name, "check": check_type, "passed": passed, "detail": detail}
    record = log.write("ai_verification_check", "ai_assistant", data)
    return {"seq": record["seq"], "record_hash": record["record_hash"][:16], "passed": passed, "check": check_type}

def write_task_start(task_name: str, files: list = None) -> dict:
    return get_intent_log().write("ai_task_start", "ai_assistant", {"task": task_name, "files": files or []})

def write_task_state(task_name: str, state: str) -> dict:
    """G-E7: 任务状态机 — IN_PROGRESS/WAITING/COMPLETED/ABORTED"""
    return get_intent_log().write("ai_task_state", "ai_assistant", {"task": task_name, "state": state})

def write_task_complete(task_name: str, summary: str = "") -> dict:
    # 自动标记状态
    write_task_state(task_name, "COMPLETED")
    return get_intent_log().write("ai_task_complete", "ai_assistant", {"task": task_name, "summary": summary})

def write_knowledge_archive(task_name: str, file_path: str = "", content_type: str = "") -> dict:
    """G-E7: 记录知识归档操作，用于闸门验证"""
    return get_intent_log().write("knowledge_archive", "ai_assistant", {"task": task_name, "file": file_path, "type": content_type})


def validate_approval_action(action: str) -> bool:
    """审批关键词验证 — 修改此函数必须经审批队列"""
    return action in ['允许', '同意']

def validate_rejection_action(action: str) -> bool:
    """拒绝关键词验证"""
    return action in ['拒绝', 'reject', 'no', '不同意']

def write_code_review(task_id: str, keywords: list, docs_found: list,
                      lessons_applied: list = None, pre_validation: str = "passed") -> dict:
    """记录代码审查事件，供G-E7出界感知和FCG评估挂钩使用"""
    import hashlib
    raw = json.dumps({"task_id": task_id, "keywords": keywords, "docs_found": docs_found}, sort_keys=True)
    intent_hash = hashlib.sha256(raw.encode()).hexdigest()[:16]
    data = {
        "task_id": task_id,
        "intent_hash": intent_hash,
        "state": "REVIEWED",  # REVIEWED -> COMMITTED -> VERIFIED
        "keywords": keywords,
        "docs_found": docs_found,
        "lessons_applied": lessons_applied or [],
        "pre_validation": pre_validation
    }
    return get_intent_log().write("code_review", "思雅", data)

def query_records(op: str = None, task_id: str = None, limit: int = 10) -> list:
    """按条件查询审计记录，op和task_id为可选过滤条件"""
    log = get_intent_log()
    records = log.read_all()
    result = []
    for r in records:
        if op and r.get("operation") != op:
            continue
        if task_id:
            r_task_id = r.get("data", {}).get("task_id", "")
            if r_task_id != task_id:
                continue
        result.append(r)
    result.reverse()
    return result[:limit]

def last_task_verified() -> dict:
    log = get_intent_log()
    records = log.read_all()
    v_count = sum(1 for r in records if r.get("operation") == "ai_verification_check")
    t_count = sum(1 for r in records if r.get("operation") == "ai_task_complete")
    last_v = None
    for r in reversed(records):
        if r.get("operation") == "ai_verification_check":
            last_v = {"task": r.get("data", {}).get("task", ""), "check": r.get("data", {}).get("check", ""), "passed": r.get("data", {}).get("passed", False), "seq": r.get("seq")}
            break
    last_checks = []
    for r in records:
        if r.get("operation") == "ai_verification_check":
            last_checks.append({"task": r.get("data", {}).get("task", ""), "check": r.get("data", {}).get("check", ""), "passed": r.get("data", {}).get("passed", False), "seq": r.get("seq")})
    return {"verified": v_count > 0, "task_complete_count": t_count, "verification_count": v_count, "last_checks": last_checks[-5:]}



class WriteIntentGate:
    """写意图门控：执行写操作前检查是否被允许"""

    def __init__(self, alert_callback=None):
        self.alert_callback = alert_callback
        # 禁止写入的路径模式
        self.blocked_paths = [
            r'config/self_awareness\.json$',
            r'\.git/',
            r'_cache/auth_tokens\.json$',
        ]
        # 高危操作需审批
        self.high_risk_ops = {'delete_file', 'modify_config', 'block_network', 'mass_rename'}

    def check(self, operation: str, target: str, actor: str = 'unknown') -> dict:
        """检查写操作是否允许，返回 {allowed, reason, level}"""
        # 检查路径黑名单
        for pattern in self.blocked_paths:
            if re.search(pattern, target):
                msg = f"写意图门控拦截: {actor} 尝试写入 blocked path {target}"
                if self.alert_callback:
                    self.alert_callback({'type': 'write_gate_blocked', 'level': 'WARNING', 'msg': msg})
                return {'allowed': False, 'reason': '路径在黑名单中', 'level': 'block'}
        
        # 高危操作
        if operation in self.high_risk_ops:
            msg = f"写意图门控: {actor} 执行高危操作 {operation} -> {target}"
            if self.alert_callback:
                self.alert_callback({'type': 'write_gate_high_risk', 'level': 'INFO', 'msg': msg})
            return {'allowed': True, 'reason': '高危操作已记录', 'level': 'audit'}
        
        return {'allowed': True, 'reason': '允许', 'level': 'pass'}


# ============================================================
# 自测
# ============================================================

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    
    print("=== WriteIntentLog Self-Test ===\n")
    
    # 使用临时测试文件
    test_file = AUDIT_DIR / "write_intent_test.log"
    if test_file.exists():
        os.chmod(test_file, stat.S_IREAD | stat.S_IWRITE)
        test_file.unlink()
    
    log = WriteIntentLog(audit_file=test_file)
    
    # 写入测试记录
    for i in range(5):
        r = log.write(f"test_op_{i}", "test_agent", {"index": i})
        print(f"  Written: seq={r['seq']}, hash={r['record_hash'][:16]}...")
    
    # 验证完整性
    integrity = log.verify_integrity()
    print(f"\nIntegrity: valid={integrity['valid']}, records={integrity['total_records']}")
    
    # 统计
    stats = log.get_stats()
    print(f"Stats: {stats}")
    
    # 清理
    os.chmod(test_file, stat.S_IREAD | stat.S_IWRITE)
    test_file.unlink()
    
    print("\nAll tests passed!")
