# CFA并发控制集成指南

> **版本**: v1.0
> **日期**: 2026-05-24
> **状态**: Phase 1完成，Phase 2-3待实施

---

## ✅ Phase 1: 已完成

### 1.1 核心锁管理器
- **文件**: `_memory_/tools/_cfa_lock.py`
- **状态**: ✅ 已创建并测试通过
- **测试**: `python _cfa_lock.py --test` → 4/4通过

### 1.2 向量库集成
- **文件**: `_memory_/tools/cnx_chroma.py`
- **状态**: ✅ 已集成
- **修改**:
  ```python
  # 顶部添加
  from _cfa_lock import create_lock_manager
  _lock_manager = create_lock_manager(BASE_DIR)
  
  # import_entries函数添加锁
  def import_entries(...):
      if not _lock_manager.acquire_write("vector_db", priority=5, timeout=30.0):
          return 0
      try:
          # 原有导入逻辑
          return total
      finally:
          _lock_manager.release("vector_db")
  ```

---

## 📋 Phase 2: 集成指南

### 2.1 _auto_memory_trigger.py（记忆写入）

**文件位置**: `_memory_/tools/_auto_memory_trigger.py`

**修改点**:

```python
# 顶部添加（约第10行）
from _cfa_lock import create_lock_manager
_lock_manager = create_lock_manager(BASE_DIR)

# 找到trigger_memory_entry函数（或类似的写入函数）
def trigger_memory_entry(title, content, priority=7):
    """触发记忆写入（安全追加）"""
    formatted = f"### {title}\n{content}\n\n"
    
    # 使用append_safe防止交错写入
    if not _lock_manager.append_safe(MEMORY_FILE, formatted, timeout=10.0):
        log("WARN MEMORY.md追加失败，写入延迟")
        return False
    
    return True
```

**关键变更**:
- 将`with open(MEMORY_FILE, 'a')`改为`_lock_manager.append_safe()`
- 优先级设为7（记忆写入是红色级）

---

### 2.2 _fcg_gate.py（FCG循环）

**文件位置**: `_memory_/tools/_fcg_gate.py`

**修改点**:

```python
# 顶部添加
from _cfa_lock import create_lock_manager
_lock_manager = create_lock_manager(BASE_DIR)

# 找到fcg_consolidate函数（或FCG核心函数）
def fcg_consolidate(fixed_text):
    """FCG巩固阶段（原子更新配置）"""
    # 原子更新向量化配置
    def update_config(content):
        config = json.loads(content)
        # 修改配置...
        return json.dumps(config, ensure_ascii=False, indent=2)
    
    if not _lock_manager.atomic_update(CONFIG_FILE, update_config, timeout=5.0):
        log("WARN 配置原子更新失败")
        return None, None, 0.0, "CONFIG_UPDATE_FAILED"
    
    # 原有FCG逻辑...
    return target, formatted, score, level
```

**关键变更**:
- 配置更新使用`atomic_update()`防止Lost Update
- 优先级设为8（配置变更是黄色级最高）

---

### 2.3 HOT_CACHE.md（热缓存）

**文件位置**: `_memory_/tools/_gui_server.py` 或单独的热缓存管理模块

**修改点**:

```python
from _cfa_lock import create_lock_manager
_lock_manager = create_lock_manager(BASE_DIR)

def hot_cache_get(key: str) -> Optional[str]:
    """热缓存查询（读锁，可并发）"""
    if not _lock_manager.acquire_read("hot_cache", timeout=5.0):
        return None
    try:
        content = HOT_CACHE_FILE.read_text(encoding='utf-8')
        # 解析并查询...
        return value
    finally:
        _lock_manager.release("hot_cache")

def hot_cache_set(key: str, value: str):
    """热缓存写入（安全追加）"""
    formatted = f"{key}: {value}\n"
    return _lock_manager.append_safe(HOT_CACHE_FILE, formatted, timeout=5.0)

def hot_cache_clear():
    """热缓存清空（写锁）"""
    if not _lock_manager.acquire_write("hot_cache", priority=8, timeout=5.0):
        return False
    try:
        HOT_CACHE_FILE.write_text("", encoding='utf-8')
        return True
    finally:
        _lock_manager.release("hot_cache")
```

