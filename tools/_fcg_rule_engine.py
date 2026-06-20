#!/usr/bin/env python3
# encoding: utf-8
"""
_fcg_rule_engine.py - FCG规则引擎
==================================

功能：
  1. 可配置的重要性评分系统
  2. 可配置的矛盾处理策略
  3. 记忆生命周期管理
  4. 成长性检测

用法：
  from _fcg_rule_engine import FCGRuleEngine
  
  engine = FCGRuleEngine()
  score = engine.calculate_importance(memory_entry)
  strategy = engine.resolve_conflict(conflict_memories)
"""

import json
import os
from pathlib import Path
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple

# 配置路径
CONFIG_DIR = Path(__file__).parent.parent / "config"
FCG_RULES_FILE = CONFIG_DIR / "fcg_rules.json"


class FCGRuleEngine:
    """FCG规则引擎"""
    
    def __init__(self, config_path: Path = None):
        self.config_path = config_path or FCG_RULES_FILE
        self.rules = self._load_rules()
    
    def _load_rules(self) -> dict:
        """加载规则配置"""
        if not self.config_path.exists():
            raise FileNotFoundError(f"FCG规则配置文件不存在: {self.config_path}")
        
        with open(self.config_path, 'r', encoding='utf-8') as f:
            return json.load(f)
    
    def reload(self):
        """重新加载规则配置"""
        self.rules = self._load_rules()
    
    # ═══════════════════════════════════════════════════════════
    # 重要性评分系统
    # ═══════════════════════════════════════════════════════════
    
    def calculate_importance(self, memory_entry: dict) -> float:
        """
        计算记忆重要性评分
        
        Args:
            memory_entry: 记忆条目（包含access_count, last_access, connections等）
            
        Returns:
            重要性评分（0-100）
        """
        scoring_config = self.rules.get('importance_scoring', {})
        factors = scoring_config.get('factors', {})
        max_score = scoring_config.get('max_score', 100)
        
        total_score = 0.0
        
        # 1. 访问频率评分
        if 'frequency' in factors:
            freq_config = factors['frequency']
            access_count = memory_entry.get('access_count', 0)
            freq_score = self._evaluate_thresholds(access_count, freq_config.get('thresholds', []), 'min_access')
            total_score += freq_score * (freq_config.get('weight', 0) / 100)
        
        # 2. 最近访问评分
        if 'recency' in factors:
            recency_config = factors['recency']
            last_access_str = memory_entry.get('last_access', '')
            days_ago = self._calculate_days_ago(last_access_str)
            recency_score = self._evaluate_thresholds(days_ago, recency_config.get('thresholds', []), 'days_ago', reverse=True)
            total_score += recency_score * (recency_config.get('weight', 0) / 100)
        
        # 3. 关联数量评分
        if 'connections' in factors:
            conn_config = factors['connections']
            connections = memory_entry.get('connections', 0)
            conn_score = self._evaluate_thresholds(connections, conn_config.get('thresholds', []), 'min_links')
            total_score += conn_score * (conn_config.get('weight', 0) / 100)
        
        # 4. 用户评级评分
        if 'user_rating' in factors:
            rating_config = factors['user_rating']
            user_rating = memory_entry.get('user_rating', 0)
            rating_score = self._evaluate_thresholds(user_rating, rating_config.get('thresholds', []), 'rating', reverse=True)
            total_score += rating_score * (rating_config.get('weight', 0) / 100)
        
        # 5. 关键性评分
        if 'criticality' in factors:
            crit_config = factors['criticality']
            title = memory_entry.get('title', '')
            content = memory_entry.get('content', '')
            keywords = crit_config.get('keywords', [])
            
            if any(kw in title or kw in content for kw in keywords):
                total_score += crit_config.get('score_if_match', 10)
        
        return min(total_score, max_score)
    
    def _evaluate_thresholds(self, value, thresholds: list, key: str, reverse: bool = False) -> float:
        """评估阈值，返回评分"""
        if not thresholds:
            return 0.0
        
        # 按阈值排序
        sorted_thresholds = sorted(thresholds, key=lambda x: x.get(key, 0), reverse=reverse)
        
        for threshold in sorted_thresholds:
            threshold_value = threshold.get(key, 0)
            score = threshold.get('score', 0)
            
            if reverse:
                if value <= threshold_value:
                    return score
            else:
                if value >= threshold_value:
                    return score
        
        return 0.0
    
    def _calculate_days_ago(self, date_str: str) -> int:
        """计算距离现在的天数"""
        if not date_str:
            return 9999
        
        try:
            date = datetime.fromisoformat(date_str)
            delta = datetime.now() - date
            return delta.days
        except:
            return 9999
    
    # ═══════════════════════════════════════════════════════════
    # 矛盾处理策略
    # ═══════════════════════════════════════════════════════════
    
    def resolve_conflict(self, memories: List[dict]) -> dict:
        """
        解决记忆矛盾
        
        Args:
            memories: 矛盾的记忆列表
            
        Returns:
            解决结果（包含winner, strategy, reason）
        """
        if not memories:
            return {"winner": None, "strategy": "none", "reason": "无记忆"}
        
        if len(memories) == 1:
            return {"winner": memories[0], "strategy": "single", "reason": "唯一记忆"}
        
        conflict_config = self.rules.get('conflict_handling', {})
        strategies = conflict_config.get('strategies', {})
        
        # 按优先级尝试策略
        sorted_strategies = sorted(
            strategies.items(),
            key=lambda x: x[1].get('priority', 999)
        )
        
        for strategy_name, strategy_config in sorted_strategies:
            if not strategy_config.get('enabled', False):
                continue
            
            winner = self._apply_strategy(strategy_name, strategy_config, memories)
            if winner:
                return {
                    "winner": winner,
                    "strategy": strategy_name,
                    "reason": strategy_config.get('description', '')
                }
        
        # 默认：返回最新的
        return {
            "winner": max(memories, key=lambda m: m.get('created_at', '')),
            "strategy": "default_temporal",
            "reason": "默认时间优先"
        }
    
    def _apply_strategy(self, strategy_name: str, config: dict, memories: List[dict]) -> Optional[dict]:
        """应用特定策略"""
        if strategy_name == 'temporal':
            # 时间优先：返回最新的
            return max(memories, key=lambda m: m.get('created_at', ''))
        
        elif strategy_name == 'authority':
            # 权威优先：返回可信度最高的
            trust_levels = config.get('trust_levels', {})
            return max(
                memories,
                key=lambda m: trust_levels.get(m.get('trust_level', 'unverified'), 0)
            )
        
        elif strategy_name == 'specificity':
            # 具体优先：返回字数最多的
            threshold = config.get('word_count_threshold', 50)
            return max(memories, key=lambda m: len(m.get('content', '')))
        
        elif strategy_name == 'merge':
            # 合并策略：尝试合并（简化版）
            merge_rules = config.get('merge_rules', {})
            if merge_rules.get('complementary', False):
                # TODO: 实现合并逻辑
                return memories[0]  # 暂时返回第一个
        
        return None
    
    # ═══════════════════════════════════════════════════════════
    # 记忆生命周期管理
    # ═══════════════════════════════════════════════════════════
    
    def determine_lifecycle_stage(self, memory_entry: dict) -> str:
        """
        确定记忆生命周期阶段
        
        Returns:
            'active' | 'consolidating' | 'archived'
        """
        lifecycle_config = self.rules.get('lifecycle_rules', {})
        stages = lifecycle_config.get('stages', {})
        
        # 计算重要性评分
        importance_score = self.calculate_importance(memory_entry)
        
        # 计算年龄
        created_at = memory_entry.get('created_at', '')
        age_days = self._calculate_days_ago(created_at)
        
        # 判断阶段
        for stage_name in ['active', 'consolidating', 'archived']:
            stage_config = stages.get(stage_name, {})
            min_score = stage_config.get('min_score', 0)
            max_age = stage_config.get('max_age_days')
            
            if importance_score >= min_score:
                if max_age is None or age_days <= max_age:
                    return stage_name
        
        return 'archived'
    
    def should_cleanup(self, memory_entry: dict) -> bool:
        """判断是否应该清理"""
        lifecycle_config = self.rules.get('lifecycle_rules', {})
        cleanup_interval = lifecycle_config.get('cleanup_interval_days', 90)
        
        stage = self.determine_lifecycle_stage(memory_entry)
        if stage != 'archived':
            return False
        
        age_days = self._calculate_days_ago(memory_entry.get('created_at', ''))
        return age_days > cleanup_interval * 2  # 超过2倍清理周期
    
    # ═══════════════════════════════════════════════════════════
    # 成长性检测
    # ═══════════════════════════════════════════════════════════
    
    def detect_growth(self, memory_entry: dict, history: dict) -> List[dict]:
        """
        检测记忆成长性
        
        Args:
            memory_entry: 当前记忆
            history: 历史数据（包含previous_access_count等）
            
        Returns:
            检测到的成长模式列表
        """
        growth_config = self.rules.get('growth_detection', {})
        patterns = growth_config.get('patterns', [])
        
        detected = []
        
        for pattern in patterns:
            pattern_type = pattern.get('type', '')
            
            if pattern_type == 'frequency_increase':
                # 频率增长检测
                current_count = memory_entry.get('access_count', 0)
                previous_count = history.get('previous_access_count', 0)
                threshold = pattern.get('threshold', 2.0)
                
                if previous_count > 0 and current_count / previous_count >= threshold:
                    detected.append({
                        'pattern': pattern.get('name', ''),
                        'type': 'frequency_increase',
                        'action': pattern.get('action', ''),
                        'value': current_count / previous_count
                    })
            
            elif pattern_type == 'connection_increase':
                # 关联增长检测
                current_links = memory_entry.get('connections', 0)
                previous_links = history.get('previous_connections', 0)
                threshold = pattern.get('threshold', 5)
                
                if current_links - previous_links >= threshold:
                    detected.append({
                        'pattern': pattern.get('name', ''),
                        'type': 'connection_increase',
                        'action': pattern.get('action', ''),
                        'value': current_links - previous_links
                    })
            
            elif pattern_type == 'keyword_density':
                # 关键词密度检测
                content = memory_entry.get('content', '')
                keywords = pattern.get('high_weight_keywords', [])
                min_density = pattern.get('min_density', 0.05)
                
                if content:
                    density = sum(1 for kw in keywords if kw in content) / len(keywords)
                    if density >= min_density:
                        detected.append({
                            'pattern': pattern.get('name', ''),
                            'type': 'keyword_density',
                            'action': pattern.get('action', ''),
                            'value': density
                        })
        
        return detected


