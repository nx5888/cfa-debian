#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
_importance_scorer.py — 四维重要性评分模块
=============================================
基于用户定义的"四维评分模型"对上下文信息进行重要性评估。

四维模型：
  A. 决策影响力 (权重0.35) — 是否改变当前任务流向/方案选择/代码逻辑
  B. 复用频率 (权重0.25) — 在当前/历史会话中被频繁提及
  C. 时效性与新鲜度 (权重0.20) — 时间敏感性和新旧程度
  D. 情感与用户标记 (权重0.20) — 用户是否显式标记为重要或表达强烈情绪

输出：
  - total: 0.0-1.0 综合评分
  - dimensions: 各维度得分
  - level: L1(核心知识) / L2(上下文缓存) / L3(暗知识) / DISCARD(丢弃)

用法：
  from _importance_scorer import ImportanceScorer
  scorer = ImportanceScorer()
  result = scorer.score("需要评分的文本")
  # {'total': 0.85, 'dimensions': {...}, 'level': 'L1', 'detail': {...}}
"""

import re
import json
import os
from pathlib import Path
from typing import Dict, Optional
from datetime import datetime

# 导入许可证强制执行器
try:
    from _license_enforcer import get_enforcer
    LICENSE_AVAILABLE = True
except ImportError:
    LICENSE_AVAILABLE = False


# ── 权重配置 ───────────────────────────────────────────────────
DEFAULT_WEIGHTS = {
    "impact": 0.35,     # 决策影响力
    "frequency": 0.25,  # 复用频率
    "timeliness": 0.20, # 时效性
    "emotion": 0.20,    # 情感与用户标记
}

# ── 分级阈值 ───────────────────────────────────────────────────
LEVEL_THRESHOLDS = [
    ("L1", 0.6),   # 核心知识（从0.7降到0.6，避免重要决策被误判为L2）
    ("L2", 0.4),   # 上下文缓存
    ("L3", 0.2),   # 暗知识
    # < 0.2 → DISCARD（但0.15-0.25进入边界分数队列）
]

# ── 边界分数配置 ───────────────────────────────────────────────
BOUNDARY_SCORE_MIN = 0.20  # 边界分数下限（L3低分区）
BOUNDARY_SCORE_MAX = 0.40  # 边界分数上限（L3高分区）
BOUNDARY_QUEUE_FILE = Path(__file__).parent.parent / "_cache" / "boundary_scores.json"

# 异常模式标记（用于边界分数加分）
_ANOMALY_PATTERNS = {
    "time_span": {
        "patterns": ['找了三天', '一周了', '半个月', '一个月', '好几天', '几天几夜'],
        "bonus": 0.1,
        "desc": "时间跨度标记"
    },
    "user_pain": {
        "patterns": ['终于', '总算', '崩溃', '救命', '受不了', '痛苦', '折磨'],
        "bonus": 0.15,
        "desc": "用户痛点标记"
    },
    "complexity": {
        "patterns": ['试过', 'N种方法', '到处都查', '所有可能', '各种方式', '翻遍了'],
        "bonus": 0.1,
        "desc": "问题复杂度标记"
    }
}


class ImportanceScorer:
    """四维重要性评分器"""

    def __init__(self, weights: Optional[Dict[str, float]] = None):
        self.weights = weights or DEFAULT_WEIGHTS.copy()
        # 归一化权重
        total_w = sum(self.weights.values())
        if abs(total_w - 1.0) > 0.001:
            for k in self.weights:
                self.weights[k] /= total_w

    # ════════════════════════════════════════════════════════════
    # 维度 A: 决策影响力
    # ════════════════════════════════════════════════════════════

    # 强决策标记（高影响力）
    _IMPACT_HIGH = [
        '架构', '重构', '迁移', '回滚', '弃用',
        'BossR', 'Boss 指令', 'BOSS', '批准',
        'Q4', '重大缺陷', '安全漏洞', '崩溃',
        '核心', '根因', '根本原因',
        '改为', '不再', '禁用', '启用',
        '决定', '决策', '结论',
        '能动性', '主动性', '自动', '自主',
        # 新增：架构级文档标识
        '终极', '定调', '基石', '愿景', '使命',
        '协议', '范式', '本体论', '共生',
    ]
    # 中等决策标记
    _IMPACT_MID = [
        '配置', '参数', '端口', '路径', '版本',
        '切换', '调整', '替换', '修改', '变更',
        '选型', '方案', '策略', '规则',
        '集成', '对接', '接入',
        '优化', '改进', '修复',
    ]
    # 低影响力标记（减分项）
    _IMPACT_LOW = [
        '闲聊', '打招呼', '测试', '试试',
        '感觉', '可能', '或许', '大概',
    ]

    def _score_impact(self, text: str) -> float:
        """评估决策影响力 0.0-1.0"""
        score = 0.3  # 基础分
        high_count = 0
        mid_count = 0
        low_count = 0

        for m in self._IMPACT_HIGH:
            if m in text:
                high_count += text.count(m)
        # 克制叠加，避免重复关键词过度加分
        high_count = min(high_count, 3)

        for m in self._IMPACT_MID:
            if m in text:
                mid_count += text.count(m)
        mid_count = min(mid_count, 4)

        for m in self._IMPACT_LOW:
            if m in text:
                low_count += text.count(m)

        # 计算得分
        if high_count >= 2:
            score = 0.95
        elif high_count == 1:
            score = 0.80
        elif mid_count >= 3:
            score = 0.70
        elif mid_count >= 1:
            score = 0.55
        # 低影响力减分
        if low_count > 0:
            score = max(0.1, score - 0.15 * low_count)

        # 特殊标记：用户显式授权/命令
        if re.search(r'(来|干|执行|实施|开始).*(吧|!)', text):
            score = min(1.0, score + 0.15)

        return max(0.0, min(1.0, score))

    # ════════════════════════════════════════════════════════════
    # 维度 B: 复用频率（基于文本特征推断）
    # ════════════════════════════════════════════════════════════

    _FREQ_HIGH = [
        # 项目核心
        'workspace', '项目', '路径', '目录', '根目录',
        # API/密钥
        'API', '密钥', 'token', 'Token', '密码',
        # 执行命令
        '命令', '脚本', '运行', '构建', '部署', '启动',
        # 核心规则
        '规则', '铁律', '纪律', '协议', '强制', '必须',
        # 核心实体
        '模块', '函数', '类', '接口', '服务', '引擎',
        # 用户身份
        '偏好', '习惯', '背景', '画像', '职业', '位置',
        # 高频引用标记
        '参考', '详见', '参见', '同上',
        # 新增：架构级概念
        '认知', '代谢', '进化', '跨周期', '基础设施',
        'L0', 'L1', 'L2', 'L3', 'L4', 'FCG',
    ]

    def _score_frequency(self, text: str) -> float:
        """评估复用频率 0.0-1.0"""
        score = 0.3  # 基础分从0.2提升到0.3

        high_count = 0
        for m in self._FREQ_HIGH:
            if m in text:
                high_count += text.count(m)

        # 有具体文件路径 → 高频
        if re.search(r'[A-Za-z]:\\[\\\w .-]+', text):
            score = max(score, 0.65)
        # 有版本号 → 配置/依赖信息，可能复用
        if re.search(r'\d+\.\d+\.\d+', text):
            score = max(score, 0.55)
        
        # 包含强决策标记（架构/BossR/根因等）→ 天然高复用价值
        for m in self._IMPACT_HIGH:
            if m in text and m not in ['改为', '不再', '决定']:
                score = max(score, 0.50)
                break

        if high_count >= 5:
            score = max(score, 0.85)
        elif high_count >= 3:
            score = max(score, 0.70)
        elif high_count >= 1:
            score = max(score, 0.50)

        # 有明显通用技术名词 → 适度加分
        tech_terms = re.findall(r'[A-Z][A-Za-z0-9]{2,}', text)
        unique_tech = len(set(tech_terms))
        if unique_tech >= 3:
            score = min(1.0, score + 0.1)

        # 长文本（说明有详细内容，复用价值更高）
        if len(text) > 200:
            score = min(1.0, score + 0.08)

        return max(0.0, min(1.0, score))

    # ════════════════════════════════════════════════════════════
    # 维度 C: 时效性与新鲜度
    # ════════════════════════════════════════════════════════════

    _TIMELY_HIGH = [
        '最新', '刚刚', '当前', '今天', '现在',
        '修复', '补丁', '更新', '升级',
        '新增', '添加', '新',
    ]
    _TIMELY_LOW = [
        '历史', '旧', '过时', '废弃', '弃用',
        '以前', '之前', '原来',
    ]

    def _score_timeliness(self, text: str) -> float:
        """评估时效性 0.0-1.0"""
        score = 0.5  # 基础中性分从0.4提升到0.5

        high_count = 0
        low_count = 0

        for m in self._TIMELY_HIGH:
            if m in text:
                high_count += text.count(m)

        for m in self._TIMELY_LOW:
            if m in text:
                low_count += text.count(m)

        if high_count >= 2:
            score = 0.85
        elif high_count == 1:
            score = 0.70
        
        # Bug修复/架构变更/系统问题 → 天然高时效
        if any(m in text for m in ['修复', 'Bug', '重构', '架构', '系统', '问题', '根因']):
            score = max(score, 0.65)

        if low_count > 0:
            score = max(0.1, score - 0.1 * low_count)

        # 含日期（YYYY-MM-DD格式）→ 有时效性锚点
        dates = re.findall(r'\d{4}-\d{2}-\d{2}', text)
        if dates:
            score = min(1.0, score + 0.1)

        # 含"永远"、"永久"、"始终" → 持久性知识
        if re.search(r'(永远|永久|始终|一直|总是)', text):
            score = min(1.0, score + 0.15)

        return max(0.0, min(1.0, score))

    # ════════════════════════════════════════════════════════════
    # 维度 D: 情感与用户标记
    # ════════════════════════════════════════════════════════════

    _EMOTION_HIGH = [
        '记住', '牢记', '千万别', '绝对', '必须',
        '严重', '非常重要', '极其', '特别重要',
        # 新增：架构级强调词
        '唯一', '首个', '全球', '顶尖', '不可估量',
        '终极', '基石', '尊严', '捍卫',
    ]
    _EMOTION_MED = [
        '满意', '很好', '不错', '漂亮',
        '愤怒', '失望', '糟糕', '太差了',
        '错了', '错误', '不对',
    ]
    _EMOTION_USER_MARKERS = [
        '注意', '警告', '重要', '务必',
        '不要', '不要忘了', '别忘了',
    ]

    def _score_emotion(self, text: str) -> float:
        """评估情感与用户标记 0.0-1.0"""
        score = 0.2  # 基础低分（大部分是中性陈述）

        high_count = 0
        for m in self._EMOTION_HIGH:
            if m in text:
                high_count += text.count(m)

        med_count = 0
        for m in self._EMOTION_MED:
            if m in text:
                med_count += text.count(m)

        marker_count = 0
        for m in self._EMOTION_USER_MARKERS:
            if m in text:
                marker_count += text.count(m)

        if high_count >= 1:
            score = max(score, 0.85)
        elif marker_count >= 2:
            score = max(score, 0.75)
        elif marker_count >= 1:
            score = max(score, 0.60)

        if med_count >= 1:
            score = max(score, 0.50)

        # 感叹号 → 情感加强
        exclamation = text.count('！') + text.count('!')
        if exclamation >= 2:
            score = min(1.0, score + 0.15)
        elif exclamation == 1:
            score = min(1.0, score + 0.05)

        # 问号 → 疑问/探索，中等
        question = text.count('？') + text.count('?')
        if question >= 2 and score < 0.3:
            score = 0.30

        # 重复词/叠字 → 情绪强调
        if re.search(r'(非常|特别|极其|太|很)(非常|特别|极其|太|很)', text):
            score = min(1.0, score + 0.1)

        return max(0.0, min(1.0, score))

    # ════════════════════════════════════════════════════════════
    # 综合评分
    # ════════════════════════════════════════════════════════════

    def score(self, text: str) -> Dict:
        """对文本执行四维评分，返回综合结果。

        Args:
            text: 要评分的文本内容

        Returns:
            dict 包含:
            - total: 综合评分 0.0-1.0
            - dimensions: 四维得分 {impact, frequency, timeliness, emotion}
            - level: L1/L2/L3/DISCARD
            - detail: 各维度检测到的标记数量
        """
        # 许可证检查(防绕过)
        if LICENSE_AVAILABLE:
            try:
                enforcer = get_enforcer()
                if not enforcer.enforce_before_action("scorer"):
                    return {
                        "total": 0.0,
                        "dimensions": {"impact": 0.0, "frequency": 0.0,
                                       "timeliness": 0.0, "emotion": 0.0},
                        "level": "DISCARD",
                        "detail": {"reason": "授权不足"},
                    }
            except Exception:
                pass  # 降级:允许执行
        
        if not text or not text.strip():
            return {
                "total": 0.0,
                "dimensions": {"impact": 0.0, "frequency": 0.0,
                               "timeliness": 0.0, "emotion": 0.0},
                "level": "DISCARD",
                "detail": {"reason": "空文本"},
            }

        text = text.strip()

        # 各维度评分
        impact = self._score_impact(text)
        frequency = self._score_frequency(text)
        timeliness = self._score_timeliness(text)
        emotion = self._score_emotion(text)

        # 加权综合
        total = (
            self.weights["impact"] * impact
            + self.weights["frequency"] * frequency
            + self.weights["timeliness"] * timeliness
            + self.weights["emotion"] * emotion
        )
        total = max(0.0, min(1.0, round(total, 3)))

        # 分级判定
        level = "DISCARD"
        for lvl, threshold in LEVEL_THRESHOLDS:
            if total >= threshold:
                level = lvl
                break
        
        # 一票升L1机制1：包含2个以上强决策标记且影响力≥0.8 → 直接L1
        high_impact_count = sum(1 for m in self._IMPACT_HIGH if m in text)
        if high_impact_count >= 2 and impact >= 0.8 and level != 'L1':
            level = 'L1'
            total = max(total, 0.65)  # 确保达到L1阈值
        
        # 一票升L1机制2（新增）：架构级文档识别
        # 包含"架构"+"终极/定调/基石"等词 → 直接L1（防止核心文档被误判）
        architecture_keywords = ['架构', '协议', '范式', '本体论']
        ultimate_keywords = ['终极', '定调', '基石', '愿景', '唯一', '首个']
        has_arch = any(kw in text for kw in architecture_keywords)
        has_ultimate = any(kw in text for kw in ultimate_keywords)
        if has_arch and has_ultimate and level != 'L1':
            level = 'L1'
            total = max(total, 0.70)  # 确保达到L1阈值
            impact = max(impact, 0.90)  # 提升影响力评分
        
        # 一票升L1机制3（新增）：高影响力+架构关键词 → L1
        # 决策影响力≥0.8且包含"架构"或"核心" → L1（防止重要决策被误判为L2）
        if impact >= 0.799 and ('架构' in text or '核心' in text or '决策' in text) and level != 'L1':
            level = 'L1'
            total = max(total, 0.62)  # 确保达到L1阈值

        return {
            "total": total,
            "dimensions": {
                "impact": round(impact, 3),
                "frequency": round(frequency, 3),
                "timeliness": round(timeliness, 3),
                "emotion": round(emotion, 3),
            },
            "level": level,
        }

    def is_important(self, text: str, min_level: str = "L2") -> bool:
        """快捷方法：判断文本是否达到指定重要性级别。"""
        result = self.score(text)
        levels = ["DISCARD", "L3", "L2", "L1"]
        try:
            return levels.index(result["level"]) >= levels.index(min_level)
        except ValueError:
            return False

    # ════════════════════════════════════════════════════════════
    # 边界分数处理机制（DeepSeek审阅反馈实施）
    # ════════════════════════════════════════════════════════════

    def _detect_anomaly_patterns(self, text: str) -> Dict[str, float]:
        """检测异常模式，返回加分项。
        
        用于边界分数（0.15-0.25）的二次评估。
        
        Returns:
            dict: {pattern_name: bonus_score, ...}
        """
        bonuses = {}
        
        for category, config in _ANOMALY_PATTERNS.items():
            for pattern in config["patterns"]:
                if pattern in text:
                    bonuses[f"{category}:{pattern}"] = config["bonus"]
                    break  # 每个类别只加一次分
        
        return bonuses

    def _add_to_boundary_queue(self, text: str, original_score: float, 
                                bonuses: Dict[str, float]) -> None:
        """将边界分数文本加入待复核队列。
        
        Args:
            text: 原始文本
            original_score: 原始评分
            bonuses: 异常模式加分项
        """
        # 确保缓存目录存在
        os.makedirs(BOUNDARY_QUEUE_FILE.parent, exist_ok=True)
        
        # 加载现有队列
        queue = []
        if BOUNDARY_QUEUE_FILE.exists():
            try:
                with open(BOUNDARY_QUEUE_FILE, 'r', encoding='utf-8') as f:
                    queue = json.load(f)
            except:
                queue = []
        
        # 添加新条目
        entry = {
            "text": text[:200],  # 截断保存（避免过长）
            "original_score": original_score,
            "anomaly_bonuses": bonuses,
            "potential_score": min(1.0, original_score + sum(bonuses.values())),
            "timestamp": datetime.now().isoformat(),
            "status": "pending",  # pending/reviewed/promoted/discarded
        }
        
        queue.append(entry)
        
        # 只保留最近100条
        queue = queue[-100:]
        
        # 保存队列
        with open(BOUNDARY_QUEUE_FILE, 'w', encoding='utf-8') as f:
            json.dump(queue, f, ensure_ascii=False, indent=2)

    def score_with_boundary(self, text: str) -> Dict:
        """带边界分数处理的评分。
        
        与score()的区别：
        - 如果分数在边界区间（0.20-0.40），检测异常模式
        - 如有加分项，加入边界分数队列
        - 返回额外信息：is_boundary, anomaly_bonuses, potential_level
        
        Returns:
            dict: 同score()，新增boundary相关字段
        """
        # 先执行标准评分
        result = self.score(text)
        
        # 检查是否为边界分数（L3低分区，可能因异常模式升到L2）
        is_boundary = (
            BOUNDARY_SCORE_MIN <= result["total"] <= BOUNDARY_SCORE_MAX and
            result["level"] == "L3"
        )
        
        result["is_boundary"] = is_boundary
        result["anomaly_bonuses"] = {}
        result["potential_level"] = result["level"]
        
        if is_boundary:
            # 检测异常模式
            bonuses = self._detect_anomaly_patterns(text)
            result["anomaly_bonuses"] = bonuses
            
            # 计算潜在分数
            if bonuses:
                potential_score = result["total"] + sum(bonuses.values())
                result["potential_score"] = round(min(1.0, potential_score), 3)
                
                # 判定潜在等级
                potential_level = "DISCARD"
                for lvl, threshold in LEVEL_THRESHOLDS:
                    if potential_score >= threshold:
                        potential_level = lvl
                        break
                result["potential_level"] = potential_level
                
                # 加入边界分数队列
                self._add_to_boundary_queue(text, result["total"], bonuses)
        
        return result


# ════════════════════════════════════════════════════════════════
# CLI 测试入口
# ════════════════════════════════════════════════════════════════

def _cli():
    import sys
    scorer = ImportanceScorer()
    if len(sys.argv) > 1:
        text = " ".join(sys.argv[1:])
    else:
        text = sys.stdin.read().strip()
    if not text:
        print("请提供文本")
        return 1
    result = scorer.score(text)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    import sys
    sys.exit(_cli())
