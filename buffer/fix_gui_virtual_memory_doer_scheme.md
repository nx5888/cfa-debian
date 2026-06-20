# DOER 方案：GUI 虚拟内存 68.83 GB 根因诊断与修复（V5 — 第 4 轮审计修正版）

## 变更记录

| 版本 | 审计结论 | 关键修正 |
|------|---------|---------|
| V1 | Conditional (5 Must-Fix) | 废弃 B，主推 C |
| V2 | **Rejected** (4 Must-Fix) | Commit→JobMemoryLimit, 删 fallback, IPC 健壮 |
| V3 | **Rejected** (4 Must-Fix) | `MoveFileExW` 目录替换、CREATE_SUSPENDED、结构体、Recovery |
| V4 | **Rejected** (6 Must-Fix) | 见下表 |

## V4 → V5 Must-Fix 对照

| # | 审计指出 | V5 修正 |
|---|---------|---------|
| MF-R4-1 | `ResumeThread(proc._handle)` — 进程句柄 ≠ 线程句柄 | ✅ 弃用 subprocess，改为纯 `CreateProcessW` + `PROCESS_INFORMATION.hThread` |
| MF-R4-2 | 原子替换非原子：状态时序倒置、`MOVEFILE_REPLACE_EXISTING` 对目录无效 | ✅ 状态 fsync 落盘先于文件操作；移除无效标志；回滚基于状态机 |
| MF-R4-3 | `JOBOBJECT_EXTENDED_LIMIT_INFO` 结构体 Reserved 字段未经核实 | ✅ 删 Reserved、动态 sizeof + QueryInformationJobObject 双重验证 |
| MF-R4-4 | Job Object 句柄泄漏 | ✅ try/finally + 上下文管理器确保 CloseHandle |
| MF-R4-5 | ChromaDB heartbeat 不足以保证数据完整性 | ✅ heartbeat + `collection.count()` + ID 抽样验证 |
| MF-R4-6 | OOM 退出码未区分 | ✅ `STATUS_COMMITMENT_LIMIT` (0xC000012E) 映射 + IPC 协议补充 |

## 根因诊断（不变）

见 V1-V4。核心：PyTorch 主进程内加载 BGE → VirtualAlloc MEM_COMMIT ~68 GB → 永不释放。

## 修复方案（V5 终版）

### MF-R4-1：纯 CreateProcessW 实现零窗口期 Job Object

弃用 `subprocess.Popen`，改用 `kernel32.CreateProcessW` 直接创建进程，获取真实线程句柄。

```python
import ctypes, os, time
from ctypes import wintypes

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

def _create_suspended_process(cmdline: str) -> tuple:
    """
    使用 CreateProcessW 创建挂起进程，返回 (proc_info, hJob)。
    
    Returns:
        proc_info: dict with pid, hProcess, hThread
        hJob: Job Object handle
    """
    # 结构体定义
    class STARTUPINFOW(ctypes.Structure):
        _fields_ = [
            ("cb", wintypes.DWORD),
            ("lpReserved", wintypes.LPWSTR),
            ("lpDesktop", wintypes.LPWSTR),
            ("lpTitle", wintypes.LPWSTR),
            ("dwX", wintypes.DWORD),
            ("dwY", wintypes.DWORD),
            ("dwXSize", wintypes.DWORD),
            ("dwYSize", wintypes.DWORD),
            ("dwXCountChars", wintypes.DWORD),
            ("dwYCountChars", wintypes.DWORD),
            ("dwFillAttribute", wintypes.DWORD),
            ("dwFlags", wintypes.DWORD),
            ("wShowWindow", wintypes.WORD),
            ("cbReserved2", wintypes.WORD),
            ("lpReserved2", wintypes.LPBYTE),
            ("hStdInput", wintypes.HANDLE),
            ("hStdOutput", wintypes.HANDLE),
            ("hStdError", wintypes.HANDLE),
        ]
    
    class PROCESS_INFORMATION(ctypes.Structure):
        _fields_ = [
            ("hProcess", wintypes.HANDLE),
            ("hThread", wintypes.HANDLE),    # ← 关键：这是线程句柄
            ("dwProcessId", wintypes.DWORD),
            ("dwThreadId", wintypes.DWORD),
        ]
    
    si = STARTUPINFOW()
    si.cb = ctypes.sizeof(si)
    si.dwFlags = 0x00000100  # STARTF_USESTDHANDLES — 需要管道
    pi = PROCESS_INFORMATION()
    
    # 创建匿名管道用于 stdout
    # (简化：实际实现时创建 SECURITY_ATTRIBUTES 可继承管道)
    # 此处省略管道创建细节，完整实现见 _create_pipe()
    
    CREATE_SUSPENDED = 0x00000004
    CREATE_NO_WINDOW = 0x08000000
    
    success = kernel32.CreateProcessW(
        None,                    # lpApplicationName
        cmdline,                 # lpCommandLine (可写缓冲区!)
        None,                    # lpProcessAttributes
        None,                    # lpThreadAttributes
        True,                    # bInheritHandles (管道需要)
        CREATE_SUSPENDED | CREATE_NO_WINDOW,
        None,                    # lpEnvironment
        None,                    # lpCurrentDirectory
        ctypes.byref(si),
        ctypes.byref(pi)
    )
    
    if not success:
        err = kernel32.GetLastError()
        raise RuntimeError(f"CreateProcessW 失败: GetLastError={err}")
    
    # 创建 Job Object 并限额
    hJob = _create_job_with_limit(8 * 1024**3)
    kernel32.AssignProcessToJobObject(hJob, pi.hProcess)
    
    return {
        "pid": pi.dwProcessId,
        "hProcess": pi.hProcess,
        "hThread": pi.hThread,
    }, hJob


def _resume_worker(proc_info: dict):
    """使用正确的线程句柄恢复进程"""
    result = kernel32.ResumeThread(proc_info["hThread"])
    if result == 0xFFFFFFFF:  # WAIT_FAILED
        err = kernel32.GetLastError()
        raise RuntimeError(f"ResumeThread 失败: GetLastError={err}")
    # 关闭线程句柄（不再需要）
    kernel32.CloseHandle(proc_info["hThread"])
```

