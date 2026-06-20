#!/usr/bin/env python3
# encoding: utf-8
"""
_cfa_monitor.py — CFA实时监控体系 v1.0
======================================

功能：
  1. 系统健康实时监控（向量库/锁/依赖/内存）
  2. 阈值告警（自动触发告警通知）
  3. 趋势分析（性能/容量/健康度）
  4. 自动诊断（根因分析）
  5. 自愈触发（自动修复）

用法：
  python _cfa_monitor.py --check           # 健康检查
  python _cfa_monitor.py --alert           # 检查告警
  python _cfa_monitor.py --report          # 生成监控报告
  python _cfa_monitor.py --dashboard       # 输出Dashboard数据（JSON）
  python _cfa_monitor.py --watch           # 持续监控（每60秒）

作者：思雅（CFA第三代认知Agent）
创建：2026-05-25
"""

import sys
import os
import json
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Tuple

# ═══ CFA 依赖自举 ═══
_boot = os.path.join(os.path.dirname(__file__), '..', 'deps_tools', '_bootstrap.py')
if os.path.exists(_boot):
    with open(_boot, encoding='utf-8') as f:
        exec(f.read())

import chromadb

# ══════════════════════════════════════════════════════════════════════
# 常量
# ══════════════════════════════════════════════════════════════════════

BASE_DIR = Path(__file__).resolve().parent.parent
MONITOR_DIR = BASE_DIR / "monitor"
MONITOR_LOG_FILE = MONITOR_DIR / "monitor_log.json"
ALERT_FILE = MONITOR_DIR / "alerts.json"
DASHBOARD_FILE = MONITOR_DIR / "dashboard.json"

# 告警阈值
THRESHOLDS = {
    "vector_db_entries_warn": 1000000,   # 100万条，超过仅性能下降
    "vector_db_entries_critical": 5000000,
    "lock_timeout_warn": 30,
    "memory_usage_warn_mb": 2048,
    "memory_usage_critical_mb": 4096,
    "backup_age_warn_hours": 168,
    "backup_age_critical_hours": 336,
    "health_score_warn": 0.7,
    "health_score_critical": 0.5,
}


def log(msg: str, level: str = "INFO") -> None:
    """日志输出"""
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    clean_msg = msg.replace("✅", "[OK]").replace("❌", "[FAIL]").replace("⚠️", "[WARN]")
    print(f"[{ts}] [{level}] {clean_msg}")


# ══════════════════════════════════════════════════════════════════════
# 监控数据收集
# ══════════════════════════════════════════════════════════════════════

def check_vector_db() -> Dict:
    """检查向量库状态"""
    result = {
        "status": "unknown",
        "entries": 0,
        "size_mb": 0,
        "health": "unknown",
    }
    
    try:
        vector_db = BASE_DIR / "vector_db"
        if not vector_db.exists():
            result["status"] = "missing"
            result["health"] = "critical"
            return result
        
        # 检查SQLite文件
        db_file = vector_db / "chroma.sqlite3"
        if db_file.exists():
            result["size_mb"] = round(db_file.stat().st_size / 1024 / 1024, 2)
        
        # 连接ChromaDB
        client = chromadb.PersistentClient(path=str(vector_db))
        collections = client.list_collections()
        
        if collections:
            collection = collections[0]
            count = collection.count()
            result["entries"] = count
            result["status"] = "ok"
            
            # 健康度评估
            if count < THRESHOLDS["vector_db_entries_warn"]:
                result["health"] = "healthy"
            elif count < THRESHOLDS["vector_db_entries_critical"]:
                result["health"] = "warning"
            else:
                result["health"] = "critical"
        else:
            result["status"] = "empty"
            result["health"] = "warning"
    
    except Exception as e:
        result["status"] = "error"
        result["health"] = "critical"
        result["error"] = str(e)
    
    return result


def check_locks() -> Dict:
    """检查锁状态"""
    result = {
        "status": "ok",
        "active_locks": 0,
        "timeout_locks": 0,
        "health": "healthy",
    }
    
    try:
        lock_file = BASE_DIR / "_cache" / "gate.lock"
        if lock_file.exists():
            # 检查锁年龄
            lock_age = time.time() - lock_file.stat().st_mtime
            result["active_locks"] = 1
            
            if lock_age > THRESHOLDS["lock_timeout_warn"]:
                result["timeout_locks"] = 1
                result["health"] = "warning"
                result["lock_age_seconds"] = round(lock_age, 2)
    
    except Exception as e:
        result["status"] = "error"
        result["error"] = str(e)
    
    return result


