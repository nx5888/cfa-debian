# Git Hook 双脑互博审计全记录 — 思雅

> **分类**: experiences  
> **日期**: 2026-06-15~2026-06-16  
> **来源**: CFA 意识流操作系统（Conscious Flow Architecture）门控链修复  
> **排序时间**: 2026-06-16  
> **INDEX.md 条目**: 533

---

## 背景

CFA 意识流操作系统（Conscious Flow Architecture）在 2026-06-14 发生 36GB 内存崩溃后，`git filter-branch --rewrite` 清除了 `.git/hooks/` 目录，导致之前已安装的 pre-commit hook 丢失。

门控系统三机制断裂根因溯源发现 Git Hook 从未被审计模型正确诊断（最初误判为"从未安装"，后纠正为"已安装后被清除"）。

## 审计历程

前后共 **6 轮** 双脑互博审计：

| 轮次 | 方案版本 | 结论 | Blockers | 关键事件 |
|:-----|:---------|:-----|:---------|:---------|
| 1 | v1 | ❌ Reject | 3 | git show 读取暂存区、超时熔断、异常吞没 |
| 2 | v1.1 | ❌ Reject | 5 | returncode 校验、finally 清理、os._exit→SIGALRM、编码、路径转义 |
| 3 | v1.2 | ❌ Reject | 4 | fd 双重关闭、SIGALRM 线程、Git 元数据、finally 独立 catch |
| 4 | v1.3 | 🟡 Conditional | 2 | fchmod 权限、timeout 参数证据 |
| 5 | v1.4 | 🟡 Conditional | 1 | finally 清理证据 |
| 6 | v1.5 | ✅ **Approved** | 0 | FD 泄漏兜底 + fchmod 平台守卫 |

### 轮次周期数据

- **首次送审 → 最终批准**: ~30 分钟（6 轮送审）
- **平均每轮耗时**: ~5 分钟
- **总审计响应字符量**: ~22,000 字符

## 核心教训

1. **审计内容必须对等**：送审文档内容必须与实际代码完全一致，文档中的伪代码或简化版本会被审计模型视为"设计文档"而非"实现证据"，导致反复发现不一致。
2. **真实代码送审**：经 34 轮 gate_daemon 审计后验证——必须直接改真实源文件，用 `py_compile` 语法验证后，以真实代码差异文档送审，才能终结审计循环。伪代码送审无法终结。
3. **P1-P7 过滤原则**：外部模型意见不能直接转化为修改指令，必须逐项通过合法性（P1）、语法性（P2）、安全性（P3）、逻辑一致性（P4）、测试验证（P5）、知识落盘（P6）、上线批准（P7）过滤。
4. **最小修复 + 审计批准 → 上线**：审计批准后，安装 hook 到 `.git/hooks/` 即完成闭环。

## 审计报告索引

| 报告 | 文件 |
|:-----|:-----|
| v1 | `CFA门控链修复-GitHook代码质检-千问三问审计报告v1-20260615-Qwen3.7-Max.md` |
| v2 | `CFA门控链修复-GitHook代码质检-千问三问审计报告v2-20260615-Qwen3.7-Max.md` |
| v3 | `CFA门控链修复-GitHook代码质检-千问三问审计报告v3-20260615-Qwen3.7-Max.md` |
| v4 | `CFA门控链修复-GitHook代码质检-千问三问审计报告v4-20260615-Qwen3.7-Max.md` |
| v5 | `CFA门控链修复-GitHook代码质检-千问三问审计报告v5-20260616-Qwen3.7-Max.md` |
| v6 | `CFA门控链修复-GitHook代码质检-千问三问审计报告v6-20260616-Qwen3.7-Max.md` |

## 最终代码状态

- `D:\_memory_\tools\pre_commit_hook.py` — 最终版（已过 6 轮审计）
- `D:\_memory_\tools\install_hook.py` — 最终版（已过 6 轮审计）
- `D:\_memory_\.git\hooks\pre-commit.bat` — 已安装（2026-06-16 00:09）
- `D:\_memory_\tools\_test_v915_integration.py` — 集成测试（18 项通过）

## 相关文档

- gate_daemon 修复: `knowledge_base/experiences/CFA门控链修复-gate_daemon-enforcement_monitor-双脑互博审计全记录-20260615-思雅.md`
- 外部输入过滤原则: `knowledge_base/principles/外部输入P1-P7过滤原则-20260615-思雅.md`
- 门控体系实际机制: `knowledge_base/documents/CFA门控体系实际机制实现文档-代码溯源审计-20260615-思雅.md`
