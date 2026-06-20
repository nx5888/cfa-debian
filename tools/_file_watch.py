"""
_file_watch.py — 轻量文件完整性监控（零依赖）

监控 knowledge_base/ 和 tools/ 下文件变更，记录 SHA256 快照。
集成到 PerfMonitor 周期或作为独立脚本运行。

用法:
  python _file_watch.py --init    # 初始化快照
  python _file_watch.py --check   # 检查变更（返回变更列表）
  python _file_watch.py --status  # 查看当前状态
"""
import os, sys, json, hashlib, time, shutil
from pathlib import Path

# UTF-8 输出兼容
sys.stdout.reconfigure(encoding='utf-8', errors='replace')

BASE = Path(__file__).resolve().parent.parent
SNAPSHOT_FILE = BASE / "_cache" / "file_integrity_snapshot.json"
BACKUP_DIR = BASE / "_cache" / "file_versions"
WATCH_DIRS = [
    # CFA 核心文件
    BASE / "tools",
    BASE / "knowledge_base",
    BASE / "config",
    BASE / "AGENTS_L0.md",
    BASE / "AGENTS_L0_DEV.md",
    BASE / "AGENTS_L1.md",
    BASE / "HOT_CACHE.md",
    BASE / "MEMORY.md",
    BASE / "MEMORY_CORE.md",
    BASE / "self_awareness.json",
    # Windows 系统核心文件（经典杀软监控范围）
    Path("C:/Windows/System32"),
    Path("C:/Windows/System32/drivers"),
    Path("C:/Windows/SysWOW64"),
    Path("C:/Windows/System32/config"),  # 注册表hive
    Path("C:/Windows/System32/winevt"),  # 事件日志
    Path("C:/Windows/System32/sru"),     # 系统资源使用
]

# 系统文件只监控可执行类型，避免全量扫描
SYS_EXTENSIONS = {".dll", ".exe", ".sys", ".drv", ".ocx", ".cpl", ".scr"}

def _hash_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()

def _walk_files() -> dict:
    """扫描监控目录，返回 {相对路径: sha256}，跳过非关键目录"""
    result = {}
    skip_dirs = {"__pycache__", ".git", "node_modules", "dist", "deps_tools", "_cache", "logs",
                 "chroma_db", "vector_db", "exports", "osquery", "skills"}
    for entry in WATCH_DIRS:
        is_sys = str(entry).startswith("C:\\Windows")
        try:
            if not entry.exists():
                continue
        except Exception:
            continue
        
        if entry.is_file():
            try:
                key = str(entry) if is_sys else str(entry.relative_to(BASE))
                result[key] = _hash_file(entry)
            except Exception:
                pass
        elif entry.is_dir():
            try:
                for f in sorted(entry.rglob("*")):
                    if not f.is_file():
                        continue
                    # 系统目录只扫描可执行文件
                    if is_sys and f.suffix.lower() not in SYS_EXTENSIONS:
                        continue
                    # CFA目录跳过非关键目录和类型
                    if not is_sys:
                        try:
                            parts = f.relative_to(BASE).parts
                        except ValueError:
                            continue
                        if any(p in skip_dirs for p in parts):
                            continue
                        if f.suffix not in (".py", ".md", ".json", ".yaml", ".yml", ".toml", ".cfg", ".js", ".html", ".css"):
                            continue
                    key = str(f) if is_sys else str(f.relative_to(BASE))
                    try:
                        result[key] = _hash_file(f)
                    except Exception:
                        pass
            except PermissionError:
                pass
    return result

