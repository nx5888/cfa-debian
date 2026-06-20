#!/usr/bin/env python3
"""测试DEVELOP.md自动更新机制"""
import sys
import io
sys.path.insert(0, '.')

# 设置stdout为UTF-8
if sys.platform == 'win32':
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

from _fcg_gate import fcg_generalize, _CFA_CHANGELOG_INSERTED

print("=" * 60)
print("测试DEVELOP.md自动更新")
print("=" * 60)

# 模拟CFA自身升级文本
test_texts = [
    "新增授权验证系统 _license_enforcer.py 防绕过机制 Phase 1完成",
    "优化四维评分L1阈值从0.7降到0.6提升AI能动性",
    "重构FCG闸门增加Document阶段支持列表格式",
]

for i, text in enumerate(test_texts, 1):
    print(f"\n测试{i}: {text[:50]}...")
    _CFA_CHANGELOG_INSERTED.clear()  # 清里去重
    fcg_generalize(text, source_file="TEST.md", level="L1")
    print(f"  [OK] 已触发Document阶段")

print("\n" + "=" * 60)
print("请检查 _memory_/DEVELOP.md 是否自动新增条目")
print("=" * 60)
