#!/usr/bin/env python3
# encoding: utf-8
"""
cfa_dashboard.py — CFA 统一后台控制台
=====================================
把 Agent/GUI/闸门 三个窗口的实时日志合并到一个终端显示。
子进程静默启动（不弹窗），日志通过管道捕获后统一输出。

用法:
  python cfa_dashboard.py              # 启动全部
  python cfa_dashboard.py --no-gui     # 不启动GUI
"""
import os, sys, time, threading, subprocess, queue
from pathlib import Path
from datetime import datetime

BASE = Path(__file__).resolve().parent.parent
PYTHON = BASE / "deps_tools" / "python" / "python.exe"
PYTHONW = BASE / "deps_tools" / "python" / "pythonw.exe"
TOOLS = BASE / "tools"
NO_WINDOW = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP | 0x08000000

SERVICES = {
    "agent": {"script": TOOLS / "cfa_agent.py",    "exe": PYTHON,  "port": 5555, "color": "92", "label": "盘古 Agent"},
    "gui":   {"script": TOOLS / "start_gui.py",    "exe": PYTHONW, "port": 8899, "color": "94", "label": "CFA GUI"},
    "gate":  {"script": TOOLS / "gate_daemon.py",  "exe": PYTHON,  "port": None, "color": "93", "label": "闸门守护"},
}

procs = {}
status = {}
log_queue = queue.Queue(maxsize=2000)
_running = True

def c(s, code):
    return f"\033[{code}m{s}\033[0m"

def emit(name, text, color="90"):
    ts = datetime.now().strftime("%H:%M:%S")
    try:
        log_queue.put_nowait((ts, name, text, color))
    except queue.Full:
        log_queue.get()
        log_queue.put_nowait((ts, name, text, color))

def _reader_thread(name, stream, color):
    """从子进程管道读取行，放入日志队列"""
    import io
    try:
        rdr = io.TextIOWrapper(stream, encoding="utf-8", errors="replace")
        for line in rdr:
            text = line.rstrip()
            if text:
                emit(name, text, color)
    except:
        pass

def start_service(name):
    svc = SERVICES[name]
    try:
        proc = subprocess.Popen(
            [str(svc["exe"]), "-X", "utf8", str(svc["script"])],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            creationflags=NO_WINDOW,
            encoding='utf-8', errors='replace',
        )
        procs[name] = proc
        status[name] = {"pid": proc.pid, "running": True, "started": time.time()}
        t = threading.Thread(target=_reader_thread, args=(name, proc.stdout, svc["color"]), daemon=True)
        t.start()
        emit(name, f"✅ 已启动 (PID={proc.pid})", svc["color"])
        return True
    except Exception as e:
        emit(name, f"❌ 启动失败: {e}", "91")
        status[name] = {"pid": None, "running": False}
        return False

def stop_service(name):
    proc = procs.pop(name, None)
    if proc and proc.poll() is None:
        try:
            proc.terminate(); proc.wait(timeout=5)
        except:
            try: proc.kill()
            except: pass
    status[name]["running"] = False
    status[name]["pid"] = None
    emit(name, "⏹ 已停止", SERVICES[name]["color"])

def check_port(port):
    import socket
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(1)
    try:
        s.connect(("127.0.0.1", port)); s.close(); return True
    except:
        return False

LOG_BUF = []
_stop_event = threading.Event()

def _stop_all():
    for name in list(SERVICES.keys()):
        stop_service(name)  # 环形缓冲区，最多保留1000条

def render():
    os.system("cls" if os.name == "nt" else "clear")
    # 标题
    print(c(" ╔══════════════════════════════════════════════════════╗", 96))
    print(c(" ║     CFA 统一后台控制台 v1.0  (3合1实时日志)         ║", 96))
    print(c(" ╚══════════════════════════════════════════════════════╝", 96))
    print()
    # 状态栏
    for name, svc in SERVICES.items():
        st = status.get(name, {})
        pid = st.get("pid", "-")
        running = st.get("running", False)
        uptime = time.time() - st.get("started", time.time()) if running else 0
        if uptime > 3600:
            uptime_str = f"{int(uptime//3600)}h{int((uptime%3600)//60)}m"
        elif uptime > 60:
            uptime_str = f"{int(uptime//60)}m{int(uptime%60)}s"
        else:
            uptime_str = f"{int(uptime)}s"
        status_icon = c("●", 92) if running else c("●", 91)
        port_check = c("●", 92) if svc["port"] and check_port(svc["port"]) else c("○", 90)
        port_text = f" {port_check}:{svc['port']}" if svc["port"] else ""
        print(f"  {c(svc['label'],svc['color'])} {status_icon} PID={pid}{port_text}  {uptime_str}")
    print()
    print(c(" ── 实时日志 ─────────────────────────────────────────", 90))
    # 从队列中取出最新日志
    while not log_queue.empty():
        ts, name, text, color = log_queue.get_nowait()
        LOG_BUF.append((ts, name, text, color))
    if len(LOG_BUF) > 1000:
        LOG_BUF[:] = LOG_BUF[-1000:]
    # 显示最近50条
    start = max(0, len(LOG_BUF) - 50)
    for i in range(start, len(LOG_BUF)):
        ts, name, text, color = LOG_BUF[i]
        label = name.ljust(5)
        print(f"  {c(ts,'90')} {c(label,color)} {text}")
    print(c(" ───────────────────────────────────────────────────", 90))
    print(f"  {c('[R]',93)}重启全部  {c('[A]',93)}重启Agent  {c('[G]',93)}重启GUI  {c('[D]',93)}重启闸门  {c('[Q]',91)}退出  |  {c(datetime.now().strftime('%H:%M:%S'),90)}  日志: {len(LOG_BUF)}条")
    print()

def monitor_loop():
    while _running:
        for name in list(SERVICES.keys()):
            proc = procs.get(name)
            if proc and proc.poll() is not None:
                emit(name, f"⚠ 进程退出 (code={proc.returncode}), 3秒后重启...", "93")
                status[name]["running"] = False
                time.sleep(3)
                start_service(name)
        time.sleep(2)

def keyboard_loop():
    """后台读取按键，不阻塞主渲染"""
    global _running
    try:
        import msvcrt
        while _running:
            if msvcrt.kbhit():
                key = msvcrt.getch().decode("ascii", errors="ignore").lower()
                if key == "q":
                    _running = False
                    break
                elif key == "r":
                    for n in list(SERVICES.keys()):
                        stop_service(n); time.sleep(1); start_service(n)
                elif key == "a":
                    stop_service("agent"); time.sleep(1); start_service("agent")
                elif key == "g":
                    stop_service("gui"); time.sleep(1); start_service("gui")
                elif key == "d":
                    stop_service("gate"); time.sleep(1); start_service("gate")
            time.sleep(0.2)
    except ImportError:
        pass

def main():
    if "--stop" in sys.argv:
        for name in list(SERVICES.keys()):
            stop_service(name)
        print("All services stopped.")
        return
    if "--restart" in sys.argv:
        _stop_all()
        print("Restarting...")
    no_gui = "--no-gui" in sys.argv
    start_service("agent")
    time.sleep(2)
    start_service("gate")
    time.sleep(2)
    if not no_gui:
        start_service("gui")
    else:
        emit("gui", "跳过 (--no-gui)", "90")
    threading.Thread(target=monitor_loop, daemon=True).start()
    threading.Thread(target=keyboard_loop, daemon=True).start()
    try:
        while _running:
            render()
            time.sleep(1.5)
    except KeyboardInterrupt:
        pass
    finally:
        _stop_all()

if __name__ == "__main__":
    main()
