# 审计方案：CFA Dashboard 四大功能补充（实际源码）

## 文件清单
修改涉及 4 个文件：
- `tools/cnx_chroma.py` —— 向量统计挂接
- `tools/_gui_server.py` —— 健康失分明细 + 监控目录排除
- `tools/dist/gui/index.html` —— Dashboard 界面
- `tools/dist/gui/config.html` —— 监控目录管理界面

---

## 1. cnx_chroma.py —— 向量命中统计挂接

在 `query()` 函数返回前，插入 `record_hit()/record_miss()` 调用。实际新增代码（上下文完整）：

```python
    # 最终排序
    all_entries.sort(key=lambda x: x["score"], reverse=True)
    final_entries = all_entries[:n_results]
    
    # ── 向量命中统计 ──
    try:
        from _vector_stats import record_hit, record_miss
        if final_entries:
            record_hit()
        else:
            record_miss()
    except Exception:
        pass  # 统计模块未就绪时静默
    
    return {"total": len(final_entries), "entries": final_entries}
```

---

## 2. _gui_server.py —— health 响应中添加 breakdown 明细

在 `/api/health` 的 `_fetch_health_sync()` 函数中，健康分计算完毕、`overall` 判定之后插入。实际新增代码：

```python
    overall = "healthy" if h >= 80 else "degraded" if h >= 40 else "down"

    # ── 明细：让 Dashboard 能显示失分项 ──
    breakdown = {
        "memory": {"score": (5 if memory_exists else 0) + (5 if memory_files > 0 else 0), "total": 10,
                    "detail": "存在" if memory_exists else "不存在"},
        "agent_memory": {"score": 15 if agent_metrics and ag_mb < 2048 else (10 if agent_metrics and ag_mb < 3072 else (5 if agent_metrics else 0)), "total": 15,
                         "detail": f"{agent_metrics['working_set_mb']:.0f}MB" if agent_metrics else "无进程"},
        "vector_db": {"score": (10 if vector_exists else 0) + (10 if vector_hit_rate is not None and vector_hit_rate > 50 else (5 if vector_hit_rate is not None and vector_hit_rate > 10 else (0 if vector_hit_rate is not None else 0))), "total": 20,
                      "detail": f"命中率 {vector_hit_rate}%" if vector_hit_rate is not None else "未查询"},
        "cache": {"score": (5 if cache_exists else 0) + (10 if cache_hit_rate > 50 else (5 if cache_hit_rate > 10 else 0)), "total": 15,
                  "detail": f"命中率 {cache_hit_rate}%"},
        "agent_online": {"score": 10 if agent_metrics else 0, "total": 10,
                         "detail": "在线" if agent_metrics else "离线"},
        "runtime": {"score": mode_pts, "total": 10,
                    "detail": mode.label},
        "fcg": {"score": 10 if fcg_healthy else 0, "total": 10,
                "detail": "健康" if fcg_healthy else "未运行/超时"},
    }

    result = {
        "status": overall,
        "health_score": min(h, 100),
        "breakdown": breakdown,
        # ……其余字段不变……
```

---

## 3. _gui_server.py —— 监控目录排除路径

### 3a) 新增辅助函数 `_filter_excluded()`

在 `load_watched_dirs_config()` 之前插入：

```python
def _filter_excluded(paths: list, exclude_patterns_str: str) -> list:
    """根据排除模式列表过滤文件路径"""
    if not exclude_patterns_str:
        return paths
    exclude_pats = [p.strip() for p in exclude_patterns_str.split(",") if p.strip()]
    if not exclude_pats:
        return paths
    import fnmatch
    out = []
    for p in paths:
        skip = False
        for ex in exclude_pats:
            if fnmatch.fnmatch(str(p), ex):
                skip = True
                break
            # 排除目录名匹配：路径中任意部分匹配
            parts = set(str(p).replace("\\", "/").split("/"))
            for part in parts:
                if fnmatch.fnmatch(part, ex):
                    skip = True
                    break
            if skip:
                break
        if not skip:
            out.append(p)
    return out
```

### 3b) POST `/api/vector/watched-dirs` 添加 `exclude_patterns`

新增三行：
```python
        exclude_patterns = data.get("exclude_patterns", "").strip()
        # ……存储时增加字段：
        "exclude_patterns": exclude_patterns,
        # ……日志时增加排除信息：
        if exclude_patterns:
            log_msg += f" (排除: {exclude_patterns})"
```

### 3c) GET `/api/vector/watched-dirs` 文件计数应用排除

```python
                        # 排除过滤
                        files = _filter_excluded(files, dir_info.get("exclude_patterns", ""))
                        count += len(files)
```

### 3d) POST `/api/vector/watched-dirs/{dir_id}/scan` 应用排除

```python
        exclude_pats = dir_info.get("exclude_patterns", "")
        if exclude_pats:
            before = len(new_files)
            new_files = _filter_excluded(new_files, exclude_pats)
            skipped = before - len(new_files)
            if skipped > 0:
                add_watched_dir_log(f"  排除 {skipped} 个文件/目录")
```

### 3e) PUT `/api/vector/watched-dirs/{dir_id}` 支持更新排除

```python
        dir_info["enabled"] = enabled
        # 可选更新字段
        if "exclude_patterns" in data:
            dir_info["exclude_patterns"] = data["exclude_patterns"].strip()
        if "pattern" in data and data["pattern"].strip():
            dir_info["pattern"] = data["pattern"].strip()
        if "recursive" in data:
            dir_info["recursive"] = bool(data["recursive"])
```

