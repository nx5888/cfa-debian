#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
_hot_cache_loader.py — 热缓存自动加载器
======================================

功能：
1. 启动时自动加载高价值内容到 HOT_CACHE.md
2. 每周清理过期条目
3. 支持手动刷新

加载来源：
- MEMORY_CORE.md（最近决策）
- MEMORY_LEARNINGS.md（最近踩坑）
- TASK.md（活跃任务）
- watchdog_log.md（元监控告警）
- 现有 HOT_CACHE.md L2 条目

用法：
  python _hot_cache_loader.py              # 默认：加载热缓存
  python _hot_cache_loader.py --refresh    # 刷新热缓存
  python _hot_cache_loader.py --clean      # 清理过期条目
  python _hot_cache_loader.py --status     # 查看状态

作者：Qoder
创建：2026-05-30
"""

import sys
import os
import re
import json
from pathlib import Path
from datetime import datetime, timedelta
from typing import List, Dict, Optional

# 配置
BASE_DIR = Path(__file__).resolve().parent.parent
HOT_CACHE_FILE = BASE_DIR / "HOT_CACHE.md"
MEMORY_CORE_FILE = BASE_DIR / "MEMORY_CORE.md"
MEMORY_LEARNINGS_FILE = BASE_DIR / "MEMORY_LEARNINGS.md"
TASK_FILE = BASE_DIR / "memory" / "TASK.md"
WATCHDOG_LOG_FILE = BASE_DIR / "_cache" / "watchdog_log.md"
LOADED_STATE_FILE = BASE_DIR / "_cache" / "hot_cache_loaded.json"
AGENTS_L2_FILE = BASE_DIR / "AGENTS_L2.md"

# 加载配置
LOAD_CONFIG = {
    "memory_core": {"max_entries": 5, "enabled": True},
    "memory_learnings": {"max_entries": 10, "days": 7, "enabled": True},
    "tasks": {"max_entries": 5, "enabled": True},
    "watchdog": {"max_entries": 3, "enabled": True},
    "existing_l2": {"enabled": True},
    "agents_l2": {"enabled": True},  # 新增：AGENTS_L2.md 协议内容
}


def log(msg: str):
    """日志输出"""
    ts = datetime.now().strftime("%H:%M:%S")
    clean_msg = msg.replace("✅", "[OK]").replace("❌", "[FAIL]").replace("⚠️", "[WARN]")
    print(f"[{ts}] {clean_msg}")


def load_hot_cache_state() -> Dict:
    """加载热缓存状态"""
    if LOADED_STATE_FILE.exists():
        with open(LOADED_STATE_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    return {"last_load": None, "entries": []}


def save_hot_cache_state(state: Dict):
    """保存热缓存状态"""
    LOADED_STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(LOADED_STATE_FILE, 'w', encoding='utf-8') as f:
        json.dump(state, f, ensure_ascii=False, indent=2)


def extract_recent_decisions(max_entries: int = 5) -> List[str]:
    """从 MEMORY_CORE.md 提取最近决策"""
    if not MEMORY_CORE_FILE.exists():
        return []
    
    content = MEMORY_CORE_FILE.read_text(encoding='utf-8')
    decisions = []
    
    # 匹配决策模式（如：- 决策：xxx 或 ## 决策）
    patterns = [
        r'[-*]\s*决策[：:]\s*(.+)',
        r'[-*]\s*架构[：:]\s*(.+)',
        r'[-*]\s*方案[：:]\s*(.+)',
        r'[-*]\s*结论[：:]\s*(.+)',
    ]
    
    for pattern in patterns:
        matches = re.findall(pattern, content)
        decisions.extend(matches)
    
    # 去重并限制数量
    seen = set()
    unique = []
    for d in decisions:
        d = d.strip()[:80]
        if d and d not in seen:
            seen.add(d)
            unique.append(d)
    
    return unique[:max_entries]


def extract_recent_learnings(max_entries: int = 10, days: int = 7) -> List[str]:
    """从 MEMORY_LEARNINGS.md 提取最近踩坑"""
    if not MEMORY_LEARNINGS_FILE.exists():
        return []
    
    content = MEMORY_LEARNINGS_FILE.read_text(encoding='utf-8')
    learnings = []
    cutoff_date = datetime.now() - timedelta(days=days)
    
    # 匹配日期标记（如：2026-05-28 或 [2026-05-28]）
    date_pattern = r'(\d{4}-\d{2}-\d{2})'
    
    # 按行分割，提取含日期的条目
    lines = content.split('\n')
    current_date = None
    current_entry = []
    
    for line in lines:
        date_match = re.search(date_pattern, line)
        if date_match:
            # 保存之前的条目
            if current_entry and current_date:
                try:
                    entry_date = datetime.strptime(current_date, "%Y-%m-%d")
                    if entry_date >= cutoff_date:
                        learnings.append(' '.join(current_entry))
                except ValueError:
                    pass
            
            current_date = date_match.group(1)
            current_entry = [line.strip()]
        elif current_entry and line.strip():
            current_entry.append(line.strip())
    
    # 保存最后一个条目
    if current_entry and current_date:
        try:
            entry_date = datetime.strptime(current_date, "%Y-%m-%d")
            if entry_date >= cutoff_date:
                learnings.append(' '.join(current_entry))
        except ValueError:
            pass
    
    # 限制数量
    return learnings[:max_entries]


def extract_active_tasks(max_entries: int = 5) -> List[str]:
    """从 TASK.md 提取活跃任务"""
    if not TASK_FILE.exists():
        return []
    
    content = TASK_FILE.read_text(encoding='utf-8')
    tasks = []
    
    # 匹配未完成的任务（- [ ] 开头）
    pattern = r'-\s*\[\s*\]\s*(.+)'
    matches = re.findall(pattern, content)
    
    for task in matches:
        task = task.strip()[:80]
        if task and len(task) > 5:
            tasks.append(task)
    
    return tasks[:max_entries]


def extract_agents_l2_protocols() -> List[str]:
    """从 AGENTS_L2.md 提取核心操作协议"""
    if not AGENTS_L2_FILE.exists():
        return []
    
    content = AGENTS_L2_FILE.read_text(encoding='utf-8')
    protocols = []
    
    # 提取三个核心协议区块（用更精确的模式）
    sections = [
        ('涟漪检索', r'## L2 涟漪检索（激活扩散协议）', r'---\s*\n\s*\n## L2 广播链'),
        ('广播链', r'## L2 广播链（HOT_CACHE增强版）', r'---\s*\n\s*\n## L2 FCG循环'),
        ('FCG循环', r'## L2 FCG循环（修复→巩固→泛化）', r'---\s*\n\s*\n>\s*\*\*L2层结束'),
    ]
    
    for name, start_pattern, end_pattern in sections:
        # 查找起始位置
        start_match = re.search(start_pattern, content)
        if not start_match:
            continue
        
        # 查找结束位置
        end_match = re.search(end_pattern, content[start_match.end():])
        if end_match:
            section = content[start_match.start():start_match.end() + end_match.start()]
        else:
            # 如果找不到结束标记，取到文件末尾
            section = content[start_match.start():]
        
        # 清理格式，压缩为单行
        lines = [line.strip() for line in section.split('\n') if line.strip() and not line.strip().startswith('#')]
        cleaned = ' '.join(lines)
        cleaned = re.sub(r'\s+', ' ', cleaned)[:150]  # 限制长度
        
        if cleaned and len(cleaned) > 20:
            protocols.append(cleaned)
    
    return protocols


def extract_watchdog_alerts(max_entries: int = 3) -> List[str]:
    """从 watchdog_log.md 提取告警"""
    if not WATCHDOG_LOG_FILE.exists():
        return []
    
    content = WATCHDOG_LOG_FILE.read_text(encoding='utf-8')
    alerts = []
    
    # 匹配告警行（❓/⚠️/🔴/❌ 开头）
    patterns = [
        r'[❓⚠️🔴❌]\s*(.+)',
        r'[-*]\s*❓\s*(.+)',
    ]
    
    for pattern in patterns:
        matches = re.findall(pattern, content)
        for m in matches:
            m = m.strip()[:80]
            if m and m not in alerts:
                alerts.append(m)
    
    return alerts[:max_entries]


def format_hot_cache_entry(text: str, category: str) -> str:
    """格式化热缓存条目"""
    now = datetime.now().strftime("%Y-%m-%d")
    snippet = text.strip()[:80].replace('\n', ' ')
    return f"| {now} | [{category}] {snippet} | L2 |"


def generate_hot_cache() -> str:
    """生成热缓存内容"""
    sections = []
    
    # 头部
    sections.append("""# HOT_CACHE.md - L2 上下文缓存

