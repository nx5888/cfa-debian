#!/usr/bin/env python3
"""
_agent_tab_builder.py — 盘古控制台 TAB 模块化构建器
======================================================
将 agent.html 的 TAB 内容从单体文件中提取为独立模块，
agent.html 只保留壳（CSS + tab-bar + 核心 JS），TAB 内容按需加载。

用法：
  python _agent_tab_builder.py --extract <tab_name>  # 提取单个TAB
  python _agent_tab_builder.py --extract-all           # 提取所有TAB
  python _agent_tab_builder.py --build                 # 重新拼接(单文件模式)
  python _agent_tab_builder.py --status                # 查看模块状态
"""
import re, json, sys, shutil
from pathlib import Path
from datetime import datetime

BASE = Path(__file__).resolve().parent.parent
AGENT_HTML = BASE / "tools" / "dist" / "gui" / "agent.html"
TABS_DIR = BASE / "tools" / "dist" / "gui" / "tabs" / "agent"
TABS_DIR.mkdir(parents=True, exist_ok=True)

# 所有TAB定义
TABS = {
    "overview":     {"id": "tab-overview", "name": "系统概览"},
    "chat":         {"id": "tab-chat",     "name": "盘古对话"},
    "auth":         {"id": "tab-auth",     "name": "授权与白名单"},
    "process":      {"id": "tab-process",  "name": "子进程管理"},
    "repair":       {"id": "tab-repair",   "name": "自动修复"},
    "perf":         {"id": "tab-perf",     "name": "性能监控"},
    "enforcement":  {"id": "tab-enforcement", "name": "盘古执法"},
    "mode":         {"id": "tab-mode",     "name": "运行模式"},
    "security":     {"id": "tab-security", "name": "安全管理"},
    "hacking":      {"id": "tab-hacking",  "name": "黑客攻防"},
    "quant":        {"id": "tab-quant",    "name": "股票量化"},
}


def read_agent():
    if not AGENT_HTML.exists():
        return None
    return AGENT_HTML.read_text(encoding="utf-8")


def extract_tab_html(content, tab_name):
    """从 agent.html 中提取单个TAB的HTML内容"""
    tab_id = TABS[tab_name]["id"]
    
    # 匹配 <div class="tab-content" id="tab-xxx"> ... </div> (对应层级)
    pattern = rf'<div class="tab-content[^"]*"\s+id="{tab_id}">'
    start_match = re.search(pattern, content)
    if not start_match:
        return None
    
    start = start_match.start()
    
    # 跟踪div嵌套层级
    depth = 0
    pos = start
    while pos < len(content):
        # 找下一个 <div 或 </div>
        next_div = content.find('<div', pos + 1)
        next_close = content.find('</div>', pos + 1)
        
        if next_close == -1:
            break
        
        if 0 <= next_div < next_close:
            depth += 1
            pos = next_div
        else:
            pos = next_close
            depth -= 1
            if depth <= 0:
                end = pos + len('</div>')
                return content[start:end]
    
    return None


def extract_all():
    """提取所有TAB为独立文件"""
    content = read_agent()
    if not content:
        print("agent.html 不存在")
        return
    
    results = {}
    for tab_name, info in TABS.items():
        html = extract_tab_html(content, tab_name)
        if html:
            filepath = TABS_DIR / f"{tab_name}.html"
            filepath.write_text(html, encoding="utf-8")
            results[tab_name] = {"file": str(filepath), "size": len(html)}
            print(f"  [OK] {tab_name}: {len(html)} bytes -> {filepath.name}")
        else:
            results[tab_name] = {"error": "未找到"}
            print(f"  ❌ {tab_name}: 未找到")
    
    # 保存映射表
    map_file = TABS_DIR / "_manifest.json"
    map_file.write_text(json.dumps({
        "extracted_at": datetime.now().isoformat(),
        "source_lines": len(content.split('\n')),
        "tabs": results,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    
    return results


def status():
    """查看模块化状态"""
    content = read_agent()
    if not content:
        print("agent.html 不存在")
        return
    
    manifest = TABS_DIR / "_manifest.json"
    if manifest.exists():
        m = json.loads(manifest.read_text(encoding="utf-8"))
        print(f"最后提取: {m.get('extracted_at', '未知')}")
        print(f"源文件行数: {m.get('source_lines', '?')}")
        print(f"当前行数: {len(content.split(chr(10)))}")
        print()
    
    print("TAB模块状态:")
    total_extracted = 0
    for tab_name in TABS:
        tab_file = TABS_DIR / f"{tab_name}.html"
        exists = tab_file.exists()
        size = tab_file.stat().st_size if exists else 0
        in_agent = TABS[tab_name]["id"] in content
        status_icon = "📦" if exists else "📄"
        print(f"  {status_icon} {tab_name}: {'已提取' if exists else '在单体中'} ({size}B)" + 
              ("" if in_agent else " ⚠️ 不在agent.html中"))
        if exists:
            total_extracted += 1
    
    print(f"\n已提取: {total_extracted}/{len(TABS)} 个TAB")


if __name__ == "__main__":
    import argparse
    p = argparse.ArgumentParser()
    p.add_argument("--extract", type=str, help="提取指定TAB")
    p.add_argument("--extract-all", action="store_true", help="提取所有TAB")
    p.add_argument("--status", action="store_true", help="查看状态")
    p.add_argument("--build", action="store_true", help="从模块重新构建agent.html")
    args = p.parse_args()
    
    if args.status:
        status()
    elif args.extract:
        content = read_agent()
        if content:
            html = extract_tab_html(content, args.extract)
            if html:
                path = TABS_DIR / f"{args.extract}.html"
                path.write_text(html, encoding="utf-8")
                print(f"✅ 已提取 {args.extract} -> {path}")
            else:
                print(f"❌ 未找到 TAB: {args.extract}")
    elif args.extract_all:
        print("提取所有TAB...")
        extract_all()
    else:
        status()
