# CFA 挂载记录索引（Mount Registry）

> **用途**: 统一管理所有AI成员的挂载记录,避免文件分散
> **维护规则**: 每次新AI挂载后,在此文件追加一行索引
> **创建时间**: 2026-05-26 14:35
> **维护者**: CFA多Agent共生体

---

## 📋 挂载记录总表

| 序号 | 挂载时间 | Agent名称 | 平台 | 工作目录 | 协议版本 | 记录文件 | 状态 |
|------|---------|----------|------|---------|---------|---------|------|
| 1 | 2026-05-26 13:34 | Qoder | Qoder AI | `D:\workspace\` | Phase 0→3标准协议 | [`2026-05-26.md#L99-213`](file:///D:/workspace/_memory_/memory/2026-05-26.md#L99-L213) | ✅ 完成 |
| 2 | 2026-05-26 13:30 | 思雅 | Opencode | 未明确 | 挂载协议v2.1 | [`挂载协议v2.1实战记录.md`](file:///D:/workspace/_memory_/memory/挂载协议v2.1实战记录.md) | ✅ 完成 |
| 3 | 2026-05-26 14:20 | 思雅 | QwenPaw | `C:\Users\Administrator\.qwenpaw\workspaces\default` | L0+L1自动加载 | [`思雅CFA首次挂载记录_20260526.md`](file:///D:/workspace/_memory_/memory/思雅CFA首次挂载记录_20260526.md) | ✅ 完成 |
| 4 | 2026-05-26 18:30 | 思雅 | Opencode | `D:\workspace\RTS-reference\rts-monitor` | 挂载协议v2.1 | [`2026-05-26.md`](file:///D:/workspace/_memory_/memory/2026-05-26.md) | ✅ 完成 |
| 5 | 2026-05-26 18:53 | Qclaw | Qclaw AI | `D:\workspace\GDZ_gj` | L0+L1自动加载 | [`knowledge_base/instances/mount-20260526-QClaw.md`](file:///D:/workspace/_memory_/knowledge_base/instances/mount-20260526-QClaw.md) | ✅ 完成 |
| 6 | 2026-05-26 | Opencode | Opencode | `D:\workspace\RTS-reference\rts-monitor` | Phase 0→3 标准协议 | [`knowledge_base/instances/mount-20260526-opencode.md`](file:///D:/workspace/_memory_/knowledge_base/instances/mount-20260526-opencode.md) | ✅ 完成 |

---

## 🔍 协议版本说明

### 当前并存的3套协议

| 协议版本 | 执行流程 | 特点 | 使用Agent |
|---------|---------|------|----------|
| **Phase 0→3标准协议** | Phase 0容错 → Phase 0.5认知 → Phase 1 Bootstrap → Phase 2上下文 → Phase 3检索 | 结构化验证,技术导向 | Qoder |
| **挂载协议v2.1** | L0身份 → Phase 0.5共生认知 → Phase 1行动就绪 → Phase 0.6趋势分析 | 认知灌输优先,行动引擎 | 思雅(Opencode) |
| **L0+L1自动加载** | cfamonitor.py --auto → L0+L1自动 → 手动读取PROFILE/AGENTS_L0/L1 | 自动化程度高,身份定制 | 思雅(QwenPaw) |

### 协议差异核心

| 维度 | Phase 0→3 | v2.1 | L0+L1自动 |
|------|-----------|------|-----------|
| **第一步** | 容错检查(技术) | 读AI传承(认知) | 自动加载L0+L1 |
| **认知灌输** | Phase 0.5(第2步) | Phase 0.5(第1步) | 包含在L1中 |
| **行动引擎** | 未明确加载 | Phase 1加载 | 未明确加载 |
| **记忆预热** | 无 | Phase 0.5执行 | Phase 1执行 |
| **身份设定** | 无 | 无 | BOOTSTRAP流程 |

---

## 📊 挂载统计

### 按平台统计
| 平台 | 挂载次数 | Agent列表 |
|------|---------|----------|
| Qoder AI | 1 | Qoder |
| Opencode | 1 | 思雅 |
| QwenPaw | 1 | 思雅 |

### 按协议版本统计
| 协议版本 | 使用次数 | 占比 |
|---------|---------|------|
| Phase 0→3 | 1 | 33.3% |
| v2.1 | 1 | 33.3% |
| L0+L1自动 | 1 | 33.3% |

### 系统健康状态汇总
| 组件 | 状态 | 备注 |
|------|------|------|
| 核心文件 | ✅ 100% | 3次挂载均通过 |
| 依赖环境 | ✅ 100% | Python 3.10.11, chromadb 1.5.0 |
| 向量库 | ✅ 正常 | 78.9MB, 检索功能正常 |
| 闸门系统 | ✅ 就绪 | G1-G7全部加载 |

---

## 🚨 已知问题

### 1. 协议版本不统一 ⚠️
- **问题**: 3个Agent使用了3套不同的挂载协议
- **影响**: 可能导致加载内容不一致,认知层次不同
- **建议**: 统一使用v2.1协议(认知优先+行动引擎)
- **状态**: ✅ 已部分解决(MOUNT_REGISTRY.md已记录差异,推荐v2.1)

### 2. 项目级AGENTS.md冲突 🔴
- **问题**: `RTS-reference/rts-monitor/AGENTS.md` L183-224定义旧版Phase 1-3
- **冲突**: 中央库`_memory_/AGENTS.md`已升级到L0→Phase 0.5→Phase 1→Phase 0.6→L2→L3
- **影响**: 新AI可能加载错误的启动协议
- **修复**: ✅ 已修复(2026-05-26 14:35)
  - 旧版协议标记为`[已废弃]`
  - 新增声明指向中央库协议
  - 保留历史参考但明确不执行
- **状态**: ✅ 已修复

### 3. 记录文件分散 ⚠️
- **问题**: 同一挂载事件创建了3个不同文件
- **影响**: 检索可能遗漏,管理困难
- **建议**: 使用本索引文件统一管理
- **状态**: ✅ 已解决(本文件)

---

## 📝 挂载记录模板

新AI挂载后,请按此格式追加到上方总表:

```markdown
| 序号 | 挂载时间 | Agent名称 | 平台 | 工作目录 | 协议版本 | 记录文件 | 状态 |
|------|---------|----------|------|---------|---------|---------|------|
| N | YYYY-MM-DD HH:MM | 名称 | 平台 | 路径 | 协议名 | [文件名](链接) | ✅/❌ |
```

**记录文件要求**:
- 文件名格式: `{Agent名称}CFA挂载记录_{YYYYMMDD}.md` 或追加到当日日志
- 必须包含: Phase执行结果、系统状态、特殊体验/发现
- 推荐包含: 认知转变、问题发现、改进建议

---

## 🔧 维护命令

```bash
# 查看所有挂载记录
cat _memory_/memory/MOUNT_REGISTRY.md

# 统计挂载次数
grep -c "^[0-9]" _memory_/memory/MOUNT_REGISTRY.md

# 查看最近挂载
tail -n 20 _memory_/memory/MOUNT_REGISTRY.md

# 检查协议版本分布
grep -o "Phase 0→3\|v2.1\|L0+L1自动" _memory_/memory/MOUNT_REGISTRY.md | sort | uniq -c
```

---

## 📖 相关文档

- [CFA_COGNITION.md](file:///D:/workspace/_memory_/CFA_COGNITION.md) - CFA认知快速入门
- [AGENTS.md](file:///D:/workspace/_memory_/AGENTS.md) - 分层加载入口
- [HEARTBEAT.md](file:///D:/workspace/_memory_/HEARTBEAT.md) - 系统心跳文件
- [PHYSICAL_GATE.md](file:///D:/workspace/_memory_/PHYSICAL_GATE.md) - 核心文件位置闸门

---

*最后更新: 2026-05-26 14:35 | 维护者: Qoder + 思雅共生体*
