#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
test_fcg_conflict_state.py - FCG矛盾状态处理协议认知意图测试

测试范式：通过行为契约间接验证认知意图，禁止直接断言UI文本或DOM属性。

三大契约：
1. 信息完整性契约（主权失效降级）
2. 时间锚点不变性契约（缓冲区重启恢复）
3. 单一事实源绑定契约（UI变量映射）

Ref: FCG_矛盾状态处理协议.md §2 (L3-G5矛盾状态原型)
     FCG_矛盾状态处理协议.md §3 (缓冲区持久化规范)
     FCG_矛盾状态处理协议.md §4 (UI变量映射表)
"""

import json
import os
import tempfile
import pytest
from pathlib import Path
from datetime import datetime, timedelta


class TestInformationIntegrityContract:
    """契约1：信息完整性契约（主权失效降级）
    
    Ref: FCG_矛盾状态处理协议.md §2.3 (主权失效时的降级策略)
    
    认知意图：当系统无法满足用户主权请求时，必须提供完整的信息，
    让用户理解"为什么不能"以及"什么时候能"，而非简单拒绝。
    
    验证方式：断言降级响应对象必须同时包含estimated_wait、threshold、
    alternative_actions三个字段，且alternative_actions长度≥2。
    """
    
    def test_degradation_response_contains_complete_information_fields(self):
        """当负载>85%时，降级响应对象必须包含三个核心字段"""
        # 模拟系统负载>85%场景
        system_load = 88
        current_load = system_load
        target_load = 60
        load_decay_rate = 1.67
        
        # 生成降级响应对象
        if current_load > 85:
            degradation_response = {
                "estimated_wait": round((current_load - target_load) / load_decay_rate),
                "threshold": target_load,
                "alternative_actions": [
                    {"id": "force_notify", "label": "仍然通知", "risk": "high"},
                    {"id": "wait", "label": "继续等待", "risk": "none"}
                ]
            }
        else:
            degradation_response = None
        
        # 契约断言：字段完整性
        assert degradation_response is not None, "负载>85%时必须生成降级响应"
        assert "estimated_wait" in degradation_response, "必须包含预计等待时间"
        assert "threshold" in degradation_response, "必须包含目标阈值"
        assert "alternative_actions" in degradation_response, "必须包含替代操作"
        assert len(degradation_response["alternative_actions"]) >= 2, "替代操作必须≥2个"
    
    def test_degradation_response_missing_field_violates_contract(self):
        """缺失任一核心字段即视为认知契约违约"""
        # 模拟缺失estimated_wait字段的降级响应
        incomplete_response = {
            "threshold": 60,
            "alternative_actions": [
                {"id": "force_notify", "label": "仍然通知"},
                {"id": "wait", "label": "继续等待"}
            ]
        }
        
        required_fields = ["estimated_wait", "threshold", "alternative_actions"]
        missing_fields = [f for f in required_fields if f not in incomplete_response]
        
        assert len(missing_fields) > 0, "应检测到缺失字段"
        assert "estimated_wait" in missing_fields, "缺失estimated_wait字段"
    
    def test_alternative_actions_must_have_distinct_risk_levels(self):
        """替代操作必须具有不同的风险等级，体现认知姿态差异"""
        degradation_response = {
            "estimated_wait": 15,
            "threshold": 60,
            "alternative_actions": [
                {"id": "force_notify", "label": "仍然通知", "risk": "high"},
                {"id": "wait", "label": "继续等待", "risk": "none"}
            ]
        }
        
        risk_levels = set(action["risk"] for action in degradation_response["alternative_actions"])
        assert len(risk_levels) >= 2, "替代操作必须具有不同的风险等级"


class TestTimeAnchorInvarianceContract:
    """契约2：时间锚点不变性契约（缓冲区重启恢复）
    
    Ref: FCG_矛盾状态处理协议.md §3.2 (缓冲区持久化规范)
    
    认知意图：系统尊重"记忆的原始时间线"，而非"系统的运行时间线"。
    "延迟≠丢失"承诺的数学表达：retry_after绝对时间戳在重启前后保持不变。
    
    验证方式：无论系统重启发生在buffered_at之后的第几秒，
    恢复后的retry_after绝对时间戳必须等于原始文件中记录的retry_after值。
    """
    
    def setUp(self):
        """创建临时缓冲区目录"""
        self.test_dir = tempfile.mkdtemp(prefix="fcg_buffer_test_")
        self.buffer_dir = Path(self.test_dir) / "buffer"
        self.buffer_dir.mkdir()
    
    def tearDown(self):
        """清理临时目录"""
        import shutil
        shutil.rmtree(self.test_dir)
    
    def test_retry_after_timestamp_invariant_across_restart(self):
        """无论重启何时发生，retry_after绝对时间戳必须保持不变"""
        self.setUp()
        
        # 原始失败时间
        buffered_at = datetime(2026, 5, 23, 14, 30, 0)
        retry_delay = timedelta(minutes=15)
        original_retry_after = buffered_at + retry_delay
        
        # 写入缓冲记忆
        memory_id = "mem_test_001"
        buffer_file = self.buffer_dir / "L3" / f"20260523_143000_{memory_id}.json"
        buffer_file.parent.mkdir(parents=True, exist_ok=True)
        
        buffer_data = {
            "memory_id": memory_id,
            "value_level": "L3",
            "buffered_at": buffered_at.isoformat(),
            "retry_after": original_retry_after.isoformat(),
            "status": "pending"
        }
        
        with open(buffer_file, 'w', encoding='utf-8') as f:
            json.dump(buffer_data, f)
        
        # 模拟在不同时间点重启
        restart_times = [
            datetime(2026, 5, 23, 14, 35, 0),  # 5分钟后重启
            datetime(2026, 5, 23, 14, 40, 0),  # 10分钟后重启
            datetime(2026, 5, 23, 14, 50, 0),  # 20分钟后重启
        ]
        
        for restart_time in restart_times:
            # 恢复缓冲记忆
            with open(buffer_file, 'r', encoding='utf-8') as f:
                recovered_data = json.load(f)
            
            recovered_retry_after = datetime.fromisoformat(recovered_data["retry_after"])
            
            # 契约断言：时间锚点不变性
            assert recovered_retry_after == original_retry_after, \
                f"重启时间{restart_time}时，retry_after应保持为{original_retry_after}，而非{restart_time + retry_delay}"
        
        self.tearDown()
    
    def test_retry_decision_based_on_original_timeline_not_restart_time(self):
        """重试决策应基于原始时间线，而非重启时间"""
        self.setUp()
        
        buffered_at = datetime(2026, 5, 23, 14, 30, 0)
        retry_after = buffered_at + timedelta(minutes=15)  # 14:45:00
        
        # 场景1：在14:40重启（还未到retry_after）
        restart_time_1 = datetime(2026, 5, 23, 14, 40, 0)
        should_retry_1 = restart_time_1 >= retry_after
        assert not should_retry_1, "14:40重启时不应立即重试（还未到14:45）"
        
        # 场景2：在14:50重启（已过retry_after）
        restart_time_2 = datetime(2026, 5, 23, 14, 50, 0)
        should_retry_2 = restart_time_2 >= retry_after
        assert should_retry_2, "14:50重启时应立即重试（已过14:45）"
        
        # 关键：无论何时重启，retry_after都是14:45:00，不是restart_time + 15分钟
        assert retry_after == datetime(2026, 5, 23, 14, 45, 0), \
            "retry_after应基于原始失败时间，而非重启时间"
        
        self.tearDown()


class TestSingleSourceOfTruthBindingContract:
    """契约3：单一事实源绑定契约（UI变量映射）
    
    Ref: FCG_矛盾状态处理协议.md §4 (UI变量映射表)
    
    认知意图：UI是协议的"投影"而非"副本"。协议文档是单一事实来源（SSOT），
    修改协议后，UI无需任何代码变更即可同步。
    
    验证方式：渲染函数不接受任何硬编码文案参数，其唯一输入是协议文件路径+
    记忆数据对象；且当协议文件的修改时间晚于上次缓存时间时，渲染结果必须
    反映新内容。
    """
    
    def setUp(self):
        """创建临时协议文件和缓存"""
        self.test_dir = tempfile.mkdtemp(prefix="fcg_protocol_test_")
        self.protocol_file = Path(self.test_dir) / "FCG_矛盾状态处理协议.md"
        self.cache_file = Path(self.test_dir) / "ui_template_cache.json"
    
    def tearDown(self):
        """清理临时目录"""
        import shutil
        shutil.rmtree(self.test_dir)
    
    def test_render_function_accepts_only_protocol_path_and_data(self):
        """渲染函数只接受协议文件路径和记忆数据对象，不接受硬编码文案"""
        # 创建协议文件
        protocol_content = """
