我是量化交易系统架构师与技术审计专家。针对 **DOER 方案：GUI 虚拟内存 68.83 GB 根因诊断与修复（V3）**，我已执行千问三问审计。

本方案涉及量化交易系统的核心基础设施（GUI Server），虽然 Rebuild 操作本身不直接执行下单，但 GUI Server 的稳定性直接影响交易员对账户状态、风控告警的实时监控。**任何导致 GUI 卡死、崩溃或数据不一致的缺陷，在实盘环境中均视为高危风险。**

以下是完整审计报告：

---

### Q1 方案审查（找新工程风险）

**1. [致命] M4 原子切换逻辑存在 Windows API 误用，可能导致数据丢失**
*   **严重度：** 🔴 致命
*   **问题描述：** 方案中 `_atomic_replace` 使用 `MoveFileExW` 并传入 `MOVEFILE_REPLACE_EXISTING (0x1)` 试图将目录 `src` 替换为 `dst`。
    *   **事实核查：** Windows API `MoveFileExW` 的 `MOVEFILE_REPLACE_EXISTING` 标志**仅对文件有效，对目录无效**。如果目标 `dst` 是一个已存在的非空目录，该调用将直接返回错误码 `ERROR_ACCESS_DENIED` 或 `ERROR_ALREADY_EXISTS`，导致 Swap 失败。
    *   **后果：** 状态机写入 `SWAP_IN_PROGRESS` 后，API 调用失败，代码若未严格检查返回值（方案代码未展示返回值检查），系统将处于“假完成”或“真崩溃”状态。重启后 Recovery 逻辑只能清理 tmp，无法恢复生产数据，导致 ChromaDB 索引丢失。
*   **修复建议：**
    1.  **禁止**直接使用 `MoveFileExW` 替换目录。
    2.  采用“双阶段重命名”策略：
        *   Step A: `MoveFileExW(dst, dst.old)` (若 dst 存在)
        *   Step B: `MoveFileExW(src, dst)` (此时 dst 路径必须不存在)
        *   Step C: `RemoveDirectory(dst.old)` (异步或后台清理)
    3.  **必须**检查 `MoveFileExW` 返回值，非零才表示成功；失败时立即调用 `GetLastError()` 并抛出异常，触发状态机回滚或告警。

**2. [高危] M1 Job Object 内存限制存在“启动窗口期”逃逸风险**
*   **严重度：** 🟠 高危
*   **问题描述：** 方案采用 `Popen` -> `CreateJobObject` -> `AssignProcessToJobObject` 的顺序。在 `Popen` 创建进程到 `AssignProcess` 生效之间，存在毫秒级时间窗口。若 Worker 启动脚本包含 `import torch` 等重型加载，可能在此窗口内申请超过 8GB Commit，导致主进程被 OS 终止或系统交换分区爆满。
*   **修复建议：**
    1.  使用 `CREATE_SUSPENDED (0x00000004)` 标志创建子进程。
    2.  在进程挂起状态下完成 Job Object 创建、配置限额、分配进程。
    3.  调用 `ResumeThread` 恢复进程执行。
    4.  确保“零窗口期”限制生效。

**3. [高危] M1 结构体定义缺失对齐与完整性校验**
*   **严重度：** 🟠 高危
*   **问题描述：** `JOBOBJECT_EXTENDED_LIMIT_INFORMATION` 是敏感的内核结构体。方案中的 ctypes 定义省略了 `Reserved1`, `Reserved2` 等字段，且未显式指定 `_pack_`。Windows x64 下该结构体有严格的对齐要求，字段错位会导致 `JobMemoryLimit` 写入错误的内存偏移，限制静默失效。
*   **修复建议：**
    1.  严格按照 Microsoft 官方文档补全所有保留字段。
    2.  添加 `_pack_ = 8` (x64) 或使用 `ctypes.Structure` 的标准对齐验证。
    3.  **强制自检：** 启动后不仅 assert Limit 值，还应 assert `sizeof(info) == 144` (x64 标准大小)，防止结构体漂移。

---

### Q2 盲点检测（发现遗漏）

**1. [高危] Crash Recovery 逻辑过于激进，缺乏数据完整校验**
*   **严重度：** 🟠 高危
*   **盲点：** `_check_rebuild_state` 检测到 `SWAP_IN_PROGRESS` 时，直接 `shutil.rmtree` 清理所有 `.tmp` 目录。
*   **场景：** 若 Swap 在 Step B (`src->dst`) 成功后、Step C (清理 old) 或写 `COMPLETED` 前崩溃，此时 `dst` 已是新数据，但状态仍为 `IN_PROGRESS`。Recovery 会误删可能残留的临时文件（虽无害），但更严重的是**没有验证当前 `dst` 的 ChromaDB 是否可打开**。若 `dst` 损坏，系统启动后将无法提供服务且无备份可用。
*   **修复建议：**
    1.  Recovery 时必须尝试 `chromadb.PersistentClient(path=dst).heartbeat()` 验证数据完整性。
    2.  若 `dst` 损坏且 `dst.old` 存在，自动执行回滚 (`dst.old` -> `dst`)。
    3.  仅当 `dst` 验证通过，才标记为 `COMPLETED` 并清理残留。

