# 教训：Windows 独占文件锁导致 RotatingFileHandler + open() 冲突

## 现象
gate_daemon.py 的 AI-VERIFY 每 30 秒刷一次：
```
[Errno 13] Permission denied: 'D:\_memory_\_cache\write_intent_audit.log'
```

## 根因（一句话）
P2-5 的异步审计 `_AuditHandler`（继承 `RotatingFileHandler`）在 `__init__()` 时通过
`logging.FileHandler._open()` 以独占写模式打开 `write_intent_audit.log` 句柄并保持不关闭。
gate_daemon 的 `read_all()` → `open(file, 'r')` 在 Windows 上撞共享锁。

Python logging 的 `RotatingFileHandler.__init__()` 调用链：
```
RotatingFileHandler.__init__()
  → BaseRotatingHandler.__init__()
    → FileHandler.__init__()
      → StreamHandler.__init__(self._open())
        → open(filename, 'a')  ← 此句柄永不关闭
```

任何其他进程/线程用标准 `open()` 读取同一文件 → PermissionError。

## 教训

### 1. Windows 下 Python 文件锁的坑
- Python 的 `open()` 默认 `FILE_SHARE_READ | FILE_SHARE_WRITE`（Python 3.x），
  但 RotatingFileHandler 的内部 `_open()` 可能在不同 Python 版本下有不同行为。
- 特别是 RotatingFileHandler 的 `self.stream` 句柄在 Handler 生命周期内一直保持打开，
  对其他进程的读操作造成干扰。

### 2. 守护进程不要读取被其他进程独占打开的日志文件
- 跨进程文件共享在 Windows 上不可靠
- 守护进程应只做两类操作：
  - 写入自己的独立日志文件
  - 通过元数据（stat）检查文件状态，而非读取内容

### 3. 修复方案决策
- **方案 A（选此方案）**：逻辑降级，守护进程只查文件是否存在/大小/修改时间，
  不打开文件内容。审计完整性由 P2-5 Chain Anchor 保证。
- **方案 B**：用 msvcrt/pywin32 以 FILE_SHARE_READ|FILE_SHARE_WRITE 打开。
- **方案 C**：读 .bak 备份文件。

方案 A 最佳：零侵入、零依赖、不绕过 Windows 锁机制。

### 4. 排查方法
```
# 确认错误源
grep "Permission denied\|Errno 13" gate_daemon.log

# 定位 open() 调用链
grep -n "open.*audit\|read_all\|_read_state\|RotatingFileHandler" _write_intent.py

# 确认 RotatingFileHandler 句柄持有
grep -n "self.stream\|_open\|super().__init__" _write_intent.py
```

### 5. 自证明
甚至 `write_verification()` 函数在独立进程中调用时也会触发同一错：
`PermissionError: [Errno 13] Permission denied: '...write_intent_audit.log'`
这进一步验证了 RotatingFileHandler 的初始化锁是根因。
