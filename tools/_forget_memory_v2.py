#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CFA 主动遗忘模块 v2.0

功能：
  - 四分评分算法（新鲜度 + 访问频率 + 重要性 + 关联性）
  - 五级降级体系（L0 活跃 → L4 待删除）
  - 完全可逆（支持升级和恢复）
  - 遗忘日志记录
  
v2.0 核心改进：
  - 废弃 14/30 天时间驱动规则
  - 改用纯评分驱动的价值遗忘
  - 新增关联性评分（被引用次数）
  - 新增 L4 待删除级（30 天缓冲）

作者: 思源
创建: 2026-05-20
"""

import os
import sys
import json
import math
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Tuple

# 设置路径
MEMORY_DIR = Path(__file__).parent.parent
MEMORY_SUBDIR = MEMORY_DIR / 'memory'
CONSOLIDATE_DIR = MEMORY_DIR / 'memory' / 'consolidate'
ARCHIVE_DIR = MEMORY_DIR / 'memory' / 'archive'
FREEZER_DIR = MEMORY_DIR / 'memory' / 'freezer'
FORGET_LOG = MEMORY_DIR / 'forget_log.json'
FORGET_CONFIG = MEMORY_DIR / '_forget_config.json'


class MemoryMetadata:
    """记忆元数据"""
    
    def __init__(self, file_path: Path):
        self.file_path = file_path
        self.created_at = None
        self.updated_at = None
        self.last_accessed = None
        self.access_count = 0
        self.access_history = []  # 最近 50 次访问
        self.importance = 'medium'  # critical / high / medium / low
        self.tags = []
        self.references = []  # 引用的其他记忆 ID
        self.forget_level = 0  # 0-4
        self.forgotten_at = None
        self.previous_level = None
        self.protected = False
        self.score = 0.5
        
        self._load()
    
    def _load(self):
        """从文件头部加载元数据（YAML front matter）"""
        try:
            content = self.file_path.read_text(encoding='utf-8')
            
            # 解析 front matter
            if content.startswith('---'):
                end = content.find('---', 3)
                if end > 0:
                    yaml_block = content[3:end].strip()
                    
                    for line in yaml_block.split('\n'):
                        if ':' in line:
                            key, value = line.split(':', 1)
                            key = key.strip()
                            value = value.strip()
                            
                            if key == 'created_at':
                                self.created_at = datetime.fromisoformat(value)
                            elif key == 'last_accessed':
                                self.last_accessed = datetime.fromisoformat(value)
                            elif key == 'access_count':
                                self.access_count = int(value)
                            elif key == 'importance':
                                self.importance = value
                            elif key == 'tags':
                                self.tags = [t.strip() for t in value.split(',')]
                            elif key == 'forget_level':
                                self.forget_level = int(value)
                            elif key == 'protected':
                                self.protected = value.lower() == 'true'
        except Exception as e:
            print(f"  ⚠️ 加载元数据失败 {self.file_path}: {e}")
    
    def save(self):
        """保存元数据到文件头部"""
        try:
            content = self.file_path.read_text(encoding='utf-8')
            
            # 构建 YAML front matter
            yaml_lines = [
                '---',
                f'created_at: {self.created_at.isoformat() if self.created_at else datetime.now().isoformat()}',
                f'last_accessed: {self.last_accessed.isoformat() if self.last_accessed else datetime.now().isoformat()}',
                f'access_count: {self.access_count}',
                f'importance: {self.importance}',
                f'tags: {", ".join(self.tags)}',
                f'forget_level: {self.forget_level}',
                f'protected: {self.protected}',
                '---',
                ''
            ]
            
            # 移除旧的 front matter
            if content.startswith('---'):
                end = content.find('---', 3)
                if end > 0:
                    content = content[end + 3:].lstrip('\n')
            
            # 写入新的 front matter
            new_content = '\n'.join(yaml_lines) + content
            self.file_path.write_text(new_content, encoding='utf-8')
        except Exception as e:
            print(f"  ❌ 保存元数据失败 {self.file_path}: {e}")


class CFAForgetter:
    """CFA 主动遗忘引擎"""
    
    def __init__(self):
        self.config = self._load_config()
        self.all_memories = {}  # {file_path: MemoryMetadata}
        self.forget_log = []
        
    def _load_config(self) -> dict:
        """加载配置文件"""
        default_config = {
            'enabled': True,
            'weights': {
                'recency': 0.25,
                'access_frequency': 0.35,
                'importance': 0.25,
                'relevance': 0.15
            },
            'thresholds': {
                'L0_min': 0.7,
                'L1_min': 0.5,
                'L2_min': 0.3,
                'L3_min': 0.15
            },
            'protected_patterns': [
                'MEMORY.md',
                'USER.md',
                'SOUL.md',
                'TASK.md',
                'AGENTS.md',
                'CHEATSHEET.md',
                'PROFILE.md'
            ],
            'trigger': {
                'on_session_start': True,
                'interval_hours': 24,
                'memory_threshold': 100
            },
            'dry_run': False
        }
        
        if FORGET_CONFIG.exists():
            try:
                with open(FORGET_CONFIG, 'r', encoding='utf-8') as f:
                    user_config = json.load(f)
                # 合并配置
                for key in user_config:
                    if key in default_config and isinstance(default_config[key], dict):
                        default_config[key].update(user_config[key])
                    else:
                        default_config[key] = user_config[key]
            except Exception as e:
                print(f"⚠️ 加载配置失败，使用默认配置: {e}")
        
        return default_config
    
    def scan_memories(self):
        """扫描所有记忆文件"""
        print("\n[SCAN] 扫描记忆文件...")
        
        # 扫描 memory/ 目录
        if MEMORY_SUBDIR.exists():
            for md_file in MEMORY_SUBDIR.glob('*.md'):
                if md_file.name.startswith('202'):  # daily log 格式
                    metadata = MemoryMetadata(md_file)
                    self.all_memories[str(md_file)] = metadata
        
        print(f"  [OK] 找到 {len(self.all_memories)} 个记忆文件")
    
    def calculate_recency_score(self, metadata: MemoryMetadata) -> float:
        """计算新鲜度分数（基于最后访问时间）"""
        if not metadata.last_accessed:
            return 0.5  # 默认中等
        
        days_since_access = (datetime.now() - metadata.last_accessed).days
        
        if days_since_access <= 3:
            return 1.0
        elif days_since_access <= 7:
            return 0.8
        elif days_since_access <= 30:
            return 0.5
        elif days_since_access <= 90:
            return 0.3
        elif days_since_access <= 180:
            return 0.15
        else:
            return 0.05
    
    def calculate_access_score(self, metadata: MemoryMetadata) -> float:
        """计算访问频率分数（指数衰减加权）"""
        if metadata.access_count == 0:
            return 0.05
        
        # 使用访问历史计算加权分数
        weighted_sum = 0.0
        
        if metadata.access_history:
            for access in metadata.access_history[-50:]:  # 最近 50 次
                if isinstance(access, dict) and 'timestamp' in access:
                    access_time = datetime.fromisoformat(access['timestamp'])
                    days_ago = (datetime.now() - access_time).days
                    
                    # 指数衰减权重（30 天半衰期）
                    weight = math.exp(-days_ago / 30)
                    weighted_sum += weight
        
        # 如果没有历史记录，使用简化计算
        if weighted_sum == 0:
            # 假设均匀分布
            weighted_sum = metadata.access_count * 0.5
        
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
    
    def calculate_importance_score(self, metadata: MemoryMetadata) -> float:
        """计算重要性分数"""
        # 显式标记
        importance_map = {
            'critical': 1.0,
            'high': 0.8,
            'medium': 0.5,
            'low': 0.2
        }
        
        if metadata.importance in importance_map:
            return importance_map[metadata.importance]
        
        # 自动推断（基于标签）
        score = 0.5  # 默认中等
        
        # 包含架构决策 → +0.2
        decision_tags = {'architecture', 'decision', 'bug-root-cause', 'design'}
        if any(tag in decision_tags for tag in metadata.tags):
            score += 0.2
        
        # 包含配置/命令 → +0.1
        config_tags = {'config', 'command', 'preference', 'setup'}
        if any(tag in config_tags for tag in metadata.tags):
            score += 0.1
        
        # 闲聊/计划 → -0.2
        chat_tags = {'chat', 'plan', 'todo', 'discussion'}
        if any(tag in chat_tags for tag in metadata.tags):
            score -= 0.2
        
        return min(max(score, 0.0), 1.0)
    
    def calculate_relevance_score(self, metadata: MemoryMetadata) -> float:
        """计算关联性分数（被引用次数）"""
        referenced_count = len(metadata.references)
        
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
    
    def calculate_score(self, metadata: MemoryMetadata) -> float:
        """计算记忆总分数"""
        recency = self.calculate_recency_score(metadata)
        access = self.calculate_access_score(metadata)
        importance = self.calculate_importance_score(metadata)
        relevance = self.calculate_relevance_score(metadata)
        
        weights = self.config['weights']
        score = (
            recency * weights['recency'] +
            access * weights['access_frequency'] +
            importance * weights['importance'] +
            relevance * weights['relevance']
        )
        
        metadata.score = score
        return score
    
    def score_to_level(self, score: float) -> int:
        """分数转换为等级"""
        thresholds = self.config['thresholds']
        
        if score >= thresholds['L0_min']:
            return 0
        elif score >= thresholds['L1_min']:
            return 1
        elif score >= thresholds['L2_min']:
            return 2
        elif score >= thresholds['L3_min']:
            return 3
        else:
            return 4
    
    def is_protected(self, file_path: Path) -> bool:
        """检查记忆是否受保护"""
        # 检查文件名
        if file_path.name in self.config['protected_patterns']:
            return True
        
        # 检查元数据标记
        metadata = self.all_memories.get(str(file_path))
        if metadata and metadata.protected:
            return True
        
        return False
    
    def execute_forget_cycle(self, dry_run: bool = False):
        """
        执行一轮遗忘检查
        
        Args:
            dry_run: 如果为 True，只输出报告不执行降级
        """
        print("\n" + "="*60)
        print("CFA 主动遗忘引擎 v2.0")
        print("="*60)
        
        # 1. 扫描记忆
        self.scan_memories()
        
        if not self.all_memories:
            print("\n✅ 没有需要检查的记忆文件")
            return
        
        # 2. 计算分数
        print("\n🔍 计算记忆分数...")
        for file_path, metadata in self.all_memories.items():
            if self.is_protected(Path(file_path)):
                print(f"  [LOCK] 受保护: {Path(file_path).name}")
                continue
            
            score = self.calculate_score(metadata)
            new_level = self.score_to_level(score)
            
            print(f"  [SCORE] {Path(file_path).name}: score={score:.2f}, L{metadata.forget_level} -> L{new_level}")
            
            # 3. 检查是否需要降级
            if new_level > metadata.forget_level:
                # 降级
                self.forget_log.append({
                    'timestamp': datetime.now().isoformat(),
                    'file': file_path,
                    'score': score,
                    'old_level': metadata.forget_level,
                    'new_level': new_level,
                    'action': 'downgrade'
                })
                
                if not dry_run:
                    metadata.forget_level = new_level
                    metadata.forgotten_at = datetime.now().isoformat()
                    metadata.previous_level = metadata.forget_level - 1
                    metadata.save()
                    
                    # 移动文件
                    if new_level == 2:
                        self._move_to_archive(Path(file_path))
                    elif new_level == 3:
                        self._move_to_freezer(Path(file_path))
                    elif new_level == 4:
                        self._mark_for_deletion(Path(file_path))
            
            elif new_level < metadata.forget_level:
                # 升级
                self.forget_log.append({
                    'timestamp': datetime.now().isoformat(),
                    'file': file_path,
                    'score': score,
                    'old_level': metadata.forget_level,
                    'new_level': new_level,
                    'action': 'promote'
                })
                
                if not dry_run:
                    metadata.forget_level = new_level
                    metadata.promoted_at = datetime.now().isoformat()
                    metadata.previous_level = None
                    metadata.save()
        
        # 4. 输出报告
        self._print_report(dry_run)
        
        # 5. 保存遗忘日志
        if not dry_run:
            self._save_forget_log()
    
    def _move_to_archive(self, file_path: Path):
        """移动到归档目录"""
        if ARCHIVE_DIR.exists():
            dest = ARCHIVE_DIR / file_path.name
            try:
                file_path.rename(dest)
                print(f"  [ARCHIVE] 归档: {file_path.name}")
            except Exception as e:
                print(f"  ❌ 归档失败: {e}")
    
    def _move_to_freezer(self, file_path: Path):
        """移动到冷冻目录"""
        if FREEZER_DIR.exists():
            dest = FREEZER_DIR / file_path.name
            try:
                file_path.rename(dest)
                print(f"  [FREEZE] 冷冻: {file_path.name}")
            except Exception as e:
                print(f"  ❌ 冷冻失败: {e}")
    
    def _mark_for_deletion(self, file_path: Path):
        """标记为待删除"""
        print(f"  [WARN] 待删除: {file_path.name}（30 天缓冲期）")
        # 实际删除由定时任务处理
    
    def _print_report(self, dry_run: bool):
        """输出遗忘报告"""
        print("\n" + "="*60)
        print("遗忘报告")
        print("="*60)
        
        stats = {
            'downgrade': 0,
            'promote': 0,
            'protected': 0
        }
        
        for entry in self.forget_log:
            stats[entry['action']] += 1
        
        print(f"  降级: {stats['downgrade']} 个记忆")
        print(f"  升级: {stats['promote']} 个记忆")
        print(f"  受保护: {stats['protected']} 个记忆")
        
        if dry_run:
            print("\n  [DRY RUN] 模式 - 未执行任何操作")
        else:
            print("\n  [OK] 遗忘循环完成")
    
    def _save_forget_log(self):
        """保存遗忘日志"""
        if FORGET_LOG.exists():
            try:
                with open(FORGET_LOG, 'r', encoding='utf-8') as f:
                    existing_log = json.load(f)
            except:
                existing_log = []
        else:
            existing_log = []
        
        existing_log.extend(self.forget_log)
        
        # 只保留最近 100 条
        existing_log = existing_log[-100:]
        
        with open(FORGET_LOG, 'w', encoding='utf-8') as f:
            json.dump(existing_log, f, ensure_ascii=False, indent=2)
        
        print(f"  [LOG] 遗忘日志已保存 ({len(self.forget_log)} 条)")


def main():
    import argparse
    
    parser = argparse.ArgumentParser(description='CFA 主动遗忘引擎 v2.0')
    parser.add_argument('--dry-run', action='store_true', help='只输出报告不执行降级')
    parser.add_argument('--config', type=str, help='配置文件路径')
    
    args = parser.parse_args()
    
    forgetter = CFAForgetter()
    forgetter.execute_forget_cycle(dry_run=args.dry_run)


if __name__ == '__main__':
    main()