> 由热缓存自动加载器维护，存储时效性较强的上下文信息。
> 启动时自动加载，每周清理过期条目。

## 缓存条目

| 日期 | 内容摘要 | 级别 | 命中次数 |
""")
    
    entries = []
    
    # 1. 加载最近决策
    if LOAD_CONFIG["memory_core"]["enabled"]:
        decisions = extract_recent_decisions(LOAD_CONFIG["memory_core"]["max_entries"])
        for d in decisions:
            entries.append(format_hot_cache_entry(d, "决策"))
        log(f"加载决策: {len(decisions)} 条")
    
    # 2. 加载最近踩坑
    if LOAD_CONFIG["memory_learnings"]["enabled"]:
        learnings = extract_recent_learnings(
            LOAD_CONFIG["memory_learnings"]["max_entries"],
            LOAD_CONFIG["memory_learnings"]["days"]
        )
        for l in learnings:
            entries.append(format_hot_cache_entry(l, "经验"))
        log(f"加载经验: {len(learnings)} 条")
    
    # 3. 加载活跃任务
    if LOAD_CONFIG["tasks"]["enabled"]:
        tasks = extract_active_tasks(LOAD_CONFIG["tasks"]["max_entries"])
        for t in tasks:
            entries.append(format_hot_cache_entry(t, "任务"))
        log(f"加载任务: {len(tasks)} 条")
    
    # 4. 加载元监控告警
    if LOAD_CONFIG["watchdog"]["enabled"]:
        alerts = extract_watchdog_alerts(LOAD_CONFIG["watchdog"]["max_entries"])
        for a in alerts:
            entries.append(format_hot_cache_entry(a, "告警"))
        log(f"加载告警: {len(alerts)} 条")
    
    # 5. 加载 L2 核心操作协议（新增）
    if LOAD_CONFIG["agents_l2"]["enabled"]:
        l2_protocols = extract_agents_l2_protocols()
        for p in l2_protocols:
            entries.append(format_hot_cache_entry(p, "L2协议"))
        log(f"加载L2协议: {len(l2_protocols)} 条")
    
    # 核心铁律（从现有文件提取，不硬编码在代码中）
    core_rules = _extract_core_rules()
    sections.append(core_rules)
    
    # 动态条目区块
    sections.append("## 📋 动态条目\n")
    sections.append('\n'.join(entries))
    
    # 尾部：野生架构师模式状态（保留现有状态或默认INACTIVE）
    wild_status = _extract_wild_architect_status()
    sections.append(wild_status)
    
    return '\n'.join(sections)


# 铁律来源文件（独立于 HOT_CACHE.md，方便维护）
CORE_RULES_FILE = BASE_DIR / "_core_rules.md"

# 最小默认铁律（仅当所有来源都不存在时使用）
_DEFAULT_CORE_RULES = """## 🔴 核心铁律（永久缓存）

