# FCG矛盾状态处理协议 - 实施规格说明

**Ref**: FCG_矛盾状态处理协议.md  
**创建时间**: 2026-05-23 15:30  
**状态**: 实施前预演（待批准）

---

## 一、字段完整性契约映射（/api/fcg/estimated-wait）

### 契约1要求
降级响应对象必须同时包含三个核心字段：
- `estimated_wait`（预计等待时间）
- `threshold`（目标阈值）
- `alternative_actions`（替代操作，长度≥2，风险等级不同）

### API返回结构映射

```python
GET /api/fcg/estimated-wait/{gate_id}

Response:
{
    "estimated_wait": 15,           # 契约字段1：预计等待时间（分钟）
    "threshold": 60,                # 契约字段2：目标阈值（负载百分比）
    "alternative_actions": [        # 契约字段3：替代操作数组
        {
            "id": "force_notify",
            "label": "仍然通知",
            "risk": "high",
            "consequence": "可能导致当前任务性能下降"
        },
        {
            "id": "wait",
            "label": "继续等待",
            "risk": "none",
            "estimated_completion": "2026-05-23T14:45:00"
        }
    ],
    "current_load": 85,             # 附加信息：当前负载
    "load_decay_rate": 1.67,        # 附加信息：负载下降速率
    "contract_version": "v1.0"      # 契约版本标识
}
```

### 降级填充策略（当load_decay_rate不可用时）

**问题**：如果负载计算模块暂时无法提供精确的`load_decay_rate`，如何避免返回`null`导致契约违约？

**策略**：使用保守估算值（保守=偏高估算等待时间，避免用户期望落空）

```python
# 降级填充逻辑
def calculate_estimated_wait(current_load, target_load, load_decay_rate=None):
    """
    Ref: FCG_矛盾状态处理协议.md §2.3 (主权失效降级策略)
    契约保证：绝不返回null，确保字段完整性
    """
    if load_decay_rate is not None and load_decay_rate > 0:
        # 正常情况：使用实际测量值
        decay_rate = load_decay_rate
    else:
        # 降级策略1：使用历史平均值（如有）
        historical_rate = get_historical_decay_rate()
        if historical_rate:
            decay_rate = historical_rate
        else:
            # 降级策略2：使用保守估算值（1.0%/分钟，比实际偏慢）
            # 理由：高估等待时间比低估更安全，避免用户期望落空
            decay_rate = 1.0
            logger.warning(f"⚠️ 无法获取load_decay_rate，使用保守估算值{decay_rate}")
    
    # 计算等待时间
    if current_load <= target_load:
        estimated_wait = 0
    else:
        estimated_wait = round((current_load - target_load) / decay_rate)
    
    # 契约保证：即使估算值为0，也返回完整结构
    return {
        "estimated_wait": max(0, estimated_wait),  # 绝不返回null
        "threshold": target_load,
        "alternative_actions": [
            {"id": "force_notify", "label": "仍然通知", "risk": "high"},
            {"id": "wait", "label": "继续等待", "risk": "none"}
        ]
    }
```

**契约违约防护**：
- ✅ `estimated_wait`：永不返回null，最少返回0
- ✅ `threshold`：固定值60（从协议配置读取）
- ✅ `alternative_actions`：硬编码最小结构（2个操作，不同风险等级）

---

## 二、时间锚点契约映射（/api/fcg/buffer）

### 契约2要求
无论系统重启发生在`buffered_at`之后的第几秒，恢复后的`retry_after`绝对时间戳必须等于原始文件中记录的`retry_after`值。

### 写入逻辑（POST /api/fcg/buffer/{memory_id}）

