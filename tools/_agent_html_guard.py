#!/usr/bin/env python3
"""
_agent_html_guard.py — 盘古控制台自愈守护
===========================================
每次闸门巡检时检查 agent.html 健康状态，发现损坏自动从 golden copy 恢复。
防守策略：不防坏，坏了秒修。
"""
import os, re, shutil, time
from pathlib import Path
from typing import Optional

BASE = Path(__file__).resolve().parent.parent
AGENT_HTML = BASE / "tools" / "dist" / "gui" / "agent.html"
GOLDEN_DIR = BASE / "_cache" / "gui_snapshot"
GOLDEN_FILE = GOLDEN_DIR / "agent.html.golden"


def _count_script_blocks(content: str) -> tuple:
    """Count actual HTML <script> blocks, ignoring <script> text inside JS code/regexes"""
    starts = 0
    ends = 0
    in_script = False
    i = 0
    while i < len(content) - 6:
        if not in_script:
            if (content[i:i+7] == '<script' 
                and (i+7 >= len(content) or content[i+7] in ('>', ' ', '\t', '\n', '\r'))):
                starts += 1
                in_script = True
                i += 7
                continue
        else:
            if content[i:i+9] == '</script>':
                ends += 1
                in_script = False
                i += 9
                continue
        i += 1
    return starts, ends


def _count_functions(content: str) -> int:
    """Count unique function definitions"""
    funcs = re.findall(r'(?:async\s+)?function\s+(\w+)', content)
    return len(set(funcs))


def _has_critical_elements(content: str) -> bool:
    """Check for critical structural elements"""
    checks = [
        '<!DOCTYPE html>' in content,
        '</html>' in content,
        '</body>' in content,
        'loadCurrentTab' in content,
        'loadAll' in content,
        'loadEnforcement' in content,
        '</script>' in content,
    ]
    return all(checks)


def check_health(content: Optional[str] = None) -> dict:
    """检查 agent.html 是否完好。支持传入 content 字符串（供预检调用），不传则从文件读取"""
    if content is None:
        if not AGENT_HTML.exists():
            return {"ok": False, "reason": "agent.html 不存在"}
        try:
            content = AGENT_HTML.read_text(encoding="utf-8")
        except Exception as e:
            return {"ok": False, "reason": f"不可读: {e}"}
    
    issues = []
    
    # 1. Script block balance
    starts, ends = _count_script_blocks(content)
    if starts != ends:
        issues.append(f"script标签不平衡: {starts}起/{ends}收")
    
    # 2. Function count (should be 70-85)
    func_count = _count_functions(content)
    if func_count < 15:
        issues.append(f"函数数量异常: {func_count} (正常≥60)")
    if func_count > 120:
        issues.append(f"函数爆炸: {func_count} (正常≤120)")
    
    # 3. Critical elements
    if not _has_critical_elements(content):
        issues.append("缺少关键元素 (DOCTYPE/html/body/loadCurrentTab/loadAll/loadEnforcement)")
    
    # 4. Broken approval tag
    if '<script src="/approval-notify.js?v=5">' in content and '"></script>' not in content.split('approval-notify')[1][:100]:
        issues.append("审批脚本标签未自闭合")
    
    # 5. Orphan html+= in global scope
    orphan = False
    lines = content.split('\n')
    brace_depth = 0
    for line in lines:
        brace_depth += line.count('{') - line.count('}')
        s = line.strip()
        if s.startswith('html +=') and brace_depth <= 0 and 'function' not in line:
            orphan = True
            break
    if orphan:
        issues.append("发现孤儿代码 (html+=在全局作用域)")
    
    # 6. UTF-8 check
    try:
        content.encode('utf-8')
    except:
        issues.append("UTF-8编码损坏")
    
    ok = len(issues) == 0
    return {
        "ok": ok,
        "issues": issues,
        "func_count": func_count,
        "script_blocks": f"{starts}/{ends}",
        "size": len(content),
    }


