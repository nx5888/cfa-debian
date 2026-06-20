#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
_watchdog_external.py — 盘古外部看门狗
======================================
OS级独立守护：监控盘古心跳，超时则重启盘古 + 发送带外告警。
不依赖盘古自身——盘古挂了它照样跑。

部署：
  Windows: 添加到计划任务，每分钟运行一次
  Linux:   systemd timer 或 cron * * * * *
"""

import json, time, subprocess, os
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
WATCHDOG_FILE = BASE / ".g-e7" / "watchdog_heartbeat"
ALERT_FILE = BASE / ".g-e7" / "watchdog_alerts.json"
AGENT_SCRIPT = BASE / "tools" / "cfa_agent.py"
PYTHON = BASE / "deps_tools" / "python" / "python.exe"
TIMEOUT_SECONDS = 120  # 2分钟无心跳 = 盘古挂了


def check():
    if not WATCHDOG_FILE.exists():
        return alert("watchdog_heartbeat 文件不存在", "critical")
    
    try:
        data = json.loads(WATCHDOG_FILE.read_text(encoding="utf-8"))
        age = time.time() - data.get("ts", 0)
        
        if age > TIMEOUT_SECONDS:
            return alert("盘古心跳超时 %.0f秒，尝试重启" % age, "critical", restart=True)
        
        return {"status": "ok", "age_seconds": round(age, 1)}
    except Exception as e:
        return alert("心跳文件读取失败: %s" % e, "critical", restart=True)


def alert(msg: str, level: str, restart: bool = False):
    """记录告警 + 可选重启"""
    ALERT_FILE.parent.mkdir(parents=True, exist_ok=True)
    alerts = []
    if ALERT_FILE.exists():
        try:
            alerts = json.loads(ALERT_FILE.read_text(encoding="utf-8"))
        except:
            pass
    alerts.append({"ts": time.time(), "level": level, "msg": msg, "restarted": restart})
    if len(alerts) > 100:
        alerts = alerts[-100:]
    ALERT_FILE.write_text(json.dumps(alerts, ensure_ascii=False, indent=2), encoding="utf-8")
    
    result = {"status": level, "msg": msg}
    
    if restart and PYTHON.exists() and AGENT_SCRIPT.exists():
        try:
            subprocess.Popen(
                [str(PYTHON), "-X", "utf8", str(AGENT_SCRIPT)],
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
            )
            result["restarted"] = True
        except Exception as e:
            result["restart_error"] = str(e)
    
    return result


if __name__ == "__main__":
    import json as j
    result = check()
    print(j.dumps(result, ensure_ascii=False))
