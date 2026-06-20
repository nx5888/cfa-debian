#!/usr/bin/env python3
"""
consolidate_weekly.py — CFA 周度记忆巩固 + FCG 双通道准入写入

功能模式：
  --classify  二次判别迁移（旧模式，关键词匹配→直接迁移）
  --write     FCG 双通道准入（Fix 清洗 → Consolidate 评分 → Generalize 关联）

用法：
  python _memory/tools/consolidate_weekly.py                    # 本周生成报告
  python _memory/tools/consolidate_weekly.py --week 19          # 指定周
  python _memory/tools/consolidate_weekly.py --dry-run          # 预览
  python _memory/tools/consolidate_weekly.py --classify         # 旧模式：二次判别
  python _memory/tools/consolidate_weekly.py --write            # FCG 双通道准入
  python _memory/tools/consolidate_weekly.py --write --fix-only # 仅 Fix 阶段，跳过 Consolidate
"""
import argparse
import io
import os
import re
import json
import sys
import subprocess
from datetime import datetime, timedelta
from pathlib import Path

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')

BASE_DIR = Path(__file__).resolve().parent.parent  # _memory_/
MEMORY_DIR = BASE_DIR / "memory"
CONSOLIDATE_DIR = MEMORY_DIR / "consolidate"

KEY_PATTERNS = [
    r'###\s+\d+\.\s+.*(?:✅|❌|修复|决策|根因|教训|架构)',
    r'\*\*(?:根因|修复|教训|决策|问题|方案|结论)\*\*',
    r'^- \*\*(?:根因|修复|教训|决策)\*\*',
    r'(?:✅|❌|🔴)\s+\S',
    r'\[有效\]',
    r'\[已归档\]',
    r'\|\|.*?(?:有效|已归档)',
]

AMBIGUOUS_TAG = '[歧义待归类]'
QWEN_SCRIPT = BASE_DIR / "skills" / "qwen_api" / "qwen.py"

# ── FCG 双通道准入（延迟导入，避免循环）──
def _import_fcg():
    sys.path.insert(0, str(BASE_DIR / "tools"))
    import _fcg_gate
    return _fcg_gate

# ── 规则引擎分类（旧 --classify 模式用）──
RULE_MAP = [
    (['配置', '命令', '构建', '打包', '路径', '端口', '安装', '部署'],
     'CHEATSHEET.md',
     lambda t: f'- {t.strip()}'),
    (['根因', '修复', 'Bug', '教训', '决策', '架构', '重构', '方案', '结论'],
     'MEMORY.md',
     lambda t: f'- {t.strip()}  [有效]'),
    (['偏好', '习惯', '背景', '画像', '喜欢', '不喜欢', '评价'],
     'PROFILE.md',
     lambda t: f'- {t.strip()}'),
    (['规则', '流程', '纪律', '协议', '铁律', '闸门'],
     'AGENTS.md',
     lambda t: f'- {t.strip()}'),
]

def get_week_range(year, week):
    jan1 = datetime(year, 1, 1)
    jan1_weekday = jan1.isoweekday()
    days_to_monday = (8 - jan1_weekday) % 7
    if days_to_monday == 0:
        days_to_monday = 7
    monday_week1 = jan1 + timedelta(days=days_to_monday)
    return monday_week1 + timedelta(weeks=week - 1)

def extract_key_lines(content, patterns):
    lines = content.split('\n')
    hits = []
    for i, line in enumerate(lines):
        for pat in patterns:
            if re.search(pat, line):
                hits.append((i + 1, line.strip()))
                break
    return hits

def scan_ambiguous(weekly_logs):
    """扫描所有日志中的 [歧义待归类] 块"""
    entries = []
    for fpath in sorted(weekly_logs):
        content = fpath.read_text(encoding='utf-8')
        lines = content.split('\n')
        in_block = False
        block = []
        for lineno, line in enumerate(lines, 1):
            if AMBIGUOUS_TAG in line:
                in_block = True
                block = [(lineno, line.strip())]
            elif in_block:
                if line.strip() == '' or line.startswith('##') or AMBIGUOUS_TAG in line:
                    in_block = False
                    if block:
                        entries.append((fpath.stem, block))
                        block = []
                else:
                    block.append((lineno, line.strip()))
        if block:
            entries.append((fpath.stem, block))
    return entries

def classify_by_rules(text):
    """规则引擎分类：返回 (target_file, formatted_line) 或 None"""
    for keywords, target, formatter in RULE_MAP:
        for kw in keywords:
            if kw in text:
                return target, formatter(text)
    return None

