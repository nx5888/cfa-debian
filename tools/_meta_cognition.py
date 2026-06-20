#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CFA 元认知层模块 v1.0

功能：
  - 评估记忆质量（完整性/一致性/时效性/可验证性）
  - 生成置信度评分
  - 检测记忆矛盾
  - 提供改进建议

v1.0 实现：
  - 四维评估算法
  - 矛盾检测（标题冲突/内容矛盾）
  - 置信度分级（high/medium/low）
  - 评估日志记录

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
META_CONFIG = MEMORY_DIR / '_meta_config.json'


class MetaCognitiveEvaluator:
    """元认知评估器"""
    
    def __init__(self):
        self.config = self._load_config()
        self.all_memories = {}
        self._load_memories()
    
    def _load_config(self) -> dict:
        """加载配置"""
        default_config = {
            'enabled': True,
            'weights': {
                'completeness': 0.25,
                'consistency': 0.35,
                'timeliness': 0.25,
                'verifiability': 0.15
            },
            'thresholds': {
                'high': 0.8,
                'medium': 0.5
            },
            'timeliness_rules': {
                'config': 30,      # 配置信息 30 天过期
                'status': 7,       # 状态信息 7 天过期
                'bug_fix': 365,    # bug 修复永久有效
                'default': 90      # 默认 90 天过期
            }
        }
        
        if META_CONFIG.exists():
            try:
                with open(META_CONFIG, 'r', encoding='utf-8') as f:
                    user_config = json.load(f)
                # 合并配置
                for key in user_config:
                    if key in default_config and isinstance(default_config[key], dict):
                        default_config[key].update(user_config[key])
                    else:
                        default_config[key] = user_config[key]
            except Exception as e:
                print(f"[WARN] 加载配置失败: {e}")
        
        return default_config
    
    def _load_memories(self):
        """加载所有记忆"""
        if not MEMORY_SUBDIR.exists():
            return
        
        for md_file in MEMORY_SUBDIR.glob('*.md'):
            if not md_file.name.startswith('202'):
                continue
            
            memory = self._parse_memory(md_file)
            self.all_memories[md_file.stem] = memory
        
        print(f"[OK] 加载 {len(self.all_memories)} 个记忆")
    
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
            'has_paths': bool(re.search(r'[Dd]:\\\\|/[a-z]+/', content, re.IGNORECASE)),
            'has_commands': bool(re.search(r'`(cd|python|npm|git|curl)', content)),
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
        weights = self.config['weights']
        overall = (
            completeness * weights['completeness'] +
            consistency * weights['consistency'] +
            timeliness * weights['timeliness'] +
            verifiability * weights['verifiability']
        )
        
        # 置信度等级
        thresholds = self.config['thresholds']
        if overall >= thresholds['high']:
            confidence = 'high'
        elif overall >= thresholds['medium']:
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
        
        # 有标题 -> +0.2
        if memory['title']:
            score += 0.2
        
        # 有正文（> 100 字）-> +0.3
        if memory['word_count'] > 100:
            score += 0.3
        
        # 有代码示例 -> +0.2
        if memory['has_code']:
            score += 0.2
        
        # 有标签 -> +0.1
        if memory['tags']:
            score += 0.1
        
        # 被其他记忆引用 -> +0.2
        # （简化实现：检查内容中是否有 references 字段）
        if 'references:' in memory['content'].lower():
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
        
        for other_id, other in self.all_memories.items():
            if other_id == memory['id']:
                continue
            
            # 检查 1: 标题相同但内容不同
            if memory['title'] and other['title']:
                if memory['title'] == other['title']:
                    # 标题相同但前 200 字符不同 -> 可能矛盾
                    if memory['content'][:200] != other['content'][:200]:
                        conflicts.append({
                            'type': 'duplicate_title',
                            'other_id': other_id,
                            'description': f"与 {other_id} 标题相同但内容不同"
                        })
            
            # 检查 2: 同一天的记忆但内容矛盾（简化：检查关键词冲突）
            if self._is_same_day(memory, other):
                contradiction_keywords = [
                    ('已完成', '待执行'),
                    ('正常', '报错'),
                    ('成功', '失败'),
                    ('启用', '禁用')
                ]
                
                for kw_a, kw_b in contradiction_keywords:
                    if kw_a in memory['content'] and kw_b in other['content']:
                        conflicts.append({
                            'type': 'contradiction',
                            'other_id': other_id,
                            'keywords': (kw_a, kw_b),
                            'description': f"与 {other_id} 存在矛盾 ({kw_a} vs {kw_b})"
                        })
                        break  # 只报告第一个矛盾
        
        return conflicts
    
    def _is_same_day(self, mem_a: dict, mem_b: dict) -> bool:
        """检查两个记忆是否是同一天"""
        return mem_a['updated_at'].date() == mem_b['updated_at'].date()
    
    def _calc_timeliness(self, memory: dict) -> float:
        """计算时效性分数"""
        days_since_update = (datetime.now() - memory['updated_at']).days
        
        # 根据记忆类型判断过期时间
        # 简化实现：根据标签判断类型
        memory_type = 'default'
        tags_lower = [t.lower() for t in memory['tags']]
        
        if any('config' in t for t in tags_lower):
            memory_type = 'config'
        elif any('status' in t or 'progress' in t for t in tags_lower):
            memory_type = 'status'
        elif any('bug' in t or 'fix' in t for t in tags_lower):
            memory_type = 'bug_fix'
        
        # 获取过期天数
        expiry_days = self.config['timeliness_rules'].get(memory_type, 90)
        
        # 计算分数（线性衰减）
        if days_since_update <= expiry_days * 0.3:
            return 1.0
        elif days_since_update <= expiry_days * 0.6:
            return 0.8
        elif days_since_update <= expiry_days:
            return 0.5
        elif days_since_update <= expiry_days * 2:
            return 0.3
        else:
            return 0.1
    
    def _calc_verifiability(self, memory: dict) -> float:
        """计算可验证性分数"""
        score = 0.0
        
        # 有代码示例（可运行验证）-> +0.3
        if memory['has_code']:
            score += 0.3
        
        # 有文件路径（可检查存在性）-> +0.2
        if memory['has_paths']:
            score += 0.2
        
        # 有命令（可执行验证）-> +0.2
        if memory['has_commands']:
            score += 0.2
        
        # 被其他记忆引用 -> +0.3
        if 'references:' in memory['content'].lower():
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
    parser.add_argument('--detail', action='store_true', help='显示详细信息')
    
    args = parser.parse_args()
    
    evaluator = MetaCognitiveEvaluator()
    
    if args.memory:
        result = evaluator.evaluate(args.memory)
        print("\n=== 元认知评估报告 ===")
        print(f"记忆 ID: {result['memory_id']}")
        print(f"评估时间: {result['timestamp']}")
        print(f"\n评分:")
        for key, value in result['scores'].items():
            print(f"  {key}: {value}")
        print(f"\n置信度: {result['confidence'].upper()}")
        
        if result['warnings']:
            print(f"\n警告:")
            for w in result['warnings']:
                print(f"  {w}")
        
        if result['suggestions']:
            print(f"\n建议:")
            for s in result['suggestions']:
                print(f"  {s}")
    
    elif args.all:
        report = evaluator.evaluate_all()
        stats = report['statistics']
        
        print("\n=== 元认知评估报告 ===")
        print(f"总记忆数: {stats['total']}")
        print(f"高置信度: {stats['high_confidence']}")
        print(f"中置信度: {stats['medium_confidence']}")
        print(f"低置信度: {stats['low_confidence']}")
        print(f"有警告: {stats['with_warnings']}")
        print(f"平均分数: {stats['average_score']:.2f}")
        
        if args.detail:
            print(f"\n=== 详细评估 ===")
            for mem_id, result in sorted(report['details'].items(), 
                                         key=lambda x: x[1]['scores']['overall'], 
                                         reverse=True)[:10]:
                print(f"\n{mem_id}:")
                print(f"  评分: {result['scores']['overall']}")
                print(f"  置信度: {result['confidence']}")
                if result['warnings']:
                    print(f"  警告: {', '.join(result['warnings'])}")
    
    else:
        print("请使用 --memory 或 --all 参数")
        print("\n示例:")
        print("  python _meta_cognition.py --memory 2026-05-20")
        print("  python _meta_cognition.py --all")
        print("  python _meta_cognition.py --all --detail")


if __name__ == '__main__':
    main()
