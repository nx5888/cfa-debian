#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
_memory_tags.py — 记忆验证标记系统（认知污染防护）
===================================================
DeepSeek审阅反馈实施：Phase 2

功能：
1. 为每条记忆维护验证状态（✅验证通过/⚠️待验证/❌已证伪）
2. 经验验证链追踪（谁写入、谁验证、谁证伪）
3. 置信度计算与衰减
4. 跨实例传播阻断（低置信度记忆不参与检索）

用法：
  from _memory_tags import MemoryTagManager
  
  tag_mgr = MemoryTagManager()
  
  # 写入新记忆时（默认⚠️待验证）
  tag_mgr.add_tag("memory_id_001", status="pending", source="agent_A")
  
  # 其他实例验证通过
  tag_mgr.verify("memory_id_001", verifier="agent_B", result="confirmed")
  
  # 其他实例证伪
  tag_mgr.verify("memory_id_002", verifier="agent_C", result="refuted", reason="xxx条件下失败")
  
  # 检索时过滤低置信度记忆
  tags = tag_mgr.get_tags(min_confidence=0.3)  # 只返回置信度>=0.3的记忆
"""

import json
import os
from pathlib import Path
from datetime import datetime, timedelta
from typing import Dict, Optional, List

# 配置
MEMORY_TAGS_FILE = Path(__file__).parent.parent / "_memory_tags.json"

# 验证状态
STATUS_PENDING = "pending"      # ⚠️ 待验证
STATUS_CONFIRMED = "confirmed"  # ✅ 验证通过
STATUS_REFUTED = "refuted"      # ❌ 已证伪

# 置信度配置
CONFIDENCE_INITIAL = 0.5        # 初始置信度（待验证状态）
CONFIDENCE_CONFIRMED = 0.8      # 验证通过后置信度
CONFIDENCE_REFUTED = 0.1        # 被证伪后置信度
CONFIDENCE_DECAY_RATE = 0.1     # 每周衰减率（10%）
CONFIDENCE_DECAY_PERIOD = 7     # 衰减周期（天）
CONFIDENCE_MIN_THRESHOLD = 0.3  # 最低检索阈值（<0.3不参与向量检索）
REFUTE_COUNT_THRESHOLD = 3      # 被证伪次数阈值（达到后自动移入暗知识）


class MemoryTagManager:
    """记忆验证标记管理器"""
    
    def __init__(self):
        self.tags = {}
        self._load_tags()
    
    def _load_tags(self):
        """从文件加载标记数据"""
        if MEMORY_TAGS_FILE.exists():
            try:
                with open(MEMORY_TAGS_FILE, 'r', encoding='utf-8') as f:
                    self.tags = json.load(f)
            except:
                self.tags = {}
    
    def _save_tags(self):
        """保存标记数据到文件"""
        os.makedirs(MEMORY_TAGS_FILE.parent, exist_ok=True)
        with open(MEMORY_TAGS_FILE, 'w', encoding='utf-8') as f:
            json.dump(self.tags, f, ensure_ascii=False, indent=2)
    
    def add_tag(self, memory_id: str, status: str = STATUS_PENDING,
                source: str = "unknown", metadata: Optional[Dict] = None) -> Dict:
        """添加新记忆标记。
        
        Args:
            memory_id: 记忆唯一标识（通常是向量ID或哈希）
            status: 初始状态（pending/confirmed/refuted）
            source: 写入来源（agent实例ID）
            metadata: 额外元数据
        
        Returns:
            dict: 标记信息
        """
        now = datetime.now().isoformat()
        
        tag = {
            "memory_id": memory_id,
            "status": status,
            "confidence": CONFIDENCE_INITIAL if status == STATUS_PENDING else (
                CONFIDENCE_CONFIRMED if status == STATUS_CONFIRMED else CONFIDENCE_REFUTED
            ),
            "source": source,
            "created_at": now,
            "updated_at": now,
            "verification_chain": [],  # 验证链
            "refute_count": 0,         # 被证伪次数
            "metadata": metadata or {},
        }
        
        self.tags[memory_id] = tag
        self._save_tags()
        
        return tag
    
    def verify(self, memory_id: str, verifier: str, result: str,
               reason: str = "") -> Optional[Dict]:
        """验证或证伪某条记忆。
        
        Args:
            memory_id: 记忆ID
            verifier: 验证者（agent实例ID）
            result: 验证结果（confirmed/refuted）
            reason: 证伪原因（result=refuted时必填）
        
        Returns:
            dict: 更新后的标记信息，或None（记忆不存在）
        """
        if memory_id not in self.tags:
            return None
        
        tag = self.tags[memory_id]
        now = datetime.now().isoformat()
        
        # 添加到验证链
        verification_entry = {
            "verifier": verifier,
            "result": result,
            "reason": reason,
            "timestamp": now,
        }
        tag["verification_chain"].append(verification_entry)
        
        # 更新状态和置信度
        if result == STATUS_CONFIRMED:
            tag["status"] = STATUS_CONFIRMED
            tag["confidence"] = CONFIDENCE_CONFIRMED
        elif result == STATUS_REFUTED:
            tag["refute_count"] += 1
            tag["confidence"] = max(0.0, tag["confidence"] * 0.5)  # 每次证伪-50%
            
            # 被证伪3次 → 自动标记为❌
            if tag["refute_count"] >= REFUTE_COUNT_THRESHOLD:
                tag["status"] = STATUS_REFUTED
                tag["confidence"] = CONFIDENCE_REFUTED
        
        tag["updated_at"] = now
        self._save_tags()
        
        return tag
    
    def get_confidence(self, memory_id: str) -> float:
        """获取记忆的当前置信度（含时间衰减）。
        
        Args:
            memory_id: 记忆ID
        
        Returns:
            float: 当前置信度（0.0-1.0）
        """
        if memory_id not in self.tags:
            return 0.0
        
        tag = self.tags[memory_id]
        base_confidence = tag["confidence"]
        
        # 计算时间衰减
        created_at = datetime.fromisoformat(tag["created_at"])
        days_since_creation = (datetime.now() - created_at).days
        decay_periods = days_since_creation // CONFIDENCE_DECAY_PERIOD
        
        # 未验证的记忆每周衰减10%
        if tag["status"] == STATUS_PENDING:
            decayed_confidence = base_confidence * (1 - CONFIDENCE_DECAY_RATE) ** decay_periods
            return max(0.0, decayed_confidence)
        
        # 已验证/证伪的记忆不衰减
        return base_confidence
    
    def is_retrievable(self, memory_id: str) -> bool:
        """检查记忆是否可被检索（置信度>=阈值）。
        
        Args:
            memory_id: 记忆ID
        
        Returns:
            bool: 是否可检索
        """
        confidence = self.get_confidence(memory_id)
        return confidence >= CONFIDENCE_MIN_THRESHOLD
    
    def get_tags(self, min_confidence: float = 0.0,
                 status: Optional[str] = None) -> List[Dict]:
        """获取符合筛选条件的标记。
        
        Args:
            min_confidence: 最低置信度
            status: 筛选状态（None=全部）
        
        Returns:
            list: 标记列表
        """
        result = []
        
        for memory_id, tag in self.tags.items():
            # 计算当前置信度
            current_confidence = self.get_confidence(memory_id)
            
            # 筛选置信度
            if current_confidence < min_confidence:
                continue
            
            # 筛选状态
            if status and tag["status"] != status:
                continue
            
            # 添加当前置信度到返回结果
            tag_with_confidence = tag.copy()
            tag_with_confidence["current_confidence"] = current_confidence
            result.append(tag_with_confidence)
        
        return result
    
    def get_controversial(self) -> List[Dict]:
        """获取争议记忆（同时有确认和证伪记录）。
        
        Returns:
            list: 争议标记列表
        """
        controversial = []
        
        for memory_id, tag in self.tags.items():
            chain = tag.get("verification_chain", [])
            
            has_confirmed = any(v["result"] == STATUS_CONFIRMED for v in chain)
            has_refuted = any(v["result"] == STATUS_REFUTED for v in chain)
            
            if has_confirmed and has_refuted:
                tag_with_confidence = tag.copy()
                tag_with_confidence["current_confidence"] = self.get_confidence(memory_id)
                controversial.append(tag_with_confidence)
        
        return controversial
    
    def cleanup_low_confidence(self) -> int:
        """清理低置信度记忆（移入暗知识）。
        
        Returns:
            int: 清理的记忆数量
        """
        cleanup_count = 0
        
        for memory_id, tag in list(self.tags.items()):
            current_confidence = self.get_confidence(memory_id)
            
            # 置信度<0.2 且 被证伪>=3次 → 标记为❌
            if current_confidence < 0.2 and tag["refute_count"] >= REFUTE_COUNT_THRESHOLD:
                tag["status"] = STATUS_REFUTED
                tag["confidence"] = CONFIDENCE_REFUTED
                tag["updated_at"] = datetime.now().isoformat()
                cleanup_count += 1
        
        if cleanup_count > 0:
            self._save_tags()
        
        return cleanup_count
    
    def get_statistics(self) -> Dict:
        """获取标记统计信息。
        
        Returns:
            dict: 统计数据
        """
        stats = {
            "total": len(self.tags),
            "pending": 0,
            "confirmed": 0,
            "refuted": 0,
            "controversial": 0,
            "retrievable": 0,
            "blocked": 0,
        }
        
        for memory_id, tag in self.tags.items():
            # 状态统计
            if tag["status"] == STATUS_PENDING:
                stats["pending"] += 1
            elif tag["status"] == STATUS_CONFIRMED:
                stats["confirmed"] += 1
            elif tag["status"] == STATUS_REFUTED:
                stats["refuted"] += 1
            
            # 争议统计
            chain = tag.get("verification_chain", [])
            has_confirmed = any(v["result"] == STATUS_CONFIRMED for v in chain)
            has_refuted = any(v["result"] == STATUS_REFUTED for v in chain)
            if has_confirmed and has_refuted:
                stats["controversial"] += 1
            
            # 可检索性统计
            if self.is_retrievable(memory_id):
                stats["retrievable"] += 1
            else:
                stats["blocked"] += 1
        
        return stats


# CLI测试入口
def _cli():
    import sys
    
    tag_mgr = MemoryTagManager()
    
    if len(sys.argv) < 2:
        print("用法:")
        print("  python _memory_tags.py stats              # 查看统计")
        print("  python _memory_tags.py add <id> [source]  # 添加标记")
        print("  python _memory_tags.py verify <id> <result> <verifier> [reason]")
        print("  python _memory_tags.py get [min_confidence] # 获取标记")
        print("  python _memory_tags.py controversial       # 查看争议记忆")
        return 1
    
    cmd = sys.argv[1]
    
    if cmd == "stats":
        stats = tag_mgr.get_statistics()
        print(json.dumps(stats, ensure_ascii=False, indent=2))
    
    elif cmd == "add":
        memory_id = sys.argv[2] if len(sys.argv) > 2 else "test_001"
        source = sys.argv[3] if len(sys.argv) > 3 else "unknown"
        tag = tag_mgr.add_tag(memory_id, source=source)
        print(f"已添加标记: {memory_id}")
        print(json.dumps(tag, ensure_ascii=False, indent=2))
    
    elif cmd == "verify":
        if len(sys.argv) < 5:
            print("用法: python _memory_tags.py verify <id> <confirmed|refuted> <verifier> [reason]")
            return 1
        memory_id = sys.argv[2]
        result = sys.argv[3]
        verifier = sys.argv[4]
        reason = sys.argv[5] if len(sys.argv) > 5 else ""
        tag = tag_mgr.verify(memory_id, verifier, result, reason)
        if tag:
            print(f"已验证: {memory_id}")
            print(json.dumps(tag, ensure_ascii=False, indent=2))
        else:
            print(f"错误: 记忆 {memory_id} 不存在")
            return 1
    
    elif cmd == "get":
        min_conf = float(sys.argv[2]) if len(sys.argv) > 2 else 0.0
        tags = tag_mgr.get_tags(min_confidence=min_conf)
        print(json.dumps(tags, ensure_ascii=False, indent=2))
    
    elif cmd == "controversial":
        tags = tag_mgr.get_controversial()
        print(json.dumps(tags, ensure_ascii=False, indent=2))
    
    else:
        print(f"未知命令: {cmd}")
        return 1
    
    return 0


if __name__ == "__main__":
    import sys
    sys.exit(_cli())
