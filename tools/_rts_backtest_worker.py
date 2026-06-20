#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
_rts_backtest_worker.py — 回测 Worker 进程隔离
=============================================
回测任务在独立子进程中运行，不影响实盘主进程。
通过 JSON 文件实现 IPC（子进程启动 → 读配置 → 运行 → 写结果）。
"""
import json, os, sys, time, logging, subprocess, uuid
from pathlib import Path
from typing import Optional

logger = logging.getLogger("cfa.rts.backtest_worker")

BASE = Path(__file__).resolve().parent.parent
WORK_DIR = BASE / "_cache" / "backtest"
WORK_DIR.mkdir(parents=True, exist_ok=True)


def run_backtest(config: dict) -> str:
    """启动回测子进程，异步执行
    
    Args:
        config: 回测配置，包含:
            - symbols: 股票列表
            - start_date: 开始日期
            - end_date: 结束日期  
            - periods: 周期列表 (默认 ["1d"])
            - params: 指标参数 (可选)
    
    Returns:
        session_id: 回测会话ID，用于查询结果
    """
    session_id = uuid.uuid4().hex[:12]
    
    # 写入配置
    cfg_file = WORK_DIR / f"{session_id}_config.json"
    cfg_file.write_text(json.dumps(config, ensure_ascii=False), encoding="utf-8")
    
    # 启动子进程
    python_exe = sys.executable
    worker_script = Path(__file__).parent / "_rts_backtest_runner.py"
    
    subprocess.Popen(
        [python_exe, str(worker_script), session_id],
        cwd=str(BASE),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    
    logger.info(f"Backtest {session_id} started: {config.get('symbols', [])}")
    return session_id


def get_status(session_id: str) -> dict:
    """查询回测任务状态"""
    status_file = WORK_DIR / f"{session_id}_status.json"
    if status_file.exists():
        return json.loads(status_file.read_text(encoding="utf-8"))
    return {"status": "pending", "session_id": session_id}


def get_result(session_id: str) -> Optional[dict]:
    """获取回测结果（完成后才有）"""
    result_file = WORK_DIR / f"{session_id}_result.json"
    if result_file.exists():
        return json.loads(result_file.read_text(encoding="utf-8"))
    return None


def list_sessions() -> list:
    """列出所有回测会话"""
    sessions = set()
    for f in WORK_DIR.glob("*_status.json"):
        sid = f.name.replace("_status.json", "")
        sessions.add(sid)
    result = []
    for sid in sorted(sessions, reverse=True):
        status = get_status(sid)
        result.append({
            "session_id": sid,
            "status": status.get("status", "unknown"),
            "progress": status.get("progress", 0),
        })
    return result
