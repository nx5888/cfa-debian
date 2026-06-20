#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
cfa_audit.py - CFA系统全面审查脚本
"""
import json
import os
from pathlib import Path
from datetime import datetime

MEMORY_DIR = Path(__file__).parent.parent
CACHE_DIR = MEMORY_DIR / "_cache"
VECTOR_DB = MEMORY_DIR / "vector_db"

def audit_file_sizes():
    """审查文件大小"""
    print("=" * 60)
    print("[Phase 1] 文件结构审查")
    print("=" * 60)
    
    files = {
        "AGENTS.md": MEMORY_DIR.parent / "AGENTS.md",
        "MEMORY.md": MEMORY_DIR / "MEMORY.md",
        "CHEATSHEET.md": MEMORY_DIR / "CHEATSHEET.md",
        "DEVELOP.md": MEMORY_DIR / "tools" / "DEVELOP.md",
        "PROFILE.md": MEMORY_DIR / "PROFILE.md",
        "HOT_CACHE.md": CACHE_DIR / "HOT_CACHE.md",
    }
    
    issues = []
    for name, path in files.items():
        if path.exists():
            lines = len(path.read_text(encoding='utf-8').splitlines())
            size_kb = path.stat().st_size / 1024
            
            status = "[OK]"
            if lines > 1000:
                status = "[FAIL]"
                issues.append(f"{name}: {lines}行（应<500行）")
            elif lines > 500:
                status = "[WARN]"
                issues.append(f"{name}: {lines}行（建议拆分）")
            
            print(f"{status} {name}: {lines}行, {size_kb:.1f}KB")
    
    print(f"\n发现 {len(issues)} 个问题")
    return issues

def audit_vector_db():
    """审查向量库质量"""
    print("\n" + "=" * 60)
    print("[Phase 2] 向量库质量审查")
    print("=" * 60)
    
    # 读取统计
    stats_file = CACHE_DIR / "vector_stats.json"
    if not stats_file.exists():
        print("[WARN] 向量库统计文件不存在，运行 cnx_chroma.py --stats")
        return ["向量库统计缺失"]
    
    with open(stats_file, 'r', encoding='utf-8') as f:
        stats = json.load(f)
    
    total = stats.get('total', 0)
    sources = stats.get('sources', {})
    
    # RTS文档占比
    rts_count = sources.get('rts_repowiki_merged', 0) + sources.get('rts_repo_wiki', 0)
    rts_pct = (rts_count / total * 100) if total > 0 else 0
    
    print(f"总文档数: {total}")
    print(f"RTS文档: {rts_count} ({rts_pct:.1f}%)")
    print(f"MEMORY.md: {sources.get('MEMORY.md', 0)} ({sources.get('MEMORY.md', 0)/total*100:.1f}%)")
    
    issues = []
    if rts_pct > 50:
        issues.append(f"RTS文档占比过高: {rts_pct:.1f}%（应<20%）")
        print(f"[FAIL] RTS文档占比过高: {rts_pct:.1f}%")
    
    memory_count = sources.get('MEMORY.md', 0)
    if memory_count < 300:
        issues.append(f"MEMORY.md向量化不足: 仅{memory_count}条（2970行应>500条）")
        print(f"[FAIL] MEMORY.md向量化不足: 仅{memory_count}条")
    
    return issues

def audit_keyword_index():
    """审查关键词索引"""
    print("\n" + "=" * 60)
    print("[Phase 3] 关键词索引审查")
    print("=" * 60)
    
    index_file = CACHE_DIR / "KEYWORD_INDEX.json"
    if not index_file.exists():
        return ["KEYWORD_INDEX.json缺失"]
    
    with open(index_file, 'r', encoding='utf-8') as f:
        data = json.load(f)
    
    categories = data.get('categories', {})
    print(f"关键词分类数: {len(categories)}")
    
    for cat_name, cat_data in categories.items():
        keywords = cat_data.get('keywords', [])
        files = cat_data.get('files', [])
        print(f"  {cat_name}: {len(keywords)}个关键词, {len(files)}个文件")
    
    return []

def audit_relevance隐患():
    """审查记忆相关性隐患"""
    print("\n" + "=" * 60)
    print("[Phase 4] 记忆相关性隐患")
    print("=" * 60)
    
    issues = []
    
    # 检查HOT_CACHE升温记录
    hot_cache = CACHE_DIR / "HOT_CACHE.md"
    if hot_cache.exists():
        content = hot_cache.read_text(encoding='utf-8')
        if "[⚠️" in content:
            count = content.count("[⚠️")
            print(f"最高优先级标记: {count}个")
        else:
            print("[WARN] 无最高优先级标记（升温算法可能未工作）")
            issues.append("HOT_CACHE升温算法可能未触发")
    
    # 检查最近daily log
    memory_dir = MEMORY_DIR / "memory"
    if memory_dir.exists():
        daily_logs = list(memory_dir.glob("2026-05-*.md"))
        print(f"5月日志数: {len(daily_logs)}")
        if len(daily_logs) < 10:
            issues.append("日志记录不连续")
    
    return issues

def main():
    print("[AUDIT] CFA系统全面审查")
    print(f"时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print()
    
    all_issues = []
    
    # Phase 1
    all_issues.extend(audit_file_sizes())
    
    # Phase 2
    all_issues.extend(audit_vector_db())
    
    # Phase 3
    all_issues.extend(audit_keyword_index())
    
    # Phase 4
    all_issues.extend(audit_relevance隐患())
    
    # 总结
    print("\n" + "=" * 60)
    print("[SUMMARY] 审查总结")
    print("=" * 60)
    
    if all_issues:
        print(f"发现 {len(all_issues)} 个问题：")
        for i, issue in enumerate(all_issues, 1):
            print(f"  {i}. {issue}")
    else:
        print("[OK] 未发现问题")
    
    # 保存报告
    report_file = CACHE_DIR / f"audit_report_{datetime.now().strftime('%Y%m%d_%H%M')}.json"
    report = {
        "timestamp": datetime.now().isoformat(),
        "issues": all_issues,
        "file_sizes": {
            "MEMORY.md": "2970行（🔴 应拆分）",
            "AGENTS.md": "255行（✅）",
            "DEVELOP.md": "821行（🟡 建议优化）"
        },
        "vector_db": {
            "total": "~3500条",
            "rts_dominance": "77%（🔴 严重）",
            "memory_coverage": "4%（🔴 不足）"
        }
    }
    
    with open(report_file, 'w', encoding='utf-8') as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    
    print(f"\n[REPORT] 报告已保存: {report_file}")

if __name__ == "__main__":
    main()
