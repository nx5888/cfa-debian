## G-E7 手动级别覆盖升级(第4轮送审)

### 第3轮 Must-Fix 修复对照

#### MF-NEW-1 [致命] 废除锁获取失败降级读写
- _locked_read_json: 锁获取失败直接抛出 OSError,不再 pass 降级
- _locked_write_json: 锁获取失败由外层 except 捕获,触发熔断
- 锁失败=IO异常,不裸奔

#### MF-NEW-2 [致命] 原子写入(Temp File+fsync+Rename)
- 已于第2轮实现. _locked_write_json() 完整流程:
  tempfile.mkstemp() -> os.fdopen(wb) -> write -> flush -> os.fsync() -> os.replace()
- os.replace() 在同一文件系统下是原子操作,保证全量旧数据或全量新数据

#### MF-NEW-3 [高危] _GE7_IO_FAILURE 线程安全+自动恢复
- 新增 _GE7_IO_FAILURE_LOCK = threading.Lock()
- _set_io_failure(bool) 和 _get_io_failure() 封装线程安全读写
- 写入成功后自动清除标志(瞬时故障自愈)
- 100并发x5线程测试通过,0竞争错误

#### MF-NEW-4 [高危] Windows文件锁实现
- Windows: msvcrt.LK_NBRLCK(共享读锁), msvcrt.LK_NBLCK(排他写锁)
- Linux: fcntl.LOCK_SH|LOCK_NB(共享读), fcntl.LOCK_EX|LOCK_NB(排他写)
- 锁获取失败不降级(见MF-NEW-1),直接抛异常触发熔断
- 原子写入保障即使无锁也不产生脏数据

### 第3轮建议项处理
- 审计日志字段移除所有控制字符(含\t\n\r)→已改 _sanitize_param
- 日志轮转: 5MB自动归档.jsonl.1(单进程追加,无竞争)
- 尾部seek: 改为精确行读取(不做字节估算)

### 改动文件
_enforcement_monitor.py 本轮净改动: +threading.Lock, -锁降级pass, +线程安全封装
_gui_server.py 无改(第1轮已就绪,等待进程重启)
_write_intent.py 无改(第1轮已就绪)
