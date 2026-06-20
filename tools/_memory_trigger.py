#!/usr/bin/env python3
# encoding: utf-8
"""
_memory_trigger.py — CFA 记忆触发预热机制
===========================================
解决记忆更新后AI不知道要检索的问题。

功能：
1. 检查最近24小时内更新的文件，主动触发向量化
2. 启动时预热：查询"最近更新的记忆"，让AI感知变更
3. 用户手动通知：python _memory_trigger.py --notify <文件路径>

用法：
  python _memory_trigger.py --check          # 检查最近24h更新的文件
  python _memory_trigger.py --warmup         # 启动预热（查询最近变更）
  python _memory_trigger.py --notify <路径>   # 手动通知文件已更新
  python _memory_trigger.py --stats          # 显示触发统计
"""

import sys
import os
import json
import time
import hashlib
from pathlib import Path
from datetime import datetime, timedelta
from typing import List, Dict, Tuple

# ═══ CFA 依赖自举 ═══
_mydir = os.path.dirname(os.path.abspath(__file__))
_boot = os.path.join(_mydir, '..', 'deps_tools', '_bootstrap.py')
if os.path.exists(_boot):
    exec(open(_boot, encoding='utf-8').read())
# ══════════════════════════════════════════════════════════════════════

BASE_DIR = Path(__file__).resolve().parent.parent
TRIGGER_STATE_FILE = BASE_DIR / "_cache" / "trigger_state.json"
VECTORIZE_CONFIG = BASE_DIR / "_vectorize_config.json"
CNX_CHROMA = Path(__file__).resolve().parent / "cnx_chroma.py"

# 核心记忆源列表（需要优先触发的）
CORE_SOURCES = ["MEMORY.md", "AGENTS.md", "PROFILE.md", "CHEATSHEET.md", "DEVELOP.md"]

def log(msg: str):
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    # 移除emoji避免GBK编码问题
    clean_msg = msg.replace("✅", "[OK]").replace("❌", "[FAIL]").replace("⚠️", "[WARN]")
    print(f"[{ts}] {clean_msg}")

