# CFA 元认知层功能设计文档 v1.0

> **版本**: v1.0  
> **创建时间**: 2026-05-20  
> **作者**: 思源  
> **状态**: 设计阶段，待审核

---

## 📋 设计哲学

### 1.1 什么是元认知？

**人类元认知**：
- "我知道我知道什么"
- "我知道我不知道什么"
- "我确定我记得对"vs"我可能记错了"

**CFA 元认知**：
- 评估记忆的**完整性**
- 评估记忆的**一致性**
- 评估记忆的**时效性**
- 给出**置信度评分**

---

### 1.2 核心价值

**现状问题**：
- 检索到记忆后，直接返回给用户
- 不判断记忆是否过时
- 不判断记忆是否矛盾
- 用户需要自己判断可信度

**元认知解决**：
```
检索记忆 → 元认知评估 → 附加置信度 → 返回用户
```

用户看到：
```
记忆内容: "RTS 项目使用 pytdx 连接池"
置信度: 95% (最近访问: 2天前，无矛盾记录)
⚠️ 警告: 该记忆可能与 2026-05-10 的记录冲突
```

---

## 🏗️ 架构设计

### 2.1 评估维度

#### 1. 完整性（Completeness）

**问题**：记忆是否包含足够信息？

**评分标准**：
```python
def calc_completeness(memory) -> float:
    score = 0.0
    
    # 有标题 → +0.2
    if memory.has_title():
        score += 0.2
    
    # 有正文（> 100 字）→ +0.3
    if len(memory.content) > 100:
        score += 0.3
    
    # 有代码示例 → +0.2
    if memory.has_code_blocks():
        score += 0.2
    
    # 有标签 → +0.1
    if memory.tags:
        score += 0.1
    
    # 有引用 → +0.2
    if memory.references:
        score += 0.2
    
    return min(score, 1.0)
```

---

#### 2. 一致性（Consistency）

**问题**：记忆是否与其他记忆矛盾？

**评分标准**：
```python
def calc_consistency(memory, all_memories) -> float:
    """
    检查记忆是否与其他记忆一致
    """
    conflicts = find_conflicts(memory, all_memories)
    
    if len(conflicts) == 0:
        return 1.0  # 无矛盾
    elif len(conflicts) == 1:
        return 0.7  # 1 个矛盾
    elif len(conflicts) <= 3:
        return 0.4  # 2-3 个矛盾
    else:
        return 0.1  # 多个矛盾
```

**矛盾检测算法**：
```python
def find_conflicts(memory, all_memories) -> List:
    """
    检测矛盾
    
    矛盾类型：
    1. 数值矛盾：A 说"端口 8765"，B 说"端口 8766"
    2. 时间矛盾：A 说"已完成"，B 说"待执行"
    3. 状态矛盾：A 说"正常"，B 说"报错"
    """
    conflicts = []
    
    for other in all_memories:
        if other.id == memory.id:
            continue
        
        # 提取关键事实
        facts_a = extract_facts(memory)
        facts_b = extract_facts(other)
        
        # 检查矛盾
        for fact_a in facts_a:
            for fact_b in facts_b:
                if is_contradictory(fact_a, fact_b):
                    conflicts.append({
                        'memory_a': memory.id,
                        'memory_b': other.id,
                        'fact_a': fact_a,
                        'fact_b': fact_b
                    })
    
    return conflicts
```

---

#### 3. 时效性（Timeliness）

**问题**：记忆是否过时？

**评分标准**：
```python
def calc_timeliness(memory) -> float:
    """
    评估记忆的时效性
    """
    days_since_update = (now - memory.updated_at).days
    
    # 根据记忆类型判断过期时间
    if memory.type == 'config':
        # 配置信息：30 天过期
        if days_since_update <= 30:
            return 1.0
        elif days_since_update <= 90:
            return 0.5
        else:
            return 0.1
    
    elif memory.type == 'bug-fix':
        # bug 修复：永久有效
        return 1.0
    
    elif memory.type == 'status':
        # 状态信息：7 天过期
        if days_since_update <= 7:
            return 1.0
        elif days_since_update <= 30:
            return 0.3
        else:
            return 0.0
    
    else:
        # 默认：90 天过期
        if days_since_update <= 90:
            return 0.8
        else:
            return 0.3
```

