#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""统计_memory_\tools下各系统实际代码行数"""
from pathlib import Path
import os

tools_dir = Path(r'D:\workspace\_memory_\tools')

# 定义系统分类和对应文件
systems = {
    'RTS信号处理系统': ['_rts_pangu_adapter.py', '_rts_source.py', '_rts_arbitration.py', '_rts_bridge.py', '_rts_pusher.py', '_rts_quality.py', '_rts_config.py'],
    'FCG认知循环系统': ['_fcg_fix.py', '_fcg_consolidate.py', '_fcg_generalize.py', '_fcg_document.py'],
    '记忆管理系统': ['_forget_memory_v2.py', '_predictive_memory.py', '_memory_upgrade.py', '_q4_memory.py', '_hot_cache_loader.py'],
    '审批系统': ['_voice_approval.py', '_wechat_approval.py', '_approval_notification.py'],
    '向量与搜索系统': ['_vector_access.py', '_ripple.py', '_vector_stats.py'],
    '事件总线与懒同步': ['_event_bus.py', '_lazy_sync.py'],
    '许可证系统': ['_license_enforcer.py', '_license_checker.py'],
    '模式匹配与元认知': ['_pattern_matcher.py', '_meta_cognition.py'],
    '监控与性能系统': ['_cfa_monitor.py', '_perf_monitor.py', '_fault_isolation.py'],
    'Agent配置与行动引擎': ['_agent_config.py', '_action_engine.py'],
}

print("=" * 80)
print("CFA各系统实际代码行数统计")
print("=" * 80)

total_files = 0
total_lines = 0

for system, files in systems.items():
    file_count = 0
    line_count = 0
    file_details = []
    
    for filename in files:
        filepath = tools_dir / filename
        if filepath.exists():
            try:
                with open(filepath, 'r', encoding='utf-8') as f:
                    lines = len(f.readlines())
                    file_count += 1
                    line_count += lines
                    file_details.append(f"    {filename}: {lines}行")
            except Exception as e:
                file_details.append(f"    {filename}: 读取失败 - {e}")
        else:
            file_details.append(f"    {filename}: 文件不存在")
    
    if file_count > 0:
        print(f"\n{system}：{file_count}个文件，{line_count}行")
        for detail in file_details:
            if "不存在" not in detail and "失败" not in detail:
                print(detail)
        total_files += file_count
        total_lines += line_count

print("\n" + "=" * 80)
print(f"总计：{total_files}个核心文件，{total_lines}行代码")
print("=" * 80)

# 统计tools目录下所有.py文件
all_py_files = list(tools_dir.glob('*.py'))
all_lines = 0
for f in all_py_files:
    try:
        with open(f, 'r', encoding='utf-8') as fp:
            all_lines += len(fp.readlines())
    except:
        pass

print(f"\n_memory_\\tools目录下所有.py文件：{len(all_py_files)}个")
print(f"总代码行数：{all_lines}行")
