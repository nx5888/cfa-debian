#!/usr/bin/env python3
# encoding: utf-8
"""
_action_layer.py — CFA Agent 触手行动层
========================================
Agent的"触手"：执行具体的系统级响应动作。

功能:
  - kill_process(pid_or_name): 杀进程
  - block_port(port): 防火墙封端口 (Windows: netsh)
  - isolate_file(path): 文件移到隔离区
  - restart_subprocess(name): 重启子进程

所有动作写审计日志 (_cache/action_audit.json)。
高危动作需管理员权限。

作者: 思雅
创建: 2026-05-31
"""

import os
import sys
import time
import json
import shutil
import subprocess
import logging
from typing import Optional, Dict, Any, Union
from pathlib import Path
from datetime import datetime

# ═══ CFA 依赖自举 ═══
_mydir = os.path.dirname(os.path.abspath(__file__))
_boot = os.path.join(_mydir, '..', 'deps_tools', '_bootstrap.py')
if os.path.exists(_boot):
    exec(open(_boot, encoding='utf-8').read())
# ══════════════════════════════════════════════════════════════════════

try:
    import psutil
    PSUTIL_AVAILABLE = True
except ImportError:
    PSUTIL_AVAILABLE = False

logger = logging.getLogger('cfa_agent.action')

# 隔离区目录
QUARANTINE_DIR = Path(__file__).parent.parent / "_cache" / "quarantine"
# 审计日志
AUDIT_FILE = Path(__file__).parent.parent / "_cache" / "action_audit.json"


def _audit_log(action: str, target: str, detail: dict, success: bool, error: str = ""):
    """写审计日志（追加模式）"""
    entry = {
        "timestamp": time.time(),
        "datetime": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "action": action,
        "target": target,
        "detail": detail,
        "success": success,
        "error": error
    }
    
    try:
        AUDIT_FILE.parent.mkdir(parents=True, exist_ok=True)
        
        # 读取现有日志或创建新列表
        logs = []
        if AUDIT_FILE.exists():
            try:
                with open(AUDIT_FILE, 'r', encoding='utf-8') as f:
                    logs = json.load(f)
            except (json.JSONDecodeError, IOError):
                logs = []
        
        logs.append(entry)
        
        # 只保留最近1000条
        if len(logs) > 1000:
            logs = logs[-1000:]
        
        with open(AUDIT_FILE, 'w', encoding='utf-8') as f:
            json.dump(logs, f, indent=2, ensure_ascii=False)
        
    except Exception as e:
        logger.error(f"Audit log write failed: {e}")
    
    return entry


