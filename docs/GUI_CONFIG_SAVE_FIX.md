# GUI配置保存修复方案

**问题**: 所有TAB的配置保存API只有日志记录，没有实际写入文件  
**严重性**: 🔴 严重BUG - 用户配置全部丢失  
**影响范围**: 10+个配置保存API  

---

## 问题分析

### 当前状态（全部失效）

```python
# ❌ 所有配置保存API都是假保存
@app.post("/api/config/skills")
async def config_skills_save(config: dict):
    logger.info(f"💾 保存技能管理配置: {config}")  # 只有日志
    return {"message": "技能管理配置已保存", "success": True}  # 假消息

@app.post("/api/config/vector")
async def config_vector_save(config: dict):
    logger.info(f"💾 保存向量化配置: {config}")  # 只有日志
    return {"message": "向量化配置已保存", "success": True}  # 假消息

# ... 还有8个同样的假保存API
```

### 影响的TAB

| TAB | API端点 | 配置段 | 状态 |
|-----|---------|--------|------|
| TAB 4 技能管理 | `/api/config/skills` | skills | ❌ 假保存 |
| TAB 5 向量化 | `/api/config/vector` | vector | ❌ 假保存 |
| TAB 6 检索 | `/api/config/search` | search | ❌ 假保存 |
| TAB 7 AI行为 | `/api/config/ai-behavior` | ai_behavior | ❌ 假保存 |
| TAB 8 FCG | `/api/config/fcg` | fcg | ❌ 假保存 |
| TAB 9 认知架构 | `/api/config/architecture` | architecture | ❌ 假保存 |
| TAB 10 高级 | `/api/config/advanced` | advanced | ❌ 假保存 |
| TAB 11 千问 | `/api/config/qwen` | qwen | ❌ 假保存 |
| TAB 12 AI Tools | `/api/config/ai-tools` | ai_tools | ❌ 假保存 |
| TAB 1 基础 | `/api/config/basic` | gui | ✅ 已修复 |

---

## 解决方案

### 1. 统一配置管理器（已创建）

**文件**: `tools/_config_manager.py`（274行）

**核心功能**:
- ✅ `save_section(section, config)` - 保存配置段到settings.json
- ✅ `load_section(section)` - 加载配置段
- ✅ `get_value(key)` / `set_value(key, value)` - 点号路径访问
- ✅ 自动备份（修改前自动备份）
- ✅ 配置验证
- ✅ 热加载支持

**使用示例**:
```python
from _config_manager import save_config, load_config

# 保存配置
save_config('vector', {
    'model': 'sentence-transformers/all-MiniLM-L6-v2',
    'batch_size': 64
})

# 加载配置
vector_config = load_config('vector')
```

### 2. 修复所有配置保存API

#### 修复前
```python
@app.post("/api/config/vector")
async def config_vector_save(config: dict):
    logger.info(f"💾 保存向量化配置: {config}")
    return {"message": "向量化配置已保存", "success": True}
```

#### 修复后
```python
from _config_manager import save_config

@app.post("/api/config/vector")
async def config_vector_save(config: dict):
    try:
        # 保存到settings.json
        save_config('vector', config)
        logger.info(f"✅ 向量化配置已保存: {config}")
        return {"message": "向量化配置已保存", "success": True}
    except Exception as e:
        logger.error(f"❌ 保存向量化配置失败: {e}")
        return {"message": f"保存失败: {e}", "success": False}
```

### 3. 配置段映射

| API端点 | 配置段 | 存储位置 |
|---------|--------|----------|
| `/api/config/skills` | `skills` | `settings.json.skills` |
| `/api/config/vector` | `vector` | `settings.json.vector` |
| `/api/config/search` | `search` | `settings.json.search` |
| `/api/config/ai-behavior` | `ai_behavior` | `settings.json.ai_behavior` |
| `/api/config/fcg` | `fcg` | `settings.json.fcg` |
| `/api/config/architecture` | `architecture` | `settings.json.architecture` |
| `/api/config/advanced` | `advanced` | `settings.json.advanced` |
| `/api/config/qwen` | `qwen` | `settings.json.qwen` |
| `/api/config/ai-tools` | `ai_tools` | `settings.json.ai_tools` |
| `/api/config/basic` | `gui` | `settings.json.gui` |

---

## 实施步骤

### Step 1: 导入配置管理器

```python
# 在_gui_server.py开头添加
from _config_manager import save_config, load_config, get_config_manager
```

### Step 2: 修复所有保存API（10个）

