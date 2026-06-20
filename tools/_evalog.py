#!/usr/bin/env python3
# encoding: utf-8
"""
_evalog.py — 盘古每日进化日志生成器

自动收集当日系统数据，生成进化日志到 _cache/evolution_log_YYYY-MM-DD.md
可通过 Agent API 触发或定时自动运行。
"""
import json, time, os
from pathlib import Path
from datetime import datetime

BASE = Path(__file__).resolve().parent.parent
CACHE = BASE / "_cache"
EVO_DIR = BASE / "knowledge_base" / "evolution"
EVO_DIR.mkdir(parents=True, exist_ok=True)

def generate(today=None):
    """生成今日进化日志"""
    if today is None:
        today = datetime.now().strftime("%Y-%m-%d")
    now = datetime.now()
    lines = []
    lines.append(f"# 盘古每日进化日志 - {today}")
    lines.append("")
    lines.append(f"> 自动生成于 {now.strftime('%Y-%m-%d %H:%M')}")
    lines.append("")

    # 1. 系统操作统计
    try:
        audit = CACHE / "write_intent_audit.log"
        if audit.exists():
            with open(audit, "r", encoding="utf-8") as f:
                entries = [json.loads(l) for l in f if l.strip()]
            cutoff = now.timestamp() - 86400
            today_entries = [e for e in entries if e.get("ts", 0) > cutoff]
            ops = {}
            for e in today_entries:
                op = e.get("operation", e.get("op", "unknown"))
                ops[op] = ops.get(op, 0) + 1
            lines.append("## 系统操作统计")
            for op, count in sorted(ops.items(), key=lambda x: -x[1]):
                lines.append(f"- {op}: {count}次")
            lines.append(f"- 总计: {len(today_entries)}条审计记录")
            lines.append("")
    except Exception as e:
        lines.append(f"## 系统操作统计 (获取失败: {e})")
        lines.append("")

    # 2. 基线学习状态
    try:
        bl = CACHE / "baseline_learning.json"
        if bl.exists():
            b = json.loads(bl.read_text(encoding="utf-8"))
            lines.append("## 基线学习")
            status_text = "学习中" if b.get("learning") else "已完成"
            lines.append(f"- 状态: {status_text}")
            lines.append(f"- 样本数: {b.get('total_samples', 0)}")
            if b.get("learning_start"):
                elapsed = (time.time() - b["learning_start"]) / 3600
                lines.append(f"- 累计时长: {elapsed:.1f}h")
            if b.get("extended_count", 0) > 0:
                lines.append(f"- 学习延期次数: {b['extended_count']}")
            lines.append("")
    except Exception:
        pass

    # 3. 安全告警
    try:
        import urllib.request
        resp = urllib.request.urlopen("http://localhost:8899/api/agent/alert-history", timeout=5)
        alerts = json.loads(resp.read()).get("alerts", [])
        cutoff = now.timestamp() - 86400
        today_alerts = [a for a in alerts if a.get("_ts", 0) > cutoff]
        lines.append("## 安全告警")
        if today_alerts:
            lines.append(f"- 今日告警: {len(today_alerts)}条")
            types = {}
            for a in today_alerts:
                t = a.get("type", "unknown")
                types[t] = types.get(t, 0) + 1
            for t, c in sorted(types.items(), key=lambda x: -x[1]):
                lines.append(f"  - {t}: {c}条")
        else:
            lines.append("- 今日无告警")
        lines.append("")
    except Exception:
        lines.append("- (暂未连接Agent)")
        lines.append("")

    # 4. 知识资产
    try:
        kb = BASE / "knowledge_base"
        today_files = []
        for f in kb.rglob("*.md"):
            try:
                mtime = datetime.fromtimestamp(f.stat().st_mtime)
                if mtime.strftime("%Y-%m-%d") == today:
                    today_files.append(f.relative_to(kb))
            except Exception:
                pass
        lines.append("## 知识资产")
        lines.append(f"- 今日新增/修改: {len(today_files)}个文件")
        lines.append(f"- 知识库总计: {sum(1 for _ in kb.rglob('*.md'))}个文件")
        if today_files:
            lines.append("- 今日文件列表:")
            for f in today_files[:10]:
                lines.append(f"  - {f}")
            if len(today_files) > 10:
                lines.append(f"  - ...及其他{len(today_files)-10}个")
        lines.append("")
    except Exception:
        pass

    # 5. 运行时状态快照 + 自我反思
    try:
        import urllib.request
        resp = urllib.request.urlopen("http://localhost:8899/api/agent/status", timeout=5)
        agent = json.loads(resp.read())
        lines.append("## 运行时状态")
        lines.append(f"- 运行时长: {agent.get('uptime', 0)/3600:.1f}h")
        perf = agent.get("performance", {}).get("current", {})
        lines.append(f"- CPU: {perf.get('cpu_percent', 'N/A')}%  内存: {perf.get('mem_mb', 'N/A')}MB")
        lines.append(f"- 风暴策略: {agent.get('storm_policy', {}).get('effective', 'N/A')}")
        lines.append("")

        # 自我反思
        lines.append("## 盘古自我反思")
        starts = ops.get("agent_start", 0) if 'ops' in dir() else 0
        crashes = ops.get("process_crashed", 0) if 'ops' in dir() else 0
        alert_count = len(today_alerts) if 'today_alerts' in dir() else 0
        k_delta = len(today_files) if 'today_files' in dir() else 0

        if starts > 3:
            lines.append(f"- 今日重启{starts}次（开发调试中）。")
        else:
            lines.append(f"- 系统稳定，重启{starts}次。")

        if crashes > 0:
            lines.append(f"- 子进程崩溃{crashes}次并自动恢复，自愈生效。")

        if alert_count > 10:
            lines.append(f"- 安全告警{alert_count}条，需审查高频告警是否有误报。")
        elif alert_count > 0:
            lines.append(f"- 安全告警{alert_count}条，正常范围。")
        else:
            lines.append("- 今日无安全告警。")

        if k_delta > 0:
            lines.append(f"- 知识库新增/修改{k_delta}个文件。")
        else:
            lines.append("- 知识库今日无变化。")

        if 'b' in dir() and isinstance(b, dict):
            if b.get("learning"):
                elapsed = (time.time() - b.get("learning_start", time.time())) / 3600
                lines.append(f"- 基线学习中（{elapsed:.1f}h/72h），{b.get('total_samples',0)}样本。")
            else:
                lines.append(f"- 基线已完成，{b.get('total_samples',0)}样本，行为指纹已建立。")
        lines.append("")
    except Exception:
        pass

    # 存储到子知识库
    out = EVO_DIR / f"evolution_{today}.md"
    content = "\n".join(lines)
    out.write_text(content, encoding="utf-8")
    return str(out)

if __name__ == "__main__":
    path = generate()
    print(f"进化日志已生成: {path}")
    print(open(path, encoding="utf-8").read()[:500])
