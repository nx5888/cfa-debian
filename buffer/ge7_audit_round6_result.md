以下是针对 **G-E7 手动级别覆盖升级（第6轮）** 的千问三问审计报告。

---

# 🔍 G-E7 手动级别覆盖升级 - 千问三问审计报告（第6轮）

**审计对象**：G-E7 Manual Override Upgrade (Round 6)
**审计基准**：真实交易零缺陷标准、Fail-Closed 安全原则、跨平台原子性
**当前时间**：2026-06-17 06:43 CST

---

## Q1 方案审查（找新工程风险）

### 1. [致命] O_EXCL 锁文件在 Windows 上不具备原子互斥语义
*   **严重度**：🔴 **致命 (Fatal)**
*   **问题描述**：方案声称使用 `O_EXCL` 作为跨平台原子锁。然而，Python 的 `os.open(path, O_CREAT | O_EXCL)` 在 Windows 底层映射为 `CreateFile` with `CREATE_NEW`。虽然这能防止覆盖现有文件，但在 Windows 上**并不保证进程间的原子互斥检查**。在 NTFS/FAT32 上，两个进程同时执行 `O_EXCL` 创建同一文件时，存在极小概率的竞态窗口（Race Condition），或者在某些网络驱动器/SMB 挂载下完全失效。此外，若进程在 `_acquire` 和 `_release` 之间崩溃，且未触发 OS 级句柄关闭（如 SIGKILL/Task Kill），锁文件将永久残留，仅靠 30s 超时判断 mtime 存在 TOCTOU（Time-of-Check to Time-of-Use）风险。
*   **修复建议**：
    1.  **废弃纯 O_EXCL 锁方案**。
    2.  使用 `filelock` 库（封装了 Windows `LockFileEx` + Unix `flock/fcntl`），这是 Python 生态唯一经过验证的跨平台文件锁。
    3.  若必须自研，Windows 分支必须调用 `ctypes.windll.kernel32.LockFileEx`，Unix 分支使用 `fcntl.flock(LOCK_EX)`。
    4.  锁文件内容写入 `{pid, timestamp, hostname}`，获取锁后二次校验 PID 是否存活，解决僵尸锁问题。

### 2. [高危] IO 熔断自动恢复逻辑存在“写放大”与“状态污染”风险
*   **严重度**：🟠 **高危 (High)**
*   **问题描述**：`_ge7_io_auto_recover()` 中通过 `_locked_write_json(_GE7_OVERRIDE_FILE, {...})` 来验证 IO 恢复。
    *   **风险A**：如果此时磁盘只是“慢”而非“坏”，这次写入会阻塞主线程，导致交易延迟。
    *   **风险B**：代码片段显示写入内容为 `{...}`（截断），若写入的是空对象或测试数据，会**覆盖掉真实的生产覆盖配置**。即使后续有恢复逻辑，中间态的数据不一致可能导致风控级别瞬间跳变。
    *   **风险C**：在 `_save_ge7_override` 开头调用 recover，意味着每次正常写入前都可能触发一次额外的试探性写入，性能损耗不可接受。
*   **修复建议**：
    1.  **禁止用业务文件做探针**。IO 恢复检测应写入独立的 `.probe` 临时文件并立即删除。
    2.  恢复检测必须是**异步/后台线程**执行，绝不能阻塞 `_save_ge7_override` 的主路径。
    3.  恢复成功后，仅清除 `_GE7_IO_FAILURE` 标志，不修改任何业务数据。

### 3. [高危] API Token 验证使用 `in values()` 线性查找 + 时序攻击风险
*   **严重度**：🟠 **高危 (High)**
*   **问题描述**：`request.headers.get("X-API-Token", "") not in API_TOKENS.values()`。
    *   `API_TOKENS.values()` 是 O(N) 遍历，Token 数量多时性能下降。
    *   Python 字符串比较非恒定时间，存在时序侧信道攻击风险（虽然内网环境风险降低，但作为交易系统审计必须指出）。
    *   未处理 Header 大小写敏感性（FastAPI Headers 通常已处理，但显式 `.get` 可能绕过规范化）。
*   **修复建议**：
    1.  启动时将 Token 存入 `set` 或 `dict` 以实现 O(1) 查找。
    2.  使用 `hmac.compare_digest()` 进行恒定时间比较。
    3.  建议使用 FastAPI 原生 `Security/Depends` 机制而非手写 Middleware，以获得 OpenAPI 文档支持和类型安全。

---

## Q2 盲点检测（发现遗漏）

### 1. [高危] 测试证据缺失（Blocker 回归验证失败）
*   **严重度**：🟠 **高危 (High)**
*   **问题描述**：送审材料中测试输出为 `[Errno 2] No such file or directory`。**这意味着本轮修复的 6 个 Blocker 没有任何有效的自动化测试证据证明已修复。** 在量化交易系统中，“声称修复”等同于“未修复”。
*   **修复建议**：
    1.  修复测试脚本路径问题，重新运行全套 32 项测试。
    2.  提供完整的 pytest/unittest 输出日志（含 PASSED/FAILED 统计）。
    3.  针对 Q1-01/Q1-02 新增专门的跨平台锁竞争压力测试（Windows + Linux 双环境截图）。