class ActionLayer:
    """触手行动层"""
    
    def __init__(self, subprocess_manager=None):
        self.subprocess_manager = subprocess_manager
        QUARANTINE_DIR.mkdir(parents=True, exist_ok=True)
        logger.info("ActionLayer initialized")
    
    def kill_process(self, pid_or_name: Union[int, str], reason: str = "") -> dict:
        """杀进程"""
        if not PSUTIL_AVAILABLE:
            return {"success": False, "error": "psutil not available"}
        
        killed = []
        errors = []
        
        try:
            if isinstance(pid_or_name, int):
                # 按PID杀
                try:
                    proc = psutil.Process(pid_or_name)
                    name = proc.name()
                    proc.terminate()
                    proc.wait(timeout=5)
                    killed.append({"pid": pid_or_name, "name": name})
                except psutil.NoSuchProcess:
                    errors.append(f"Process {pid_or_name} not found")
                except Exception as e:
                    # 尝试强制杀
                    try:
                        proc.kill()
                        killed.append({"pid": pid_or_name, "name": "unknown", "force": True})
                    except:
                        errors.append(str(e))
            else:
                # 按名称杀
                for proc in psutil.process_iter(['name', 'pid']):
                    try:
                        if proc.info['name'] and pid_or_name.lower() in proc.info['name'].lower():
                            proc.terminate()
                            killed.append({"pid": proc.info['pid'], "name": proc.info['name']})
                    except (psutil.NoSuchProcess, psutil.AccessDenied):
                        continue
        
        except Exception as e:
            errors.append(str(e))
        
        result = {
            "success": len(killed) > 0,
            "killed": killed,
            "errors": errors
        }
        
        _audit_log("kill_process", str(pid_or_name), {"reason": reason, **result}, 
                   result["success"], "; ".join(errors))
        logger.info(f"kill_process({pid_or_name}): killed={len(killed)}, errors={len(errors)}")
        return result
    
    def block_port(self, port: int, reason: str = "") -> dict:
        """防火墙封端口（Windows: netsh advfirewall）"""
        if sys.platform != "win32":
            return {"success": False, "error": "Only Windows supported"}
        
        rule_name = f"CFA_Agent_Block_{port}"
        
        try:
            # 添加入站阻断规则
            cmd = [
                "netsh", "advfirewall", "firewall", "add", "rule",
                f"name={rule_name}",
                "dir=in",
                "action=block",
                f"protocol=tcp",
                f"localport={port}"
            ]
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=10, encoding='utf-8', errors='replace')
            
            success = result.returncode == 0
            error = result.stderr.strip() if not success else ""
            
            _audit_log("block_port", str(port), {
                "rule_name": rule_name,
                "reason": reason,
                "returncode": result.returncode
            }, success, error)
            
            logger.info(f"block_port({port}): success={success}")
            return {"success": success, "rule": rule_name, "error": error}
        
        except Exception as e:
            _audit_log("block_port", str(port), {"reason": reason}, False, str(e))
            return {"success": False, "error": str(e)}
    
    def unblock_port(self, port: int) -> dict:
        """解除端口封锁"""
        if sys.platform != "win32":
            return {"success": False, "error": "Only Windows supported"}
        
        rule_name = f"CFA_Agent_Block_{port}"
        
        try:
            cmd = [
                "netsh", "advfirewall", "firewall", "delete", "rule",
                f"name={rule_name}"
            ]
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=10, encoding='utf-8', errors='replace')
            success = result.returncode == 0
            
            _audit_log("unblock_port", str(port), {}, success)
            return {"success": success}
        
        except Exception as e:
            return {"success": False, "error": str(e)}
    
    def isolate_file(self, file_path: str, reason: str = "") -> dict:
        """文件移到隔离区"""
        src = Path(file_path)
        if not src.exists():
            return {"success": False, "error": f"File not found: {file_path}"}
        
        try:
            # 隔离文件名: 时间戳_原文件名
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            dest_name = f"{ts}_{src.name}"
            dest = QUARANTINE_DIR / dest_name
            
            shutil.move(str(src), str(dest))
            
            result = {
                "success": True,
                "original_path": str(src),
                "quarantine_path": str(dest),
                "reason": reason
            }
            
            _audit_log("isolate_file", file_path, result, True)
            logger.info(f"isolate_file: {src.name} -> {dest_name}")
            return result
        
        except Exception as e:
            _audit_log("isolate_file", file_path, {"reason": reason}, False, str(e))
            return {"success": False, "error": str(e)}
    
    def restore_file(self, quarantine_path: str, restore_to: str = "") -> dict:
        """从隔离区恢复文件"""
        src = Path(quarantine_path)
        if not src.exists():
            return {"success": False, "error": f"Quarantine file not found: {quarantine_path}"}
        
        try:
            if restore_to:
                dest = Path(restore_to)
            else:
                # 尝试从文件名恢复（去掉时间戳前缀）
                name = src.name
                # 格式: YYYYMMDD_HHMMSS_originalname
                parts = name.split('_', 2)
                if len(parts) >= 3:
                    original_name = parts[2]
                    dest = src.parent.parent / original_name
                else:
                    dest = src.parent.parent / name
            
            shutil.move(str(src), str(dest))
            
            _audit_log("restore_file", quarantine_path, {"dest": str(dest)}, True)
            return {"success": True, "restored_to": str(dest)}
        
        except Exception as e:
            _audit_log("restore_file", quarantine_path, {}, False, str(e))
            return {"success": False, "error": str(e)}
    
    def restart_subprocess(self, name: str) -> dict:
        """重启子进程（通过SubprocessManager）"""
        if not self.subprocess_manager:
            return {"success": False, "error": "No subprocess manager"}
        
        try:
            # 先停旧的
            self.subprocess_manager.stop_daemon(name)
            # 再启新的
            success = self.subprocess_manager.start_daemon(name)
            
            _audit_log("restart_subprocess", name, {}, success)
            logger.info(f"restart_subprocess({name}): success={success}")
            return {"success": success, "name": name}
        
        except Exception as e:
            _audit_log("restart_subprocess", name, {}, False, str(e))
            return {"success": False, "error": str(e)}
    
    def get_quarantine_list(self) -> list:
        """列出隔离区文件"""
        files = []
        try:
            for f in QUARANTINE_DIR.iterdir():
                if f.is_file():
                    files.append({
                        "name": f.name,
                        "size": f.stat().st_size,
                        "modified": f.stat().st_mtime
                    })
        except Exception:
            pass
        return files
    
    def get_audit_log(self, last_n: int = 50) -> list:
        """获取最近N条审计日志"""
        try:
            if AUDIT_FILE.exists():
                with open(AUDIT_FILE, 'r', encoding='utf-8') as f:
                    logs = json.load(f)
                return logs[-last_n:]
        except Exception:
            pass
        return []


# ============================================================
# 测试
# ============================================================

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    
    action = ActionLayer()
    
    print("=== 隔离区 ===")
    print(f"  文件: {action.get_quarantine_list()}")
    
    print("\n=== 审计日志 ===")
    for entry in action.get_audit_log(5):
        print(f"  {entry}")
    
    print("\n行动层测试完成!")
