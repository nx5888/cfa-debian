# CFA 预测性记忆功能设计文档 v1.0

> **版本**: v1.0  
> **创建时间**: 2026-05-20  
> **作者**: 思源  
> **状态**: 设计阶段，待审核

---

## 📋 设计哲学

### 1.1 从"被动检索"到"主动预测"

**现状**（反应式）：
```
用户提问 → 检索记忆 → 返回结果
```

**目标**（预测式）：
```
检测上下文 → 预测需求 → 预加载记忆 → 用户提问时已准备好
```

### 1.2 核心原则

- **不打扰**：预测失败不影响正常检索
- **低开销**：预测逻辑必须轻量（< 100ms）
- **可解释**：用户可查看"为什么预加载这个"
- **可关闭**：用户可随时禁用预测功能

---

## 🏗️ 架构设计

### 2.1 预测触发器

#### 触发场景

| 场景 | 触发条件 | 预测目标 | 示例 |
|------|----------|----------|------|
| **会话启动** | 新会话开始 | 加载最近活跃记忆 | 昨天的工作进度 |
| **项目切换** | 打开不同项目目录 | 加载项目上下文 | RTS 项目架构、配置 |
| **任务类型识别** | 检测到特定关键词 | 加载相关经验 | "bug" → 最近 bug 修复记录 |
| **时间模式** | 特定时间段 | 加载周期性任务 | 每周一 → 上周总结 |
| **用户习惯** | 历史行为模式 | 预测下一步操作 | 用户通常先检查日志 |

---

### 2.2 预测算法

#### 方案 A：基于规则（推荐初期使用）

```python
class RuleBasedPredictor:
    """基于规则的预测器"""
    
    def __init__(self):
        self.rules = self._load_rules()
    
    def predict(self, context: dict) -> List[str]:
        """
        根据上下文预测需要的记忆
        
        Args:
            context: {
                'time': datetime,
                'project': str,
                'keywords': List[str],
                'recent_tasks': List[str],
                'user_id': str
            }
        
        Returns:
            预测需要的记忆 ID 列表
        """
        predictions = []
        confidence_scores = []
        
        for rule in self.rules:
            if rule.matches(context):
                memory_ids = rule.get_memories(context)
                predictions.extend(memory_ids)
                confidence_scores.append(rule.confidence)
        
        # 按置信度排序，返回 top 10
        combined = list(zip(predictions, confidence_scores))
        combined.sort(key=lambda x: x[1], reverse=True)
        
        return [mem_id for mem_id, _ in combined[:10]]
```

**规则示例**：

```python
# 规则 1: 项目上下文
class ProjectContextRule:
    confidence = 0.9
    
    def matches(self, context):
        return 'project' in context and context['project']
    
    def get_memories(self, context):
        project = context['project']
        # 返回项目相关的架构文档、配置记录
        return query_by_tag(f'project:{project}')

# 规则 2: 关键词匹配
class KeywordMatchRule:
    confidence = 0.7
    
    def matches(self, context):
        return 'keywords' in context and len(context['keywords']) > 0
    
    def get_memories(self, context):
        keywords = context['keywords']
        # 返回包含关键词的最近记忆
        return search_recent_memories(keywords, days=7)

# 规则 3: 时间模式
class TimePatternRule:
    confidence = 0.5
    
    def matches(self, context):
        return 'time' in context
    
    def get_memories(self, context):
        time = context['time']
        
        # 周一早上 → 加载上周总结
        if time.weekday() == 0 and time.hour < 12:
            return search_by_tag('weekly-summary', days=7)
        
        # 晚上 8 点后 → 加载个人笔记
        if time.hour >= 20:
            return search_by_tag('personal-notes')
        
        return []
```

---

#### 方案 B：基于统计（后期优化）

```python
class StatisticalPredictor:
    """基于访问统计的预测器"""
    
    def __init__(self):
        self.access_patterns = self._load_patterns()
    
    def predict(self, context: dict) -> List[str]:
        """
        基于历史访问模式预测
        
        算法：
        1. 找到与当前上下文相似的历史场景
        2. 统计那些场景中访问了哪些记忆
        3. 返回高频访问的记忆
        """
        similar_sessions = self._find_similar_sessions(context)
        
        if not similar_sessions:
            return []
        
        # 统计记忆访问频率
        memory_freq = Counter()
        for session in similar_sessions:
            for mem_id in session.accessed_memories:
                memory_freq[mem_id] += 1
        
        # 返回 top N
        return [mem_id for mem_id, _ in memory_freq.most_common(10)]
    
    def _find_similar_sessions(self, context: dict, top_k=20):
        """找到相似的历史会话"""
        # 使用简单的特征匹配
        # 未来可升级为向量相似度
        pass
```

---

### 2.3 预加载策略

