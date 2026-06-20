# 通用智能体框架 — 开发文档（副本/引用）

> ⚠️ **本文件是副本**。主文档位于：
> `D:\workspace\RTS-reference\rts-monitor\agent_server\DEVELOP.md`
>
> 本副本仅供 CFA `skills/` 目录下的跨项目引用。
> 两处同步维护，以项目本地版本为准。

---

## 与项目本地版本的差异

| 条目 | 项目本地版本 | 本副本 |
|------|-------------|--------|
| 位置 | `agent_server/DEVELOP.md` | `_memory/skills/agent_server/DEVELOP.md` |
| 用途 | 实际开发/运维参考 | CFA 技能引用 |
| 更新策略 | 主更新 | 同步跟随 |
| 第 9 节（CFA 集成） | 无 | 有 |

## CFA 集成速查

详见项目本地文档第 9 节。关键要点：

- agent_server **不直接依赖** CFA 系统
- 如需引用 CFA `deps_tools` 的向量能力，使用以下自举代码：
  ```python
  import sys, os
  sys.path.insert(0, r'D:\workspace\_memory\deps_tools\_site')
  ```
- 建议：监控结果写入 CFA daily log `_memory/memory/YYYY-MM-DD.md`