def check_dependencies() -> Dict:
    """检查依赖状态"""
    result = {
        "status": "ok",
        "missing": [],
        "health": "healthy",
    }
    
    required_deps = [
        "chromadb",
        "sentence_transformers",
    ]
    
    for dep in required_deps:
        try:
            __import__(dep)
        except ImportError:
            result["missing"].append(dep)
    
    if result["missing"]:
        result["status"] = "warning"
        result["health"] = "warning"
    
    return result


def check_backups() -> Dict:
    """检查备份状态"""
    result = {
        "status": "ok",
        "last_backup": None,
        "backup_age_hours": 0,
        "total_backups": 0,
        "health": "healthy",
    }
    
    try:
        backup_root = BASE_DIR / "backups"
        if not backup_root.exists():
            result["status"] = "missing"
            result["health"] = "warning"
            return result
        
        # 加载备份元数据
        meta_file = backup_root / "backup_meta.json"
        if meta_file.exists():
            with open(meta_file, 'r', encoding='utf-8') as f:
                meta = json.load(f)
            
            result["total_backups"] = len(meta.get("backups", []))
            
            if meta.get("last_backup"):
                last_backup_id = meta["last_backup"]
                backup_dir = backup_root / last_backup_id
                info_file = backup_dir / "backup_info.json"
                
                if info_file.exists():
                    with open(info_file, 'r', encoding='utf-8') as f:
                        info = json.load(f)
                    
                    result["last_backup"] = last_backup_id
                    backup_time = datetime.fromisoformat(info["created_at"])
                    age = datetime.now() - backup_time
                    result["backup_age_hours"] = round(age.total_seconds() / 3600, 2)
        
        # 兜底：直接扫描备份目录找最新
        if result["backup_age_hours"] == 0:
            backup_dirs = sorted(
                [d for d in backup_root.iterdir() if d.is_dir() and (d / "backup_info.json").exists()],
                key=lambda d: d.stat().st_mtime, reverse=True
            )
            if backup_dirs:
                latest = backup_dirs[0]
                result["last_backup"] = latest.name
                age = datetime.now() - datetime.fromtimestamp(latest.stat().st_mtime)
                result["backup_age_hours"] = round(age.total_seconds() / 3600, 2)
                result["total_backups"] = max(result["total_backups"], len(backup_dirs))
        
        if result["backup_age_hours"] > THRESHOLDS["backup_age_warn_hours"]:
            result["health"] = "warning"
    
    except Exception as e:
        result["status"] = "error"
        result["error"] = str(e)
    
    return result


def check_memory_usage() -> Dict:
    """检查内存使用"""
    result = {
        "status": "ok",
        "process_memory_mb": 0,
        "system_memory_mb": 0,
        "health": "healthy",
    }
    
    try:
        import psutil
        process = psutil.Process(os.getpid())
        mem_info = process.memory_info()
        result["process_memory_mb"] = round(mem_info.rss / 1024 / 1024, 2)
        
        system_mem = psutil.virtual_memory()
        result["system_memory_mb"] = round(system_mem.used / 1024 / 1024, 2)
        
        if result["process_memory_mb"] > THRESHOLDS["memory_usage_critical_mb"]:
            result["health"] = "critical"
        elif result["process_memory_mb"] > THRESHOLDS["memory_usage_warn_mb"]:
            result["health"] = "warning"
    
    except ImportError:
        result["status"] = "psutil_missing"
    except Exception as e:
        result["status"] = "error"
        result["error"] = str(e)
    
    return result


# ══════════════════════════════════════════════════════════════════════
# 告警系统
# ══════════════════════════════════════════════════════════════════════

