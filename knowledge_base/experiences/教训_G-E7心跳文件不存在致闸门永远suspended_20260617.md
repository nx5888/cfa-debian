# 教训：G-E7 心跳文件不存在致闸门永远 suspended

> **日期**: 2026-06-17
> **作者**: 思雅 (DOER) + Qwen3.7-Max (CHECKER)
> **方法**: 双脑互搏修复术（1 轮送审，Conditional Approval，3 Must-Fix 全部采纳）
> **严重度**: critical — 门控链断裂，AI 永不知晓需知识归档

---

## 场景

在 OpenCode 环境中以 AI（思雅）身份挂载 CFA 系统后，G-E7 门控应拦截未归档的知识修改并提醒 AI。但实际发现：
- AI 完成任务后从未收到 G-E7 提醒
- G-E7_ACTION.md 从未更新到 buffer/
- cfa-instructions.md 中无新鲜的 G-E7 注入
- 旧残留（2026-06-11 的 restrict 级别提醒）过期 6 天未刷新

## 故障树

```
门控链断裂（G-E7 执法不触发）
├── 断裂点 A: G-E7 心跳文件不存在，闸门永远 suspended
│   ├── AI 未调用 _g-e7_heartbeat.py（OpenCode 无自动心跳机制）
│   ├── .g-e7/session_state.json 不存在
│   ├── check_knowledge_archive() L790 返回 level="suspended"
│   ├── cfa_agent L1459 检查 if level in (remind,warning,restrict,meltdown):
│   │   └── "suspended" 不在列表中，G-E7 执法永不触发
│   └── enforcement_state.json 中 G-E7 = ok=True
│       └── check_all() 显示 all_ok，Hook 也认为"一切正常"
│
├── 断裂点 B: cfa_instructions 路径错误
│   ├── BASE_DIR.parent / ".opencode" / "cfa-instructions.md"
│   ├── BASE_DIR = D:\_memory_，BASE_DIR.parent = D:\
│   ├── 路径变为 D:\.opencode\cfa-instructions.md（不存在）
│   └── except Exception: pass 静默吞噬，AI 永不知晓有执法动作
│
└── 断裂点 C: 同路径错误在对话寿命检查中重复
    └── 对话寿命提醒也无法注入 AI 上下文
```

## 根因分析

### 断裂点 A（核心逻辑缺陷）

suspended 的设计意图是"等待 AI 建立心跳，门控暂时挂起"。但当心跳文件从未被创建时（AI 平台无自动心跳机制），门控永远停留在 suspended，永不激活。

为什么心跳文件不存在？
- _g-e7_heartbeat.py 需要 AI 或启动脚本显式调用
- OpenCode 环境中的 AI（思雅）没有自动调用心跳的机制
- cfa_agent 的看门狗心跳（write watchdog_heartbeat）写的是不同文件

### 断裂点 B（代码 Bug）

BASE_DIR.parent 错误：cfa_agent.py L1482 和 L1531 使用 BASE_DIR.parent 而非 BASE_DIR。典型的复制粘贴错误，两个位置的代码完全相同，错误也相同。

## 修复方案与 P1-P7 收敛决策

### Must-Fix 1：状态机重构（采纳）

审计质疑：直接将"suspended"改为"normal"可能产生误报（失效开放）。
收敛决策：不直接改返回值，让代码自然 fallthrough 到 except 分支。

Before:
```python
if not heartbeat_file.exists():
    return {"ok": True, "level": "suspended", 
            "detail": "等待心跳文件",
            "changed_files": changed_files}
hb = json.loads(heartbeat_file.read_text(...))
```

After:
```python
if not heartbeat_file.exists():
    hb_state = "UNKNOWN"
    hb_age = 999999
else:
    hb = json.loads(heartbeat_file.read_text(...))
    hb_state = hb.get("state", "UNKNOWN")
    hb_age = time.time() - hb.get("ts", 0)
```

### Must-Fix 2：移除静默吞噬（部分采纳）

审计要求：改为 logger.error + raise。
收敛决策：logger.warning 但不 raise。配置注入失败不应熔断系统但必须可见。

Before: except Exception: pass
After: except Exception as e: logger.warning(f"G-E7: cfa-instructions injection failed: {e}")

### Must-Fix 3：路径修复

cfa_agent.py L1482 和 L1531：BASE_DIR.parent 改为 BASE_DIR

### SF4 配置加载校验（收敛拒绝）

超出本次修复 scope。

### SF5 清理残留（收敛拒绝）

D:\.opencode\ 路径是代码构造的，事实上不存在，无残留。

## 验证

| 检查项 | 结果 |
|:-------|:-----|
| py_compile _enforcement_monitor.py | 通过 |
| py_compile cfa_agent.py | 通过 |
| 无心跳时 G-E7 返回 level | normal（原为 suspended） |
| cfa_instructions 路径正确 | D:\_memory_\.opencode\cfa-instructions.md 存在 |
| 异常日志化 | logger.warning(...) 替代静默 pass |

## 教训与预防

1. 门控状态必须 Fail-Open 到激活态，而非挂起态：当执法组件缺少"AI 在线"信号时，应默认启动执法而非挂起。宁可误报不可漏报。
2. 路径错误通过静默吞噬隐藏了 6 天：except Exception: pass 是调试的敌人。执法组件的配置加载失败必须可见（至少 WARNING 级别日志）。
3. 双脑互搏审计发现了收敛盲点：原始方案直接改 suspended 不够安全。CHECKER 指出了失效开放风险，DOER 采纳后改为显式赋值加fallthrough，既修复了问题又保持了安全边界。
4. OpenCode 环境需要自动心跳机制：当前 _g-e7_heartbeat.py 需要手动调用，不适合 OpenCode 场景。未来可考虑让 cfa_agent 在启动时自动创建 heartbeat。

## 关联资产

- [方案文档] analyses/门控链修复-P1-根因诊断与修复方案-20260617-思雅.md
- [审计报告] analyses/门控链修复-P1-审计报告-20260617-思雅.md
- [修复后的代码] tools/_enforcement_monitor.py L790-797
- [修复后的代码] tools/cfa_agent.py L1482, L1499-1500, L1531
- [双脑互搏技能] skills/dual_brain_repair/SKILL.md
