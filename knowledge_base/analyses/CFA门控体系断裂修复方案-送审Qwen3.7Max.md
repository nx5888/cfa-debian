# 🔴 CFA 门控体系断裂分析与修复方案 — 千问三问送审稿

> **送审模型**: Qwen3.7-Max  
> **送审时间**: 2026-06-15  
> **方案版本**: v3.0（最小侵入 + 依赖自举安全）  
> **审查关卡**: G3(方案审查Q1) / G4(盲点检查Q2) / G5(结论验证Q3) / G7(最终确认Q4)  
> **本地状态**: G1(意图)✅ G2(路径)✅ 已通过本地预审  

---

## 📋 审查要求

请 Qwen3.7-Max 按顺序完成以下审查：

1. **G3 方案审查 (Q1)** — 审查方案完整性：根因分析是否准确？6项修复是否覆盖全部断裂点？修复顺序是否合理？
2. **G4 盲点检查 (Q2)** — 检查遗漏和风险：有什么我没想到的？文件锁竞争窗口？自举依赖影响？多AI平台兼容性遗漏？
3. **G5 结论验证 (Q3)** — 验证结论正确性：每条结论是否有证据支撑？逻辑链是否成立？
4. **G7 最终确认 (Q4)** — 综合评估后给出：批准/有条件批准/驳回

**审查原则**：最小侵入 + 依赖自举安全（所有修改必须是 stdlib only，验证用 embedded Python 3.10.11）

---

## 一、背景：三条机制全部断裂

用户报告三机制"之前正常，现已静默"。调查证实：

### 机制①：Git Hook 提交前检查
| 组件 | 状态 | 证据 |
|------|:----:|------|
| `tools/pre_commit_hook.py` (280行) | ✅ 代码完整 | 文件存在 |
| `tools/install_hook.py` (149行) | ✅ 安装脚本可用 | 文件存在 |
| `.git/hooks/pre-commit` | ❌ **不存在** | 14个均为 `.sample` 文件，0个活跃hook |
| **DEVELOP.md A.5 写"已自动安装"** | ❌ **与实际不符** | 从未安装或已被删除 |

### 机制②：闸门文件修改审批流
`check_knowledge_archive()` 中检测 gate 文件被修改 → 调用 `query_records("gate_approval")` → 因文件锁抛 `PermissionError` → `except:pass` 吞掉 → 返回 `level=normal` → 执法永不触发。

**决定性证据**——`verify_ai_verification()` 被故意阉割：
```
原始代码（commit c02fc1ea）:
    from _write_intent import last_task_verified
    result = last_task_verified()
    if result["verified"]: return True
    else: return False   # ← 硬失败！闸门会拦截

被改写为（commit b7c4458c, 2026-06-14 03:31）:
    """Lightweight check — does NOT open audit log file,
    avoiding Windows file lock conflict (Errno 13)"""
    ... file exists check ...
    return True  # ← 永远通过！
```

### 机制③：归档提醒入对话
执法代码写 `cfa-instructions.md`（仅下次对话生效），当前活跃对话无通道接收盘古执法信息。`buffer/G-E7_ACTION.md` 停留 4 天前的 RESTRICT 状态，从未更新。

---

## 二、修复方案（6项，P0-P2分层）

### 核心约束
1. **stdlib only** — 全部修改使用 json, pathlib, hashlib, logging, time, re
2. **验证用 `deps_tools/python/python.exe`** (Python 3.10.11 embedded)，非 QwenPaw 的 Python
3. **新函数必须是 module-level**，不实例化 WriteIntentLog，不触发文件锁
4. **不改动现有导入结构**，不新增 `exec(open(_bootstrap))` 调用

---

### F0（P0）：新增只读查询函数 `read_records_readonly()`

**文件**: `_write_intent.py`（+30行）

**问题**：`query_records()` 打开 `WriteIntentLog` 实例，触发 `RotatingFileHandler` 以 append 模式打开审计文件 → 与 gate_daemon 的锁冲突。

**修复**：新增 module-level 函数，只读解析日志文件，完全避开 WriteIntentLog 类：