---

## 4. index.html —— Dashboard 健康失分明细 + 内存合并一排

### 4a) CSS 新增样式

```css
/* 健康失分明细 - 横向一排小标签 */
.health-breakdown {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    margin-top: 10px;
    padding: 10px 0;
}
.hb-item {
    font-size: 12px;
    padding: 2px 10px;
    border-radius: 12px;
    display: inline-flex;
    align-items: center;
    gap: 4px;
    font-weight: 500;
}
.hb-ok { background: #e8f5e9; color: #2e7d32; }
.hb-warn { background: #fff3e0; color: #e65100; }
.hb-fail { background: #fbe9e7; color: #c62828; }

/* 内存合并一排 */
.memory-row {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 20px;
    margin-bottom: 25px;
}
```

### 4b) HTML 结构 —— 健康度 + 内存并排

```html
<!-- 健康度 -->
<div class="health-section">
    <div class="health-status">
        <span class="health-indicator" id="healthIndicator">&#x1F7E2;</span>
        <span class="health-text">系统健康: <span class="health-score" id="healthScore">0%</span></span>
    </div>
    <div class="health-bar">
        <div class="health-bar-fill" id="healthBarFill" style="width: 0%"></div>
    </div>
    <div class="health-breakdown" id="healthBreakdown"></div>
</div>

<!-- 内存合并一排 -->
<div class="memory-row">
    <div class="memory-section">
        <div class="memory-header">
            <span class="memory-label">Agent 进程内存</span>
            <span class="memory-value" id="memoryWatermark">-- MB</span>
        </div>
        <div class="memory-bar-bg">
            <div class="memory-bar-fill" id="memoryBarFill" style="width: 0%"></div>
        </div>
    </div>
    <div class="memory-section">
        <div class="memory-header">
            <span class="memory-label">GUI 虚拟内存</span>
            <span class="memory-value" id="guiMemoryWatermark">-- MB</span>
        </div>
        <div class="memory-bar-bg">
            <div class="memory-bar-fill" id="guiMemoryBarFill" style="width: 0%"></div>
        </div>
    </div>
</div>
```

### 4c) JS —— 健康失分明细渲染

```javascript
                // 健康失分明细
                const bd = healthR.value.breakdown;
                if (bd) {
                    const labels = {
                        memory: '记忆系统',
                        agent_memory: 'Agent内存',
                        vector_db: '向量命中',
                        cache: '缓存命中',
                        agent_online: 'Agent在线',
                        runtime: '运行态',
                        fcg: 'FCG活跃'
                    };
                    let hbHtml = '';
                    for (const [key, item] of Object.entries(bd)) {
                        const cls = item.score >= item.total ? 'hb-ok' : (item.score > 0 ? 'hb-warn' : 'hb-fail');
                        const icon = item.score >= item.total ? '✅' : (item.score > 0 ? '⚠️' : '❌');
                        hbHtml += `<span class="hb-item ${cls}">${icon} ${labels[key]||key} ${item.score}/${item.total}</span>`;
                    }
                    document.getElementById('healthBreakdown').innerHTML = hbHtml;
                }
```

---

## 5. config.html —— 监控目录 UI 新增排除

### 5a) 表单新增排除输入框

```html
<input type="text" id="watched-dir-exclude" placeholder="排除（如：__pycache__,node_modules）" style="padding: 8px; border: 1px solid #ddd; border-radius: 6px;">
```

### 5b) 表头新增「排除」列

```html
<th style="padding: 10px; text-align: left;">排除</th>
<!-- colspan 从 5 变为 6 -->
```

### 5c) JS `addWatchedDir()` 发送 exclude_patterns

```javascript
async function addWatchedDir() {
    const path = document.getElementById('watched-dir-path').value.trim();
    const pattern = document.getElementById('watched-dir-pattern').value.trim() || '*.md';
    const recursive = document.getElementById('watched-dir-recursive').checked;
    const excludePatterns = document.getElementById('watched-dir-exclude').value.trim();
    // ……rest unchanged, body中多了 exclude_patterns: excludePatterns
```

### 5d) JS `loadWatchedDirs()` 渲染排除列

```javascript
<td style="padding: 10px; font-size: 11px; color: #888;">${dir.exclude_patterns ? dir.exclude_patterns : '—'}</td>
```

---

## 审计重点

1. **向量统计挂接**：`try/except` 包裹导入和调用，统计模块未就绪时静默降级——是否存在遗漏？`record_hit()/record_miss()` 是否线程安全？
2. **health breakdown 一致性**：各维度得分之和是否与总分 `h` 的逻辑对齐？例如 `memory` = 文件是否存在(5) + 文件数>0(5) = 10，而实际计分 `h` 中 memory 同为 10 分，是否完全对应？
3. **排除过滤安全性**：`fnmatch.fnmatch(str(p), ex)` 中 ex 为用户输入，是否存在路径遍历/注入风险？`parts = set(str(p).replace(...)/split("/"))` 中的目录名匹配是否可能误杀？`exclude_patterns` 空字符串时是否正常降级？
4. **内存合并一排**：`.memory-row` 的 `grid-template-columns: 1fr 1fr` 在小屏幕（移动端）是否可能出现溢出/折叠问题？
5. **GUI 基础设施注册原则**：所有新功能是否都注册在**现有**页面和 API 中？是否**没有**新建独立页面或 Tab？
