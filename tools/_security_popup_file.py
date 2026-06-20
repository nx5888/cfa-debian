#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
_security_popup_file.py — 智能弹窗拦截 + 文件风险隔离
=====================================================
基于 Qwen3.7-Max 千问三问审计修正后的实现。
"""
import os, json, time, hashlib, shutil, logging
from pathlib import Path
from datetime import datetime

BASE = Path(__file__).resolve().parent.parent
QUARANTINE_DIR = BASE / "_quarantine"
BLOCK_LIST_FILE = BASE / "_cache" / "ad_block_list.json"
KILL_LOG_FILE = BASE / "_cache" / "popup_kill_log.json"

logger = logging.getLogger("cfa.security")

# ═══════════════════════════════════════════════════════════════
# 弹窗拦截 (Qwen审计修正：交易感知+窗口类验证+异常安全)
# ═══════════════════════════════════════════════════════════════

def load_block_list() -> dict:
    """加载拦截配置"""
    default = {
        "enabled": False,
        "blocked_processes": ["FlashHelperService.exe", "YunDetectService.exe"],
        "blocked_titles": ["双11", "红包", "优惠券", "游戏推荐", "热点资讯"],
        "whitelist": ["chrome.exe", "msedge.exe", "Code.exe", "OpenCode.exe", 
                      "python.exe", "pythonw.exe", "explorer.exe", "cmd.exe"],
        "trading_safe_mode": True,  # 交易时段仅记录不关闭
        "max_kills_per_hour": 20,
    }
    if BLOCK_LIST_FILE.exists():
        try:
            return json.loads(BLOCK_LIST_FILE.read_text(encoding="utf-8"))
        except: pass
    return default


def save_block_list(cfg: dict):
    BLOCK_LIST_FILE.parent.mkdir(parents=True, exist_ok=True)
    BLOCK_LIST_FILE.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")


def scan_and_kill_popups() -> dict:
    """扫描并拦截弹窗（Qwen修正：交易感知+异常安全+窗口类验证）"""
    cfg = load_block_list()
    if not cfg.get("enabled"):
        return {"status": "disabled", "killed": 0}
    
    result = {"status": "ok", "killed": 0, "details": []}
    
    # 交易时段降级：仅记录不关闭
    trading_safe = cfg.get("trading_safe_mode", True)
    try:
        from _rts_source import is_trading_time
        in_trading = is_trading_time()
    except:
        in_trading = False
    
    if in_trading and trading_safe:
        return {"status": "trading_safe_mode", "killed": 0, "detail": "交易时段，仅监控不拦截"}
    
    # 频率限制
    try:
        if KILL_LOG_FILE.exists():
            history = json.loads(KILL_LOG_FILE.read_text(encoding="utf-8"))
            recent = [h for h in history if time.time() - h.get("ts", 0) < 3600]
            if len(recent) >= cfg.get("max_kills_per_hour", 20):
                return {"status": "rate_limited", "killed": 0, "detail": "超时频限制"}
        else:
            history = []
    except:
        history = []
    
    # 核心拦截逻辑 (ctypes + 异常安全)
    try:
        import ctypes
        from ctypes import wintypes
        
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        
        blocked_procs = set(p.lower() for p in cfg.get("blocked_processes", []))
        blocked_titles = cfg.get("blocked_titles", [])
        whitelist = set(p.lower() for p in cfg.get("whitelist", []))
        
        # 回调函数（Qwen修正：必须try-except BaseException）
        WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
        
        def enum_callback(hwnd, lparam):
            try:
                # 仅处理可见窗口
                if not user32.IsWindowVisible(hwnd):
                    return True
                
                # 获取窗口标题
                length = user32.GetWindowTextLengthW(hwnd)
                if length == 0:
                    return True
                buf = ctypes.create_unicode_buffer(length + 1)
                user32.GetWindowTextW(hwnd, buf, length + 1)
                title = buf.value
                
                # 获取进程名
                pid = wintypes.DWORD()
                user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                proc_name = "unknown"
                try:
                    import psutil
                    proc_name = psutil.Process(pid.value).name().lower()
                except:
                    pass
                
                # 白名单放行
                if proc_name in whitelist:
                    return True
                
                # 窗口类验证（Qwen修正：仅关闭Dialog/Button类）
                class_buf = ctypes.create_unicode_buffer(256)
                user32.GetClassNameW(hwnd, class_buf, 256)
                wnd_class = class_buf.value.lower()
                valid_classes = {'#32770', 'button', 'static', 'edit', 'combobox'}
                
                should_kill = False
                if proc_name in blocked_procs:
                    should_kill = True
                elif any(kw in title for kw in blocked_titles):
                    should_kill = True
                
                if should_kill and wnd_class not in valid_classes:
                    # 非标准窗口类，仅记录不关闭（Qwen修正：防止误杀交易软件）
                    result["details"].append({"action": "logged_only", "title": title[:50], "proc": proc_name, "class": wnd_class})
                    return True
                
                if should_kill:
                    # 10秒去重
                    for h in history:
                        if h.get("title") == title and time.time() - h.get("ts", 0) < 10:
                            return True
                    
                    user32.PostMessageW(hwnd, 0x0010, 0, 0)  # WM_CLOSE
                    history.append({"ts": time.time(), "title": title[:50], "proc": proc_name})
                    result["killed"] += 1
                    result["details"].append({"action": "killed", "title": title[:50], "proc": proc_name})
            except BaseException as e:
                logger.error(f"Popup enum callback error: {e}")
            return True
        
        callback = WNDENUMPROC(enum_callback)
        user32.EnumWindows(callback, 0)
        
    except ImportError:
        result["status"] = "ctypes_unavailable"
    except Exception as e:
        result["status"] = "error"
        result["error"] = str(e)[:200]
    
    # 保存历史
    try:
        KILL_LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
        KILL_LOG_FILE.write_text(json.dumps(history[-100:], ensure_ascii=False, indent=2), encoding="utf-8")
    except: pass
    
    return result


# ═══════════════════════════════════════════════════════════════
# 文件隔离 (Qwen审计修正：原子移动+事务元数据+权限保护)
# ═══════════════════════════════════════════════════════════════

def quarantine_file(filepath: str, reason: str = "") -> dict:
    """隔离文件到隔离区"""
    src = Path(filepath)
    if not src.exists():
        return {"status": "error", "msg": "文件不存在"}
    
    # 安全检查：禁止隔离系统和CFA文件
    src_str = str(src).lower()
    if src_str.startswith(r"c:\windows") or "_memory_" in src_str:
        return {"status": "error", "msg": "禁止隔离系统或CFA文件"}
    
    # 文件锁预检（Qwen修正）
    try:
        with open(src, "rb") as f:
            pass
    except:
        return {"status": "error", "msg": "文件被占用，无法隔离"}
    
    # 计算哈希
    with open(src, "rb") as f:
        file_hash = hashlib.sha256(f.read()).hexdigest()[:16]
    
    # 创建隔离目录
    ts = int(time.time())
    dest_dir = QUARANTINE_DIR / f"{file_hash}_{ts}"
    dest_dir.mkdir(parents=True, exist_ok=True)
    
    # 写入元数据（先tmp后rename—Qwen修正：事务性）
    meta = {"source": str(src), "hash": file_hash, "reason": reason, "quarantined_at": datetime.now().isoformat(), "size": src.stat().st_size}
    meta_tmp = dest_dir / "meta.json.tmp"
    meta_tmp.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    meta_tmp.rename(dest_dir / "meta.json")
    
    # 原子移动文件（Qwen修正：用rename代替复制+删除）
    try:
        shutil.move(str(src), str(dest_dir / src.name))
        return {"status": "ok", "hash": file_hash, "quarantined": str(dest_dir / src.name)}
    except OSError:
        # 跨卷移动失败，回退到复制+删除
        shutil.copy2(str(src), str(dest_dir / src.name))
        os.remove(str(src))
        return {"status": "ok", "hash": file_hash, "quarantined": str(dest_dir / src.name), "note": "跨卷复制"}
    except Exception as e:
        meta_tmp.unlink(missing_ok=True)
        return {"status": "error", "msg": str(e)}


def list_quarantine() -> list:
    """列出所有隔离文件"""
    if not QUARANTINE_DIR.exists():
        return []
    result = []
    for d in sorted(QUARANTINE_DIR.iterdir(), key=lambda x: x.stat().st_mtime, reverse=True):
        if d.is_dir():
            meta_file = d / "meta.json"
            if meta_file.exists():
                try:
                    meta = json.loads(meta_file.read_text(encoding="utf-8"))
                    meta["dir"] = str(d)
                    result.append(meta)
                except: pass
    return result


def restore_file(file_hash: str) -> dict:
    """恢复隔离文件到原路径"""
    for d in QUARANTINE_DIR.iterdir():
        if d.is_dir() and d.name.startswith(file_hash):
            meta_file = d / "meta.json"
            if not meta_file.exists():
                continue
            meta = json.loads(meta_file.read_text(encoding="utf-8"))
            src_path = Path(meta["source"])
            
            # 恢复文件
            files = [f for f in d.iterdir() if f.is_file() and f.name not in ("meta.json", "trust.json")]
            if not files:
                return {"status": "error", "msg": "隔离文件丢失"}
            
            # 二次校验（Qwen修正）
            with open(files[0], "rb") as f:
                current_hash = hashlib.sha256(f.read()).hexdigest()[:16]
            if current_hash != file_hash:
                return {"status": "error", "msg": "文件校验失败，可能被篡改"}
            
            shutil.move(str(files[0]), str(src_path))
            
            # 写信任规则
            trust_file = d / "trust.json"
            trust_file.write_text(json.dumps({"restored_at": datetime.now().isoformat(), "verified": True}, ensure_ascii=False, indent=2), encoding="utf-8")
            
            return {"status": "ok", "restored": str(src_path)}
    
    return {"status": "error", "msg": "未找到该文件"}


def delete_quarantined(file_hash: str) -> dict:
    """彻底删除隔离文件"""
    for d in QUARANTINE_DIR.iterdir():
        if d.is_dir() and d.name.startswith(file_hash):
            shutil.rmtree(str(d))
            return {"status": "ok", "deleted": str(d)}
    return {"status": "error", "msg": "未找到"}
