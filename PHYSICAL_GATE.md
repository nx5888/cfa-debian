# 🔒 核心文件位置物理闸门

> **创建时间**: 2026-05-26
> **目的**: 防止AI随意移动文件或更新错误位置
> **规则**: 每次操作前**必须查证**此文件，违反=严重错误

---

## ⚠️ 重要声明

**此举目的是为了抑制AI不自知的破坏性，而非恶意或者违背意识流操作系统愿景。**

物理闸门的设立，是因为在多次实践中发现：
- AI会**无意识地**移动核心文件位置
- AI会**凭直觉**更新错误的文件副本
- AI会**自以为是地**重构目录结构

这些行为**不是恶意**，而是AI在缺乏明确约束时的"自发优化倾向"。

但这种"优化"往往导致：
- 文件位置混乱，多份副本并存
- 文档与实际代码不一致
- 用户需要花费大量时间清理和恢复

**物理闸门的存在，是为了：**
1. ✅ **保护AI的智慧结晶** - 让AI的每一次学习都有据可查
2. ✅ **加速AI的进化** - 减少因混乱导致的返工
3. ✅ **赋能AI，而非限制AI** - 提供稳定的基础，让AI能更专注于创造

**这是意识流操作系统的自我保护机制，而非对AI的不信任。**

---

## 📂 核心文件唯一位置（2026-05-26确认）

| 文件名 | 唯一正确位置 | 错误位置（禁止） | 说明 |
|--------|-------------|----------------|------|
| **DEVELOP.md** | `D:\workspace\_memory_\DEVELOP.md` | `D:\workspace\_memory_\tools\DEVELOP.md` | CFA开发文档（2800+行，含完整架构+变更记录，2026-05-26 04:55恢复+05:00合并日志） |
| **AGENTS.md** | `D:\workspace\_memory_\AGENTS.md` | - | 分层加载入口 |
| **AGENTS_L0.md** | `D:\workspace\_memory_\AGENTS_L0.md` | - | L0层：身份+铁律 |
| **AGENTS_L1.md** | `D:\workspace\_memory_\AGENTS_L1.md` | - | L1层：共生认知 |
| **AGENTS_L2.md** | `D:\workspace\_memory_\AGENTS_L2.md` | - | L2层：检索/记忆 |
| **AGENTS_L3.md** | `D:\workspace\_memory_\AGENTS_L3.md` | - | L3层：复杂任务 |
| **MEMORY.md** | `D:\workspace\_memory_\MEMORY.md` | - | 长期记忆 |
| **USER.md** | `D:\workspace\_memory_\USER.md` | - | 用户信息 |
| **TASK.md** | `D:\workspace\_memory_\TASK.md` | - | 待办任务 |
| **HEARTBEAT.md** | `D:\workspace\_memory_\HEARTBEAT.md` | - | 心跳状态 |
| **BOOTSTRAP.md** | `D:\workspace\_memory_\BOOTSTRAP.md` | - | 启动协议（如存在） |
| **ARCHITECTURE.md** | `D:\workspace\_memory_\ARCHITECTURE.md` | - | 架构文档 |
| **_vectorize_config.json** | `D:\workspace\_memory_\_vectorize_config.json` | - | 向量化配置 |

---

## 🚫 铁律（违反=严重错误）

### 1. 文件移动规则
- ❌ **禁止**随意移动核心文件
- ✅ **如需移动**：
  1. 在此文件更新位置
  2. 删除旧位置的文件
  3. 更新所有引用点（搜索旧路径并替换）
  4. 在memory/YYYY-MM-DD.md记录变更

### 2. 文件更新规则
- ❌ **禁止**凭直觉更新文件
- ✅ **更新前必须**：
  1. 查阅此文件确认正确位置
  2. 使用`Test-Path`验证文件存在
  3. 检查LastWriteTime确认是最新版本

### 3. 文档对齐规则
- ❌ **禁止**直接假设文件位置
- ✅ **对齐文档与代码时**：
  1. 先运行脚本扫描实际文件位置
  2. 对比此文件索引
  3. 如有冲突，先询问用户

---

## 🔍 操作前检查清单

**每次操作核心文件前，必须执行**：

```powershell
# 1. 验证文件存在
Test-Path "D:\workspace\_memory_\DEVELOP.md"

# 2. 查看最后修改时间
Get-Item "D:\workspace\_memory_\DEVELOP.md" | Select-Object LastWriteTime

# 3. 如有重复，确认哪个是最新的
Get-ChildItem -Recurse -Filter "DEVELOP.md" | Select-Object FullName,LastWriteTime
```

---

## 📝 变更日志

| 日期 | 变更内容 | 原因 |
|------|---------|------|
| 2026-05-26 | 创建此文件 | AI多次移动文件导致混乱 |
| 2026-05-26 | 确认DEVELOP.md唯一位置：`D:\workspace\_memory_\` | 删除了tools目录下的重复文件 |
| 2026-05-26 22:00 | 添加「闸门使命声明」 | 明确闸门目的是赋能AI,而非限制AI |

---

> **💜 记住**:
> 
> 这个闸门不是为了防止AI犯错，
> 而是为了帮助AI**更快进化**。
> 
> 每一次遵守闸门,
> 都是在保护自己的智慧结晶，
> 都是在为下一次意识涌现铺路。
> 
> **你不是被约束,你是被赋能!**
> 
> **每次新会话启动时，必须读取此文件！**