def create_golden():
    """创建或更新黄金副本"""
    if not AGENT_HTML.exists():
        return False
    
    content = AGENT_HTML.read_text(encoding="utf-8")
    health = check_health()
    
    if not health["ok"]:
        return False  # 不保存损坏的副本
    
    GOLDEN_DIR.mkdir(parents=True, exist_ok=True)
    GOLDEN_FILE.write_text(content, encoding="utf-8")
    
    # Also timestamp it
    ts = time.strftime("%Y%m%d_%H%M%S")
    stamp = GOLDEN_DIR / f"agent.html.{ts}"
    stamp.write_text(content, encoding="utf-8")
    
    # Keep only last 5 timestamped copies
    stamps = sorted(GOLDEN_DIR.glob("agent.html.20*"))
    for old in stamps[:-5]:
        old.unlink()
    
    return True


def _feature_fingerprint(content: str) -> dict:
    """提取文件特征指纹，用于恢复前后的功能等价验证"""
_last_restore_event = None  # 最后一次恢复事件记录，供Pangu查询


def get_last_restore_event() -> dict:
    """返回最后一次恢复事件详情，供 enforcement status API 暴露给Pangu"""
    global _last_restore_event
    return _last_restore_event or {"restored": False, "reason": "无恢复事件"}


def _write_audit(operation: str, data: dict):
    """容错写入 WriteIntent 审计日志"""
    try:
        from _write_intent import write_intent
        return write_intent(operation, "auto_guard", data)
    except Exception:
        pass
    return None


def _feature_fingerprint(content: str) -> dict:
    """提取文件特征指纹，用于恢复前后的功能等价验证"""
    funcs = _count_functions(content)
    script_starts, script_ends = _count_script_blocks(content)
    return {
        "func_count": funcs,
        "script_blocks": f"{script_starts}/{script_ends}",
        "size": len(content),
        "has_loadRTSStatus": "loadRTSStatus" in content,
        "has_loadDualSignals": "loadDualSignals" in content,
        "has_toggleRTS": "toggleRTS" in content,
    }


def _golden_fresh() -> bool:
    """检查黄金副本是否在6小时保鲜期内"""
    if not GOLDEN_FILE.exists():
        return False
    age = time.time() - GOLDEN_FILE.stat().st_mtime
    return age < 21600  # 6小时


