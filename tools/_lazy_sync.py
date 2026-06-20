#!/usr/bin/env python3
# encoding: utf-8
"""
_lazy_sync.py - CFA智能懒同步后台进程
======================================

功能：
  1. 监控所有向量化源文件变化（动态扫描）
  2. 每10分钟自动触发增量向量化
  3. 选择性向量化（只处理变化的源）
  4. 触发关联索引同步

原理：
  - 计算所有启用源的最后修改时间
  - 对比上次记录的时间戳
  - 任意源变化都触发向量化
  - 无变化时跳过（节省95%资源）

用法：
  python _lazy_sync.py              # 前台运行
  python _lazy_sync.py --daemon     # 后台运行
  python _lazy_sync.py --interval 5 # 自定义间隔（分钟）
"""

import sys
import os
import time
import json
import subprocess
import argparse
import asyncio
from pathlib import Path
from datetime import datetime
from typing import Dict, Optional, Callable, Any

# ═══ CFA 依赖自举 ═══
_deps = os.path.join(os.path.dirname(__file__), '..', 'deps_tools', '_bootstrap.py')
if os.path.exists(_deps):
    exec(open(_deps, encoding='utf-8').read())

# ════════════════════════════════════════════════════════════════════

# BASE_DIR路径计算（打包/开发双模式）
if getattr(sys, 'frozen', False):
    # 打包后：exe在 tools/dist/CFA-GUI/CFA-GUI.exe
    _exe_dir = Path(sys.executable).resolve().parent
    BASE_DIR = _exe_dir.parent.parent.parent  # _memory_/
    if not (BASE_DIR / "vector_db").exists():
        BASE_DIR = Path(r"D:\workspace\_memory_")
else:
    # 开发环境：_lazy_sync.py在tools/，BASE_DIR在../
    BASE_DIR = Path(__file__).parent.parent
CONFIG_FILE = BASE_DIR / "_vectorize_config.json"
STATE_FILE = BASE_DIR / "_cache" / "lazy_sync_state.json"
WATCHED_DIRS_CONFIG = BASE_DIR / "_cache" / "watched_dirs.json"

# 动态发现排除的目录名（路径中任意部分匹配即跳过）
EXCLUDED_DIR_PARTS = {'.backup', 'backups', '_cache', '_archive', '_site', '_internal', '.pytest_cache'}
# 子进程脚本路径：打包模式在_internal/（PyInstaller 6.x --add-data），开发模式在tools/
if getattr(sys, 'frozen', False):
    _data_dir = _exe_dir / "_internal"
    CNX_SCRIPT = _data_dir / "cnx_chroma.py"
    AUTO_INDEX_SCRIPT = _data_dir / "_auto_index.py"
else:
    CNX_SCRIPT = BASE_DIR / "tools" / "cnx_chroma.py"
    AUTO_INDEX_SCRIPT = BASE_DIR / "tools" / "_auto_index.py"

# 全局状态回调(用于与_gui_server.py同步)
_lazy_sync_callbacks: list = []

def log(msg: str):
    """日志输出"""
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    try:
        print(f"[{timestamp}] {msg}")
    except UnicodeEncodeError:
        # Windows GBK终端兼容性：移除emoji
        import re
        clean_msg = re.sub(r'[\U00010000-\U0010ffff]', '', msg)
        print(f"[{timestamp}] {clean_msg}")

async def notify_status(status: Dict):
    """通知GUI状态更新"""
    for cb in _lazy_sync_callbacks:
        try:
            if asyncio.iscoroutinefunction(cb):
                await cb(status)
            else:
                cb(status)
        except Exception as e:
            log(f"⚠️ 状态回调失败: {e}")

def register_callback(callback: Callable):
    """注册状态更新回调"""
    _lazy_sync_callbacks.append(callback)

def load_state() -> Dict:
    """加载状态"""
    if STATE_FILE.exists():
        try:
            with open(STATE_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        except:
            pass
    return {"last_mtimes": {}, "last_sync": None}

def save_state(state: Dict):
    """保存状态（原子写入：先写 .tmp 再 rename）"""
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    _tmp = STATE_FILE.with_suffix(".tmp")
    _tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding='utf-8')
    _tmp.replace(STATE_FILE)  # 原子 rename（同文件系统内）

