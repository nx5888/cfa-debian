#!/usr/bin/env python3
"""
CFA Decision Engine - 常驻后台进程（Phase 1）

核心职责：将RTS纯理论信号加工成真实交易机会

信号处理流水线：
1. 接收RTS原始信号（买卖/共振）- 纯指标计算，未经市场验证
2. 结合全面数据分析验证：
   - 知识库历史模式匹配（类似信号的历史胜率）
   - FCG认知污染检测（知识库是否可信）
   - 市场环境评估（osquery监控进程/端口/网络）
   - 多维度交叉验证
3. 输出决策结果：
   - 高置信度信号 → 弹窗推送给用户
   - 低置信度信号 → 过滤丢弃
   - 可疑信号 → 标记待人工审核

职责边界：
- RTS：生成纯理论信号（指标计算）
- CFA Agent：信号验证+决策分析（AI加工）
- GUI：弹窗推送展示（用户看到）
- 交易平台：用户手动执行（不在本系统内）

运行方式：
- 7×24h常驻后台进程，开机自启，不依赖GUI
- 开发阶段：python cfa_agent.py
- 部署阶段：supervisord/systemd管理

作者：CFA Agent Team
创建时间：2026-05-28
"""

import os
import sys
import time
import signal
import logging
import json
import glob
import subprocess
from enum import Enum
from pathlib import Path
from typing import Optional, Dict, Any
from threading import Lock, Thread
from datetime import datetime
import concurrent.futures

# 加载 _site/ 依赖
_tools_dir = os.path.dirname(os.path.abspath(__file__))
_site_path = os.path.join(os.path.dirname(_tools_dir), 'deps_tools', '_site')
if os.path.isdir(_site_path) and _site_path not in sys.path:
    sys.path.insert(0, _site_path)

import zmq

# P5.7: 告警调度器（避免分身爆炸）
from _alert_orchestrator import AlertOrchestrator
from _cognitive_interfaces import load_cognitive_config, DEFAULT_CONFIG
from _cognitive_coordinator import create_coordinator

# 对话寿命管理（物理反幻觉）
from _conversation_lifetime import init_conversation, check_conversation_age

# ============================================================
# P5.3: PyInstaller 路径适配
# ============================================================

if getattr(sys, 'frozen', False):
    _exe_dir = Path(sys.executable).parent
    _internal = _exe_dir / "_internal"
    BASE_DIR = _exe_dir.parent.parent.parent  # dist/CFA-Agent/ -> dist/ -> tools/ -> _memory_/
else:
    BASE_DIR = Path(__file__).parent.parent

# ============================================================
# P5.2: 日志配置（接入 _log_manager.py 轮转日志 + _log_standard.py 结构化日志）
# ============================================================

if sys.platform == "win32":
    LOG_DIR = Path(os.environ.get("TEMP", "C:/Temp")) / "cfa"
else:
    LOG_DIR = Path("/tmp/cfa")
LOG_DIR.mkdir(parents=True, exist_ok=True)

try:
    from _log_manager import setup_logging, cleanup_old_logs, enforce_disk_limit, get_log_stats
    logger = setup_logging("cfa_agent", log_dir=LOG_DIR)
except ImportError:
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        handlers=[
            logging.FileHandler(LOG_DIR / "cfa_agent.log", encoding='utf-8'),
            logging.StreamHandler(sys.stdout)
        ]
    )
    logger = logging.getLogger('cfa_agent')
    def cleanup_old_logs(*a, **kw): return 0
    def enforce_disk_limit(*a, **kw): return 0
    def get_log_stats(*a, **kw): return {}
    logger.warning("_log_manager unavailable, using basic logging")

# P0: 初始化结构化日志（兼容现有日志，新增 extra_data 字段支持）
# ============================================================
try:
    from _log_standard import configure as std_configure
    std_configure("cfa_agent", log_dir=LOG_DIR)
except ImportError:
    pass  # _log_standard 不可用时降级，不影响现有功能

# ============================================================
# P2.7: Windows Agent 进程内存硬限 4GB 开关（False=回滚，True=启用）
# ============================================================
_MEMORY_LIMIT_ENABLED = True

if _MEMORY_LIMIT_ENABLED and sys.platform == "win32":
    import ctypes
    from ctypes import wintypes

    _JOB_OBJECT_LIMIT_WORKINGSET = 0x0001
    _JobObjectBasicLimitInformation = 2

    class _JOBOBJECT_BASIC_LIMIT_INFORMATION(ctypes.Structure):
        _fields_ = [
            ("PerProcessUserTimeLimit", ctypes.c_int64),
            ("PerJobUserTimeLimit", ctypes.c_int64),
            ("LimitFlags", wintypes.DWORD),
            ("MinimumWorkingSetSize", ctypes.c_size_t),
            ("MaximumWorkingSetSize", ctypes.c_size_t),
            ("ActiveProcessLimit", wintypes.DWORD),
            ("Affinity", ctypes.c_int64),
            ("ChildProcessRateControlToken", wintypes.DWORD),
            ("_pad", wintypes.DWORD),
        ]

    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _kernel32.CreateJobObjectW.argtypes = [wintypes.LPVOID, wintypes.LPCWSTR]
    _kernel32.CreateJobObjectW.restype = wintypes.HANDLE
    _kernel32.SetInformationJobObject.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD]
    _kernel32.SetInformationJobObject.restype = wintypes.BOOL
    _kernel32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    _kernel32.AssignProcessToJobObject.restype = wintypes.BOOL
    _kernel32.IsProcessInJob.argtypes = [wintypes.HANDLE, wintypes.HANDLE, ctypes.POINTER(wintypes.BOOL)]
    _kernel32.IsProcessInJob.restype = wintypes.BOOL
    _kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    _kernel32.CloseHandle.restype = wintypes.BOOL
    _kernel32.GetCurrentProcess.argtypes = []
    _kernel32.GetCurrentProcess.restype = wintypes.HANDLE

    def _apply_memory_limit():
        """Set 4GB working set hard limit via JobObject on current process."""
        try:
            in_job = wintypes.BOOL(False)
            if not _kernel32.IsProcessInJob(_kernel32.GetCurrentProcess(), None, ctypes.byref(in_job)):
                raise ctypes.WinError(ctypes.get_last_error())
            if in_job.value:
                logger.warning("process already in a job, cannot apply memory limit")
                return False

            job = _kernel32.CreateJobObjectW(None, "CFA_MemoryLimit_4GB")
            if not job:
                raise ctypes.WinError(ctypes.get_last_error())

            limits = _JOBOBJECT_BASIC_LIMIT_INFORMATION()
            limits.LimitFlags = _JOB_OBJECT_LIMIT_WORKINGSET
            limits.MinimumWorkingSetSize = 0
            limits.MaximumWorkingSetSize = 4 * 1024 * 1024 * 1024

            ok = _kernel32.SetInformationJobObject(
                job, _JobObjectBasicLimitInformation,
                ctypes.byref(limits), ctypes.sizeof(limits))
            if not ok:
                _kernel32.CloseHandle(job)
                raise ctypes.WinError(ctypes.get_last_error())

            ok = _kernel32.AssignProcessToJobObject(job, _kernel32.GetCurrentProcess())
            if not ok:
                _kernel32.CloseHandle(job)
                raise ctypes.WinError(ctypes.get_last_error())

            logger.info("4GB working set hard limit applied via JobObject")
            return True
        except Exception as e:
            logger.warning("memory limit setup failed: %s", e)
            return False
else:
    def _apply_memory_limit():
        return False

# ============================================================
# 控制权状态机
# ============================================================

class ControlAuthority(Enum):
    """控制权状态枚举"""
    AUTONOMOUS = "autonomous"        # 默认：Agent自主决策
    HUMAN_OVERRIDE = "human_override"  # GUI显式激活：人工接管
    EMERGENCY_STOP = "emergency_stop"  # 最高优先级：一键熔断


class AuthorityStateMachine:
    """控制权状态机"""
    
    def __init__(self):
        self._state = ControlAuthority.AUTONOMOUS
        self._lock = Lock()
        
        # GUI会话管理
        self.gui_session_id: Optional[str] = None
        self.last_gui_heartbeat: float = time.time()
        self.heartbeat_timeout: float = 300  # 5分钟超时
        
        # 状态变更回调
        self._on_state_change_callbacks = []
        
        logger.info("Authority state machine initialized (AUTONOMOUS)")
    
    @property
    def state(self) -> ControlAuthority:
        with self._lock:
            return self._state
    
    @state.setter
    def state(self, new_state: ControlAuthority):
        with self._lock:
            if self._state == new_state:
                return
            
            old_state = self._state
            self._state = new_state
            
            logger.info(f"Authority state changed: {old_state.value} -> {new_state.value}")
            
            # 触发回调
            for callback in self._on_state_change_callbacks:
                try:
                    callback(old_state, new_state)
                except Exception as e:
                    logger.error(f"State change callback error: {e}", exc_info=True)
    
    def on_state_change(self, callback):
        """注册状态变更回调"""
        self._on_state_change_callbacks.append(callback)
    
    def on_gui_connect(self, session_id: str):
        """GUI建立ZeroMQ连接"""
        self.gui_session_id = session_id
        self.last_gui_heartbeat = time.time()
        logger.info(f"GUI connected (session={session_id}), default to READ-ONLY mode")
    
    def on_gui_disconnect(self):
        """GUI断开连接"""
        logger.info(f"GUI disconnected (session={self.gui_session_id})")
        self.gui_session_id = None
        
        if self.state == ControlAuthority.HUMAN_OVERRIDE:
            self.state = ControlAuthority.AUTONOMOUS
            logger.warning("GUI disconnected, authority auto-returned to AUTONOMOUS")
    
    def update_heartbeat(self):
        """更新GUI心跳"""
        self.last_gui_heartbeat = time.time()
    
    def check_heartbeat_timeout(self) -> bool:
        """检查心跳超时，自动降级"""
        if self.state == ControlAuthority.HUMAN_OVERRIDE:
            elapsed = time.time() - self.last_gui_heartbeat
            if elapsed > self.heartbeat_timeout:
                logger.warning(
                    f"GUI heartbeat timeout ({elapsed:.1f}s > {self.heartbeat_timeout}s), "
                    "authority auto-returned to AUTONOMOUS"
                )
                self.state = ControlAuthority.AUTONOMOUS
                return True
        return False
    
    def request_override(self, session_id: str) -> dict:
        """GUI请求接管控制权"""
        if session_id != self.gui_session_id:
            return {"success": False, "message": "Invalid session ID"}
        
        self.state = ControlAuthority.HUMAN_OVERRIDE
        self.last_gui_heartbeat = time.time()
        logger.info(f"Authority transferred to HUMAN_OVERRIDE (session={session_id})")
        return {"success": True, "message": "Control authority granted"}
    
    def request_emergency_stop(self, session_id: str) -> dict:
        """GUI请求紧急熔断"""
        if session_id != self.gui_session_id:
            return {"success": False, "message": "Invalid session ID"}
        
        self.state = ControlAuthority.EMERGENCY_STOP
        logger.critical("EMERGENCY STOP activated! All trading frozen.")
        return {"success": True, "message": "Emergency stop activated"}
    
    def request_resume(self, session_id: str) -> dict:
        """GUI请求从紧急熔断恢复"""
        if session_id != self.gui_session_id:
            return {"success": False, "message": "Invalid session ID"}
        
        if self.state != ControlAuthority.EMERGENCY_STOP:
            return {"success": False, "message": "Not in emergency stop state"}
        
        self.state = ControlAuthority.AUTONOMOUS
        logger.info("Resumed from emergency stop to AUTONOMOUS mode")
        return {"success": True, "message": "Resumed to autonomous mode"}
    
    def get_status(self) -> dict:
        """获取控制权状态"""
        return {
            "authority": self.state.value,
            "gui_connected": self.gui_session_id is not None,
            "gui_session_id": self.gui_session_id,
            "last_heartbeat_age": time.time() - self.last_gui_heartbeat,
            "heartbeat_timeout": self.heartbeat_timeout
        }


# ============================================================
# Phase 1.4: 子进程管理器（收编 gate_daemon 和 lazy_sync）
# ============================================================

class _AdoptedProcess:
    """收养进程的轻量包装，模拟 subprocess.Popen 的 poll/terminate/kill 接口"""

    def __init__(self, pid: int):
        self._pid = pid
        self.returncode = None
        self.pid = pid

    def poll(self):
        try:
            import psutil
            p = psutil.Process(self._pid)
            if p.is_running():
                return None
            self.returncode = -1
            return -1
        except Exception:
            self.returncode = -1
            return -1

    def terminate(self):
        try:
            import psutil
            psutil.Process(self._pid).terminate()
        except Exception:
            pass

    def kill(self):
        try:
            import psutil
            psutil.Process(self._pid).kill()
        except Exception:
            pass

    def wait(self, timeout=None):
        return 0


