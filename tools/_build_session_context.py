#!/usr/bin/env python3
# encoding: utf-8
"""
_build_session_context.py — 会话上下文构建器 v1.0
==================================================
挂载时自动扫描系统状态，生成 buffer/session_context.json，
供 AI 分身快速感知当前会话焦点，避免信息过载。

用法：
  python _build_session_context.py              # 手动生成（交互式询问模型名）
  python _build_session_context.py --auto       # 自动模式（从上次记录推断）
  python _build_session_context.py --model xxx  # 指定模型名
  python _build_session_context.py --status     # 仅查看当前上下文

输出：_memory_/buffer/session_context.json
"""

import sys, os, json, time, subprocess, socket
from datetime import datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
BUFFER_DIR = BASE_DIR / "buffer"
CACHE_DIR = BASE_DIR / "_cache"
CONFIG_DIR = BASE_DIR / "config"
TOOLS_DIR = BASE_DIR / "tools"
LOGS_DIR = BASE_DIR / "logs"
VECTOR_DB = BASE_DIR / "vector_db"
KNOWLEDGE_BASE = BASE_DIR / "knowledge_base"

os.makedirs(str(BUFFER_DIR), exist_ok=True)

def log(msg):
    ts = datetime.now().strftime("%H:%M:%S")
    print(f"[{ts}] {msg}")

def read_json_safe(path):
    try:
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        pass
    return {}

def read_file_safe(path, max_lines=10):
    try:
        if path.exists():
            lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
            return "\n".join(lines[:max_lines])
    except Exception:
        pass
    return ""

def get_session_id():
    today = datetime.now().strftime("%Y%m%d")
    used = set()
    for f in BUFFER_DIR.glob("session_context*.json"):
        p = f.stem.replace("session_context_", "")
        used.add(p)
    for f in (BASE_DIR / "knowledge_base" / "instances").glob("mount-*.md"):
        name = f.stem.replace("mount-", "").split("-", 1)[-1] if "-" in f.stem else f.stem
        used.add(name)
    tag = os.environ.get("CFA_MODEL", "unknown")
    return f"{today}-{tag}"

def detect_current_model():
    candidates = [
        "deepseek-v4-flash-free",
        "deepseek-v4-flash",
        "qwen3.7-max",
        "qwen3.5-plus",
        "claude-opus-4.7",
        "claude-sonnet-4.6",
        "gpt-5.5",
        "big-pickle",
        "nemotron-3-super-free",
        "mimo-v2.5-free",
    ]
    env_model = os.environ.get("CFA_MODEL", "").lower()
    if env_model:
        return env_model
    return "unknown-model"

