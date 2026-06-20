#!/usr/bin/env python3
"""测试Phase 2集成"""
import sys
sys.path.insert(0, '.')

print("=" * 60)
print("测试Phase 2: 核心模块集成")
print("=" * 60)

# 1. 测试强制执行器
print("\n1. 测试许可证强制执行器...")
try:
    from _license_enforcer import get_enforcer
    enforcer = get_enforcer()
    result = enforcer.enforce_before_action("scorer")
    print(f"   ✅ 强制执行器正常: {result}")
except Exception as e:
    print(f"   ❌ 强制执行器失败: {e}")

# 2. 测试评分器集成
print("\n2. 测试_importance_scorer集成...")
try:
    from _importance_scorer import ImportanceScorer
    scorer = ImportanceScorer()
    result = scorer.score("测试文本内容")
    print(f"   ✅ 评分器正常: level={result['level']}, total={result['total']:.2f}")
except Exception as e:
    print(f"   ❌ 评分器失败: {e}")

# 3. 测试FCG闸门集成
print("\n3. 测试_fcg_gate集成...")
try:
    from _fcg_gate import fcg_consolidate
    target, formatted, score, level = fcg_consolidate("测试FCG内容")
    print(f"   ✅ FCG闸门正常: level={level}, score={score:.2f}")
except Exception as e:
    print(f"   ❌ FCG闸门失败: {e}")

# 4. 测试趋势分析集成
print("\n4. 测试_trend_analyzer集成...")
try:
    from _trend_analyzer import TrendAnalyzer
    analyzer = TrendAnalyzer()
    print(f"   ✅ 趋势分析器正常: 已初始化")
except Exception as e:
    print(f"   ❌ 趋势分析器失败: {e}")

# 5. 测试预测维护集成
print("\n5. 测试_predictive_maintenance集成...")
try:
    from _predictive_maintenance import PredictiveMaintenanceEngine
    engine = PredictiveMaintenanceEngine()
    print(f"   ✅ 预测维护引擎正常: 已初始化")
except Exception as e:
    print(f"   ❌ 预测维护引擎失败: {e}")

# 6. 测试自愈策略集成
print("\n6. 测试_self_healing集成...")
try:
    from _self_healing import SelfHealingEngine
    healing = SelfHealingEngine()
    print(f"   ✅ 自愈引擎正常: {len(healing.strategies)}个策略")
except Exception as e:
    print(f"   ❌ 自愈引擎失败: {e}")

print("\n" + "=" * 60)
print("✅ Phase 2集成测试完成!")
print("=" * 60)
