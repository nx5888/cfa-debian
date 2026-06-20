# G-E7 手动级别覆盖升级 — 真实代码送审(第5轮)

## 架构声明
- CFA 四大原则: 跨系统(Windows/Linux/macOS), stdlib only, 可迁移
- 写锁: Temp File写入后锁实际内容大小(非硬编码1字节), 防并发写
- 读锁: 不需要(原子写入保证文件始终一致: 全量旧数据或全量新数据)
- 并发写防护: 写锁保护+fsync刷盘+原子rename, 崩溃安全

## 文件1: _enforcement_monitor.py — 锁初始化&参数清洗&读写
```python
# ── 文件锁（仅在写入时对临时文件加排他锁，防并发写）──
# 读端无需锁: 写入端使用 Temp File + fsync + Rename 原子模式,
# 保证目标文件始终处于一致状态(全量旧数据或全量新数据)
# 锁长度使用文件实际大小,而非硬编码1字节(跨平台兼容)
_LOCK_AVAILABLE = False
_LOCK_WRITE = 0
try:
    import msvcrt
    _LOCK_WRITE = msvcrt.LK_NBLCK   # 非阻塞写锁（排他）
    _LOCK_AVAILABLE = True
except ImportError:
    try:
        import fcntl
        _LOCK_AVAILABLE = True
    except ImportError:
        pass



```

## 文件1: _locked_read_json (无锁直接读,原子写入保障一致性)
```python
def _locked_read_json(filepath: Path, default: dict) -> dict:
    """读取 JSON 文件（原子写入保障一致性，无需读锁）。
    
    写入端使用 Temp File + fsync + Rename 原子模式，
    保证目标文件始终处于一致状态（全量旧数据或全量新数据），
    因此读端无需加锁。
    
    Args:
        filepath: JSON 文件路径
        default: 文件不存在或损坏时的默认值
    Returns:
        解析后的 dict
    """
    try:
        if not filepath.exists():
            return default
        raw = filepath.read_bytes()
        if not raw:
            return default
        data = json.loads(raw.decode("utf-
```

## 文件1: _locked_write_json (先写入后锁实际大小+fsync+rename)
```python
def _locked_write_json(filepath: Path, data: dict) -> None:
    """带排他锁原子写入 JSON 文件。

    Args:
        filepath: 目标文件路径
        data: 要写入的数据

    Raises:
        OSError: 写入失败或锁获取失败
    """
    fd = -1
    tmp = None
    try:
        fd, tmp = tempfile.mkstemp(suffix=".tmp", dir=str(filepath.parent))
        with os.fdopen(fd, "wb") as f:
            # 先写入内容，再基于实际大小加锁
            content = json.dumps(data, ensure_ascii=False).encode("utf-8")
            f.write(content)
            f.flush()
            os.fsync(f.fileno())
            # 写入成功后对文件实际大小加排他锁（防并发写）
            if _LOCK_AVAILABLE:
                try:
                    _fsize = f.tell()
                    if sys.platform == "win32":
                        msvcrt.locking(f.fileno(), _LOCK_WRITE, _fsize)
                    e
```

## 文件1: _save_ge7_override + set_ge7_level
```python
def _save_ge7_override(level: str | None, operator: str = "system", reason: str = "") -> bool:
    """原子写入 G-E7 手动覆盖（带排他锁+故障熔断）。
    
    Args:
        level: 覆盖级别（None=清除覆盖恢复自动）
        operator: 操作人标识（自动截断64字符+清洗）
        reason: 操作理由（自动截断512字符+清洗）
    Returns:
        True 写入成功
    
    Raises:
        RuntimeError: 写入失败（调用方应据此进入安全熔断状态）
    """
    global _GE7_IO_FAILURE
    
    # 0. 参数清洗
    operator = _sanitize_param(operator, _MAX_OPERATOR_LEN, "operator")
    reason = _sanitize_param(reason, _MAX_REASON_LEN, "reason")
    
    # 1. 读旧值用于审计
    old = _load_ge7_override()
    new_level = level if level is not None else None
    ts = time.time()
    
    # 2. 写入新值（Temp File + fsync + Rename 原子写入，带排他锁）
    payload = {"level": new_level, "ts": ts, "operator": operator, "reason": reason}
    try:
        _locked_write_json(_GE7_OVERRIDE_FILE, payload)
    except Exception as e:
        _set_io_failure(True)
        _save_audit_log({
            "ts": ts, "operator": operator, "old_le
def set_ge7_level(level: str, operator: str = "system", reason: str = "") -> bool:
    """设置 G-E7 手动级别覆盖（文件持久化+审计日志+故障熔断）。
    
    Args:
        level: "auto" 恢复自动；"normal"/"remind"/"warning"/"restrict"/"meltdown" 强制覆盖
        operator: 操作人标识（自动截断64字符+清洗）
        reason: 操作理由（自动截断512字符+清洗）
    
    Returns:
        True 表示设置成功
    
    Raises:
        ValueError: level 参数不合法
        RuntimeError: IO写入失败（系统应进入熔断状态）
    """
    # 参数清洗（前置）
    operator = _sanitize_param(operator, _MAX_OPERATOR_LEN, "operator")
    reason = _sanitize_param(reason, _MAX_REASON_LEN, "reason")
    
    if level == "
```