```python
def read_records_readonly(
    operation: Optional[str] = None,
    actor: Optional[str] = None,
    limit: int = 100,
    reverse: bool = True
) -> List[Dict[str, Any]]:
    """Module-level read-only query — NO WriteIntentLog instance, NO file lock.

    Opens the audit log file in read-only mode ('r'), parses JSON lines,
    and returns matching records.  Pure function, no side effects.
    """
    audit_file = AUDIT_DIR / "write_intent_audit.log"
    if not audit_file.exists():
        return []
    records: List[Dict[str, Any]] = []
    try:
        with open(audit_file, 'r', encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    record = json.loads(line)
                except json.JSONDecodeError:
                    continue
                # Apply filters
                if operation and record.get('operation') != operation:
                    continue
                if actor and record.get('actor') != actor:
                    continue
                records.append(record)
    except (IOError, OSError) as e:
        logger.warning(f"[read_records_readonly] I/O error: {e}")
        return []
    # Sort by seq descending (most recent first)
    records.sort(key=lambda r: r.get('seq', 0), reverse=reverse)
    return records[:limit]
```

**验证**：`deps_tools/python/python.exe -c "exec(open('tools/_write_intent.py').read()); print(len(read_records_readonly(operation='gate_approval', limit=5)))"`

---

### F1（P0）：恢复 `verify_ai_verification()` 真实检查

**文件**: `gate_daemon.py`（替换函数体，签名不变）

**问题**：当前函数永远返回 True，`gate_daemon` 主循环中的 `if not ai_ok: log_violation(...)` 永不触发。

**修复**：恢复调用 `last_task_verified()`，但改用只读版本避免文件锁：

```python
def verify_ai_verification() -> bool:
    """Verify AI task verification status (v4.1)

    Uses read_records_readonly() to avoid Windows file lock conflict
    with the audit log's append-mode handler.
    """
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from _write_intent import read_records_readonly
        records = read_records_readonly(operation="ai_verify", limit=1)
        if not records:
            log("[AI-VERIFY] No verification records found, assuming OK")
            return True
        latest = records[0]
        verified = latest.get("data", {}).get("verified", True)
        if verified:
            log("[AI-VERIFY] Latest task verified OK")
            return True
        else:
            log("[AI-VERIFY] FAILED! Recent task not verified")
            return False
    except Exception as e:
        log(f"[AI-VERIFY] Check error ({type(e).__name__}): {e}")
        return True  # Fail-open: gate still opens if check itself fails
```

**关键区别**：异常时返回 True（fail-open，不因检查失败锁死系统），与原始代码一致。

---

### F2（P0）：`check_knowledge_archive()` bare except 安全降级

**文件**: `_enforcement_monitor.py`（改 2 行）

**问题**：15 处 bare except，最关键的 1 处是审批流检查（约 357 行）：`except: pass` → 异常被吞 → 返回 normal → 执法永不触发。

**修复**：将审批流检查块的 `except: pass` 改为安全降级：

```python
# 改前:
            except:
                pass

# 改后:
            except Exception:
                logger.warning("[G-E7] Approval query failed, restricting gate access as safety fallback")
                return {"level": "restrict", "detail": "审批不可用，门控安全降级拦截"}
```

**安全分析**：审批流异常时返回 `restrict`（安全拦截）而非 `normal`（放行）。除非修改 gate 文件，否则不会触发审批流检查，所以不影响正常操作。

---

### F3（P1）：安装 pre-commit hook

**文件**: `.git/hooks/pre-commit`（1 次命令）

**问题**：DEVELOP.md A.5 写"已自动安装"，但实际无活跃 hook。

**修复**：运行已有安装脚本：
```bash
cd /d D:\_memory_ && deps_tools\python\python.exe tools\install_hook.py
```
安装后验证：
```bash
# 验证 hook 已安装
dir .git\hooks\pre-commit
# 验证 hook 可执行（测试拦截）
git commit --dry-run
```

---

### F4（P1）：多点归档提醒注入（兼容多AI平台）

**文件**: `cfa_agent.py`（+45 行函数 + 替换执法块中的写入调用）

