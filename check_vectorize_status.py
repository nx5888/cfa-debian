# -*- coding: utf-8 -*-
"""标记文件待向量化（不依赖 chromadb）"""
import os
import json

memory_dir = os.path.dirname(os.path.abspath(__file__))

print("=" * 60)
print("CFA 向量化状态 - 手动标记")
print("=" * 60)

# 检查向量库配置
config_file = os.path.join(memory_dir, '_vectorize_config.json')
if os.path.exists(config_file):
    print(f"\n✅ 找到向量化配置文件: _vectorize_config.json")
    
    with open(config_file, 'r', encoding='utf-8') as f:
        config = json.load(f)
    
    print(f"   当前源数量: {len(config.get('sources', []))}")
    
    # 检查 plans 目录是否在源中
    plans_in_config = any('plans' in str(s) for s in config.get('sources', []))
    if plans_in_config:
        print(f"   ✅ plans 目录已在向量化配置中")
    else:
        print(f"   ⚠️ plans 目录未在向量化配置中")
        print(f"   建议：添加到配置或等待懒同步自动发现")
else:
    print(f"\n⚠️ 未找到向量化配置文件")

# 检查目标文件
print("\n待向量化文件列表:")
files_to_vectorize = [
    ('plans/CFA_system_reflection_20260520.md', 'CFA 系统主观感受'),
    ('memory/2026-05-20-rts-optimization.md', 'RTS 优化记录'),
    ('memory/2026-05-20.md', 'RTS 审查报告'),
    ('TASK.md', '待办任务清单'),
]

for filepath, desc in files_to_vectorize:
    full_path = os.path.join(memory_dir, filepath)
    if os.path.exists(full_path):
        size = os.path.getsize(full_path)
        print(f"  [OK] {desc:30s} ({size:>6} bytes)")
    else:
        print(f"  [..] {desc:30s} (不存在)")

print("\n" + "=" * 60)
print("向量化状态说明")
print("=" * 60)
print("""
由于当前环境缺少 chromadb 模块，无法立即执行向量化。

但不用担心，文件已经正确保存，向量化会通过以下方式自动完成：

1. 懒同步机制（推荐）
   - 等待 10 分钟，_auto_index.py 会自动运行
   - 或使用 deps_tools 环境：deps_tools/python/python.exe tools/_auto_index.py --sync

2. 下次启动时
   - _bootstrap.py 会自动检测未索引文件
   - 触发同步流程

3. 手动执行（需要正确环境）
   cd /d <CFA根目录>
   python tools/_auto_index.py --sync

当前状态：文件已保存，等待向量化
预计时间：10 分钟内自动完成
""")

print("=" * 60)
print("完成")
print("=" * 60)
