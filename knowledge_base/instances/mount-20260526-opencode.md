# AI实例挂载记录

**AI标识**: Opencode
**挂载时间**: 2026-05-26
**挂载类型**: 首次挂载
**协议版本**: Phase 0→3 标准协议
**工作目录**: `D:\workspace\RTS-reference\rts-monitor`
**记忆库位置**: `D:\workspace\_memory_\`

---

## Phase 0 容错检查

- [x] 快速检查: `_startup_check.py --quick` — 4/4 通过
- [x] 完整检查: `_startup_check.py --full` — 16/16 通过 (100%)

**输出**:
```
[OK] MEMORY.md - 长期记忆
[OK] AGENTS.md - 中央规则
[OK] CHEATSHEET.md - 必记速查
[OK] memory/TASK.md - 任务状态
...
[OK] chromadb 导入成功 (版本 1.5.0)
[OK] 所有检查项通过，无需修复
```

**问题**: 系统 Python (GBK 编码) 执行脚本时报 `UnicodeEncodeError`
**解决方案**: 使用 embedded Python `deps_tools/python/python.exe` + `$env:PYTHONIOENCODING="utf-8"`

---

## Phase 0.5 CFA 认知灌输

- [x] 读取 `CFA_COGNITION.md` (246行)
- [x] 建立核心认知:
  - CFA 是认知操作系统，不是纯记忆库
  - 包含: 向量检索引擎 / 关联索引 / 闸门机制 / FCG 循环 / 千问三问 / 热缓存 / 记忆分层
  - 4级检索体系 (L0-L3)
  - 7闸门安全机制 (G1-G7)
  - 四大铁律: 依赖自举 / 可迁移性 / 跨系统 / 跨框架

---

## Phase 1 Bootstrap

- [x] 读取 `CHEATSHEET.md` — L0_CHECK 标记确认
- [x] 读取 `memory/TASK.md` — 任务状态恢复
- [x] 确认 embedded Python: `deps_tools/python/python.exe` 3.10.11

---

## Phase 2 项目上下文加载

- [x] 读取 `AGENTS.md` (88行) — 分层加载入口
- [x] 读取 `_cache/HOT_CACHE.md` (389行) — 热缓存/禁忌速查/检索链路
- [x] 确认分层体系: AGENTS_L0/L1/L2/L3 物理隔离
- [x] 加载项目信息: RTS Reference 项目上下文

---

## Phase 3 语义检索测试

- [x] 命令: `_qvec.py "CFA 挂载 启动协议" --ripple --json`
- **结果**:
  - 耗时: 3.0秒
  - 返回: 5条结果 (score 1.0)
  - 来源: _user_preference, import:experiences, import:guides, import:rules
- **向量库**: 85.0MB, ChromaDB 1.5.0, ONNX 默认模式

---

## 挂载验证结果

| 组件 | 状态 | 详情 |
|------|------|------|
| 核心文件 | ✅ 完整 | MEMORY.md/AGENTS.md/CHEATSHEET.md/TASK.md 均存在 |
| 依赖环境 | ✅ 正常 | embedded Python 3.10.11, chromadb 1.5.0 |
| 缓存系统 | ✅ 就绪 | HOT_CACHE/KEYWORD_INDEX/ASSOCIATIVE_INDEX |
| 向量库 | ✅ 可用 | 85.0MB, 检索正常 (5条, score 1.0) |
| 闸门系统 | ✅ 加载 | G1-G7 机制就绪 |
| 记忆分层 | ✅ 正确 | L0/L1/L2/L3 物理隔离 (启动 171 行) |
| 分层入口 | ✅ 正确 | AGENTS.md 仅 88 行，指向 cfamonitor.py --auto |

---

## 认知框架建立

### CFA 核心认知
- CFA = Consciousness Flow Architecture (意识流操作系统)
- 分层加载 (物理隔离多文件) ≠ 分级 (单文件标记)
- 启动加载总量: 171 行 (L0+L1)，而非原版 1265 行

### 记忆映射规则
- 新信息出现即记录，先写再回答
- CHEATSHEET.md 定义了自动分流写入规则

---

## 挂载耗时

| 阶段 | 耗时 |
|------|------|
| Phase 0 (容错检查) | ~5s |
| Phase 0.5 (认知灌输) | ~8s |
| Phase 1 (Bootstrap) | ~3s |
| Phase 2 (项目上下文) | ~5s |
| Phase 3 (语义检索) | ~3s |
| **总计** | **~24s** |

---

## 备注

1. **CFA 系统已成功挂载**: 所有启动协议阶段 (Phase 0 → Phase 0.5 → Phase 1 → Phase 2 → Phase 3) 已完成
2. **系统状态**: 处于"可以行动"状态，可正常接受任务
3. **编码注意事项**: Windows PowerShell 需设置 `$env:PYTHONIOENCODING="utf-8"` 并使用 embedded Python
4. **当前项目**: RTS Reference (`D:\workspace\RTS-reference\rts-monitor`)，有 P0/P1 待办任务

---

**挂载记录状态**: ✅ 已完成
**归档时间**: 2026-05-26
**归档位置**: `knowledge_base/instances/mount-20260526-opencode.md`
