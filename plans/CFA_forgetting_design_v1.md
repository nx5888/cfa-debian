# CFA 主动遗忘功能设计文档 v2.0

> **版本**: v2.0（完全重新设计）  
> **创建时间**: 2026-05-20  
> **作者**: 思源  
> **状态**: 设计阶段，待审核  
> **变更说明**: 废弃 14/30 天时间驱动规则，改用纯评分驱动的智能遗忘系统

---

## 📋 设计哲学

### 1.1 从"时间驱动"到"价值驱动"

**旧机制**（已废弃）：
- 14 天后归档 → 30 天后删除
- 问题：重要记忆可能因为时间被误删，不重要记忆可能因为时间短而保留

**新机制**（v2.0）：
- **完全基于价值评分**，时间只是评分的一个因子
- 重要记忆即使 90 天未访问也保留
- 不重要记忆即使只有 7 天也可能降级

### 1.2 核心原则

- **不是删除**，而是**降级**（保留可检索，但不主动加载）
- **用户可控**（关键记忆可标记为"永久保留"）
- **完全可逆**（降级的记忆可随时恢复）
- **透明化**（遗忘日志可追溯）
- **智能评分**（时间 + 频率 + 重要性 + 关联性）

---

## 🏗️ 评分算法设计

### 2.1 四分评分体系

```python
memory_score = (
    recency_score * 0.25 +      # 新鲜度（25%）
    access_score * 0.35 +       # 访问频率（35%）
    importance_score * 0.25 +   # 重要性（25%）
    relevance_score * 0.15      # 关联性（15%）
)
```

**权重调整依据**：
- 访问频率权重最高（35%）→ 常用记忆才是好记忆
- 时间权重降低（25%）→ 避免误删重要历史
- 新增关联性（15%）→ 与其他记忆关联多的保留

---

### 2.2 各项指标计算

#### 1. recency_score（新鲜度）

**规则**：基于最后访问时间，非创建时间

```python
days_since_access = (now - last_accessed).days

if days_since_access <= 3:      # 3 天内
    recency_score = 1.0
elif days_since_access <= 7:    # 1 周内
    recency_score = 0.8
elif days_since_access <= 30:   # 1 月内
    recency_score = 0.5
elif days_since_access <= 90:   # 3 月内
    recency_score = 0.3
elif days_since_access <= 180:  # 半年内
    recency_score = 0.15
else:                           # 超过半年
    recency_score = 0.05
```

**改进**：
- 使用 `last_accessed` 而非 `created_at`
- 短期更细粒度（3天/7天）
- 长期更平滑（不会出现断崖式下降）

---

#### 2. access_score（访问频率）

**规则**：基于加权访问次数（近期访问权重更高）

```python
def calc_weighted_access(access_history: list) -> float:
    """
    计算加权访问分数
    访问越近，权重越高
    """
    now = datetime.now()
    weighted_sum = 0.0
    
    for access in access_history[-50:]:  # 最近 50 次
        days_ago = (now - access.timestamp).days
        
        # 指数衰减权重
        weight = exp(-days_ago / 30)  # 30 天半衰期
        weighted_sum += weight
    
    # 归一化到 0-1
    if weighted_sum >= 20:
        return 1.0
    elif weighted_sum >= 10:
        return 0.8
    elif weighted_sum >= 5:
        return 0.5
    elif weighted_sum >= 2:
        return 0.3
    elif weighted_sum >= 1:
        return 0.15
    else:
        return 0.05
```

**示例**：
- 今天访问 3 次 → weight = 3.0
- 7 天前访问 1 次 → weight = 0.79
- 30 天前访问 1 次 → weight = 0.37
- **总分**: 4.16 → access_score = 0.5

---

#### 3. importance_score（重要性）

**规则**：由元数据字段 + 自动推断