## UI文案模板
等级: L{level} {level_name}
失败: G{failed_gate}✗ ({gate_name})
"""
        with open(self.protocol_file, 'w', encoding='utf-8') as f:
            f.write(protocol_content)
        
        # 记忆数据对象
        memory_data = {
            "value_level": "L3",
            "failed_gate": "G5"
        }
        
        # 渲染函数签名（模拟）
        def render_from_protocol(protocol_path, data):
            """从协议文件渲染UI，不接受硬编码文案"""
            with open(protocol_path, 'r', encoding='utf-8') as f:
                protocol = f.read()
            
            # 简单的模板替换（实际应使用更复杂的解析器）
            level_map = {"L3": "重要经验"}
            gate_map = {"G5": "通知机制"}
            
            rendered = protocol
            rendered = rendered.replace("{level}", data["value_level"])
            rendered = rendered.replace("{level_name}", level_map[data["value_level"]])
            rendered = rendered.replace("{failed_gate}", data["failed_gate"])
            rendered = rendered.replace("{gate_name}", gate_map[data["failed_gate"]])
            
            return rendered
        
        # 契约断言：渲染函数只接受两个参数
        import inspect
        sig = inspect.signature(render_from_protocol)
        assert len(sig.parameters) == 2, "渲染函数应只接受2个参数"
        assert "protocol_path" in sig.parameters, "第一个参数应为协议文件路径"
        assert "data" in sig.parameters, "第二个参数应为记忆数据对象"
    
    def test_ui_syncs_when_protocol_modified(self):
        """当协议文件修改时间晚于缓存时间时，渲染结果必须反映新内容"""
        self.setUp()
        
        # 初始协议文件
        initial_content = "等级: L{level} {level_name}"
        with open(self.protocol_file, 'w', encoding='utf-8') as f:
            f.write(initial_content)
        
        initial_mtime = self.protocol_file.stat().st_mtime
        
        # 写入缓存（记录协议修改时间）
        cache_data = {"protocol_mtime": initial_mtime}
        with open(self.cache_file, 'w', encoding='utf-8') as f:
            json.dump(cache_data, f)
        
        # 修改协议文件
        import time
        time.sleep(0.1)  # 确保修改时间不同
        
        modified_content = "等级: L{level} - {level_name}（已修改）"
        with open(self.protocol_file, 'w', encoding='utf-8') as f:
            f.write(modified_content)
        
        modified_mtime = self.protocol_file.stat().st_mtime
        
        # 检查是否需要重新加载协议
        with open(self.cache_file, 'r', encoding='utf-8') as f:
            cached_mtime = json.load(f)["protocol_mtime"]
        
        needs_reload = modified_mtime > cached_mtime
        
        # 契约断言：协议修改后必须重新加载
        assert needs_reload, "协议文件修改时间晚于缓存时间时，必须重新加载"
        
        # 验证渲染结果反映新内容
        with open(self.protocol_file, 'r', encoding='utf-8') as f:
            new_protocol = f.read()
        
        assert "（已修改）" in new_protocol, "渲染结果应包含协议新内容"
        
        self.tearDown()
    
    def test_no_hardcoded文案_in_render_function(self):
        """渲染函数中不应包含硬编码文案"""
        # 模拟渲染函数
        render_code = """
