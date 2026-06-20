# G-E7 多AI执法公告板 — 跨AI提醒与可操作恢复路径

> **归档时间**: 2026-06-08 22:05
> **重要性**: critical
> **标签**: G-E7, 执法公告板, 跨AI提醒, 多AI并行, bulletin
> **摘要**: 将G-E7从"单次函数返回值"改为"持久化跨AI公告板"，解决多AI并行时提醒不可见、不可操作的问题

---

## 问题

当前 G-E7 的执法提醒只有一个出口：`write_verification()` 函数的返回值。这个机制在单 AI 场景下勉强可用，但实际运行的是 **3-4 个 AI 并行**，各跑各的上下文：

```
失效链条：
  ① AI-A 改文件，触发 git diff
  ② G-E7 发现未归档 → 写入 session_state.json（全局单文件）
  ③ write_verification() 阻塞 → 返回 action_required 文本
  ④ 只有调用 write_verification() 的那个 AI 看到这段文本
  ⑤ 其他 AI-B、AI-C 完全不知情
  ⑥ 继续改文件 → 信用被扣 → 提醒无效
```

**两个核心卡点：**

| 卡点 | 表现 |
|------|------|
| **① G-E7 状态对多AI不可见** | 其他 AI 不知道 G-E7 在记它、在扣分、在等归档。提醒只出现在 `write_verification()` 返回值里——但其他 AI 不调这个函数 |
| **② 提醒不可操作** | 即使收到提醒，那只是一段文本。没有产生一个「我必须去做的任务」，没有任务队列、没有待办、没有强制执行路径。所以「提醒无效」 |

## 方案：`.g-e7/bulletin.json` 持久化执法公告板

新建一个 **持久化、结构化的执法公告板**，所有 AI 都可以读取、写入、解析。

### 文件结构

```
.g-e7/
├── session_state.json         # 保留，按 agent_id 拆分
├── bulletin.json              # ★ 新增：执法公告板
├── pending_archive/           # 暂存区（已有）
└── watchdog_alerts.json       # 看门狗日志（已有）
```

### bulletin.json 数据模型

```json
{
  "version": 1,
  "updated_at": 1780921000.0,
  "alerts": [
    {
      "id": "ge7_alert_001",
      "agent": "思雅",
      "level": "remind",
      "msg": "任务 'credit_fix' 有 3 个文件未归档",
      "created_at": 1780920900.0,
      "resolved_at": null,
      "penance": [
        {"step": 1, "action": "archive", "api": "write_knowledge_archive()", "params": {"task": "credit_fix"}},
        {"step": 2, "action": "verify", "api": "write_verification()", "params": {"task": "credit_fix", "check_type": "feature_check"}}
      ]
    },
    {
      "id": "ge7_alert_000",
      "agent": "其他AI",
      "level": "warning",
      "msg": "任务 'xxx' 有 8 个文件未归档",
      "created_at": 1780920500.0,
      "resolved_at": 1780920800.0,
      "penance": []
    }
  ],
  "pending_files": [
    "tools/_xxx.py",
    "config/yyy.json",
    "knowledge_base/experiences/xxx.md"
  ],
  "digest": {
    "total_unresolved": 1,
    "by_agent": {
      "思雅": 1,
      "其他AI": 0
    },
    "by_level": {
      "remind": 1,
      "warning": 0,
      "restrict": 0,
      "meltdown": 0
    }
  }
}
```

### 核心操作

| 操作 | 触发时机 | 作用 |
|------|---------|------|
| **`_update_bulletin(level, agent, msg, penance)`** | `check_knowledge_archive()` 判决为非 normal | 写入新 alert / 更新 digest |
| **`_resolve_bulletin(alert_id, agent)`** | AI 完成归档 + 验证 | 标记 resolved_at |
| **`_read_bulletin()`** | AI 启动 / 每轮对话 / 主动查询 | 返回当前全量公告 |
| **`_clear_stale_alerts()`** | 定时清理 > 24h 的已解决 alert | 防文件膨胀 |

### API 端点

| 端点 | 方法 | 用途 |
|------|------|------|
| `/api/enforcement/bulletin` | GET | 所有 AI 读取执法公告板 |
| `/api/enforcement/bulletin/resolve` | POST | AI 标记某条 alert 为已处理 |
| `/api/enforcement/bulletin/clear` | POST | 清理已解决且超过时限的 alert |

### AI 侧的接入（L0/Dev 文档）

在 `AGENTS_L0_DEV.md` 或 L0 协议中增加一条：

> **G-E7 执法公告板**：任务开始和结束时执行 `GET /api/enforcement/bulletin`，检查是否有本 AI 的未处理 alert。如有，先按 `penance` 步骤恢复再继续任务。

## 改动范围

| 文件 | 改动 | 行数 |
|------|------|------|
| `_enforcement_monitor.py` | `check_knowledge_archive()` 判决后调 `_update_bulletin()`；新增 `get_bulletin()`, `resolve_alert()` | ~60 行 |
| `_write_intent.py` | `write_verification()` G-E7 阻塞时同步写 bulletin | ~10 行 |
| `_gui_server.py` | 新增 `GET /api/enforcement/bulletin`、`POST /api/enforcement/bulletin/resolve`、`POST /api/enforcement/bulletin/clear` | ~40 行 |
| `AGENTS_L0_DEV.md` | 增加 bulletin 启动检查条目 | ~5 行 |

## 与原 P1-P7 提案的关系

| 原提案 | 融合方式 |
|--------|---------|
| P1 赎罪通道 | `penance[]` 字段就是结构化的赎罪路径 |
| P4 推模式 | bulletin 是「持久化推模式」：不推给上下文，推给持久存储 |
| P8 状态隔离 | bulletin 支持按 agent 过滤，各 AI 只看到自己的 alert |

其他提案 P2/P3/P5/P6/P7/P9-P11 暂缓，等公告板跑通再评估。

## 验证方式

1. 模拟 AI-A 改文件但不归档 → G-E7 触发 → bulletin.json 出现新 alert
2. 模拟 AI-B 调用 `GET /api/enforcement/bulletin` → 能看到 AI-A 的 alert
3. 模拟 AI-A 执行 penance 步骤 → 调 `POST /api/enforcement/bulletin/resolve` → alert.resolved_at != null
4. Digest 字段自动重新计算