**问题**：
1. 当前只写 `cfa-instructions.md`（QwenPaw 读取），**OpenCode 不读此文件**
2. 当前活跃对话**无接收通道**——`cfa-instructions.md` 仅下次对话生效
3. 执法信息**不跨平台**（QwenPaw / OpenCode / 通用）

**修复**：统一注入点——所有 AI 平台都读取 `buffer/CONTEXT_HANDOFF.md`（已确认 QwenPaw 读取此文件，OpenCode 也读取，通用平台公约数）。

新增函数 `_inject_archive_alert()`（位置：`cfa_agent.py`，约 1400 行前）：

```python
def _inject_archive_alert(self, level: str, detail: str) -> None:
    """多AI平台兼容的归档提醒注入。

    统一写入 buffer/CONTEXT_HANDOFF.md（所有 AI 平台启动时读取）。
    同时写入 QwenPaw 专用的 cfa-instructions.md 保证向后兼容。
    """
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    msg = f"\n## ⚠️ 知识归档提醒 ({timestamp})\n- **级别**: {level}\n- **内容**: {detail}\n- **操作提示**: 请 AI 代理执行 `_archive_tasks.py --auto` 完成知识归档\n"
    # 通用：CONTEXT_HANDOFF.md（所有平台读取）
    try:
        ch_file = BASE_DIR / "buffer" / "CONTEXT_HANDOFF.md"
        if ch_file.exists():
            orig = ch_file.read_text(encoding='utf-8')
            # 去重：检查是否已有相同 detail 的提醒（30分钟内不重复注入）
            dedup_key = f"{level}:{detail[:50]}"
            ts_now = time.time()
            dedup_marker = f"<!-- G-E7:{dedup_key}:{ts_now:.0f} -->"
            # 如果存在 30 分钟内的相同提醒，跳过
            if dedup_key in orig and (ts_now - self._last_ge7_action) < 1800:
                return
            ch_file.write_text(msg + "\n" + orig, encoding='utf-8')
            # 写入去重标记
            ch_file.write_text(dedup_marker + "\n" + ch_file.read_text(encoding='utf-8'), encoding='utf-8')
    except Exception as e:
        logger.warning(f"[G-E7] CONTEXT_HANDOFF.md 写入失败: {e}")
    # 兼容：cfa-instructions.md（QwenPaw 读取）
    try:
        ci_file = BASE_DIR / ".opencode" / "cfa-instructions.md"
        if ci_file.parent.exists():
            ci_file.write_text(msg, encoding='utf-8')
    except Exception:
        pass
```

---

### F5（P1）：日志清理 + 冷却期保护

**文件**: `cfa_agent.py`（+20 行，归入 `_enforce_knowledge_archive()` 中的 normal 分支）

**问题**：
1. `buffer/G-E7_ACTION.md` — 4 天前旧内容残留，从未自动清理
2. `_cache/develop_health.log` / `agent_*.log` — 无轮转，无限增长

**修复**（精简版）：

在 `_enforce_knowledge_archive()` 的 `level == "normal"` 分支末尾追加：

```python
# ── 日志清理 ──
if level == "normal":
    try:
        # 1. 清理 G-E7_ACTION.md（执行状态已恢复）
        ge7_action = BASE_DIR / "buffer" / "G-E7_ACTION.md"
        if ge7_action.exists():
            ge7_action.unlink()
            logger.info("[G-E7] 已清理旧 G-E7_ACTION.md")
        # 2. 清理 rotation 备份日志（保留 30 天内）
        _now = time.time()
        for f in (CACHE / "core_snapshots").glob("*"):
            if f.is_file() and _now - f.stat().st_mtime > 30 * 86400:
                f.unlink()
        # 3. develop_health.log 超过 5MB 则截断
        health_log = CACHE / "develop_health.log"
        if health_log.exists() and health_log.stat().st_size > 5 * 1024 * 1024:
            # 保留最后 2000 行
            lines = health_log.read_text(encoding='utf-8').splitlines()[-2000:]
            health_log.write_text("\n".join(lines), encoding='utf-8')
    except Exception as e:
        logger.warning(f"[G-E7] 日志清理异常: {e}")
```

---

### F6（P2）：enforcement_state.json 编码修复

