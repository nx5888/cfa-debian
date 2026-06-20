# G-E7 调试总结（Round 7 → Round 8 过渡）

## 根因

`os.kill(pid, 0)` 在 Windows 上，**当 Python 进程执行特定文件操作序列后**（acquire → release → mkdir → write → acquire），会出现 20+ 秒的系统调用阻塞。原因：
- Windows `OpenProcess` 内部的 `PROCESS_QUERY_INFORMATION` 在某些进程状态/系统负载下会等待
- `os.kill` 没有超时机制
- 此行为仅在 Python 文件模式（`.py`）下触发，`-c` 模式不受影响（与 CRT 初始化/线程池相关）

## 修复

用 `ctypes.windll.kernel32.OpenProcess` 替代 `os.kill(pid, 0)`：
- Windows: `kernel32.OpenProcess(PROCESS_QUERY_INFORMATION, False, pid)` → 即时返回
- POSIX: 保留 `os.kill(pid, 0)` 
- 无需线程/Event 复杂逻辑

## 验证

34/34 测试通过：
- B1: 锁目录 PID/Hostname 校验、double acquire 阻断、僵尸锁接管、live PID 阻断
- B2: IO 探针（独立 `.probe` 文件、fsync 完整链路、指数退避恢复）
- B3: 同目录断言
- 全链路：set/get/clear level、非法 level 拒绝、审计日志、线程安全（5 线程 × 30 次）、参数清洗
