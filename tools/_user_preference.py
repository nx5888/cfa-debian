#!/usr/bin/env python3
# encoding: utf-8
"""
_user_preference.py — 用户偏好学习引擎 v1.0
============================================
学习BossR对不同类型故障的容忍度,自动调整报告频率。

学习维度:
  1. 故障响应时间 - BossR对不同类型故障的响应速度
  2. 报告频率偏好 - BossR希望多久收到一次报告
  3. 严重度容忍度 - BossR对低/中/高严重度故障的容忍度
  4. 修复自主权 - BossR允许AI自主修复的范围

用法:
  python _user_preference.py --learn        # 从历史数据学习
  python _user_preference.py --profile      # 显示当前偏好
  python _user_preference.py --adjust       # 根据最近反馈调整
  python _user_preference.py --export       # 导出偏好配置

作者: 思雅
创建: 2026-05-22
"""

import sys
import os
import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional
from collections import defaultdict

# ═══ CFA 依赖自举 ═══
_mydir = os.path.dirname(os.path.abspath(__file__))
_boot = os.path.join(_mydir, '..', 'deps_tools', '_bootstrap.py')
if os.path.exists(_boot):
    exec(open(_boot, encoding='utf-8').read())
# ══════════════════════════════════════════════════════════════════════

BASE_DIR = Path(__file__).resolve().parent.parent
CACHE_DIR = BASE_DIR / "_cache"
PREFERENCE_FILE = CACHE_DIR / "user_preference.json"
FEEDBACK_LOG_FILE = CACHE_DIR / "user_feedback_log.json"


def log(msg: str):
    ts = datetime.now().strftime("%H:%M:%S")
    print(f"[{ts}] {msg}")


