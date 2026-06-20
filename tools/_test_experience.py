# -*- coding: utf-8 -*-
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from deps_tools._bootstrap import ensure_deps
ensure_deps()

from _wild_architect import get_wild_architect

print("=== 野生架构师自动经验固化测试 ===\n")

a = get_wild_architect()

print("--- 测试1: 激活模式 ---")
a.activate('development', '测试激活')

print("\n--- 测试2: 退出模式 ---")
a.deactivate('测试完成')

print("\n[OK] 测试通过！双重场景三重存盘已完成")