```python
def calc_importance(metadata: dict) -> float:
    # 1. 显式标记（最高优先级）
    if metadata.get('importance') == 'critical':
        return 1.0  # 永不遗忘
    elif metadata.get('importance') == 'high':
        return 0.8
    elif metadata.get('importance') == 'medium':
        return 0.5
    elif metadata.get('importance') == 'low':
        return 0.2
    
    # 2. 自动推断（基于内容特征）
    score = 0.5  # 默认中等
    
    # 包含架构决策 → +0.2
    if any(kw in metadata.get('tags', []) for kw in ['architecture', 'decision', 'bug-root-cause']):
        score += 0.2
    
    # 包含配置/命令 → +0.1
    if any(kw in metadata.get('tags', []) for kw in ['config', 'command', 'preference']):
        score += 0.1
    
    # 闲聊/计划 → -0.2
    if any(kw in metadata.get('tags', []) for kw in ['chat', 'plan', 'todo']):
        score -= 0.2
    
    return min(max(score, 0.0), 1.0)
```

---

#### 4. relevance_score（关联性）

**规则**：被其他记忆引用的次数

```python
def calc_relevance(memory_id: str, all_memories: dict) -> float:
    """
    计算记忆关联性分数
    被引用越多，说明越重要
    """
    referenced_count = 0
    
    for other_id, other_mem in all_memories.items():
        if other_id == memory_id:
            continue
        
        # 检查是否引用了当前记忆
        if memory_id in other_mem.get('references', []):
            referenced_count += 1
    
    # 归一化
    if referenced_count >= 5:
        return 1.0
    elif referenced_count >= 3:
        return 0.8
    elif referenced_count >= 2:
        return 0.5
    elif referenced_count >= 1:
        return 0.3
    else:
        return 0.1
```

**意义**：
- 核心概念会被多个记忆引用 → 高分保留
- 孤立记忆很少被引用 → 低分降级

---

### 2.3 五级降级体系

#### 分级标准

| 等级 | 分数范围 | 状态 | 行为 | 保留时间 |
|------|----------|------|------|----------|
| **L0 - 活跃** | score ≥ 0.7 | 正常 | 正常加载和检索 | 永久 |
| **L1 - 低频** | 0.5 ≤ score < 0.7 | 轻微降级 | 检索时加载，不主动加载 | 永久 |
| **L2 - 归档** | 0.3 ≤ score < 0.5 | 中度降级 | 仅显式检索时加载 | 1 年 |
| **L3 - 冷冻** | 0.15 ≤ score < 0.3 | 深度降级 | 不加载，仅保留向量索引 | 2 年 |
| **L4 - 待删除** | score < 0.15 | 即将删除 | 标记删除，用户可恢复 | 30 天 |

**关键改进**：
- 新增 L4 待删除级（30 天缓冲期）
- 每个等级有明确的保留时间
- 用户在 L4 阶段仍有恢复机会

---

#### 降级操作流程

```python
def forget_memory(memory_id: str, dry_run: bool = False):
    """
    执行记忆降级
    
    Args:
        memory_id: 记忆 ID
        dry_run: 如果为 True，只输出报告不执行
    """
    memory = load_memory(memory_id)
    
    # 1. 计算分数
    score = calculate_score(memory)
    
    # 2. 确定等级
    new_level = score_to_level(score)
    
    # 3. 检查是否受保护
    if memory.metadata.get('protected', False):
        log.info(f"记忆 {memory_id} 受保护，跳过遗忘")
        return
    
    # 4. 检查是否升级（分数提高）
    if new_level < memory.current_level:
        # 升级（从冷冻恢复到活跃）
        memory.current_level = new_level
        memory.promoted_at = now()
        log.info(f"记忆 {memory_id} 升级为 L{new_level}")
        return
    
    # 5. 执行降级
    if new_level > memory.current_level:
        if dry_run:
            print(f"[DRY RUN] {memory_id}: L{memory.current_level} → L{new_level} (score={score:.2f})")
            return
        
        # 降级
        memory.current_level = new_level
        memory.forgotten_at = now()
        memory.previous_level = memory.current_level
        
        # 移动到低优先级存储
        if new_level == L2:
            move_to_archive(memory)
        elif new_level == L3:
            move_to_freezer(memory)
        elif new_level == L4:
            mark_for_deletion(memory, days=30)
        
        # 记录日志
        log_forget_event(memory_id, score, new_level)
        print(f"降级: {memory_id}: L{memory.previous_level} → L{new_level} (score={score:.2f})")
```

---

