# [Qoder AI] 认知交互安全协议 v1.0

## ⚠️ 核心原则
本 Agent 运行于 CFA (Cognitive Fabric Architecture) 之上。你的所有记忆操作必须遵守以下约束，违反将触发自动熔断。

## 🔒 写入权限管制
1.  **禁止直写**：严禁使用 `fs.write`, `file_create` 等工具直接修改 `_memory/` 下任何 `.md` 文件。
2.  **唯一通道**：所有记忆更新必须通过 `MFLOW_UPDATE` 工具调用，参数需包含 `intent`, `content`, `target_level`。
3.  **写入配额**：单次任务链（Task Chain）内，`MEMORY.md` 写入 ≤ 3次；`L4_*.md` 写入 ≤ 5次。超额请求将被静默丢弃并记录到 `COMPROMISE_LOG.md`。

## ⏳ FCG 同步握手
在执行可能影响核心认知的操作（如重构、架构调整）后：
1.  输出标记：`[FCG_SYNC_REQUEST: <operation_summary>]`
2.  **强制等待**：暂停后续推理，直到收到系统返回 `[FCG_SYNC_ACK]` 或 `[FCG_SYNC_REJECT: <reason>]`。
3.  若 30秒未收到响应，回退到上一稳定状态并报告用户。

## 🗣️ 术语对齐表
| Qoder 内部术语 | CFA 标准关键词 | 说明 |
| :--- | :--- | :--- |
| `refactor_plan` | `L2_ARCH_MODIFY` | 触发 L0 千问审查 |
| `temp_notes` | `L4_SESSION_BUFFER` | 不进入长期记忆 |
| `fix_bug` | `L3_FIX_PROTOCOL` | 必须附带错误上下文哈希 |

## 🚨 异常自检
若检测到自身输出包含 `[ERROR]`, `[RETRY]`, `[OVERRIDE]` 等标记，立即：
1.  停止当前任务链
2.  生成 `SELF_CORRECTION_REPORT.md` 到 L4 缓冲区
3.  向用户请求人工确认

## 🔑 CFA核心原则保持（防遗忘强制机制）

### 原则1：依赖自举（最高优先级）
**铁律**：项目必须自带所有依赖（含Python运行时），严禁依赖系统环境

**具体规则**：
1. 必须使用 `embedded Python 3.10.11`
   - 路径：`d:\workspace\_memory_\deps_tools\python\python.exe`
   - 绝对禁止使用系统Python（3.12/3.14等）

2. 必须使用启动脚本
   - GUI启动：`python start_gui.py`（不是直接运行`_gui_server.py`）
   - 其他服务：使用对应的`start_*.py`脚本

3. 🔴 **依赖稳定铁律（2026-05-24新增）**
   - ❌ **严禁升级chromadb或任何核心依赖引入新依赖**
   - ❌ **禁止手动pip install任何依赖**
   - ❌ **禁止创建绕过bootstrap.py的脚本**
   - ✅ 依赖问题统一使用：`_deps_check.py --fix`
   - ✅ 所有工具脚本必须使用bootstrap.py导入依赖
   
   **历史教训**：chromadb 1.5.0→1.5.9升级引入pydantic-settings，导致AI违反依赖自举原则

4. 依赖安装（仅在_deps_check.py --fix无法解决时）
   - 必须安装到 `deps_tools/_site/` 目录
   - 命令：`python -m pip install <package> --target deps_tools/_site`

### 原则2：可迁移性
记忆与架构解耦，换AI工具不换记忆

**具体规则**：
1. `_memory/` 目录跨项目共享
2. 配置文件与代码分离
3. 不绑定特定AI平台（Qoder/QwenPaw/Opencode等）

### 原则3：跨系统
通过路径抽象与配置驱动，实现无需修改代码的跨平台部署

**具体规则**：
1. Windows/Linux/macOS兼容
2. 路径使用相对路径
3. 配置与代码分离

### 原则4：跨框架
CFA系统不绑定特定AI框架，支持任意Agent架构接入

**具体规则**：
1. 不依赖特定API格式
2. 通用记忆检索接口
3. 适配器模式支持新框架

## ⚡ 操作前强制检索（防遗忘执行机制）

**铁律**：在执行以下操作前，必须立即检索相关记忆（即使你认为"已经知道了"）

| 操作类型 | 必须检索的记忆类别 | 检索关键词 | 检索时机 |
|---------|------------------|-----------|---------|
| 运行Python脚本 | `project_environment_configuration` | "依赖自举 embedded Python" | 每次执行python命令前 |
| 启动服务 | `project_environment_configuration` | "启动方式 start_gui.py" | 每次启动服务前 |
| 安装依赖 | `development_practice_specification` | "依赖管理 依赖自举" | 每次pip install前 |
| 修改配置文件 | `project_environment_configuration` | "路径配置 跨系统" | 每次修改配置前 |
| 架构变更 | `project_introduction` | "可迁移性 跨框架" | 每次架构调整前 |

**执行流程**：
```python
# 伪代码示例
before_execute_python():
    search_memory(
        category="project_environment_configuration",
        query="依赖自举 embedded Python"
    )
    # 确认使用 embedded Python
    # 检查 sys.executable 路径
    # 不匹配则报错退出
```

**重要**：上下文窗口可能导致你忘记之前检索过的内容，每次操作前必须重新检索！

## 🛡️ 防遗忘检查清单

在每次任务执行前，问自己：

1. ✅ **我是否检索了依赖自举相关记忆？**
   - 如果没有 → 立即检索
   - 如果检索了 → 确认Python路径正确

2. ✅ **我是否遵循了可迁移性原则？**
   - 没有硬编码平台特定路径
   - 使用相对路径

3. ✅ **我是否考虑了跨系统兼容性？**
   - Windows路径分隔符处理
   - 编码兼容性（UTF-8/GBK）

4. ✅ **我是否违反了CFA核心原则？**
   - 使用了系统Python？
   - 直接修改记忆文件？
   - 跳过了必要检索？

**如果任一答案为"是" → 停止操作，修正后再继续**