**文件**: `_enforcement_monitor.py`（改 1 行）

**问题**：`STATE_FILE` 写入使用默认编码（GBK）写入，读取时用 utf-8 导致乱码。

**修复**：在 `check_all()` 末尾的写入处加 `encoding='utf-8'`：

```python
# 改前:
STATE_FILE.write_text(json.dumps(state, ensure_ascii=False, indent=2))

# 改后:
STATE_FILE.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding='utf-8')
```

---

## 三、修复优先级与实施顺序

```
F0 (P0) read_records_readonly()
    ↓ 依赖: 无
F2 (P0) bare except 降级
    ↓ 依赖: 无（不改审批逻辑，仅改异常处理）
F1 (P0) verify_ai_verification 恢复
    ↓ 依赖: F0 (import read_records_readonly)
F3 (P1) 安装 pre-commit hook
    ↓ 依赖: 无（独立操作）
F4 (P1) 多点提醒注入
    ↓ 依赖: 无（新增函数+替换调用）
F6 (P2) enforcement_state.json 编码
    ↓ 依赖: 无（1行改动）
```

**为何 F2 先于 F1**：F2 修复审批流，F1 修复验证检查。先修审批流确保 gate 文件修改受到保护，再恢复验证流。

---

## 四、验证方法

全部验证使用 CFA 自举 Python：
```bash
deps_tools\python\python.exe -c "
import sys; sys.path.insert(0, 'tools')
from _write_intent import read_records_readonly
recs = read_records_readonly(operation='gate_approval', limit=3)
print(f'Records: {len(recs)}')
for r in recs: print(r.get('operation'), r.get('actor'))
"
```

### 逐项验收标准
| 修复 | 验收 |
|------|------|
| F0 | `read_records_readonly()` 返回记录列表，不抛 PermissionError |
| F1 | `verify_ai_verification()` 返回 True(有验证) 或 False(无验证) |
| F2 | 模拟审批流异常 → 返回 restrict（检查 gate 文件被修改时） |
| F3 | `.git/hooks/pre-commit` 存在且可执行；`git commit --dry-run` 触发检查 |
| F4 | `buffer/CONTEXT_HANDOFF.md` 中包含归档提醒段落 |
| F6 | `enforcement_state.json` 文件编码为 utf-8，无乱码 |

---

## 五、依赖自举安全检查清单

- [ ] 全部修改使用 stdlib 模块（json, pathlib, hashlib, logging, time, re）
- [ ] 验证时使用 `deps_tools/python/python.exe` 而非宿主工具 Python
- [ ] 新增函数不触发 `WriteIntentLog` 类实例化
- [ ] 不新增 `exec(open(_bootstrap))` 调用
- [ ] import 路径使用 `sys.path.insert(0, str(tools_dir))` 兼容 bootstrap 环境
- [ ] `_write_intent.py` 的 bootstrap exec 在 import 时执行，`read_records_readonly()` 是 module-level 函数，不会触发额外的 bootstrap

---

## 六、待 Qwen3.7-Max 评审的问题

1. **F1 的 fail-open 策略**：异常时返回 True（放行）而非 False（拦截）。理由是"不因检查失败锁死系统"。在当前断裂状态下这是安全的，但修复后是否应改为 fail-close（异常→拦截）？
2. **F2 的安全降级**：审批流异常→返回 restrict。但如果审批流因其他原因（非 gate 文件修改）频繁异常，会导致每次检查都 restrict，影响正常写入操作。是否需要加频率限制（如 1 小时内最多 trigger 3 次 restrict）？
3. **F4 的去重冷却期**：30 分钟冷却期是否合适？更短的冷却期会否导致对话被频繁注入提醒打扰？
4. **F5 的日志截断**：develop_health.log 保留最后 2000 行，是否足够？审计旋转备份 30 天删除是否满足合规要求？
5. **F3 的 GitHook 安装**：`install_hook.py` 是否需要在 git pull/checkout 后重新安装？是否有自我修复机制？

---

*送审人：思雅 | 2026-06-15 | 方案版本 v3.0 | 等待 Qwen3.7-Max 审查*