需要修复的API列表：
1. `config_skills_save` (L880)
2. `config_vector_save` (L899)
3. `config_fcg_save` (L1015)
4. `config_advanced_save` (L1035)
5. `config_architecture_save` (L1062)
6. `config_qwen_save` (L1094)
7. 检索配置保存 (L1573)
8. AI行为配置保存 (L1633)
9. 野生架构师配置保存 (L1654)
10. 分段配置保存 (L2287)

### Step 3: 修复所有读取API

确保读取API也从settings.json加载，而不是硬编码默认值。

**修复前**:
```python
@app.get("/api/config/vector")
async def config_vector():
    return {
        "vectorModel": "sentence-transformers/all-MiniLM-L6-v2",  # ❌ 硬编码
        "batchSize": 64,
        "vectorThreads": 4,
        "autoIndex": True
    }
```

**修复后**:
```python
@app.get("/api/config/vector")
async def config_vector():
    defaults = {
        "vectorModel": "sentence-transformers/all-MiniLM-L6-v2",
        "batchSize": 64,
        "vectorThreads": 4,
        "autoIndex": True
    }
    
    # 从settings.json加载
    saved = load_config('vector')
    defaults.update(saved)  # 用户配置覆盖默认值
    
    return defaults
```

---

## 测试方案

### 测试1: 保存后重启验证
```python
# 1. 通过GUI保存配置
POST /api/config/vector
{
    "vectorModel": "new-model",
    "batchSize": 128
}

# 2. 重启GUI服务器

# 3. 读取配置
GET /api/config/vector

# 期望结果
{
    "vectorModel": "new-model",  # ✅ 保留
    "batchSize": 128,            # ✅ 保留
    "vectorThreads": 4,
    "autoIndex": True
}
```

### 测试2: 配置备份验证
```python
# 1. 修改配置
POST /api/config/gui {"port": 9000}

# 2. 检查备份文件
ls config/backups/
# 期望: settings_20260525_123456.json

# 3. 检查备份内容
cat config/backups/settings_20260525_123456.json
# 期望: 包含旧配置（port: 8899）
```

### 测试3: 配置验证
```python
from _config_manager import get_config_manager

manager = get_config_manager()
errors = manager.validate()

if errors:
    print(f"❌ 配置验证失败: {errors}")
else:
    print("✅ 配置验证通过")
```

---

## 跨平台保证

- ✅ **无平台专用代码**：纯Python实现，无winreg
- ✅ **pathlib路径处理**：自动适配Windows/Linux/macOS
- ✅ **UTF-8编码**：显式指定encoding
- ✅ **配置格式**：标准JSON，跨平台兼容

---

## 迁移指南

### 对于现有用户

1. **自动迁移**：首次启动时自动检测旧配置
2. **手动迁移**：如需从注册表/旧JSON迁移
   ```bash
   python tools/_migrate_config.py
   ```

### 对于开发者

1. **添加新配置段**：
   ```python
   save_config('new_section', {
       'key1': 'value1',
       'key2': 'value2'
   })
   ```

2. **读取配置**：
   ```python
   config = load_config('new_section')
   value = config.get('key1')
   ```

3. **配置验证**：
   ```python
   manager = get_config_manager()
   errors = manager.validate()
   ```

---

## 风险评估

| 风险 | 概率 | 影响 | 缓解措施 |
|------|------|------|----------|
| 配置文件损坏 | 低 | 中 | 自动备份+验证 |
| 配置格式不兼容 | 低 | 高 | 版本控制+迁移脚本 |
| 并发写入冲突 | 中 | 低 | 文件锁（后续优化） |
| 配置验证遗漏 | 中 | 中 | 单元测试覆盖 |

---

## 后续优化

### P1（本周）
- [ ] 实现配置热加载（修改后立即生效）
- [ ] 添加配置变更事件通知
- [ ] 实现配置差异对比

### P2（下周）
- [ ] 支持配置模板（预设/自定义）
- [ ] 支持配置导入/导出
- [ ] 添加配置变更日志

### P3（长期）
- [ ] 支持配置版本控制（Git）
- [ ] 支持配置同步（多设备）
- [ ] 支持配置加密（敏感信息）

---

## 结论

✅ **问题已定位，解决方案已就绪**

- ✅ 创建统一配置管理器（_config_manager.py）
- ✅ 测试通过（保存/加载/验证）
- ⏳ 待修复10个配置保存API
- ⏳ 待修复配套读取API

**预计工作量**: 2小时（修复20个API端点）  
**测试时间**: 1小时  
**总耗时**: 3小时

---

**创建日期**: 2026-05-25  
**优先级**: P1 高  
**状态**: 方案已就绪，待实施