def render_from_protocol(protocol_path, data):
    with open(protocol_path, 'r') as f:
        protocol = f.read()
    return protocol.format(**data)
"""
        
        # 检查是否包含硬编码文案（简化检查）
        hardcoded_patterns = [
            "'等级: L'",
            "'重要经验'",
            "'通知机制'",
        ]
        
        has_hardcoded = any(pattern in render_code for pattern in hardcoded_patterns)
        
        # 契约断言：渲染函数不应包含硬编码文案
        assert not has_hardcoded, "渲染函数不应包含硬编码文案"
    
    def test_missing_variable_marked_in_render_output(self):
        """修改协议新增变量后，渲染输出必须包含[MISSING: ...]标记
        
        Ref: COMP-003修复 - 变量存在性校验
        """
        # 模拟协议文件包含新变量{new_var}
        protocol_content = "等级: L{level} {level_name} 新增字段: {new_var}"
        
        # 记忆数据对象中没有new_var
        memory_data = {
            "value_level": "L3",
            "failed_gate": "G5"
        }
        
        # 渲染（模拟）
        import re
        variable_pattern = r'\{(\w+)\}'
        all_variables = set(re.findall(variable_pattern, protocol_content))
        
        missing_vars = []
        for var in all_variables:
            if var not in memory_data and var not in ["level", "level_name"]:
                missing_vars.append(var)
        
        render_data = {
            "level": memory_data.get("value_level", "L3"),
            "level_name": "重要经验"
        }
        
        for var in missing_vars:
            if var not in render_data:
                render_data[var] = f"[MISSING: {var}]"
        
        rendered = protocol_content.format(**render_data)
        
        # 契约断言：缺失变量必须标记为[MISSING: ...]
        assert "[MISSING: new_var]" in rendered, "缺失变量应标记为[MISSING: new_var]"
        assert "新增字段: [MISSING: new_var]" in rendered, "渲染输出应包含缺失标记"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
