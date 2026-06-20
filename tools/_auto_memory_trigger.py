# -*- coding: utf-8 -*-
"""
_auto_memory_trigger.py — 对话结束时自动记忆触发器
===================================================
功能：
1. 检测对话产出（结论/决策/教训）
2. 自动执行fcg_consolidate(text)
3. 根据评分写入对应文件
4. 生成审计日志（时间/内容/评分）

用法:
  python _auto_memory_trigger.py --analyze "对话内容"
  python _auto_memory_trigger.py --audit  # 查看审计日志
"""

import sys
sys.stdout.reconfigure(encoding='utf-8')

import json
import re
from pathlib import Path
from datetime import datetime

MEMORY_DIR = Path("d:/workspace/_memory_")
sys.path.insert(0, str(MEMORY_DIR / "tools"))

from _fcg_gate import fcg_fix, fcg_consolidate, fcg_generalize

# ═══ CFA 并发控制 ═══
from _cfa_lock import create_lock_manager
_lock_manager = create_lock_manager(MEMORY_DIR)

AUDIT_LOG = MEMORY_DIR / "_cache" / "auto_memory_audit.json"

# 对话产出检测模式
CONCLUSION_PATTERNS = [
    r'结论[：:]',
    r'根因[：:]',
    r'修复[方案]?',
    r'决策[：:]',
    r'教训[：:]',
    r'改为[：:]',
    r'修改[为]?',
    r'解决[方案]?',
    r'架构[设计]?',
    r'重构[方案]?',
    r'优化[方案]?',
    r'规则[：:]',
    r'流程[：:]',
    r'协议[：:]',
    r'配置[：:]',
    r'命令[：:]',
    r'路径[：:]',
    r'端口[：:]',
]

DECISION_PATTERNS = [
    r'决定[采用]?',
    r'选择[使用]?',
    r'确认[采用]?',
    r'同意[采用]?',
    r'禁止[使用]?',
    r'禁用[功能]?',
    r'必须[执行]?',
    r'优先[处理]?',
    r'跳过[步骤]?',
]

LESSON_PATTERNS = [
    r'不要[再]?',
    r'避免[出现]?',
    r'注意[事项]?',
    r'警告[：:]',
    r'铁律[：:]',
    r'禁止[操作]?',
    r'不能[直接]?',
    r'无法[访问]?',
    r'失败[原因]?',
    r'报错[原因]?',
]


def detect_conversation_output(text: str) -> dict:
    """检测对话产出类型"""
    results = {
        "conclusions": [],
        "decisions": [],
        "lessons": [],
    }
    
    lines = text.split('\n')
    for line in lines:
        line = line.strip()
        if len(line) < 10:
            continue
            
        # 检测结论
        if any(re.search(p, line) for p in CONCLUSION_PATTERNS):
            results["conclusions"].append(line)
            
        # 检测决策
        if any(re.search(p, line) for p in DECISION_PATTERNS):
            results["decisions"].append(line)
            
        # 检测教训
        if any(re.search(p, line) for p in LESSON_PATTERNS):
            results["lessons"].append(line)
    
    return results


def process_output(text: str, output_type: str) -> dict:
    """处理单条对话产出，执行FCG流程"""
    # Fix: 清洗
    fixed = fcg_fix(text)
    
    # Consolidate: 评分+分类
    target, formatted, score, level = fcg_consolidate(fixed)
    
    # 生成审计记录
    audit = {
        "timestamp": datetime.now().isoformat(),
        "type": output_type,
        "original": text[:200],
        "fixed": fixed[:200],
        "target": target,
        "score": score,
        "level": level,
        "formatted": formatted[:100] if formatted else None,
    }
    
    # 如果质量足够，写入文件
    if target and level != "DISCARD":
        audit["action"] = "written"
        
        # 写入文件（使用安全追加防止并发冲突）
        target_path = MEMORY_DIR / target if not Path(target).is_absolute() else Path(target)
        if target_path.exists():
            content = target_path.read_text(encoding='utf-8')
            # 避免重复写入
            if formatted and formatted.strip()[:50] not in content:
                # 使用append_safe防止交错写入（红色级，优先级7）
                if _lock_manager.append_safe(target_path, '\n' + formatted, timeout=10.0):
                    audit["write_status"] = "success"
                else:
                    audit["write_status"] = "lock_timeout"
            else:
                audit["write_status"] = "duplicate_skipped"
        else:
            audit["write_status"] = f"file_not_found:{target}"
        
        # Generalize: 更新索引（仅L1）
        if level == "L1":
            fcg_generalize(fixed, target, level)
            audit["generalize"] = True
    else:
        audit["action"] = "discarded"
        audit["reason"] = f"score_too_low:{score}"
    
    return audit


def analyze_conversation(text: str) -> list:
    """分析对话并自动记忆"""
    print("[AUTO_MEMORY] 开始分析对话产出")
    
    # 1. 检测产出
    outputs = detect_conversation_output(text)
    total = len(outputs["conclusions"]) + len(outputs["decisions"]) + len(outputs["lessons"])
    print(f"[OK] 检测到{total}条产出（结论:{len(outputs['conclusions'])} 决策:{len(outputs['decisions'])} 教训:{len(outputs['lessons'])}）")
    
    # 2. 处理每条产出
    audits = []
    for item in outputs["conclusions"]:
        audit = process_output(item, "conclusion")
        audits.append(audit)
        print(f"  [结论] 评分:{audit['score']:.2f} 级别:{audit['level']} → {audit['action']}")
    
    for item in outputs["decisions"]:
        audit = process_output(item, "decision")
        audits.append(audit)
        print(f"  [决策] 评分:{audit['score']:.2f} 级别:{audit['level']} → {audit['action']}")
    
    for item in outputs["lessons"]:
        audit = process_output(item, "lesson")
        audits.append(audit)
        print(f"  [教训] 评分:{audit['score']:.2f} 级别:{audit['level']} → {audit['action']}")
    
    # 3. 写入审计日志
    existing = []
    if AUDIT_LOG.exists():
        try:
            existing = json.loads(AUDIT_LOG.read_text(encoding='utf-8'))
        except:
            pass
    
    existing.extend(audits)
    # 只保留最近100条
    existing = existing[-100:]
    AUDIT_LOG.write_text(json.dumps(existing, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f"[OK] 审计日志: {AUDIT_LOG}")
    print(f"[AUTO_MEMORY] 完成（处理{len(audits)}条）")
    
    return audits


def show_audit_log():
    """查看审计日志"""
    if not AUDIT_LOG.exists():
        print("[WARN] 审计日志不存在")
        return
    
    audits = json.loads(AUDIT_LOG.read_text(encoding='utf-8'))
    print(f"[AUDIT] 共{len(audits)}条自动记忆记录\n")
    
    for audit in audits[-10:]:  # 最近10条
        ts = audit.get('timestamp', '?')[:19]
        typ = audit.get('type', '?')
        score = audit.get('score', 0)
        level = audit.get('level', '?')
        action = audit.get('action', '?')
        original = audit.get('original', '?')[:80]
        
        print(f"[{ts}] {typ.upper()} 评分:{score:.2f} 级别:{level} → {action}")
        print(f"  内容: {original}")
        print()


if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description='自动记忆触发器')
    parser.add_argument('--analyze', type=str, help='分析对话内容')
    parser.add_argument('--audit', action='store_true', help='查看审计日志')
    args = parser.parse_args()
    
    if args.analyze:
        analyze_conversation(args.analyze)
    elif args.audit:
        show_audit_log()
    else:
        parser.print_help()