> 铁律内容维护在 `_core_rules.md` 或 `HOT_CACHE.md` 的 🔴 核心铁律 区块中。
> 请勿在代码中硬编码铁律内容。
"""


def _extract_core_rules() -> str:
    """
    提取核心铁律区块，优先级：
    1. 现有 HOT_CACHE.md 中的 🔴 核心铁律 区块
    2. 独立文件 _core_rules.md
    3. 最小默认提示
    """
    # 来源1：从现有 HOT_CACHE.md 提取
    if HOT_CACHE_FILE.exists():
        content = HOT_CACHE_FILE.read_text(encoding='utf-8')
        match = re.search(
            r'(## 🔴 核心铁律.*?)(?=\n## |\Z)',
            content,
            re.DOTALL
        )
        if match:
            return match.group(1).strip()
    
    # 来源2：独立铁律文件
    if CORE_RULES_FILE.exists():
        return CORE_RULES_FILE.read_text(encoding='utf-8').strip()
    
    # 来源3：最小默认
    log("⚠️ 未找到核心铁律来源（HOT_CACHE.md / _core_rules.md），使用默认提示")
    return _DEFAULT_CORE_RULES.strip()


def _extract_wild_architect_status() -> str:
    """从现有 HOT_CACHE.md 提取野生架构师状态，避免刷新时丢失"""
    if HOT_CACHE_FILE.exists():
        content = HOT_CACHE_FILE.read_text(encoding='utf-8')
        # 匹配野生架构师区块
        match = re.search(
            r'(## 野生架构师模式.*?)(?=\n## |\Z)',
            content,
            re.DOTALL
        )
        if match:
            return match.group(1).strip()
    
    # 默认状态
    return """## 野生架构师模式 [INACTIVE]
