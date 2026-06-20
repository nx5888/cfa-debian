# 符号级代码验证系统 —— _code_validation.py 设计

> **归档时间**: 2026-06-10 16:45
> **重要性**: high
> **标签**: 反幻觉, 代码验证, AST, _code_validation, _cfa_write, 导入解析, 下游断裂
> **摘要**: 基于 Python ast 模块的符号级代码验证。每个 .py 写入后自动检查导入解析、符号存在性、下游引用断裂。区别于对话寿命的"物理手段"，这是"代码手段"。

---

## 背景

AI 写代码时最常见的幻觉：
1. 引用不存在的模块（`from nonexistent import Foo`）
2. 引用模块中不存在的符号（`from os import foobar`）
3. 修改文件后导致调用方断裂

这些错误在运行时才会暴露，但发现时已经污染了产出。

传统检查（py_compile）只能抓语法错误，抓不了交叉文件的引用错误。

## 方案

### 核心算法（ast 模块）

```python
def validate_file(filepath):
    tree = ast.parse(content)
    # 1. Import 解析
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                check_module_exists(alias.name)
        elif isinstance(node, ast.ImportFrom):
            check_module_exists(node.module)
            for alias in node.names:
                check_symbol_exists(node.module, alias.name)

    # 2. 下游断裂检查
    # 搜索 knowledge_base/ 和 tools/ 中所有 .py 文件，
    # 找出 import 了当前文件的调用方，检查它们的引用是否仍然有效
```

### 集成到 _cfa_write.py

```python
# _cfa_write.py 写入后自动调用
def _post_write_validation(filepath):
    if filepath.endswith('.py'):
        result = validate_file(filepath)
        if result.warnings:
            log_warnings(result.warnings)
```

在 AGENTS_L0_DEV.md step 5.a 中作为铁律：**写完后自动调用 _code_validation，有告警必须排查**。

### 三层验证体系

| 层级 | 工具 | 检查什么 |
|------|------|---------|
| 语法 | py_compile | Python 语法错误 |
| 符号 | _code_validation.py | 导入 + 符号 + 下游 |
| 运行时 | pytest / Playwright | 实际功能 |

## 限制

- 基于静态 ast 分析，不执行代码。因此无法检测运行时错误
- 导入解析需要模块在 sys.path 中
- 下游断裂检查依赖文本搜索（`grep import`），对动态导入无效

## 与对话寿命的关系

- 代码验证（_code_validation.py）：微观防线 → 防写错
- 对话寿命（_conversation_lifetime.py）：宏观防线 → 防想歪
- 两者互补，缺一不可
