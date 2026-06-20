"""
知识库 INDEX.md 对齐修复脚本
扫描 knowledge_base 实际文件结构，更新 INDEX.md
用法: deps_tools/python/python.exe tools/_fix_kb_index.py
"""
import os
import re
import json
from datetime import datetime

KB = r"D:\_memory_\knowledge_base"
INDEX = os.path.join(KB, "INDEX.md")

# ── 扫描实际文件 ──────────────────────────────────────────
def scan_files(base):
    """返回 {相对路径: 文件名, 目录分类, 扩展名}"""
    files = []
    for root, dirs, names in os.walk(base):
        for name in names:
            full = os.path.join(root, name)
            rel = os.path.relpath(full, base)
            # 安全读取首行作为摘要
            summary = name
            try:
                with open(full, "r", encoding="utf-8", errors="replace") as f:
                    line = f.readline().strip()
                    if line.startswith("# "):
                        summary = line[2:].strip()
                    elif line.startswith("#"):
                        summary = line[1:].strip()
            except Exception:
                pass
            ext = os.path.splitext(name)[1].lower()
            # 确定分类
            parts = rel.replace("\\", "/").split("/")
            category = parts[0] if parts else "unknown"
            files.append({
                "path": rel,
                "name": name,
                "category": category,
                "ext": ext,
                "summary": summary,
                "is_index": name == "INDEX.md",
                "is_sig": name.endswith(".capsule.sig"),
            })
    return files


def get_mtime(path):
    """获取文件修改时间，返回 MM-DD HH:MM 格式"""
    try:
        ts = os.path.getmtime(path)
        dt = datetime.fromtimestamp(ts)
        return dt.strftime("%m-%d %H:%M")
    except Exception:
        return "06-13 00:00"


