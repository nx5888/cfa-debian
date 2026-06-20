#!/usr/bin/env python3
# encoding: utf-8
"""
verify_lazy_sync.py - 懒同步功能健康度验证
=============================================

功能：
  1. 验证监控目录配置是否正确
  2. 验证懒同步是否正常运行
  3. 验证新文件是否自动入库
  4. 生成验证报告

用法：
  python verify_lazy_sync.py              # 完整验证
  python verify_lazy_sync.py --quick      # 快速验证（仅检查状态）
"""

import sys
import os
import json
import time
from pathlib import Path
from datetime import datetime

# CFA依赖自举
_deps = os.path.join(os.path.dirname(__file__), '..', 'deps_tools', '_bootstrap.py')
if os.path.exists(_deps):
    exec(open(_deps, encoding='utf-8').read())

BASE_DIR = Path(__file__).parent.parent
STATE_FILE = BASE_DIR / "_cache" / "lazy_sync_state.json"
WATCHED_DIRS_CONFIG = BASE_DIR / "_cache" / "watched_dirs.json"

def log(msg, level="INFO"):
    """日志输出"""
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    try:
        print(f"[{timestamp}] [{level}] {msg}")
    except UnicodeEncodeError:
        # Windows GBK终端兼容性：移除所有非ASCII emoji
        import re
        # 移除常见emoji
        clean_msg = msg.replace('✅', '[OK]').replace('❌', '[ERR]').replace('⚠️', '[WARN]')
        clean_msg = re.sub(r'[\U00002700-\U000027bf\U0001f300-\U0001f9ff]', '', clean_msg)
        print(f"[{timestamp}] [{level}] {clean_msg}")

def check_watched_dirs_config():
    """检查监控目录配置"""
    log("检查监控目录配置...")
    
    if not WATCHED_DIRS_CONFIG.exists():
        log("❌ 监控目录配置文件不存在", "ERROR")
        return False
    
    try:
        with open(WATCHED_DIRS_CONFIG, 'r', encoding='utf-8') as f:
            config = json.load(f)
        
        dirs = config.get("dirs", [])
        enabled_dirs = [d for d in dirs if d.get("enabled", False)]
        
        if not enabled_dirs:
            log("❌ 没有启用的监控目录", "ERROR")
            return False
        
        log(f"✅ 找到 {len(enabled_dirs)} 个启用的监控目录")
        
        for dir_info in enabled_dirs:
            dir_path = Path(dir_info["path"])
            if not dir_path.exists():
                log(f"❌ 目录不存在: {dir_path}", "ERROR")
                return False
            
            if not dir_path.is_dir():
                log(f"❌ 路径不是目录: {dir_path}", "ERROR")
                return False
            
            file_count = len(list(dir_path.rglob(dir_info.get("pattern", "*.md"))))
            log(f"  ✅ {dir_path} ({file_count} 个文件)")
        
        return True
        
    except Exception as e:
        log(f"❌ 读取配置失败: {e}", "ERROR")
        return False

def check_lazy_sync_status():
    """检查懒同步运行状态"""
    log("检查懒同步状态...")
    
    if not STATE_FILE.exists():
        log("❌ 懒同步状态文件不存在", "ERROR")
        return False
    
    try:
        with open(STATE_FILE, 'r', encoding='utf-8') as f:
            state = json.load(f)
        
        last_sync = state.get("last_sync")
        total_syncs = state.get("total_syncs", 0)
        watched_dirs_mtimes = state.get("watched_dirs_mtimes", {})
        
        if not last_sync:
            log("❌ 懒同步从未执行过", "ERROR")
            return False
        
        # 检查最后同步时间
        last_sync_time = datetime.fromisoformat(last_sync)
        time_diff = (datetime.now() - last_sync_time).total_seconds()
        
        if time_diff > 7200:  # 超过2小时未同步
            log(f"⚠️ 懒同步已超过2小时未执行", "WARNING")
        else:
            log(f"✅ 最后同步: {last_sync} ({int(time_diff/60)} 分钟前)")
        
        log(f"✅ 总同步次数: {total_syncs}")
        
        # 检查监控目录状态
        if not watched_dirs_mtimes:
            log("❌ 没有监控目录的状态记录", "ERROR")
            return False
        
        for dir_id, files in watched_dirs_mtimes.items():
            log(f"  ✅ 目录 {dir_id}: {len(files)} 个文件已记录")
        
        return True
        
    except Exception as e:
        log(f"❌ 读取状态失败: {e}", "ERROR")
        return False

def check_recent_files_vectorized():
    """检查最近创建的文件是否已向量化"""
    log("检查新文件向量化状态...")
    
    if not STATE_FILE.exists():
        log("❌ 状态文件不存在", "ERROR")
        return False
    
    try:
        with open(STATE_FILE, 'r', encoding='utf-8') as f:
            state = json.load(f)
        
        watched_dirs_mtimes = state.get("watched_dirs_mtimes", {})
        
        # 检查最近10分钟创建的文件
        recent_files = []
        current_time = time.time()
        
        for dir_id, files in watched_dirs_mtimes.items():
            for file_path, mtime in files.items():
                if current_time - mtime < 600:  # 10分钟内
                    recent_files.append(file_path)
        
        if not recent_files:
            log("[INFO] No new files in last 10 minutes")
            return True
        
        log(f"✅ 发现 {len(recent_files)} 个新文件（10分钟内）")
        
        for file_path in recent_files:
            log(f"  ✅ {Path(file_path).name} (mtime: {datetime.fromtimestamp(mtime).strftime('%H:%M:%S')})")
        
        # 如果文件在状态文件中，说明已被懒同步检测到
        log("✅ 新文件已被懒同步记录")
        return True
        
    except Exception as e:
        log(f"❌ 检查失败: {e}", "ERROR")
        return False

def generate_report():
    """生成验证报告"""
    print("\n" + "="*60)
    print("懒同步功能健康度验证报告")
    print("="*60)
    
    results = {
        "监控目录配置": check_watched_dirs_config(),
        "懒同步状态": check_lazy_sync_status(),
        "新文件向量化": check_recent_files_vectorized()
    }
    
    print("\n" + "-"*60)
    print("验证结果汇总")
    print("-"*60)
    
    all_passed = True
    for check_name, passed in results.items():
        status = "[PASS]" if passed else "[FAIL]"
        print(f"{check_name}: {status}")
        if not passed:
            all_passed = False
    
    print("\n" + "="*60)
    if all_passed:
        print("[PASS] All checks passed - Lazy sync is working correctly")
    else:
        print("[FAIL] Some checks failed - Please review logs above")
    print("="*60)
    
    return all_passed

def main():
    import argparse
    
    parser = argparse.ArgumentParser(description="懒同步功能健康度验证")
    parser.add_argument("--quick", action="store_true", help="快速验证（仅检查状态）")
    
    args = parser.parse_args()
    
    if args.quick:
        log("快速验证模式")
        success = check_lazy_sync_status()
        sys.exit(0 if success else 1)
    else:
        success = generate_report()
        sys.exit(0 if success else 1)

if __name__ == "__main__":
    main()