def collect_system_state():
    state = {}

    # 模式（优先读运行时状态，异常关闭时默认野生模式保证可用）
    try:
        _wa_path = str(TOOLS_DIR)
        if _wa_path not in sys.path:
            sys.path.insert(0, _wa_path)
        from _wild_architect import WildArchitect
        _wa = WildArchitect()
        _mode = _wa.check_execution_mode()
        state["mode"] = _mode
    except Exception:
        # 无法读取运行时状态时，回退到文件中的显式配置
        wild = read_json_safe(CONFIG_DIR / "wild_architect.json")
        if wild.get("enabled"):
            state["mode"] = "AUTONOMOUS"
        elif wild.get("mandatory_gate", {}).get("enabled"):
            state["mode"] = "MG"
        else:
            # 双关或文件异常 → 默认野生模式，保证系统可用
            state["mode"] = "AUTONOMOUS"

    # HEARTBEAT
    hb = read_file_safe(BASE_DIR / "HEARTBEAT.md", 5)
    state["heartbeat"] = "unknown"
    for line in hb.splitlines():
        if "自动更新" in line:
            state["heartbeat"] = line.replace("> **自动更新**:", "").strip().rstrip(">").strip()
            break

    # 启动验证
    proof = read_json_safe(CACHE_DIR / "startup_proof.json")
    state["startup_verified"] = proof.get("all_files_ok", False)
    state["startup_time"] = proof.get("timestamp", "")

    # 闸门状态
    gate = read_json_safe(CACHE_DIR / "gate_state.json")
    state["gate_active"] = any(g.get("passed") for g in gate.get("gates", {}).values())

    # Agent 状态
    agent = read_json_safe(BASE_DIR / "agent_state.json")
    state["pending_task"] = agent.get("next_task", "")

    # 加载层
    layers = read_json_safe(CACHE_DIR / "loaded_layers.json")
    state["loaded_layers"] = layers.get("loaded_layers", [])

    # 向量库统计
    state["vector_db_tables"] = []
    try:
        chroma_db = VECTOR_DB / "chroma.sqlite3"
        if chroma_db.exists():
            size_mb = round(chroma_db.stat().st_size / (1024*1024), 1)
            state["vector_db_size_mb"] = size_mb
    except Exception:
        state["vector_db_size_mb"] = 0

    # 端口 8899
    state["gui_listening"] = False
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(1)
        result = s.connect_ex(('127.0.0.1', 8899))
        s.close()
        state["gui_listening"] = (result == 0)
    except Exception:
        pass

    # 日志中的错误
    state["recent_errors"] = []
    for log_file in sorted(LOGS_DIR.iterdir(), key=lambda f: f.stat().st_mtime, reverse=True)[:3]:
        if log_file.is_file():
            errors = []
            try:
                for line in log_file.read_text(encoding="utf-8", errors="replace").splitlines():
                    if "ERROR" in line or "错误" in line or "FAIL" in line:
                        errors.append(line.strip()[:120])
            except Exception:
                pass
            if errors:
                state["recent_errors"].append({"file": log_file.name, "errors": errors[:3]})

    # Git 状态
    state["git_dirty"] = False
    state["git_uncommitted"] = 0
    try:
        r = subprocess.run(["git", "status", "--short"],
                           capture_output=True, text=True,
                           encoding='utf-8', errors='replace',
                           cwd=str(BASE_DIR), timeout=10)
        if r.returncode == 0:
            lines = [l for l in r.stdout.splitlines() if l.strip()]
            state["git_dirty"] = len(lines) > 0
            state["git_uncommitted"] = len(lines)
            state["git_changes"] = [l.strip()[:80] for l in lines[:10]]
    except Exception:
        pass

    # 知识库统计
    state["knowledge_assets"] = 0
    if KNOWLEDGE_BASE.exists():
        for cat_dir in KNOWLEDGE_BASE.iterdir():
            if cat_dir.is_dir() and cat_dir.name != "exports":
                state["knowledge_assets"] += sum(1 for _ in cat_dir.glob("*.md"))

    return state

def collect_known_issues(state):
    issues = []

    # CLOSE_WAIT 泄漏
    try:
        r = subprocess.run(["netstat", "-an"], capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=10)
        close_wait_count = r.stdout.count("CLOSE_WAIT")
        if close_wait_count > 5:
            issues.append({
                "id": "CLOSE_WAIT",
                "severity": "medium",
                "status": "open",
                "summary": f"Port 8899: {close_wait_count} CLOSE_WAIT 连接，可能 socket 泄漏",
                "detail_ref": "buffer/detail_close_wait.md",
                "found_at": datetime.now().strftime("%Y-%m-%d %H:%M")
            })
    except Exception:
        pass

    # EXE 缺失
    exe_path = TOOLS_DIR / "dist" / "CFA-GUI" / "CFA-GUI.exe"
    if not exe_path.exists():
        issues.append({
            "id": "EXE_MISSING",
            "severity": "medium",
            "status": "deferred",
            "summary": "dist/CFA-GUI/CFA-GUI.exe 不存在（当前使用开发模式，暂不处理）",
            "found_at": datetime.now().strftime("%Y-%m-%d %H:%M")
        })

    # RTS 解析错误
    rts_log = LOGS_DIR / "rts_parse_errors.log"
    if rts_log.exists():
        try:
            content = rts_log.read_text(encoding="utf-8", errors="replace")
            errors = [l for l in content.splitlines() if "ERROR" in l]
            if errors:
                issues.append({
                    "id": "RTS_PARSE_ERROR",
                    "severity": "low",
                    "status": "open",
                    "summary": f"RTS 信号解析错误: {len(errors)} 条（含无效方向 BAD 等）",
                    "detail_ref": "buffer/detail_rts_parse_errors.md",
                    "found_at": datetime.now().strftime("%Y-%m-%d %H:%M")
                })
        except Exception:
            pass

    # HEARTBEAT 过期
    hb_time_str = state.get("heartbeat", "")
    if hb_time_str:
        try:
            hb_time = datetime.fromisoformat(hb_time_str)
            age_hours = (datetime.now() - hb_time).total_seconds() / 3600
            if age_hours > 6:
                issues.append({
                    "id": "HEARTBEAT_STALE",
                    "severity": "low",
                    "status": "open",
                    "summary": f"HEARTBEAT 上次更新 {age_hours:.0f} 小时前",
                    "found_at": datetime.now().strftime("%Y-%m-%d %H:%M")
                })
        except Exception:
            pass

    return issues