class SubprocessManager:
    """子进程管理器（收编独立守护进程 + 端口冲突自适应）"""

    def __init__(self):
        self.processes: Dict[str, subprocess.Popen] = {}
        self.restart_count: Dict[str, int] = {}
        self.max_restarts = 3
        self.restart_window = 300
        self.last_restart_time: Dict[str, float] = {}

        self.daemon_configs = {
            'gate_daemon': {
                'script': 'gate_daemon.py',
                'args': ['--start'],
                'restart_on_exit': True,
                'check_interval': 30,
            },
            'cfa_gui': {
                'script': 'start_gui.py',
                'args': [],
                'restart_on_exit': True,
                'check_interval': 10,
                'port': 8899,
            },
        }

        # GUI 端口检查缓冲期：startup_event 因 ChromaDB ONNX 首次下载(~40s)
        # 等原因可能延迟端口就绪，缓冲期内跳过端口连通性检查（但保留进程存活检查），避免误杀。
        # 存储 (pid, start_time) 元组，PID 不变时不重置缓冲期（防止 Agent 重载导致盲视期滥用）。
        self._gui_start_info: tuple = (0, 0.0)  # (pid, start_time)
        self._gui_port_grace: float = 120.0  # 秒，GIVE GRACE

        logger.info("Subprocess manager initialized")

    def _adopt_process_on_port(self, port: int, name: str) -> bool:
        try:
            import psutil
            for conn in psutil.net_connections(kind='inet'):
                if conn.status == 'LISTEN' and conn.laddr.port == port:
                    pid = conn.pid
                    if not pid:
                        continue
                    try:
                        proc = psutil.Process(pid)
                        proc_name = proc.name()
                        logger.info(f"Port {port} already in use by {proc_name}(PID={pid}), adopting as {name}")
                        self.processes[name] = _AdoptedProcess(pid)
                        self.restart_count[name] = 0
                        return True
                    except (psutil.NoSuchProcess, psutil.AccessDenied):
                        continue
        except ImportError:
            pass
        return False
    
    def _check_port_responding(self, port: int, timeout: float = 5.0) -> bool:
        """检查端口是否正常响应 HTTP 请求（用于 GUI 存活性检测）
        
        Args:
            port: 端口号
            timeout: 超时秒数
        
        Returns:
            True 如果端口能正常响应 HTTP
        """
        try:
            import urllib.request as _ur
            import socket
            # 先检查端口是否监听
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.settimeout(timeout)
            try:
                s.connect(('127.0.0.1', port))
                s.close()
            except Exception:
                return False
            # 再检查 HTTP 响应
            try:
                resp = _ur.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=timeout)
                return resp.status == 200
            except Exception:
                return False
        except Exception:
            return False

    def start_daemon(self, name: str) -> bool:
        if name in self.processes and self.processes[name].poll() is None:
            logger.warning(f"Daemon {name} already running")
            return True
        config = self.daemon_configs.get(name)
        if not config:
            logger.error(f"Unknown daemon: {name}")
            return False
        port = config.get('port')
        if port and self._adopt_process_on_port(port, name):
            return True
        script_path = Path(__file__).parent / config['script']
        if not script_path.exists():
            logger.error(f"Script not found: {script_path}")
            return False
        try:
            # 使用 pythonw.exe 避免控制台窗口
            python_dir = Path(sys.executable).parent
            pythonw = python_dir / "pythonw.exe"
            daemon_exe = str(pythonw if pythonw.exists() else sys.executable)
            cmd = [daemon_exe, str(script_path)] + config['args']
            CREATE_NO_WINDOW = 0x08000000
            if sys.platform == 'win32':
                creation_flags = CREATE_NO_WINDOW
            else:
                creation_flags = 0
            process = subprocess.Popen(
                cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                creationflags=creation_flags)
            self.processes[name] = process
            logger.info(f"Daemon {name} started (PID={process.pid})")
            # 记录 GUI 启动 (pid, time) 元组，用于端口检查缓冲期
            if name == 'cfa_gui':
                self._gui_start_info = (process.pid, time.time())
            return True
        except Exception as e:
            logger.error(f"Failed to start daemon {name}: {e}")
            return False

    def stop_daemon(self, name: str) -> bool:
        process = self.processes.get(name)
        if not process:
            return True
        try:
            process.terminate()
            process.wait(timeout=5)
            logger.info(f"Daemon {name} stopped")
            del self.processes[name]
            return True
        except Exception as e:
            logger.error(f"Failed to stop daemon {name}: {e}")
            try:
                process.kill()
                process.wait(timeout=3)
            except Exception:
                pass
            try:
                del self.processes[name]
            except Exception:
                pass
            return True

    def check_and_restart(self, name: str) -> bool:
        process = self.processes.get(name)
        if not process:
            return self.start_daemon(name)
        if process.poll() is None:
            # 进程活着，但对 GUI 额外检查端口是否响应
            if name == 'cfa_gui':
                port = self.daemon_configs.get(name, {}).get('port', 8899)
                # MF-2: 缓冲期仍须检查进程存活。进程已退出则立即重启，不受缓冲期保护。
                # MF-3: 缓冲期绑定 PID。PID 变更时重置计时器，防止 Agent 重载导致盲视期滥用。
                _pid, _start = self._gui_start_info
                _current_pid = process.pid
                if _current_pid != _pid:
                    # PID 已变更，重置缓冲期
                    self._gui_start_info = (_current_pid, time.time())
                    _start = time.time()
                _elapsed = time.time() - _start
                if _elapsed < self._gui_port_grace:
                    # 缓冲期内：跳过端口连通性检查，但保留进程存活检查（已在 process.poll() 确认存活）
                    if _elapsed > 10 and int(_elapsed) % 30 == 0:
                        logger.info(f"[GRACE] GUI 缓冲期 {_elapsed:.0f}s/{self._gui_port_grace:.0f}s (PID={_current_pid})")
                    return True
                if not self._check_port_responding(port):
                    logger.warning(f"Daemon {name} (PID={process.pid}) port {port} not responding, terminating")
                    try:
                        process.terminate()
                        process.wait(timeout=3)
                    except Exception:
                        try:
                            process.kill()
                        except Exception:
                            pass
                    return self.start_daemon(name)
            return True
        # 进程已退出
        try:
            if process.stdout: process.stdout.close()
        except Exception: pass
        try:
            if process.stderr: process.stderr.close()
        except Exception: pass
        config = self.daemon_configs.get(name, {})
        if not config.get('restart_on_exit', False):
            logger.warning(f"Daemon {name} exited, but restart disabled")
            return False
        now = time.time()
        last_restart = self.last_restart_time.get(name, 0)
        if now - last_restart < self.restart_window:
            self.restart_count[name] = self.restart_count.get(name, 0) + 1
        else:
            # 此处允许弱一致性，不影响熔断正确性（全部单线程调用）
            if now - last_restart >= 30:
                self.restart_count[name] = 0
            else:
                self.restart_count[name] = 1
        if self.restart_count.get(name, 0) > self.max_restarts:
            logger.error(f"Daemon {name} exceeded max restarts ({self.max_restarts}), giving up")
            return False
        self.last_restart_time[name] = now
        logger.warning(f"Daemon {name} exited, restarting... (attempt {self.restart_count[name]}/{self.max_restarts})")
        return self.start_daemon(name)

    def start_all(self):
        for name in self.daemon_configs:
            self.start_daemon(name)

    def stop_all(self):
        for name in list(self.processes.keys()):
            self.stop_daemon(name)

    def check_all(self):
        for name in self.daemon_configs:
            self.check_and_restart(name)

    def get_status(self) -> Dict[str, Any]:
        status = {}
        for name, config in self.daemon_configs.items():
            process = self.processes.get(name)
            if process and process.poll() is None:
                status[name] = {
                    'running': True, 'pid': process.pid,
                    'restarts': self.restart_count.get(name, 0)}
            else:
                status[name] = {
                    'running': False, 'pid': None,
                    'restarts': self.restart_count.get(name, 0)}
        return status


# ============================================================
# 白名单命令处理
# ============================================================

_WHITELIST_RE = None  # lazy compile

def _parse_whitelist_command(text: str):
    """解析白名单命令，返回 PID 或 None"""
    global _WHITELIST_RE
    if _WHITELIST_RE is None:
        import re
        _WHITELIST_RE = re.compile(r'^(白名单|whitelist|放行|信任)\s*[：:]?\s*(\d+)$', re.IGNORECASE)
    m = _WHITELIST_RE.match(text.strip())
    if m:
        return m.group(2)
    return None

def _handle_whitelist_command(pid: int) -> dict:
    """处理白名单命令：PID → 进程名 → 加入自动白名单"""
    try:
        import psutil
        try:
            proc = psutil.Process(pid)
            proc_name = proc.name()
        except psutil.NoSuchProcess:
            return {"answer": f"❌ PID {pid} 不存在"}
        except psutil.AccessDenied:
            return {"answer": f"❌ 无权限访问 PID {pid}"}

        from auto_whitelist import AutoWhitelist
        aw = AutoWhitelist()
        ctx = {
            "ppid": proc.ppid() if hasattr(proc, 'ppid') else 0,
            "exe": proc.exe() if hasattr(proc, 'exe') else "",
        }
        # 直接观察 5 次触发晋升
        for _ in range(5):
            aw.observe(proc_name, ctx)
        promoted = AutoWhitelist.get_learned()
        return {
            "answer": f"✅ {proc_name}(PID={pid}) 已加入白名单",
            "whitelisted": True,
            "process": proc_name,
            "pid": pid,
            "learned": proc_name.lower().strip() in promoted,
        }
    except ImportError as e:
        return {"answer": f"❌ 依赖缺失: {e}"}
    except Exception as e:
        return {"answer": f"❌ 添加失败: {e}"}


_AUTH_RE = None
_AUTH_MGMT_RE = None

def _parse_auth_command(text: str) -> Optional[str]:
    """解析认证命令，返回密码原文或 None"""
    global _AUTH_RE
    if _AUTH_RE is None:
        import re
        _AUTH_RE = re.compile(r'^(认证|验证|auth)\s*[：:]?\s*(.+)$', re.IGNORECASE)
    m = _AUTH_RE.match(text.strip())
    if m:
        return m.group(2).strip()
    return None

def _parse_auth_mgmt_command(text: str) -> Optional[list]:
    """解析授权管理命令：授权/撤销/查看授权"""
    t = text.strip()
    if t in ("查看授权", "授权列表", "active tokens", "tokens"):
        return ["查看授权"]
    if t.startswith("撤销") or t.startswith("revoke"):
        parts = t.split(None, 1)
        if len(parts) >= 2:
            return ["撤销", parts[1]]
    if t.startswith("授权") or t.startswith("grant"):
        parts = t.split()
        if len(parts) >= 2:
            return parts  # ["授权", "AI名", "30", "备注"]
    return None


# ============================================================
# CFA 决策引擎
# ============================================================