---

#### 4. 可验证性（Verifiability）

**问题**：记忆是否可以被验证？

**评分标准**：
```python
def calc_verifiability(memory) -> float:
    """
    评估记忆的可验证性
    """
    score = 0.0
    
    # 有代码示例（可运行验证）→ +0.3
    if memory.has_code_blocks():
        score += 0.3
    
    # 有文件路径（可检查存在性）→ +0.2
    if memory.has_file_paths():
        score += 0.2
    
    # 有命令（可执行验证）→ +0.2
    if memory.has_commands():
        score += 0.2
    
    # 被其他记忆引用 → +0.3
    if memory.reference_count > 0:
        score += 0.3
    
    return min(score, 1.0)
```

---

### 2.2 综合评分

```python
def calc_meta_cognitive_score(memory) -> dict:
    """
    计算元认知评分
    
    Returns:
        {
            'completeness': 0.8,
            'consistency': 1.0,
            'timeliness': 0.9,
            'verifiability': 0.7,
            'overall': 0.85,
            'confidence': 'high',  # high / medium / low
            'warnings': [],
            'suggestions': []
        }
    """
    completeness = calc_completeness(memory)
    consistency = calc_consistency(memory, all_memories)
    timeliness = calc_timeliness(memory)
    verifiability = calc_verifiability(memory)
    
    # 加权平均
    overall = (
        completeness * 0.25 +
        consistency * 0.35 +  # 一致性最重要
        timeliness * 0.25 +
        verifiability * 0.15
    )
    
    # 置信度等级
    if overall >= 0.8:
        confidence = 'high'
    elif overall >= 0.5:
        confidence = 'medium'
    else:
        confidence = 'low'
    
    # 生成警告
    warnings = []
    if consistency < 0.5:
        warnings.append("⚠️ 与其他记忆存在矛盾")
    if timeliness < 0.5:
        warnings.append("⚠️ 记忆可能已过期")
    if completeness < 0.5:
        warnings.append("⚠️ 记忆信息不完整")
    
    # 生成建议
    suggestions = []
    if completeness < 0.7:
        suggestions.append("💡 建议补充代码示例或文件路径")
    if verifiability < 0.5:
        suggestions.append("💡 建议添加可验证的信息")
    
    return {
        'completeness': completeness,
        'consistency': consistency,
        'timeliness': timeliness,
        'verifiability': verifiability,
        'overall': overall,
        'confidence': confidence,
        'warnings': warnings,
        'suggestions': suggestions
    }
```

---

## 🔧 实现方案

### 3.1 核心脚本

**文件**: `_memory/tools/_meta_cognition.py`