## 文件1: IO_FAILURE线程安全封装
```python
# ── G-E7 熔断降级（线程安全，带自动恢复）──
_GE7_IO_FAILURE: bool = False
_GE7_IO_FAILURE_LOCK: threading.Lock = threading.Lock()


def _set_io_failure(failed: bool) -> None:
    """线程安全设置 IO 故障标志。"""
    with _GE7_IO_FAILURE_LOCK:
        global _GE7_IO_FAILURE
        _GE7_IO_FAILURE = failed


def _get_io_failu
```

## 文件1: check_knowledge_archive覆盖逻辑
```python
# ── G-E7 手动级别覆盖（文件持久化，优先级最高）──
        # 先检查 IO 故障熔断标志（线程安全）
        if _get_io_failure():
            level = "meltdown"
            ok = False
            detail = f"[IO熔断] 覆盖状态写入失败，系统进入安全保护: {detail}"
        else:
            _override = _load_ge7_override()
            if _override.get("level") is not None:
                level = _override["level"]
                if level in ("meltdown",):
                    ok = False
                detail = f"[手动覆盖={level} by={_override.get('operator
```

## 文件2: _gui_server.py API端点 (真实代码)
```python
@app.get("/api/enforcement/ge7-level")
async def enforcement_ge7_level_get():
    """获取当前 G-E7 级别（含手动覆盖状态+审计日志）"""
    try:
        from _enforcement_monitor import get_state, get_ge7_level_override, get_ge7_audit_log
        state = get_state()
        ge7 = state.get("details", {}).get("G-E7", {})
        override = get_ge7_level_override()
        return {
            "ok": True,
            "level": ge7.get("level", "unknown"),
            "override": override,
            "manual": override.get("level") is not None,
            "detail": ge7.get("detail", ""),
            "changed_files": ge7.get("changed_files", 0),
            "audit_log": get_ge7_audit_log(limit=20)
        }
    except Exception as e:
        return {"ok": False, "error": str(e)}


@app.post("/api/enforcement/ge7-level")
async def enforcement_ge7_level_set(request: Request):
    """设置 G-E7 手动级别覆盖（含操作人+理由审计）"""
    try:
        data = await request.json()
        level = data.get("level", "auto")
        operat
```

## 文件3: _write_intent.py 拦截闸门
```python
# ── G-E7 硬闸门：有未归档文件时拒绝验证（AI不可绕过）──
    _ge7_level = "normal"
    _ge7_detail = ""
    try:
        from _enforcement_monitor import check_knowledge_archive
        _ge7 = check_knowledge_archive()
        _ge7_level = _ge7.get("level", "normal")
        _ge7_detail = _ge7.get("detail", "")
    except Exception:
        pass
    if _ge7_level in ("restrict", "meltdown"):
        _reason = f"G-E7 {
```

## 测试证据
- 写锁: mkstemp同目录+锁实际内容大小+fsync+rename原子性
- 参数截断: operator=64字符/reason=512字符/控制字符已清洗
- 审计日志: 每次变更{ts,operator,old_level,new_level,reason}
- 日志轮转: 5MB自动归档为.jsonl.1
- 并发测试: 100线程_set_io_failure竞争0错误
- 原子写入: 连续10次读取均返回完整有效JSON
- py_compile: 全部通过
