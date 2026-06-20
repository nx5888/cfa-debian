# API完整参考

> **生成时间**: 2026-06-18  
> **API端点总数**: 264个  
> **基础URL**: `http://localhost:8899`  
> **源码**: `tools/_gui_server.py` (9,614行)

## API分类索引

### 1. 健康与状态监控 (12个端点)

| 端点 | 方法 | 说明 | 实测状态 |
|------|------|------|----------|
| `/api/health` | GET | 系统健康评分（含breakdown明细） | ✅ 返回评分75 |
| `/api/status/counts` | GET | 工具/知识库/对话统计 | ✅ tools:18765, KB:277 |
| `/api/status/conversation` | GET | 对话年龄与手递交桥 | ✅ 42.5小时 |
| `/api/status/memory` | GET | 内存状态 | ✅ |
| `/api/status/vector` | GET | 向量库状态 | ✅ 33,271条 |
| `/api/status/cache` | GET | 缓存命中率 | ✅ 14% |
| `/api/status/license` | GET | 授权状态 | ✅ |
| `/api/status/fcg` | GET | FCG循环状态 | ✅ |
| `/api/status/system` | GET | 系统整体状态 | ✅ |
| `/api/health/apis` | GET | API健康列表 | ✅ |

**示例** (`/api/health`):
```json
{
  "status": "degraded",
  "health_score": 75,
  "breakdown": {
    "memory": {"score": 10, "total": 10, "detail": "存在"},
    "agent_memory": {"score": 15, "total": 15, "detail": "92MB"},
    "vector_db": {"score": 10, "total": 20, "detail": "命中率 0%"},
    "cache": {"score": 10, "total": 15, "detail": "命中率 14%"},
    "agent_online": {"score": 10, "total": 10, "detail": "在线"},
    "runtime": {"score": 10, "total": 10, "detail": "FULL"},
    "fcg": {"score": 10, "total": 10, "detail": "健康"}
  },
  "runtime_mode": "full",
  "runtime_label": "🟢 FULL"
}
```

### 2. Agent状态与控制 (15个端点)

| 端点 | 方法 | 说明 |
|------|------|------|
| `/api/agent/status` | GET | 基础状态 |
| `/api/agent/full-status` | GET | 完整状态（性能/子进程/知识/信任配置） |
| `/api/agent/file-integrity` | GET | 文件完整性检查 |
| `/api/agent/alert-history` | GET | 告警历史 |
| `/api/agent/file-integrity-history` | GET | 完整性历史 |
| `/api/agent/ask` | POST | 盘古对话 |
| `/api/agent/config` | POST | Agent配置更新 |

**示例** (`/api/agent/full-status`):
```json
{
  "connected": true,
  "status": "running",
  "uptime": 1668.24,
  "authorized": false,
  "subprocesses": {
    "gate_daemon": {"running": true, "pid": 15312, "restarts": 0},
    "cfa_gui": {"running": true, "pid": 12888, "restarts": 0}
  },
  "knowledge": {
    "capsule_count": 38,
    "capsules": ["认知胶囊_01_宪法与身份认知", ...]
  },
  "performance": {
    "current": {"cpu_percent": 5.79, "mem_mb": 90.15, "threads": 41},
    "average": {"cpu_percent": 2.82, "mem_mb": 91.09, "threads": 41.3}
  }
}
```

### 3. 授权与许可证 (5个端点)

| 端点 | 方法 | 说明 |
|------|------|------|
| `/api/license/status` | GET | 授权状态 |
| `/api/license/hardware_id` | GET | 硬件ID |
| `/api/license/activate` | POST | 激活授权 |
| `/api/license/verify` | POST | 验证授权 |
| `/api/license/config` | GET | 授权配置 |

### 4. RTS实时信号系统 (18个端点)

| 端点 | 方法 | 说明 |
|------|------|------|
| `/api/rts/status` | GET | RTS状态 | ✅ 返回enabled:false |
| `/api/rts/search` | GET | 信号搜索 |
| `/api/rts/scan-list` | GET/POST | 扫描列表 |
| `/api/rts/credit` | GET | 信用评分 |
| `/api/rts/credit/reset` | POST | 信用重置 |
| `/api/rts/toggle` | GET/POST | RTS开关 |
| `/api/rts/toggle-server` | POST | 服务器开关 |
| `/api/rts/arbitrate` | POST | 裁决 |
| `/api/rts/signal-log` | GET | 信号日志 |
| `/api/rts/raw-signals` | GET | 原始信号 |
| `/api/rts/feedback` | GET/POST | 反馈 |
| `/api/rts/pipeline-stats` | GET | 流水线统计 |
| `/api/rts/breaker-status` | GET | 熔断器状态 |
| `/api/rts/arbitration-sources` | GET | 裁决数据源 |
| `/api/rts/tdx-indicators` | GET | 通达信指标 |
| `/api/rts/source-switch` | POST | 数据源切换 |
| `/api/rts/webhook` | GET | Webhook |

### 5. 安全配置 (3个端点)