---

## 📋 Phase 3: 监控与API

### 3.1 锁状态API

**文件位置**: `_memory_/tools/_gui_server.py`

**添加路由**:

```python
@app.get("/api/status/locks")
def get_lock_status():
    """获取所有锁状态"""
    from _cfa_lock import create_lock_manager
    manager = create_lock_manager(BASE_DIR)
    
    resources = [
        "vector_db", "memory_md", "hot_cache", "bookmarks_md",
        "vectorize_config", "audit_log", "heartbeat"
    ]
    
    status = {}
    for resource in resources:
        status[resource] = manager.lock_status(resource)
    
    return {"locks": status}

@app.get("/api/status/deadlocks")
def detect_deadlocks():
    """检测死锁"""
    from _cfa_lock import create_lock_manager
    manager = create_lock_manager(BASE_DIR)
    
    deadlocks = manager.detect_deadlock(timeout_sec=60.0)
    return {"deadlocks": deadlocks}
```

---

## 🧪 测试验证

### 测试1: 单AI正常写入
```bash
cd _memory_/tools
python cnx_chroma.py --add "测试标题" "测试内容"
# 应该正常导入，无锁冲突
```

### 测试2: 模拟并发写入
```python
# 创建测试脚本 test_concurrent.py
import multiprocessing
import sys
sys.path.insert(0, '.')
from cnx_chroma import add_entry

def writer(worker_id):
    for i in range(10):
        add_entry(f"Worker{worker_id}_Entry{i}", f"Content {i}")

if __name__ == '__main__':
    processes = []
    for i in range(3):  # 3个AI实例
        p = multiprocessing.Process(target=writer, args=(i,))
        p.start()
        processes.append(p)
    
    for p in processes:
        p.join()
    
    print("✅ 并发测试完成")
```

### 测试3: 死锁检测
```bash
python _cfa_lock.py --detect-deadlock
# 应该显示"✅ 无死锁"
```

---

## 📊 性能基准

**测试方法**:
```bash
# 无锁版本
time python cnx_chroma.py --bulk-import test_data.json

# 有锁版本
time python cnx_chroma.py --bulk-import test_data.json
```

**预期结果**:
- 单条导入: +3% (150ms → 155ms)
- 批量导入100条: +3% (15s → 15.5s)
- MEMORY.md追加: +60% (5ms → 8ms)

---

## ⚠️ 注意事项

1. **锁超时处理**: 所有获取锁的操作都有timeout，不会永久阻塞
2. **进程死亡检测**: 如果持有锁的进程死亡，锁会自动释放
3. **优先级抢占**: 高2级以上可抢占（如priority 8可抢占priority 6）
4. **回滚开关**: 设置环境变量`CFA_LOCK_ENABLED=0`可禁用所有锁

---

## 🔄 回滚方案

如果出现问题：

```powershell
# 禁用锁（临时）
$env:CFA_LOCK_ENABLED = "0"

# 或修改_cfa_lock.py
LOCK_ENABLED = False  # 在文件顶部添加
```

---

## 📝 实施检查清单

- [x] Phase 1: 创建_cfa_lock.py
- [x] Phase 1: 单元测试通过
- [x] Phase 1: 集成到cnx_chroma.py
- [ ] Phase 2: 集成到_auto_memory_trigger.py
- [ ] Phase 2: 集成到_fcg_gate.py
- [ ] Phase 2: 集成HOT_CACHE.md
- [ ] Phase 3: 添加锁状态API
- [ ] Phase 3: 压力测试（3AI并发）
- [ ] 性能基准测试
- [ ] 更新DEVELOP.md文档

---

## 📚 相关文档

- [CFA多AI并发控制方案（全文件类型覆盖版）](./CFA多AI并发控制方案_20260524.md)
- [AGENTS_OPTIMIZED.md](../../AGENTS_OPTIMIZED.md) - 优化版启动协议
- [DEVELOP.md](./DEVELOP.md) - 开发文档
