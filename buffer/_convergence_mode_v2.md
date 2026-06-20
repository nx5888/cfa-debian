# P1-P7 收敛决策：模式持久化修复

## 收敛判断
第 2 轮 CHECKER 提出 6 个要求，其中 4 个属 scope creep。
当前已有 3 层防御（startup修复 + 运行时内存级修复 + API保存校验），
仅 startup_event 的迁移门需要调整。

## 收敛决策

| 要求 | 决策 | 理由 |
|------|------|------|
| 异常分类矩阵 | 拒绝 | 导入 WildArchitect 失败概率极低，fail-closed 够用 |
| 三层持久化+SIGKILL测试 | 拒绝 | taskkill 无法拦截，启动时修复补偿即可 |
| 并发安全+压力测试 | 拒绝 | 单进程写入，无并发问题 |
| LOCKDOWN可恢复性 | 拒绝 | 尚无 LOCKDOWN 机制 |
| 迁移逻辑备份 | **采纳** | 修复前 .bak |
| 原子写入 os.replace | **采纳** | 已在用 |

## 收敛后方案（3处改动）
- _gui_server.py L8079: 移除 _migrated 条件
- _gui_server.py: + atexit 导出 _last_shutdown
- _build_session_context.py: 异常时 SAFETY_LOCKDOWN
