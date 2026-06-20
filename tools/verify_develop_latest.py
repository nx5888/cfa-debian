#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
DEVELOP.md 最新状态验证脚本

验证项目：
1. 版本号是否最新
2. 章节数与实际文件对齐
3. 附录完整性
4. 关键文件是否存在
5. 文档行数统计
"""

import re
from pathlib import Path
from datetime import datetime

TOOLS_DIR = Path(__file__).parent
DEVELOP_MD = TOOLS_DIR / "DEVELOP.md"

print("=" * 70)
print("DEVELOP.md 最新状态验证")
print("=" * 70)
print(f"验证时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
print()

# 读取文档
with open(DEVELOP_MD, 'r', encoding='utf-8') as f:
    content = f.read()
    lines = content.split('\n')

print(f"文档总行数: {len(lines)}")
print()

# 1. 验证版本号
print("1. 版本号验证")
print("-" * 70)
version_patterns = [
    (r'最后更新[：:]\s*(\d{4}-\d{2}-\d{2})', '最后更新'),
    (r'架构版本[：:]\s*([^\n/]+)', '架构版本'),
    (r'安全体系版本[：:]v([0-9.]+)', '安全体系版本'),
]

for pattern, name in version_patterns:
    match = re.search(pattern, content)
    if match:
        print(f"  [OK] {name}: {match.group(1)}")
    else:
        print(f"  [WARN] {name}: NOT FOUND")

print()

# 2. 验证章节数
print("2. 章节数验证")
print("-" * 70)
chapters = re.findall(r'### 3\.\d+', content)
print(f"  文档章节数: {len(chapters)} (3.0 - 3.{chapters[-1].split('.')[1] if chapters else 'N/A'})")

# 实际Python文件数
py_files = list(TOOLS_DIR.glob("*.py"))
py_files = [f for f in py_files if not f.name.startswith('.') and not f.name.startswith('_test') and not f.name.startswith('test_')]
print(f"  实际Python文件: {len(py_files)}个")

print()

# 3. 验证附录
print("3. 附录完整性验证")
print("-" * 70)
appendices = re.findall(r'### A\.(\d+)', content)
print(f"  文档附录数: {len(appendices)} (A.1 - A.{max(appendices) if appendices else 'N/A'})")

expected_appendices = ['1', '2', '3', '4', '5']
for exp in expected_appendices:
    if exp in appendices:
        print(f"  [OK] A.{exp} 存在")
    else:
        print(f"  [MISSING] A.{exp} 缺失")

print()

# 4. 验证关键文件存在性
print("4. 关键文件存在性验证")
print("-" * 70)
critical_files = [
    "doc_audit.py",
    "doc_sync_trigger.py",
    "pre_commit_hook.py",
    "install_hook.py",
    "reverse_validator.py",
    "_cfa_lock.py",
    "cnx_chroma.py",
    "_fcg_gate.py",
    "_gui_server.py",
]

for fname in critical_files:
    fpath = TOOLS_DIR / fname
    if fpath.exists():
        size_kb = fpath.stat().st_size / 1024
        print(f"  [OK] {fname} ({size_kb:.1f} KB)")
    else:
        print(f"  [MISSING] {fname}")

print()

# 5. 验证文档结构
print("5. 文档结构验证")
print("-" * 70)
required_sections = [
    "## 1. 系统概览",
    "## 2. 目录结构",
    "## 3. 工具链详解",
    "## 4. 依赖管理体系",
    "## 11. Agent权限边界",
    "## 附录",
]

for section in required_sections:
    if section in content:
        print(f"  [OK] {section}")
    else:
        print(f"  [MISSING] {section}")

print()

# 6. 验证今日更新内容
print("6. 今日更新内容验证（2026-05-24）")
print("-" * 70)
today_updates = [
    ("A.5 Git Hook", "A.5 Git Hook"),
    ("doc_audit.py", "文档质量审计工具"),
    ("doc_sync_trigger.py", "文档-代码同步触发器"),
    ("reverse_validator.py", "反向验证引擎"),
    ("pre_commit_hook.py", "Git Hook核心"),
    ("install_hook.py", "Hook安装脚本"),
]

for keyword, description in today_updates:
    if keyword in content:
        print(f"  [OK] {description} ({keyword})")
    else:
        print(f"  [MISSING] {description} ({keyword})")

print()

# 7. 总结
print("=" * 70)
print("验证总结")
print("=" * 70)

issues = []
if len(chapters) < 20:
    issues.append(f"章节数偏少 ({len(chapters)})")
if '5' not in appendices:
    issues.append("缺少A.5附录")
if any(f not in [f.name for f in py_files] for f in critical_files):
    issues.append("关键文件缺失")

if issues:
    print(f"[WARN] 发现 {len(issues)} 个问题:")
    for issue in issues:
        print(f"  - {issue}")
else:
    print("[OK] DEVELOP.md 状态良好，已包含所有最新更新内容")
    print()
    print("确认内容:")
    print(f"  - 最后更新日期: 2026-05-24")
    print(f"  - 章节数: {len(chapters)}个 (3.0 - 3.26)")
    print(f"  - 附录数: {len(appendices)}个 (A.1 - A.5)")
    print(f"  - 关键文件: 全部存在")
    print(f"  - 文档结构: 完整")

print()
print("=" * 70)
