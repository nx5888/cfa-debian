# GUI全链路修复报告：监控中心 + 懒同步 + 向量化状态

**日期**: 2026-05-30  
**修复人**: AI Assistant  
**状态**: ✅ 已完成

---

## 问题清单

### 1. 监控中心 TAB 功能未实现（严重）
- **现象**: 健康评分显示 `--`，等级显示 `计算中...`，组件状态空白
- **根因**: Monitor 路由定义在 `app.mount("/", StaticFiles(...))` 之后（行5979-6340），被静态文件处理器拦截返回 404
- **修复**:
  1. 将 Monitor + Backup 模块（386行）从静态挂载之后移到之前
  2. 使用 `_cached_status()` 缓存层（30秒TTL + `run_in_executor`）优化 API 性能：首次 20s → 缓存 160ms
  3. 前端修复字段映射：`health_score` 转百分制、`overall_health` 映射中文等级、组件增加 `health` 字段、告警读取 `alerts_count`

### 2. 懒同步状态不显示（中等）
- **现象**: 向量 TAB 加载后懒同步显示"未启动"，点击"启动"报"已在运行中"
- **根因**: `loadVectorGovernance()` 未调用 `refreshLazySyncStatus()`，前端不知道后端已自启
- **修复**: 加入 `refreshLazySyncStatus()` 到 `loadVectorGovernance()`

### 3. 向量化进度不显示（中等）
- **现象**: 向量 TAB 加载后进度条区域不刷新
- **根因**: `loadVectorGovernance()` 未调用 `refreshVectorStatus()`
- **修复**: 加入 `refreshVectorStatus()` 到 `loadVectorGovernance()`

### 4. 页面恢复可见时定时器未重启
- **现象**: 切换回页面后状态不更新
- **根因**: `visibilitychange` 事件只清理定时器，未在页面恢复时重启
- **修复**: 增加 `else` 分支，页面可见时检查当前 TAB 并调用刷新函数

---

## 技术要点

### FastAPI 路由顺序陷阱
```python
# ❌ 错误：路由定义在静态挂载之后
app.mount("/", StaticFiles(...))  # 5673行
@app.get("/api/monitor/health")   # 5979行 → 被拦截404

# ✅ 正确：路由定义在静态挂载之前
@app.get("/api/monitor/health")   # 先定义路由
app.mount("/", StaticFiles(...))  # 最后挂载静态文件
```

### 状态 API 缓存模式
```python
async def api_endpoint():
    return await _cached_status("cache_key", 30, sync_fetch_function)
```

### 前端 TAB 按需加载完整性
```javascript
async function loadVectorGovernance() {
    await Promise.all([
        loadVectorStats(),
        loadL4Stats(),
        loadWatchedDirs(),
        loadWatchedDirsLog(),
        refreshVectorStatus(),      // 向量化进度
        refreshLazySyncStatus()     // 懒同步状态
    ]);
}
```

---

## 验证结果

| 功能 | 修复前 | 修复后 |
|------|--------|--------|
| 健康评分 | `--` | `80分` |
| 健康等级 | `计算中...` | `🟡 警告` |
| 组件状态 | 空白 | 5个组件卡片 |
| 告警列表 | `暂无告警` | `🟡 2 个警告 \| 🔴 0 个严重` |
| 懒同步状态 | `⏸️ 未启动` | `✅ 运行中` |
| 向量化进度 | 不显示 | `就绪 - 点击"开始向量化"按钮启动` |

---

## 待办

- [ ] 修复 Watchdog 8个未运行脚本（任务归档/超期分离/懒同步/闸门等）
- [ ] 验证修复后 Watchdog 健康数=12，告警数=0

---

## 修改文件

1. `D:\workspace\_memory_\tools\_gui_server.py`
   - 移动 Monitor/Backup 路由到静态挂载之前
   - 添加监控模块加载日志
   - Monitor API 添加缓存层

2. `D:\workspace\_memory_\tools\dist\gui\config.html`
   - `loadVectorGovernance()` 添加状态刷新
   - `visibilitychange` 添加页面恢复逻辑
   - `refreshMonitor()` 修复数据映射
