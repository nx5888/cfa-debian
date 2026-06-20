# 认知胶囊 09：CFA 开发文档（DEVELOP.md）

> **源文件**: DEVELOP.md (5,683L)
> **蒸馏时间**: 2026-06-01
> **用途**: 盘古快速了解 CFA 系统模块结构与开发规范

---

## 一、系统概览

`_memory_/` 是唯一中央记忆库，所有工具/技能/配置/凭据均通过 CFA 体系整合。

```
D:\workspace\_memory_\           # 根目录
├── tools/                       # 工具脚本（核心）
│   ├── cfa_agent.py             # 盘古主进程
│   ├── _gui_server.py           # GUI Web 服务
│   ├── _perception.py           # 感知层
│   ├── _gate_checker.py         # 闸门检查器
│   ├── _wechat_approval.py      # 企业微信审批
│   ├── _language_module.py      # 自然语言模块
│   ├── _perf_monitor.py         # 性能监控
│   ├── cnx_chroma.py            # 向量库引擎
│   ├── _fcg_gate.py             # FCG 认知循环
│   └── auto_whitelist.py        # 自动白名单
├── config/                      # 配置文件
│   └── self_awareness.json      # 盘古身份+宪法
├── knowledge_base/              # 知识资产
│   ├── cognitive_capsules/      # 认知胶囊（8颗）
│   ├── designs/                 # 设计方案
│   ├── experiences/             # 经验教训
│   ├── rules/                   # 规则铁律
│   └── ... (共12类, 112文件)
├── deps_tools/                  # 嵌入式 Python + 依赖
└── _cache/                      # 运行时缓存
```

## 二、各工具模块速览

### 盘古主进程（cfa_agent.py, ~1,840L）
- 60 秒主循环：感知→事件→信号→告警
- ZMQ 通信（REP 5555 / PUB 5556 / PULL 5558）
- SubprocessManager：管理 GUI + gate_daemon 子进程
- PerfMonitor、Coordinator、LanguageModule、MetaMonitor 集成

### GUI 服务（_gui_server.py, ~6,700L）
- FastAPI 服务，端口 8899
- 153+ API 端点（状态/配置/记忆/知识/向量/审批）
- WebSocket 实时推送（健康/FCG 状态/日志）
- 静态文件服务（dist/gui/，含 agent.html 聊天界面）

### 感知层（_perception.py, ~260L）
- psutil 系统感知：CPU/内存/磁盘/网络连接/进程
- 异常端口检测 + 友军白名单过滤 + AutoWhitelist 自学习

### 审批系统（_wechat_approval.py, ~334L）
- 企业微信 Webhook 推送（纯文本格式，兼容普通微信）
- 文字审批接口（对话框「允许」/「拒绝」）

### 语言模块（_language_module.py, ~400L）
- 自然语言查询（盘古身份从 self_awareness.json 动态读取）
- 告警格式化（本地模板优先，LLM 兜底）
- 多主机 × 多模型 fallback

### 向量库（cnx_chroma.py, ~965L）
- ChromaDB 持久化，BGE/ONNX 嵌入
- 涟漪检索两跳：向量搜索 → 实体提取 → 关键词检索
- QueryCache 缓存 300 秒

### FCG 循环（_fcg_gate.py, ~700L）
- 四维评分（相关性/新颖性/紧迫性/可执行性）
- L1(核心) / L2(缓存) / L3(暗知识) / DISCARD(丢弃)

### 自动白名单（auto_whitelist.py, ~122L）
- 观察 5 次 + 10 分钟内晋升
- 三重安全：父进程校验 + 危险路径拦截 + 违规记录查询
- 晋升后写入向量库（source=auto_learned）

## 三、关键配置

| 文件 | 内容 |
|------|------|
| config/self_awareness.json | 盘古宪法 v1 + 信任体系 + 运行时保护 |
| _cache/observed_entities.json | AutoWhitelist 晋升记录 |
| _cache/health_history.json | 健康趋势历史（最近 100 条） |
| _cache/runtime_mode.json | 当前运行态（full/degraded/local_only/locked） |

## 四、RuntimeMode 决策树

```
心跳存活?
  ├─ 否 → LOCKED
  └─ 是 → API 可达?
       ├─ 全部可达 → FULL
       ├─ 部分+本地可达 → DEGRADED
       │    └─ 且健康趋势连续3次<60或缓存<5% → 强制DEGRADED
       ├─ 仅本地 → LOCAL_ONLY
       └─ 全不可达 → LOCKED
```

## 五、开发规范

- 改动必须走 P1-P7 流程 + 元宝外部评审
- 代码优先、不提哲学、P1-P7 过滤
- 所有修改必须通过 Git 提交
- DEVELOP.md 有健康度验证 hook（H1/H2 结构检查）