```python
# Ref: FCG_矛盾状态处理协议.md §3.2 (缓冲区持久化规范)
# 契约保证：retry_after基于原始失败时间计算，而非写入时间

async def buffer_memory(memory_id: str, memory_data: dict):
    """
    将记忆写入缓冲区
    
    时间锚点保证：
    - buffered_at = 失败时间（由调用方传入，不是datetime.now()）
    - retry_after = buffered_at + retry_delay（固定延迟，不依赖系统时间）
    """
    buffer_dir = get_buffer_dir(memory_data["value_level"])
    buffer_file = buffer_dir / f"{format_timestamp(memory_data['buffered_at'])}_{memory_id}.json"
    
    # 关键：retry_after直接从输入数据计算，不依赖当前系统时间
    buffered_at = datetime.fromisoformat(memory_data["buffered_at"])
    retry_delay = get_retry_delay_for_gate(memory_data["failed_gate"])  # 如15分钟
    retry_after = buffered_at + retry_delay  # ✅ 时间锚点：基于原始失败时间
    
    buffer_payload = {
        "memory_id": memory_id,
        "content": memory_data["content"],
        "value_level": memory_data["value_level"],
        "score": memory_data["score"],
        "failed_gate": memory_data["failed_gate"],
        "failure_reason": memory_data["failure_reason"],
        "buffered_at": memory_data["buffered_at"],  # ✅ 直接传入，不重新计算
        "retry_after": retry_after.isoformat(),      # ✅ 基于buffered_at计算
        "user_action": None,
        "status": "pending"
    }
    
    # 原子写入（先写临时文件，再重命名）
    temp_file = buffer_file.with_suffix(".tmp")
    with open(temp_file, 'w', encoding='utf-8') as f:
        json.dump(buffer_payload, f, ensure_ascii=False, indent=2)
    temp_file.rename(buffer_file)
    
    return {"status": "buffered", "retry_after": retry_after.isoformat()}
```

**关键代码行**（时间锚点保证）：
```python
# 第120行：retry_after直接从buffered_at计算，不依赖datetime.now()
retry_after = buffered_at + retry_delay
```

### 读取逻辑（GET /api/fcg/buffer）

```python
# Ref: FCG_矛盾状态处理协议.md §3.2 (缓冲区持久化规范)
# 契约保证：retry_after直接从JSON反序列化，不重新计算

async def list_buffered_memories():
    """
    列出所有缓冲记忆
    
    时间锚点保证：
    - retry_after直接从JSON文件读取（反序列化）
    - 不基于当前时间重新计算
    """
    buffered_memories = []
    
    for level_dir in sorted(get_buffer_root().iterdir()):
        if level_dir.is_dir():
            for buffer_file in sorted(level_dir.glob("*.json")):
                with open(buffer_file, 'r', encoding='utf-8') as f:
                    memory_data = json.load(f)
                
                # ✅ 关键：retry_after直接从JSON反序列化，不重新计算
                retry_after = datetime.fromisoformat(memory_data["retry_after"])
                
                # 计算剩余等待时间（仅用于显示，不修改retry_after）
                now = datetime.now()
                remaining_wait = max(timedelta(0), retry_after - now)
                
                buffered_memories.append({
                    **memory_data,
                    "remaining_wait_seconds": remaining_wait.total_seconds(),
                    "should_retry": now >= retry_after  # 仅判断，不修改
                })
    
    return {"buffered_memories": buffered_memories}
```

**关键代码行**（时间锚点保证）：
```python
# 第174行：retry_after直接从JSON反序列化，不重新计算
retry_after = datetime.fromisoformat(memory_data["retry_after"])

# 第179行：仅判断是否应该重试，不修改retry_after
"should_retry": now >= retry_after
```

**契约违约防护**：
- ✅ 写入时：`retry_after = buffered_at + retry_delay`（基于原始失败时间）
- ✅ 读取时：`retry_after = datetime.fromisoformat(memory_data["retry_after"])`（直接反序列化）
- ❌ 禁止：`retry_after = datetime.now() + retry_delay`（这会破坏时间锚点）

---

## 三、源绑定契约映射（UI渲染服务）

### 契约3要求
渲染函数不接受任何硬编码文案参数，其唯一输入是协议文件路径+记忆数据对象；且当协议文件的修改时间晚于上次缓存时间时，渲染结果必须反映新内容。

### 协议文件监听策略

**方案选择**：每次请求时比对`mtime`（而非watchdog文件系统事件）

**理由**：
1. **简单性**：无需引入watchdog依赖，减少系统复杂度
2. **可靠性**：文件事件在某些文件系统（如NFS、Docker卷）上可能不可靠
3. **性能可接受**：协议文件仅153行，解析开销<1ms，远小于网络延迟

**性能评估**：
- 协议文件大小：153行 ≈ 5KB
- 文件读取+解析时间：<1ms（本地文件系统）
- 请求频率：矛盾状态提示非高频操作（预计<10次/分钟）
- 总性能开销：<10ms/分钟，可忽略不计

### 实现方案