class UserPreferenceEngine:
    """用户偏好学习引擎"""
    
    def __init__(self):
        self.cache_dir = CACHE_DIR
        self.preference = {
            "version": "1.0",
            "last_updated": datetime.now().isoformat(),
            "report_frequency": {
                "high_severity": "immediate",  # immediate/next_session/daily
                "medium_severity": "next_session",
                "low_severity": "daily",
                "trend_alert": "weekly"
            },
            "tolerance": {
                "high_severity": 0,  # 0=零容忍,必须立即修复
                "medium_severity": 3600,  # 秒,可容忍1小时
                "low_severity": 86400,  # 秒,可容忍24小时
                "prediction": 604800  # 秒,预测性维护可容忍7天
            },
            "auto_repair_scope": {
                "vectorization": True,  # 允许自动修复向量化
                "scorer_4d": True,
                "fcg_cycle": False,  # 需要确认
                "gates": False,
                "lazy_sync": True,
                "config": True
            },
            "response_patterns": {
                # 从历史交互中学习的响应模式
                "immediate_response": [],  # 立即处理的故障类型
                "delayed_response": [],  # 延迟处理的故障类型
                "ignored": []  # 忽略的故障类型
            },
            "learning_stats": {
                "total_interactions": 0,
                "last_learning": None,
                "confidence": 0.0  # 学习置信度(0-1)
            }
        }
        
        self.feedback_log = []
    
    def load_preference(self) -> bool:
        """加载用户偏好"""
        if PREFERENCE_FILE.exists():
            try:
                with open(PREFERENCE_FILE, 'r', encoding='utf-8') as f:
                    self.preference = json.load(f)
                log(f"✓ 已加载用户偏好")
                return True
            except Exception as e:
                log(f"✗ 加载失败: {e}")
                return False
        else:
            log("⚠️ 无偏好配置,使用默认值")
            return False
    
    def save_preference(self):
        """保存用户偏好"""
        self.preference["last_updated"] = datetime.now().isoformat()
        
        with open(PREFERENCE_FILE, 'w', encoding='utf-8') as f:
            json.dump(self.preference, f, ensure_ascii=False, indent=2)
        
        log(f"💾 用户偏好已保存: {PREFERENCE_FILE}")
    
    def load_feedback_log(self):
        """加载反馈日志"""
        if FEEDBACK_LOG_FILE.exists():
            try:
                with open(FEEDBACK_LOG_FILE, 'r', encoding='utf-8') as f:
                    self.feedback_log = json.load(f)
            except:
                self.feedback_log = []
    
    # ════════════════════════════════════════════════════════════
    # 1. 从历史数据学习
    # ════════════════════════════════════════════════════════════
    
    def learn_from_history(self):
        """从历史交互数据学习"""
        log("\n🧠 从历史数据学习...")
        
        self.load_feedback_log()
        
        if not self.feedback_log:
            log("  ⚠️ 无反馈数据")
            return
        
        log(f"  分析 {len(self.feedback_log)} 条反馈...")
        
        # 统计响应模式
        response_times = defaultdict(list)
        fault_responses = defaultdict(lambda: {"immediate": 0, "delayed": 0, "ignored": 0})
        
        for feedback in self.feedback_log:
            fault_type = feedback.get("fault_type", "unknown")
            response_time = feedback.get("response_time_seconds", None)
            action_taken = feedback.get("action", "unknown")
            
            # 记录响应时间
            if response_time is not None:
                response_times[fault_type].append(response_time)
            
            # 统计响应模式
            if response_time and response_time < 300:  # 5分钟内
                fault_responses[fault_type]["immediate"] += 1
            elif response_time and response_time < 3600:  # 1小时内
                fault_responses[fault_type]["delayed"] += 1
            else:
                fault_responses[fault_type]["ignored"] += 1
        
        # 更新偏好
        for fault_type, responses in fault_responses.items():
            total = sum(responses.values())
            if total < 3:
                continue  # 数据不足
            
            # 计算即时响应比例
            immediate_ratio = responses["immediate"] / total
            
            # 根据响应模式调整容忍度
            if immediate_ratio > 0.7:
                # BossR总是立即响应 → 降低容忍度
                self.preference["tolerance"]["medium_severity"] = min(
                    self.preference["tolerance"]["medium_severity"],
                    1800  # 30分钟
                )
                log(f"  ✓ {fault_type}: 低容忍(即时响应{immediate_ratio:.0%})")
            
            elif immediate_ratio < 0.3:
                # BossR经常忽略 → 提高容忍度,减少打扰
                self.preference["tolerance"]["low_severity"] = max(
                    self.preference["tolerance"]["low_severity"],
                    86400 * 2  # 2天
                )
                log(f"  ✓ {fault_type}: 高容忍(即时响应{immediate_ratio:.0%})")
        
        # 更新学习统计
        self.preference["learning_stats"]["total_interactions"] = len(self.feedback_log)
        self.preference["learning_stats"]["last_learning"] = datetime.now().isoformat()
        self.preference["learning_stats"]["confidence"] = min(
            1.0,
            len(self.feedback_log) / 100.0  # 100条反馈达到100%置信度
        )
        
        log(f"  学习置信度: {self.preference['learning_stats']['confidence']:.0%}")
    
    # ════════════════════════════════════════════════════════════
    # 2. 根据最近反馈调整
    # ════════════════════════════════════════════════════════════
    def adjust_from_recent_feedback(self):
        """根据最近反馈调整偏好"""
        log("\n📊 根据最近反馈调整...")
        
        self.load_feedback_log()
        
        # 只分析最近7天的反馈
        cutoff = datetime.now() - timedelta(days=7)
        recent_feedback = [
            f for f in self.feedback_log
            if datetime.fromisoformat(f.get("timestamp", "2000-01-01")) > cutoff
        ]
        
        if not recent_feedback:
            log("  ⚠️ 无近期反馈")
            return
        
        log(f"  分析 {len(recent_feedback)} 条近期反馈...")
        
        # 检查是否有"太频繁"或"不够频繁"的反馈
        too_frequent = sum(1 for f in recent_feedback if f.get("feedback") == "too_frequent")
        not_frequent = sum(1 for f in recent_feedback if f.get("feedback") == "not_frequent")
        
        if too_frequent > not_frequent:
            log("  ✓ BossR反馈报告太频繁 → 降低频率")
            self.preference["report_frequency"]["low_severity"] = "weekly"
            self.preference["tolerance"]["low_severity"] = 86400 * 3  # 3天
        
        elif not_frequent > too_frequent:
            log("  ✓ BossR反馈报告不够频繁 → 提高频率")
            self.preference["report_frequency"]["low_severity"] = "daily"
            self.preference["tolerance"]["low_severity"] = 86400  # 1天
    
    # ════════════════════════════════════════════════════════════
    # 3. 智能报告决策
    # ════════════════════════════════════════════════════════════
    
    def should_report(self, fault_severity: str, fault_type: str, time_since_last_report: int) -> bool:
        """判断是否应该报告故障
        
        参数:
            fault_severity: 故障严重度 (high/medium/low)
            fault_type: 故障类型
            time_since_last_report: 距上次报告的秒数
        
        返回:
            True=应该报告, False=暂不报告
        """
        tolerance = self.preference["tolerance"].get(fault_severity, 0)
        report_freq = self.preference["report_frequency"].get(fault_severity, "daily")
        
        # 高严重度: 零容忍,立即报告
        if fault_severity == "high":
            return True
        
        # 中严重度: 检查容忍时间
        if fault_severity == "medium":
            if time_since_last_report >= tolerance:
                return True
            # 或者报告频率是immediate/next_session
            if report_freq in ["immediate", "next_session"]:
                return True
            return False
        
        # 低严重度: 检查报告频率
        if fault_severity == "low":
            if report_freq == "daily" and time_since_last_report >= 86400:
                return True
            elif report_freq == "weekly" and time_since_last_report >= 604800:
                return True
            return False
        
        return False
    
    def get_auto_repair_permission(self, fault_type: str) -> bool:
        """获取自动修复权限"""
        return self.preference["auto_repair_scope"].get(fault_type, False)
    
    # ════════════════════════════════════════════════════════════
    # 4. 导出和显示
    # ════════════════════════════════════════════════════════════
    
    def show_profile(self):
        """显示当前偏好配置"""
        log("\n" + "="*60)
        log("BossR用户偏好配置")
        log("="*60)
        
        log(f"\n📊 报告频率:")
        for severity, freq in self.preference["report_frequency"].items():
            log(f"  {severity}: {freq}")
        
        log(f"\n⏱️ 容忍度(秒):")
        for severity, tolerance in self.preference["tolerance"].items():
            hours = tolerance / 3600
            log(f"  {severity}: {tolerance}s ({hours:.1f}小时)")
        
        log(f"\n🔧 自动修复范围:")
        for scope, allowed in self.preference["auto_repair_scope"].items():
            status = "✅允许" if allowed else "❌需要确认"
            log(f"  {scope}: {status}")
        
        log(f"\n🧠 学习统计:")
        stats = self.preference["learning_stats"]
        log(f"  交互次数: {stats['total_interactions']}")
        log(f"  最后学习: {stats['last_learning'] or '从未'}")
        log(f"  置信度: {stats['confidence']:.0%}")
        
        log("\n" + "="*60)
    
    def export_preference(self) -> Dict:
        """导出偏好配置"""
        return self.preference


def main():
    import argparse
    
    parser = argparse.ArgumentParser(description="用户偏好学习引擎")
    parser.add_argument("--learn", action="store_true", help="从历史数据学习")
    parser.add_argument("--profile", action="store_true", help="显示当前偏好")
    parser.add_argument("--adjust", action="store_true", help="根据最近反馈调整")
    parser.add_argument("--export", action="store_true", help="导出偏好配置")
    
    args = parser.parse_args()
    
    engine = UserPreferenceEngine()
    engine.load_preference()
    
    if args.learn:
        engine.learn_from_history()
        engine.save_preference()
    elif args.profile:
        engine.show_profile()
    elif args.adjust:
        engine.adjust_from_recent_feedback()
        engine.save_preference()
    elif args.export:
        pref = engine.export_preference()
        print(json.dumps(pref, ensure_ascii=False, indent=2))
    else:
        # 默认执行学习+显示
        engine.learn_from_history()
        engine.save_preference()
        engine.show_profile()


if __name__ == "__main__":
    main()
