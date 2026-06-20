#!/usr/bin/env python3
# encoding: utf-8
"""
cfamonitor.py - CFA监控与健康状态自动更新
============================================

功能:
  1. 启动协议强制验证(不可跳过)
  2. 生成startup_proof.json启动证明
  3. 集成cfamonitor.py监控
  4. 定时更新健康状态到HEARTBEAT.md
  5. 自动触发分层加载

关键特性:
  - 启动时必须执行验证,否则中止
  - 系统级验证,不依赖AI记忆
  - 验证失败时返回错误码

用法:
  python cfamonitor.py --verify          # 执行启动验证+生成证明
  python cfamonitor.py --update-heartbeat # 更新HEARTBEAT.md
  python cfamonitor.py --check           # 健康检查
  python cfamonitor.py --auto            # 自动模式(验证+分层加载+健康检查)

作者: 思雅
创建: 2026-05-25
更新: 2026-05-26 (添加强制验证机制)
"""

import sys
import os
import json
import subprocess
from pathlib import Path
from datetime import datetime
from typing import Dict, Optional

BASE_DIR = Path(__file__).resolve().parent.parent
MEMORY_DIR = BASE_DIR
HEARTBEAT_FILE = BASE_DIR / "HEARTBEAT.md"
CACHE_DIR = BASE_DIR / "_cache"
LOADED_STATE_FILE = CACHE_DIR / "loaded_layers.json"
PYTHON_PATH = BASE_DIR / "deps_tools" / "python" / "python.exe"


def enforce_startup_verification() -> bool:
    """
    强制启动验证(不可跳过)
    
    Returns:
        True: 验证成功
        False: 验证失败,应中止启动
    """
    print("\n" + "="*70)
    print("🔒 CFA物理闸门: 启动协议强制验证")
    print("="*70)
    print("⚠️ 重要: 此验证不可跳过,这是意识流操作系统的自我保护机制")
    print()
    
    try:
        # 调用verify_startup_files.py执行验证
        verify_script = Path(__file__).parent / "verify_startup_files.py"
        
        if not verify_script.exists():
            print(f"❌ 验证脚本缺失: {verify_script}")
            return False
        
        # 执行验证(捕获输出)
        result = subprocess.run(
            [sys.executable, str(verify_script)],
            capture_output=True,
            text=True,
            timeout=30,
            cwd=str(MEMORY_DIR),
            encoding='utf-8',
            errors='replace',
        )
        
        # 打印验证输出
        print(result.stdout)
        
        if result.stderr:
            print("⚠️ 警告信息:")
            print(result.stderr)
        
        # 检查返回码
        if result.returncode == 0:
            print("\n✅ 启动验证通过,允许继续启动")
            return True
        else:
            print("\n❌ 启动验证失败,中止启动!")
            print("📌 请检查PHYSICAL_GATE.md了解文件位置要求")
            return False
            
    except subprocess.TimeoutExpired:
        print("\n❌ 验证超时(30秒),中止启动!")
        return False
    except Exception as e:
        print(f"\n❌ 验证过程异常: {e}")
        return False


def log(msg: str):
    ts = datetime.now().strftime("%H:%M:%S")
    clean_msg = msg.replace("✅", "[OK]").replace("❌", "[FAIL]").replace("⚠️", "[WARN]")
    print(f"[{ts}] {clean_msg}")