```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CFA 元认知层模块

功能：
  - 评估记忆质量（完整性/一致性/时效性/可验证性）
  - 生成置信度评分
  - 检测记忆矛盾
  - 提供改进建议

作者: 思源
创建: 2026-05-20
"""

import re
import json
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

MEMORY_DIR = Path(__file__).parent.parent
MEMORY_SUBDIR = MEMORY_DIR / 'memory'
META_LOG = MEMORY_DIR / 'meta_cognition_log.json'


class MetaCognitiveEvaluator:
    """元认知评估器"""
    
    def __init__(self):
        self.all_memories = {}
        self._load_memories()
    
    def _load_memories(self):
        """加载所有记忆"""
        if MEMORY_SUBDIR.exists():
            for md_file in MEMORY_SUBDIR.glob('*.md'):
                memory = self._parse_memory(md_file)
                self.all_memories[md_file.stem] = memory
    
    def _parse_memory(self, file_path: Path) -> dict:
        """解析记忆文件"""
        content = file_path.read_text(encoding='utf-8')
        
        memory = {
            'id': file_path.stem,
            'path': str(file_path),
            'content': content,
            'title': '',
            'tags': [],
            'has_code': bool(re.search(r'```', content)),
            'has_paths': bool(re.search(r'[Dd]:\\|/[a-z]+/', content)),
            'has_commands': bool(re.search(r'`(cd|python|npm|git)', content)),
            'word_count': len(content),
            'updated_at': datetime.fromtimestamp(file_path.stat().st_mtime),
            'reference_count': 0
        }
        
        # 提取标题
        if content.startswith('# '):
            first_line = content.split('\n')[0]
            memory['title'] = first_line[2:].strip()
        
        # 提取标签
        if 'tags:' in content:
            for line in content.split('\n'):
                if line.startswith('tags:'):
                    memory['tags'] = [t.strip() for t in line.split(':')[1].split(',')]
                    break
        
        return memory
    
    def evaluate(self, memory_id: str) -> dict:
        """
        评估指定记忆
        
        Args:
            memory_id: 记忆 ID
        
        Returns:
            元认知评分报告
        """
        if memory_id not in self.all_memories:
            return {'error': f'记忆不存在: {memory_id}'}
        
        memory = self.all_memories[memory_id]
        
        # 计算各项评分
        completeness = self._calc_completeness(memory)
        consistency = self._calc_consistency(memory)
        timeliness = self._calc_timeliness(memory)
        verifiability = self._calc_verifiability(memory)
        
        # 综合评分
        overall = (
            completeness * 0.25 +
            consistency * 0.35 +
            timeliness * 0.25 +
            verifiability * 0.15
        )
        
        # 置信度等级
        if overall >= 0.8:
            confidence = 'high'
        elif overall >= 0.5:
            confidence = 'medium'
        else:
            confidence = 'low'
        
        # 生成警告和建议
        warnings = self._generate_warnings(memory, completeness, consistency, timeliness)
        suggestions = self._generate_suggestions(completeness, verifiability)
        
        result = {
            'memory_id': memory_id,
            'timestamp': datetime.now().isoformat(),
            'scores': {
                'completeness': round(completeness, 2),
                'consistency': round(consistency, 2),
                'timeliness': round(timeliness, 2),
                'verifiability': round(verifiability, 2),
                'overall': round(overall, 2)
            },
            'confidence': confidence,
            'warnings': warnings,
            'suggestions': suggestions
        }
        
        # 记录日志
        self._log_evaluation(result)
        
        return result
    
    def _calc_completeness(self, memory: dict) -> float:
        """计算完整性分数"""
        score = 0.0
        
        # 有标题 → +0.2
        if memory['title']:
            score += 0.2
        
        # 有正文（> 100 字）→ +0.3
        if memory['word_count'] > 100:
            score += 0.3
        
        # 有代码示例 → +0.2
        if memory['has_code']:
            score += 0.2
        
        # 有标签 → +0.1
        if memory['tags']:
            score += 0.1
        
        # 被引用 → +0.2
        if memory['reference_count'] > 0:
            score += 0.2
        
        return min(score, 1.0)
    
    def _calc_consistency(self, memory: dict) -> float:
        """计算一致性分数"""
        conflicts = self._find_conflicts(memory)
        
        if len(conflicts) == 0:
            return 1.0
        elif len(conflicts) == 1:
            return 0.7
        elif len(conflicts) <= 3:
            return 0.4
        else:
            return 0.1
    
    def _find_conflicts(self, memory: dict) -> List:
        """查找矛盾记忆"""
        conflicts = []
        
        # 简单实现：检查是否有相同标题但不同内容的记忆
        for other_id, other in self.all_memories.items():
            if other_id == memory['id']:
                continue
            
            # 检查标题相似度
            if memory['title'] and other['title']:
                if memory['title'] == other['title']:
                    # 标题相同但内容不同 → 可能矛盾
                    if memory['content'][:100] != other['content'][:100]:
                        conflicts.append({
                            'type': 'duplicate_title',
                            'other_id': other_id,
                            'description': f"与 {other_id} 标题相同但内容不同"
                        })
        
        return conflicts
    
    def _calc_timeliness(self, memory: dict) -> float:
        """计算时效性分数"""
        days_since_update = (datetime.now() - memory['updated_at']).days
        
        # 默认：90 天过期
        if days_since_update <= 7:
            return 1.0
        elif days_since_update <= 30:
            return 0.8
        elif days_since_update <= 90:
            return 0.5
        elif days_since_update <= 180:
            return 0.3
        else:
            return 0.1
    
    def _calc_verifiability(self, memory: dict) -> float:
        """计算可验证性分数"""
        score = 0.0
        
        # 有代码示例 → +0.3
        if memory['has_code']:
            score += 0.3
        
        # 有文件路径 → +0.2
        if memory['has_paths']:
            score += 0.2
        
        # 有命令 → +0.2
        if memory['has_commands']:
            score += 0.2
        
        # 被引用 → +0.3
        if memory['reference_count'] > 0:
            score += 0.3
        
        return min(score, 1.0)
    
    def _generate_warnings(self, memory: dict, completeness: float, 
                          consistency: float, timeliness: float) -> List[str]:
        """生成警告"""
        warnings = []
        
        if consistency < 0.5:
            warnings.append("⚠️ 与其他记忆存在矛盾")
        
        if timeliness < 0.5:
            days = (datetime.now() - memory['updated_at']).days
            warnings.append(f"⚠️ 记忆已 {days} 天未更新，可能已过期")
        
        if completeness < 0.5:
            warnings.append("⚠️ 记忆信息不完整，建议补充")
        
        return warnings
    
    def _generate_suggestions(self, completeness: float, verifiability: float) -> List[str]:
        """生成改进建议"""
        suggestions = []
        
        if completeness < 0.7:
            suggestions.append("💡 建议补充代码示例或文件路径")
        
        if verifiability < 0.5:
            suggestions.append("💡 建议添加可验证的信息（命令、文件路径）")
        
        return suggestions
    
    def _log_evaluation(self, result: dict):
        """记录评估日志"""
        if META_LOG.exists():
            try:
                with open(META_LOG, 'r', encoding='utf-8') as f:
                    logs = json.load(f)
            except:
                logs = []
        else:
            logs = []
        
        logs.append(result)
        logs = logs[-100:]  # 只保留最近 100 条
        
        with open(META_LOG, 'w', encoding='utf-8') as f:
            json.dump(logs, f, ensure_ascii=False, indent=2)
    
    def evaluate_all(self) -> dict:
        """
        评估所有记忆
        
        Returns:
            统计报告
        """
        results = {}
        
        for memory_id in self.all_memories:
            results[memory_id] = self.evaluate(memory_id)
        
        # 统计
        stats = {
            'total': len(results),
            'high_confidence': sum(1 for r in results.values() if r.get('confidence') == 'high'),
            'medium_confidence': sum(1 for r in results.values() if r.get('confidence') == 'medium'),
            'low_confidence': sum(1 for r in results.values() if r.get('confidence') == 'low'),
            'with_warnings': sum(1 for r in results.values() if r.get('warnings')),
            'average_score': sum(r['scores']['overall'] for r in results.values()) / len(results) if results else 0
        }
        
        return {
            'statistics': stats,
            'details': results
        }


def main():
    import argparse
    
    parser = argparse.ArgumentParser(description='CFA 元认知层模块')
    parser.add_argument('--memory', type=str, help='评估指定记忆')
    parser.add_argument('--all', action='store_true', help='评估所有记忆')
    
    args = parser.parse_args()
    
    evaluator = MetaCognitiveEvaluator()
    
    if args.memory:
        result = evaluator.evaluate(args.memory)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    elif args.all:
        report = evaluator.evaluate_all()
        print("\n=== 元认知评估报告 ===")
        print(f"总记忆数: {report['statistics']['total']}")
        print(f"高置信度: {report['statistics']['high_confidence']}")
        print(f"中置信度: {report['statistics']['medium_confidence']}")
        print(f"低置信度: {report['statistics']['low_confidence']}")
        print(f"有警告: {report['statistics']['with_warnings']}")
        print(f"平均分数: {report['statistics']['average_score']:.2f}")
    else:
        print("请使用 --memory 或 --all 参数")


if __name__ == '__main__':
    main()
