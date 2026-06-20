#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CFA 预测性记忆模块 v1.0

功能：
  - 检测上下文变化
  - 预测用户需要的记忆
  - 预加载到缓存
  - 记录预测准确率

v1.0 实现：
  - 基于规则的预测器
  - 四级预加载策略
  - 预测日志记录
  - 缓存管理

作者: 思源
创建: 2026-05-20
"""

import json
import os
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from collections import Counter

MEMORY_DIR = Path(__file__).parent.parent
PREDICT_CACHE = MEMORY_DIR / '_cache' / 'predictive_memory.json'
PREDICT_LOG = MEMORY_DIR / 'predict_log.json'
PREDICT_CONFIG = MEMORY_DIR / '_predict_config.json'
MEMORY_SUBDIR = MEMORY_DIR / 'memory'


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
                'keywords': List[str],
                'recent_tasks': List[str]
            }
        
        Returns:
            预加载的记忆 ID 列表
        """
        if not self.config.get('enabled', True):
            print("[PREDICT] 预测功能已禁用")
            return []
        
        print("\n[PREDICT] 开始预测记忆需求...")
        
        # 1. 预测
        predictions = self.predictor.predict(context)
        
        if not predictions:
            print("[PREDICT] 无预测结果")
            return []
        
        # 2. 预加载
        loaded = self._preload_memories(predictions)
        
        # 3. 记录
        self._log_prediction(context, predictions, loaded)
        
        print(f"[PREDICT] 预加载 {len(loaded)} 个记忆")
        
        return loaded
    
    def _preload_memories(self, predictions: List[Tuple[str, float]]) -> List[str]:
        """
        预加载记忆到缓存
        
        Args:
            predictions: [(memory_id, confidence), ...]
        
        Returns:
            成功加载的记忆 ID 列表
        """
        loaded = []
        max_predictions = self.config.get('max_predictions', 10)
        min_confidence = self.config.get('min_confidence', 0.5)
        
        # 过滤低置信度
        predictions = [
            (mem_id, conf) 
            for mem_id, conf in predictions 
            if conf >= min_confidence
        ][:max_predictions]
        
        for memory_id, confidence in predictions:
            try:
                # 根据置信度决定加载策略
                if confidence >= 0.9:
                    # L1: 立即加载全文
                    content = self._load_memory_full(memory_id)
                    if content:
                        self.cache['immediate'][memory_id] = {
                            'content': content[:1000],  # 只缓存前 1000 字符
                            'loaded_at': datetime.now().isoformat(),
                            'confidence': confidence
                        }
                        loaded.append(memory_id)
                        print(f"  [L1] {memory_id} (confidence={confidence:.2f})")
                    
                elif confidence >= 0.7:
                    # L2: 延迟加载（只加载元数据）
                    metadata = self._load_memory_metadata(memory_id)
                    if metadata:
                        self.cache['delayed'][memory_id] = {
                            'metadata': metadata,
                            'loaded_at': datetime.now().isoformat(),
                            'confidence': confidence
                        }
                        loaded.append(memory_id)
                        print(f"  [L2] {memory_id} (confidence={confidence:.2f})")
                    
                elif confidence >= 0.5:
                    # L3: 索引预热（只记录 ID）
                    self.cache['indexed'].append({
                        'memory_id': memory_id,
                        'loaded_at': datetime.now().isoformat(),
                        'confidence': confidence
                    })
                    loaded.append(memory_id)
                    print(f"  [L3] {memory_id} (confidence={confidence:.2f})")
            except Exception as e:
                print(f"  [ERROR] {memory_id}: {e}")
        
        # 保存缓存
        self._save_cache()
        
        return loaded
    
    def _load_memory_full(self, memory_id: str) -> str:
        """加载记忆全文"""
        # 从 memory/ 目录查找
        memory_path = MEMORY_SUBDIR / f"{memory_id}.md"
        if memory_path.exists():
            return memory_path.read_text(encoding='utf-8')
        return ""
    
    def _load_memory_metadata(self, memory_id: str) -> dict:
        """加载记忆元数据"""
        memory_path = MEMORY_SUBDIR / f"{memory_id}.md"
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
        # 确保 time 是字符串
        time_val = context.get('time', datetime.now())
        if isinstance(time_val, datetime):
            time_val = time_val.isoformat()
        
        log_entry = {
            'timestamp': datetime.now().isoformat(),
            'context': {
                'project': context.get('project'),
                'time': time_val,
                'keywords': context.get('keywords', [])[:5]
            },
            'predictions': len(predictions),
            'loaded': len(loaded),
            'memory_ids': loaded[:5]  # 只记录前 5 个
        }
        
        # 追加到日志
        if PREDICT_LOG.exists():
            try:
                with open(PREDICT_LOG, 'r', encoding='utf-8') as f:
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
            except Exception as e:
                print(f"[WARN] 加载配置失败: {e}")
        
        return default_config
    
    def get_cached_memory(self, memory_id: str) -> Optional[str]:
        """获取缓存的记忆内容"""
        if memory_id in self.cache['immediate']:
            return self.cache['immediate'][memory_id]['content']
        return None