**2. [中危] IPC 心跳机制缺乏单调时钟保护**
*   **严重度：** 🟡 中危
*   **盲点：** 心跳判断使用 `time.time()`。Windows 系统时间可能因 NTP 同步、用户手动调整而发生跳变。若时间向后跳变，`now - _last_heartbeat < timeout` 可能永远为 True，导致主进程误判 Worker 存活；若向前跳变，则误杀正常 Worker。
*   **修复建议：** 统一使用 `time.monotonic()` 进行所有超时和间隔计算。

**3. [中危] Worker 异常退出码未映射到业务语义**
*   **严重度：** 🟡 中危
*   **盲点：** 方案仅关注 Worker “退出”这一事件，但未区分退出原因。OOM Killed、Python 语法错误、BGE 模型加载失败、正常完成，在主进程看来可能都是 `process.wait() != 0`。GUI 端无法向用户展示精准错误信息。
*   **修复建议：**
    1.  定义 Worker 退出码协议（如 0=成功, 1=业务错误, 2=OOM, 3=初始化失败）。
    2.  主进程捕获 `JOB_OBJECT_MSG_EXIT_PROCESS` 或轮询退出码，结合 stderr 最后几行日志，生成结构化错误响应返回给前端。

**4. [低危] 进度节流与心跳线程的 GIL 竞争**
*   **严重度：** 🟢 低危
*   **盲点：** Worker 在向量化密集计算时持有 GIL。心跳线程和进度上报线程可能长时间得不到调度，导致心跳超时或进度卡顿。
*   **修复建议：** 确保 BGE/PyTorch 推理释放 GIL（通常 C++ 后端会释放）。若使用纯 Python 预处理，需在循环中显式 `time.sleep(0)` 让出 GIL，或将心跳/进度上报改为独立子进程（过度设计，优先验证 GIL 释放情况）。

---

### Q3 最终验证（风险评估）

#### 综合评估
V3 方案正确识别了 V2 的核心问题（WorkingSet vs Commit, Fallback 隐患），架构方向（子进程隔离 + Job Object + 原子切换）是正确的。但是，**M4 的目录替换实现存在致命的 Windows API 认知错误**，且 M1 的进程创建存在安全窗口期。这两个问题在实盘环境下足以导致数据丢失或系统不可用。

#### 审计结论：🚫 **拒绝 (Rejected)**

> **理由：** 存在 1 个致命缺陷（目录原子替换逻辑错误）和 1 个高危缺陷（Job Object 逃逸窗口）。必须在修正后重新提交 V4 审计。

#### 必须修正项（Must-Fix，阻塞实施）

| # | 类别 | 修正要求 | 验收标准 |
| :--- | :--- | :--- | :--- |
| MF-1 | M4 原子切换 | 重写 `_atomic_replace`：禁用 `REPLACE_EXISTING` 替换目录；改用“Rename dst→old, Rename src→dst”两步法；**必须检查 API 返回值**。 | 单元测试覆盖：dst 存在/不存在、src 为空/非空、API 失败模拟。 |
| MF-2 | M1 进程创建 | 使用 `CREATE_SUSPENDED` 创建 Worker，绑定 Job Object 后再 `ResumeThread`。 | 压力测试：Worker 启动瞬间申请 16GB 内存，验证是被立即终止而非逃逸。 |
| MF-3 | M1 结构体 | 补全 `JOBOBJECT_EXTENDED_LIMIT_INFORMATION` 所有字段，添加 `_pack_` 和 `sizeof` 断言。 | 在 x64 Python 3.10/3.11/3.12 上 `sizeof` 均为 144。 |
| MF-4 | Recovery | 增加 ChromaDB 完整性校验 + `dst.old` 自动回滚机制。 | 故障注入测试：Swap 中途断电，重启后数据可用（新数据或旧数据）。 |

#### 建议优化项（Should-Fix，不阻塞但强烈建议）

| # | 类别 | 优化建议 |
| :--- | :--- | :--- |
| SF-1 | IPC | 所有超时/心跳计时改用 `time.monotonic()`。 |
| SF-2 | 可观测性 | 定义 Worker 退出码协议，GUI 展示精准错误原因。 |
| SF-3 | 安全 | Worker 脚本路径校验增加哈希白名单，防止供应链篡改。 |
| SF-4 | 测试 | 补充 Windows API 调用的 Mock 测试，避免依赖真实环境才能发现参数错误。 |

---

**审计员备注：**
请特别注意 Windows 下文件系统操作的原子性与 Linux 的差异。Linux 的 `rename()` 对目录是原子的且支持替换，但 Windows `MoveFileExW` 行为完全不同。建议在 V4 中附带针对 Windows API 行为的引用链接或实测截图作为佐证。

**下一步行动：** 请根据 Must-Fix 项修正方案，提交 **V4 版本** 进行复审。在 V4 获批前，**严禁**在生产或类生产环境部署 V3。