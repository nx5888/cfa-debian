# 🧠 双脑互搏修复术技能

## 用途

每行代码修改必须经过 DOER（实现者）+ CHECKER（审计者）逐轮博弈至零阻塞方可上线。本技能封装了完整的审计迭代工具链。
使用独立封装技能实现双脑互搏：dual_brain_repair，送审脚本submit_audit.py。互搏对象127.0.0.1:8080 Qwen3.7-Max

**何时触发**：用户提到"双脑互搏"、"送审"、"audit"、"审计"、"零阻塞"、"zero blocker"，或核心代码修改需要多轮审查时。

## 角色

| 角色 | 职责 | 通常是谁 |
|:-----|:------|:---------|
| **DOER** | 读代码、改代码、构造方案文档 | 当前 AI |
| **CHECKER** | 审方案、找盲点、验风险 | Qwen3.7-Max |

## 标准流程

```
① DOER 发现断裂 → 修改真实代码 → py_compile 验证
② DOER 编写方案文档 (参考 scripts/scheme_template.md)
③ DOER 送审 → python scripts/submit_audit.py <方案.md> -o <审计报告.md>
④ DOER 阅读审计报告 → P1-P7 过滤审计意见
⑤ 对每条 Must-Fix 做 P1-P7 收敛决策：
   ├─ 风险真实且修复可控 → 按建议修复
   ├─ 风险理论/极端场景 → 记录决策不修复，关闭该项
   └─ 修复引入的新复杂度 > 原风险 → 在更高层收敛，放弃该修复路径
⑥ 审计结论：
   ├─ REJECTED (有 Must-Fix) → DOER 走⑤收敛后 → 回 ① 修复 → 重送审
   ├─ Conditional → 走⑤收敛 → 可采纳项修复 → 回 ③
   └─ APPROVED (零阻塞) → 上线 ✅
```

**关键变更 v2（2026-06-16）**：
- 新增步骤⑤ **P1-P7 收敛决策**：必须在实施修复前做收敛判断，防止「修复→新风险→再修复→更新风险」的无限循环
- **收敛原则**：如果修复引入的代码复杂度/新审计面 > 原风险危害，应记录决策理由后关闭该项，不在低层细节无限制迭代
- 示例：`wait_for` 1ms 魔法数字 → 改为 DCL → 发现异常死锁 → 改为无锁 → 发现 bool 竞态。在第三轮就应做收敛：「用锁 vs 无锁」的复杂度已经超出冷启动兜底所需，决策：直接删除全部保护逻辑，以时间基最简单重试替代

## 工具

| 文件 | 用途 |
|:-----|:------|
| `scripts/submit_audit.py` | 送审脚本 — 提交方案文档到 Qwen3.7-Max 执行千问三问审计 |
| `scripts/batch_audit_cycle.json` | 批处理模板 — 配合 `run_tool_batch` 使用 |
| `scripts/scheme_template.md` | 方案文档模板（参考 knowledge_base/analyses/ 下的历史方案） |

## 送审示例

```python
from skills.dual_brain_repair.scripts.submit_audit import send_to_audit

# 送审并保存审计报告
result = send_to_audit(
    scheme_file="knowledge_base/analyses/my_fix_scheme.md",
    output_file="knowledge_base/analyses/审计报告-my_fix.md"
)

# 检查结论
if "APPROVED" in result or "批准实施" in result:
    print("零阻塞 → 准备上线")
else:
    print("需要修复 blockers，继续迭代")
```

## 参考

方法论完整版：`knowledge_base/experiences/双脑互搏修复术-20260616-思雅.md`
浓缩版：`knowledge_base/rules/双脑互搏修复术-浓缩版.md`
已有审计报告参考：`knowledge_base/analyses/*.md`
外部输入 P1-P7 过滤：`knowledge_base/principles/外部输入P1-P7过滤原则-20260615-思雅.md`