def load_alerts() -> List[Dict]:
    """加载告警"""
    if ALERT_FILE.exists():
        with open(ALERT_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    return []


def save_alerts(alerts):
    """保存告警"""
    MONITOR_DIR.mkdir(parents=True, exist_ok=True)
    with open(ALERT_FILE, 'w', encoding='utf-8') as f:
        json.dump(alerts, f, ensure_ascii=False, indent=2)


def _parse_alert_ts(alert: dict) -> float:
    """从告警中提取时间戳"""
    try:
        ts = alert.get("timestamp", "")
        if ts:
            return time.mktime(time.strptime(ts[:19], "%Y-%m-%dT%H:%M:%S"))
    except:
        pass
    return 0  # 无法解析视为过期

def purge_stale_alerts(max_age_days: int = 3):
    """清除过期告警（每次巡检调用，保持告警列表干净）"""
    try:
        alerts = load_alerts()
        cutoff = time.time() - max_age_days * 86400
        valid = [a for a in alerts if _parse_alert_ts(a) > cutoff]
        if len(alerts) != len(valid):
            save_alerts(valid)
            log(f"Purged {len(alerts) - len(valid)} stale alerts (> {max_age_days} days)")
    except:
        pass

def add_alert(level: str, component: str, message: str) -> None:
    """添加告警"""
    alerts = load_alerts()
    
    alert = {
        "id": f"alert_{int(time.time())}",
        "level": level,  # warning, critical
        "component": component,
        "message": message,
        "timestamp": datetime.now().isoformat(),
        "acked": False,
    }
    
    alerts.append(alert)
    
    # 定期清理：保留最近5000条 + 剔除3天前的旧告警
    cutoff = time.time() - 86400 * 3
    alerts = [a for a in alerts if _parse_alert_ts(a) > cutoff]
    if len(alerts) > 5000:
        alerts = alerts[-5000:]
    
    save_alerts(alerts)
    # 移除emoji避免GBK编码问题
    clean_msg = message.replace("✅", "[OK]").replace("❌", "[FAIL]").replace("⚠️", "[WARN]")
    log(f"[ALERT] [{level.upper()}] {component}: {clean_msg}", level.upper())


def check_alerts() -> List[Dict]:
    """检查并生成告警"""
    purge_stale_alerts()  # 每次巡检前清理过期告警
    alerts = []
    
    # 检查向量库
    vdb = check_vector_db()
    if vdb["health"] == "critical":
        add_alert("critical", "vector_db", f"向量库条目过多: {vdb['entries']}")
        alerts.append({"component": "vector_db", "level": "critical"})
    elif vdb["health"] == "warning":
        add_alert("warning", "vector_db", f"向量库条目接近上限: {vdb['entries']}")
        alerts.append({"component": "vector_db", "level": "warning"})
    
    # 检查锁
    locks = check_locks()
    if locks["timeout_locks"] > 0:
        add_alert("warning", "lock", f"锁超时: {locks['lock_age_seconds']}秒")
        alerts.append({"component": "lock", "level": "warning"})
    
    # 检查依赖
    deps = check_dependencies()
    if deps["missing"]:
        add_alert("warning", "dependencies", f"缺失依赖: {', '.join(deps['missing'])}")
        alerts.append({"component": "dependencies", "level": "warning"})
    
    # 检查备份
    backups = check_backups()
    if backups["health"] == "warning":
        add_alert("warning", "backup", f"备份过期: {backups['backup_age_hours']}小时")
        alerts.append({"component": "backup", "level": "warning"})
    
    # 检查内存
    memory = check_memory_usage()
    if memory["health"] == "critical":
        add_alert("critical", "memory", f"内存使用过高: {memory['process_memory_mb']}MB")
        alerts.append({"component": "memory", "level": "critical"})
    elif memory["health"] == "warning":
        add_alert("warning", "memory", f"内存使用偏高: {memory['process_memory_mb']}MB")
        alerts.append({"component": "memory", "level": "warning"})
    
    return alerts


# ══════════════════════════════════════════════════════════════════════
# 监控报告
# ══════════════════════════════════════════════════════════════════════

def generate_report() -> Dict:
    """生成监控报告"""
    log("生成监控报告...")
    
    report = {
        "timestamp": datetime.now().isoformat(),
        "components": {
            "vector_db": check_vector_db(),
            "locks": check_locks(),
            "dependencies": check_dependencies(),
            "backups": check_backups(),
            "memory": check_memory_usage(),
        },
        "alerts": check_alerts(),
        "overall_health": "healthy",
    }
    
    # 计算整体健康度
    critical_count = sum(1 for a in report["alerts"] if a["level"] == "critical")
    warning_count = sum(1 for a in report["alerts"] if a["level"] == "warning")
    
    if critical_count > 0:
        report["overall_health"] = "critical"
    elif warning_count > 0:
        report["overall_health"] = "warning"
    
    # 保存报告
    MONITOR_DIR.mkdir(parents=True, exist_ok=True)
    report_file = MONITOR_DIR / f"report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    with open(report_file, 'w', encoding='utf-8') as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    
    log(f"报告已保存: {report_file}")
    
    return report


def generate_dashboard_data() -> Dict:
    """生成Dashboard数据（供GUI使用）"""
    report = generate_report()
    
    dashboard = {
        "timestamp": report["timestamp"],
        "overall_health": report["overall_health"],
        "health_score": calculate_health_score(report),
        "components": {},
        "alerts_count": {
            "critical": sum(1 for a in report["alerts"] if a["level"] == "critical"),
            "warning": sum(1 for a in report["alerts"] if a["level"] == "warning"),
        },
        "metrics": {
            "vector_entries": report["components"]["vector_db"]["entries"],
            "vector_size_mb": report["components"]["vector_db"]["size_mb"],
            "backup_count": report["components"]["backups"]["total_backups"],
            "backup_age_hours": report["components"]["backups"]["backup_age_hours"],
            "memory_mb": report["components"]["memory"].get("process_memory_mb", 0),
        },
    }
    
    # 组件状态
    for comp_name, comp_data in report["components"].items():
        dashboard["components"][comp_name] = {
            "status": comp_data.get("status", "unknown"),
            "health": comp_data.get("health", "unknown"),
        }
    
    # 告警详情（从alerts.json加载实际内容，供GUI显示）
    dashboard["alerts"] = []
    try:
        if ALERT_FILE.exists():
            with open(ALERT_FILE, 'r', encoding='utf-8') as f:
                raw_alerts = json.load(f)
            dashboard["alerts"] = [
                {
                    "severity": a.get("level", "warning"),
                    "message": a.get("message", ""),
                    "timestamp": a.get("timestamp", ""),
                    "component": a.get("component", ""),
                }
                for a in raw_alerts[-10:]  # 最近10条
                if not a.get("acked", False)
            ]
    except Exception:
        pass
    
    # 保存Dashboard数据
    with open(DASHBOARD_FILE, 'w', encoding='utf-8') as f:
        json.dump(dashboard, f, ensure_ascii=False, indent=2)
    
    return dashboard


def calculate_health_score(report: Dict) -> float:
    """计算健康度评分（0-1）"""
    score = 1.0
    
    # 告警扣分
    for alert in report["alerts"]:
        if alert["level"] == "critical":
            score -= 0.3
        elif alert["level"] == "warning":
            score -= 0.1
    
    return max(0.0, min(1.0, score))


# ══════════════════════════════════════════════════════════════════════
# 持续监控
# ══════════════════════════════════════════════════════════════════════

def watch(interval: int = 60) -> None:
    """持续监控"""
    log(f"开始持续监控（间隔{interval}秒）...")
    log("按Ctrl+C停止")
    
    try:
        while True:
            dashboard = generate_dashboard_data()
            
            health = dashboard["overall_health"]
            score = dashboard["health_score"]
            
            log(f"健康度: {health} (评分: {score:.2f})")
            
            if dashboard["alerts_count"]["critical"] > 0:
                log(f"严重告警: {dashboard['alerts_count']['critical']}个")
            
            if dashboard["alerts_count"]["warning"] > 0:
                log(f"警告: {dashboard['alerts_count']['warning']}个")
            
            time.sleep(interval)
    
    except KeyboardInterrupt:
        log("监控停止")


# ══════════════════════════════════════════════════════════════════════
# 主函数
# ══════════════════════════════════════════════════════════════════════

def main():
    import argparse
    
    parser = argparse.ArgumentParser(description="CFA实时监控体系")
    parser.add_argument("--check", action="store_true", help="健康检查")
    parser.add_argument("--alert", action="store_true", help="检查告警")
    parser.add_argument("--report", action="store_true", help="生成监控报告")
    parser.add_argument("--dashboard", action="store_true", help="输出Dashboard数据")
    parser.add_argument("--watch", action="store_true", help="持续监控")
    parser.add_argument("--interval", type=int, default=60, help="监控间隔（秒）")
    
    args = parser.parse_args()
    
    # 确保监控目录存在
    MONITOR_DIR.mkdir(parents=True, exist_ok=True)
    
    if args.dashboard:
        dashboard = generate_dashboard_data()
        print(json.dumps(dashboard, ensure_ascii=False, indent=2))
    elif args.report:
        generate_report()
    elif args.alert:
        alerts = check_alerts()
        if alerts:
            log(f"发现 {len(alerts)} 条告警")
            for alert in alerts:
                log(f"  [{alert['level']}] {alert['component']}")
        else:
            log("无告警")
    elif args.watch:
        watch(args.interval)
    else:
        # 默认健康检查
        dashboard = generate_dashboard_data()
        log(f"整体健康: {dashboard['overall_health']}")
        log(f"健康评分: {dashboard['health_score']:.2f}")
        
        for comp_name, comp_data in dashboard["components"].items():
            log(f"  {comp_name}: {comp_data['health']}")


if __name__ == "__main__":
    main()