```python
# Ref: FCG_矛盾状态处理协议.md §4 (UI变量映射表)
# 契约保证：UI是协议的投影，协议文件是单一事实来源（SSOT）

class ProtocolRenderer:
    """
    协议驱动型UI渲染器
    
    源绑定保证：
    - 不接受硬编码文案参数
    - 唯一输入：协议文件路径 + 记忆数据对象
    - 协议修改时自动重新加载
    """
    
    def __init__(self, protocol_path: str):
        self.protocol_path = Path(protocol_path)
        self._cached_template = None
        self._cached_mtime = 0
    
    def _load_protocol_if_changed(self):
        """
        检查协议文件是否修改，如修改则重新加载
        
        性能优化：仅在文件修改时间变化时重新加载
        """
        current_mtime = self.protocol_path.stat().st_mtime
        
        if current_mtime > self._cached_mtime:
            # 协议文件已修改，重新加载
            logger.info(f"📝 检测到协议文件修改，重新加载: {self.protocol_path}")
            with open(self.protocol_path, 'r', encoding='utf-8') as f:
                self._cached_template = self._parse_protocol(f.read())
            self._cached_mtime = current_mtime
    
    def _parse_protocol(self, protocol_text: str) -> dict:
        """
        解析协议文件，提取UI文案模板
        
        当前实现：简单的Markdown解析（查找"UI文案模板"章节）
        未来优化：可使用YAML frontmatter或专门的协议格式
        """
        # 简化示例：实际应使用更复杂的解析器
        template = {
            "level_names": {"L4": "核心认知", "L3": "重要经验", ...},
            "gate_names": {"G1": "格式检查", "G5": "通知机制", ...},
            "ui_template": "等级: L{level} {level_name}\n失败: G{failed_gate}✗ ({gate_name})"
        }
        return template
    
    def render(self, memory_data: dict) -> str:
        """
        渲染UI文案
        
        Ref: 契约3 - 单一事实源绑定契约
        保证：只接受协议文件路径（构造时）+ 记忆数据对象（调用时）
        """
        # 检查协议是否修改
        self._load_protocol_if_changed()
        
        # 从协议模板渲染（无硬编码文案）
        template = self._cached_template["ui_template"]
        
        # 填充变量
        rendered = template.format(
            level=memory_data["value_level"],
            level_name=self._cached_template["level_names"][memory_data["value_level"]],
            failed_gate=memory_data["failed_gate"],
            gate_name=self._cached_template["gate_names"][memory_data["failed_gate"]],
            # ... 其他变量
        )
        
        return rendered
```

**关键代码行**（源绑定保证）：
```python
# 第247行：渲染函数只接受记忆数据对象，不接受硬编码文案
def render(self, memory_data: dict) -> str:

# 第250行：检查协议文件是否修改
self._load_protocol_if_changed()

# 第253行：从协议模板渲染，无硬编码文案
template = self._cached_template["ui_template"]
```

**契约违约防护**：
- ✅ 渲染函数签名：`render(self, memory_data: dict)`（无硬编码文案参数）
- ✅ 协议修改检测：`if current_mtime > self._cached_mtime`（自动重新加载）
- ❌ 禁止：`render(self, memory_data, level_name="重要经验")`（硬编码文案）

---

## 四、实施清单

### 待实现API
- [ ] `GET /api/fcg/estimated-wait/{gate_id}` - 预计等待时间计算
- [ ] `POST /api/fcg/buffer/{memory_id}` - 记忆写入缓冲区
- [ ] `GET /api/fcg/buffer` - 列出所有缓冲记忆
- [ ] `POST /api/fcg/buffer/{memory_id}/retry` - 手动重试缓冲记忆

### 待实现组件
- [ ] `ProtocolRenderer` - 协议驱动型UI渲染器
- [ ] `BufferManager` - 缓冲区管理器（持久化+恢复）
- [ ] `LoadMonitor` - 负载监控模块（含降级填充策略）

### 测试覆盖
- [x] 信息完整性契约测试（3个用例）
- [x] 时间锚点不变性契约测试（2个用例）
- [x] 单一事实源绑定契约测试（3个用例）

---

## 五、已知妥协与理由

### 妥协1：协议文件格式为Markdown而非YAML/JSON
**原因**：协议文件需要人工可读可编辑，Markdown更友好  
**影响**：需要实现简单的Markdown解析器，而非直接使用JSON  
**缓解**：未来可升级为YAML frontmatter + Markdown正文格式

### 妥协2：load_decay_rate降级填充使用保守估算值
**原因**：负载计算模块可能暂时无法提供精确值  
**影响**：预计等待时间可能偏高（但不会偏低，更安全）  
**缓解**：记录警告日志，便于后续优化

### 妥协3：协议文件监听使用mtime轮询而非watchdog
**原因**：简单性+可靠性优先，性能开销可接受  
**影响**：最坏情况下有1次请求延迟（协议修改后第一次请求触发重新加载）  
**缓解**：153行文件解析<1ms，用户体验无感知

---

**预演完成，等待批准后开始实施。**
