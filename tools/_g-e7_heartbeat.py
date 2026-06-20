#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
_g-e7_heartbeat.py — G-E7 心跳文件工具
========================================
任何 AI 平台调用此脚本写入当前任务状态到 .g-e7/session_state.json。
盘古后端读此文件判断是否挂起门控。

用法（任何平台）：
  python _g-e7_heartbeat.py IN_PROGRESS "正在修复agent.html"
  python _g-e7_heartbeat.py WAITING   "等待用户反馈"
  python _g-e7_heartbeat.py COMPLETED "修复完成"
  python _g-e7_heartbeat.py IDLE      ""

暂存区用法（归档Worker延迟时）：
  python _g-e7_heartbeat.py --stage "归档内容" "文件名.md"
"""

import json, time, sys
from pathlib import Path

GE7_DIR = Path(__file__).resolve().parent.parent / ".g-e7"
HEARTBEAT = GE7_DIR / "session_state.json"
PENDING_DIR = GE7_DIR / "pending_archive"


def write_state(state: str, task: str = ""):
    """写入当前任务状态"""
    GE7_DIR.mkdir(parents=True, exist_ok=True)
    HEARTBEAT.write_text(json.dumps({
        "state": state,
        "task": task,
        "ts": time.time(),
        "platform": "any"
    }, ensure_ascii=False), encoding="utf-8")
    return True


def stage_archive(content: str, filename: str):
    """将归档内容写入暂存区（异步Worker消费）"""
    PENDING_DIR.mkdir(parents=True, exist_ok=True)
    fp = PENDING_DIR / filename
    fp.write_text(content, encoding="utf-8")
    return str(fp)


def read_state() -> dict:
    """读取当前状态"""
    if HEARTBEAT.exists():
        return json.loads(HEARTBEAT.read_text(encoding="utf-8"))
    return {"state": "UNKNOWN", "task": "", "ts": 0}


if __name__ == "__main__":
    if len(sys.argv) >= 2:
        state = sys.argv[1]
        task = sys.argv[2] if len(sys.argv) >= 3 else ""
        write_state(state, task)
        print("State written: %s - %s" % (state, task))
    else:
        s = read_state()
        print("Current: %s (task: %s, age: %.0fs)" % (
            s["state"], s.get("task", ""), time.time() - s.get("ts", 0)
        ))
