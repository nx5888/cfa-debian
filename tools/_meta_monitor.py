#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CFA 元监控层（Watchdog）

功能：
1. 记录每个自动脚本的最后运行时间
2. 检测是否超过阈值未运行
3. 生成健康报告
4. 异常时告警（输出到日志/企业微信）

监控项：
- 任务清理脚本（每日）
- 向量化同步（每小时）
- 闸门检查（每日）
- FCG循环（每次任务后）
"""

import json
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path

if sys.stdout is not None:
    sys.stdout.reconfigure(encoding='utf-8')

# 路径配置（动态解析：文件在 tools/ 下，项目根在上一级）
MEMORY_DIR = Path(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CACHE_DIR = MEMORY_DIR / "_cache"
LAST_RUN_FILE = CACHE_DIR / "last_run.json"
WATCHDOG_LOG = CACHE_DIR / "watchdog_log.md"

# 监控配置
MONITORS = {
    # 任务管理
    "detect_stale_tasks": {
        "name": "智能任务清理",
        "interval_hours": 24,
        "script": "tools/_detect_stale_tasks.py"
    },
    "archive_tasks": {
        "name": "任务归档",
        "interval_hours": 24,
        "script": "tools/_archive_tasks.py"
    },
    "separate_overdue": {
        "name": "超期任务分离",
        "interval_hours": 24,
        "script": "tools/_separate_overdue_tasks.py"
    },
    # 知识管理
    "auto_index": {
        "name": "自动索引",
        "interval_hours": 1,
        "script": "tools/_auto_index.py"
    },
    "auto_archive": {
        "name": "知识资产归档",
        "interval_hours": 24,
        "script": "tools/_auto_archive.py"
    },
    "lazy_sync": {
        "name": "懒同步向量化",
        "interval_hours": 1,
        "script": "tools/_lazy_sync.py"
    },
    "sync_documents": {
        "name": "文档同步",
        "interval_hours": 24,
        "script": "tools/_sync_documents.py"
    },
    "hot_cache_loader": {
        "name": "热缓存加载",
        "interval_hours": 24,
        "script": "tools/_hot_cache_loader.py"
    },
    # 闸门与安全
    "gate_daemon": {
        "name": "闸门守护进程",
        "interval_hours": 1,
        "script": "tools/gate_daemon.py"
    },
    "gate_checker": {
        "name": "闸门状态检查",
        "interval_hours": 24,
        "script": "tools/_gate_checker.py"
    },
    "fcg_gate": {
        "name": "FCG循环闸门",
        "interval_hours": 24,
        "script": "tools/_fcg_gate.py"
    },
    # 健康监控
    "cfamonitor": {
        "name": "健康监控",
        "interval_hours": 24,
        "script": "tools/cfamonitor.py"
    },
    # 文档编码修复
    "document_repair": {
        "name": "文档修复",
        "interval_hours": 1,
        "script": "tools/fix_encoding_repairs.py --status"
    },
}

# 告警阈值
ALERT_THRESHOLDS = {
    "warning": 1.5,   # 超过1.5倍间隔 = 警告
    "critical": 3.0,  # 超过3倍间隔 = 严重
}

def load_last_run():
    """加载最后运行时间"""
    if LAST_RUN_FILE.exists():
        with open(LAST_RUN_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    return {}

def save_last_run(data):
    """保存最后运行时间"""
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    with open(LAST_RUN_FILE, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

def record_run(script_name):
    """记录脚本运行时间"""
    data = load_last_run()
    data[script_name] = {
        "last_run": datetime.now().isoformat(),
        "status": "success"
    }
    save_last_run(data)
    print(f"✅ 已记录: {script_name}")

def check_health():
    """检查各脚本健康状态"""
    data = load_last_run()
    now = datetime.now()
    
    results = []
    alerts = []
    
    for key, config in MONITORS.items():
        name = config["name"]
        interval = config["interval_hours"]
        
        if key not in data:
            results.append({
                "name": name,
                "status": "unknown",
                "message": "从未运行",
                "last_run": None,
                "hours_since": None
            })
            alerts.append(f"❓ {name}: 从未运行")
            continue
        
        info = data[key]
        last_run = datetime.fromisoformat(info["last_run"])
        hours_since = (now - last_run).total_seconds() / 3600
        
        # 判断状态
        if hours_since <= interval:
            status = "healthy"
            message = "正常"
        elif hours_since <= interval * ALERT_THRESHOLDS["warning"]:
            status = "warning"
            message = f"超过间隔 {hours_since:.1f}h/{interval}h"
            alerts.append(f"⚠️ {name}: {message}")
        elif hours_since <= interval * ALERT_THRESHOLDS["critical"]:
            status = "critical"
            message = f"严重超期 {hours_since:.1f}h/{interval}h"
            alerts.append(f"🔴 {name}: {message}")
        else:
            status = "failed"
            message = f"可能已失效 {hours_since:.1f}h"
            alerts.append(f"❌ {name}: {message}")
        
        results.append({
            "name": name,
            "status": status,
            "message": message,
            "last_run": last_run.strftime("%Y-%m-%d %H:%M"),
            "hours_since": round(hours_since, 1)
        })
    
    # ── G-E7 覆盖：知识资产归档的真实产出校验 ──
    try:
        import urllib.request, json as _json
        r = urllib.request.urlopen("http://127.0.0.1:8899/api/enforcement/status", timeout=3)
        enf = _json.loads(r.read().decode("utf-8"))
        ge7 = enf.get("details", {}).get("G-E7", {})
        if not ge7.get("ok", True):
            for item in results:
                if item["name"] == "知识资产归档":
                    item["status"] = "warning"
                    item["message"] = "G-E7: " + ge7.get("detail", "知识未归档")
                    alerts.append("⚠️ G-E7 知识归档闸门未通过: " + ge7.get("detail", "任务完成但未写经验"))
                    break
    except Exception:
        pass  # 获取 G-E7 失败不影响看门狗正常运行
    
    # Phase 2.8: 推送健康告警到Agent
    if alerts:
        try:
            from _event_bus import push_to_agent
            for alert_msg in alerts:
                priority = 7 if '严重' in alert_msg or '❗' in alert_msg else 5
                push_to_agent("health_alert", {
                    "msg": alert_msg,
                    "level": "CRITICAL" if priority >= 7 else "WARNING",
                    "source": "meta_monitor"
                }, priority=priority, source="meta_monitor")
        except Exception:
            pass
    
    return results, alerts

def generate_report():
    """生成健康报告"""
    results, alerts = check_health()
    
    now = datetime.now()
    report = f"""# CFA 元监控健康报告

