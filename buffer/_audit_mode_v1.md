我是量化交易系统架构师与技术审计专家。针对《模式持久化与裸奔防御修复方案》，我已执行千问三问审计。该方案涉及交易核心安全状态机（Wild/MG模式），属于**最高风险等级**变更，必须确保零缺陷。

以下是审计报告：

---

### Q1 方案审查（找新工程风险）

**审查重点**：架构一致性、运行时防御层耦合度、启动时序安全性。

| 严重度 | 风险点 | 详细描述 | 修复建议 |
| :--- | :--- | :--- | :--- |
| 🔴 **Critical** | **修改2引入致命异常兜底逻辑** | 方案中 `except Exception: state[mode] = UNPROTECTED` 是**绝对禁止**的。若 `_wild_architect` 导入失败、初始化报错或文件锁冲突，AI 将静默进入裸奔模式且无告警。这比“读文件”更危险，因为读文件至少是确定性的，而运行时检查失败变成了隐式降级。 | **必须改为 Fail-Closed**：<br>1. 捕获异常后 `state[mode] = "ERROR_BLOCKED"` 或直接抛出异常阻断 AI 启动。<br>2. 记录 CRITICAL 级别日志。<br>3. 绝不允许在安全组件初始化失败时默认赋予 UNPROTECTED 权限。 |
| 🟠 **High** | **修改2的性能与副作用风险** | `_build_session_context` 可能在高频或非关键路径被调用。每次调用都 `sys.path.insert` + `import` + `WildArchitect()` 实例化，可能导致：<br>1. 启动延迟增加（IO/解析开销）。<br>2. 重复初始化触发不必要的硬件/API自检。<br>3. 循环导入风险。 | 1. 将 `WildArchitect` 改为模块级单例或缓存检查结果。<br>2. 移除函数内的 `sys.path.insert`，应在入口统一处理。<br>3. 确认 `check_execution_mode()` 是否为纯内存读取，若含IO需加缓存。 |
| 🟡 **Medium** | **修改1移除迁移门的幂等性验证** | 移除 `_migrated` 标记后，`startup_event` 每次启动都会执行修复逻辑。需确认修复操作（如写配置、发信号）是否严格幂等。若修复过程包含非原子写入，频繁重启可能导致配置文件损坏。 | 1. 审查修复逻辑内部是否有“先读后写”竞态。<br>2. 确保配置写入使用原子操作（write-to-temp + rename）。<br>3. 增加修复操作的日志去重或计数监控。 |
| 🟢 **Low** | **涟漪三跳假设未验证** | “旧的 migration 标记不再需要”是假设。若存在旧版本客户端或外部工具依赖该标记判断版本兼容性，移除可能导致生态断裂。 | 全局搜索 `_config_version` 和 `_migrated` 引用，确认无外部依赖后再移除。建议保留标记但设为 deprecated，而非直接删除代码。 |

---

### Q2 盲点检测（发现遗漏）

**检测重点**：并发边界、异常关闭场景、可观测性缺失。

