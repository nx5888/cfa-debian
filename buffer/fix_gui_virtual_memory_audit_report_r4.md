# 千问三问审计报告：DOER GUI 虚拟内存根因诊断与修复 V4

**审计对象**：DOER 方案 V4（GUI 虚拟内存 68.83 GB 根因诊断与修复）
**审计角色**：量化交易系统架构师 & 技术审计专家
**审计时间**：2026-06-17 19:59
**审计结论**：**🔴 REJECTED（拒绝）** — 存在 3 个致命级工程缺陷，必须修正后重新送审

---

## Q1 方案审查（找新工程风险）

### 🔴 [致命] MF-2 Job Object 绑定目标句柄错误
*   **问题描述**：在 `_start_worker_with_job` 代码中，`ResumeThread(proc._handle)` 传入了 `proc._handle`。在 Python `subprocess.Popen` 对象中，`_handle` 是 **进程句柄 (Process Handle)**，而非 **线程句柄 (Thread Handle)**。对进程句柄调用 `ResumeThread` 将直接返回失败或产生未定义行为，导致 Worker 进程永远处于 SUSPENDED 状态，系统挂死。
*   **严重度**：致命
*   **修复建议**：`subprocess.Popen` 在 Windows 上未暴露主线程句柄。必须放弃 `subprocess`，改用纯 `ctypes` 调用 `CreateProcessW`，从 `PROCESS_INFORMATION` 结构体中获取 `hThread` 用于 `ResumeThread`，并在完成后 `CloseHandle(hThread)`。

### 🔴 [致命] MF-1 原子替换非原子且回滚逻辑有数据丢失窗口
*   **问题描述**：
    1.  **非原子性**：Windows NTFS 不支持目录级别的原子 Rename。三步法（dst→old, src→dst, del old）在 Step A 和 Step B 之间存在时间窗。若此时 GUI 崩溃或被强杀，`dst` 路径为空，`old` 存在，但 `.rebuild_state` 可能尚未写入或刷盘，导致 Recovery 无法感知中断。
    2.  **回滚竞态**：异常处理中的 `if old_dir.exists() and not dst_dir.exists()` 检查是非原子的。在极端并发或文件系统延迟下，可能出现误判。
    3.  **MOVEFILE_REPLACE_EXISTING 误用**：代码注释承认该标志对目录无效，但仍传入 `0x00000001`。虽然当前逻辑保证了 dst 不存在，但这属于防御性编程缺失，一旦上游逻辑变更即触发 `ERROR_ACCESS_DENIED`。
*   **严重度**：致命
*   **修复建议**：
    1.  状态文件必须在 Step A **之前** 写入并 `fsync` 落盘。
    2.  `_win32_move` 移除 `MOVEFILE_REPLACE_EXISTING` 标志，改为 `0`（因为目标已确保不存在）。
    3.  回滚逻辑不应依赖运行时 `exists()` 检查，而应基于状态机驱动：只要状态是 `SWAP_IN_PROGRESS`，无条件尝试 `old → dst`（忽略不存在错误），再尝试清理 `src`。

### 🟠 [高危] MF-3 结构体字段类型与对齐风险
*   **问题描述**：`JOBOBJECT_BASIC_LIMIT_INFORMATION` 中 `Reserved` 定义为 `c_ulong * 2`。根据 Windows SDK (`winnt.h`)，该结构体在 x64 下的布局要求严格。`Affinity` 是 `ULONG_PTR` (8字节)，其后紧跟 `PriorityClass` (DWORD, 4字节) + `SchedulingClass` (DWORD, 4字节)。微软文档并未明确声明有 2 个 DWORD 的 Reserved 填充。实际上标准定义中 `SchedulingClass` 之后即为结构体结尾。强行添加 `Reserved` 可能导致 `sizeof == 144` 的断言在某些 Python/Windows 版本组合下失败，或覆盖了后续内存。
*   **严重度**：高危
*   **修复建议**：删除 `Reserved` 字段。使用 `ctypes.sizeof(JOBOBJECT_EXTENDED_LIMIT_INFORMATION)` 动态校验，并与 `windll.kernel32.QueryInformationJobObject` 的实际返回长度做双重验证，而非硬编码 144。

### 🟡 [中危] MF-2 CREATE_SUSPENDED 与 subprocess 的兼容性
*   **问题描述**：`subprocess.CREATE_SUSPENDED` 并非 Python 标准库公开常量（仅在部分 Windows 构建中存在）。即使存在，Python 的 `subprocess` 模块在创建挂起进程时，其内部管道初始化、环境变量继承等逻辑可能依赖于进程立即运行。挂起状态下读取 stdout/stderr pipe 可能导致父进程阻塞或死锁。
*   **严重度**：中危
*   **修复建议**：如前述，迁移至纯 `CreateProcessW` 实现。若必须保留 `subprocess`，需验证 Python 版本源码确认 `CREATE_SUSPENDED` 支持情况，并在 Resume 前不执行任何 pipe I/O 操作。

---

## Q2 盲点检测（发现遗漏）

### 🔴 [致命] 缺少 Job Object 句柄生命周期管理
*   **盲点**：方案创建了 `hJob` 但从未提及关闭。如果 GUI 长期运行并多次 Rebuild，Job Object 内核对象将泄漏。更严重的是，如果 GUI 异常退出未关闭 hJob，子进程可能被孤儿化但仍受限于已失效的 Job，或反之。
*   **修复建议**：使用上下文管理器或 `try/finally` 确保 `kernel32.CloseHandle(hJob)` 在 Worker 退出后必然执行。考虑将 hJob 绑定到 Worker 生命周期管理类。