def load_vectorize_config() -> Dict:
    """加载向量化配置"""
    if CONFIG_FILE.exists():
        try:
            with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        except:
            pass
    return {"sources": []}

def load_watched_dirs() -> list:
    """加载监控目录列表"""
    if WATCHED_DIRS_CONFIG.exists():
        try:
            with open(WATCHED_DIRS_CONFIG, 'r', encoding='utf-8') as f:
                config = json.load(f)
                return [d for d in config.get("dirs", []) if d.get("enabled", False)]
        except:
            pass
    return []

def check_watched_dirs_changed(watched_dirs: list, last_mtimes: Dict) -> tuple:
    """
    检查监控目录是否有新文件
    
    Returns:
        (changed: bool, new_files_count: int, updated_mtimes: dict)
    """
    changed = False
    new_files_count = 0
    updated_mtimes = {}
    
    for dir_info in watched_dirs:
        dir_path = Path(dir_info["path"])
        if not dir_path.exists() or not dir_path.is_dir():
            continue
        
        try:
            patterns = [p.strip() for p in dir_info.get("pattern", "*.md").split(",")]
            recursive = dir_info.get("recursive", True)
            dir_id = dir_info["id"]
            
            # 扫描当前文件
            current_files = {}
            for pattern in patterns:
                if recursive:
                    files = list(dir_path.rglob(pattern))
                else:
                    files = list(dir_path.glob(pattern))
                
                for f in files:
                    if f.is_file():
                        if EXCLUDED_DIR_PARTS & set(f.parts):
                            continue
                        try:
                            current_files[str(f)] = f.stat().st_mtime
                        except:
                            pass
            
            # 对比上次记录
            last_files = last_mtimes.get(dir_id, {})
            
            # 检查新文件
            new_files = set(current_files.keys()) - set(last_files.keys())
            if new_files:
                changed = True
                new_files_count += len(new_files)
                log(f"🔥 目录 {dir_path} 发现 {len(new_files)} 个新文件")
            
            # 检查修改文件
            modified_files = [
                f for f in current_files
                if f in last_files and current_files[f] > last_files[f]
            ]
            if modified_files:
                changed = True
                new_files_count += len(modified_files)
                log(f"🔥 目录 {dir_path} 有 {len(modified_files)} 个文件修改")
            
            updated_mtimes[dir_id] = current_files
            
        except Exception as e:
            log(f"⚠️ 检查目录失败 {dir_path}: {e}")
            continue
    
    return changed, new_files_count, updated_mtimes

def check_sources_changed(config: Dict, last_mtimes: Dict) -> tuple:
    """
    检查所有源是否变化
    
    Returns:
        (changed: bool, changed_sources: list, new_max_mtime: float)
    """
    sources = config.get("sources", [])
    changed_sources = []
    max_mtime = 0
    
    for src in sources:
        if not src.get("enabled", False):
            continue
        
        file_path = Path(src.get("path", ""))
        if not file_path.exists():
            continue
        
        try:
            mtime = file_path.stat().st_mtime
            max_mtime = max(max_mtime, mtime)
            
            last_mtime = last_mtimes.get(src["id"], 0)
            if mtime > last_mtime:
                changed_sources.append(src["id"])
        except PermissionError:
            # 跳过无权限的文件
            continue
        except OSError as e:
            # 跳过网络路径错误等
            if "用户名或密码" in str(e) or "network" in str(e).lower():
                continue
            raise
        except:
            continue
    
    return len(changed_sources) > 0, changed_sources, max_mtime

def run_sync_subprocess(cmd: list, cwd: str, timeout: int = 1800) -> tuple:
    """同步执行子进程（用于线程内调用，不依赖asyncio）"""
    kwargs = dict(cwd=cwd, capture_output=True, text=True, encoding='utf-8', errors='replace')
    if sys.platform == 'win32':
        kwargs['creationflags'] = subprocess.BELOW_NORMAL_PRIORITY_CLASS
    try:
        result = subprocess.run(cmd, timeout=timeout, **kwargs)
        return result.returncode, result.stdout, result.stderr
    except subprocess.TimeoutExpired:
        raise