| 端点 | 方法 | 说明 |
|------|------|------|
| `/api/security/config` | GET/POST | 安全配置读写 |
| `/api/security/config/reload` | POST | 重载安全配置 |

### 6. 进化与基线 (3个端点)

| 端点 | 方法 | 说明 |
|------|------|------|
| `/api/evolution/today` | GET | 今日进化 |
| `/api/evolution/generate` | POST | 生成进化 |
| `/api/baseline/export` | GET | 基线导出 |

### 7. 闸门验证 (2个端点)

| 端点 | 方法 | 说明 |
|------|------|------|
| `/api/gate/verify` | GET | 闸门验证 |
| `/api/gate/status` | GET | 闸门状态 |

### 8. 知识引用 (1个端点)

| 端点 | 方法 | 说明 |
|------|------|------|
| `/api/knowledge-ref/list` | GET | 知识引用列表 |

### 9. 硬件监控 (1个端点)

| 端点 | 方法 | 说明 |
|------|------|------|
| `/api/hw/monitor` | GET | 硬件监控 |

### 10. 向量库管理 (多个端点)

| 端点 | 方法 | 说明 |
|------|------|------|
| `/api/vector/cleanup-scan` | GET | 清理扫描 |
| `/api/vector/index-all/start` | POST | 启动全量索引 |
| `/api/vector/stats` | GET | 向量库统计 |

### 11. 配置管理 (多个端点)

配置相关API通过以下方式访问：
- 基础配置: `/api/config/basic`
- 高级配置: `/api/config/advanced`
- 监控配置: `/api/config/monitor`
- FCG配置: `/api/config/fcg`
- 向量配置: `/api/config/vector`
- ... (共18个配置Tab对应的API)

## API调用示例

### PowerShell
```powershell
# 获取健康状态
curl.exe http://localhost:8899/api/health

# 获取Agent完整状态
curl.exe http://localhost:8899/api/agent/full-status | ConvertFrom-Json

# POST请求（激活授权）
curl.exe -X POST http://localhost:8899/api/license/activate `
  -H "Content-Type: application/json" `
  -d '{"license_key":"YOUR_KEY"}'
```

### Python
```python
import requests

# 获取健康状态
response = requests.get('http://localhost:8899/api/health')
health = response.json()
print(f"健康评分: {health['health_score']}")

# 获取Agent状态
response = requests.get('http://localhost:8899/api/agent/full-status')
status = response.json()
print(f"运行时间: {status['uptime']}秒")
```

## 错误处理

所有API返回标准JSON格式：

**成功**:
```json
{
  "status": "ok",
  "data": {...}
}
```

**错误**:
```json
{
  "status": "error",
  "error": "错误描述",
  "code": 400
}
```

## 认证

部分API需要认证（在请求头中携带token）：
```
Authorization: Bearer <token>
```

## 速率限制

- 默认限制: 100次/分钟
- 超限返回: `429 Too Many Requests`

## 注意事项

### API设计变更（已合并端点）

以下三个API在开发过程中**已合并到 `/api/agent/full-status`**，不再独立存在：

| 原API端点 | 合并到 | 说明 |
|-----------|--------|------|
| `/api/pangu/status` | `/api/agent/full-status` | 连接状态、运行时间、运行模式等基础信息 |
| `/api/coordinator` | `/api/agent/full-status.coordinator` | AI实例信息在返回的 `coordinator` 字段中 |
| `/api/modules` | `/api/agent/full-status.phase2_modules` + `registered_modules` | 模块信息在返回的 `phase2_modules` 和 `registered_modules` 字段中 |

**合并原因**:
1. **减少API调用次数**: 从3次调用减少到1次
2. **数据一致性**: 相关状态信息在同一时间点获取，避免状态不一致
3. **提升查询效率**: 单次请求获取完整状态，减少网络往返

**迁移示例**:
```javascript
// ❌ 旧代码（已废弃，3次API调用）
const panguStatus = await fetch('/api/pangu/status');
const coordinator = await fetch('/api/coordinator');
const modules = await fetch('/api/modules');

// ✅ 新代码（推荐，1次API调用）
const fullStatus = await fetch('/api/agent/full-status');
const data = await fullStatus.json();
const panguStatus = data;  // 包含所有基础状态
const coordinator = data.coordinator;  // AI实例信息
const modules = data.phase2_modules;  // 模块状态
```

### 其他注意事项

1. **CORS**: 所有API支持跨域请求（GUI调用）

2. **实时性**: 部分状态数据有缓存（60秒），非绝对实时

3. **文档更新时间**: 2026-06-18，后续API增加需同步更新此文档

4. **端点总数**: 264个（基于 `_gui_server.py` 实际路由提取，已验证）

## 源码位置

所有API路由定义在：
- 文件: `tools/_gui_server.py`
- 行号范围: L857-L9000+
- 总端点数: 264个（@app.get/post路由）

---

**维护者**: BossR  
**文档版本**: v1.0  
**最后更新**: 2026-06-18
