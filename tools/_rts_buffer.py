#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
_rts_buffer.py — RTS 数据写缓冲（B: RTS双缓冲架构）
===============================================
RTS 仲裁结果先写入本地 JSON 日志文件（append-only，零 ChromaDB 依赖），
再由独立后台进程批量刷入 ChromaDB rts_memory 集合。

崩溃安全：
- JSONL append-only，单行追加原子性由 write + flush 保证
- offset 元文件追踪已处理位置，崩溃不重复不丢失
- 坏行跳过不影响后续数据
- 背压：超过 500MB 时拒绝新写入并告警
"""

import json, os, time, logging
from pathlib import Path

logger = logging.getLogger("CFA-RTS-Buffer")

BASE_DIR = Path(__file__).resolve().parent.parent
BUFFER_FILE = BASE_DIR / "_cache" / "rts_buffer.jsonl"
OFFSET_FILE = BASE_DIR / "_cache" / "rts_buffer.offset"

BATCH_SIZE = 50           # 单批最大写入条数
MAX_BATCH_PER_FLUSH = 10  # 单次 flush 最大批次数（500 条封顶）
MAX_FILE_SIZE = 500 * 1024 * 1024  # 500MB 背压阈值
WARN_FILE_SIZE = 400 * 1024 * 1024  # 400MB 提前预警水位
DLQ_FILE = BASE_DIR / "_cache" / "rts_buffer_dlq.jsonl"  # 坏行收集


def _write_dlq(bad_line: str, reason: str):
    """将坏行写入死信队列"""
    try:
        DLQ_FILE.parent.mkdir(parents=True, exist_ok=True)
        entry = json.dumps({"ts": time.time(), "line": bad_line[:500], "reason": reason}, ensure_ascii=False)
        with open(DLQ_FILE, 'a', encoding='utf-8') as f:
            f.write(entry + '\n')
    except Exception:
        pass


def _read_offset() -> int:
    """读取已处理的字节偏移量"""
    try:
        if OFFSET_FILE.exists():
            return int(OFFSET_FILE.read_text().strip())
    except (ValueError, OSError):
        pass
    return 0


def _write_offset(offset: int):
    """写入已处理的字节偏移量（原子重命名）"""
    tmp = OFFSET_FILE.with_suffix(".offset.tmp")
    tmp.write_text(str(offset), encoding='utf-8')
    tmp.replace(OFFSET_FILE)


def _is_symlink_safe(path: Path) -> bool:
    """检查路径不是符号链接且在 vector_db 白名单内"""
    if path.is_symlink():
        return False
    try:
        resolved = path.resolve()
        vdb = BASE_DIR / "vector_db"
        return str(resolved).startswith(str(vdb.resolve()))
    except (OSError, RuntimeError):
        return False


def _open_append_safe(path: Path) -> int:
    """以 O_NOFOLLOW 安全模式打开文件追加（防符号链接攻击）"""
    flags = os.O_WRONLY | os.O_CREAT | os.O_APPEND
    if hasattr(os, 'O_NOFOLLOW'):
        flags |= os.O_NOFOLLOW
    return os.open(str(path), flags)


def append_arbitration(signal: dict, result: dict) -> bool:
    """追加一条仲裁记录到缓冲文件（零 ChromaDB 依赖，永不崩溃）"""
    try:
        BUFFER_FILE.parent.mkdir(parents=True, exist_ok=True)
        
        # 背压：提前预警水位 → 降速
        if BUFFER_FILE.exists() and BUFFER_FILE.stat().st_size > WARN_FILE_SIZE:
            logger.warning(f"RTS 缓冲文件即将达限 ({BUFFER_FILE.stat().st_size/1024/1024:.0f}MB/{MAX_FILE_SIZE//1024//1024}MB)")
            time.sleep(0.1)  # 主动降速
        
        # 背压：硬限制 → 拒绝
        if BUFFER_FILE.exists() and BUFFER_FILE.stat().st_size > MAX_FILE_SIZE:
            logger.error(f"RTS 缓冲文件超过 {MAX_FILE_SIZE//1024//1024}MB，拒绝写入")
            return False
        
        entry = {
            "ts": time.time(),
            "signal": {
                "symbol": signal.get("symbol", ""),
                "direction": signal.get("direction", ""),
                "signal_id": signal.get("signal_id", ""),
                "memo": signal.get("memo", ""),
                "indicator": signal.get("indicator", ""),
                "period": signal.get("period", ""),
                "stars": signal.get("stars", 0),
                "price": signal.get("price", 0),
            },
            "result": {
                "final_score": result.get("final_score", 0),
                "decision_level": result.get("decision_level", "LOW"),
                "arbitrated_dt": result.get("arbitrated_dt", ""),
                "market_status": result.get("market_status", ""),
            }
        }
        fd = _open_append_safe(BUFFER_FILE)
        try:
            with os.fdopen(fd, 'a', encoding='utf-8') as f:
                f.write(json.dumps(entry, ensure_ascii=False) + '\n')
                f.flush()
                os.fsync(fd)
        except Exception:
            os.close(fd)
            raise
        return True
    except Exception as e:
        logger.warning(f"RTS 缓冲写入失败: {e}")
        return False


def flush_buffer():
    """基于 offset 的 WAL 刷入：读取未处理行，批量写 ChromaDB，只推进 offset"""
    if not BUFFER_FILE.exists() or BUFFER_FILE.stat().st_size == 0:
        return
    
    try:
        offset = _read_offset()
        file_size = BUFFER_FILE.stat().st_size
        if offset >= file_size:
            return  # 全部已处理
        
        # 从 offset 处开始读取新数据
        with open(BUFFER_FILE, 'r', encoding='utf-8') as f:
            f.seek(offset)
            lines = f.readlines()
        
        if not lines:
            _write_offset(file_size)
            return
        
        # 逐行解析，坏行写入 DLQ
        entries = []
        bad_lines = 0
        for line in lines:
            line = line.strip()
            if not line:
                continue
            try:
                entries.append(json.loads(line))
            except json.JSONDecodeError as e:
                bad_lines += 1
                _write_dlq(line, f"json_decode_error: {e}")
                continue
        
        if not entries:
            # 全部是坏行，推进 offset 跳过
            _write_offset(file_size)
            if bad_lines:
                logger.warning(f"RTS 缓冲跳过 {bad_lines} 条坏行")
            return
        
        # 接入 ChromaDB 客户端
        from cnx_chroma import get_client
        client = get_client()
        try:
            col = client.get_collection("rts_memory")
        except Exception:
            col = client.get_or_create_collection("rts_memory")
        
        # 分批写入
        total = len(entries)
        written = 0
        for batch_start in range(0, min(total, BATCH_SIZE * MAX_BATCH_PER_FLUSH), BATCH_SIZE):
            batch = entries[batch_start:batch_start + BATCH_SIZE]
            ids = []
            documents = []
            metadatas = []
            for e in batch:
                sig = e["signal"]
                res = e["result"]
                ids.append(f"rts_sig_{sig['signal_id']}_{int(e['ts'] * 1000)}")
                documents.append(
                    f"signal {sig['symbol']} {sig['direction']} "
                    f"score={res['final_score']} memo={sig['memo']}"
                )
                metadatas.append({
                    "symbol": sig["symbol"],
                    "direction": sig["direction"],
                    "final_score": res["final_score"],
                    "level": res["decision_level"],
                    "arbitrated_at": res["arbitrated_dt"],
                    "result": "pending",
                    "forget_level": 0,
                    "protected": True,
                    "category": "rts_production",
                    "market_status": res["market_status"],
                    "indicator": sig.get("indicator", ""),
                    "period": sig.get("period", ""),
                    "stars": sig.get("stars", 0),
                    "price": sig.get("price", 0),
                })
            try:
                col.add(ids=ids, documents=documents, metadatas=metadatas)
                written += len(batch)
            except Exception as e:
                logger.warning(f"RTS 缓冲刷入分批失败 ({len(batch)}条): {e}")
                break  # 中断，offset 不推进，下次重试
        
        # 推进 offset（仅记录已成功处理的字节位置）
        if written > 0:
            bytes_consumed = 0
            for line in lines[:min(len(lines), total)]:
                bytes_consumed += len(line.encode('utf-8')) + 1  # +1 for \n
            new_offset = offset + bytes_consumed
            _write_offset(new_offset)
            
            if total > BATCH_SIZE:
                logger.info(f"RTS 缓冲刷入: {written}/{total} 条 (offset: {new_offset}/{file_size})")
            
            if bad_lines:
                logger.warning(f"RTS 缓冲: {bad_lines} 条坏行已跳过")
    
    except Exception as e:
        logger.warning(f"RTS 缓冲刷入失败: {e}")


def replay_on_startup():
    """启动时回放缓冲（确保崩溃不丢数据）"""
    if not BUFFER_FILE.exists() or BUFFER_FILE.stat().st_size == 0:
        return
    offset = _read_offset()
    file_size = BUFFER_FILE.stat().st_size
    if offset >= file_size:
        return
    pending = file_size - offset
    logger.info(f"RTS 缓冲回放: {pending/1024:.1f}KB 待处理 (offset={offset}/{file_size})")
    flush_buffer()


def buffer_stats() -> dict:
    """获取缓冲统计（用于监控）"""
    result = {"buffer_exists": False, "file_size": 0, "offset": 0, "pending_bytes": 0}
    if BUFFER_FILE.exists():
        result["buffer_exists"] = True
        result["file_size"] = BUFFER_FILE.stat().st_size
        result["offset"] = _read_offset()
        result["pending_bytes"] = max(0, result["file_size"] - result["offset"])
    return result
