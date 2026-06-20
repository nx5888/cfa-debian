#!/usr/bin/env python3
# encoding: utf-8
"""
_layered_loader.py - CFA分层加载器
==================================

功能：
  按L0→L1→L2→L3顺序分层加载AGENTS规则
  避免全量加载导致Token耗尽
  当前启动加载总量: 254行(L0+L1)

用法：
  python _layered_loader.py --load-all     # 加载所有层
  python _layered_loader.py --load L0 L1   # 加载指定层
  python _layered_loader.py --status       # 查看加载状态

作者：思雅
创建：2026-05-25
"""

import sys
import os
import json
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Optional

BASE_DIR = Path(__file__).resolve().parent.parent
LAYERS = ["L0", "L1", "L2", "L3"]
LAYER_FILES = {
    "L0": "AGENTS_L0.md",
    "L1": "AGENTS_L1.md",
    "L2": "AGENTS_L2.md",
    "L3": "AGENTS_L3.md",
}
LOADED_STATE_FILE = BASE_DIR / "_cache" / "loaded_layers.json"


def log(msg: str):
    ts = datetime.now().strftime("%H:%M:%S")
    clean_msg = msg.replace("✅", "[OK]").replace("❌", "[FAIL]").replace("⚠️", "[WARN]")
    print(f"[{ts}] {clean_msg}")


def load_layer(layer: str) -> Optional[str]:
    """加载指定层级"""
    if layer not in LAYER_FILES:
        log(f"[WARN] 未知层级: {layer}")
        return None
    
    layer_file = BASE_DIR / LAYER_FILES[layer]
    if not layer_file.exists():
        log(f"[WARN] 层级文件不存在: {layer_file}")
        return None
    
    content = layer_file.read_text(encoding='utf-8')
    lines = content.count('\n')
    log(f"[OK] 加载{layer}: {LAYER_FILES[layer]} ({lines}行)")
    
    return content


def get_loaded_state() -> Dict:
    """获取加载状态"""
    if LOADED_STATE_FILE.exists():
        with open(LOADED_STATE_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    return {"loaded": [], "timestamp": None}


def save_loaded_state(state: Dict):
    """保存加载状态"""
    LOADED_STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(LOADED_STATE_FILE, 'w', encoding='utf-8') as f:
        json.dump(state, f, ensure_ascii=False, indent=2)


def load_layers(layers: List[str] = None) -> Dict[str, str]:
    """加载多个层级"""
    if layers is None:
        layers = LAYERS
    
    loaded_content = {}
    loaded_list = []
    
    for layer in layers:
        content = load_layer(layer)
        if content:
            loaded_content[layer] = content
            loaded_list.append(layer)
    
    # 保存状态
    state = {
        "loaded": loaded_list,
        "timestamp": datetime.now().isoformat(),
        "total_lines": sum(len(c.split('\n')) for c in loaded_content.values())
    }
    save_loaded_state(state)
    
    log(f"[OK] 加载完成: {', '.join(loaded_list)} (共{state['total_lines']}行)")
    
    return loaded_content


def load_hot_cache() -> bool:
    """加载热缓存"""
    hot_cache_file = BASE_DIR / "HOT_CACHE.md"
    hot_cache_loader = BASE_DIR / "tools" / "_hot_cache_loader.py"
    
    if not hot_cache_file.exists():
        log("[WARN] 热缓存文件不存在")
        return False
    
    # 检查是否需要刷新（超过1天）
    state_file = BASE_DIR / "_cache" / "hot_cache_loaded.json"
    need_refresh = True
    
    if state_file.exists():
        try:
            import json
            from datetime import datetime, timedelta
            with open(state_file, 'r', encoding='utf-8') as f:
                state = json.load(f)
            last_load = datetime.fromisoformat(state.get("last_load", "2000-01-01"))
            if datetime.now() - last_load < timedelta(days=1):
                need_refresh = False
                log("热缓存已加载（24小时内）")
                return True
        except Exception:
            pass
    
    # 调用热缓存加载器
    if hot_cache_loader.exists():
        try:
            import subprocess
            import sys
            result = subprocess.run(
                [sys.executable, str(hot_cache_loader), "--refresh"],
                capture_output=True,
                text=True,
                timeout=30,
                encoding='utf-8',
                errors='replace'
            )
            if result.returncode == 0:
                log("✅ 热缓存加载完成")
                return True
            else:
                log(f"[WARN] 热缓存加载失败: {result.stderr}")
                return False
        except Exception as e:
            log(f"[WARN] 热缓存加载异常: {e}")
            return False
    
    # 降级：直接读取热缓存文件
    if hot_cache_file.exists():
        content = hot_cache_file.read_text(encoding='utf-8')
        lines = content.count('\n')
        log(f"热缓存已存在: {lines}行")
        return True
    
    return False


def check_required_layers() -> List[str]:
    """检查必需层（L0+L1）是否已加载"""
    state = get_loaded_state()
    loaded = state.get("loaded", [])
    
    required = ["L0", "L1"]
    missing = [l for l in required if l not in loaded]
    
    return missing


def main():
    import argparse
    
    parser = argparse.ArgumentParser(description="CFA分层加载器")
    parser.add_argument("--load-all", action="store_true", help="加载所有层")
    parser.add_argument("--load", nargs="+", help="加载指定层（L0 L1 L2 L3）")
    parser.add_argument("--status", action="store_true", help="查看加载状态")
    parser.add_argument("--hot-cache", action="store_true", help="仅加载热缓存")
    
    args = parser.parse_args()
    
    if args.hot_cache:
        load_hot_cache()
    elif args.status:
        state = get_loaded_state()
        log(f"加载状态: {', '.join(state.get('loaded', ['无']))}")
        log(f"时间: {state.get('timestamp', '无')}")
        log(f"总行数: {state.get('total_lines', 0)}")
        # 热缓存状态
        hot_cache_state_file = BASE_DIR / "_cache" / "hot_cache_loaded.json"
        if hot_cache_state_file.exists():
            import json
            with open(hot_cache_state_file, 'r', encoding='utf-8') as f:
                hc_state = json.load(f)
            log(f"热缓存: {hc_state.get('entries_count', 0)} 条, 最后加载: {hc_state.get('last_load', '无')}")
    elif args.load:
        load_layers(args.load)
    elif args.load_all:
        load_layers(LAYERS)
        # 同时加载热缓存
        load_hot_cache()
    else:
        # 默认加载L0+L1（启动必需）+ 热缓存
        missing = check_required_layers()
        if missing:
            log(f"加载必需层: {', '.join(missing)}")
            load_layers(missing)
        else:
            log("必需层已加载")
        # 加载热缓存
        load_hot_cache()


if __name__ == "__main__":
    main()