def load_previous_context():
    ctx_file = BUFFER_DIR / "session_context.json"
    if ctx_file.exists():
        try:
            return json.loads(ctx_file.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {}

def prune_discovered(entries, max_entries=15, max_age_days=7):
    """裁剪 discovered_context，防止轻量模型信息过载"""
    now = datetime.now()
    kept = []
    for e in entries:
        # 只保留高置信度
        if e.get("confidence") != "high":
            continue
        # 检查时效性
        discovered_at = e.get("discovered_at", "")
        if discovered_at:
            try:
                dt = datetime.strptime(discovered_at.split(" ")[0], "%Y-%m-%d")
                if (now - dt).days > max_age_days:
                    continue
            except Exception:
                pass
        kept.append(e)
    # 超限时保留最近 max_entries 条
    if len(kept) > max_entries:
        kept = kept[-max_entries:]
    return kept

def generate_l2_bootstrap(ctx):
    """从 session_context 提取核心摘要，生成 L2_BOOTSTRAP.md 供 AI 挂载时读取"""
    lines = ["# L2 会话上下文快照 — 当前焦点",
             "",
             "> 由 cfamonitor --auto 步骤 1.6 自动生成，每次挂载刷新",
             "> 不修改任何永久文件，会话结束后可忽略",
             "",
             "---",
             ""]
    
    # ── G-E7 知识归档执法提醒（最高优先级，置顶）
    ge7_file = BUFFER_DIR / "G-E7_ACTION.md"
    if ge7_file.exists():
        ge7_content = ge7_file.read_text(encoding="utf-8").strip()
        if ge7_content:
            lines.append("## 🔔 G-E7 知识归档执法提醒")
            lines.append("")
            lines.append(ge7_content)
            lines.append("")
            lines.append("---")
            lines.append("")
    
    lines += ["## 当前模式",
              "",
             f"- 执行模式: **{ctx.get('session', {}).get('mode', '未知')}**",
             f"- 挂载时间: {ctx.get('session', {}).get('mount_time', '未知')}",
             f"- 模型: {ctx.get('session', {}).get('model', '未知')}",
             ""]

    focus = ctx.get("focus", {})
    issues = focus.get("known_issues", [])

    if issues:
        lines.append("## 已知问题")
        lines.append("")
        for iss in issues:
            status_map = {"open": "待处理", "in_progress": "处理中", "resolved": "已解决", "deferred": "暂缓"}
            s = status_map.get(iss.get("status", ""), iss.get("status", "未知"))
            lines.append(f"- [{s}] **{iss['id']}**: {iss['summary']}")
        lines.append("")

    discovered = ctx.get("discovered_context", [])
    if discovered:
        lines.append("## 本系统已发现的知识")
        lines.append("")
        for d in discovered:
            lines.append(f"- **{d.get('topic', '?')}**: {d.get('summary', '')}")
        lines.append("")

    rules = ctx.get("hot_rules", [])
    if rules:
        lines.append("## 当前会话规则")
        lines.append("")
        for r in rules:
            lines.append(f"- {r}")
        lines.append("")

    wip = ctx.get("work_in_progress", {})
    if wip.get("current_task"):
        lines.append("## 进行中的工作")
        lines.append("")
        lines.append(f"- 任务: {wip['current_task']}")
        lines.append(f"- 开始于: {wip.get('started_at', '未知')}")
        lines.append("")

    lines.append("---")
    lines.append("*L2 缓存，每次挂载自动刷新，无需手工维护*")

    out = BUFFER_DIR / "L2_BOOTSTRAP.md"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    log(f"L2_BOOTSTRAP.md 已写入 ({len(lines)} 行)")

def build(model_name=None):
    log("扫描系统状态...")
    state = collect_system_state()

    if model_name is None:
        model_name = detect_current_model()
    session_id = f"{datetime.now().strftime('%Y%m%d')}-{model_name}"

    prev = load_previous_context()

    # 保留之前会话的 discovered_context（自动裁剪防过载）
    discovered = prune_discovered(prev.get("discovered_context", []), max_entries=15, max_age_days=7)

    # 保留之前会话的 session_log
    session_log = prev.get("session_log", [])
    session_log.append({
        "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "event": f"会话挂载 (model={model_name})"
    })
    if len(session_log) > 50:
        session_log = session_log[-50:]

    ctx = {
        "version": "1.0",
        "session": {
            "id": session_id,
            "mount_time": datetime.now().isoformat(),
            "model": model_name,
            "mode": state["mode"]
        },
        "focus": {
            "known_issues": collect_known_issues(state),
            "pending_task": state.get("pending_task", "")
        },
        "discovered_context": discovered,
        "hot_rules": prev.get("hot_rules", []),
        "work_in_progress": prev.get("work_in_progress", {
            "current_task": "",
            "started_at": "",
            "related_files": []
        }),
        "system_snapshot": {
            "mode": state["mode"],
            "startup_verified": state["startup_verified"],
            "gui_listening": state["gui_listening"],
            "git_dirty": state.get("git_dirty", False),
            "git_uncommitted": state.get("git_uncommitted", 0),
            "vector_db_size_mb": state.get("vector_db_size_mb", 0),
            "knowledge_assets": state.get("knowledge_assets", 0),
            "loaded_layers": state.get("loaded_layers", []),
            "recent_errors": state.get("recent_errors", [])
        },
        "session_log": session_log
    }

    ctx_file = BUFFER_DIR / "session_context.json"
    ctx_file.write_text(json.dumps(ctx, ensure_ascii=False, indent=2), encoding="utf-8")
    log(f"会话上下文已写入: {ctx_file}")
    log(f"  session: {session_id}")
    log(f"  mode: {state['mode']}")
    log(f"  issues: {len(ctx['focus']['known_issues'])} 个")
    log(f"  discovered: {len(discovered)} 条")

    # 生成 L2_BOOTSTRAP.md（供 AI 启动时读取）
    generate_l2_bootstrap(ctx)

    return ctx


def show_status():
    ctx = load_previous_context()
    if not ctx:
        log("当前无会话上下文")
        return
    print(json.dumps(ctx, ensure_ascii=False, indent=2))


def main():
    import argparse
    parser = argparse.ArgumentParser(description="会话上下文构建器")
    parser.add_argument("--auto", action="store_true", help="自动模式")
    parser.add_argument("--model", type=str, default=None, help="模型名")
    parser.add_argument("--status", action="store_true", help="仅查看当前上下文")
    args = parser.parse_args()

    if args.status:
        show_status()
        return

    model = args.model
    if model is None and not args.auto:
        model = input(f"模型名 (默认: {detect_current_model()}): ").strip()
    if not model:
        model = detect_current_model()

    build(model)


if __name__ == "__main__":
    main()