### 🟠 [高危] ChromaDB heartbeat() 不足以验证数据完整性
*   **盲点**：MF-4 仅调用 `client.heartbeat()`。该方法仅验证 ChromaDB 服务/存储引擎可响应，**不验证集合数据的逻辑完整性**。Rebuild 过程中断可能导致索引文件完整但元数据损坏，heartbeat 通过但查询返回空或错误结果。
*   **修复建议**：增加数据级校验：
    1.  记录 Rebuild 前的文档总数/ID 列表哈希。
    2.  Recovery 时除 heartbeat 外，执行 `collection.count()` 或抽样 `get(ids=...)` 验证。
    3.  若校验失败，强制走 `old → dst` 回滚路径。

### 🟠 [高危] Worker OOM 时 Job Memory Limit 触发的行为未定义
*   **盲点**：当 Worker 触及 8GB Commit Limit 时，Windows 会终止进程。但方案未说明如何区分 "正常退出"、"业务错误退出" 和 "Job OOM Kill"。`GetExitCodeProcess` 对于被 Job 杀死的进程通常返回 `STATUS_COMMITMENT_LIMIT (0xC000012E)` 或类似 NTSTATUS，但 Python `subprocess.returncode` 可能将其转换为负数或截断值。SF-2 定义的退出码协议可能与系统级 OOM 码冲突。
*   **修复建议**：
    1.  显式处理 `returncode < 0` 或特定 NTSTATUS 映射。
    2.  在 GUI 侧捕获 `JOB_OBJECT_MSG_ABNORMAL_EXIT_PROCESS` 通知（需 IOCP），而非仅依赖退出码。
    3.  SF-2 退出码协议补充：`-1` = Job OOM Kill, `-2` = 其他系统终止。

### 🟡 [中危] 状态文件并发写入无锁保护
*   **盲点**：`.rebuild_state` 的读写未加文件锁。虽然设计上单实例，但若用户误启动多个 GUI 实例，或杀毒软件扫描期间写入，可能导致 JSON 截断/损坏，使 Recovery 解析失败进入 "无法恢复" 分支。
*   **修复建议**：写入时使用临时文件 + `MoveFileExW` 原子替换状态文件本身；读取时容忍 JSON 解析失败并视为 "未知状态" 触发安全回滚。

### 🟡 [中危] 心跳线程 GIL 竞争未量化验证
*   **盲点**：残余风险提到 "PyTorch C++ 后端释放 GIL"，但未验证 BGE 模型的 tokenizer/preprocessing 阶段。这些阶段通常是纯 Python 且 CPU 密集，可能持有 GIL 数秒，导致 30s 心跳超时误报。
*   **修复建议**：心跳超时阈值应可配置且默认放宽至 90s；或在 Worker 侧心跳线程使用独立进程而非线程。

---

## Q3 最终验证（风险评估）

### 综合评估
V4 方案正确识别了 V3 的核心问题并给出了理论正确的修正方向，但在 **Windows API 底层实现细节** 上存在致命误解（线程句柄 vs 进程句柄、目录原子性假设）。这些不是边缘案例，而是主路径上的阻断性陷在当前状态下实施，将导致：
1.  Worker 无法启动（MF-2 句柄错误）
2.  数据交换中途崩溃后无法可靠恢复（MF-1 非原子+状态时序）
3.  跨环境部署时结构体断言失败（MF-3 硬编码尺寸）

### 残余风险评估
| 风险项 | V4 评级 | 审计重评 | 理由 |
|--------|---------|----------|------|
| Worker GIL 影响心跳 | 低 | **中** | BGE preprocessing 阶段 GIL 持有未实测 |
| ChromaDB 版本兼容 | 中 | 中 | 维持原判，需冒烟测试 |
| Job OOM 识别 | 未提及 | **高** | 退出码协议与系统码冲突 |
| 目录交换原子性 | 已修复 | **未修复** | 三步法本质非原子，状态机补偿不足 |

### 🔴 最终结论：REJECTED

**必须修正项（阻塞实施，Must-Fix Round 4）**：
1.  **[MF-R4-1]** 重写进程创建逻辑：弃用 `subprocess`，使用 `CreateProcessW` + `PROCESS_INFORMATION.hThread` 实现真正的零窗口 Resume。
2.  **[MF-R4-2]** 重构原子交换状态机：状态文件先于任何文件操作 fsync 落盘；回滚逻辑基于状态而非运行时文件系统探测；移除无效的 `MOVEFILE_REPLACE_EXISTING`。
3.  **[MF-R4-3]** 修正 Job Object 结构体：删除未经证实的 Reserved 字段，改用动态 sizeof 校验 + QueryInformationJobObject 双重验证。
4.  **[MF-R4-4]** 增加 Job Object 句柄确定性释放机制。
5.  **[MF-R4-5]** 增强 Recovery 数据校验：heartbeat + count/抽样验证，替代单一 heartbeat。
6.  **[MF-R4-6]** 完善 OOM 退出码处理：区分业务退出与 Job Kill，补充 NTSTATUS 映射。

**建议优化项（不阻塞但强烈建议）**：
-   状态文件写入采用临时文件+原子替换模式
-   心跳超时阈值参数化，默认 ≥90s
-   增加 Windows API 集成测试（非 Mock），至少在 CI 中跑一次真实 CreateProcessW + Job Assign 流程
-   考虑使用 `Transaction Manager (KTM/TxF)` 实现真正的目录级事务（虽已废弃但仍可用），或接受三步法+状态机补偿的非完美原子性并在文档中明确声明

**下一步行动**：请针对上述 6 个 Must-Fix 项修订方案至 V5，附带每个修正点的单元测试/集成测试代码片段，重新提交审计。