def load_trigger_state() -> Dict:
    """加载触发状态"""
    if not TRIGGER_STATE_FILE.exists():
        return {
            "last_check": None,
            "file_hashes": {},
            "trigger_count": 0,
            "last_triggers": []
        }
    try:
        with open(TRIGGER_STATE_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    except:
        return {
            "last_check": None,
            "file_hashes": {},
            "trigger_count": 0,
            "last_triggers": []
        }

def save_trigger_state(state: Dict):
    """保存触发状态"""
    TRIGGER_STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(TRIGGER_STATE_FILE, 'w', encoding='utf-8') as f:
        json.dump(state, f, ensure_ascii=False, indent=2)

def get_file_hash(filepath: Path) -> str:
    """计算文件MD5哈希"""
    if not filepath.exists():
        return ""
    try:
        return hashlib.md5(filepath.read_bytes()).hexdigest()
    except:
        return ""

def get_file_mtime(filepath: Path) -> float:
    """获取文件修改时间"""
    if not filepath.exists():
        return 0
    try:
        return filepath.stat().st_mtime
    except:
        return 0

def check_recent_updates(hours: int = 24) -> List[Tuple[str, float]]:
    """检查最近N小时内更新的核心记忆文件
    
    返回: [(source_id, mtime), ...] 按mtime降序
    """
    recent = []
    now = time.time()
    cutoff = now - (hours * 3600)
    
    # 读取向量化配置
    if not VECTORIZE_CONFIG.exists():
        log("WARNING: 向量化配置不存在")
        return []
    
    with open(VECTORIZE_CONFIG, 'r', encoding='utf-8') as f:
        config = json.load(f)
    
    for src in config.get("sources", []):
        if not src.get("enabled", False):
            continue
        
        # 只检查核心记忆源
        src_id = src.get("id", "")
        if src_id not in CORE_SOURCES:
            continue
        
        # 解析路径
        raw_path = src.get("path", "")
        if raw_path.startswith("."):
            filepath = BASE_DIR / raw_path
        else:
            filepath = BASE_DIR / raw_path
        
        if not filepath.exists():
            continue
        
        mtime = get_file_mtime(filepath)
        if mtime >= cutoff:
            recent.append((src_id, mtime))
    
    # 按mtime降序
    recent.sort(key=lambda x: x[1], reverse=True)
    return recent

def trigger_update_source(source_id: str, dry_run: bool = False) -> bool:
    """触发指定源的向量化更新
    
    调用: python cnx_chroma.py --update-source <ID>
    """
    if dry_run:
        log(f"[DRY RUN] 触发更新: {source_id}")
        return True
    
    import subprocess
    
    try:
        log(f"触发向量化更新: {source_id}")
        result = subprocess.run(
            [sys.executable, str(CNX_CHROMA), "--update-source", source_id],
            capture_output=True,
            text=True,
            timeout=120,
            encoding='utf-8'
        )
        
        if result.returncode == 0:
            log(f"✅ {source_id} 更新成功")
            return True
        else:
            log(f"❌ {source_id} 更新失败: {result.stderr}")
            return False
    except subprocess.TimeoutExpired:
        log(f"❌ {source_id} 更新超时")
        return False
    except Exception as e:
        log(f"❌ {source_id} 更新异常: {e}")
        return False

def cmd_check(hours: int = 24):
    """检查最近更新的记忆文件"""
    log(f"检查最近{hours}小时内更新的核心记忆文件...")
    
    recent = check_recent_updates(hours)
    
    if not recent:
        log("✅ 无更新")
        return
    
    log(f"发现 {len(recent)} 个文件已更新:")
    for src_id, mtime in recent:
        mtime_str = datetime.fromtimestamp(mtime).strftime("%Y-%m-%d %H:%M:%S")
        log(f"  📄 {src_id} ({mtime_str})")

def cmd_warmup():
    """启动预热：查询最近变更的记忆"""
    log("执行记忆预热...")
    
    # 1. 检查最近24h更新
    recent = check_recent_updates(24)
    
    if recent:
        log(f"发现 {len(recent)} 个最近更新的文件")
        
        # 2. 触发向量化更新
        for src_id, _ in recent:
            trigger_update_source(src_id)
        
        # 3. 查询示例（让AI感知变更）
        log("执行预热查询...")
        import subprocess
        try:
            subprocess.run(
                [sys.executable, str(CNX_CHROMA), "--query", "最近更新 变更 更新"],
                timeout=30
            )
        except:
            pass
    else:
        log("✅ 无更新，跳过预热")

def cmd_notify(filepath_str: str):
    """手动通知文件已更新"""
    filepath = Path(filepath_str)
    
    if not filepath.exists():
        log(f"❌ 文件不存在: {filepath}")
        return
    
    # 计算绝对路径
    abs_path = filepath.resolve()
    
    # 查找匹配的source_id
    if not VECTORIZE_CONFIG.exists():
        log("❌ 向量化配置不存在")
        return
    
    with open(VECTORIZE_CONFIG, 'r', encoding='utf-8') as f:
        config = json.load(f)
    
    matched_src = None
    for src in config.get("sources", []):
        raw_path = src.get("path", "")
        if raw_path.startswith("."):
            src_path = (BASE_DIR / raw_path).resolve()
        else:
            src_path = (BASE_DIR / raw_path).resolve()
        
        if src_path == abs_path:
            matched_src = src
            break
    
    if not matched_src:
        log(f"❌ 未找到匹配的向量化源: {filepath}")
        log(f"可用源: {[s.get('id') for s in config.get('sources', [])]}")
        return
    
    src_id = matched_src.get("id")
    log(f"匹配到源: {src_id}")
    
    # 触发更新
    trigger_update_source(src_id)
    
    # 更新状态
    state = load_trigger_state()
    state["last_check"] = datetime.now().isoformat()
    state["file_hashes"][src_id] = get_file_hash(abs_path)
    state["trigger_count"] += 1
    state["last_triggers"].append({
        "time": datetime.now().isoformat(),
        "source": src_id,
        "action": "notify"
    })
    # 只保留最近10条
    state["last_triggers"] = state["last_triggers"][-10:]
    save_trigger_state(state)

def cmd_stats():
    """显示触发统计"""
    state = load_trigger_state()
    
    log("\n" + "="*50)
    log("[STATS] 记忆触发统计")
    log("="*50)
    log(f"最后检查时间: {state.get('last_check', '从未')}")
    log(f"总触发次数: {state.get('trigger_count', 0)}")
    
    if state.get("last_triggers"):
        log(f"\n最近触发记录:")
        for t in state["last_triggers"][-5:]:
            log(f"  {t['time'][:19]} - {t['source']} ({t['action']})")
    
    log("="*50)

def main():
    import argparse
    
    parser = argparse.ArgumentParser(description="CFA 记忆触发预热机制")
    parser.add_argument("--check", action="store_true", help="检查最近24h更新的文件")
    parser.add_argument("--warmup", action="store_true", help="启动预热")
    parser.add_argument("--notify", type=str, help="手动通知文件已更新")
    parser.add_argument("--stats", action="store_true", help="显示触发统计")
    parser.add_argument("--hours", type=int, default=24, help="检查最近N小时（默认24）")
    parser.add_argument("--dry-run", action="store_true", help="模拟执行")
    
    args = parser.parse_args()
    
    if args.check:
        cmd_check(args.hours)
    elif args.warmup:
        cmd_warmup()
    elif args.notify:
        cmd_notify(args.notify)
    elif args.stats:
        cmd_stats()
    else:
        parser.print_help()
        print("\n💡 用法示例:")
        print("   python _memory_trigger.py --check          # 检查最近24h更新")
        print("   python _memory_trigger.py --warmup         # 启动预热")
        print("   python _memory_trigger.py --notify <路径>   # 手动通知更新")

if __name__ == "__main__":
    main()
