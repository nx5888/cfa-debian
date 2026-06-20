## G-E7 手动级别覆盖升级(第1轮送审)

### 改动总结
2文件修改,0文件新增。py_compile均已通过。

### 背景
G-E7当前level=remind(只记录不拦截),需升级为可手动设置restrict/meltdown。
无git环境,预提交钩子不可用,拦截走_write_intent.py的PermissionError路径。

### 文件1: _enforcement_monitor.py

改动A — 新增模块级变量:
_GE7_MANUAL_LEVEL: str | None = None

改动B — 新增2个函数:
def set_ge7_level(level: str) -> bool
def get_ge7_level_override() -> str | None

改动C — check_knowledge_archive() return前加覆盖:
if _GE7_MANUAL_LEVEL is not None:
    level = _GE7_MANUAL_LEVEL
    ok = False if level == 'meltdown' else ok
    detail = f'[手动覆盖={level}] {detail}'

### 文件2: _gui_server.py

新增2个端点:
GET /api/enforcement/ge7-level — 查询当前级别+手动覆盖状态
POST /api/enforcement/ge7-level — 设置手动覆盖级别

### 未改(计划后续轮次)
- cfa_agent.py: G-E7消息跨平台(移除OpenCode引用)
- _write_intent.py: 阻断逻辑(当前remind已PermissionError)
- gate_daemon.py: 无git替代拦截方案