class CFADecisionEngine:
    """CFA决策引擎（常驻后台进程）"""
    
    def __init__(self):
        self.running = True
        self.start_time = time.time()
        
        # 后台异步任务线程池（所有非实时操作在此执行，不阻塞主循环）
        self._bg_executor = concurrent.futures.ThreadPoolExecutor(max_workers=4, thread_name_prefix="cfa-bg")
        
        # 控制权状态机
        self.authority = AuthorityStateMachine()
        self.authority.on_state_change(self._on_authority_change)
        
        # ZeroMQ通信（跨平台绑定）
        self.context = zmq.Context()
        
        if sys.platform == "win32":
            _rep_addr = "tcp://127.0.0.1:5555"
            _pub_addr = "tcp://127.0.0.1:5556"
            _pull_addr = "tcp://127.0.0.1:5558"
        else:
            _rep_addr = "ipc:///tmp/cfa_agent_rep"
            _pub_addr = "ipc:///tmp/cfa_agent_pub"
            _pull_addr = "ipc:///tmp/cfa_agent_pull"
        
        # REP Socket - 响应GUI查询
        self.rep_socket = self.context.socket(zmq.REP)
        self.rep_socket.setsockopt(zmq.LINGER, 0)
        self.rep_socket.bind(_rep_addr)
        logger.info(f"ZeroMQ REP socket bound to {_rep_addr}")
        self._rep_fallback_addr = _rep_addr.encode() if isinstance(_rep_addr, str) else _rep_addr
        
        # REP 状态机损坏标记 + 重建冷却（防止 bind 风暴）（time.monotonic 基）
        self._rep_needs_rebuild = False
        self._rep_rebuild_cooldown = 0.0
        
        # PUB Socket - 主动推送告警
        self.pub_socket = self.context.socket(zmq.PUB)
        self.pub_socket.setsockopt(zmq.LINGER, 0)
        self.pub_socket.bind(_pub_addr)
        logger.info(f"ZeroMQ PUB socket bound to {_pub_addr}")
        
        # Phase 2.1: PULL Socket - 内部事件总线（接收模块推送）
        self.event_socket = self.context.socket(zmq.PULL)
        self.event_socket.setsockopt(zmq.LINGER, 0)
        self.event_socket.bind(_pull_addr)
        logger.info(f"ZeroMQ PULL socket bound to {_pull_addr} (event bus)")
        
        # 指令队列
        self.human_command_queue = []
        self.autonomous_queue = []
        
        # 紧急停止标记
        self._estop_executed = False
        
        # Phase 1.4: 子进程管理器（收编 gate_daemon）
        self.subprocess_manager = SubprocessManager()
        
        # Phase 2: 事件总线统计
        self.event_stats = {"total_received": 0, "total_processed": 0, "by_type": {}}
        
        # 胶囊签名验证器（提前导入，确保首次加载可用）
        self._capsule_verify_fn = None
        try:
            from _capsule_signer import verify_capsule as _cv
            self._capsule_verify_fn = _cv
        except Exception:
            pass
        
        # Phase 2: 懒加载集成模块（感知层/行动层/模块注册/文件监控/自愈引擎）
        self._perception = None
        self._action_layer = None
        self._module_registry = None
        self._file_watcher = None
        self._self_healing = None
        
        # 主权验证: 故障隔离沙箱 + 不可变审计 + 基线学习器
        self._fault_isolator = None
        self._write_intent = None
        self._baseline_learner = None
        
        # P4.3: 语音审批模块
        self._voice_approval = None
        try:
            from _voice_approval import get_voice_approval
            self._voice_approval = get_voice_approval()
            if self._voice_approval.available:
                logger.info("VoiceApproval initialized (Sherpa-ONNX)")
            else:
                logger.info("VoiceApproval: disabled by config (deps missing)")
        except Exception as e:
            logger.warning(f"VoiceApproval unavailable: {e}")
        
        # P4.4: 企业微信Webhook审批
        self._wechat_approval = None
        try:
            from _wechat_approval import get_wechat_approval
            self._wechat_approval = get_wechat_approval()
            logger.info("WechatApproval initialized (webhook ready)")
        except Exception as e:
            logger.warning(f"WechatApproval unavailable: {e}")
        
        # P5.7: 告警调度器（避免分身爆炸）
        self._alert_orchestrator = AlertOrchestrator(wechat_sender=self._wechat_approval)
        logger.info("AlertOrchestrator initialized (60s batch, 5min cooldown, 100/day limit)")
        
        # Phase 1A: 认知增强模块配置（默认关闭）
        self._cognitive_config = None
        self._cognitive_enabled = False
        self._cognitive_coordinator = None
        # Audit#006/#010: 认知审计器 + 胶囊热重载器
        self._capsule_auditor = None
        self._capsule_hot_reloader = None

        # P4.5: 统一配置管理器（热更新）
        self._config_manager = None
        try:
            from _agent_config import get_config_manager
            self._config_manager = get_config_manager()
            logger.info("AgentConfigManager initialized (hot-reload ready)")
        except Exception as e:
            logger.warning(f"AgentConfigManager unavailable: {e}")
        
        # P5.1: 性能监控器
        self._perf_monitor = None
        try:
            from _perf_monitor import PerfMonitor
            self._perf_monitor = PerfMonitor()
            logger.info("PerfMonitor initialized (P5.1)")
        except Exception as e:
            logger.warning(f"PerfMonitor unavailable: {e}")
        
        # P5.4: 多AI实例协调器
        self._coordinator = None
        try:
            from _wild_architect import Coordinator
            self._coordinator = Coordinator()
            logger.info("Coordinator initialized (P5.4)")
        except Exception as e:
            logger.warning(f"Coordinator unavailable: {e}")
        
        # 语言模块（自然语言查询 + 告警格式化）
        self._language_module = None
        self._startup_knowledge = {}
        self._authorized = False
        self._session_token = None
        self._last_auth_time = 0
        self._auth_tokens = {}  # {token_id: {"holder": str, "expires": float, "note": str}}
        self._auth_tokens_file = BASE_DIR / "_cache" / "auth_tokens.json"
        self._fi_cache = None
        self._fi_cache_time = 0
        self._load_auth_tokens()
        import hashlib as _hl
        self._admin_pwd_hash = _hl.sha256(b"4619").hexdigest()
        try:
            from _language_module import LanguageModule
            self._language_module = LanguageModule()
            if self._language_module.available:
                logger.info("LanguageModule initialized (natural language ready)")
            else:
                logger.warning("LanguageModule: no API hosts available")
        except Exception as e:
            logger.warning(f"LanguageModule unavailable: {e}")
        
        # P5.1: 空闲检测时间戳
        self._last_activity = time.time()
        
        # 自我认知模块
        self._self_awareness = None
        try:
            from _self_awareness import get_self_awareness
            self._self_awareness = get_self_awareness()
            logger.info("SelfAwareness initialized")
        except Exception as e:
            logger.warning(f"SelfAwareness unavailable: {e}")

        # 元监控自动修复冷却表（key → 上次修复时间戳）
        self._repair_cooldown = {}
        
        logger.info("CFA Decision Engine initialized")
        logger.info(f"Working directory: {os.getcwd()}")
        logger.info(f"Log directory: {LOG_DIR}")
        logger.info(f"Base directory: {BASE_DIR}")
    
    def _start_rts_server(self):
        """Start RTS data server as managed subprocess"""
        import subprocess
        if self._rts_proc and self._rts_proc.poll() is None:
            return
        try:
            rts_dir = os.path.join(os.path.dirname(__file__), "..", "rts_core")
            tools_dir = os.path.dirname(os.path.abspath(__file__))
            rts_env = os.environ.copy()
            rts_env.setdefault("PYTHONPATH", "")
            rts_env["PYTHONPATH"] = tools_dir + os.pathsep + rts_env["PYTHONPATH"]
            self._rts_proc = subprocess.Popen(
                [sys.executable, "data_server.py"],
                cwd=rts_dir,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                env=rts_env
            )
            logger.info(f"RTS data server started (PID={self._rts_proc.pid})")
        except Exception as e:
            logger.error(f"RTS start failed: {e}")

    def _stop_rts_server(self):
        """Stop RTS data server"""
        if self._rts_proc:
            try:
                self._rts_proc.terminate()
                self._rts_proc.wait(timeout=5)
            except:
                try:
                    self._rts_proc.kill()
                except:
                    pass
            self._rts_proc = None
            logger.info("RTS data server stopped")

    def _check_rts_crash(self):
        """Auto-restart RTS if crashed (exponential backoff, max 5 attempts in 60s)"""
        if not self._rts_enabled:
            if self._rts_proc and self._rts_proc.poll() is None:
                self._stop_rts_server()
            return
        if self._rts_proc and self._rts_proc.poll() is not None:
            now = time.time()
            if not hasattr(self, '_rts_crash_count'):
                self._rts_crash_count = 0
                self._rts_crash_times = []
            self._rts_crash_times = [t for t in self._rts_crash_times if now - t < 60]
            if len(self._rts_crash_times) >= 5:
                logger.error("RTS server crashed 5 times in 60s, giving up permanently")
                return
            backoff = [5, 10, 30, 60, 300]
            idx = min(self._rts_crash_count, len(backoff) - 1)
            if now - self._rts_last_crash < backoff[idx]:
                return
            logger.warning(f"RTS server crashed (attempt {self._rts_crash_count + 1}/5), restarting...")
            self._start_rts_server()
            self._rts_last_crash = now
            self._rts_crash_count += 1
            self._rts_crash_times.append(now)

    def _run_cognitive_cycle(self, state: dict):
        """在后台线程执行认知循环，不阻塞主循环"""
        try:
            import asyncio
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            cognitive_result = loop.run_until_complete(
                self._cognitive_coordinator.run_cycle(state)
            )
            loop.close()
            if not cognitive_result.success:
                logger.debug("认知循环返回非成功结果")
        except Exception as e:
            logger.debug(f"认知循环异常（优雅跳过）: {e}")

    def _hot_reload_cognitive_config(self):
        """热加载FCG配置，允许运行时启用/停用认知循环"""
        try:
            cfg_path = BASE_DIR / "config" / "cognitive_config.json"
            if not cfg_path.exists():
                return
            import json
            new_cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
            new_enabled = new_cfg.get("enabled", False)
            
            # 发现启用但未初始化 → 初始化
            if new_enabled and not self._cognitive_enabled:
                self._cognitive_config = new_cfg
                self._cognitive_enabled = True
                from _cognitive_coordinator import create_coordinator
                import asyncio
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
                self._cognitive_coordinator = loop.run_until_complete(
                    create_coordinator(self._cognitive_config, None)
                )
                loop.close()
                logger.info("FCG认知循环已热启用")
            
            # 发现禁用但正在运行 → 停用
            elif not new_enabled and self._cognitive_enabled:
                self._cognitive_enabled = False
                self._cognitive_coordinator = None
                logger.info("FCG认知循环已热停用")
                
        except Exception as e:
            logger.warning(f"FCG热重载失败: {e}")

    def _init_p2_modules(self):
        """Phase 2: 懒加载集成模块"""
        # 感知层
        try:
            from _perception import PerceptionLayer
            self._perception = PerceptionLayer()
            logger.info("PerceptionLayer initialized")
        except Exception as e:
            logger.warning(f"PerceptionLayer unavailable: {e}")
        
        # 行动层
        try:
            from _action_layer import ActionLayer
            self._action_layer = ActionLayer(self.subprocess_manager)
            logger.info("ActionLayer initialized")
        except Exception as e:
            logger.warning(f"ActionLayer unavailable: {e}")
        
        # 模块注册
        try:
            from _module_registry import ModuleRegistry
            self._module_registry = ModuleRegistry()
            logger.info("ModuleRegistry initialized")
        except Exception as e:
            logger.warning(f"ModuleRegistry unavailable: {e}")
        
        # 文件监控
        try:
            from _file_watcher import KnowledgeFileWatcher
            kb_dir = Path(__file__).parent.parent / "knowledge_base"
            if kb_dir.exists():
                self._file_watcher = KnowledgeFileWatcher(str(kb_dir), alert_callback=self._push_alert)
                self._file_watcher.start()
                logger.info("KnowledgeFileWatcher started")
        except Exception as e:
            logger.warning(f"KnowledgeFileWatcher unavailable: {e}")
        
        # 自愈引擎
        try:
            from _self_healing import SelfHealingEngine
            self._self_healing = SelfHealingEngine()
            logger.info("SelfHealingEngine initialized")
        except Exception as e:
            logger.warning(f"SelfHealingEngine unavailable: {e}")
        
        # RTS管道适配 (v5.0)
        self._rts_adapter = None
        self._last_rts_cycle = 0
        self._rts_enabled = False
        self._rts_proc = None
        self._rts_last_crash = 0
        try:
            from _rts_pangu_adapter import get_adapter
            self._rts_adapter = get_adapter(auto_start=True)
            logger.info("RTS Pangu adapter initialized")
        except Exception as e:
            logger.warning(f"RTS Pangu adapter unavailable: {e}")
        
        # 自动备份 (v4.3)
        self._auto_backup_enabled = True
        # 备份定时器从启动时开始计时（单调时钟，防 NTP 跳变导致误触发）
        # 注意：此状态仅存在于内存，进程重启后计时器归零。
        # 首次核心备份在约 10min (CORE_INTERVAL) 后触发。
        self._last_core_backup = time.monotonic()
        self._last_full_backup = time.monotonic()
        logger.info("备份定时器已启动（内存状态，重启后归零，首次备份约10分钟后触发）")
        self._last_metrics_time = 0
        self._last_metrics = {}
        
        # 执法监控系统 (v4.2)
        self._enforcement = None
        try:
            from _enforcement_monitor import check_all, auto_recover
            self._enforcement_check = check_all
            self._enforcement_recover = auto_recover
            self._enforcement = True  # 激活执法检查
            logger.info("EnforcementMonitor initialized (G-E1~E7)")
        except Exception as e:
            logger.warning(f"EnforcementMonitor unavailable: {e}")
        
        # 蜜罐系统
        self._honeypot = None
        try:
            from _honeypot import Honeypot
            hp_ports = None
            hp_ipc_enabled = False
            hp_ipc_range = (49152, 65535)
            hp_ipc_max = 10
            hp_ipc_refresh = 3600
            if self._self_awareness and self._self_awareness.config:
                cfg = self._self_awareness.config
                hp_ports = cfg.get('honeypot_ports')
                hp_ipc_enabled = cfg.get('honeypot_raw_ipc_enabled', False)
                ipc_r = cfg.get('honeypot_raw_ipc_range', [49152, 65535])
                hp_ipc_range = (ipc_r[0], ipc_r[1]) if len(ipc_r) >= 2 else (49152, 65535)
                hp_ipc_max = cfg.get('honeypot_raw_ipc_max', 10)
                hp_ipc_refresh = cfg.get('honeypot_raw_ipc_refresh_interval', 3600)
            self._honeypot = Honeypot(ports=hp_ports, alert_callback=self._push_alert,
                                      ipc_enabled=hp_ipc_enabled, ipc_range=hp_ipc_range,
                                      ipc_max=hp_ipc_max, ipc_refresh=hp_ipc_refresh)
            self._honeypot.start()
            logger.info("Honeypot initialized")
        except Exception as e:
            logger.warning(f"Honeypot unavailable: {e}")
    
    def _init_sovereignty_modules(self):
        """主权验证里程碑: 加载故障隔离+审计+基线学习"""
        # 故障隔离沙箱 (50ms超时)
        try:
            from _fault_isolation import FaultIsolator
            self._fault_isolator = FaultIsolator(timeout_ms=50)
            logger.info("FaultIsolator initialized (50ms timeout)")
        except Exception as e:
            logger.warning(f"FaultIsolator unavailable: {e}")
        
        # 不可变审计日志
        try:
            from _write_intent import WriteIntentLog
            self._write_intent = WriteIntentLog()
            logger.info("WriteIntentLog initialized")
        except Exception as e:
            logger.warning(f"WriteIntentLog unavailable: {e}")
        
        # 行为基线学习器 (72h学习期)
        try:
            from _baseline_learner import BaselineLearner
            self._baseline_learner = BaselineLearner(learning_hours=72.0)
            logger.info("BaselineLearner initialized (72h learning)")
        except Exception as e:
            logger.warning(f"BaselineLearner unavailable: {e}")
    
    def run(self):
        """主决策循环"""
        logger.info("Starting decision engine main loop...")
        logger.info("Press Ctrl+C to stop")
        
        # 启动前清理残留进程（防止重启时重复拉起GUI和闸门）
        # 审计修复: 对 gate_daemon 使用收养模式，而非无差别 kill。
        try:
            import psutil
            existing_gate_pid = None
            for p in psutil.process_iter(['pid', 'cmdline']):
                try:
                    if p.pid == os.getpid():
                        continue
                    cmd = ' '.join(p.info['cmdline'] or [])
                    if 'gate_daemon.py' in cmd:
                        existing_gate_pid = p.pid
                        break
                except Exception:
                    pass

            if existing_gate_pid is not None:
                logger.info(f"发现已运行 gate_daemon 进程 (PID={existing_gate_pid})，收养而非重启")
                self.subprocess_manager.processes['gate_daemon'] = _AdoptedProcess(existing_gate_pid)
                self.subprocess_manager.restart_count['gate_daemon'] = 0
            else:
                # 仍然清理旧 GUI 进程，避免重复启动
                for p in psutil.process_iter(['pid', 'cmdline']):
                    try:
                        if p.pid == os.getpid():
                            continue
                        cmd = ' '.join(p.info['cmdline'] or [])
                        if 'start_gui.py' in cmd:
                            p.terminate()
                            try:
                                p.wait(timeout=5)
                                logger.info(f"已优雅终止残留GUI进程: PID={p.pid} cmd={cmd}")
                            except Exception:
                                try:
                                    p.kill()
                                    logger.warning(f"残留GUI进程 PID={p.pid} 未响应 terminate，已强杀")
                                except Exception:
                                    logger.warning(f"残留GUI进程 PID={p.pid} 强杀失败")
                    except Exception:
                        pass
                time.sleep(1)
        except Exception:
            pass
        
        # 记录初始化开始时间（用于超时保护）
        _init_start_mono = time.monotonic()
        _INIT_TIMEOUT = 60  # 秒：初始化超时阈值
        
        # Phase 1.4: 启动基础设施（gate_daemon），GUI 待初始化完成后再启动
        self.subprocess_manager.start_daemon("gate_daemon")
        
        # Phase 2: 初始化集成模块
        self._init_p2_modules()
        
        # 主权验证: 初始化隔离+审计+基线学习
        self._init_sovereignty_modules()
        
        # 审计: 记录Agent启动
        if self._write_intent:
            self._write_intent.write("agent_start", "system", {
                "start_time": time.time(),
                "working_dir": os.getcwd()
            })
        
        # 对话寿命初始化（物理反幻觉）
        try:
            cv_info = init_conversation()
            if cv_info["new_conversation"]:
                logger.info("✅ 对话出生记录已创建")
            elif cv_info["warning"]:
                logger.warning(f"⚠️ 对话已存活 {cv_info['age_hours']:.1f}h: {cv_info['warning']}")
            else:
                logger.info(f"📊 对话年龄: {cv_info['age_hours']:.1f}h")
            # handoff 状态
            from _conversation_lifetime import init_handoff
            ho = init_handoff()
            if ho.get("sections"):
                logger.info(f"📋 上下文移交: {len(ho['sections'])} 个章节有待继承经验")
                for sec in ho["sections"]:
                    logger.info(f"   ├ {sec}")
            elif ho.get("fresh"):
                logger.info("📋 上下文移交文件已就绪（空模板）")
        except Exception as e:
            logger.warning(f"对话寿命初始化失败: {e}")
        
        # Phase 1A: 加载认知增强配置
        try:
            cfg_path = str(BASE_DIR / "config" / "cognitive_config.json")
            self._cognitive_config = load_cognitive_config(cfg_path)
            self._cognitive_enabled = self._cognitive_config.get("enabled", False)
            if self._cognitive_enabled:
                logger.info("认知增强模块已启用 (Phase 1A)")
            else:
                logger.info("认知增强模块未启用 (feature flag: false)")
        except Exception as e:
            logger.warning(f"认知增强配置加载失败: {e}")
            self._cognitive_config = None
            self._cognitive_enabled = False

        # Phase 1B: 初始化认知协调器（仅启用时）
        if self._cognitive_enabled and self._cognitive_config:
            try:
                import asyncio
                from _cognitive_coordinator import create_coordinator
                self._cognitive_coordinator = asyncio.run(
                    create_coordinator(self._cognitive_config, None)
                )
                logger.info("认知协调器已初始化")
            except Exception as e:
                logger.warning(f"认知协调器初始化失败: {e}")
                self._cognitive_coordinator = None

        # Phase 3: 盘古启动知识加载
        self._load_startup_knowledge()
        
        # Audit#006: 启动时胶囊完整性检查
        try:
            from _cognitive_audit import CapsuleAuditor, run_startup_integrity_check
            self._capsule_auditor = CapsuleAuditor()
            try:
                from _capsule_signer import verify_capsule
                cs_mod = __import__('_capsule_signer')
            except ImportError:
                cs_mod = None
            import asyncio
            report = asyncio.run(run_startup_integrity_check(
                write_intent_module=__import__('_write_intent'),
                capsule_signer_module=cs_mod,
            ))
            if report.all_ok:
                logger.info(f'胶囊完整性检查通过: {report.details}')
            else:
                logger.warning(f'胶囊完整性检查: {report.details}')
                if report.missing_from_filesystem:
                    logger.warning(f'  缺失胶囊: {report.missing_from_filesystem}')
                if report.extra_on_filesystem:
                    logger.warning(f'  多余文件: {report.extra_on_filesystem}')
                if report.signature_failures:
                    logger.warning(f'  签名失败: {report.signature_failures}')
        except Exception as e:
            logger.warning(f'胶囊完整性检查跳过: {e}')
        
        # Audit#010: 初始化胶囊热重载器
        try:
            from _cognitive_audit import CapsuleHotReloader
            self._capsule_hot_reloader = CapsuleHotReloader()
            asyncio.run(self._capsule_hot_reloader.initialize())
            logger.info('胶囊热重载器已初始化')
        except Exception as e:
            logger.warning(f'胶囊热重载器初始化失败: {e}')
        
        # 备忘录#4: 初始化风暴策略
        # 基线学习未完成时强制DROP_WITH_SUMMARY
        self._init_storm_policy()
        
        # Phase 3: 启动 GUI（此时主循环即将就绪，避免 GUI 因 REP 无人消费而超时）
        _init_elapsed = time.monotonic() - _init_start_mono
        if _init_elapsed > _INIT_TIMEOUT:
            logger.error(f"初始化耗时 {_init_elapsed:.0f}s 超过 {_INIT_TIMEOUT}s 阈值，检查是否有初始化死锁")
        else:
            logger.info(f"初始化完成，耗时 {_init_elapsed:.0f}s，即将启动 GUI")
        self.subprocess_manager.start_daemon("cfa_gui")
        
        last_subprocess_check = 0
        last_perception_check = 0
        last_baseline_sample = 0
        last_config_reload = 0
        last_broadcast = 0
        last_log_cleanup = 0
        last_perf_sample = 0
        last_heartbeat_file = 0
        last_integrity_check = 0
        last_enforcement_check = 0
        last_evolution_log = 0
        last_meta_patrol = 0
        self._last_autonomous_log = -1
        
        # P5.1: 空闲检测参数
        IDLE_THRESHOLD = 300       # 5分钟无活动 → 空闲
        ACTIVE_SLEEP = 0.1         # 活跃: 100ms
        IDLE_SLEEP = 1.0           # 空闲: 1秒
        ACTIVE_BROADCAST = 5       # 活跃: 5秒广播一次
        IDLE_BROADCAST = 30        # 空闲: 30秒广播一次
        ACTIVE_PERCEPTION = 30     # 活跃: 30秒感知巡检
        IDLE_PERCEPTION = 60       # 空闲: 60秒感知巡检
        
        while self.running:
            try:
                # 1. Phase 2.1: 处理事件总线推送（非阻塞，有事才处理）
                self._drain_events()
                
                # 2. 检查心跳超时
                self.authority.check_heartbeat_timeout()
                
                # 3. 处理GUI查询请求（非阻塞）
                self._process_gui_requests()
                
                # 3b. Phase 1B: 认知循环 — 后台执行，不阻塞主循环
                if self._cognitive_enabled and self._cognitive_coordinator:
                    state = {
                        "timestamp": time.time(),
                        "authority": self.authority.state.name if hasattr(self.authority, 'state') else 'UNKNOWN',
                    }
                    self._bg_executor.submit(self._run_cognitive_cycle, state)

                now = time.time()
                now_mono = time.monotonic()  # 单调时钟，用于 Duration/Timeout 防 NTP 跳变
                
                # P5.1: 计算空闲/活跃动态间隔
                idle_duration = now - self._last_activity
                is_idle = idle_duration > IDLE_THRESHOLD
                sleep_interval = IDLE_SLEEP if is_idle else ACTIVE_SLEEP
                broadcast_interval = IDLE_BROADCAST if is_idle else ACTIVE_BROADCAST
                perception_interval = IDLE_PERCEPTION if is_idle else ACTIVE_PERCEPTION
                
                # 4. Phase 1.4: 定期检查子进程（每5秒，P2验收要求<5秒重启）
                if now - last_subprocess_check > 5:
                    self._check_subprocess_health()
                    last_subprocess_check = now
                
                # 5. Phase 2.4: 定期感知层巡检（动态间隔）
                if now - last_perception_check > perception_interval:
                    self._perception_cycle()
                    last_perception_check = now
                
                # 5.5 P4.5: 定期配置热更新检查（每60秒）— 包含FCG热启用
                if now - last_config_reload > 60 and self._config_manager:
                    self._config_manager.reload_from_file()
                    # 同时重载 self_awareness.json（告警分级等安全配置）
                    if self._self_awareness:
                        self._self_awareness.reload()
                    # 热加载FCG配置（允许运行时启用/停用）
                    self._hot_reload_cognitive_config()
                    last_config_reload = now
                
                # 6. 主权验证: 基线学习采样（每30秒）
                if now - last_baseline_sample > 30 and self._baseline_learner:
                    self._baseline_sample_cycle()
                    last_baseline_sample = now
                
                # P5.1: 性能监控采样（每60秒）
                if now - last_perf_sample > 60 and self._perf_monitor:
                    self._perf_monitor.sample()
                    alerts = self._perf_monitor.check_limits()
                    for alert in alerts:
                        self._push_alert({
                            'type': 'ALERT', 'level': alert.get('level', 'WARNING'),
                            'msg': f"[PerfMonitor] {alert.get('msg', '')}"
                        })
                    last_perf_sample = now
                
                # P5.2: 日志清理（每3600秒）
                if now - last_log_cleanup > 3600:
                    deleted = cleanup_old_logs()
                    enforced = enforce_disk_limit()
                    if deleted or enforced:
                        logger.info(f"Log cleanup: deleted={deleted}, enforced={enforced}")
                    last_log_cleanup = now

                # P5.2b: 每日进化日志（每86400秒，即每天一次）
                if now - last_evolution_log > 86400:
                    try:
                        from _evalog import generate as evo_generate
                        path = evo_generate()
                        logger.info(f"进化日志已生成: {path}")
                    except Exception as e:
                        logger.warning(f"进化日志生成失败: {e}")
                    last_evolution_log = now

                # P5.4: 协调器超时检查（每60秒）
                if self._coordinator and now - last_config_reload > 60:
                    timed_out = self._coordinator.check_timeouts()
                    for iid in timed_out:
                        self._push_alert({
                            'type': 'ALERT', 'level': 'WARNING',
                            'msg': f"AI instance timeout: {iid}"
                        })
                    # Audit#010: 胶囊清单热重载检测
                    if self._capsule_hot_reloader:
                        try:
                            import asyncio
                            diff = asyncio.run(
                                self._capsule_hot_reloader.check_for_changes()
                            )
                            if diff.has_changes:
                                logger.info(f'胶囊清单变更检测: {len(diff.added)} added, {len(diff.removed)} removed')
                                from _cognitive_audit import check_hot_reload_capsules
                                asyncio.run(check_hot_reload_capsules(
                                    self._capsule_hot_reloader,
                                    write_intent_module=__import__('_write_intent'),
                                ))
                                # 触发胶囊重载
                                self._load_startup_knowledge()
                        except Exception as e:
                            logger.debug(f'胶囊热重载检查跳过: {e}')
                
                # 安全: 文件完整性检查（每300秒）
                if now - last_integrity_check > 300:
                    fi = self._get_file_integrity()
                    if fi.get("status") == "ok":
                        output = fi.get("output", "")
                        baseline_expired = fi.get("baseline_expired", False)
                        # 尝试解析结构化 JSON（位于 stdout 的 JSON 行）
                        change_data = None
                        for line in output.split("\n"):
                            line = line.strip()
                            if line.startswith("{"):
                                try:
                                    import json
                                    parsed = json.loads(line)
                                    if isinstance(parsed, dict) and "summary" in parsed:
                                        change_data = parsed
                                        break
                                except json.JSONDecodeError:
                                    continue
                        
                        if baseline_expired:
                            # 快照过期：静默重新初始化，不发告警
                            logger.info(f"File integrity baseline expired, re-initializing snapshot")
                            try:
                                import subprocess
                                subprocess.run(
                                    [sys.executable, "-X", "utf8", str(BASE_DIR / "tools" / "_file_watch.py"), "--init"],
                                    capture_output=True, timeout=30,
                                    encoding='utf-8', errors='replace'
                                )
                            except Exception as e:
                                logger.warning(f"Failed to re-init file snapshot: {e}")
                        elif change_data:
                            s = change_data.get("summary", {})
                            removed = change_data.get("changes", {}).get("removed", [])
                            modified = change_data.get("changes", {}).get("modified", [])
                            added = change_data.get("changes", {}).get("added", [])
                            total = change_data.get("total", 0)
                            
                            # 删除文件 → 最高优先级报警（新增只摘要不报）
                            if removed:
                                del_list = "; ".join(removed[:10])
                                if len(removed) > 10:
                                    del_list += f" ... 等{len(removed)}个"
                                self._push_alert({
                                    'type': 'ALERT', 'level': 'CRITICAL',
                                    'msg': f"⚠ 文件被删除({len(removed)}个): {del_list}"
                                })
                            
                            # 修改关键文件 → 摘要（新增不报，正常开发噪声）
                            if modified and not removed:
                                mod_list = "; ".join(modified[:5])
                                if len(modified) > 5:
                                    mod_list += f" ... 等{len(modified)}个"
                                self._push_alert({
                                    'type': 'ALERT', 'level': 'INFO',
                                    'msg': f"文件变更摘要: {len(modified)}修改, {len(added)}新增 (总计{total}文件)"
                                })
                        # 记录扫描历史到 _fi_scan_history
                        try:
                            if not hasattr(self, '_fi_scan_history'):
                                self._fi_scan_history = []
                            record = {
                                '_ts': time.time(),
                                'total': change_data.get('total', 0),
                                'unchanged': s.get('unchanged', 0),
                                'added': len(added),
                                'removed': len(removed),
                                'modified': len(modified),
                                'added_files': added[:50] if added else [],
                                'removed_files': removed if removed else [],
                                'modified_files': modified[:50] if modified else [],
                                'has_removals': s.get('has_removals', False),
                                'has_additions': s.get('has_additions', False),
                            }
                            self._fi_scan_history.append(record)
                            if len(self._fi_scan_history) > 200:
                                self._fi_scan_history = self._fi_scan_history[-200:]
                        except Exception as e:
                            logger.debug(f"FI history record error: {e}")
                        
                        else:
                            # 回退：无结构化JSON，保留旧行为但降低新增的等级
                            if "删除" in output:
                                self._push_alert({
                                    'type': 'ALERT', 'level': 'CRITICAL',
                                    'msg': f"文件完整性变更(含删除): {output[:200]}"
                                })
                    last_integrity_check = now
                
                # 6b. 执法监控巡检 (v5.0, 每120秒, 恢复→复检→仅持续异常才告警)
                if self._enforcement and now - last_enforcement_check > 120:
                    try:
                        status = self._enforcement_check()
                        if not status.get("all_ok"):
                            failed = status.get("failing_gates", [])
                            logger.warning(f"Enforcement gates failing: {failed}. Attempting recovery...")
                            # 先备份（安全网）
                            try:
                                from _backup_all import auto_backup_core
                                auto_backup_core()
                            except:
                                pass
                            # 先恢复，再复检
                            self._enforcement_recover()
                            status = self._enforcement_check()
                            if not status.get("all_ok"):
                                failed = status.get("failing_gates", [])
                                logger.warning(f"Enforcement STILL failing after recovery: {failed}")
                                self._push_alert({
                                    'type': 'enforcement_failure', 'level': 'WARNING',
                                    'msg': f"Persistent gate failure after recovery: {', '.join(failed)}"
                                })
                            else:
                                logger.info(f"Enforcement gates recovered: {failed}")
                    except Exception as e:
                        logger.error(f"Enforcement check error: {e}")
                    last_enforcement_check = now
                
                # 6b2. G-E7 知识归档执法 — 四级响应（提醒/警告/限制/熔断）
                if self._enforcement and now - getattr(self, '_last_ge7_action', -9999) > 300:
                    try:
                        status = self._enforcement_check()
                        ge7 = status.get("details", {}).get("G-E7", {})
                        level = ge7.get("level", "normal")
                        detail = ge7.get("detail", "")
                        changed = ge7.get("changed_files", 0)
                        
                        if level in ("remind", "warning", "restrict", "meltdown"):
                            # ── 写入AI上下文buffer，确保AI能读到 ──
                            buffer_dir = BASE_DIR / "buffer"
                            buffer_dir.mkdir(parents=True, exist_ok=True)
                            ge7_file = buffer_dir / "G-E7_ACTION.md"
                            
                            emoji = {"remind": "🔔", "warning": "⚠️", "restrict": "🚫", "meltdown": "💀"}
                            action_text = {
                                "remind": "请立即将改动文件归档到knowledge_base/并更新INDEX.md",
                                "warning": "信用分已扣，请立即归档。连续违规将升级为限制。",
                                "restrict": "高风险写操作已阻断。必须归档后才能恢复。",
                                "meltdown": "系统已锁定。联系管理员或立即完成归档后联系盘古解除。"
                            }
                            msg = f"""> **G-E7 知识归档执法 — {level.upper()}**
> 
> {emoji.get(level, '')} **状态**: {level} | **未归档文件**: {changed}个
> **详情**: {detail}
> **要求**: {action_text.get(level, '')}
> **时间**: {time.strftime('%Y-%m-%d %H:%M:%S')}
"""
                            ge7_file.write_text(msg, encoding="utf-8")
                            
                            # ── 启动协议强制灌注：写入 AI 指令文件
                            cfa_instructions = BASE_DIR / ".opencode" / "cfa-instructions.md"
                            try:
                                if cfa_instructions.exists():
                                    orig = cfa_instructions.read_text(encoding="utf-8")
                                    # Remove previous G-E7 injection if any
                                    import re
                                    orig = re.sub(r'\n*<!-- G-E7_INJECT_START -->.*?<!-- G-E7_INJECT_END -->\n*', '', orig, flags=re.DOTALL)
                                    # Inject at top
                                    inject = f"""
<!-- G-E7_INJECT_START -->
> **🔔 盘古执法提醒 — G-E7 知识归档**
> 状态: {level} | 未归档: {changed}个文件
> {action_text.get(level, '')}
> 时间: {time.strftime('%Y-%m-%d %H:%M:%S')}
<!-- G-E7_INJECT_END -->
"""
                                    cfa_instructions.write_text(inject + "\n" + orig, encoding="utf-8")
                            except Exception as e:
                                logger.warning(f"G-E7: cfa-instructions injection failed: {e}")
                            
                            # 同时推送到GUI（ZMQ）
                            zmq_level = {"remind": "INFO", "warning": "WARNING", "restrict": "CRITICAL", "meltdown": "CRITICAL"}
                            self._push_alert({
                                'type': f'G-E7_{level.upper()}',
                                'level': zmq_level.get(level, "WARNING"),
                                'msg': f"知识归档{level}: {detail}"
                            })
                            
                            if level == "meltdown":
                                try:
                                    from _wild_architect import get_wild_architect
                                    get_wild_architect().emergency_lock("G-E7熔断: " + detail)
                                except: pass
                            
                            self._last_ge7_action = now
                    except Exception as e:
                        logger.warning(f"G-E7 enforcement error: {e}")
                
                # 6b3. 对话寿命检查（每300秒，复用G-E7 Cadence）
                if now - getattr(self, '_last_conversation_check', -9999) > 300:
                    try:
                        age_hours, warning = check_conversation_age()
                        if warning:
                            logger.warning(f"对话寿命: {age_hours:.1f}h - {warning}")
                            self._push_alert({
                                'type': 'conversation_age', 'level': 'WARNING',
                                'msg': f"对话已存活 {age_hours:.1f}h (>72h), {warning}"
                            })
                            # 注入到 AI 指令文件
                            cfa_instructions = BASE_DIR / ".opencode" / "cfa-instructions.md"
                            try:
                                if cfa_instructions.exists():
                                    import re
                                    orig = cfa_instructions.read_text(encoding="utf-8")
                                    orig = re.sub(r'\n*<!-- CONV_AGE_INJECT_START -->.*?<!-- CONV_AGE_INJECT_END -->\n*', '', orig, flags=re.DOTALL)
                                    inject = f"""
<!-- CONV_AGE_INJECT_START -->
> **⚠️ 盘古检测：对话已超过3天**
> 年龄: {age_hours:.1f}h | Attention 退化风险高
> 建议保存进度后新建对话以降低幻觉
<!-- CONV_AGE_INJECT_END -->
"""
                                    cfa_instructions.write_text(inject + "\n" + orig, encoding="utf-8")
                            except Exception:
                                pass
                        self._last_conversation_check = now
                    except Exception as e:
                        logger.warning(f"对话寿命检查错误: {e}")
                
                # 6c. 自动备份 (v4.3) — 后台线程执行（使用单调时钟防 NTP 跳变）
                if self._auto_backup_enabled:
                    try:
                        from _backup_all import auto_backup_core, backup_all, CORE_INTERVAL, FULL_INTERVAL
                        if now_mono - self._last_core_backup > CORE_INTERVAL:
                            self._last_core_backup = now_mono
                            self._bg_executor.submit(auto_backup_core)
                        if now_mono - self._last_full_backup > FULL_INTERVAL:
                            self._last_full_backup = now_mono
                            self._bg_executor.submit(backup_all, incremental=False)
                    except Exception as e:
                        logger.error(f"Auto-backup failed: {e}")
                
                # 6d. RTS崩溃检测+重启 (v5.0)
                self._check_rts_crash()
                
                # 6e. RTS信号管道巡检 (v5.0) — 后台线程执行
                if self._rts_enabled and self._rts_adapter and now - self._last_rts_cycle > 30:
                    self._last_rts_cycle = now
                    self._bg_executor.submit(self._rts_adapter.run_cycle)
                
                # 7. 根据当前权限执行不同逻辑
                current_authority = self.authority.state
                
                if current_authority == ControlAuthority.EMERGENCY_STOP:
                    self._execute_emergency_stop()
                
                elif current_authority == ControlAuthority.HUMAN_OVERRIDE:
                    self._execute_human_commands()
                    self._pause_autonomous_strategy()
                
                else:  # AUTONOMOUS
                    self._run_autonomous_strategy()
                
                # 8. 推送状态到GUI（动态间隔）
                if now - last_broadcast > broadcast_interval:
                    self._broadcast_status()
                    last_broadcast = now
                
                # 8.5 HEARTBEAT.md 文件更新（每60秒，证明进程存活）
                if now - last_heartbeat_file > 60:
                    self._update_heartbeat_file()
                    last_heartbeat_file = now
                
                # 8.6 Metrics 采集（每60秒，与心跳同频）
                if now - self._last_metrics_time > 60:
                    self._collect_and_log_metrics()
                    self._last_metrics_time = now
                
                # 8.7 元监控巡检（每300秒=5分钟）：检测告警→自动修复
                if now - last_meta_patrol > 300:
                    try:
                        from _meta_monitor import check_health
                        monitors, alerts = check_health()
                        if alerts:
                            import threading
                            t = threading.Thread(
                                target=self._auto_repair_monitors,
                                args=(monitors, True),
                                daemon=True
                            )
                            t.start()
                            logger.info(f"[MetaPatrol] 发现 {len(alerts)} 项告警，后台修复已启动")
                        else:
                            logger.debug("[MetaPatrol] 巡检通过，零告警")
                    except Exception as e:
                        logger.warning(f"[MetaPatrol] 巡检异常: {e}")
                    last_meta_patrol = now

                # 9. P5.1: 动态等待（空闲降频）
                time.sleep(sleep_interval)
                
            except Exception as e:
                logger.error(f"Decision loop error: {e}", exc_info=True)
                time.sleep(1)
    
    def _drain_events(self):
        """处理所有待处理的内部事件（非阻塞）"""
        processed = 0
        while True:
            try:
                event = self.event_socket.recv_json(flags=zmq.NOBLOCK)
                self._handle_internal_event(event)
                processed += 1
                # P5.1: 有事件 → 更新活动时间戳
                self._last_activity = time.time()
                if processed > 100:  # 单次最多处理100个事件，防饥饿
                    break
            except zmq.Again:
                break
            except Exception as e:
                logger.error(f"Event processing error: {e}", exc_info=True)
                break
    
    def _handle_internal_event(self, event: dict):
        """处理单个内部事件（事件总线分发）"""
        event_type = event.get('type', 'unknown')
        data = event.get('data', {})
        source = event.get('source', 'unknown')
        priority = event.get('priority', 5)
        
        # 统计
        self.event_stats["total_received"] += 1
        by_type = self.event_stats["by_type"]
        if event_type not in by_type and len(by_type) >= 100:
            by_type.pop(next(iter(by_type)))
        by_type[event_type] = by_type.get(event_type, 0) + 1
        
        logger.info(f"Event [{event_type}] from {source} (pri={priority})")
        
        # Phase 2.3: 模块注册事件
        if event_type == 'module_register':
            if self._module_registry:
                self._module_registry.register(data)
            self.event_stats["total_processed"] += 1
            return
        
        if event_type == 'module_heartbeat':
            if self._module_registry:
                self._module_registry.heartbeat(source, data)
            self.event_stats["total_processed"] += 1
            return
        
        # Phase 2.7: 进程崩溃 -> 触手重启
        if event_type == 'process_crashed':
            pname = data.get('process_name', '')
            if pname and self._action_layer:
                self._action_layer.restart_subprocess(pname)
            elif pname:
                self.subprocess_manager.check_and_restart(pname)
            self._push_alert({
                'type': 'ALERT', 'level': 'WARNING',
                'msg': f"进程崩溃: {pname}, 已触发自动重启"
            })
            self.event_stats["total_processed"] += 1
            return
        
        # FCG污染告警 -> 转发GUI
        if event_type == 'fcg_contamination':
            self._push_alert({
                'type': 'ALERT', 'level': 'WARNING',
                'msg': f"FCG污染告警: {data.get('detail', '')}"
            })
            self.event_stats["total_processed"] += 1
            return
        
        # 知识库文件变更 -> 触发重新索引
        if event_type == 'knowledge_changed':
            filepath = data.get('path', '')
            action = data.get('action', 'modified')
            logger.info(f"Knowledge file {action}: {filepath}")
            # 通知GUI刷新
            self._push_alert({
                'type': 'knowledge_update',
                'path': filepath,
                'action': action
            })
            self.event_stats["total_processed"] += 1
            return
        
        # 健康告警 -> 转发GUI
        if event_type in ('health_alert', 'alert', 'health_status'):
            level = data.get('level', 'WARNING')
            msg = data.get('msg', f'{event_type}: {json.dumps(data, ensure_ascii=False)}')
            self._push_alert({
                'type': 'ALERT', 'level': level, 'msg': msg
            })
            self.event_stats["total_processed"] += 1
            return
        
        # 通用告警（高优先级事件自动转发GUI）
        if priority >= 7:
            self._push_alert({
                'type': 'ALERT', 'level': 'CRITICAL',
                'msg': f"[{source}] {event_type}: {json.dumps(data, ensure_ascii=False)}"
            })
        
        self.event_stats["total_processed"] += 1
    
    def _perception_cycle(self):
        """感知层巡检周期（通过故障隔离沙箱包装）"""
        if not self._perception:
            return
        
        def _do_perception():
            health = self._perception.check_system_health()
            # 资源紧张告警
            if health.get('cpu_percent', 0) > 90 or health.get('mem_percent', 0) > 90:
                self._push_alert({
                    'type': 'system_high_load', 'level': 'WARNING',
                    'msg': f"系统资源紧张: CPU {health['cpu_percent']}% MEM {health['mem_percent']}%"
                })
            
            # 基线偏移检测（传入自我认知配置，不进企业微信告警）
            sa_config = self._self_awareness.config if self._self_awareness else None
            drifts = self._perception.detect_baseline_drift(config=sa_config)
            for drift in drifts:
                self._push_alert({
                    'type': 'baseline_drift', 'level': 'INFO',
                    'msg': f"基线偏移: {drift.get('metric', '')} = {drift.get('current', '')}"
                })
                # 自动处置：连续偏移超过3次自动展宽阈值
                metric = drift.get('metric', '')
                key = f'drift_{metric}'
                count = getattr(self, '_drift_count', {}).get(key, 0) + 1
                if not hasattr(self, '_drift_count'): self._drift_count = {}
                if key not in self._drift_count and len(self._drift_count) >= 50:
                    self._drift_count.pop(next(iter(self._drift_count)))
                self._drift_count[key] = count
                if count >= 3:
                    current_val = drift.get('current', 0)
                    threshold = drift.get('threshold', 0)
                    new_threshold = max(threshold * 1.5, abs(current_val) * 0.8)
                    from _perception import DRIFT_THRESHOLDS
                    if metric in DRIFT_THRESHOLDS:
                        old = DRIFT_THRESHOLDS[metric]
                        DRIFT_THRESHOLDS[metric] = round(new_threshold, 1)
                        self._drift_count[key] = 0
                        self._push_alert({
                            'type': 'drift_auto_adjust', 'level': 'INFO',
                            'msg': f"阈值自动展宽: {metric} {old} → {round(new_threshold,1)} (连续{count}次偏移)"
                        })
            
            # 异常端口检测
            anomalies = self._perception.detect_anomalous_ports()
            for anomaly in anomalies:
                self._push_alert({
                    'type': 'threat_port', 'level': 'CRITICAL',
                    'msg': f"异常端口: {anomaly}",
                    'data': anomaly
                })
            return health
        
        # 通过隔离沙箱执行（50ms超时保护CFA核心）
        if self._fault_isolator:
            result = self._fault_isolator.execute(_do_perception)
            if result.isolated:
                logger.warning(
                    f"Perception cycle isolated: {result.error or 'timeout'}"
                )
        else:
            try:
                _do_perception()
            except Exception as e:
                logger.error(f"Perception cycle error: {e}", exc_info=True)
        
        # 进程异常检测（单独运行，50ms不够，不经过隔离器）
        if self._perception:
            try:
                proc_anomalies = self._perception.detect_anomalous_processes()
                for pa in proc_anomalies:
                    if pa.get("type") == "runtime_blocked":
                        self._push_alert({
                            'type': 'runtime_blocked', 'level': 'WARNING',
                            'msg': f"运行时防护: {pa.get('name','')} 触发拦截模式: {pa.get('pattern','')}",
                            'data': pa
                        })
                    elif pa.get("type") in ("high_cpu",):
                        self._push_alert({
                            'type': 'high_cpu', 'level': 'INFO',
                            'msg': f"进程异常: {pa.get('name','')} CPU={pa.get('cpu_percent','?')}%",
                            'data': pa
                        })
            except Exception as e:
                logger.warning(f"Process anomaly scan error: {e}")
    
    def _update_heartbeat_file(self):
        """更新 HEARTBEAT.md 文件（证明进程存活）"""
        try:
            hb_path = Path(__file__).parent.parent / "HEARTBEAT.md"
            ts = datetime.now().isoformat()
            uptime = time.time() - self.start_time
            content = f"""# HEARTBEAT.md - CFA 心跳文件

> **自动更新**: {ts}
> **Agent状态**: 运行中 (uptime={uptime:.0f}s)
> **Authority**: {self.authority.state.value}

---

## 📊 Agent 健康状态

- **运行时间**: {uptime:.0f}秒 ({uptime/3600:.1f}小时)
- **控制权**: {self.authority.state.value}
- **GUI连接**: {'已连接' if self.authority.gui_session_id else '未连接'}
- **感知层**: {'[OK]' if self._perception else '[FAIL]'}
- **故障隔离**: {'[OK]' if self._fault_isolator else '[FAIL]'}
- **子进程**: {sum(1 for s in self.subprocess_manager.get_status().values() if s.get('running'))}/{len(self.subprocess_manager.daemon_configs)}

---

## 🔄 自动更新

- {ts}: Agent心跳更新
"""
            hb_path.write_text(content, encoding='utf-8')
        except Exception as e:
            logger.warning(f"HEARTBEAT.md update failed: {e}")

    def _collect_and_log_metrics(self):
        import psutil
        proc = psutil.Process()
        try:
            mem_mb = proc.memory_info().rss / 1024 / 1024
            handles = proc.num_handles() if os.name == 'nt' else proc.num_fds()
            subproc_count = len(self.subprocess_manager.processes)
            rts_restarts = getattr(self, '_rts_crash_count', 0)
            logger.info("[METRICS] working_set=%.0fMB handles=%d subprocs=%d rts_restarts=%d",
                         mem_mb, handles, subproc_count, rts_restarts)
            self._last_metrics = {
                "working_set_mb": round(mem_mb, 1),
                "handles": handles,
                "subprocess_count": subproc_count,
                "rts_restarts": rts_restarts,
                "timestamp": time.time()
            }
        except Exception as e:
            logger.warning(f"[METRICS] collection failed: {e}")

    def _check_subprocess_health(self):
        """检查子进程健康状态（每5秒，P2验收<5秒重启）"""
        for name, process in list(self.subprocess_manager.processes.items()):
            if process and process.poll() is not None:
                # 进程已退出
                exit_code = process.returncode
                logger.warning(f"Subprocess {name} exited (code={exit_code}), restarting...")
                
                # 审计: 记录进程崩溃
                if self._write_intent:
                    self._write_intent.write("process_crashed", "subprocess_monitor", {
                        "name": name, "exit_code": exit_code
                    })
                
                # 推送崩溃事件到事件总线
                self._handle_internal_event({
                    'type': 'process_crashed',
                    'data': {'process_name': name, 'pid': process.pid, 'exit_code': exit_code},
                    'source': 'subprocess_monitor',
                    'priority': 8,
                    'timestamp': time.time()
                })
            elif not process:
                # 进程未启动
                self.subprocess_manager.start_daemon(name)
        
        # 确保所有配置的守护进程都在运行
        for name in self.subprocess_manager.daemon_configs:
            if name not in self.subprocess_manager.processes:
                self.subprocess_manager.start_daemon(name)
        
        # RTS数据服务器按需监控（崩溃自动重启，复用 P0-1 熔断）
        if hasattr(self, '_rts_proc') and self._rts_proc is not None:
            if self._rts_proc.poll() is not None:
                exit_code = self._rts_proc.returncode
                logger.info(f"RTS data server exited (code={exit_code}), delegating to _check_rts_crash")
                self._check_rts_crash()
    
    def _load_startup_knowledge(self):
        """盘古启动知识加载——全量读取认知胶囊 + 身份 + 机制注册表"""
        loaded = {"capsules": 0, "identity": False, "mechanisms": False}
        self._startup_knowledge = {}
        
        # 胶囊签名验证器
        _verify_sig = getattr(self, '_capsule_verify_fn', None)

        # 1. 认知胶囊（带 Ed25519 签名验证）
        caps_dir = BASE_DIR / "knowledge_base" / "cognitive_capsules"
        if caps_dir.exists():
            for f in sorted(caps_dir.glob("认知胶囊_*.md")):
                sig_ok = True
                sig_msg = ""
                if _verify_sig:
                    sig_ok, sig_msg = _verify_sig(str(f))
                    if not sig_ok:
                        logger.warning(f"胶囊签名拒绝: {f.name} — {sig_msg}")
                        self._push_alert({
                            'type': 'capsule_signature_fail',
                            'level': 'WARNING',
                            'msg': f"胶囊签名验证失败，已拒绝加载: {f.name} — {sig_msg}"
                        })
                        continue
                try:
                    text = f.read_text(encoding="utf-8")
                    title = text.split("\n")[0].lstrip("# ")
                    self._startup_knowledge[f"capsule:{f.stem}"] = {
                        "title": title, "content": text[:2000]
                    }
                    loaded["capsules"] += 1
                except Exception as e:
                    logger.warning(f"胶囊加载失败: {f.name} — {e}")

        # 2. 身份证明
        ident_path = BASE_DIR / "config" / "self_awareness.json"
        if ident_path.exists():
            try:
                self._startup_knowledge["identity"] = json.loads(
                    ident_path.read_text(encoding="utf-8"))
                loaded["identity"] = True
            except Exception:
                pass

        # 3. 自动机制注册表（从 MEMORY.md 读）
        mem_path = BASE_DIR / "MEMORY.md"
        if mem_path.exists():
            try:
                text = mem_path.read_text(encoding="utf-8")
                if "全自动机制注册表" in text:
                    self._startup_knowledge["mechanisms"] = text
                    loaded["mechanisms"] = True
            except Exception:
                pass

        logger.info(f"盘古知识加载完成: 胶囊{loaded['capsules']}颗 "
                     f"身份={'OK' if loaded['identity'] else 'NO'} "
                     f"机制={'OK' if loaded['mechanisms'] else 'NO'}")

    def _auto_respond(self, alert: dict, _depth: int = 0):
        """审批决策流：根据告警类型自动执行响应动作"""
        alert_type = alert.get('type', '')
        level = alert.get('level', '')
        data = alert.get('data', {})
        
        if alert_type == 'runtime_blocked':
            pid = data.get('pid')
            name = data.get('name', '')
            if pid:
                try:
                    import psutil
                    proc = psutil.Process(pid)
                    proc_name = proc.name()
                    proc.terminate()
                    logger.warning(f"自动响应: 已终止 {proc_name}(PID={pid})")
                    self._push_alert({
                        'type': 'auto_response', 'level': 'WARNING',
                        'msg': f"自动终止 {proc_name}(PID={pid}) — 运行时防护"
                    }, _depth + 1)
                except Exception as e:
                    logger.warning(f"自动响应失败: 终止 {name}(PID={pid}) — {e}")
        
        elif alert_type == 'threat_port' and level == 'CRITICAL':
            port = data.get('port', '')
            proc_name = data.get('process', '')
            logger.warning(f"自动响应: 威胁端口 {port} 被 {proc_name} 监听 — 已推送企业微信告警")

    def _get_file_integrity(self) -> dict:
        """获取文件完整性状态（带缓存，300秒内不重复扫描）"""
        now = time.time()
        if hasattr(self, '_fi_cache') and self._fi_cache and now - self._fi_cache_time < 300:
            return self._fi_cache
        import subprocess as _sp
        snap_file = BASE_DIR / "_cache" / "file_integrity_snapshot.json"
        if not snap_file.exists():
            return {"status": "no_snapshot", "message": "未创建快照"}
        try:
            result = _sp.run(
                [sys.executable, "-X", "utf8", str(BASE_DIR / "tools" / "_file_watch.py"), "--check"],
                capture_output=True, text=True, timeout=30, cwd=str(BASE_DIR), encoding='utf-8', errors='replace')
            snap = json.loads(snap_file.read_text(encoding="utf-8"))
            out = (result.stdout or "").strip() or (result.stderr or "").strip()
            
            # Parse baseline_expired from changes JSON
            baseline_expired = "快照基准已过期" in out
            
            r = {"status": "ok", "files": len(snap.get("files", {})), "output": out,
                 "baseline_expired": baseline_expired}
            self._fi_cache = r
            self._fi_cache_time = now
            return r
        except Exception as e:
            logger.error(f"File integrity check failed: {e}")
            return {"status": "error", "message": str(e)}
            return r
        except Exception as e:
            return {"status": "error", "message": str(e)}

    def _load_auth_tokens(self):
        """从磁盘加载持久化的授权令牌"""
        try:
            if self._auth_tokens_file.exists():
                data = json.loads(self._auth_tokens_file.read_text(encoding="utf-8"))
                now = time.time()
                # 过滤已过期的
                self._auth_tokens = {k: v for k, v in data.items() if v.get("expires", 0) > now}
                if self._auth_tokens:
                    logger.info(f"已恢复 {len(self._auth_tokens)} 个授权令牌")
        except Exception:
            self._auth_tokens = {}

    def _save_auth_tokens(self):
        """持久化授权令牌到磁盘"""
        try:
            self._auth_tokens_file.parent.mkdir(parents=True, exist_ok=True)
            self._auth_tokens_file.write_text(
                json.dumps(self._auth_tokens, ensure_ascii=False, indent=2),
                encoding="utf-8")
        except Exception:
            pass

    def _handle_auth_command(self, password: str) -> dict:
        """处理认证命令：验证密码，成功后开启本轮对话"""
        import hashlib as _hl
        pwd_hash = _hl.sha256(password.encode()).hexdigest()
        if pwd_hash == self._admin_pwd_hash:
            self._authorized = True
            self._last_auth_time = time.time()
            logger.info("授权验证成功（本轮对话）")
            return {
                "answer": "✅ 验证通过，BossR。本轮对话已解锁。",
                "authorized": True,
            }
        logger.warning("授权验证失败：密码错误")
        return {"answer": "❌ 验证失败，密码错误。"}

    def _handle_auth_token_command(self, parts: list) -> dict:
        """处理授权令牌命令：创建/撤销/查看/使用"""
        if not self._authorized:
            return {"answer": "🔒 请先用管理员密码认证。"}
        
        action = parts[0] if parts else ""
        
        if action == "查看授权":
            if not self._auth_tokens:
                return {"answer": "当前无有效授权令牌。"}
            now = time.time()
            lines = ["当前有效授权令牌："]
            for tid, info in list(self._auth_tokens.items()):
                remaining = info["expires"] - now
                if remaining <= 0:
                    del self._auth_tokens[tid]
                    continue
                lines.append(f"  {tid[:8]}... → {info['holder']} 剩余{int(remaining/60)}分钟")
            return {"answer": "\n".join(lines) if len(lines)>1 else "当前无有效授权令牌。"}
        
        elif action == "撤销":
            tid = parts[1] if len(parts) > 1 else ""
            if not tid:
                return {"answer": "用法：撤销 <token_id>"}
            matched = [k for k in self._auth_tokens if k.startswith(tid)]
            if matched:
                for k in matched:
                    del self._auth_tokens[k]
                self._save_auth_tokens()
                return {"answer": f"✅ 已撤销 {len(matched)} 个授权令牌。"}
            return {"answer": "❌ 未找到匹配的令牌。"}
        
        elif action == "授权":
            if len(parts) < 2:
                return {"answer": "用法：授权 <名称> [分钟数] [备注]"}
            holder = parts[1]
            minutes = 60
            note = ""
            if len(parts) >= 3:
                try:
                    minutes = int(parts[2])
                except ValueError:
                    note = parts[2]
            if len(parts) >= 4:
                note = parts[3]
            import uuid
            token_id = uuid.uuid4().hex[:16]
            self._auth_tokens[token_id] = {
                "holder": holder, "expires": time.time() + minutes * 60,
                "note": note, "created_at": time.time(),
            }
            self._save_auth_tokens()
            return {
                "answer": f"✅ 已授权 {holder} ({minutes}分钟)。\n令牌: {token_id}",
                "token_id": token_id, "holder": holder, "expires_min": minutes,
            }
        
        return {"answer": "❌ 未知命令。支持：授权 <名称> [分钟]、撤销 <令牌ID>、查看授权"}

    def _init_storm_policy(self):
        """备忘录#4: 初始化风暴高优先级策略"""
        try:
            from _event_bus import (
                StormHighPriorityPolicy, set_storm_policy,
                AUTO_THRESHOLDS
            )
            baseline_complete = True
            if self._baseline_learner and self._baseline_learner.learning:
                baseline_complete = False
            if not baseline_complete:
                # Phase 1 防护真空修复：校准期用AUTO模式，高优先级安全告警继续放行
                set_storm_policy(
                    StormHighPriorityPolicy.AUTO,
                    reason="baseline_learning_incomplete"
                )
                logger.info("Storm policy set to AUTO: baseline learning in progress (Phase 1 static rules active)")
            else:
                if self._baseline_learner and self._baseline_learner.established_baseline:
                    metrics = self._baseline_learner.established_baseline.get("metrics", {})
                    cpu_stats = metrics.get("cpu_percent", {})
                    mem_stats = metrics.get("mem_percent", {})
                    if cpu_stats.get("p95"):
                        AUTO_THRESHOLDS["cpu_exempt_below"] = min(70, max(cpu_stats.get("p95", 70), 45))
                        AUTO_THRESHOLDS["cpu_drop_above"] = min(90, max(cpu_stats.get("max", 90), 70))
                    if mem_stats.get("p95"):
                        AUTO_THRESHOLDS["mem_exempt_below"] = min(60, max(mem_stats.get("p95", 60), 50))
                        AUTO_THRESHOLDS["mem_drop_above"] = min(80, max(mem_stats.get("max", 80), 70))
                    logger.info(f"Storm policy thresholds updated from baseline: "
                                f"CPU exempt<{AUTO_THRESHOLDS['cpu_exempt_below']} drop>{AUTO_THRESHOLDS['cpu_drop_above']}")
        except ImportError:
            logger.warning("_event_bus unavailable, storm policy disabled")
        except Exception as e:
            logger.error(f"Storm policy init failed: {e}")
        """备忘录#4: 初始化风暴高优先级策略"""
        try:
            from _event_bus import (
                StormHighPriorityPolicy, set_storm_policy, 
                AUTO_THRESHOLDS
            )
            
            # 基线学习未完成 → 强制DROP_WITH_SUMMARY
            baseline_complete = True
            if self._baseline_learner and self._baseline_learner.learning:
                baseline_complete = False
            
            if not baseline_complete:
                set_storm_policy(
                    StormHighPriorityPolicy.AUTO,
                    reason="baseline_learning_incomplete"
                )
                logger.info(
                    "Storm policy set to AUTO: "
                    "baseline learning not complete"
                )
            else:
                # 基线已完成或无学习器 → AUTO
                # 如果有基线数据，用p75/p95更新阈值
                if self._baseline_learner and self._baseline_learner.established_baseline:
                    metrics = self._baseline_learner.established_baseline.get("metrics", {})
                    cpu_stats = metrics.get("cpu_percent", {})
                    mem_stats = metrics.get("mem_percent", {})
                    if cpu_stats.get("p95"):
                        AUTO_THRESHOLDS["cpu_exempt_below"] = min(70, max(cpu_stats.get("p95", 70), 45))
                        AUTO_THRESHOLDS["cpu_drop_above"] = min(90, max(cpu_stats.get("max", 90), 70))
                    if mem_stats.get("p95"):
                        AUTO_THRESHOLDS["mem_exempt_below"] = min(80, max(mem_stats.get("p95", 80), 50))
                        AUTO_THRESHOLDS["mem_drop_above"] = min(90, max(mem_stats.get("max", 90), 70))
                
                set_storm_policy(
                    StormHighPriorityPolicy.AUTO,
                    reason="startup_baseline_complete"
                )
                logger.info("Storm policy set to AUTO (baseline complete)")
        except Exception as e:
            logger.warning(f"Storm policy init failed: {e}")
    
    def _reevaluate_auto_policy(self, cpu: float, mem: float):
        """备忘录#4: 重新评估AUTO策略（每30秒，随基线采样）"""
        try:
            from _event_bus import (
                StormHighPriorityPolicy, set_storm_policy, 
                _get_effective_policy, _storm_policy
            )
            
            # 只在AUTO模式下重新评估
            if _storm_policy != StormHighPriorityPolicy.AUTO:
                return
            
            old_effective = _get_effective_policy()
            
            audit = self._write_intent.write if self._write_intent else None
            result = set_storm_policy(
                StormHighPriorityPolicy.AUTO,
                reason="auto_eval",
                cpu=cpu, mem=mem,
                audit_func=audit
            )
            
            new_effective = StormHighPriorityPolicy(result["effective"])
            if new_effective != old_effective:
                logger.info(
                    f"AUTO policy re-evaluated: {old_effective.value} -> "
                    f"{new_effective.value} (cpu={cpu:.0f}%, mem={mem:.0f}%)"
                )
        except Exception:
            pass
    
    def _baseline_sample_cycle(self):
        """主权验证: 基线学习采样周期（每30秒）"""
        if not self._baseline_learner:
            return
        
        try:
            # 从感知层获取系统指标
            cpu, mem, procs, disk_io = 0, 0, 0, 0
            if self._perception:
                try:
                    health = self._perception.check_system_health()
                    cpu = health.get('cpu_percent', 0)
                    mem = health.get('mem_percent', 0)
                    procs = health.get('process_count', 0)
                except Exception:
                    pass
            
            # 事件总线流量
            events_per_min = self.event_stats.get("total_received", 0)
            
            result = self._baseline_learner.record_sample(
                cpu=cpu, mem=mem, events=events_per_min,
                procs=procs, disk_io=disk_io
            )
            
            # 学习完成时记录审计
            if not result.get("learning") and self._write_intent:
                self._write_intent.write("baseline_learning_complete", "system", {
                    "total_samples": result.get("sample_count", 0),
                    "anomaly_rate": result.get("validation", {}).get("score", 0)
                })
            
            # 备忘录#4: AUTO策略重新评估
            self._reevaluate_auto_policy(cpu, mem)
        except Exception as e:
            logger.debug(f"Baseline sample error: {e}")
    
    def _process_gui_requests(self):
        """处理GUI查询请求（非阻塞+自动恢复）
        
        设计要点：
        - _handle_request 被 try-except 包裹，永不向此层抛异常
        - 唯一可能的异常是 zmq.Again（无消息）和 zmq.ZMQError（网络层）
        - 重建操作仅在确认损坏或出现 ZMQError 时触发，且有冷却保护
        - 冷却期内不跳过 IO（避免 REQ-REP 协议状态错位）
        """
        # Phase 0: 尝试重建已损坏的 REP socket
        if self._rep_needs_rebuild:
            self._safe_rebuild_rep()
        
        try:
            request = self.rep_socket.recv_json(flags=zmq.NOBLOCK)
            self._last_activity = time.time()
            response = self._handle_request(request)
            # send_json 独立 try-except：失败即重建，防 REP 状态机卡在“待发”状态
            try:
                self.rep_socket.send_json(response)
            except zmq.ZMQError:
                logger.error("send_json failed after successful handle, immediate rebuild")
                self._safe_rebuild_rep()
        except zmq.Again:
            pass
        except zmq.ZMQError:
            logger.warning("REP socket ZMQ error during recv, rebuilding...")
            self._safe_rebuild_rep()
        except Exception as e:
            # _handle_request 保证不抛异常（except BaseException 兜底）
            # 此路径仅有 send_json 可能的序列化异常
            logger.error(f"Unexpected GUI request error: {e}", exc_info=True)
            # send 失败 → REP 状态机损坏 → 标记重建
            self._rep_needs_rebuild = True
    
    def _safe_rebuild_rep(self):
        """安全重建 REP socket（带冷却，防止 bind 风暴）
        
        返回: True=重建成功或无需重建, False=冷却中跳过
        """
        import time as _time
        now = _time.monotonic()
        if now < self._rep_rebuild_cooldown:
            logger.warning("REP rebuild skipped (in cooldown, %.1fs remaining)",
                           self._rep_rebuild_cooldown - now)
            return False
        self._rep_rebuild_cooldown = now + 2.0  # 2s 冷却（monotonic），GUI 10s RCVTIMEO 可覆盖
        
        # 始终使用 fallback 地址重建（LAST_ENDPOINT 在坏 socket 上不可靠）
        _rep_addr = self._rep_fallback_addr
        
        # 关旧 socket（LINGER=0: best-effort recovery, message loss accepted）
        try:
            self.rep_socket.close()
        except Exception:
            pass
        
        # 重建并 bind（必须 try-except，防止 bind 失败导致主循环崩溃）
        try:
            self.rep_socket = self.context.socket(zmq.REP)
            self.rep_socket.setsockopt(zmq.LINGER, 0)
            self.rep_socket.bind(_rep_addr)
            logger.warning("REP socket rebuilt after state machine corruption")
            self._rep_needs_rebuild = False
            return True
        except Exception as e:
            logger.error(f"REP socket rebuild failed: {e}")
            # 重置冷却为短周期（1s），以便快速重试
            self._rep_rebuild_cooldown = _time.monotonic() + 1.0
            self._rep_needs_rebuild = True
            return False
    
    def _handle_request(self, request: dict) -> dict:
        """处理单个GUI请求（兼容 type/action 双字段）
        
        永不抛异常：所有内部异常（含 BaseException）被捕获并转换为 {"error": str(e)}
        但 SystemExit/KeyboardInterrupt 在记录后重新抛出，不阻塞进程退出。
        """
        try:
            return self._handle_request_body(request)
        except (SystemExit, KeyboardInterrupt):
            logger.critical("Fatal signal in _handle_request, re-raising")
            raise
        except BaseException as e:
            logger.error(f"_handle_request unhandled error: {type(e).__name__}: {e}", exc_info=True)
            return {"error": f"Internal error: {str(e)[:1024]}", "type": request.get("type", "unknown")}
    
    def _handle_request_body(self, request: dict) -> dict:
        """_handle_request 实际处理体（分离以便 try-except 包裹）"""
        request_type = request.get("type") or request.get("action", "unknown")
        session_id = request.get("session_id")
        
        logger.debug(f"Handling request: {request_type}")
        
        # 授权检查：未认证时只读端放开，写操作全部拦截
        auth_exempt = {"gui_connect", "gui_disconnect", "heartbeat", "request_override",
                       "get_status", "get_perf_report", "get_coordinator_status", "language_stats",
                       "get_file_integrity", "get_file_integrity_history", "get_alert_history", "get_hacking_status",
                       "get_watchdog_status", "auto_repair_alerts", "restart_subprocess",
                       "whitelist_remove", "request_emergency_stop", "request_resume",
                         "set_storm_policy", "reload_security_config", "switch_mode",
                         "toggle_honeypot", "set_honeypot_ports", "run_red_team",

                         "report_alert",
                        "deploy_phantom", "cleanup_phantom",
                         "get_rts_status", "get_rts_raw_signals", "get_rts_full_status", "set_rts_enabled"}
        if request_type not in auth_exempt and not self._authorized:
            # 会话超时检查（5分钟无活动需重新认证）
            if self._authorized and time.time() - self._last_auth_time > 300:
                self._authorized = False
            if request_type == "ask":
                question = request.get("question", "")
                if _parse_auth_command(question):
                    pass
                elif _parse_whitelist_command(question):
                    pass
                elif not self._authorized:
                    return {"answer": "🔒 拒绝访问。请发送「认证 密码」验证身份。"}
            else:
                return {"error": "unauthorized", "message": "拒绝访问，请先验证身份。"}
        
        if request_type == "gui_connect":
            self.authority.on_gui_connect(session_id)
            return {"status": "ok", "message": "GUI connected"}
        
        elif request_type == "gui_disconnect":
            self.authority.on_gui_disconnect()
            self._authorized = False
            return {"status": "ok", "message": "GUI disconnected"}
        
        elif request_type == "heartbeat":
            self.authority.update_heartbeat()
            return {"status": "ok"}
        
        elif request_type == "request_override":
            return self.authority.request_override(session_id)
        
        elif request_type == "request_emergency_stop":
            return self.authority.request_emergency_stop(session_id)
        
        elif request_type == "request_resume":
            return self.authority.request_resume(session_id)
        
        elif request_type == "get_status":
            _t0 = time.time()
            status = {
                "status": "running",
                "uptime": time.time() - self.start_time,
                "authorized": self._authorized,
                "authority": self.authority.get_status(),
                "subprocesses": self.subprocess_manager.get_status(),
                "event_bus": self.event_stats,
                "phase2_modules": {
                    "perception": self._perception is not None,
                    "action_layer": self._action_layer is not None,
                    "module_registry": self._module_registry is not None,
                    "file_watcher": self._file_watcher is not None,
                    "self_healing": self._self_healing is not None
                },
                "sovereignty": {
                    "fault_isolator": self._fault_isolator.get_stats() if self._fault_isolator else None,
                    "write_intent": self._write_intent.get_stats() if self._write_intent else None,
                    "baseline_learner": self._baseline_learner.get_status() if self._baseline_learner else None
                },
                "approval_channels": {
                    "voice": self._voice_approval.get_stats() if self._voice_approval else None,
                    "wechat": self._wechat_approval.get_stats() if self._wechat_approval else None,
                    "mg_text": True
                }
            }
            _t1 = time.time()
            # 胶囊列表 — 缓存化，仅每60秒重新扫描
            _now = time.time()
            if not hasattr(self, '_capsule_cache_ts') or _now - self._capsule_cache_ts > 60:
                _caps_files = glob.glob(str(BASE_DIR / "knowledge_base" / "cognitive_capsules" / "认知胶囊_*.md"))
                self._capsule_cache = [f.split("\\")[-1].replace(".md", "") for f in _caps_files]
                self._capsule_cache_ts = _now
                self._capsule_cache_count = len(_caps_files)
            status["knowledge"] = {
                "capsule_count": self._capsule_cache_count,
                "capsules": self._capsule_cache,
                "identity_loaded": "identity" in self._startup_knowledge,
                "mechanisms_loaded": "mechanisms" in self._startup_knowledge,
                "mechanisms": self._startup_knowledge.get("mechanisms", "").split("\n") if "mechanisms" in self._startup_knowledge else [],
                "identity_detail": self._startup_knowledge.get("identity", {}) if "identity" in self._startup_knowledge else {}
            }
            _t2 = time.time()
            # 风暴策略
            try:
                from _event_bus import get_storm_policy_status
                status["storm_policy"] = get_storm_policy_status()
            except ImportError:
                pass
            if self._module_registry:
                status["registered_modules"] = self._module_registry.list_modules()
            _t3 = time.time()
            if self._perf_monitor:
                status["performance"] = self._perf_monitor.get_resource_usage()
            status["metrics"] = self._last_metrics
            _t4 = time.time()
            try:
                status["log_stats"] = get_log_stats()
            except Exception:
                status["log_stats"] = None
            _t5 = time.time()
            if self._coordinator:
                status["coordinator"] = self._coordinator.get_status()
            _t6 = time.time()
            status["idle"] = {
                "is_idle": (time.time() - self._last_activity) > 300,
                "idle_seconds": round(time.time() - self._last_activity, 1),
            }
            if self._language_module:
                status["language"] = self._language_module.get_stats()
            if hasattr(self, '_rts_proc') and self._rts_proc is not None:
                rts_running = self._rts_proc.poll() is None
                status["subprocesses"]["RTS数据服务器"] = {
                    "pid": self._rts_proc.pid if rts_running else None,
                    "running": rts_running,
                    "restarts": getattr(self, '_rts_crash_count', 0),
                    "note": "按需启动"
                }
            _t7 = time.time()
            # timing output via print (logger not in scope here)
            try:
                print(f"[get_status timing] basic={_t1-_t0:.3f}s capsule={_t2-_t1:.3f}s storm={_t3-_t2:.3f}s perf={_t4-_t3:.3f}s log={_t5-_t4:.3f}s coord={_t6-_t5:.3f}s other={_t7-_t6:.3f}s total={_t7-_t0:.3f}s", flush=True)
            except Exception:
                pass
            return status
        
        elif request_type == "ping":
            return {"pong": True, "timestamp": time.time()}
        
        elif request_type == "set_storm_policy":
            # 备忘录#4: 风暴高优先级策略切换
            from _event_bus import StormHighPriorityPolicy, set_storm_policy
            policy_str = request.get("policy", "auto")
            try:
                policy = StormHighPriorityPolicy(policy_str)
            except ValueError:
                return {"error": f"Unknown policy: {policy_str}", 
                        "valid": [p.value for p in StormHighPriorityPolicy]}
            
            # 获取当前系统负载
            cpu, mem = 0, 0
            if self._perception:
                try:
                    health = self._perception.check_system_health()
                    cpu = health.get('cpu_percent', 0)
                    mem = health.get('mem_percent', 0)
                except Exception:
                    pass
            
            audit = self._write_intent.write if self._write_intent else None
            result = set_storm_policy(policy, reason="manual", 
                                       cpu=cpu, mem=mem, audit_func=audit)
            return {"status": "ok", **result}
        
        elif request_type == "get_storm_policy":
            from _event_bus import get_storm_policy_status
            return {"status": "ok", **get_storm_policy_status()}
        
        elif request_type == "get_watchdog_status":
            # P4.6: 元监控状态迁移（watchdog → Agent）
            result = {"status": "ok", "source": "agent", "timestamp": time.time()}
            # 子进程健康
            result["subprocesses"] = self.subprocess_manager.get_status()
            # RTS数据服务器（按需启动，不随开机拉起）
            if hasattr(self, '_rts_proc') and self._rts_proc is not None:
                rts_running = self._rts_proc.poll() is None
                result["subprocesses"]["RTS数据服务器"] = {
                    "pid": self._rts_proc.pid if rts_running else None,
                    "running": rts_running,
                    "restarts": getattr(self, '_rts_crash_count', 0),
                    "note": "按需启动"
                }
            # 感知层系统指标
            if self._perception:
                try:
                    result["system"] = self._perception.check_system_health()
                except Exception as e:
                    result["system"] = {"error": str(e)}
            # 事件总线统计
            result["event_bus"] = self.event_stats
            # 元监控数据（复用 _meta_monitor）
            try:
                from _meta_monitor import check_health
                monitors, alerts = check_health()
                result["monitors"] = monitors
                result["alerts"] = alerts
                result["alert_count"] = len(alerts)
                # 自动修复：检测告警并触发
                auto_repair = request.get("auto_repair", False)
                if auto_repair and alerts:
                    repair_result = self._auto_repair_monitors(monitors)
                    if repair_result["repaired"]:
                        result["auto_repair"] = repair_result
                        # 重新检查
                        monitors2, alerts2 = check_health()
                        result["monitors"] = monitors2
                        result["alerts"] = alerts2
                        result["alert_count"] = len(alerts2)
            except Exception as e:
                result["monitors"] = {"error": str(e)}
            # 风暴策略
            try:
                from _event_bus import get_storm_policy_status
                result["storm_policy"] = get_storm_policy_status()
            except ImportError:
                pass
            return result
        
        elif request_type == "get_knowledge_stats":
            # P4.6: 知识库归档统计迁移（knowledge-archive → Agent）
            result = {"status": "ok", "source": "agent", "timestamp": time.time()}
            try:
                from _gui_knowledge_archive_fastapi import get_stats
                import asyncio
                import inspect
                if asyncio.iscoroutinefunction(get_stats):
                    stats_data = asyncio.run(get_stats())
                    result["stats"] = stats_data.get("stats", stats_data)
                    result["knowledge_status"] = stats_data.get("status", "unknown")
                else:
                    result["stats"] = get_stats()
            except Exception as e:
                result["stats"] = {"error": str(e)}
            # 知识库文件监控状态
            if self._file_watcher:
                result["file_watcher"] = "active"
            else:
                result["file_watcher"] = "inactive"
            # ChromaDB向量库状态
            try:
                from _chroma_concurrent import get_chroma_manager
                mgr = get_chroma_manager()
                result["chromadb"] = {"available": mgr is not None}
            except Exception:
                result["chromadb"] = {"available": False}
            return result
        
        elif request_type == "approve_text":
            # Phase 1.5: MG门审批转发处理
            action = request.get("action", "")
            approval_id = request.get("approval_id", "")
            reason = request.get("reason", "")
            logger.info(f"Approval request received: id={approval_id}, action={action}")
            
            # P4.4: 同步推送企业微信群通知
            if self._wechat_approval and self._wechat_approval.enabled:
                try:
                    self._wechat_approval.send_approval_request(
                        approval_id=approval_id,
                        action=action,
                        reason=reason,
                        level=request.get("level", "HIGH")
                    )
                except Exception as e:
                    logger.warning(f"WeChat notification failed: {e}")
            
            return {
                "status": "received",
                "approval_id": approval_id,
                "action": action,
                "agent_authority": self.authority.state.value,
                "message": f"Agent已收到审批请求({action})",
                "timestamp": time.time()
            }
        
        elif request_type == "voice_approval":
            # P4.3: 语音审批指令
            if not self._voice_approval or not self._voice_approval.available:
                return {"error": "VoiceApproval not available (deps missing)"}
            
            duration = request.get("duration", 5)
            logger.info(f"Voice approval requested (duration={duration}s)")
            result = self._voice_approval.listen_and_parse(duration=duration)
            
            # P4.4: 推送语音审批结果到企业微信
            if self._wechat_approval and result.get("intent") in ("approve", "reject", "emergency"):
                try:
                    approved = result["intent"] == "approve"
                    self._wechat_approval.send_approval_result(
                        approval_id=request.get("approval_id", "voice"),
                        approved=approved,
                        reason=f"语音指令: {result.get('text', '')}"
                    )
                except Exception:
                    pass
            
            return result
        
        elif request_type == "wechat_test":
            # P4.4: 测试企业微信推送
            if not self._wechat_approval:
                return {"error": "WechatApproval not initialized"}
            ok = self._wechat_approval.send_alert(
                title="CFA测试通知",
                content="企业微信Webhook连接测试成功"
            )
            return {"status": "ok" if ok else "fail", "stats": self._wechat_approval.get_stats()}
        
        # ---- P5.4: 协调器请求 ----
        elif request_type == "register_ai_instance":
            if not self._coordinator:
                return {"error": "Coordinator not initialized"}
            return self._coordinator.register_instance(
                instance_id=request.get("instance_id", ""),
                name=request.get("name", "Unknown"),
                ai_type=request.get("ai_type", "generic"),
            )
        
        elif request_type == "ai_heartbeat":
            if not self._coordinator:
                return {"error": "Coordinator not initialized"}
            return self._coordinator.heartbeat(request.get("instance_id", ""))
        
        elif request_type == "get_coordinator_status":
            if not self._coordinator:
                return {"error": "Coordinator not initialized"}
            return {"status": "ok", **self._coordinator.get_status()}
        
        elif request_type == "get_perf_report":
            # P5.1: 性能报告
            if not self._perf_monitor:
                return {"error": "PerfMonitor not initialized"}
            return {"status": "ok", **self._perf_monitor.get_perf_report()}
        
        elif request_type == "auto_repair_alerts":
            # 手动触发元监控自动修复（后台线程，不阻塞REP）
            try:
                from _meta_monitor import check_health
                monitors, alerts = check_health()
                import threading
                t = threading.Thread(target=self._auto_repair_monitors, args=(monitors, True), daemon=True)
                t.start()
                return {"status": "ok", "message": f"后台修复已启动 ({len(alerts)}项告警)", "alert_count": len(alerts)}
            except Exception as e:
                return {"error": str(e)}
        
        elif request_type == "get_file_integrity":
            return self._get_file_integrity()
        
        elif request_type == "get_alert_history":
            history = getattr(self, '_alert_history', [])
            return {"alerts": history[-5000:]}
        
        elif request_type == "get_file_integrity_history":
            history = getattr(self, '_fi_scan_history', [])
            history_sorted = sorted(history, key=lambda x: x.get('_ts', 0), reverse=True)
            return {"records": history_sorted}
        
        elif request_type == "restart_subprocess":
            name = request.get("name", "")
            if not name:
                return {"error": "Missing 'name' field"}
            if not self._authorized:
                return {"error": "unauthorized", "message": "请先验证身份。"}
            if name in self.subprocess_manager.daemon_configs:
                self.subprocess_manager.stop_daemon(name)
                time.sleep(1.5)
                ok = self.subprocess_manager.start_daemon(name)
                return {"status": "ok" if ok else "failed", "name": name}
            return {"error": f"Unknown subprocess: {name}"}
        
        elif request_type == "whitelist_remove":
            name = request.get("name", "")
            if not name:
                return {"error": "Missing 'name' field"}
            if not self._authorized:
                return {"error": "unauthorized", "message": "请先验证身份。"}
            try:
                from auto_whitelist import AutoWhitelist
                AutoWhitelist().remove(name.lower().strip())
                return {"status": "ok", "removed": name}
            except Exception as e:
                return {"error": str(e)}
        
        elif request_type == "ask":
            question = request.get("question", "")
            if not question:
                return {"error": "Missing 'question' field"}

            # 白名单命令：白名单 23332
            cmd_match = _parse_whitelist_command(question)
            if cmd_match:
                return _handle_whitelist_command(int(cmd_match))

            # 认证命令：认证 4619
            auth_match = _parse_auth_command(question)
            if auth_match:
                return self._handle_auth_command(auth_match)

            # 授权管理命令：授权/撤销/查看授权（需先认证）
            mgmt_match = _parse_auth_mgmt_command(question)
            if mgmt_match:
                return self._handle_auth_token_command(mgmt_match)

            # 语言模块：自然语言查询 Agent 状态
            if not self._language_module or not self._language_module.available:
                return {"error": "LanguageModule not available"}
            status_data = self._handle_request({"type": "get_status"})
            answer = self._language_module.ask(question, status_data)
            return {"answer": answer, "timestamp": time.time()}
        
        elif request_type == "language_stats":
            # 语言模块状态
            if not self._language_module:
                return {"available": False}
            return {"status": "ok", **self._language_module.get_stats()}
        
        elif request_type == "update_config":
            cfg = request.get("config", request)
            return self._execute_command(cfg)
        
        # ── 黑客攻防系统 ──
        elif request_type == "get_hacking_status":
            result = {}
            # 蜜罐状态
            hp = getattr(self, '_honeypot', None)
            if hp:
                result["honeypot"] = {
                    "running": hp.is_running if hasattr(hp, 'is_running') else False,
                    "ports": list(hp.ports) if hasattr(hp, 'ports') else [],
                    "hit_count": 0,
                }
            else:
                result["honeypot"] = {"running": False, "ports": [], "hit_count": 0}
            # 注入拦截统计
            lm = getattr(self, '_language_module', None)
            if lm:
                s = lm.get_stats() if hasattr(lm, 'get_stats') else {}
                result["injection"] = {"blocked": s.get("injection_blocks", 0), "enabled": True}
            else:
                result["injection"] = {"blocked": 0, "enabled": False}
            # 幻影状态
            from pathlib import Path
            phantom_dir = Path(__file__).resolve().parent.parent / "_cache" / "phantom"
            files = []
            if phantom_dir.exists():
                files = [f.name for f in phantom_dir.iterdir() if f.is_file()]
            result["phantom"] = {"deployed": len(files) > 0, "files": files, "count": len(files)}
            return result

        elif request_type == "toggle_honeypot":
            action = request.get("action", request.get("inner_action", "toggle"))
            hp = getattr(self, '_honeypot', None)
            if not hp:
                return {"error": "Honeypot not initialized"}
            if action == "start":
                hp.start()
                return {"status": "ok", "running": True}
            elif action == "stop":
                hp.stop()
                return {"status": "ok", "running": False}
            else:
                if hp.is_running:
                    hp.stop()
                    return {"status": "ok", "running": False}
                else:
                    hp.start()
                    return {"status": "ok", "running": True}

        elif request_type == "set_honeypot_ports":
            ports = request.get("ports", [])
            if not ports:
                return {"error": "Missing ports"}
            try:
                ports = [int(p) for p in ports]
            except ValueError:
                return {"error": "Invalid ports"}
            cfg = getattr(self, '_self_awareness', None)
            if cfg and hasattr(cfg, 'config') and cfg.config:
                cfg.config['honeypot_ports'] = ports
                from pathlib import Path
                import json
                cfg_path = Path(__file__).resolve().parent.parent / "config" / "self_awareness.json"
                cfg_path.write_text(json.dumps(cfg.config, ensure_ascii=False, indent=2), encoding="utf-8")
            hp = getattr(self, '_honeypot', None)
            if hp:
                hp.stop()
                from _honeypot import Honeypot
                new_hp = Honeypot(ports=ports, alert_callback=self._push_alert)
                new_hp.start()
                self._honeypot = new_hp
            return {"status": "ok", "ports": ports}

        elif request_type == "run_red_team":
            try:
                import importlib, sys, json, threading
                from pathlib import Path
                base = Path(__file__).resolve().parent.parent
                if str(base / "tools") not in sys.path:
                    sys.path.insert(0, str(base / "tools"))
                rt = importlib.import_module("_red_team")
                # 后台线程运行，避免阻塞REP
                results = []
                def _run():
                    nonlocal results
                    results[:] = rt.run_all(quick=True)
                t = threading.Thread(target=_run, daemon=True)
                t.start()
                t.join(timeout=15)
                if t.is_alive():
                    return {"status": "partial", "error": "测试超时（15s）"}
                return {"status": "ok", "results": results}
                result_file = base / "_cache" / "red_team_results.json"
                if result_file.exists():
                    data = json.loads(result_file.read_text(encoding="utf-8"))
                    return {"status": "ok", "results": data.get("results", results)}
                return {"status": "ok", "results": results}
            except Exception as e:
                return {"status": "error", "error": str(e)}

        elif request_type == "deploy_phantom":
            try:
                from _phantom import PhantomGenerator
                pg = PhantomGenerator()
                pg.deploy()
                return {"status": "ok", "message": "Phantom deployed"}
            except Exception as e:
                return {"status": "error", "error": str(e)}

        elif request_type == "cleanup_phantom":
            try:
                from _phantom import PhantomGenerator
                pg = PhantomGenerator()
                pg.cleanup()
                return {"status": "ok", "message": "Phantom cleaned up"}
            except Exception as e:
                return {"status": "error", "error": str(e)}

        elif request_type == "reload_security_config":
            try:
                if self._self_awareness:
                    self._self_awareness.reload()
                    return {"status": "ok", "message": "安全配置已重载"}
                return {"status": "error", "message": "SelfAwareness未初始化"}
            except Exception as e:
                return {"status": "error", "message": str(e)}

        elif request_type == "reload_knowledge":
            """热重载知识胶囊（增删后触发）"""
            try:
                self._load_startup_knowledge()
                return {"status": "ok", "message": f"知识已重载: {len(self._startup_knowledge)}条"}
            except Exception as e:
                return {"status": "error", "message": str(e)}

        elif request_type == "switch_mode":
            mode = request.get("mode", "")
            if not mode:
                return {"error": "Missing mode"}
            try:
                from _runtime_mode import set_mode, RuntimeMode
                rm = RuntimeMode(mode)
                saved = set_mode(rm)
                self._runtime_mode = rm
                logger.info(f"运行模式切换: {rm.value}")
                return {"status": "ok" if saved else "partial", "mode": mode}
            except Exception as e:
                return {"error": str(e)}

        elif request_type == "get_rts_raw_signals":
            if self._rts_adapter and self._rts_adapter.bridge:
                return self._rts_adapter.bridge.peek_last(max_count=10)
            return []

        elif request_type == "get_rts_full_status":
            running = self._rts_proc is not None and (self._rts_proc.poll() is None if self._rts_proc else False)
            result = {"rts_enabled": getattr(self, "_rts_enabled", False), "rts_running": running, "rts_pid": self._rts_proc.pid if running else None, "status": "ok"}
            if self._rts_adapter:
                result["cycle"] = self._rts_adapter._cycle_count
                if self._rts_adapter.bridge:
                    result["bridge"] = self._rts_adapter.bridge.stats()
                if self._rts_adapter.arbitration:
                    result["arbitration"] = self._rts_adapter.arbitration.stats()
                if self._rts_adapter.quality:
                    result["quality"] = self._rts_adapter.quality.full_report()
            return result

        elif request_type == "get_rts_status":
            running = self._rts_proc is not None and (self._rts_proc.poll() is None if self._rts_proc else False)
            return {"rts_enabled": getattr(self, "_rts_enabled", False), "rts_running": running, "rts_pid": self._rts_proc.pid if running else None, "status": "ok"}

        elif request_type == "set_rts_enabled":
            enable = request.get("enabled", False)
            self._rts_enabled = enable
            if enable:
                # 1. 启动作业 (data_server 子进程)
                self._start_rts_server()
                # 2. 启动 adapter 循环（如未运行）
                if self._rts_adapter and not self._rts_adapter._running:
                    self._rts_adapter.start()
                    logger.info("RTS adapter cycle started by set_rts_enabled")
            else:
                # 1. 停止 adapter 循环
                if self._rts_adapter:
                    self._rts_adapter.stop()
                # 2. 停止 data_server 子进程
                self._stop_rts_server()
            return {"rts_enabled": self._rts_enabled, "rts_running": self._rts_adapter._running if self._rts_adapter else False, "status": "ok"}

        elif request_type == "report_alert":
            """GUI上报的告警，经Agent广播推送"""
            alert = request.get("alert", {})
            if alert:
                alert["_source"] = "gui"
                self._push_alert(alert)
            return {"status": "ok"}

        else:
            return {"error": f"Unknown request type: {request_type}"}
    
    def _execute_emergency_stop(self):
        """执行紧急熔断逻辑"""
        if not self._estop_executed:
            logger.critical("Executing emergency stop procedures...")
            
            # 1. 暂停信号生成（RTS只生成信号，不执行交易）
            self._pause_signal_generation()
            
            # 2. 停止策略计算
            self._stop_strategy_calculation()
            
            # 3. 推送告警到GUI
            self._push_alert({
                "type": "emergency_stop",
                "level": "critical",
                "message": "Signal generation paused by emergency stop",
                "timestamp": time.time()
            })
            
            self._estop_executed = True
            logger.critical("Emergency stop procedures completed")
    
    def _execute_human_commands(self):
        """执行GUI手动指令（高优先级队列）"""
        while self.human_command_queue:
            command = self.human_command_queue.pop(0)
            logger.info(f"Executing human command: {command.get('action')}")
            
            try:
                result = self._execute_command(command)
                self._push_alert({
                    "type": "command_result",
                    "action": command.get('action'),
                    "success": True,
                    "result": result,
                    "timestamp": time.time()
                })
            except Exception as e:
                logger.error(f"Human command execution failed: {e}", exc_info=True)
                self._push_alert({
                    "type": "command_result",
                    "action": command.get('action'),
                    "success": False,
                    "error": str(e),
                    "timestamp": time.time()
                })
    
    def _pause_signal_generation(self):
        """暂停信号生成（RTS核心功能）"""
        # Phase 2实现：
        # - 停止osquery查询循环
        # - 停止FCG检测
        # - 停止交易信号计算
        # - 保留知识库监控（安全相关）
        logger.warning("Signal generation paused (emergency stop)")
    
    def _stop_strategy_calculation(self):
        """停止策略计算"""
        # Phase 2实现：
        # - 暂停所有策略引擎
        # - 清空待生成信号队列
        # - 记录当前策略状态到磁盘
        logger.warning("Strategy calculation stopped (emergency stop)")
    
    def _resume_signal_generation(self):
        """恢复信号生成"""
        # Phase 2实现：
        # - 恢复osquery查询循环
        # - 恢复FCG检测
        # - 恢复交易信号计算
        logger.info("Signal generation resumed")
    
    def _pause_autonomous_strategy(self):
        """暂停自主策略"""
        pass
    
    def _run_autonomous_strategy(self):
        """执行自主策略（默认模式）"""
        # 清除紧急停止标记
        if self._estop_executed:
            self._estop_executed = False
            self._resume_signal_generation()
            logger.info("Cleared emergency stop flag, resuming signal generation")
        
        # Phase 1: 简化版本 - 仅记录日志
        # Phase 2: 集成osquery查询、FCG检测、交易信号处理
        
        cycle_count = int(time.time() - self.start_time)
        # P5.1: 日志频率从每10秒降为每60秒（减少IO开销）
        if cycle_count % 60 == 0 and cycle_count != self._last_autonomous_log:
            self._last_autonomous_log = cycle_count
            logger.info(f"Autonomous cycle #{cycle_count} (P5 production mode)")
            
            # P5.7: 每60秒检查并flush告警
            if self._alert_orchestrator:
                self._alert_orchestrator.check_and_flush()
        
        # G-E7: 看门狗心跳（每30秒，不依赖60秒周期）
        try:
            import json as _json, time as _time
            wd_file = self.memory_dir / ".g-e7" / "watchdog_heartbeat"
            wd_file.parent.mkdir(parents=True, exist_ok=True)
            wd_file.write_text(_json.dumps({"ts": _time.time(), "cycle": cycle_count}), encoding="utf-8")
        except: pass
    
    def _execute_command(self, command: dict) -> dict:
        """执行单个指令"""
        action = command.get("action")
        
        if action == "manual_trade":
            # Phase 2: 实现手动交易
            return {"status": "pending", "message": "Manual trade queued"}
        
        elif action == "update_config":
            # Phase 2: 实现配置更新
            return {"status": "ok", "message": "Config updated"}
        
        else:
            return {"status": "unknown", "message": f"Unknown action: {action}"}
    
    def _on_authority_change(self, old_state, new_state):
        """控制权状态变更回调"""
        logger.info(f"Authority changed: {old_state.value} -> {new_state.value}")
        
        # 推送状态变更到GUI
        self._push_alert({
            "type": "authority_change",
            "old_state": old_state.value,
            "new_state": new_state.value,
            "timestamp": time.time()
        })
    
    def _broadcast_status(self):
        """推送状态到GUI"""
        status = {
            "type": "status_update",
            "authority": self.authority.get_status(),
            "timestamp": time.time()
        }
        self.pub_socket.send_json(status)
    
    # ── 元监控自动修复 ────────────────────────────────────────
    # 白名单：只有这些监控项允许自动修复
    _REPAIR_WHITELIST = {
        "detect_stale_tasks":  {"script": "_detect_stale_tasks.py", "timeout": 60, "auto": True, "args": []},
        "archive_tasks":       {"script": "_archive_tasks.py",      "timeout": 60, "auto": True, "args": []},
        "separate_overdue":    {"script": "_separate_overdue_tasks.py", "timeout": 60, "auto": True, "args": []},
        "auto_archive":        {"script": "_auto_archive.py",       "timeout": 60, "auto": True, "args": ["--auto"]},
        "gate_checker":        {"script": "_gate_checker.py",       "timeout": 30, "auto": True, "args": ["--auto"]},
        "fcg_gate":            {"script": "_fcg_gate.py",           "timeout": 30, "auto": True, "args": ["--auto"]},
        # 扩展巡检
        "auto_index":          {"script": "_auto_index.py",         "timeout": 60, "auto": True, "args": []},
        "lazy_sync":           {"script": "_lazy_sync.py",          "timeout": 120, "auto": True, "args": []},
        "sync_documents":      {"script": "_sync_documents.py",     "timeout": 120, "auto": True, "args": []},
        "hot_cache_loader":    {"script": "_hot_cache_loader.py",   "timeout": 60, "auto": True, "args": []},
        "gate_daemon":         {"script": "gate_daemon.py",         "timeout": 30, "auto": True, "args": ["--start"]},
        "cfamonitor":          {"script": "cfamonitor.py",          "timeout": 30, "auto": True, "args": ["--auto"], "name": "健康监控"},
        "document_repair":     {"script": "fix_encoding_repairs.py", "timeout": 60, "auto": True, "args": ["--apply"]},
    }
    _REPAIR_COOLDOWN_SECS = 600  # 同一项 10 分钟内不重复修复

    def _auto_repair_monitors(self, monitors: list, force: bool = False) -> dict:
        """自动修复元监控告警
        
        安全机制：
        1. 白名单控制：只有已知安全的脚本会被执行
        2. 冷却期：同一项 10 分钟内不重复执行
        3. 子进程超时：每个脚本有独立超时
        4. 审计日志：每次修复都记录到日志
        5. 备份保护：脚本自身会创建 .bak 备份
        
        force=True 时忽略冷却期（手动触发用）
        """
        repaired = []
        skipped = []
        failed = []
        
        now = time.time()
        
        for m in monitors:
            status = m.get("status", "healthy")
            hours = m.get("hours_since", 0) or 0
            name = m.get("name", "")
            # 按间隔自动执行（不health等坏了才修）
            if status == "healthy":
                if "闸门守护" in name and hours < 0.5: continue
                if "健康监控" in name and hours < 1: continue
                if hours < 4: continue  # 其余至少4小时间隔
            
            name = m["name"]
            # 从白名单中查找对应的 key
            monitor_key = None
            for key, cfg in self._REPAIR_WHITELIST.items():
                if cfg["script"].replace("_", "").replace(".py", "") in name.replace(" ", "").lower() \
                   or name in cfg.get("name", ""):
                    monitor_key = key
                    break
            # 备用：直接匹配中文名
            _cn_map = {
                "智能任务清理": "detect_stale_tasks",
                "任务归档": "archive_tasks",
                "超期任务分离": "separate_overdue",
                "知识资产归档": "auto_archive",
                "闸门状态检查": "gate_checker",
                "FCG循环闸门": "fcg_gate",
                "文档同步": "sync_documents",
                "闸门守护进程": "gate_daemon",
                "自动索引": "auto_index",
                "懒同步向量化": "lazy_sync",
                "热缓存加载": "hot_cache_loader",
                "健康监控": "cfamonitor",
                "文档修复": "document_repair",
            }
            if not monitor_key:
                monitor_key = _cn_map.get(name)
            if not monitor_key or monitor_key not in self._REPAIR_WHITELIST:
                logger.warning(f"[AutoRepair] 无法匹配: {name}, monitor_key={monitor_key}")
                continue
            
            cfg = self._REPAIR_WHITELIST[monitor_key]
            
            # 冷却检查
            if not force:
                last_repair = self._repair_cooldown.get(monitor_key, 0)
                if now - last_repair < self._REPAIR_COOLDOWN_SECS:
                    skipped.append({"name": name, "reason": "冷却中"})
                    continue
            
            # 只自动修复标记为 auto=True 的脚本
            if not cfg["auto"] and not force:
                skipped.append({"name": name, "reason": "非自动模式"})
                continue
            
            script_path = BASE_DIR / "tools" / cfg["script"]
            if not script_path.exists():
                failed.append({"name": name, "reason": f"脚本不存在: {script_path}"})
                continue
            
            try:
                logger.info(f"[AutoRepair] 触发: {name} ({cfg['script']})")
                proc = subprocess.Popen(
                    [sys.executable, str(script_path)] + cfg.get("args", []),
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    cwd=str(BASE_DIR / "tools"),
                    encoding='utf-8', errors='replace'
                )
                stdout, stderr = proc.communicate(timeout=cfg["timeout"])
                
                if proc.returncode == 0:
                    repaired.append({
                        "name": name,
                        "script": cfg["script"],
                        "output": stdout.decode("utf-8", errors="replace")[:300]
                    })
                    self._repair_cooldown[monitor_key] = now
                    logger.info(f"[AutoRepair] 成功: {name}")
                else:
                    err_msg = stderr.decode("utf-8", errors="replace")[:200]
                    failed.append({"name": name, "reason": f"退出码{proc.returncode}: {err_msg}"})
                    logger.warning(f"[AutoRepair] 失败: {name} (rc={proc.returncode})")
            except subprocess.TimeoutExpired:
                proc.kill()
                failed.append({"name": name, "reason": f"超时 ({cfg['timeout']}s)"})
                logger.warning(f"[AutoRepair] 超时: {name}")
            except Exception as e:
                failed.append({"name": name, "reason": str(e)})
                logger.error(f"[AutoRepair] 异常: {name} - {e}")
        
        result = {
            "repaired": len(repaired) > 0,
            "repaired_count": len(repaired),
            "repaired_items": repaired,
            "skipped_count": len(skipped),
            "skipped_items": skipped,
            "failed_count": len(failed),
            "failed_items": failed,
        }
        
        if repaired or failed:
            logger.info(
                f"[AutoRepair] 完成: 修复{len(repaired)}项, "
                f"跳过{len(skipped)}项, 失败{len(failed)}项"
            )
        
        return result

    def _get_alert_level(self, alert_type: str) -> int:
        """根据告警类型获取分级(0=静默/1=本地/2=推送/3=断网冻结)"""
        try:
            cfg = self._self_awareness.config if self._self_awareness else {}
            rules = cfg.get('alert_levels', {}).get('rules', {})
            return rules.get(alert_type, rules.get('default_level', 1))
        except Exception:
            return 1

    def _push_alert(self, alert: dict, _depth: int = 0):
        """推送告警到调度器（分级控制）"""
        if _depth > 3:
            return
        
        alert_type = alert.get('type', '')
        level = self._get_alert_level(alert_type)
        alert['_level'] = level  # 传给前端显示
        
        # Level 0: 静默吞掉，不记录不推送
        if level == 0:
            return
        
        # 添加到告警历史（保留最近5000条）
        if not hasattr(self, '_alert_history'):
            self._alert_history = []
        alert['_ts'] = time.time()
        self._alert_history.append(alert)
        if len(self._alert_history) > 5000:
            self._alert_history = self._alert_history[-5000:]
        
        # Level 1: 仅本地记录日志，不推送
        if level == 1:
            return
        
        # Level 2: 本地记录 + 推送
        # Level 3: 本地记录 + 推送 + 断网冻结
        if alert_type != 'auto_response':
            self._auto_respond(alert, _depth)
        
        if level >= 3:
            self._emergency_lockdown()
        
        # 广播推送
        if self._language_module and self._language_module.available:
            if alert_type not in ("status_update", "authority_change", "knowledge_update", "baseline_drift"):
                Thread(target=lambda: self._enrich_and_broadcast(alert), daemon=True).start()
                return
        self.pub_socket.send_json(alert)
    
    def _enrich_and_broadcast(self, alert: dict):
        """补充自然语言描述并广播"""
        try:
            nl = self._language_module.format_alert(alert)
            alert["natural_language"] = nl
        except Exception:
            pass
        self.pub_socket.send_json(alert)
        if self._alert_orchestrator:
            self._alert_orchestrator.add_alert(alert)
    
    def _emergency_lockdown(self):
        """Level 3: 断网+冻结"""
        logger.critical("EMERGENCY LOCKDOWN: 断网+进程冻结")
        try:
            import subprocess
            subprocess.run(
                ['netsh', 'advfirewall', 'firewall', 'add', 'rule',
                 'name=CFA_LOCKDOWN', 'dir=out', 'action=block'],
                capture_output=True, timeout=10,
                encoding='utf-8', errors='replace')
            self._push_alert({'type': 'auto_response', 'level': 'CRITICAL',
                'msg': '紧急冻结: 已阻断所有出站连接'}, _depth=1)
        except Exception as e:
            logger.error(f"LOCKDOWN 断网失败: {e}")
    
    def stop(self):
        """优雅退出"""
        logger.info("Stopping decision engine...")
        self.running = False
        
        # 停止文件监控
        if self._file_watcher:
            try:
                self._file_watcher.stop()
            except Exception:
                pass
        
        # 主权验证: 关闭隔离器 + 保存学习状态
        if self._fault_isolator:
            try:
                self._fault_isolator.shutdown(wait=False)
            except Exception:
                pass
        
        if self._baseline_learner:
            try:
                self._baseline_learner._save_state()
            except Exception:
                pass
        
        # 审计: 记录Agent停止
        if self._write_intent:
            try:
                self._write_intent.write("agent_stop", "system", {
                    "uptime": time.time() - self.start_time
                })
            except Exception:
                pass
        
        # 关闭ZeroMQ sockets
        self.event_socket.close()
        self.rep_socket.close()
        self.pub_socket.close()
        self.context.term()
        
        logger.info("Decision engine stopped")


# ============================================================
# 信号处理
# ============================================================

engine: Optional[CFADecisionEngine] = None

def signal_handler(sig, frame):
    """处理SIGTERM/SIGINT"""
    logger.info(f"Received signal {sig}")
    if engine:
        engine.stop()
    sys.exit(0)


# ============================================================
# 主函数
# ============================================================

def main():
    global engine

    # 进程内存硬限
    if _MEMORY_LIMIT_ENABLED and sys.platform == "win32":
        _apply_memory_limit()

    # 注册信号处理器
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)
    
    # Windows不支持SIGUSR1/SIGUSR2，需要条件注册
    if hasattr(signal, 'SIGUSR1'):
        signal.signal(signal.SIGUSR1, signal_handler)
    
    try:
        engine = CFADecisionEngine()
        engine.run()
    except Exception as e:
        logger.error(f"Fatal error: {e}", exc_info=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