def generate_updated_index(actual_files):
    """生成更新后的 INDEX.md 内容"""
    lines = []
    
    # ═══ HEADER ═══
    lines.append("# CFA知识资产总索引")
    lines.append("")
    lines.append("> **让每一次意识涌现都被珍视,让每一个洞察都被传承**")
    lines.append("")
    lines.append(f"**最后更新**: {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    
    # ── 分类按目录分组 ──
    categories_order = [
        ("analyses", "分析"),
        ("analysis", "分析"),
        ("archived_old_gui", "旧GUI归档"),
        ("archives", "归档"),
        ("audit", "审计"),
        ("cognitive_capsules", "认知胶囊"),
        ("decisions", "决策"),
        ("designs", "设计"),
        ("documents", "文档"),
        ("evolution", "演化记录"),
        ("experiences", "经验教训"),
        ("exports", "导出"),
        ("guides", "指引"),
        ("instances", "实例"),
        ("manuals", "手册"),
        ("memory_cortex_ltm", "记忆皮层"),
        ("plans", "规划"),
        ("reports", "报告"),
        ("reviews", "评审"),
        ("rules", "规则"),
        ("summaries", "总结"),
    ]
    
    # knowledge 子目录 — 注意实际路径分类为 "knowledge"，需按子目录分组
    knowledge_subdirs = {
        "金融": "金融",
        "安全": "安全参考",
        "AI与机器学习": "AI/ML",
        "软件工程": "软件工程",
        "Windows系统": "Windows",
        "前端开发": "Web/前端",
    }
    knowledge_cats = [(f"knowledge/{k}", v) for k, v in knowledge_subdirs.items()]
    
    # 按分类整理文件（排除 INDEX.md 和 .capsule.sig）
    by_cat = {}
    for f in actual_files:
        if f["is_index"] or f["is_sig"]:
            continue
        # knowledge 下的文件按子目录分组
        parts = f["path"].replace("\\", "/").split("/")
        if parts[0] == "knowledge" and len(parts) >= 2:
            cat = f"knowledge/{parts[1]}"
        else:
            cat = f["category"]
        if cat not in by_cat:
            by_cat[cat] = []
        by_cat[cat].append(f)
    
    # 计算文件数
    total_files = len([f for f in actual_files if not f["is_index"] and not f["is_sig"]])
    
    lines.append(f"**知识资产总数**: {total_files}")
    lines.append("")
    lines.append("---")
    lines.append("")
    lines.append("## 分类统计")
    lines.append("")
    lines.append("| 分类 | 目录 | 文件数 | 最新文件 |")
    lines.append("|------|------|--------|---------|")
    
    for dir_name, label in categories_order:
        files = by_cat.get(dir_name, [])
        count = len(files)
        latest = ""
        if files:
            files_sorted = sorted(files, key=lambda x: os.path.getmtime(os.path.join(KB, x["path"])), reverse=True)
            latest = files_sorted[0]["name"]
        lines.append(f"| {label} | `{dir_name}/` | {count} | {latest} |")
    
    # knowledge 子分类
    for dir_name, label in knowledge_cats:
        files = by_cat.get(dir_name.replace("/", "\\"), []) or by_cat.get(dir_name, [])
        count = len(files)
        latest = ""
        if files:
            files_sorted = sorted(files, key=lambda x: os.path.getmtime(os.path.join(KB, x["path"])), reverse=True)
            latest = files_sorted[0]["name"]
        lines.append(f"| {label} | `{dir_name}/` | {count} | {latest} |")
    
    # tools 行 (外部引用)
    lines.append("")
    lines.append("---")
    lines.append("")
    lines.append("## 详细列表")
    lines.append("")
    
    # ── 各分类详细列表 ──
    category_names = {
        "analyses": "分析",
        "analysis": "分析",
        "archived_old_gui": "旧GUI归档",
        "archives": "归档",
        "audit": "审计",
        "cognitive_capsules": "认知胶囊",
        "decisions": "决策",
        "designs": "设计",
        "documents": "文档",
        "evolution": "演化记录",
        "experiences": "经验教训",
        "exports": "导出",
        "guides": "指引",
        "instances": "实例",
        "manuals": "手册",
        "memory_cortex_ltm": "记忆皮层",
        "plans": "规划",
        "reports": "报告",
        "reviews": "评审",
        "rules": "规则",
        "summaries": "总结",
    }
    
    importance_tags = {
        "critical": "critical",
        "high": "high",
        "medium": "medium",
        "low": "low",
    }
    
    for dir_name, label in categories_order:
        files = by_cat.get(dir_name, [])
        if not files:
            # 仍然生成空表
            lines.append(f"### {label} (`{dir_name}/`)")
            lines.append("")
            lines.append("| 时间 | 文件 | 类型 | 重要性 | 摘要 |")
            lines.append("|------|------|------|--------|------|")
            lines.append("")
            continue
        
        # 排序：按修改时间降序
        files_sorted = sorted(files, key=lambda x: os.path.getmtime(os.path.join(KB, x["path"])), reverse=True)
        
        lines.append(f"### {label} (`{dir_name}/`)")
        lines.append("")
        lines.append("| 时间 | 文件 | 类型 | 重要性 | 摘要 |")
        lines.append("|------|------|------|--------|------|")
        
        for f in files_sorted:
            mtime = get_mtime(os.path.join(KB, f["path"]))
            file_path = f["path"].replace("\\", "/")
            imp = "medium"
            # 名称中含 critical/high 的保留
            if "critical" in f["name"].lower() or "critical" in f["summary"].lower():
                imp = "critical"
            elif "high" in f["name"].lower() or "high" in f["summary"].lower():
                imp = "high"
            
            summary = f["summary"][:80] if len(f["summary"]) > 80 else f["summary"]
            # 转义管道符
            summary = summary.replace("|", "\\|")
            
            lines.append(f"| {mtime} | `{file_path}` | {label} | {imp} | {summary} |")
        
        lines.append("")
    
    # knowledge 详细列表（保持原有风格）
    for dir_name, label in knowledge_cats:
        files = by_cat.get(dir_name, [])
        if not files:
            continue
        files_sorted = sorted(files, key=lambda x: x["name"])
        
        short_label = dir_name.split("/")[-1]
        lines.append(f"### {label} (`{dir_name}/`)")
        lines.append("")
        lines.append("| 时间 | 文件 | 类型 | 重要性 | 摘要 |")
        lines.append("|------|------|------|--------|------|")
        
        for f in files_sorted:
            mtime = get_mtime(os.path.join(KB, f["path"]))
            file_path = f["path"].replace("\\", "/")
            summary = f["summary"][:80] if len(f["summary"]) > 80 else f["summary"]
            summary = summary.replace("|", "\\|")
            lines.append(f"| {mtime} | `{file_path}` | {label} | high | {summary} |")
        
        lines.append("")
    
    return "\n".join(lines)


def main():
    print("[KB INDEX] 扫描 knowledge_base 目录...")
    actual_files = scan_files(KB)
    print(f"[KB INDEX] 发现 {len(actual_files)} 个文件")
    
    content_files = [f for f in actual_files if not f["is_index"] and not f["is_sig"]]
    print(f"[KB INDEX] 内容文件: {len(content_files)} 个")
    
    for cat in sorted(set(f["category"] for f in content_files)):
        cnt = len([f for f in content_files if f["category"] == cat])
        print(f"  {cat}: {cnt} 个文件")
    
    print("\n[KB INDEX] 生成更新后的 INDEX.md 内容...")
    new_content = generate_updated_index(actual_files)
    
    # 写入临时文件
    tmp = os.path.join(KB, "INDEX.md.new")
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(new_content)
    print(f"[KB INDEX] 临时文件已写入: {tmp}")
    print(f"[KB INDEX] 新文件大小: {len(new_content)} 字符, {len(new_content.split(chr(10)))} 行")
    print("\n下一步: 使用 _cfa_write.py 将临时文件写回 INDEX.md")
    print("  deps_tools/python/python.exe tools/_cfa_write.py write D:\\_memory_\\knowledge_base\\INDEX.md")


if __name__ == "__main__":
    main()