#### 分级预加载

| 等级 | 置信度 | 行为 | 示例 |
|------|--------|------|------|
| **L1 - 立即加载** | ≥ 0.9 | 会话启动时直接加载到上下文 | 当前项目架构 |
| **L2 - 延迟加载** | 0.7-0.9 | 用户首次提问时加载 | 相关 bug 修复记录 |
| **L3 - 索引预热** | 0.5-0.7 | 预加载向量索引，不加载全文 | 相关概念定义 |
| **L4 - 不预加载** | < 0.5 | 按需检索 | 一般性知识 |

---

## 🔧 实现方案

### 3.1 核心脚本

**文件**: `_memory/tools/_predictive_memory.py`

```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CFA 预测性记忆模块

功能：
  - 检测上下文变化
  - 预测用户需要的记忆
  - 预加载到缓存
  - 记录预测准确率

作者: 思源
创建: 2026-05-20
"""

import json
import os
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

MEMORY_DIR = Path(__file__).parent.parent
PREDICT_CACHE = MEMORY_DIR / '_cache' / 'predictive_memory.json'
PREDICT_LOG = MEMORY_DIR / 'predict_log.json'
PREDICT_CONFIG = MEMORY_DIR / '_predict_config.json'


class PredictiveMemory:
    """预测性记忆引擎"""
    
    def __init__(self):
        self.config = self._load_config()
        self.predictor = RuleBasedPredictor()
        self.cache = self._load_cache()
    
    def on_session_start(self, context: dict):
        """
        会话启动时触发预测
        
        Args:
            context: {
                'project': str,
                'time': datetime,
                'keywords': List[str]
            }
        """
        if not self.config.get('enabled', True):
            return
        
        print("[PREDICT] 开始预测记忆需求...")
        
        # 1. 预测
        predictions = self.predictor.predict(context)
        
        # 2. 预加载
        loaded = self._preload_memories(predictions)
        
        # 3. 记录
        self._log_prediction(context, predictions, loaded)
        
        print(f"[PREDICT] 预加载 {len(loaded)} 个记忆")
        
        return loaded
    
    def _preload_memories(self, predictions: List[Tuple[str, float]]) -> List[str]:
        """
        预加载记忆到缓存
        
        Returns:
            成功加载的记忆 ID 列表
        """
        loaded = []
        
        for memory_id, confidence in predictions:
            # 根据置信度决定加载策略
            if confidence >= 0.9:
                # L1: 立即加载全文
                content = self._load_memory_full(memory_id)
                self.cache['immediate'][memory_id] = {
                    'content': content,
                    'loaded_at': datetime.now().isoformat(),
                    'confidence': confidence
                }
                loaded.append(memory_id)
                
            elif confidence >= 0.7:
                # L2: 延迟加载（只加载元数据）
                metadata = self._load_memory_metadata(memory_id)
                self.cache['delayed'][memory_id] = {
                    'metadata': metadata,
                    'loaded_at': datetime.now().isoformat(),
                    'confidence': confidence
                }
                loaded.append(memory_id)
                
            elif confidence >= 0.5:
                # L3: 索引预热（只记录 ID）
                self.cache['indexed'].append({
                    'memory_id': memory_id,
                    'loaded_at': datetime.now().isoformat(),
                    'confidence': confidence
                })
                loaded.append(memory_id)
        
        # 保存缓存
        self._save_cache()
        
        return loaded
    
    def _load_memory_full(self, memory_id: str) -> str:
        """加载记忆全文"""
        # 从 memory/ 目录查找
        memory_path = MEMORY_DIR / 'memory' / f"{memory_id}.md"
        if memory_path.exists():
            return memory_path.read_text(encoding='utf-8')
        return ""
    
    def _load_memory_metadata(self, memory_id: str) -> dict:
        """加载记忆元数据"""
        memory_path = MEMORY_DIR / 'memory' / f"{memory_id}.md"
        if memory_path.exists():
            # 解析 front matter
            content = memory_path.read_text(encoding='utf-8')
            if content.startswith('---'):
                end = content.find('---', 3)
                if end > 0:
                    yaml_block = content[3:end].strip()
                    # 简单解析
                    metadata = {}
                    for line in yaml_block.split('\n'):
                        if ':' in line:
                            key, value = line.split(':', 1)
                            metadata[key.strip()] = value.strip()
                    return metadata
        return {}
    
    def _log_prediction(self, context: dict, predictions: List, loaded: List):
        """记录预测日志"""
        log_entry = {
            'timestamp': datetime.now().isoformat(),
            'context': {
                'project': context.get('project'),
                'time': context.get('time', datetime.now().isoformat())
            },
            'predictions': len(predictions),
            'loaded': len(loaded),
            'memory_ids': loaded[:5]  # 只记录前 5 个
        }
        
        # 追加到日志
        if PREDICT_LOG.exists():
            with open(PREDICT_LOG, 'r', encoding='utf-8') as f:
                try:
                    logs = json.load(f)
                except:
                    logs = []
        else:
            logs = []
        
        logs.append(log_entry)
        
        # 只保留最近 100 条
        logs = logs[-100:]
        
        with open(PREDICT_LOG, 'w', encoding='utf-8') as f:
            json.dump(logs, f, ensure_ascii=False, indent=2)
    
    def _load_cache(self) -> dict:
        """加载预测缓存"""
        if PREDICT_CACHE.exists():
            try:
                with open(PREDICT_CACHE, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except:
                pass
        
        return {
            'immediate': {},  # 立即加载的全文
            'delayed': {},    # 延迟加载的元数据
            'indexed': []     # 索引预热
        }
    
    def _save_cache(self):
        """保存预测缓存"""
        PREDICT_CACHE.parent.mkdir(parents=True, exist_ok=True)
        with open(PREDICT_CACHE, 'w', encoding='utf-8') as f:
            json.dump(self.cache, f, ensure_ascii=False, indent=2)
    
    def _load_config(self) -> dict:
        """加载配置"""
        default_config = {
            'enabled': True,
            'max_predictions': 10,
            'min_confidence': 0.5,
            'cache_ttl_hours': 24
        }
        
        if PREDICT_CONFIG.exists():
            try:
                with open(PREDICT_CONFIG, 'r', encoding='utf-8') as f:
                    user_config = json.load(f)
                default_config.update(user_config)
            except:
                pass
        
        return default_config


class RuleBasedPredictor:
    """基于规则的预测器"""
    
    def __init__(self):
        self.rules = [
            ProjectContextRule(),
            KeywordMatchRule(),
            TimePatternRule(),
            RecentTaskRule()
        ]
    
    def predict(self, context: dict) -> List[Tuple[str, float]]:
        """预测需要的记忆"""
        predictions = []
        
        for rule in self.rules:
            if rule.matches(context):
                memory_ids = rule.get_memories(context)
                predictions.extend([
                    (mem_id, rule.confidence) 
                    for mem_id in memory_ids
                ])
        
        # 去重并按置信度排序
        seen = set()
        unique_predictions = []
        for mem_id, conf in sorted(predictions, key=lambda x: x[1], reverse=True):
            if mem_id not in seen:
                seen.add(mem_id)
                unique_predictions.append((mem_id, conf))
        
        return unique_predictions[:10]


class ProjectContextRule:
    """规则 1: 项目上下文"""
    confidence = 0.9
    
    def matches(self, context):
        return 'project' in context and context['project']
    
    def get_memories(self, context):
        # 返回项目相关的记忆
        project = context['project']
        # TODO: 实际实现需要查询向量库
        return []


class KeywordMatchRule:
    """规则 2: 关键词匹配"""
    confidence = 0.7
    
    def matches(self, context):
        return 'keywords' in context and len(context['keywords']) > 0
    
    def get_memories(self, context):
        keywords = context['keywords']
        # TODO: 实际实现需要搜索最近记忆
        return []


class TimePatternRule:
    """规则 3: 时间模式"""
    confidence = 0.5
    
    def matches(self, context):
        return 'time' in context
    
    def get_memories(self, context):
        time = context.get('time')
        if isinstance(time, str):
            time = datetime.fromisoformat(time)
        
        # 周一早上 → 加载上周总结
        if time.weekday() == 0 and time.hour < 12:
            return ['weekly-summary']
        
        return []


class RecentTaskRule:
    """规则 4: 最近任务"""
    confidence = 0.6
    
    def matches(self, context):
        return 'recent_tasks' in context and len(context['recent_tasks']) > 0
    
    def get_memories(self, context):
        # 返回与最近任务相关的记忆
        return []


def main():
    import argparse
    
    parser = argparse.ArgumentParser(description='CFA 预测性记忆模块')
    parser.add_argument('--project', type=str, help='当前项目')
    parser.add_argument('--keywords', type=str, nargs='*', help='关键词')
    parser.add_argument('--test', action='store_true', help='测试模式')
    
    args = parser.parse_args()
    
    predictor = PredictiveMemory()
    
    context = {
        'project': args.project or 'RTS',
        'time': datetime.now(),
        'keywords': args.keywords or []
    }
    
    if args.test:
        print("[TEST] 测试预测性记忆...")
        loaded = predictor.on_session_start(context)
        print(f"[TEST] 预加载 {len(loaded)} 个记忆")
    else:
        loaded = predictor.on_session_start(context)
        print(f"[OK] 预加载 {len(loaded)} 个记忆")


if __name__ == '__main__':
    main()