### 2.3 元数据扩展

#### 新增字段

```typescript
interface MemoryMetadata {
  // 现有字段
  created_at: string;
  updated_at: string;
  tags: string[];
  
  // 新增字段
  importance?: 'critical' | 'high' | 'medium' | 'low';  // 重要性
  access_count: number;           // 总访问次数
  last_accessed: string;          // 最后访问时间
  access_history: AccessRecord[]; // 访问历史（最近 30 天）
  
  // 遗忘相关
  forget_level: 0 | 1 | 2 | 3;   // 当前遗忘等级
  forgotten_at?: string;          // 降级时间
  previous_level?: number;        // 降级前的等级
  protected: boolean;             // 是否受保护（永不遗忘）
}

interface AccessRecord {
  timestamp: string;
  context: string;  // 访问上下文（哪个任务触发的）
}
```

---

## 🔧 实现方案

### 3.1 触发机制

#### 方案 A：定时触发（推荐）

```python
# 每次会话启动时检查
def on_session_start():
    check_and_forget_memories()

# 或者每 24 小时检查一次
def scheduled_forget():
    if hours_since_last_check >= 24:
        check_and_forget_memories()
```

#### 方案 B：阈值触发

```python
# 当记忆数量超过阈值时触发
MEMORY_THRESHOLD = 100  # 记忆文件数量
if count_memories() > MEMORY_THRESHOLD:
    check_and_forget_memories()
```

**推荐**: 方案 A + B 结合
- 会话启动时检查（低频）
- 超过阈值时强制检查（保障）

---

### 3.2 核心脚本

**文件**: `_memory/tools/_forget_memory.py`

```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CFA 主动遗忘模块

功能：
  - 计算记忆分数
  - 执行降级操作
  - 记录遗忘日志
  - 支持手动恢复
"""

import os
import json
from datetime import datetime, timedelta
from pathlib import Path

class MemoryForgetter:
    def __init__(self, memory_dir: str):
        self.memory_dir = Path(memory_dir)
        self.forget_log = self.memory_dir / 'forget_log.json'
        
    def calculate_score(self, memory_path: Path) -> float:
        """计算记忆分数"""
        # 读取元数据
        metadata = self._load_metadata(memory_path)
        
        # 计算各项分数
        recency = self._calc_recency(metadata)
        access = self._calc_access(metadata)
        importance = self._calc_importance(metadata)
        
        # 加权求和
        return recency * 0.3 + access * 0.4 + importance * 0.3
    
    def execute_forget_cycle(self, dry_run: bool = False):
        """
        执行一轮遗忘检查
        
        Args:
            dry_run: 如果为 True，只输出报告不执行降级
        """
        memories = self._list_memories()
        forget_candidates = []
        
        for mem in memories:
            score = self.calculate_score(mem)
            level = self._score_to_level(score)
            
            if level > mem.current_level:
                forget_candidates.append({
                    'path': mem,
                    'score': score,
                    'new_level': level,
                    'current_level': mem.current_level
                })
        
        # 输出报告
        self._print_report(forget_candidates, dry_run)
        
        # 执行降级
        if not dry_run:
            for candidate in forget_candidates:
                self._downgrade_memory(candidate)
            
            self._save_forget_log(forget_candidates)
    
    def restore_memory(self, memory_path: Path):
        """恢复被降级的记忆"""
        metadata = self._load_metadata(memory_path)
        
        if metadata.get('previous_level') is not None:
            metadata['forget_level'] = metadata['previous_level']
            del metadata['previous_level']
            del metadata['forgotten_at']
            
            self._save_metadata(memory_path, metadata)
            print(f"✅ 已恢复: {memory_path}")
        else:
            print(f"⚠️ 记忆未被降级: {memory_path}")

if __name__ == '__main__':
    import argparse
    
    parser = argparse.ArgumentParser(description='CFA 主动遗忘模块')
    parser.add_argument('--dry-run', action='store_true', help='只输出报告不执行')
    parser.add_argument('--restore', type=str, help='恢复指定记忆')
    
    args = parser.parse_args()
    
    memory_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    forgetter = MemoryForgetter(memory_dir)
    
    if args.restore:
        forgetter.restore_memory(Path(args.restore))
    else:
        forgetter.execute_forget_cycle(dry_run=args.dry_run)
```