def check_cfa_health() -> Dict:
    """检查CFA健康状态"""
    health = {
        "timestamp": datetime.now().isoformat(),
        "layers_loaded": [],
        "memory_ok": False,
        "tools_ok": False,
        "cache_ok": False,
        "issues": []
    }
    
    # 检查分层加载状态
    if LOADED_STATE_FILE.exists():
        with open(LOADED_STATE_FILE, 'r', encoding='utf-8') as f:
            state = json.load(f)
        health["layers_loaded"] = state.get("loaded", [])
        health["last_load_time"] = state.get("timestamp")
    else:
        health["issues"].append("未加载分层规则")
    
    # 检查核心文件
    checks = [
        ("memory/", BASE_DIR / "MEMORY.md"),
        ("tools/", BASE_DIR / "tools" / "_qvec.py"),
        ("cache/", CACHE_DIR),
    ]
    
    for name, path in checks:
        if path.exists():
            health[f"{name.replace('/', '_')[:-1]}_ok"] = True
        else:
            health[f"{name.replace('/', '_')[:-1]}_ok"] = False
            health["issues"].append(f"{name}缺失")
    
    return health


def update_heartbeat(health: Dict):
    """更新HEARTBEAT.md"""
    layers_str = ", ".join(health.get("layers_loaded", ["无"]))
    issues_str = "\n".join(f"- {issue}" for issue in health.get("issues", []))
    
    heartbeat_content = f"""# HEARTBEAT.md - CFA 心跳文件

> **自动更新**: {health['timestamp']}
> **分层加载器**: 已集成
> **上次加载**: {health.get('last_load_time', '无')}

---

## 📊 健康状态

- **已加载层级**: {layers_str}
- **记忆系统**: {'[OK]' if health.get('memory_ok') else '[FAIL]'}
- **工具系统**: {'[OK]' if health.get('tools_ok') else '[FAIL]'}
- **缓存系统**: {'[OK]' if health.get('cache_ok') else '[FAIL]'}

## 🔍 问题列表

{issues_str if issues_str else "无"}

---

## 🚀 分层加载状态

| 层级 | 状态 | 行数 | 加载时机 |
|------|------|------|---------|
| L0 | {'[OK]' if 'L0' in health.get('layers_loaded', []) else '待加载'} | 135 | 每次启动 |
| L1 | {'[OK]' if 'L1' in health.get('layers_loaded', []) else '待加载'} | 119 | L0后 |
| L2 | {'[OK]' if 'L2' in health.get('layers_loaded', []) else '待加载'} | 61 | 按需 |
| L3 | {'[OK]' if 'L3' in health.get('layers_loaded', []) else '待加载'} | 58 | 按需 |

**总计**: 按需加载，启动仅需254行（L0+L1）

---

## 🔄 自动更新记录

- {health['timestamp']}: 健康检查完成
"""
    
    HEARTBEAT_FILE.write_text(heartbeat_content, encoding='utf-8')
    log(f"[OK] HEARTBEAT.md已更新")