class RuleBasedPredictor:
    """基于规则的预测器"""
    
    def __init__(self):
        self.rules = [
            ProjectContextRule(),
            KeywordMatchRule(),
            TimePatternRule(),
            RecentAccessRule()
        ]
    
    def predict(self, context: dict) -> List[Tuple[str, float]]:
        """
        预测需要的记忆
        
        Returns:
            [(memory_id, confidence), ...]
        """
        predictions = []
        
        for rule in self.rules:
            try:
                if rule.matches(context):
                    memory_ids = rule.get_memories(context)
                    predictions.extend([
                        (mem_id, rule.confidence) 
                        for mem_id in memory_ids
                    ])
            except Exception as e:
                print(f"[WARN] 规则执行失败 {rule.__class__.__name__}: {e}")
        
        # 去重并按置信度排序
        seen = set()
        unique_predictions = []
        for mem_id, conf in sorted(predictions, key=lambda x: x[1], reverse=True):
            if mem_id not in seen:
                seen.add(mem_id)
                unique_predictions.append((mem_id, conf))
        
        return unique_predictions


class ProjectContextRule:
    """规则 1: 项目上下文"""
    confidence = 0.9
    
    def matches(self, context):
        return 'project' in context and context['project']
    
    def get_memories(self, context):
        """返回项目相关的记忆"""
        project = context.get('project', '').lower()
        
        memories = []
        
        # 扫描 memory/ 目录，查找包含项目名称的记忆
        if MEMORY_SUBDIR.exists():
            for md_file in MEMORY_SUBDIR.glob('*.md'):
                try:
                    content = md_file.read_text(encoding='utf-8').lower()
                    if project in content:
                        memories.append(md_file.stem)
                except:
                    pass
        
        return memories[:5]  # 最多返回 5 个


class KeywordMatchRule:
    """规则 2: 关键词匹配"""
    confidence = 0.7
    
    def matches(self, context):
        return 'keywords' in context and len(context['keywords']) > 0
    
    def get_memories(self, context):
        """返回包含关键词的最近记忆"""
        keywords = context.get('keywords', [])
        
        memories = []
        
        # 扫描最近 7 天的记忆
        if MEMORY_SUBDIR.exists():
            for md_file in sorted(MEMORY_SUBDIR.glob('202*.md'), reverse=True)[:7]:
                try:
                    content = md_file.read_text(encoding='utf-8').lower()
                    if any(kw.lower() in content for kw in keywords):
                        memories.append(md_file.stem)
                except:
                    pass
        
        return memories[:5]


class TimePatternRule:
    """规则 3: 时间模式"""
    confidence = 0.5
    
    def matches(self, context):
        return 'time' in context
    
    def get_memories(self, context):
        """根据时间模式返回记忆"""
        time = context.get('time')
        if isinstance(time, str):
            try:
                time = datetime.fromisoformat(time)
            except:
                return []
        
        memories = []
        
        # 周一早上 -> 加载上周总结
        if time.weekday() == 0 and time.hour < 12:
            # 查找最近的 consolidate 文件
            consolidate_dir = MEMORY_SUBDIR / 'consolidate'
            if consolidate_dir.exists():
                for md_file in sorted(consolidate_dir.glob('*.md'), reverse=True)[:2]:
                    memories.append(f"consolidate/{md_file.stem}")
        
        return memories


class RecentAccessRule:
    """规则 4: 最近访问"""
    confidence = 0.6
    
    def matches(self, context):
        return True  # 总是匹配
    
    def get_memories(self, context):
        """返回最近访问的记忆"""
        memories = []
        
        # 扫描最近的记忆文件（按修改时间）
        if MEMORY_SUBDIR.exists():
            md_files = list(MEMORY_SUBDIR.glob('202*.md'))
            # 按修改时间排序
            md_files.sort(key=lambda f: f.stat().st_mtime, reverse=True)
            
            # 返回最近 3 个
            for md_file in md_files[:3]:
                memories.append(md_file.stem)
        
        return memories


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
        print(f"\n[TEST] 预加载 {len(loaded)} 个记忆")
        print(f"[TEST] 缓存: {len(predictor.cache['immediate'])} 立即, "
              f"{len(predictor.cache['delayed'])} 延迟, "
              f"{len(predictor.cache['indexed'])} 索引")
    else:
        loaded = predictor.on_session_start(context)
        print(f"\n[OK] 预加载 {len(loaded)} 个记忆")


if __name__ == '__main__':
    main()