def init_snapshot() -> dict:
    files = _walk_files()
    SNAPSHOT_FILE.parent.mkdir(parents=True, exist_ok=True)
    SNAPSHOT_FILE.write_text(json.dumps({
        "created": time.time(),
        "files": files,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"status": "ok", "files": len(files)}

def check_integrity() -> dict:
    if not SNAPSHOT_FILE.exists():
        return {"status": "no_snapshot", "message": "请先运行 --init 创建快照"}
    snapshot = json.loads(SNAPSHOT_FILE.read_text(encoding="utf-8"))
    old_files = snapshot.get("files", {})
    current = _walk_files()
    changes = {"added": [], "removed": [], "modified": [], "unchanged": 0,
               "cfa_added": [], "sys_added": [], "skipped_dirs": []}
    for rel, h in current.items():
        if rel not in old_files:
            changes["added"].append(rel)
            if rel.startswith("C:\\"):
                changes["sys_added"].append(rel)
            else:
                changes["cfa_added"].append(rel)
        elif old_files[rel] != h:
            changes["modified"].append(rel)
        else:
            changes["unchanged"] += 1
    for rel in old_files:
        if rel not in current:
            # 检查文件是否在 skip_dirs 中（目录被删除不算攻击）
            parts = Path(rel).parts
            skip = {"__pycache__", ".git", "node_modules", "dist", "deps_tools", "_cache", "logs",
                    "chroma_db", "vector_db", "exports", "osquery", "skills"}
            if any(p in skip for p in parts):
                changes["skipped_dirs"].append(rel)
            else:
                changes["removed"].append(rel)
    
    added_count = len(changes["added"])
    removed_count = len(changes["removed"])
    total = len(current)
    
    # 快照过期检测：>80%文件标记为新增 = 基准已失效
    if added_count > 0 and added_count > total * 0.8:
        changes["baseline_expired"] = True
    else:
        changes["baseline_expired"] = False
    
    return {"status": "ok", "changes": changes, "total": total,
            "summary": {"added": added_count, "removed": removed_count,
                        "modified": len(changes["modified"]),
                        "unchanged": changes["unchanged"],
                        "has_removals": removed_count > 0,
                        "has_additions": added_count > 0}}

def backup_file(rel_path: str) -> str:
    """备份指定文件到 _cache/file_versions/，返回备份路径"""
    src = BASE / rel_path
    if not src.exists():
        return ""
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    ts = time.strftime("%Y%m%d_%H%M%S")
    name = rel_path.replace("\\", "_").replace("/", "_").replace(".", f"_{ts}.")
    dst = BACKUP_DIR / name
    shutil.copy2(src, dst)
    return str(dst)

def restore_file(rel_path: str, version: str = None) -> bool:
    """从最新备份恢复文件"""
    if not BACKUP_DIR.exists():
        return False
    prefix = rel_path.replace("\\", "_").replace("/", "_").replace(".", "_")
    backups = sorted(BACKUP_DIR.glob(f"{prefix}*"), reverse=True)
    if not backups:
        return False
    src = backups[0] if not version else next((b for b in backups if version in b.name), None)
    if not src:
        return False
    dst = BASE / rel_path
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)
    return True

def list_versions(rel_path: str) -> list:
    """列出文件的所有备份版本"""
    prefix = rel_path.replace("\\", "_").replace("/", "_").replace(".", "_")
    if not BACKUP_DIR.exists():
        return []
    backups = sorted(BACKUP_DIR.glob(f"{prefix}*"), reverse=True)
    result = []
    for b in backups:
        ts = b.stem.split("_")[-2:] if "_" in b.stem else ["", ""]
        result.append({"file": b.name, "time": f"{ts[0]}_{ts[1]}", "size": b.stat().st_size})
    return result

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="文件完整性监控")
    parser.add_argument("--init", action="store_true", help="初始化快照")
    parser.add_argument("--check", action="store_true", help="检查变更")
    parser.add_argument("--status", action="store_true", help="状态")
    parser.add_argument("--backup", type=str, help="备份指定文件 如 tools/cfa_agent.py")
    parser.add_argument("--restore", type=str, help="恢复指定文件到最新版本")
    parser.add_argument("--versions", type=str, help="查看文件备份版本列表")
    args = parser.parse_args()
    
    if args.backup:
        p = backup_file(args.backup)
        print(f"备份: {p}" if p else "文件不存在")
    elif args.restore:
        ok = restore_file(args.restore)
        print(f"已恢复: {args.restore}" if ok else "无可用备份")
    elif args.versions:
        vers = list_versions(args.versions)
        for v in vers:
            print(f"  {v['file']} ({v['size']}B, {v['time']})")
        if not vers:
            print("无备份版本")
    elif args.init:
        r = init_snapshot()
        print(json.dumps(r, ensure_ascii=False))
    elif args.check:
        r = check_integrity()
        # 输出结构化JSON + 人类可读摘要
        c = r["changes"]
        s = r["summary"]
        if c.get("baseline_expired"):
            print(f"快照基准已过期: {c.get('added', [])[:5]}...")
        print(json.dumps(r, ensure_ascii=False))
        print(f"[FS] 总计 {r['total']} 文件, {s['unchanged']} 未变, "
              f"{s['modified']} 修改, {s['added']} 新增, {s['removed']} 删除")
        if c.get("removed"):
            print(f"[DEL] 删除 {len(c['removed'])} 个重要文件: {c['removed']}")
    elif args.status:
        if SNAPSHOT_FILE.exists():
            snap = json.loads(SNAPSHOT_FILE.read_text(encoding="utf-8"))
            print(f"快照: {len(snap['files'])} 个文件, "
                  f"{time.strftime('%Y-%m-%d %H:%M', time.localtime(snap['created']))}")
        else:
            print("⚠️ 未创建快照")
    