### 2. [中危] 读取端 JSON 解析异常被静默吞没
*   **严重度**：🟡 **中危 (Medium)**
*   **问题描述**：`_locked_read_json` 中 `except Exception: return default`。如果文件因磁盘故障返回部分损坏数据，或编码错误，系统会静默回退到 `default`（可能是 `None` 或空 dict）。在 G-E7 场景下，若默认值是“无覆盖”，而实际文件是“meltdown”，**静默降级会导致风控闸门意外打开**。
*   **修复建议**：
    1.  区分 `FileNotFoundError`（返回 default）和其他异常（IOError, JSONDecodeError, UnicodeDecodeError）。
    2.  非 FileNotFoundError 必须记录 ERROR 级日志，并根据 Fail-Closed 原则，考虑返回一个特殊的 `ERROR` 状态而非安全的 `default`。
    3.  至少应在审计日志中记录“读取损坏，已降级”事件。

### 3. [中危] 锁超时 30s 与指数退避上限 300s 的参数耦合风险
*   **严重度**：🟡 **Medium**
*   **问题描述**：锁超时 30s 是硬编码。若 IO 熔断退避达到 300s，而锁持有者在 30s 后因超时被强制释放，新的写入者可能在 IO 仍未恢复时抢到锁并尝试写入，导致连续失败并重置退避计数器，使指数退避机制失效。
*   **修复建议**：
    1.  锁超时时间应 > IO 单次操作最大预期耗时，但与熔断退避解耦。
    2.  在获取锁之前先检查 `_GE7_IO_FAILURE` 状态，若处于熔断期且未到重试口，**直接拒绝获取锁**，避免无效竞争。

### 4. [低危] `_sanitize_param` 实现未展示
*   **严重度**：🟢 **Low**
*   **问题描述**：参数清洗函数被引用但未提供代码。若清洗逻辑不当（如仅 strip 而未过滤控制字符），可能导致日志注入或 JSON 序列化失败。
*   **修复建议**：补充 `_sanitize_param` 实现，确保移除 `\x00-\x1f` 控制字符，并对 Unicode 进行 NFC 标准化。

---

## Q3 最终验证（风险评估）

### 综合评估
本方案在第6轮试图解决核心的并发安全和可用性矛盾，设计思路（原子写+熔断+Fail-Closed）方向正确。但是，**核心锁机制在 Windows 上的可靠性存疑**，且**IO 恢复逻辑存在破坏生产数据的风险**。最严重的是，**测试证据链断裂**，无法证明任何修复有效。

在当前状态下，该方案**不具备上线条件**。

### 🚫 审计结论：拒绝 (REJECT)

> **理由**：存在 1 个致命工程缺陷（Windows 锁语义）、1 个高危数据安全风险（恢复写污染）、以及测试验证完全缺失。涉及真实交易风控闸门，不允许带病过审。

### 🛑 必须修正项（阻塞实施 - Blockers）

| ID | 问题 | 修正要求 | 验证标准 |
| :--- | :--- | :--- | :--- |
| B1 | Windows O_EXCL 锁不可靠 | 替换为 `filelock` 或 OS 原生 API 锁；增加 PID 活性校验防僵尸锁 | Windows/Linux 双平台 10 线程×100 次竞争测试 0 数据损坏 |
| B2 | IO 恢复写污染业务文件 | 恢复探测改用独立临时文件；探测逻辑移出写入主路径 | Code Review 确认 `_GE7_OVERRIDE_FILE` 不在 recover 中被写入 |
| B3 | 测试证据缺失 | 修复测试脚本，提供完整 32 项测试通过日志 | 附件包含可复现的测试报告 |
| B4 | 读异常静默降级 | 区分文件不存在与文件损坏；损坏时记录日志并按 Fail-Closed 处理 | 注入损坏 JSON 文件，验证日志输出及返回状态符合预期 |

### 💡 建议优化项（不阻塞实施）

1.  **Token 验证**：改用 `set` + `hmac.compare_digest`，或迁移至 FastAPI Depends。
2.  **参数清洗**：补充 `_sanitize_param` 代码，增加控制字符过滤单元测试。
3.  **可观测性**：在 `_locked_write_json` 中增加写入耗时 Metrics（Prometheus/StatsD），便于监控 IO 劣化趋势。
4.  **锁超时配置化**：将 30s 硬编码提取为配置项，支持运行时调整。

---

**下一步行动**：请针对上述 4 个 Blocker 完成修复后，提交 **第7轮送审**。第7轮必须包含完整的、可执行的测试套件及通过证据。在 Blocker 清零前，禁止合并至主分支。