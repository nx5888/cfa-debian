# -*- coding: utf-8 -*-
import sys, os, json, time
from pathlib import Path
from datetime import datetime

BASE = Path(__file__).resolve().parent.parent.parent.parent  # skills/ -> .opencode/ -> _memory_
CHAIN_FILE = Path(__file__).parent / "_exploration_chain.json"

def _load_chain():
    if CHAIN_FILE.exists():
        try:
            return json.loads(CHAIN_FILE.read_text("utf-8"))
        except:
            return {"task": "", "start_file": "", "nodes": [], "depth": 0}
    return {"task": "", "start_file": "", "nodes": [], "depth": 0}

def _save_chain(chain):
    CHAIN_FILE.parent.mkdir(parents=True, exist_ok=True)
    CHAIN_FILE.write_text(json.dumps(chain, ensure_ascii=False, indent=2), "utf-8")

def cmd_init(args):
    """初始化探索链"""
    task = ""
    start_file = ""
    for i, a in enumerate(args):
        if a == "--task" and i + 1 < len(args):
            task = args[i + 1]
        elif a == "--start-file" and i + 1 < len(args):
            start_file = args[i + 1]
    chain = {
        "task": task,
        "start_file": start_file,
        "nodes": [],
        "depth": 0,
        "created_at": datetime.now().isoformat(),
    }
    if start_file:
        chain["nodes"].append({
            "step": 0,
            "file": start_file,
            "findings": "start",
            "next_target": "",
            "ts": time.time(),
        })
    _save_chain(chain)
    print(json.dumps({"status": "ok", "chain": chain}, ensure_ascii=False))

def cmd_record(args):
    """记录探索节点"""
    f = ""
    findings = ""
    next_target = ""
    for i, a in enumerate(args):
        if a == "--file" and i + 1 < len(args):
            f = args[i + 1]
        elif a == "--findings" and i + 1 < len(args):
            findings = args[i + 1]
        elif a == "--next-target" and i + 1 < len(args):
            next_target = args[i + 1]
    if not f:
        print(json.dumps({"status": "error", "error": "--file required"}, ensure_ascii=False))
        return
    chain = _load_chain()
    chain["depth"] += 1
    chain["nodes"].append({
        "step": chain["depth"],
        "file": f,
        "findings": findings,
        "next_target": next_target,
        "ts": time.time(),
    })
    _save_chain(chain)
    print(json.dumps({"status": "ok", "depth": chain["depth"]}, ensure_ascii=False))

def cmd_conclude(args):
    """产出根因结论"""
    root_cause = ""
    chain_str = ""
    for i, a in enumerate(args):
        if a == "--root-cause" and i + 1 < len(args):
            root_cause = args[i + 1]
        elif a == "--chain" and i + 1 < len(args):
            chain_str = args[i + 1]
    chain = _load_chain()
    conclusion = {
        "task": chain["task"],
        "root_cause": root_cause,
        "chain": chain_str,
        "total_depth": chain["depth"],
        "nodes": chain["nodes"],
        "concluded_at": datetime.now().isoformat(),
    }
    _save_chain(chain)
    # 同时写入 buffer 作为归档
    buf = BASE / "buffer" / f"exploration_{chain['task'][:20].replace(' ', '_')}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    buf.parent.mkdir(parents=True, exist_ok=True)
    buf.write_text(json.dumps(conclusion, ensure_ascii=False, indent=2), "utf-8")
    print(json.dumps({"status": "ok", "conclusion": conclusion}, ensure_ascii=False))

def cmd_status(args):
    """查看当前探索状态"""
    chain = _load_chain()
    if chain["depth"] == 0:
        print(json.dumps({"status": "idle", "chain": chain}, ensure_ascii=False))
        return
    last = chain["nodes"][-1] if chain["nodes"] else {}
    summary = {
        "status": "in_progress",
        "task": chain["task"],
        "depth": chain["depth"],
        "last_file": last.get("file", ""),
        "last_findings": last.get("findings", ""),
        "next_target": last.get("next_target", ""),
        "created_at": chain.get("created_at", ""),
    }
    print(json.dumps(summary, ensure_ascii=False))

def cmd_reset(args):
    """重置探索链"""
    if CHAIN_FILE.exists():
        CHAIN_FILE.unlink()
    print(json.dumps({"status": "ok", "action": "reset"}))

def main():
    if len(sys.argv) < 2:
        print("用法: python _recursive_explorer.py <init|record|conclude|status|reset> [参数]")
        print("")
        print("  init      初始化探索链")
        print("    --task TEXT        任务描述")
        print("    --start-file PATH  起始文件路径")
        print("")
        print("  record    记录探索发现")
        print("    --file PATH        当前读取的文件")
        print("    --findings TEXT    发现内容")
        print("    --next-target TEXT 下一步目标")
        print("")
        print("  conclude  产出结论")
        print("    --root-cause TEXT  根因描述")
        print("    --chain TEXT       因果链路径 (如: a.py->b.py->c.py)")
        print("")
        print("  status    查看当前状态")
        print("  reset     重置链")
        return
    cmd = sys.argv[1]
    args = sys.argv[2:]
    cmds = {
        "init": cmd_init,
        "record": cmd_record,
        "conclude": cmd_conclude,
        "status": cmd_status,
        "reset": cmd_reset,
    }
    fn = cmds.get(cmd)
    if fn:
        fn(args)
    else:
        print(f"未知命令: {cmd}，可用: init, record, conclude, status, reset")

if __name__ == "__main__":
    main()