def classify_by_qwen(text):
    """千问精分类：返回 (target_file, formatted_line) 或 None"""
    if not QWEN_SCRIPT.exists():
        return None
    prompt = f'将以下信息归类到 CHEATSHEET.md / MEMORY.md / PROFILE.md / AGENTS.md 之一，只输出文件名，无解释。\n信息：{text[:200]}'
    try:
        r = subprocess.run(
            [sys.executable, str(QWEN_SCRIPT), prompt],
            capture_output=True, text=True, timeout=30, encoding='utf-8'
        )
        if r.returncode != 0:
            return None
        out = r.stdout.strip()
        for target in ['CHEATSHEET.md', 'MEMORY.md', 'PROFILE.md', 'AGENTS.md']:
            if target in out:
                return target, f'- {text.strip()}'
    except Exception:
        return None
    return None

def migrate_entry(target_file, formatted_line, dry_run=False):
    """追加条目到目标文件"""
    target_path = BASE_DIR / target_file
    if not target_path.exists():
        print(f'  [警告] 目标文件不存在: {target_file}')
        return False
    if dry_run:
        print(f'  [模拟] → {target_file}: {formatted_line[:80]}')
        return True
    content = target_path.read_text(encoding='utf-8')
    content = content.rstrip() + f'\n{formatted_line}\n'
    target_path.write_text(content, encoding='utf-8')
    print(f'  [迁移] → {target_file}: {formatted_line[:80]}')
    return True

def cleanup_log(fpath, date_label, migrated, dry_run=False):
    """在 L4 日志中标记已迁移的条目"""
    if dry_run:
        return
    content = fpath.read_text(encoding='utf-8')
    for entry_line in migrated:
        content = content.replace(entry_line, f'> ✅ 已迁移至 consolidate ({date_label}) — {entry_line}')
    fpath.write_text(content, encoding='utf-8')

def consolidate(week_num=None, dry_run=False, classify=False):
    CONSOLIDATE_DIR.mkdir(parents=True, exist_ok=True)

    now = datetime.now()
    if week_num is None:
        iso_year, week_num, _ = now.isocalendar()
    else:
        iso_year = now.year

    monday = get_week_range(iso_year, week_num)
    sunday = monday + timedelta(days=6)
    week_label = f"{iso_year}-W{week_num:02d}"

    print(f"[consolidate] Week: {week_label} ({monday.date()} ~ {sunday.date()})")

    weekly_logs = []
    for day_offset in range(7):
        date = monday + timedelta(days=day_offset)
        fname = f"{date.strftime('%Y-%m-%d')}.md"
        fpath = MEMORY_DIR / fname
        if fpath.exists():
            weekly_logs.append(fpath)

    if not weekly_logs:
        print("[consolidate] No logs found for this week.")
        return

    print(f"[consolidate] Found {len(weekly_logs)} log files")

    # ── 扫描歧义条目 ──
    ambiguous_entries = scan_ambiguous(weekly_logs)

    if classify and ambiguous_entries:
        print(f"\n[classify] 发现 {len(ambiguous_entries)} 组歧义条目，开始二次判别...")
        total_migrated = 0
        for date, block in ambiguous_entries:
            log_path = MEMORY_DIR / f"{date}.md"
            migrated_lines = []
            for lineno, line_text in block:
                clean_text = line_text.replace(AMBIGUOUS_TAG, '').strip()
                target, fmt_line = classify_by_rules(clean_text) or (None, None)
                if target is None:
                    target, fmt_line = classify_by_qwen(clean_text) or (None, None)
                if target:
                    ok = migrate_entry(target, fmt_line, dry_run=dry_run)
                    if ok:
                        migrated_lines.append(line_text)
                        total_migrated += 1
                else:
                    print(f'  [跳过] 无法归类: {clean_text[:60]}')
            if migrated_lines:
                cleanup_log(log_path, week_label, migrated_lines, dry_run=dry_run)
        print(f"[classify] 共迁移 {total_migrated} 条，{len(ambiguous_entries) - total_migrated} 条无法归类留待人工")
        if dry_run:
            return

    # ── 提取关键内容 ──
    all_entries = []
    for fpath in sorted(weekly_logs):
        content = fpath.read_text(encoding='utf-8')
        hits = extract_key_lines(content, KEY_PATTERNS)
        if hits:
            all_entries.append((fpath.stem, hits))

    if dry_run:
        print(f"\n[Dry Run] Would consolidate {len(all_entries)} files:")
        for date, hits in all_entries:
            print(f"  {date}: {len(hits)} entries")
            for lineno, line in hits[:5]:
                print(f"    L{lineno}: {line[:100]}")
            if len(hits) > 5:
                print(f"    ... and {len(hits)-5} more")
        return

    # ── 生成报告 ──
    summary = []
    summary.append(f"# 周度记忆巩固 — {week_label}")
    summary.append(f"> 合并周期：{monday.date()} ~ {sunday.date()}")
    summary.append(f"> 生成时间：{now.strftime('%Y-%m-%d %H:%M')}")
    summary.append(f"> 源文件：{len(weekly_logs)} 个日志\n")
    summary.append("---\n")

    stats = {"修复": 0, "决策": 0, "教训": 0, "架构": 0}
    for date, hits in all_entries:
        for _, line in hits:
            for key in stats:
                if key in line:
                    stats[key] += 1

    summary.append("## 本周统计\n")
    for k, v in stats.items():
        summary.append(f"- **{k}**: {v} 条")
    summary.append("")

    if ambiguous_entries:
        summary.append("\n## 🔶 歧义待归类条目（需二次判别）\n")
        summary.append("> 以下条目在写入时无法明确归类，暂存 L4 日志：\n")
        for date, block in ambiguous_entries:
            summary.append(f"### {date}\n")
            for lineno, line in block:
                summary.append(f"- (L{lineno}) {line}")
            summary.append("")
        summary.append("**归属判别指引**：\n")
        summary.append("- 配置/命令技巧 → `CHEATSHEET.md`")
        summary.append("- 架构决策/Bug 根因/教训 → `MEMORY.md`（标记 [有效]）")
        summary.append("- 用户偏好/习惯 → `PROFILE.md`")
        summary.append("- 行为规则/流程改进 → `AGENTS.md`")
        summary.append("- 噪音/闲聊 → 不移入，下次清理时自动丢弃")

    summary.append("## 关键记录\n")
    for date, hits in all_entries:
        summary.append(f"### {date}\n")
        for lineno, line in hits:
            summary.append(f"- {line}")
        summary.append("")

    failed = []
    for date, hits in all_entries:
        for _, line in hits:
            if "失败" in line or "否决" in line or "不成立" in line or "证伪" in line:
                failed.append(f"- [{date}] {line}")

    if failed:
        summary.append("## ⚠️ 建议移入暗知识层的条目\n")
        summary.extend(failed)
        summary.append("")

    output = CONSOLIDATE_DIR / f"{week_label}.md"
    output.write_text('\n'.join(summary), encoding='utf-8')
    print(f"[consolidate] Written to: {output}")
    print(f"[consolidate] {len(all_entries)} files, {sum(len(h) for _, h in all_entries)} entries consolidated")

    for fpath in weekly_logs:
        content = fpath.read_text(encoding='utf-8')
        if "consolidated" not in content:
            content = content.rstrip() + f"\n\n> *已合并至 {week_label}*"
            fpath.write_text(content, encoding='utf-8')

    print(f"[consolidate] Marked {len(weekly_logs)} source logs as consolidated")