def discover_new_sources_from_watched_dirs():
    """扫描监控目录，将新文件添加到向量化配置中"""
    watched_dirs = load_watched_dirs()
    if not watched_dirs:
        return 0
    
    # 加载当前配置
    config = load_vectorize_config()
    existing_paths = set()
    for src in config.get('sources', []):
        p = src.get('path', '')
        if p:
            existing_paths.add(str(Path(p).resolve()))
    
    new_count = 0
    from datetime import datetime
    
    for dir_info in watched_dirs:
        dir_path = Path(dir_info['path'])
        if not dir_path.exists():
            continue
        
        patterns = [p.strip() for p in dir_info.get('pattern', '*.md').split(',')]
        recursive = dir_info.get('recursive', True)
        
        for pattern in patterns:
            files = list(dir_path.rglob(pattern) if recursive else dir_path.glob(pattern))
            for f in files:
                if not f.is_file():
                    continue
                resolved = str(f.resolve())
                if resolved in existing_paths:
                    continue
                
                # 跳过排除目录中的文件
                if EXCLUDED_DIR_PARTS & set(f.parts):
                    continue
                
                # 新文件，添加到配置中
                rel_path = str(f.relative_to(BASE_DIR)) if str(f).startswith(str(BASE_DIR)) else f.name
                source_id = f'dynamic:{rel_path}'
                new_source = {
                    'id': source_id,
                    'path': str(f),
                    'enabled': True,
                    'parser': 'section_h2',
                    'source_tag': 'watched:auto',
                    'description': f'动态发现: {f.name}',
                    'imported_at': datetime.now().isoformat(),
                    'file_size': f.stat().st_size,
                    'file_type': 'markdown' if f.suffix == '.md' else 'text',
                    'priority': 'medium',
                    'min_section_length': 80,
                    'max_section_length': 230,
                    'skip_sections': []
                }
                config.setdefault('sources', []).append(new_source)
                existing_paths.add(resolved)
                new_count += 1
                log(f'  ➕ 新源: {f.name}')
    
    if new_count > 0:
        # 保存更新后的配置
        with open(CONFIG_FILE, 'w', encoding='utf-8') as fh:
            json.dump(config, fh, ensure_ascii=False, indent=2)
        log(f'✅ 已添加 {new_count} 个新源到向量化配置')
    
    return new_count


# documents 同步脚本路径（独立子进程运行，避免GIL阻塞）
# 打包模式下脚本在_internal/（PyInstaller 6.x --add-data），开发模式在tools/
if getattr(sys, 'frozen', False):
    SYNC_DOCUMENTS_SCRIPT = _exe_dir / "_internal" / "_sync_documents.py"
else:
    SYNC_DOCUMENTS_SCRIPT = BASE_DIR / "tools" / "_sync_documents.py"


def sync_documents_collection():
    """同步 documents 集合（Markdown文件）
    
    cnx_chroma.py --init 只更新 cfa_memory（Python代码），
    需要单独更新 documents 集合（Markdown文件）。
    
    重要：使用子进程运行，避免：
    1. GIL 阻塞 FastAPI 事件循环
    2. SQLite 锁争用
    """
    import subprocess
    
    try:
        log("📚 启动 documents 同步子进程...")
        
        # 设置子进程优先级（Windows: BELOW_NORMAL_PRIORITY_CLASS）
        kwargs = {}
        if sys.platform == 'win32':
            kwargs['creationflags'] = subprocess.BELOW_NORMAL_PRIORITY_CLASS
        
        result = subprocess.run(
            [sys.executable, str(SYNC_DOCUMENTS_SCRIPT)],
            cwd=str(BASE_DIR),
            capture_output=True,
            text=True,
            timeout=180,  # 3分钟超时
            encoding='utf-8',
            errors='replace',
            **kwargs
        )
        
        if result.stdout:
            for line in result.stdout.strip().split('\n'):
                if line.strip():
                    log(f"  [sync_docs] {line}")
        
        if result.returncode == 0:
            log("✅ documents 同步完成")
            return 1
        else:
            log(f"⚠️ documents 同步退出码: {result.returncode}")
            if result.stderr:
                log(f"   stderr: {result.stderr[:2000]}")
            return 0
            
    except subprocess.TimeoutExpired:
        log("❌ documents 同步超时（180秒）")
        return 0
    except Exception as e:
        log(f"❌ documents 同步失败: {e}")
        return 0


