# 执行模式详解

> **更新时间**: 2026-06-18  
> **源码**: `tools/_gui_server.py` + `config/settings.json`

## 三种执行模式

CFA数字盘古支持三种执行模式，通过GUI或配置文件切换：

### 1. MG模式（强制闸门模式）

**特征**:
- 所有操作必须经过审批
- 适合高安全要求场景
- 默认模式

**工作流程**:
```
用户请求 → 闸门检查 → 审批通道 → 执行/拒绝
                    ↓
              企业微信/MG文本
```

**配置**:
```json
{
  "mode": "mg",
  "approval_required": true,
  "approval_channels": ["wechat", "mg_text"]
}
```

### 2. 野生模式（AUTONOMOUS）

**特征**:
- 完全自主，无需审批
- 适合开发/测试环境
- 盘古自行决策

**工作流程**:
```
用户请求 → 自主决策 → 直接执行
```

**配置**:
```json
{
  "mode": "autonomous",
  "approval_required": false
}
```

**实测状态** (2026-06-18):
```json
{
  "authority": {
    "authority": "autonomous",
    "gui_connected": true,
    "gui_session_id": "57911128",
    "last_heartbeat_age": 3.24,
    "heartbeat_timeout": 300
  }
}
```

### 3. 混合模式

**特征**:
- 关键操作需审批
- 日常操作自主执行
- 平衡安全与效率

**触发条件**:
- CPU < 45% → 豁免模式（自主）
- CPU > 70% → 降级模式（需审批）
- 内存 < 80% → 豁免模式
- 内存 > 84.5% → 降级模式

**配置**:
```json
{
  "mode": "auto",
  "auto_thresholds": {
    "cpu_exempt_below": 45,
    "cpu_drop_above": 70,
    "mem_exempt_below": 80,
    "mem_drop_above": 84.5
  }
}
```

## 模式切换

### GUI切换
1. 访问 `http://localhost:8899`
2. 进入配置页面
3. 在"AI行为"Tab切换模式

### API切换
```bash
# 查看当前模式
curl.exe http://localhost:8899/api/agent/full-status

# 切换模式（通过配置API）
curl.exe -X POST http://localhost:8899/api/security/config `
  -H "Content-Type: application/json" `
  -d '{"mode":"autonomous"}'
```

### 配置文件
编辑 `config/settings.json`:
```json
{
  "runtime_mode": "autonomous"
}
```

## 模式状态监控

**API端点**: `/api/agent/full-status`

**返回示例**:
```json
{
  "storm_policy": {
    "policy": "auto",
    "effective": "exempt",
    "auto_thresholds": {
      "cpu_exempt_below": 45,
      "cpu_drop_above": 70,
      "mem_exempt_below": 80,
      "mem_drop_above": 84.5
    },
    "is_auto": true
  },
  "runtime_mode": "full",
  "runtime_label": "🟢 FULL"
}
```

## 模式对比

| 特性 | MG模式 | 野生模式 | 混合模式 |
|------|--------|----------|----------|
| 审批要求 | 全部 | 无 | 关键操作 |
| 安全性 | 最高 | 最低 | 中等 |
| 效率 | 最低 | 最高 | 中等 |
| 适用场景 | 生产环境 | 开发测试 | 日常使用 |
| 资源阈值 | 不适用 | 不适用 | CPU 45/70%, 内存 80/84.5% |

## 注意事项

1. **模式切换立即生效**，无需重启
2. **野生模式风险较高**，建议仅在受控环境使用
3. **混合模式推荐**作为日常使用模式
4. 模式状态可通过 `/api/health` 实时监控

## 源码位置

- GUI配置: `tools/dist/gui/config.html` (tab-ai-behavior)
- 后端API: `tools/_gui_server.py` (L2019-2044)
- 配置文件: `config/settings.json`

---

**维护者**: BossR  
**文档版本**: v1.0  
**最后更新**: 2026-06-18