# ══════════════════════════════════════════════════════════════════════
# --write 模式：FCG 双通道准入
# ══════════════════════════════════════════════════════════════════════

def write_mode(week_num=None, dry_run=False, fix_only=False):
    """FCG 双通道准入写入模式。

    流程：
    1. Fix（批量）: 将源日志整段送千问清洗，提取有效信息
    2. Consolidate（逐条）: 质量评分 + 自动分类到目标文件
    3. Write + Generalize: 高质量写入目标文件 + 更新 HOT_CACHE + 触发索引
    """
    now = datetime.now()
    if week_num is None:
        iso_year, week_num, _ = now.isocalendar()
    else:
        iso_year = now.year

    monday = get_week_range(iso_year, week_num)
    sunday = monday + timedelta(days=6)
    week_label = f"{iso_year}-W{week_num:02d}"

    print(f"[write] FCG 双通道准入 — {week_label} ({monday.date()} ~ {sunday.date()})")

    weekly_logs = []
    for day_offset in range(7):
        date = monday + timedelta(days=day_offset)
        fname = f"{date.strftime('%Y-%m-%d')}.md"
        fpath = MEMORY_DIR / fname
        if fpath.exists():
            weekly_logs.append(fpath)

    if not weekly_logs:
        print("[write] 本周无日志")
        return

    print(f"[write] 发现 {len(weekly_logs)} 个日志文件")

    fcg = _import_fcg()
    stats = {"migrated": 0, "low_quality": 0, "skipped": 0, "targets": {}}

    for fpath in sorted(weekly_logs):
        date_label = fpath.stem
        content = fpath.read_text(encoding='utf-8')
        lines = content.split('\n')

        # 提取本周有标记的关键行
        raw_entries = []
        current_section = ""
        for line in lines:
            if line.startswith('## '):
                current_section = line[3:].strip()
            # 匹配关键模式
            for pat in KEY_PATTERNS:
                if re.search(pat, line):
                    # 携带节标题作为上下文
                    entry = line.strip()
                    if current_section and not entry.startswith('#'):
                        entry = f"[{current_section}] {entry}"
                    raw_entries.append(entry)
                    break

        if not raw_entries:
            continue

        print(f"\n[write] {date_label}: {len(raw_entries)} 条原始条目")

        # ── Fix 阶段（批量：整段送千问清洗）──
        if not dry_run:
            batch_raw = '\n'.join(raw_entries)
            fixed_text = fcg.fcg_fix(batch_raw)
            # 千问返回的清洗文本按行拆分，作为"已清洗"条目
            if fixed_text != batch_raw.strip():
                fixed_lines = [l.strip() for l in fixed_text.split('\n') if l.strip()]
                print(f"  [Fix] 千问清洗完成: {len(raw_entries)}→{len(fixed_lines)} 条")
                cleaned_entries = fixed_lines
            else:
                cleaned_entries = raw_entries
        else:
            cleaned_entries = raw_entries
            for e in raw_entries:
                print(f"  [Fix-DryRun] {e[:100]}")

        # ── Consolidate + Write ──
        migrated_count = 0
        for entry in cleaned_entries:
            target, formatted, score = fcg.fcg_consolidate(entry)

            if dry_run:
                flag = "✅" if target and score >= 0.7 else ("⚠️" if score >= 0.4 else "❌")
                level = "L2" if target == 'MEMORY.md' else ("L3" if target else "L4")
                print(f"  [{flag}] score={score:.2f} → {target or '丢弃'} [{level}] {entry[:80]}")
                continue

            if target and score >= 0.7:
                # 通道 A：高质量 → 写入目标 + Generalize
                target_path = BASE_DIR / target
                if target_path.exists():
                    _write_entry(target_path, formatted)
                    stats["targets"][target] = stats["targets"].get(target, 0) + 1
                    stats["migrated"] += 1
                    migrated_count += 1
                    if not fix_only:
                        fcg.fcg_generalize(entry, target)
                        print(f"  [✅ 通道A] score={score:.2f} → {target}: {entry[:80]}")
                    else:
                        print(f"  [✅ Fix] → {target}: {entry[:80]}")
            elif target and score >= 0.4:
                # 通道 B：中质量 → 写入 CHEATSHEET.md（关联较弱），跳过 Generalize
                target_path = BASE_DIR / target
                if target_path.exists():
                    _write_entry(target_path, formatted)
                    stats["targets"][target] = stats["targets"].get(target, 0) + 1
                    stats["migrated"] += 1
                    print(f"  [⚠️ 通道B] score={score:.2f} → {target}: {entry[:80]}")
            else:
                stats["low_quality"] += 1
                print(f"  [❌ 丢弃] score={score:.2f} (低于阈值): {entry[:60]}")

        stats["skipped"] += len(cleaned_entries) - migrated_count

        # 在源日志中标记
        if migrated_count > 0 and not dry_run:
            _mark_log_consolidated(fpath, week_label, "FCG-write")

    # ── 汇总 ──
    print(f"\n=== FCG 写入完成 ===")
    print(f"  迁移: {stats['migrated']} 条")
    print(f"  低质量丢弃: {stats['low_quality']} 条")
    for t, c in stats["targets"].items():
        print(f"    → {t}: {c} 条")
    if not dry_run:
        # 触发关联索引同步（后台）
        _trigger_auto_sync()