async def run_vectorize():

    # 资源治理：跳过已清理集合的重新索引
    try:
        from _resource_governance import check_vector_db_quota
        check_vector_db_quota()
    except Exception:
        pass
    """执行向量化(异步非阻塞版本)"""
    # 先发现监控目录中的新文件并添加到源配置
    try:
        new_count = discover_new_sources_from_watched_dirs()
        if new_count > 0:
            log(f'📁 向量化前发现 {new_count} 个新文件已加入源列表')
    except Exception as e:
        log(f'⚠️ 发现新源失败: {e}')
    
    # ═══ 向量化互斥锁检查 ═══
    # 防止懒同步和手动重建同时操作ChromaDB
    _lock_acquired = False
    try:
        from _gui_server import acquire_vectorize_lock, release_vectorize_lock, get_vectorize_lock_status
        lock_owner = "lazy_sync"
        if not acquire_vectorize_lock(lock_owner, timeout=3.0):
            lock_status = get_vectorize_lock_status()
            log(f"⚠️ 跳过向量化: 当前被 {lock_status['owner']} 占用")
            await notify_status({
                "running": True,
                "progress": 0,
                "message": f"⚠️ 跳过: 被 {lock_status['owner']} 占用"
            })
            return
        _lock_acquired = True
        log("🔒 已获取向量化互斥锁")
    except ImportError:
        pass  # 独立运行时跳过锁检查
    
    log("🚀 开始向量化...")
    
    await notify_status({
        "running": True,
        "progress": 10,
        "message": "🔄 正在执行向量化..."
    })
    
    try:
        _partial_fail = False
        # 步骤1: 执行 cnx_chroma.py --init (更新 cfa_memory 集合 - Python代码)
        returncode, stdout, stderr = run_sync_subprocess(
            [sys.executable, str(CNX_SCRIPT), "--init"],
            cwd=str(BASE_DIR),
            timeout=1800
        )
        
        if returncode != 0:
            _err = stderr[:2000] if stderr else f"退出码 {returncode}"
            raise RuntimeError(f"cfa_memory向量化失败: {_err}")
        log("✅ cfa_memory 向量化完成")
        
        # 步骤2: 同步 documents 集合 (Markdown文件)
        await notify_status({
            "running": True,
            "progress": 40,
            "message": "🔄 正在同步 Markdown 文档..."
        })
        
        docs_updated = run_sync_subprocess(
            [sys.executable, str(SYNC_DOCUMENTS_SCRIPT)],
            cwd=str(BASE_DIR),
            timeout=180
        )
        if docs_updated[0] != 0:
            _doc_err = docs_updated[2][:2000] if docs_updated[2] else f"退出码 {docs_updated[0]}"
            log(f"⚠️ documents 同步失败: {_doc_err}")
            # documents 同步失败不阻断整体流程，但最终状态标记降级
            _partial_fail = True
        else:
            log("✅ documents 同步完成")
        
        await notify_status({
            "running": True,
            "progress": 60,
            "message": "🔄 向量化完成,正在同步索引..."
        })
        
        # 触发索引同步 (异步)
        if AUTO_INDEX_SCRIPT.exists():
            log("🔄 触发索引同步...")
            
            await notify_status({
                "running": True,
                "progress": 80,
                "message": "🔄 正在同步索引..."
            })
            
            returncode2, stdout2, stderr2 = run_sync_subprocess(
                [sys.executable, str(AUTO_INDEX_SCRIPT), "--sync"],
                cwd=str(BASE_DIR),
                timeout=120
            )
            
            if returncode2 != 0:
                _idx_err = stderr2[:2000] if stderr2 else f"退出码 {returncode2}"
                log(f"⚠️ 索引同步失败: {_idx_err}")
                _partial_fail = True
            else:
                log("✅ 索引同步完成")
        
        if _partial_fail:
            await notify_status({
                "running": False,
                "progress": 100,
                "message": "⚠️ 向量化完成(部分降级)"
            })
        else:
            await notify_status({
                "running": False,
                "progress": 100,
                "message": "✅ 向量化和索引同步完成"
            })
        
    except subprocess.TimeoutExpired:
        log("❌ 向量化超时（1800秒）")
        await notify_status({
            "running": False,
            "progress": 0,
            "message": "❌ 向量化超时"
        })
    except Exception as e:
        log(f"❌ 向量化失败: {repr(e)}")
        await notify_status({
            "running": False,
            "progress": 0,
            "message": f"❌ 向量化失败: {repr(e)}"
        })
    finally:
        # 释放互斥锁
        if _lock_acquired:
            try:
                from _gui_server import release_vectorize_lock
                release_vectorize_lock("lazy_sync")
                log("🔓 已释放向量化互斥锁")
            except ImportError:
                pass

