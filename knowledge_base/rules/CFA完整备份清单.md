# CFA 完整备份清单

> 生成时间: 2026-06-13
> 用途: 完整恢复 CFA 开发环境所需的所有源文件和配置

## 备份优先级

P0 = 无此文件恢复后无法运行
P1 = 数据不可逆丢失
P2 = 可重新生成但耗时
P3 = 按需备份

---

## P0 — 核心源码（必须）

### tools/ 全部内容
```
D:\_memory_\tools\*.py          # 全部 Python 引擎（18671 行）
D:\_memory_\tools\cfa_agent.py   # Agent 主循环
D:\_memory_\tools\_gui_server.py # FastAPI REST API（8661 行）
D:\_memory_\tools\_lazy_sync.py  # 懒同步/向量化队列
D:\_memory_\tools\cnx_chroma.py  # ChromaDB 向量化核心
D:\_memory_\tools\gate_daemon.py # G-E1~G-E7 闸门守护
D:\_memory_\tools\start_gui.py   # GUI 启动器
D:\_memory_\tools\start_dashboard.bat  # 控制面板
D:\_memory_\tools\*              # 其余 300+ .py 文件
```

### tools/dist/gui/ 全部内容（前端页面）
```
D:\_memory_\tools\dist\gui\*.html    # 全部 23 个 HTML 页面
D:\_memory_\tools\dist\gui\*.js       # approval-notify.js, rts-signal-notify.js
D:\_memory_\tools\dist\gui\tabs\*    # 17 个配置面板
```

### 根目录 .md 协议文件（31 个）
```
AGENTS.md  AGENTS_L0.md  AGENTS_L0_DEV.md  AGENTS_L0_DEV_FULL.md
AGENTS_L1.md  AGENTS_L2.md  AGENTS_L3.md  AGENTS_QODER.md
README.md  README_FULL.md  HOT_CACHE.md  DEVELOP.md
DEVELOP_PROTECTION.md  DEVELOP_QUICK_REF.md  DEVELOPMENT.md
CFA_COGNITION.md  CONTEXT.md  DARK_KNOWLEDGE.md
PRINCIPLES.md  DESIGN_PHILOSOPHY.md  PHYSICAL_GATE.md
_core_rules.md  
HEARTBEAT.md  HUMAN_VERSION.md  INTERVIEW_QA.md
MEMORY_BUGS.md  MEMORY_CORE.md  MEMORY_LEARNINGS.md  MEMORY_PROJECTS.md
ARCHIVE_AGENTS_full_1265lines.md
DEEPSEEK_IMPLEMENTATION_REPORT.md  DEEPSEEK_REVIEW_RESPONSE.md
CFA????
```

### config/ 全部 JSON 配置
```
config/settings.json
config/self_awareness.json
config/wild_architect.json
config/action_engine.json
config/cognitive_config.json
config/fcg_keywords.json
config/fcg_rules.json
config/knowledge_archive_config.json
```

### _vectorize_config.json（源配置）
```
_vectorize_config.json
```

---

## P1 — 数据

### knowledge_base/
```
knowledge_base/experiences/    (129 文件)
knowledge_base/designs/        (30 文件)
knowledge_base/rules/          (10 文件)
knowledge_base/documents/      (39 文件)
knowledge_base/reports/        (18 文件)
knowledge_base/evolution/      (演化日志)
knowledge_base/plans/          (计划)
knowledge_base/summaries/      (总结)
knowledge_base/reviews/        (评审)
knowledge_base/knowledge/      (参考文档)
knowledge_base/INDEX.md
```

### buffer/
```
buffer/L2_DEV_TASK.md         # 当前任务进度
buffer/CONTEXT_HANDOFF.md     # 手递交桥
buffer/CONVERSATION_BIRTH.md  # 对话生命周期
```

### memory/ 全部日志
```
memory/*.md                   # 每日日志
memory/ai_self_dialogue/      # AI 自对话
memory/archive/               # 归档
memory/consolidate/           # 周报
```

### _cache/ 关键状态缓存
```
_cache/core_snapshots/        # G-E5 黄金副本
_cache/write_intent_audit*.log  # 审计日志
_cache/enforcement_state.json
_cache/gate_state.json
_cache/gate_violations.json
_cache/watched_dirs.json
_cache/lazy_sync_state.json
_cache/action_audit.json
_cache/health_history.json
_cache/baseline_learning.json
_cache/cluster_profile.json
_cache/w_proxy_backups/       # 文件写入安全备份
_cache/predictive_memory.json
_cache/trend_report.json
_cache/user_preference.json
```

---

## P2 — 环境（可重装但耗时）

### deps_tools/
```
deps_tools/python/             # Python 3.10.11 解释器（可选，可下载）
deps_tools/models/             # bge-small-zh-v1.5 / ONNX 模型（~500MB，可下载）
deps_tools/requirements.txt    # pip 依赖清单
```

### .opencode/
```
.opencode/skills/              # OpenCode 技能定义
.opencode/.gitignore
```

### rts_core/（量化管线后端）
```
rts_core/*.py                  # 49 个文件
```

### skills/（技能包，部分已在 backup 中）
```
skills/                        # 全套技能定义和脚本
```

---

## P3 — 运行时数据（可重建）

### vector_db/
```
vector_db/chroma.sqlite3       # 向量数据库（可向量化重建）
vector_db/chroma.sqlite3-shm
vector_db/chroma.sqlite3-wal
```

### _cache/ 非关键缓存
```
_cache/__pycache__/
_cache/tmp/
_cache/gui_snapshot/
```

---

## 排除项（无需备份）
```
backups/                       # 旧备份
_cache/visual_tests/           # 测试截图
_cache/test_screenshots/
_cache/_anthropic_skills/      # 无关缓存
*.pyc                          # Python 字节码
__pycache__/                   # Python 缓存
vector_db/*/                   # UUID 子目录（可重建）
.DS_Store / Thumbs.db          # 系统文件
```

## 备份验证清单

恢复后检查：
- [ ] `tools/` 文件数与备份一致（32600+）
- [ ] `dist/gui/` 33 个文件完整
- [ ] 根 31 个 .md 协议完整
- [ ] config/ 8 个 JSON
- [ ] knowledge_base/ 545+ 文件
- [ ] `python.exe -m py_compile tools/cfa_agent.py` 编译通过
- [ ] Agent 启动后 `/api/health` 返回 200
- [ ] 7 道闸门全部 passing