---

## 📊 预期效果

### 4.1 记忆分布预测

**当前状态**（假设）：
- 总记忆数: 100 个
- MEMORY.md: 180KB
- 向量库: 3283 条记录

**执行遗忘后**（30 天）：
- 活跃记忆 (L0): 30 个（30%）
- 低频记忆 (L1): 25 个（25%）
- 归档记忆 (L2): 30 个（30%）
- 冷冻记忆 (L3): 15 个（15%）

**收益**：
- MEMORY.md 体积减少 40-50%（从 180KB → ~100KB）
- 启动加载时间减少 30%
- 检索质量提升（噪声减少）

---

## 🎛️ 用户控制

### 5.1 配置选项

**文件**: `_memory/_forget_config.json`

```json
{
  "enabled": true,
  "trigger": {
    "on_session_start": true,
    "interval_hours": 24,
    "memory_threshold": 100
  },
  "weights": {
    "recency": 0.3,
    "access_frequency": 0.4,
    "importance": 0.3
  },
  "thresholds": {
    "L0_min": 0.7,
    "L1_min": 0.5,
    "L2_min": 0.3
  },
  "protected_patterns": [
    "MEMORY.md",
    "USER.md",
    "SOUL.md",
    "TASK.md"
  ],
  "dry_run": false
}
```

### 5.2 手动操作

```bash
# 查看遗忘报告（不执行）
python tools/_forget_memory.py --dry-run

# 执行遗忘
python tools/_forget_memory.py

# 恢复记忆
python tools/_forget_memory.py --restore memory/2026-05-01.md

# 标记记忆为永久保留
# 在记忆文件头部添加：
# ---
# protected: true
# ---
```

---

## ⚠️ 风险与缓解

### 6.1 风险

| 风险 | 影响 | 缓解措施 |
|------|------|----------|
| 误降级重要记忆 | 检索不到关键信息 | 1. dry-run 预览<br>2. protected 标记<br>3. 可逆操作 |
| 遗忘过于激进 | 记忆库变得空洞 | 1. 阈值可调<br>2. 分级降级<br>3. 定期审查 |
| 遗忘过于保守 | 无实际效果 | 1. 定期评估<br>2. 动态调整权重 |

### 6.2 监控指标

- 每月遗忘记忆数量
- 用户恢复记忆次数（如果高，说明误降级）
- 检索成功率变化
- MEMORY.md 体积变化

---

## 🚀 实施计划

### Phase 1: 基础实现（1-2 天）

- [ ] 创建 `_forget_memory.py` 脚本
- [ ] 实现评分算法
- [ ] 实现降级逻辑
- [ ] 添加 dry-run 模式
- [ ] 编写单元测试

### Phase 2: 集成到 CFA（1 天）

- [ ] 添加到 `_bootstrap.py` 启动流程
- [ ] 创建配置文件 `_forget_config.json`
- [ ] 添加遗忘日志查看功能

### Phase 3: 优化与监控（1 周）

- [ ] 根据实际使用调整权重
- [ ] 添加可视化报告
- [ ] 建立监控指标

---

## 📝 示例场景

### 场景 1: 日常遗忘循环

```
会话启动 → 检查记忆 → 计算分数 → 降级低分记忆 → 记录日志
```

**输出示例**：
```
遗忘报告 (2026-05-20):
  L1 → L2: 5 个记忆（30 天未访问）
  L2 → L3: 3 个记忆（90 天未访问）
  受保护: 8 个记忆（跳过）
  
总计: 8 个记忆被降级
```

### 场景 2: 恢复被遗忘的记忆

```
用户: "搜索 2026-05-01 的优化记录"
CFA:  找到冷冻记忆 → 自动恢复 → 返回结果
```

---

## 📚 参考资料

- 人类遗忘曲线（艾宾浩斯）
- LRU/LFU 缓存淘汰算法
- 机器学习特征选择中的降维技术

---

**文档状态**: ✅ 设计完成，待 BossR 审核  
**下一步**: 审核通过后进入 Phase 1 实现