def _write_entry(target_path, formatted_line):
    """安全追加单行到目标文件"""
    content = target_path.read_text(encoding='utf-8')
    content = content.rstrip() + f'\n{formatted_line}\n'
    target_path.write_text(content, encoding='utf-8')


def _mark_log_consolidated(fpath, week_label, mode="classify"):
    """在源日志中标记已合并"""
    content = fpath.read_text(encoding='utf-8')
    marker = f"> *已通过 {mode} 合并至 {week_label}*"
    if marker not in content:
        content = content.rstrip() + f'\n\n{marker}'
        fpath.write_text(content, encoding='utf-8')


def _trigger_auto_sync():
    """后台触发关联索引同步"""
    sync_script = BASE_DIR / "tools" / "_auto_index.py"
    if sync_script.exists():
        try:
            subprocess.Popen(
                [sys.executable, str(sync_script), '--sync'],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
            )
        except Exception:
            pass


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="CFA 周度记忆巩固 + FCG 双通道准入")
    parser.add_argument("--week", type=int, default=None, help="ISO 周数（默认本周）")
    parser.add_argument("--dry-run", action="store_true", help="仅预览，不写入")
    parser.add_argument("--classify", action="store_true", help="旧模式：二次判别+自动迁移")
    parser.add_argument("--write", action="store_true", help="FCG 双通道准入写入")
    parser.add_argument("--fix-only", action="store_true", help="仅执行 Fix 阶段，跳过 Consolidate")
    args = parser.parse_args()

    if args.write:
        write_mode(week_num=args.week, dry_run=args.dry_run, fix_only=args.fix_only)
    elif args.classify:
        consolidate(week_num=args.week, dry_run=args.dry_run, classify=True)
    else:
        consolidate(week_num=args.week, dry_run=args.dry_run, classify=False)