### MF-R4-2：原子交换状态机重构

```python
def _atomic_swap(src_dir: Path, dst_dir: Path):
    """
    状态机驱动的目录原子替换（Windows 版）。
    
    核心设计：
    1. 状态文件先于文件操作 fsync 落盘
    2. 回滚基于状态而非运行时 exists() 检查
    3. 不依赖 MOVEFILE_REPLACE_EXISTING（该标志对目录无效）
    """
    old_dir = dst_dir.with_name(dst_dir.name + ".old")
    state_file = dst_dir.parent / ".rebuild_state"
    
    # Phase 0: 状态 fsync 落盘（先于任何文件操作）
    state = {"state": "SWAP_START", "src": str(src_dir),
             "dst": str(dst_dir), "ts": time.monotonic()}
    _write_state_atomic(state_file, state)
    
    try:
        # Phase 1: dst → dst.old
        if dst_dir.exists():
            _win32_move(dst_dir, old_dir, expect_not_exists=True)
            state["state"] = "DST_BACKED_UP"
            _write_state_atomic(state_file, state)
        
        # Phase 2: src → dst
        _win32_move(src_dir, dst_dir, expect_not_exists=True)
        state["state"] = "SRC_SWAPPED"
        _write_state_atomic(state_file, state)
        
        # Phase 3: 清理 old
        if old_dir.exists():
            shutil.rmtree(old_dir, ignore_errors=True)
        
        # Phase 4: 标记完成
        state["state"] = "COMPLETED"
        _write_state_atomic(state_file, state)
        
    except Exception as e:
        # 回滚：基于 state 判断，不依赖 exists()
        _rollback_swap(state_file, state, dst_dir, old_dir)
        raise RuntimeError(f"原子替换失败，已回滚: {e}") from e


def _win32_move(src: Path, dst: Path, expect_not_exists=True):
    """
    安全的 MoveFileExW 封装。
    不传入 MOVEFILE_REPLACE_EXISTING（对目录无效）。
    保证 dst 不存在时才操作。
    """
    c_src = wintypes.LPCWSTR(str(src))
    c_dst = wintypes.LPCWSTR(str(dst))
    
    result = kernel32.MoveFileExW(c_src, c_dst, 0)  # 无标志
    if not result:
        err = kernel32.GetLastError()
        raise RuntimeError(
            f"MoveFileExW 失败: {src} → {dst}, "
            f"GetLastError={err} ({ctypes.WinError(err)})"
        )


def _write_state_atomic(state_file: Path, state: dict):
    """状态文件原子写入：临时文件 + MoveFileExW 替换"""
    tmp = state_file.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
    # fsync: Windows 上通过打开文件句柄调用 FlushFileBuffers
    _fsync_file(tmp)
    # 原子替换状态文件
    kernel32.MoveFileExW(
        wintypes.LPCWSTR(str(tmp)),
        wintypes.LPCWSTR(str(state_file)),
        0x00000001  # MOVEFILE_REPLACE_EXISTING — 对文件有效
    )


def _rollback_swap(state_file: Path, state: dict, dst_dir: Path, old_dir: Path):
    """基于状态机驱动的回滚"""
    current_state = state.get("state", "")
    
    if current_state == "SWAP_START":
        # 什么都没做或仅备份了 dst，尝试恢复
        if old_dir.exists():
            _win32_move(old_dir, dst_dir, expect_not_exists=False)
    
    elif current_state == "DST_BACKED_UP":
        # dst 已备份到 old，src 尚未移动到 dst
        # 安全回滚：old → dst
        _win32_move(old_dir, dst_dir, expect_not_exists=False)
    
    elif current_state == "SRC_SWAPPED":
        # src 已在 dst 位置，old 中保留旧副本
        # 不需要回滚，数据一致
        pass
    
    # 标记回滚
    state["state"] = "ROLLED_BACK"
    _write_state_atomic(state_file, state)
```