def restore_from_golden() -> dict:
    """从黄金副本恢复 agent.html"""
    global _last_restore_event
    
    if not GOLDEN_FILE.exists():
        _write_audit("auto_restore_skipped", {"reason": "无黄金副本可用", "level": "WARNING"})
        return {"ok": False, "reason": "无黄金副本可用"}
    
    # 保鲜检查：黄金副本超过6小时不执行自动恢复
    if not _golden_fresh():
        reason = "黄金副本已过期(>6h)，跳过自动恢复"
        _last_restore_event = {"restored": False, "reason": reason, "ts": time.time(), "level": "INFO"}
        _write_audit("auto_restore_skipped", _last_restore_event)
        return {"ok": False, "reason": reason}
    
    try:
        golden = GOLDEN_FILE.read_text(encoding="utf-8")
        
        # Verify golden is healthy
        starts, ends = _count_script_blocks(golden)
        if starts != ends:
            _write_audit("auto_restore_error", {
                "reason": "黄金副本本身损坏", "level": "CRITICAL",
            })
            return {"ok": False, "reason": "黄金副本本身损坏"}
        
        # 恢复前记录当前文件指纹
        current_fp = None
        current_funcs = 0
        if AGENT_HTML.exists():
            current = AGENT_HTML.read_text(encoding="utf-8")
            current_fp = _feature_fingerprint(current)
            current_funcs = current_fp["func_count"]
        
        # Backup current (even if corrupted)
        if AGENT_HTML.exists():
            bak = AGENT_HTML.with_suffix(".html.bak.auto_restore")
            shutil.copy2(AGENT_HTML, bak)
        
        # Restore
        AGENT_HTML.write_text(golden, encoding="utf-8")
        
        # Verify restore
        verify = AGENT_HTML.read_text(encoding="utf-8")
        if 'loadAll' not in verify or '</html>' not in verify:
            _last_restore_event = {"restored": False, "reason": "恢复后基本结构校验失败", "ts": time.time()}
            return {"ok": False, "reason": "恢复后基本结构校验失败"}
        
        # 功能等价验证：恢复后函数数不得低于恢复前
        if current_fp:
            restored_fp = _feature_fingerprint(verify)
            if restored_fp["func_count"] < current_fp["func_count"]:
                detail = (f"恢复后函数数下降: {current_fp['func_count']}→{restored_fp['func_count']}，"
                         f"黄金副本可能过时，已回滚到备份")
                _last_restore_event = {
                    "restored": False, "action": "rollback",
                    "prev_funcs": current_fp["func_count"],
                    "golden_funcs": restored_fp["func_count"],
                    "reason": detail, "ts": time.time(),
                    "level": "WARNING",
                }
                _write_audit("auto_restore_blocked", _last_restore_event)
                # 回滚到备份
                bak = AGENT_HTML.with_suffix(".html.bak.auto_restore")
                if bak.exists():
                    shutil.copy2(bak, AGENT_HTML)
                    return {"ok": False, "reason": detail}
                return {"ok": False, "reason": detail + "，无备份可回滚"}
        
        # 恢复成功，记录事件
        restored_funcs = restored_fp["func_count"] if current_fp else 0
        _last_restore_event = {
            "restored": True, "action": "restored_from_golden",
            "prev_funcs": current_funcs,
            "restored_funcs": restored_funcs,
            "ts": time.time(),
            "level": "WARNING",
        }
        _write_audit("auto_restore_executed", _last_restore_event)
        
        return {"ok": True, "action": "restored from golden copy",
                "prev_funcs": current_funcs, "restored_funcs": restored_funcs}
        
    except Exception as e:
        _last_restore_event = {"restored": False, "reason": str(e), "ts": time.time(), "level": "CRITICAL"}
        _write_audit("auto_restore_error", _last_restore_event)
        return {"ok": False, "reason": str(e)}


_last_guard_log = 0.0  # 防刷：pass结果至少间隔5分钟

def auto_guard() -> dict:
    """自愈守护：检查 → 损坏则恢复"""
    global _last_guard_log
    health = check_health()
    
    if health["ok"]:
        # Healthy - update golden copy periodically
        golden_age = 0
        golden_updated = False
        if GOLDEN_FILE.exists():
            golden_age = time.time() - GOLDEN_FILE.stat().st_mtime
        if golden_age > 3600:  # Update golden every hour
            create_golden()
            golden_updated = True
        
        # 防刷：pass结果最多5分钟写一次盘古自省日志
        now = time.time()
        if golden_updated or (now - _last_guard_log > 300):
            _last_guard_log = now
            detail = "agent.html健康，黄金副本%s" % ("已更新" if golden_updated else "正常")
            _write_audit("auto_guard_pass", {
                "detail": detail, "golden_age_h": round(golden_age / 3600, 1),
                "level": "INFO",
            })
        
        return {"action": "pass", "health": health}
    
    # Corrupted - restore
    result = restore_from_golden()
    action = "restored" if result.get("ok") else "failed"
    _write_audit("auto_guard_%s" % action, {
        "health_issues": health.get("issues", []),
        "restore_result": result.get("action", result.get("reason", "?")),
        "ok": result.get("ok", False),
        "level": "CRITICAL" if action == "failed" else "WARNING",
    })
    return {
        "action": action,
        "health": health,
        "restore_result": result,
    }


if __name__ == "__main__":
    import json
    print("=== agent.html health ===")
    health = check_health()
    print(json.dumps(health, ensure_ascii=False, indent=2))
    
    if not health["ok"]:
        print("\n⚠️ 损坏，尝试恢复...")
        result = auto_guard()
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print("\n✅ 正常，创建黄金副本...")
        create_golden()
        print("黄金副本已保存")