> 检查时间: {now.strftime('%Y-%m-%d %H:%M:%S')}
> 监控脚本: {len(MONITORS)} 个

---

## 健康状态

| 脚本 | 状态 | 最后运行 | 距今 | 说明 |
|------|------|---------|------|------|
"""
    
    status_icons = {
        "healthy": "✅",
        "warning": "⚠️",
        "critical": "🔴",
        "failed": "❌",
        "unknown": "❓"
    }
    
    for r in results:
        icon = status_icons.get(r["status"], "❓")
        last_run = r["last_run"] or "从未"
        hours = f"{r['hours_since']}h" if r["hours_since"] else "-"
        report += f"| {r['name']} | {icon} {r['status']} | {last_run} | {hours} | {r['message']} |\n"
    
    report += f"""
---

## 告警信息

"""
    
    if alerts:
        for alert in alerts:
            report += f"- {alert}\n"
    else:
        report += "✅ 无告警，所有脚本运行正常\n"
    
    report += f"""
---

## 使用说明

### 记录脚本运行
```python
from _meta_monitor import record_run
record_run("detect_stale_tasks")  # 在脚本结束时调用
```

### 检查健康状态
```bash
python _memory/tools/_meta_monitor.py --check
```

### 查看报告
```bash
cat _memory/_cache/watchdog_log.md
```

---

*元监控层 v1.0 - 2026-05-30*
"""
    
    # 保存报告
    with open(WATCHDOG_LOG, 'w', encoding='utf-8') as f:
        f.write(report)
    
    return report, alerts

def main():
    """主函数"""
    import argparse
    
    parser = argparse.ArgumentParser(description="CFA 元监控层")
    parser.add_argument("--record", type=str, help="记录脚本运行")
    parser.add_argument("--check", action="store_true", help="检查健康状态")
    parser.add_argument("--report", action="store_true", help="生成报告")
    
    args = parser.parse_args()
    
    if args.record:
        record_run(args.record)
    elif args.check or args.report:
        report, alerts = generate_report()
        print(report)
        
        if alerts:
            print("\n⚠️ 发现告警:")
            for alert in alerts:
                print(f"  {alert}")
            return 1
        else:
            print("\n✅ 所有脚本运行正常")
            return 0
    else:
        # 默认显示简要状态
        results, alerts = check_health()
        
        print("=" * 50)
        print("  CFA 元监控层 - 健康检查")
        print("=" * 50)
        print()
        
        for r in results:
            icon = {"healthy": "✅", "warning": "⚠️", "critical": "🔴", "failed": "❌", "unknown": "❓"}.get(r["status"], "❓")
            print(f"{icon} {r['name']:<20} {r['message']}")
        
        print()
        if alerts:
            print(f"⚠️ 发现 {len(alerts)} 条告警")
            return 1
        else:
            print("✅ 所有脚本运行正常")
            return 0

if __name__ == "__main__":
    sys.exit(main())