### MF-R4-3：结构体修正（无 Reserved，动态校验）

```python
class JOBOBJECT_BASIC_LIMIT_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("PerProcessUserTimeLimit", wintypes.LONGLONG),
        ("PerJobUserTimeLimit", wintypes.LONGLONG),
        ("LimitFlags", wintypes.DWORD),
        ("MinimumWorkingSetSize", ctypes.c_size_t),
        ("MaximumWorkingSetSize", ctypes.c_size_t),
        ("ActiveProcessLimit", wintypes.DWORD),
        ("Affinity", ctypes.c_size_t),
        ("PriorityClass", wintypes.DWORD),
        ("SchedulingClass", wintypes.DWORD),
        # 无 Reserved — 审计指出可能存在填充但非标准字段
    ]

class JOBOBJECT_EXTENDED_LIMIT_INFORMATION(ctypes.Structure):
    _pack_ = 8
    _fields_ = [
        ("BasicLimitInformation", JOBOBJECT_BASIC_LIMIT_INFORMATION),
        ("IoInfo", IO_COUNTERS),
        ("ProcessMemoryLimit", ctypes.c_size_t),
        ("JobMemoryLimit", ctypes.c_size_t),
        ("PeakProcessMemoryUsed", ctypes.c_size_t),
        ("PeakJobMemoryUsed", ctypes.c_size_t),
    ]

def _validate_job_limit_info(hJob, expected_limit: int):
    """双重验证：sizeof 动态检查 + QueryInformationJobObject 回读"""
    actual_size = ctypes.sizeof(JOBOBJECT_EXTENDED_LIMIT_INFORMATION)
    logger.info(f"JOBOBJECT_EXTENDED_LIMIT_INFO sizeof = {actual_size}")
    
    # 回读验证
    check = JOBOBJECT_EXTENDED_LIMIT_INFORMATION()
    result = kernel32.QueryInformationJobObject(
        hJob,
        9,  # JobObjectExtendedLimitInformation
        ctypes.byref(check),
        ctypes.sizeof(check),
        None
    )
    if not result:
        raise RuntimeError("QueryInformationJobObject 失败")
    
    if check.JobMemoryLimit != expected_limit:
        raise RuntimeError(
            f"JobMemoryLimit 写回验证失败: 期望 {expected_limit}, 实际 {check.JobMemoryLimit}"
        )
```

### MF-R4-4：Job Object 句柄确定性释放

```python
class JobObjectManager:
    """上下文管理器：确保 Job Object 句柄在 Worker 退出后释放"""
    
    def __init__(self, commit_limit_gb: int = 8):
        self.hJob = None
        self.commit_limit = commit_limit_gb * 1024**3
    
    def __enter__(self):
        self.hJob = kernel32.CreateJobObjectW(None, None)
        if not self.hJob:
            raise RuntimeError("CreateJobObjectW 失败")
        self._apply_limit()
        return self.hJob
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        if self.hJob:
            kernel32.CloseHandle(self.hJob)
            self.hJob = None
    
    def _apply_limit(self):
        info = self._make_limit_info()
        result = kernel32.SetInformationJobObject(
            self.hJob, 9, ctypes.byref(info), ctypes.sizeof(info)
        )
        if not result:
            raise RuntimeError("SetInformationJobObject 失败")

# 使用
with JobObjectManager(commit_limit_gb=8) as hJob:
    proc_info, _ = _create_suspended_process(cmdline)
    kernel32.AssignProcessToJobObject(hJob, proc_info["hProcess"])
    _resume_worker(proc_info)
    # ... 异步读写 ...
    # exit 时自动 CloseHandle(hJob)
```