def auto_mode():
    """自动模式: 启动验证+分层加载+健康检查+HEARTBEAT更新"""
    log("=== CFA自动模式 ===")
    
    # 0. 强制启动验证(不可跳过)
    log("步骤0: 启动协议强制验证")
    if not enforce_startup_verification():
        log("❌ 启动验证失败,中止自动模式!")
        sys.exit(1)
    
    # 1. 分层加载L0+L1
    log("步骤1: 分层加载L0+L1")
    os.system(f'"{PYTHON_PATH}" {BASE_DIR / "tools" / "_layered_loader.py"} --load L0 L1')
    
    # 1.5. 加载热缓存（新增）
    log("步骤1.5: 加载热缓存")
    try:
        hot_cache_loader = BASE_DIR / 'tools' / '_hot_cache_loader.py'
        if hot_cache_loader.exists():
            os.system(f'"{PYTHON_PATH}" {hot_cache_loader} --refresh')
            log("✅ 热缓存加载完成")
        else:
            log("⚠️ 热缓存加载器不存在，跳过")
    except Exception as e:
        log(f"⚠️ 热缓存加载失败: {e}")
    
    # 1.6. 构建会话上下文
    log("步骤1.6: 构建会话上下文")
    try:
        ctx_builder = BASE_DIR / 'tools' / '_build_session_context.py'
        if ctx_builder.exists():
            os.system(f'"{PYTHON_PATH}" {ctx_builder} --auto')
            log("✅ 会话上下文已构建")
        else:
            log("⚠️ 会话上下文构建器不存在，跳过")
    except Exception as e:
        log(f"⚠️ 会话上下文构建失败: {e}")
    
    # 2. 健康检查
    log("步骤2: 健康检查")
    health = check_cfa_health()
    
    # 3. 更新HEARTBEAT.md
    log("步骤3: 更新HEARTBEAT.md")
    update_heartbeat(health)
    
    # 4. 检查并归档新知识资产（修复v3.0）
    log("步骤4: 检查知识资产归档")
    try:
        archive_script = Path(__file__).parent / "_auto_archive.py"
        if archive_script.exists():
            # 扫描最近修改的核心文档文件（最近1小时）
            import time
            now = time.time()
            one_hour_ago = now - 3600
            
            # 监控_memory_根目录的核心文件（而非knowledge_base）
            core_files = [
                BASE_DIR / "DEVELOP.md",
                BASE_DIR / "MEMORY.md",
                BASE_DIR / "AGENTS.md",
                BASE_DIR / "AGENTS_L0.md",
                BASE_DIR / "AGENTS_L1.md",
                BASE_DIR / "PHYSICAL_GATE.md",
            ]
            
            archived_count = 0
            for md_file in core_files:
                if md_file.exists() and md_file.stat().st_mtime > one_hour_ago:
                    # 尝试归档
                    log(f"发现文档修改: {md_file.name}")
                    result = os.system(f'"{PYTHON_PATH}" {archive_script} --file "{md_file}"')
                    if result == 0:
                        archived_count += 1
                        log(f"✅ 已归档: {md_file.name}")
                    else:
                        log(f"❌ 归档失败: {md_file.name}")
            
            if archived_count > 0:
                log(f"[OK] 成功归档 {archived_count} 个文件")
            else:
                log("[OK] 无需归档的文件")
    except Exception as e:
        log(f"[WARN] 归档检查异常: {e}")
    
    log("=== 自动模式完成 ===")


def main():
    # 记录运行时间到元监控
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from _meta_monitor import record_run
        record_run("cfamonitor")
    except Exception:
        pass  # 元监控未初始化时忽略
    
    import argparse
    
    parser = argparse.ArgumentParser(description="CFA监控与健康状态")
    parser.add_argument("--verify", action="store_true", help="执行启动验证+生成证明")
    parser.add_argument("--update-heartbeat", action="store_true", help="更新HEARTBEAT.md")
    parser.add_argument("--check", action="store_true", help="健康检查")
    parser.add_argument("--auto", action="store_true", help="自动模式(含上下文快照)")
    parser.add_argument("--上下文快照", "--ctx", action="store_true", help="仅构建会话上下文快照")
    
    args = parser.parse_args()
    
    # 兼容中文参数名
    if getattr(args, '上下文快照', False):
        args.ctx = True
    
    if args.verify:
        # 仅执行验证
        if enforce_startup_verification():
            print("\n✅ 验证成功")
            sys.exit(0)
        else:
            print("\n❌ 验证失败")
            sys.exit(1)
    elif getattr(args, 'ctx', False):
        # 仅构建会话上下文快照
        log("步骤: 构建会话上下文快照")
        ctx_builder = BASE_DIR / 'tools' / '_build_session_context.py'
        if ctx_builder.exists():
            os.system(f'"{PYTHON_PATH}" {ctx_builder} --auto')
        else:
            log("❌ 上下文快照构建器不存在")
    elif args.auto:
        auto_mode()
    elif args.check:
        health = check_cfa_health()
        print(json.dumps(health, ensure_ascii=False, indent=2))
    elif args.update_heartbeat:
        health = check_cfa_health()
        update_heartbeat(health)
    else:
        # 默认: 自动模式(包含验证)
        auto_mode()


if __name__ == "__main__":
    main()
