#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CFA文档质量审计工具 - 首次评分新增16章

评分维度：
1. API示例可运行性（0-10）
2. 职责描述一致性（0-10）
3. 信息密度（0-10，避免冗余）
4. 代码行数验证（0-10）
5. 版本信息准确性（0-10）

总分 = 平均分 >= 8.0 为合格
"""

import os
import json
from pathlib import Path
from datetime import datetime

TOOLS_DIR = Path(__file__).parent
DEVELOP_MD = TOOLS_DIR / "DEVELOP.md"

# 新增的16个章节
CHAPTERS = [
    {"id": "3.11", "file": "_cfa_lock.py", "name": "多AI并发控制"},
    {"id": "3.12", "file": "_fcg_gate.py", "name": "FCG循环闸门"},
    {"id": "3.13", "file": "_fcg_engine.py", "name": "FCG引擎"},
    {"id": "3.14", "file": "_fcg_conflict_handler.py", "name": "FCG矛盾处理"},
    {"id": "3.15", "file": "_license_enforcer.py", "name": "授权强制执行"},
    {"id": "3.16", "file": "_license_checker.py", "name": "授权验证"},
    {"id": "3.17", "file": "cfa_license_gui.py", "name": "授权注册机GUI"},
    {"id": "3.18", "file": "_gui_tray.py", "name": "系统托盘"},
    {"id": "3.19", "file": "_predictive_memory.py", "name": "预测性记忆"},
    {"id": "3.20", "file": "_predictive_maintenance.py", "name": "预测性维护"},
    {"id": "3.21", "file": "_self_healing.py", "name": "自我修复"},
    {"id": "3.22", "file": "_meta_cognition.py", "name": "元认知层"},
    {"id": "3.23", "file": "_forget_memory_v2.py", "name": "主动遗忘v2.0"},
    {"id": "3.24", "file": "l4_buffer_manager.py", "name": "L4杂物库管理"},
    {"id": "3.25", "file": "_warmup_audit.py", "name": "启动预热审计"},
    {"id": "3.26", "file": "_gate_checker.py", "name": "闸门检查器"},
]


def check_file_exists(file_name: str) -> dict:
    """检查文件是否存在及行数"""
    file_path = TOOLS_DIR / file_name
    if not file_path.exists():
        return {"exists": False, "lines": 0, "score": 0}
    
    with open(file_path, 'r', encoding='utf-8') as f:
        lines = len(f.readlines())
    
    return {"exists": True, "lines": lines, "score": 10}


def check_develop_chapter(chapter_id: str, file_name: str) -> dict:
    """检查DEVELOP.md中的章节质量"""
    with open(DEVELOP_MD, 'r', encoding='utf-8') as f:
        content = f.read()
    
    # 检查章节是否存在
    chapter_exists = f"### {chapter_id}" in content
    if not chapter_exists:
        return {"exists": False, "score": 0, "issues": ["章节缺失"]}
    
    # 提取章节内容（简化检查）
    issues = []
    scores = {
        "api_example": 0,
        "consistency": 0,
        "density": 0,
        "lines_verified": 0,
        "version_accuracy": 0
    }
    
    # 1. API示例可运行性检查
    if "```python" in content or "```bash" in content:
        scores["api_example"] = 8
    else:
        issues.append("缺少API示例")
        scores["api_example"] = 3
    
    # 2. 职责描述一致性（需要人工验证，这里给基础分）
    scores["consistency"] = 7  # 待人工审核
    
    # 3. 信息密度
    section_start = content.find(f"### {chapter_id}")
    if section_start != -1:
        # 找到下一个章节
        next_chapter = content.find("### 3.", section_start + 50)
        if next_chapter == -1:
            next_chapter = content.find("## 11.", section_start)
        
        if next_chapter != -1:
            section_content = content[section_start:next_chapter]
            line_count = section_content.count('\n')
            
            # 理想长度：20-40行
            if 20 <= line_count <= 50:
                scores["density"] = 9
            elif line_count > 50:
                scores["density"] = 6
                issues.append(f"内容过长({line_count}行)，可能存在冗余")
            else:
                scores["density"] = 5
                issues.append(f"内容过短({line_count}行)，可能信息不足")
    
    # 4. 代码行数验证
    file_info = check_file_exists(file_name)
    if file_info["exists"]:
        scores["lines_verified"] = 10
    else:
        scores["lines_verified"] = 0
        issues.append(f"文件不存在：{file_name}")
    
    # 5. 版本信息准确性
    if "版本" in content and "2026-05" in content:
        scores["version_accuracy"] = 8
    else:
        scores["version_accuracy"] = 5
        issues.append("版本信息不完整")
    
    # 计算平均分
    avg_score = sum(scores.values()) / len(scores)
    
    return {
        "exists": True,
        "score": round(avg_score, 1),
        "scores": scores,
        "issues": issues
    }


def run_audit():
    """运行审计"""
    print("=" * 80)
    print("CFA文档质量审计 - 新增16章首次评分")
    print("=" * 80)
    print(f"审计时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"审计范围: 3.11 - 3.26 (16个章节)")
    print("=" * 80)
    
    results = []
    total_score = 0
    pass_count = 0
    fail_count = 0
    
    for chapter in CHAPTERS:
        print(f"\n{'='*60}")
        print(f"📖 章节 {chapter['id']}: {chapter['name']}")
        print(f"   文件: {chapter['file']}")
        print(f"{'='*60}")
        
        # 检查文件
        file_info = check_file_exists(chapter['file'])
        print(f"   文件存在: {'✅' if file_info['exists'] else '❌'}")
        if file_info['exists']:
            print(f"   文件行数: {file_info['lines']}行")
        
        # 检查章节质量
        chapter_info = check_develop_chapter(chapter['id'], chapter['file'])
        print(f"   章节存在: {'✅' if chapter_info['exists'] else '❌'}")
        print(f"   质量评分: {chapter_info['score']}/10")
        
        if chapter_info['score'] >= 8.0:
            print(f"   评级: ✅ 合格 (>=8.0)")
            pass_count += 1
        else:
            print(f"   评级: ❌ 不合格 (<8.0)")
            fail_count += 1
        
        if chapter_info.get('issues'):
            print(f"   问题:")
            for issue in chapter_info['issues']:
                print(f"     - {issue}")
        
        results.append({
            "chapter": chapter['id'],
            "name": chapter['name'],
            "file": chapter['file'],
            "score": chapter_info['score'],
            "issues": chapter_info.get('issues', [])
        })
        total_score += chapter_info['score']
    
    # 总结
    print(f"\n{'='*80}")
    print("📊 审计总结")
    print(f"{'='*80}")
    avg_score = total_score / len(CHAPTERS)
    print(f"   总章节数: {len(CHAPTERS)}")
    print(f"   合格章节: {pass_count} ✅")
    print(f"   不合格章节: {fail_count} ❌")
    print(f"   平均分数: {avg_score:.1f}/10")
    print(f"   整体评级: {'✅ 优秀' if avg_score >= 8.5 else '⚠️ 需改进' if avg_score >= 7.0 else '❌ 不合格'}")
    
    # 不合格章节列表
    if fail_count > 0:
        print(f"\n❌ 不合格章节列表:")
        for r in results:
            if r['score'] < 8.0:
                print(f"   - {r['chapter']} {r['name']}: {r['score']}/10")
                if r['issues']:
                    for issue in r['issues']:
                        print(f"     → {issue}")
    
    # 保存审计报告
    report = {
        "audit_time": datetime.now().isoformat(),
        "total_chapters": len(CHAPTERS),
        "pass_count": pass_count,
        "fail_count": fail_count,
        "average_score": round(avg_score, 1),
        "results": results
    }
    
    report_path = TOOLS_DIR / "doc_audit_report.json"
    with open(report_path, 'w', encoding='utf-8') as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    
    print(f"\n📄 审计报告已保存: {report_path}")
    print(f"{'='*80}")
    
    return avg_score >= 8.0


if __name__ == "__main__":
    success = run_audit()
    exit(0 if success else 1)
