## G-E7 手动级别覆盖升级(第3轮送审)

### 第2轮审计 Must-Fix 修复对照

#### Must-Fix#1 [高危] 增加读取锁
- 新增 _locked_read_json() 函数: Windows用msvcrt.LK_NBRLCK(共享读锁), Linux用fcntl.LOCK_SH
- 新增 _locked_write_json() 函数: Windows用msvcrt.LK_NBLCK(排他写锁), Linux用fcntl.LOCK_EX
- _load_ge7_override() 改为使用 _locked_read_json()
- _save_ge7_override() 改为使用 _locked_write_json()
- 锁获取失败时降级(不阻塞),仍尝试读写

#### Must-Fix#2 [高危] 参数清洗与限长
- 新增 _sanitize_param(value, max_len, field_name) 通用清洗函数
- operator: 截断64字符 + 移除控制字符(保留\t\n\r)
- reason: 截断512字符 + 移除控制字符
- set_ge7_level() 和 _save_ge7_override() 入口都做清洗

#### Must-Fix#3 [高危] 定义IO故障降级策略
- 新增全局标志 _GE7_IO_FAILURE (初始False)
- _save_ge7_override() 写入失败时设置 _GE7_IO_FAILURE=True,抛出 RuntimeError
- check_knowledge_archive() 检查 _GE7_IO_FAILURE,如为True返回level=meltdown,ok=False
- 写入成功后清除标志
- 审计日志写入失败用 try/except 隔离(不影响主流程)

### 额外优化(对应第2轮建议项)
- 审计日志自动轮转: 超过5MB时归档为.jsonl.1
- 审计日志读取用尾部seek(限制读取窗口约limit*300字节),防大文件全量加载
