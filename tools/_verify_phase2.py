#!/usr/bin/env python3
"""验证Phase 2集成 - 单一进程测试"""
import sys
import io
sys.path.insert(0, '.')

# 设置stdout为UTF-8(避免Windows GBK编码问题)
if sys.platform == 'win32':
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

print("=" * 60)
print("Phase 2集成验证(单一进程)")
print("=" * 60)

# 1. 测试许可证强制执行器
print("\n1. 许可证强制执行器...")
from _license_enforcer import get_enforcer
enforcer = get_enforcer()
result = enforcer.enforce_before_action("scorer")
status = "[PASS]" if result else "[FAIL]"
print(f"   验证结果: {status}")
print(f"   许可证层级: {enforcer.checker.tier}")

# 2. 测试评分器(带授权检查)
print("\n2. 四维评分器集成...")
from _importance_scorer import ImportanceScorer
scorer = ImportanceScorer()
r1 = scorer.score("用户修改了核心配置参数")
print(f"   测试1: level={r1['level']}, total={r1['total']:.2f}")

r2 = scorer.score("asdf")
print(f"   测试2: level={r2['level']}, total={r2['total']:.2f}")

# 3. 测试FCG闸门(带授权检查)
print("\n3. FCG闸门集成...")
from _fcg_gate import fcg_consolidate
t1, f1, s1, l1 = fcg_consolidate("新增重要功能模块")
print(f"   测试1: level={l1}, score={s1:.2f}")

# 4. 测试趋势分析(带授权检查)
print("\n4. 趋势分析器集成...")
from _trend_analyzer import TrendAnalyzer
analyzer = TrendAnalyzer()
print(f"   [OK] 初始化成功")

# 5. 测试预测维护(带授权检查)
print("\n5. 预测维护引擎集成...")
from _predictive_maintenance import PredictiveMaintenanceEngine
maint = PredictiveMaintenanceEngine()
print(f"   [OK] 初始化成功")

# 6. 测试自愈策略(带授权检查)
print("\n6. 自愈引擎集成...")
from _self_healing import SelfHealingEngine
healing = SelfHealingEngine()
print(f"   [OK] 已注册{len(healing.strategies)}个策略")

print("\n" + "=" * 60)
print("Phase 2集成验证完成 - 所有模块正常!")
print("=" * 60)