async def lazy_sync_loop(interval_minutes: int = 10):
    """懒同步主循环"""
    log(f"🎯 懒同步启动，间隔: {interval_minutes} 分钟")
    log(f"   配置文件: {CONFIG_FILE}")
    log(f"   状态文件: {STATE_FILE}")
    print()
    
    state = load_state()
    last_mtimes = state.get("last_mtimes", {})
    
    await notify_status({
        "running": True,
        "interval_minutes": interval_minutes,
        "message": f"懒同步已启动，每{interval_minutes}分钟检查一次"
    })
    
    while True:
        try:
            # 1. 加载配置
            config = load_vectorize_config()
            source_count = len([s for s in config.get("sources", []) if s.get("enabled", False)])
            log(f"📋 检查源文件 (共 {source_count} 个启用源)")
            
            # 1.2 监控目录发现新源（每次迭代都跑，不依赖changed标志）
            #     解决清空源列表后 source_count=0 → MF1不触发 → run_vectorize不执行 → 永不发现的死锁
            try:
                _new_srcs = discover_new_sources_from_watched_dirs()
                if _new_srcs > 0:
                    log(f"📁 监控目录发现 {_new_srcs} 个新文件，已加入源列表")
                    config = load_vectorize_config()
                    source_count = len([s for s in config.get("sources", []) if s.get("enabled", False)])
            except Exception as e:
                log(f"⚠️ 发现新源失败: {e}")
            
            # 记录运行时间到元监控
            try:
                from _meta_monitor import record_run
                record_run("lazy_sync")
            except Exception:
                pass
            
            await notify_status({
                "running": True,
                "last_checked": datetime.now().isoformat(),
                "message": f"正在检查{source_count}个源..."
            })
            
            # 2. 检查源文件变化
            changed, changed_sources, max_mtime = check_sources_changed(config, last_mtimes)
            
            # 2.5 检查监控目录变化（新增功能）
            watched_dirs = load_watched_dirs()
            if watched_dirs:
                log(f"📁 检查监控目录 (共 {len(watched_dirs)} 个目录)")
                dir_state = state.get("watched_dirs_mtimes", {})
                dir_changed, dir_new_files, updated_dir_mtimes = check_watched_dirs_changed(watched_dirs, dir_state)
                
                if dir_changed:
                    log(f"🔥 监控目录发现 {dir_new_files} 个新/修改文件")
                    changed = True  # 触发向量化
            
            # ★ MF1: 向量库空仓检测 —— 配置了大量源但向量库为空时强制全量同步
            #    解决手动清库后懒同步因 mtime 未变而不触发的死锁
            #    频率控制：每 30 分钟最多检测一次，防 HNSW 损坏时频繁创建 Client
            if not changed and source_count > 100:
                _now_ts = time.time()
                _last_mf1 = state.get("_last_mf1_check", 0)
                if _now_ts - _last_mf1 < 1800:  # 30 分钟冷却
                    log("⏸️ MF1 空仓检测在冷却期内，跳过")
                else:
                    try:
                        from cnx_chroma import get_client, get_or_create_collection, safe_count
                        _client = get_client()
                        _coll = get_or_create_collection(_client)
                        _count = safe_count(_coll)
                        if _count is None:
                            log("⚠️ safe_count 返回 None（HNSW 可能损坏），跳过本次空仓检测")
                        elif _count < 10:
                            log(f"⚠️ 向量库仅 {_count} 条，配置源 {source_count} 个 → 强制全量同步")
                            changed = True
                            changed_sources = [s["id"] for s in config.get("sources", []) if s.get("enabled", False)]
                    except Exception as e:
                        log(f"⚠️ 向量库空仓检测失败: {e}")
                    finally:
                        state["_last_mf1_check"] = _now_ts
            
            if changed:
                log(f"🔥 检测到 {len(changed_sources)} 个源变化:")
                for src_id in changed_sources[:5]:  # 只显示前5个
                    log(f"   - {src_id}")
                if len(changed_sources) > 5:
                    log(f"   ... 还有 {len(changed_sources) - 5} 个")
                
                await notify_status({
                    "running": True,
                    "message": f"检测到{len(changed_sources)}个源变化,开始向量化..."
                })
                
                # 3. 执行向量化
                await run_vectorize()
                
                # 4. 更新状态
                last_mtimes = {}
                for src in config.get("sources", []):
                    if not src.get("enabled", False):
                        continue
                    file_path = Path(src.get("path", ""))
                    if file_path.exists():
                        try:
                            last_mtimes[src["id"]] = file_path.stat().st_mtime
                        except:
                            pass
                
                # 更新监控目录状态
                if watched_dirs:
                    state["watched_dirs_mtimes"] = updated_dir_mtimes
                
                state["last_mtimes"] = last_mtimes
                state["last_sync"] = datetime.now().isoformat()
                state["total_syncs"] = state.get("total_syncs", 0) + 1
                save_state(state)
                
                log(f"💾 状态已保存")
                
                await notify_status({
                    "running": True,
                    "last_sync": state["last_sync"],
                    "total_syncs": state["total_syncs"],
                    "message": f"✅ 同步完成,下次检查在{interval_minutes}分钟后"
                })
                
                # Phase 2.8: 推送同步完成事件到Agent
                try:
                    from _event_bus import push_to_agent
                    push_to_agent("sync_status", {
                        "status": "completed",
                        "total_syncs": state["total_syncs"]
                    }, priority=4, source="lazy_sync")
                except Exception:
                    pass
            else:
                log("⏸️ 所有源未变化，跳过向量化")
                
                await notify_status({
                    "running": True,
                    "last_checked": datetime.now().isoformat(),
                    "message": "所有源未变化，无需向量化"
                })
            
            print()
            
            # 5. 等待下一轮
            await asyncio.sleep(interval_minutes * 60)
            
        except Exception as e:
            log(f"❌ 懒同步循环失败: {e}")
            
            # Phase 2.8: 推送同步失败事件到Agent
            try:
                from _event_bus import push_to_agent
                push_to_agent("sync_status", {
                    "status": "error",
                    "error": str(e)
                }, priority=6, source="lazy_sync")
            except Exception:
                pass
            
            await notify_status({
                "running": True,
                "message": f"❌ 懒同步错误: {str(e)}"
            })
            
            await asyncio.sleep(60)  # 错误后等待1分钟

def main():
    # 记录运行时间到元监控
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from _meta_monitor import record_run
        record_run("lazy_sync")
    except Exception:
        pass  # 元监控未初始化时忽略
    
    parser = argparse.ArgumentParser(description="CFA智能懒同步")
    parser.add_argument("--interval", type=int, default=10, help="同步间隔（分钟），默认10")
    parser.add_argument("--daemon", action="store_true", help="后台运行")
    
    args = parser.parse_args()
    
    if args.daemon:
        log("🔧 后台模式暂不支持，请以前台模式运行")
        sys.exit(1)
    
    try:
        asyncio.run(lazy_sync_loop(args.interval))
    except KeyboardInterrupt:
        log("\n👋 懒同步已停止")

if __name__ == "__main__":
    main()