| 严重度 | 盲点 | 详细描述 | 补充要求 |
| :--- | :--- | :--- | :--- |
| 🔴 **Critical** | **SIGTERM/Ctrl+C 状态丢失未解决** | 根因层2提到“异常关闭可能丢状态”，但**修复方案完全未覆盖此点**。仅靠启动时修复是“事后补救”，无法防止两次启动之间的窗口期内，其他进程/脚本读到错误状态。 | **必须补充关闭钩子**：<br>1. 注册 `atexit` / `signal.signal(SIGTERM)` 处理器。<br>2. 在退出前强制调用 `config_architect_mode()` 持久化当前运行时状态。<br>3. 增加启动时的“脏关闭检测”（如 PID lockfile），若检测到脏关闭，强制全量校验而非仅检查双关。 |
| 🟠 **High** | **运行时与持久化的最终一致性窗口** | 修改2让 session_context 读运行时，修改1让 startup_event 修配置。两者之间存在时间差：AI 已启动并读到运行时安全状态，但配置文件仍是 UNPROTECTED。此时若发生崩溃重启，又回到裸奔状态。 | 1. `startup_event` 修复配置后，必须**同步刷新运行时内存状态**，确保后续 `check_execution_mode()` 返回的是修复后的值。<br>2. 或者在 `check_execution_mode()` 内部实现“读运行时+校验配置”双重检查，发现不一致时主动触发修复。 |
| 🟠 **High** | **缺乏安全状态变更审计日志** | 方案未提及任何日志增强。当 AI 从 UNPROTECTED 被自动修复为 MG 时，若无明确日志，运维无法区分“正常启动”与“安全防御触发”。 | 1. 所有自动修复操作必须记录 `[SECURITY_AUTO_REPAIR]` 标签日志。<br>2. session_context 读取到的模式状态应打印 DEBUG 日志，便于追溯 AI 决策依据。<br>3. 增加 metrics 计数器：`safety_mode_auto_repair_count`。 |
| 🟡 **Medium** | **多进程/多线程竞争条件** | 若 GUI Server 与 AI Agent 同时启动，`_wild_architect` 的文件读写可能发生竞争。特别是修改2中每次调用都实例化，加剧了文件锁争用。 | 1. 确认 `_wild_architect` 使用了文件锁（fcntl/msvcrt）。<br>2. 考虑使用共享内存或 IPC 传递安全状态，而非每次都走文件系统。 |

---

### Q3 最终验证（风险评估与建议）

#### 综合评估
*   **可行性**：✅ 高。技术路径正确，从“信任文件”转向“信任运行时”是安全架构的正向演进。
*   **完整性**：❌ **不足**。缺少对“异常关闭”的闭环处理，且异常兜底逻辑存在致命设计缺陷。
*   **安全性**：⚠️ **有条件通过**。当前版本的 `except -> UNPROTECTED` 是不可接受的安全漏洞。

#### 审计结论：🟡 **修正后批准 (Conditional Approval)**

**必须完成以下修正方可合并：**

1.  **【阻断项】重写修改2的异常处理**：
    ```python
    # ❌ 禁止
    except Exception:
        state[mode] = UNPROTECTED
    
    # ✅ 必须
    except Exception as e:
        logger.critical(f"[SECURITY] WildArchitect init failed: {e}. Blocking AI startup.")
        state[mode] = "SAFETY_LOCKDOWN"  # 或 raise RuntimeError
        # 可选：发送告警通知
    ```

2.  **【阻断项】补充异常关闭持久化机制**：
    在 `_gui_server.py` 中添加退出钩子，确保 SIGTERM/Ctrl+C 时保存状态。这是解决根因层2的必要条件，不能仅靠启动时修复。

3.  **【重要项】优化修改2的性能与初始化**：
    *   移除函数内 `sys.path.insert`。
    *   实现 `WildArchitect` 单例或结果缓存（TTL=0，进程生命周期内有效即可）。
    *   验证 `check_execution_mode()` 无副作用。

4.  **【重要项】增加可观测性**：
    *   自动修复操作必须有显式日志。
    *   增加安全状态相关的 metrics。

5.  **【建议项】保守处理迁移标记**：
    不要物理删除 `_migrated` 相关代码，改为 `if not _migrated: logger.warning("Legacy migration flag detected, ignoring.")`，保持向后兼容观察期。

#### 最终签字意见
> 该方案方向正确，解决了“配置与运行时状态分裂”的核心问题。但**异常兜底逻辑违反安全设计第一原则（Fail-Safe）**，且**未闭环异常关闭场景**。请按上述【阻断项】修正后重新提交验证。在修正完成前，**严禁上线**。

---
*审计人：量化系统架构师 & 技术审计专家*
*审计时间：2026-06-19 17:13 CST*