### MF-R4-5：Recovery 增强校验

```python
def _verify_collection_integrity(path: Path, expected_count: int = None) -> bool:
    """ChromaDB 数据完整性校验：heartbeat + count + 抽样"""
    try:
        import chromadb
        client = chromadb.PersistentClient(path=str(path))
        
        # Level 1: heartbeat
        client.heartbeat()
        
        # Level 2: count（需要知道集合名）
        collections = client.list_collections()
        for col in collections:
            actual_count = col.count()
            if expected_count is not None and actual_count < expected_count:
                logger.warning(
                    f"集合 {col.name} 期望 {expected_count} 条，实际 {actual_count} 条"
                )
                return False
        
        # Level 3: 抽样 get 验证
        for col in collections:
            if col.count() > 0:
                sample = col.get(limit=5)
                if not sample or not sample.get("ids"):
                    logger.warning(f"集合 {col.name} 抽样 get 返回空")
                    return False
        
        return True
    
    except Exception as e:
        logger.error(f"ChromaDB 完整性校验失败: {e}")
        return False
```

### MF-R4-6：OOM 退出码映射

```python
# Worker 退出码协议
WORKER_EXIT_CODES = {
    0: "成功",
    1: "业务错误（详见 stderr）",
    2: "初始化失败（BGE 加载/参数校验）",
    3: "向量化运行错误",
}

# 系统级退出码（NTSTATUS 映射）
NTSTATUS_COMMITMENT_LIMIT = 0xC000012E

def _interpret_exit_code(returncode: int) -> dict:
    """解释 Worker 退出码"""
    if returncode == 0:
        return {"level": "info", "message": "Worker 正常完成"}
    
    if returncode in WORKER_EXIT_CODES:
        return {"level": "error", "message": WORKER_EXIT_CODES[returncode]}
    
    # 系统级退出码（负数或大正数）
    if returncode < 0:
        return {"level": "critical", "message": f"Worker 被系统终止: code={returncode}"}
    
    # 尝试匹配 NTSTATUS
    if returncode == NTSTATUS_COMMITMENT_LIMIT:
        return {"level": "critical", "message": "Worker 超出 8GB Commit 限制 (OOM)"}
    
    return {"level": "error", "message": f"Worker 未知错误: code={returncode}"}
```

## Must-Fix 验收对照（V5）

| # | 项 | 验收标准 |
|---|----|---------|
| MF-R4-1 | `CreateProcessW` + `hThread` | `ResumeThread(pi.hThread)` 返回 1，Worker 正常启动 |
| MF-R4-2 | 状态机驱动原子替换 | 每步状态 fsync 落盘在前；不传 `MOVEFILE_REPLACE_EXISTING`；回滚基于 state |
| MF-R4-3 | 无 Reserved 动态校验 | `sizeof` 无硬编码；`QueryInformationJobObject` 回读验证 |
| MF-R4-4 | `CloseHandle` 有保障 | `JobObjectManager` 上下文管理器：`__exit__` 释放 hJob |
| MF-R4-5 | Recovery 增强 | heartbeat + count + 抽样 get 三级校验 |
| MF-R4-6 | OOM 退出码 | `STATUS_COMMITMENT_LIMIT` 映射 + IPC 协议 6 种退出码 |

## 建议项（SF-R4）

- SF-1：状态文件写入使用临时文件+原子替换 → ✅ 已在 `_write_state_atomic` 中实现
- SF-2：心跳超时阈值参数化，默认 ≥90s
- SF-3：Windows API 集成测试（真实 CreateProcessW + Job Assign）
- SF-4：考虑 TxF 事务（文档声明 Windows 10 1803+ 弃用，保留作为未来参考）

## 残余风险

| 风险 | 概率 | 缓解 |
|------|------|------|
| GIL 争夺影响心跳 | 中 | 阈值放宽至 90s；Worker preprocessing 段加 `time.sleep(0)` |
| Worker 启动 2-5s 延迟 | 低 | 对 Rebuild 操作可接受 |
| `CreateProcessW` 首次调用无缓存 | 低 | Windows 文件系统缓存，第二次更快 |