# ═══════════════════════════════════════════════════════════
# 便捷函数
# ═══════════════════════════════════════════════════════════

_rule_engine_instance = None

def get_rule_engine() -> FCGRuleEngine:
    """获取规则引擎单例"""
    global _rule_engine_instance
    if _rule_engine_instance is None:
        _rule_engine_instance = FCGRuleEngine()
    return _rule_engine_instance


def calculate_importance(memory_entry: dict) -> float:
    """便捷函数：计算重要性评分"""
    return get_rule_engine().calculate_importance(memory_entry)


def resolve_conflict(memories: List[dict]) -> dict:
    """便捷函数：解决矛盾"""
    return get_rule_engine().resolve_conflict(memories)


if __name__ == "__main__":
    # 测试
    engine = FCGRuleEngine()
    
    print("=== FCG规则引擎测试 ===\n")
    
    # 测试1: 重要性评分
    test_memory = {
        'title': '架构设计决策',
        'content': '核心架构必须采用微服务模式',
        'access_count': 25,
        'last_access': datetime.now().isoformat(),
        'connections': 15,
        'user_rating': 5,
        'created_at': (datetime.now() - timedelta(days=7)).isoformat()
    }
    
    score = engine.calculate_importance(test_memory)
    print(f"测试1: 重要性评分")
    print(f"  输入: access_count=25, days=7, connections=15, rating=5")
    print(f"  评分: {score:.1f}/100")
    print(f"  阶段: {engine.determine_lifecycle_stage(test_memory)}\n")
    
    # 测试2: 矛盾处理
    mem1 = {'id': '1', 'content': '方案A', 'created_at': '2026-01-01', 'trust_level': 'ai_generated'}
    mem2 = {'id': '2', 'content': '方案B', 'created_at': '2026-05-01', 'trust_level': 'user_confirmed'}
    
    result = engine.resolve_conflict([mem1, mem2])
    print(f"测试2: 矛盾处理")
    print(f"  策略: {result['strategy']}")
    print(f"  胜出: {result['winner']['id']}")
    print(f"  原因: {result['reason']}\n")
    
    # 测试3: 成长性检测
    history = {
        'previous_access_count': 10,
        'previous_connections': 5
    }
    
    growth = engine.detect_growth(test_memory, history)
    print(f"测试3: 成长性检测")
    print(f"  检测到 {len(growth)} 个成长模式:")
    for g in growth:
        print(f"    - {g['pattern']}: {g['value']:.2f}")
