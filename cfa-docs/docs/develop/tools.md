# 工具链详解

> **更新时间**: 2026-06-18  
> **工具代码总量**: 18,765行  
> **工具文件数**: 400+个  
> **核心工具目录**: `tools/`

## 核心工具清单

### 1. 向量化系统

#### cnx_chroma.py - 向量化核心 v3.0
- **功能**: ChromaDB向量库管理（初始化/重建/查询/统计）
- **CLI**: `python cnx_chroma.py --init/--reset/--query/--stats`
- **Python API**:
  ```python
  from cnx_chroma import get_client, get_or_create_collection, add_entry, safe_count
  col = get_or_create_collection(get_client())
  cnt = safe_count(col)  # 索引损坏返回0不崩
  col.query(query_texts=["关键词"], n_results=5)
  ```
- **集合**: `cfa_memory`/`documents`/`cfa_signals`
- **源码**: `tools/cnx_chroma.py`

#### _ripple.py - 涟漪检索 v2
- **功能**: 两跳检索（向量→实体→关键词→合并排序）
- **CLI**: `python _ripple.py "问题" --n 3`
- **推荐**: 中文检索优先使用
- **源码**: `tools/_ripple.py`

#### _auto_index.py - 自动索引钩子
- **功能**: 文件变更自动触发向量化
- **CLI**: `python _auto_index.py --sync`
- **源码**: `tools/_auto_index.py`

#### _lazy_sync.py - 懒同步
- **功能**: 10分钟定时同步新文档
- **后台**: GUI启动后自动运行
- **源码**: `tools/_lazy_sync.py`

### 2. 闸门与执法系统

#### gate_daemon.py - 闸门守护进程
- **功能**: 30秒巡检核心文件完整性
- **自动重启**: 退出自动重启，端口冲突收养
- **PID管理**: 通过锁定文件防重复启动
- **源码**: `tools/gate_daemon.py`

#### _enforcement_monitor.py - 五道执法监控
- **功能**: 监控代码修改合规性
- **闸门链**: P1-P7过滤
- **源码**: `tools/_enforcement_monitor.py`

#### _gate_checker.py - 闸门检查器
- **功能**: 验证闸门状态
- **源码**: `tools/_gate_checker.py`

### 3. FCG认知循环

#### _fcg_engine.py - FCG引擎
- **功能**: 索引→检索→关联自动循环
- **触发**: 定时/事件驱动
- **源码**: `tools/_fcg_engine.py`

#### _fcg_gate.py - FCG循环闸门
- **功能**: 控制FCG循环频率和深度
- **源码**: `tools/_fcg_gate.py`

#### _fcg_conflict_handler.py - FCG矛盾处理
- **功能**: 处理知识冲突
- **源码**: `tools/_fcg_conflict_handler.py`

### 4. 认知与元认知

#### _meta_cognition.py - 元认知层
- **功能**: 审视认知过程本身
- **12项巡检**: 自动修复
- **源码**: `tools/_meta_cognition.py`

#### _self_awareness.py - 自我意识
- **功能**: 盘古身份认知与信任配置
- **版本**: v3.2
- **源码**: `tools/_self_awareness.py`

### 5. GUI与Web服务

#### _gui_server.py - GUI Web服务
- **规模**: 9,614行代码
- **API端点**: 264个
- **端口**: 8899
- **功能**: 
  - 静态文件服务（dist/gui/）
  - API路由（健康/状态/配置/RTS/授权）
  - 帮助文档挂载（/help → cfa-docs/docs/）
- **启动**: `python _gui_server.py` 或 `start_gui.bat`
- **源码**: `tools/_gui_server.py`

### 6. 配置与管理

#### _deps_check.py - 依赖检查
- **功能**: 管理Python依赖（替代pip install）
- **CLI**: `python _deps_check.py --fix`
- **铁律**: 禁止使用 `pip install`
- **源码**: `tools/_deps_check.py`

#### _check.py - 系统健康检查
- **功能**: 全面系统检查
- **CLI**: `python _check.py`
- **源码**: `tools/_check.py`

#### _cfa_write.py - 中文文件写入
- **功能**: 安全写入中文文件
- **铁律**: 中文文件必须使用此工具，禁用Edit工具
- **源码**: `tools/_cfa_write.py`

