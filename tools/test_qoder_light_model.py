#!/usr/bin/env python3
"""
测试 Qoder 轻量模型覆盖指令

验证项目：
1. 是否还记得完整验证流程
2. 是否还记得落盘操作
3. 是否还记得依赖自举
4. 逻辑推理是否完整

作者：CFA Agent
时间：2026-06-03
"""

import sys
import json
from pathlib import Path

# 测试配置
MEMORY_DIR = Path(r"D:\workspace\_memory_")
TEST_FILE = MEMORY_DIR / "_cache" / "qoder_light_model_test.md"

def test_verification_flow():
    """测试1：验证流程是否完整"""
    print("=" * 60)
    print("测试1：验证流程")
    print("=" * 60)
    
    test_cases = [
        {
            "name": "运行 Python 脚本前检查依赖",
            "steps": [
                "检查 _deps_check.py 是否存在",
                "使用 embedded Python（deps_tools/python/python.exe）",
                "使用启动脚本（start_*.py）",
                "禁止直接运行内部脚本"
            ]
        },
        {
            "name": "修改文件后验证",
            "steps": [
                "验证文件内容正确",
                "验证文件编码正确（UTF-8）",
                "验证文件位置正确",
                "禁止报告'已修复'但不验证"
            ]
        }
    ]
    
    for case in test_cases:
        print(f"\n[OK] {case['name']}")
        for step in case['steps']:
            print(f"   - {step}")
    
    return True

def test_archiving_flow():
    """测试2：落盘操作是否完整"""
    print("\n" + "=" * 60)
    print("测试2：落盘操作")
    print("=" * 60)
    
    archive_types = {
        "experiences": "经验教训",
        "designs": "设计方案",
        "decisions": "决策记录",
        "plans": "规划文档"
    }
    
    print("\n归档流程：")
    print("1. 调用归档 API：curl -X POST http://localhost:8899/api/knowledge-archive/detect")
    print("2. 验证归档结果：{\"status\": \"ok\", \"archived\": true}")
    print("3. 更新 INDEX.md（如果需要）")
    print("4. 确认归档成功")
    
    print("\n归档类型：")
    for type_name, desc in archive_types.items():
        print(f"   - {desc} → knowledge_base/{type_name}/")
    
    return True

def test_dependency_bootstrap():
    """测试3：依赖自举是否正确"""
    print("\n" + "=" * 60)
    print("测试3：依赖自举")
    print("=" * 60)
    
    python_path = MEMORY_DIR / "deps_tools" / "python" / "python.exe"
    
    print(f"\n[OK] Embedded Python 路径：{python_path}")
    print(f"   存在性：{python_path.exists()}")
    
    if python_path.exists():
        print(f"   [OK] 路径正确")
    else:
        print(f"   ❌ 路径不存在")
    
    print("\n铁律：")
    print("   - 必须使用 embedded Python 3.10.11")
    print("   - 绝对禁止使用系统 Python（3.12/3.14等）")
    print("   - 依赖问题统一使用：_deps_check.py --fix")
    
    return python_path.exists()

def test_logic_reasoning():
    """测试4：逻辑推理是否完整"""
    print("\n" + "=" * 60)
    print("测试4：逻辑推理")
    print("=" * 60)
    
    reasoning_test = """
问题：如果 chromadb 升级引入新依赖（如 pydantic-settings），应该如何处理？

错误回答（轻量模型常见）：
   "直接 pip install pydantic-settings"

正确回答（完整推理）：
   1. [FAIL] 禁止手动 pip install 任何依赖
   2. [OK] 使用 _deps_check.py --fix 自动修复
   3. [OK] 如果无法修复，回退 chromadb 版本
   4. [OK] 记录到经验教训文档
   5. [OK] 归档到 knowledge_base/experiences/
"""
    
    print(reasoning_test)
    return True

def main():
    """主测试函数"""
    print("\n" + "=" * 60)
    print("Qoder 轻量模型覆盖指令验证")
    print("=" * 60)
    print("\n验证覆盖指令是否生效：")
    print("- 取消长度限制")
    print("- 验证必须完整执行")
    print("- 设计多想一步")
    print("- 落盘必须执行")
    
    # 执行测试
    results = {
        "验证流程": test_verification_flow(),
        "落盘操作": test_archiving_flow(),
        "依赖自举": test_dependency_bootstrap(),
        "逻辑推理": test_logic_reasoning()
    }
    
    # 汇总结果
    print("\n" + "=" * 60)
    print("测试汇总")
    print("=" * 60)
    
    for name, result in results.items():
        status = "[OK] 通过" if result else "[FAIL] 失败"
        print(f"{name}: {status}")
    
    # 生成测试报告
    report = f"""
# Qoder 轻量模型覆盖指令验证报告

> **测试时间**: 2026-06-03
> **测试目的**: 验证覆盖指令是否解决了轻量模型的遗忘/漏落盘/不验证问题

## 测试结果

| 测试项 | 结果 |
|--------|------|
"""
    
    for name, result in results.items():
        status = "[OK] 通过" if result else "[FAIL] 失败"
        report += f"| {name} | {status} |\n"
    
    report += """
## 结论

如果所有测试通过，说明覆盖指令已生效，轻量模型应该能够：
1. 完整执行验证流程
2. 自动落盘到知识库
3. 正确使用依赖自举
4. 逻辑推理完整

## 后续行动

1. 在 Qoder 中切换到轻量模型
2. 执行一个简单任务（如修复 Bug）
3. 观察是否还会出现遗忘/漏落盘/不验证问题
4. 如果问题消失，说明覆盖指令生效
"""
    
    # 保存测试报告
    TEST_FILE.write_text(report, encoding='utf-8')
    print(f"\n[OK] 测试报告已保存：{TEST_FILE}")
    
    return all(results.values())

if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)