- 退出时间: 2026-05-29 01:46:54
- 原因: 任务完成/切换到非开发任务"""


def refresh_hot_cache():
    """刷新热缓存"""
    log("开始刷新热缓存...")
    
    # 生成新内容
    content = generate_hot_cache()
    
    # 写入文件
    with open(HOT_CACHE_FILE, 'w', encoding='utf-8') as f:
        f.write(content)
    
    # 保存状态
    state = {
        "last_load": datetime.now().isoformat(),
        "entries_count": content.count("| L2 |"),
    }
    save_hot_cache_state(state)
    
    log(f"✅ 热缓存刷新完成: {HOT_CACHE_FILE}")
    log(f"条目数: {state['entries_count']}")


def clean_expired_entries():
    """清理过期条目（保留核心铁律）"""
    log("开始清理过期条目...")
    
    if not HOT_CACHE_FILE.exists():
        log("热缓存文件不存在")
        return
    
    content = HOT_CACHE_FILE.read_text(encoding='utf-8')
    cutoff_date = datetime.now() - timedelta(days=7)
    
    # 匹配日期并过滤（保留核心铁律区块）
    lines = content.split('\n')
    new_lines = []
    removed = 0
    in_core_rules = False
    
    for line in lines:
        # 检测核心铁律区块
        if '## 🔴 核心铁律' in line or '## 核心铁律' in line:
            in_core_rules = True
            new_lines.append(line)
            continue
        elif line.startswith('## ') and in_core_rules:
            in_core_rules = False
        
        # 核心铁律区块内的行全部保留
        if in_core_rules:
            new_lines.append(line)
            continue
        
        # 其他行按日期过滤
        date_match = re.search(r'(\d{4}-\d{2}-\d{2})', line)
        if date_match and '| L2 |' in line:
            try:
                entry_date = datetime.strptime(date_match.group(1), "%Y-%m-%d")
                if entry_date < cutoff_date:
                    removed += 1
                    continue
            except ValueError:
                pass
        new_lines.append(line)
    
    # 写回
    with open(HOT_CACHE_FILE, 'w', encoding='utf-8') as f:
        f.write('\n'.join(new_lines))
    
    log(f"✅ 清理完成: 移除 {removed} 条过期条目，核心铁律已保留")


def show_status():
    """显示状态"""
    state = load_hot_cache_state()
    
    print("=" * 50)
    print("  热缓存状态")
    print("=" * 50)
    
    if state.get("last_load"):
        last_load = datetime.fromisoformat(state["last_load"])
        print(f"最后加载: {last_load.strftime('%Y-%m-%d %H:%M:%S')}")
        print(f"条目数: {state.get('entries_count', '未知')}")
    else:
        print("最后加载: 从未")
    
    print(f"\n配置文件: {HOT_CACHE_FILE}")
    print(f"状态文件: {LOADED_STATE_FILE}")
    
    # 检查文件存在性
    print("\n来源文件检查:")
    files = [
        ("MEMORY_CORE.md", MEMORY_CORE_FILE),
        ("MEMORY_LEARNINGS.md", MEMORY_LEARNINGS_FILE),
        ("TASK.md", TASK_FILE),
        ("watchdog_log.md", WATCHDOG_LOG_FILE),
        ("HOT_CACHE.md", HOT_CACHE_FILE),
    ]
    
    for name, path in files:
        exists = "✅" if path.exists() else "❌"
        print(f"  {exists} {name}")


def main():
    import argparse
    
    parser = argparse.ArgumentParser(description="热缓存自动加载器")
    parser.add_argument("--refresh", action="store_true", help="刷新热缓存")
    parser.add_argument("--clean", action="store_true", help="清理过期条目")
    parser.add_argument("--status", action="store_true", help="查看状态")
    
    args = parser.parse_args()
    
    # 记录运行时间到元监控
    try:
        from _meta_monitor import record_run
        record_run("hot_cache_loader")
    except Exception:
        pass  # 元监控未初始化时忽略
    
    if args.refresh:
        refresh_hot_cache()
    elif args.clean:
        clean_expired_entries()
    elif args.status:
        show_status()
    else:
        # 默认：刷新热缓存
        refresh_hot_cache()


if __name__ == "__main__":
    main()