### 7. RTS实时信号系统

- **rts_core/**: RTS核心模块目录
- **功能**: 6维度信号处理（sentiment/northbound/sector_rotation等）
- **API**: `/api/rts/*` (18个端点)
- **状态**: 当前未启用（rts_enabled: false）

### 8. 安全与授权

#### _license_enforcer.py - 授权强制执行
- **功能**: 硬件绑定+签名验证
- **版本**: v3.2
- **源码**: `tools/_license_enforcer.py`

#### _honeypot.py - 蜜罐系统
- **功能**: 诱捕恶意访问
- **端口**: 2121, 2222, 2323等
- **源码**: `tools/_honeypot.py`

### 9. 知识管理

#### _auto_memory_trigger.py - 记忆触发器
- **功能**: 自动触发记忆检索
- **源码**: `tools/_auto_memory_trigger.py`

#### _memory_tags.py - 记忆标签系统
- **功能**: 知识分类与标记
- **源码**: `tools/_memory_tags.py`

### 10. 监控与告警

#### _alert_orchestrator.py - 告警编排器
- **功能**: 60秒批量推送企业微信
- **源码**: `tools/_alert_orchestrator.py`

#### _perception.py - 感知层
- **功能**: psutil系统监控
- **采样**: 60秒滑动窗口
- **源码**: `tools/_perception.py`

## 工具调用示例

### 向量化操作
```powershell
# 查看向量库统计
deps_tools\python\python.exe tools\cnx_chroma.py --stats

# 测试涟漪检索
deps_tools\python\python.exe tools\_ripple.py "内存优化" --n 5

# 手动触发索引
deps_tools\python\python.exe tools\_auto_index.py --sync
```

### 系统检查
```powershell
# 健康检查
deps_tools\python\python.exe tools\_check.py

# 闸门验证
curl.exe http://localhost:8899/api/gate/verify
```

### API调用
```powershell
# 查看系统状态
curl.exe http://localhost:8899/api/agent/full-status

# 查看RTS状态
curl.exe http://localhost:8899/api/rts/status

# 查看健康评分
curl.exe http://localhost:8899/api/health
```

## 工具分类统计

| 类别 | 文件数 | 代码行数 | 说明 |
|------|--------|----------|------|
| 向量化系统 | 15+ | 3,000+ | ChromaDB/涟漪检索/索引 |
| 闸门执法 | 10+ | 2,500+ | 守护进程/监控/验证 |
| FCG循环 | 8+ | 1,800+ | 引擎/闸门/冲突处理 |
| 认知系统 | 12+ | 2,200+ | 元认知/自我意识/记忆 |
| GUI服务 | 5+ | 10,000+ | Web服务/前端/配置 |
| RTS系统 | 20+ | 4,000+ | 信号处理/裁决/反馈 |
| 安全授权 | 8+ | 1,500+ | 许可证/蜜罐/防御 |
| 其他工具 | 300+ | 5,000+ | 辅助工具/脚本 |
| **总计** | **400+** | **18,765** | |

## 工具开发规范

1. **类型注解**: 所有函数必须带类型签名
2. **异步**: I/O操作用async/await
3. **异常**: 禁止裸except
4. **依赖**: 禁止pip install，用 `_deps_check.py --fix`
5. **中文文件**: 必须用 `_cfa_write.py`
6. **代码验证**: 改.py后必须 `py_compile` + `_code_validation`
7. **G-E7归档**: 每次修改必须归档

## 工具测试

```powershell
# 测试单个工具
deps_tools\python\python.exe tools\_ripple.py "测试关键词"

# 测试API端点
curl.exe http://localhost:8899/api/health

# 测试向量化
deps_tools\python\python.exe tools\cnx_chroma.py --query "CFA架构"
```

## 源码位置

所有工具位于: `tools/` 目录

核心工具源码行号参考（在 `_gui_server.py` 中）:
- 健康API: L1312
- Agent状态: L1970-2011
- RTS系统: L2062-2200
- 授权系统: L1560-1724
- 配置管理: L2019-2044

---

**维护者**: BossR  
**文档版本**: v1.0  
**最后更新**: 2026-06-18
