## G-E7 手动级别覆盖升级(第2轮送审)

### 审计背景
第1轮送审被 Qwen3.7-Max REJECT，5 个 Must-Fix 已全部修复。

### 改动总结
3文件修改,0文件新增。py_compile均已通过。

### Must-Fix 修复对照

#### Fix#1 [致命] 全局可变状态缺乏线程/进程安全保护
- 废弃模块级全局变量 _GE7_MANUAL_LEVEL
- 改用文件锁+JSON持久化: _cache/ge7_manual_override.json
- 原子写入: tempfile.mkstemp() + os.replace() 确保写入完整性
- 跨进程共享: 所有进程通过同一文件读取状态
- 启动恢复: _load_ge7_override() 在每次 get_state()/check_knowledge_archive() 时从文件读取

#### Fix#2 [高危] 输入参数缺乏白名单校验
- set_ge7_level() 入口强制白名单校验: _VALID_GE7_LEVELS = frozenset({'normal','remind','warning','restrict','meltdown'})
- 非法参数 raise ValueError('G-E7 level 不合法: xxx, 合法值: [list] + auto')

#### Fix#3 [高危] 缺乏操作审计追踪
- _GE7_AUDIT_LOG = _cache/ge7_audit.jsonl (JSONL格式)
- 每次 set_ge7_level() 自动写入: {ts, operator, old_level, new_level, reason}
- GET /api/enforcement/ge7-level 返回 audit_log 字段(最近20条)

#### Fix#4 [高危] 安全机制可靠性存疑(PermissionError路径依赖)
- 验证: set_ge7_level('restrict') -> _save_ge7_override() 写文件 -> check_knowledge_archive() 读文件 -> level='restrict' 返回
- _write_intent.py write_verification() 已增加显式 restrict/meltdown 区分:
  - restrict/meltdown: 'G-E7 RESTRICT: 写操作被拦截，请先完成知识归档'
  - remind/warning: '知识归档未完成(remind)，建议先归档'
- pre-commit 钩子已安装: .git/hooks/pre-commit + pre-commit.bat

#### Fix#5 [中危] 边界情况: 覆盖清除逻辑缺失
- set_ge7_level('auto') 清除覆盖 (level: None)
- DELETE /api/enforcement/ge7-level 端点 (operator+reason可选)
- GET 返回 manual: false 表示已清除

### 文件清单

文件1: _enforcement_monitor.py
- 新增: _GE7_OVERRIDE_FILE, _GE7_AUDIT_LOG, _VALID_GE7_LEVELS 常量
- 新增: _load_ge7_override() — 从JSON文件读取持久化覆盖
- 新增: _save_ge7_override() — 原子写入JSON+追加审计日志
- 新增: get_ge7_audit_log() — 读取审计日志(最近N条)
- 修改: set_ge7_level(level, operator, reason) — 3参数签名+ValueError+文件持久化
- 修改: get_ge7_level_override() — 返回dict {level,ts,operator,reason}
- 修改: check_knowledge_archive() — 手动覆盖从文件读取
- 删除: 旧版全局变量+旧版函数(重复)

文件2: _gui_server.py
- GET /api/enforcement/ge7-level — 返回 override+audit_log+manual字段
- POST /api/enforcement/ge7-level — 接收 operator+reason, 调用set_ge7_level
- DELETE /api/enforcement/ge7-level — 清除覆盖恢复自动

文件3: _write_intent.py
- 修改: restrict/meltdown 输出 'G-E7 RESTRICT: 写操作被拦截'
- 修改: remind/warning 输出 '知识归档未完成(remind)，建议先归档'

文件4: pre-commit钩子(通过install_hook.py安装)
- .git/hooks/pre-commit
- .git/hooks/pre-commit.bat

### 未改(不需要改)
- cfa_agent.py: 消息跨平台(当前消息已无OpenCode引用,改不是本轮blocker)
