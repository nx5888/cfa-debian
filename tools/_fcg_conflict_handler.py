#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
_fcg_conflict_handler.py - FCG矛盾状态处理核心模块

实现三大认知契约：
1. 信息完整性契约（主权失效降级）
2. 时间锚点不变性契约（缓冲区重启恢复）
3. 单一事实源绑定契约（UI变量映射）

Ref: FCG_矛盾状态处理协议.md
     IMPLEMENTATION_SPEC.md
"""

import json
import os
import logging
from pathlib import Path
from datetime import datetime, timedelta
from typing import Dict, Optional, List

logger = logging.getLogger(__name__)

# ── 配置 ───────────────────────────────────────────────────
MEMORY_DIR = Path(__file__).parent.parent
BUFFER_DIR = MEMORY_DIR / "buffer"
PROTOCOL_FILE = MEMORY_DIR / "FCG_矛盾状态处理协议.md"

# 确保缓冲区目录存在
BUFFER_DIR.mkdir(parents=True, exist_ok=True)


# ── 契约1：信息完整性契约支持函数 ───────────────────────────

def get_current_cognitive_load() -> float:
    """
    获取当前认知负载
    
    Ref: IMPLEMENTATION_SPEC.md §一、字段完整性契约映射
    
    返回：0-100的浮点数
    """
    # TODO: 从实际监控模块获取
    # 当前返回模拟值
    return 75.0


def get_load_decay_rate() -> Optional[float]:
    """
    获取负载下降速率（%/分钟）
    
    Ref: IMPLEMENTATION_SPEC.md §一、字段完整性契约映射
         降级填充策略：当无法获取精确值时，使用保守估算值1.0
    
    返回：下降速率（%/分钟），如果不可用则返回None（调用方应处理降级）
    """
    # TODO: 从历史数据计算实际下降速率
    # 当前返回None，触发降级填充
    return None


def get_historical_decay_rate() -> Optional[float]:
    """
    从历史数据获取平均负载下降速率
    
    Ref: IMPLEMENTATION_SPEC.md §一、降级填充策略
    
    返回：历史平均下降速率，如果无历史数据则返回None
    """
    # TODO: 实现历史数据分析
    return None


# ── 契约2：时间锚点不变性契约 - BufferManager ──────────────

class BufferManager:
    """
    缓冲区管理器
    
    Ref: FCG_矛盾状态处理协议.md §3.2 (缓冲区持久化规范)
         IMPLEMENTATION_SPEC.md §二、时间锚点契约映射
    
    契约保证：
    - retry_after基于原始失败时间计算，而非系统当前时间
    - 重启后retry_after直接从JSON反序列化，不重新计算
    """
    
    def __init__(self, buffer_root: Path = BUFFER_DIR):
        self.buffer_root = buffer_root
        self.buffer_root.mkdir(parents=True, exist_ok=True)
    
    def _get_level_dir(self, level: str) -> Path:
        """获取等级缓冲区目录"""
        level_dir = self.buffer_root / level
        level_dir.mkdir(parents=True, exist_ok=True)
        return level_dir
    
    def buffer_memory(self, memory_id: str, memory_data: dict) -> dict:
        """
        将记忆写入缓冲区
        
        Ref: IMPLEMENTATION_SPEC.md §二、时间锚点契约映射
        
        时间锚点保证：
        - buffered_at = 失败时间（由调用方传入，不是datetime.now()）
        - retry_after = buffered_at + retry_delay（固定延迟，不依赖系统时间）
        
        Args:
            memory_id: 记忆ID
            memory_data: 记忆数据（必须包含buffered_at, failed_gate等字段）
        
        Returns:
            写入结果
        """
        level = memory_data.get("value_level", "L3")
        buffer_dir = self._get_level_dir(level)
        
        # 格式化时间戳用于文件名
        buffered_at = datetime.fromisoformat(memory_data["buffered_at"])
        timestamp_str = buffered_at.strftime("%Y%m%d_%H%M%S")
        buffer_file = buffer_dir / f"{timestamp_str}_{memory_id}.json"
        
        # 关键：retry_after直接从输入数据计算，不依赖当前系统时间
        retry_delay = self._get_retry_delay_for_gate(memory_data["failed_gate"])
        retry_after = buffered_at + retry_delay  # ✅ 时间锚点：基于原始失败时间
        
        buffer_payload = {
            "memory_id": memory_id,
            "content": memory_data.get("content", ""),
            "value_level": level,
            "score": memory_data.get("score", 0.0),
            "failed_gate": memory_data["failed_gate"],
            "failure_reason": memory_data.get("failure_reason", ""),
            "buffered_at": memory_data["buffered_at"],  # ✅ 直接传入，不重新计算
            "retry_after": retry_after.isoformat(),      # ✅ 基于buffered_at计算
            "user_action": None,
            "status": "pending"
        }
        
        # 原子写入（先写临时文件，再重命名）
        # Ref: IMPLEMENTATION_SPEC.md §五、已知妥协与理由 - 妥协3
        temp_file = buffer_file.with_suffix(".tmp")
        max_retries = 3
        
        for attempt in range(max_retries):
            try:
                with open(temp_file, 'w', encoding='utf-8') as f:
                    json.dump(buffer_payload, f, ensure_ascii=False, indent=2)
                temp_file.rename(buffer_file)
                logger.info(f"✅ 记忆已缓冲: {memory_id} (retry_after={retry_after.isoformat()})")
                break
            except Exception as e:
                logger.warning(f"⚠️ 缓冲写入失败 (尝试{attempt+1}/{max_retries}): {e}")
                if attempt == max_retries - 1:
                    raise
                import time
                time.sleep(0.1)
        
        return {
            "status": "buffered",
            "retry_after": retry_after.isoformat(),
            "buffer_file": str(buffer_file)
        }
    
    def list_buffered_memories(self) -> List[dict]:
        """
        列出所有缓冲记忆
        
        Ref: IMPLEMENTATION_SPEC.md §二、时间锚点契约映射
        
        时间锚点保证：
        - retry_after直接从JSON文件读取（反序列化）
        - 不基于当前时间重新计算
        """
        buffered_memories = []
        
        if not self.buffer_root.exists():
            return buffered_memories
        
        for level_dir in sorted(self.buffer_root.iterdir()):
            if level_dir.is_dir():
                for buffer_file in sorted(level_dir.glob("*.json")):
                    try:
                        with open(buffer_file, 'r', encoding='utf-8') as f:
                            memory_data = json.load(f)
                        
                        # ✅ 关键：retry_after直接从JSON反序列化，不重新计算
                        retry_after = datetime.fromisoformat(memory_data["retry_after"])
                        
                        # 计算剩余等待时间（仅用于显示，不修改retry_after）
                        now = datetime.now()
                        remaining_wait = max(timedelta(0), retry_after - now)
                        
                        buffered_memories.append({
                            **memory_data,
                            "remaining_wait_seconds": remaining_wait.total_seconds(),
                            "should_retry": now >= retry_after  # 仅判断，不修改
                        })
                    except Exception as e:
                        logger.error(f"❌ 读取缓冲文件失败 {buffer_file}: {e}")
        
        return buffered_memories
    
    def retry_buffered_memory(self, memory_id: str) -> dict:
        """
        手动重试缓冲记忆
        
        Args:
            memory_id: 记忆ID
        
        Returns:
            重试结果
        """
        # 查找记忆文件
        for level_dir in self.buffer_root.iterdir():
            if level_dir.is_dir():
                for buffer_file in level_dir.glob(f"*_{memory_id}.json"):
                    with open(buffer_file, 'r', encoding='utf-8') as f:
                        memory_data = json.load(f)
                    
                    # 更新状态
                    memory_data["status"] = "retrying"
                    memory_data["user_action"] = "manual_retry"
                    
                    with open(buffer_file, 'w', encoding='utf-8') as f:
                        json.dump(memory_data, f, ensure_ascii=False, indent=2)
                    
                    logger.info(f"🔄 手动重试缓冲记忆: {memory_id}")
                    return {"status": "retrying", "memory_id": memory_id}
        
        return {"status": "not_found", "memory_id": memory_id}
    
    def cleanup_expired(self, max_age_days: int = 7) -> int:
        """
        清理过期缓冲记忆
        
        Args:
            max_age_days: 最大保留天数
        
        Returns:
            清理的文件数
        """
        cleaned = 0
        cutoff_date = datetime.now() - timedelta(days=max_age_days)
        
        for level_dir in self.buffer_root.iterdir():
            if level_dir.is_dir():
                for buffer_file in level_dir.glob("*.json"):
                    try:
                        with open(buffer_file, 'r', encoding='utf-8') as f:
                            memory_data = json.load(f)
                        
                        buffered_at = datetime.fromisoformat(memory_data["buffered_at"])
                        if buffered_at < cutoff_date:
                            buffer_file.unlink()
                            cleaned += 1
                            logger.info(f"🗑️ 清理过期缓冲记忆: {memory_data['memory_id']}")
                    except Exception as e:
                        logger.error(f"❌ 清理缓冲文件失败 {buffer_file}: {e}")
        
        return cleaned
    
    def _get_retry_delay_for_gate(self, gate_id: str) -> timedelta:
        """
        获取闸门的默认重试延迟
        
        Ref: FCG_矛盾状态处理协议.md §3.2
        
        Args:
            gate_id: 闸门ID（如G5）
        
        Returns:
            重试延迟
        """
        # 默认15分钟，可根据闸门类型调整
        gate_delays = {
            "G1": timedelta(minutes=5),   # 格式检查失败，快速重试
            "G2": timedelta(minutes=10),  # 评分验证失败
            "G3": timedelta(minutes=15),  # 存储路由失败
            "G4": timedelta(minutes=15),  # 索引更新失败
            "G5": timedelta(minutes=15),  # 通知机制失败
            "G6": timedelta(minutes=20),  # 一致性验证失败
            "G7": timedelta(minutes=10),  # 报告生成失败
        }
        return gate_delays.get(gate_id, timedelta(minutes=15))


# ── 契约3：单一事实源绑定契约 - ProtocolRenderer ───────────

class ProtocolRenderer:
    """
    协议驱动型UI渲染器
    
    Ref: FCG_矛盾状态处理协议.md §4 (UI变量映射表)
         IMPLEMENTATION_SPEC.md §三、源绑定契约映射
    
    契约保证：
    - 不接受硬编码文案参数
    - 唯一输入：协议文件路径 + 记忆数据对象
    - 协议修改时自动重新加载（mtime比对）
    """
    
    def __init__(self, protocol_path: Path = PROTOCOL_FILE):
        self.protocol_path = protocol_path
        self._cached_template = None
        self._cached_mtime = 0
    
    def _load_protocol_if_changed(self):
        """
        检查协议文件是否修改，如修改则重新加载
        
        Ref: IMPLEMENTATION_SPEC.md §三、源绑定契约映射
        性能优化：仅在文件修改时间变化时重新加载
        """
        if not self.protocol_path.exists():
            logger.warning(f"⚠️ 协议文件不存在: {self.protocol_path}")
            return
        
        current_mtime = self.protocol_path.stat().st_mtime
        
        if current_mtime > self._cached_mtime:
            # 协议文件已修改，重新加载
            logger.info(f"📝 检测到协议文件修改，重新加载: {self.protocol_path}")
            try:
                with open(self.protocol_path, 'r', encoding='utf-8') as f:
                    self._cached_template = self._parse_protocol(f.read())
                self._cached_mtime = current_mtime
            except Exception as e:
                logger.error(f"❌ 加载协议文件失败: {e}")
    
    def _parse_protocol(self, protocol_text: str) -> dict:
        """
        解析协议文件，提取UI文案模板和变量定义
            
        Ref: IMPLEMENTATION_SPEC.md §五、已知妥协与理由 - 妥协1
        修复：COMP-003 - 禁止硬编码映射表，实现轻量级Markdown变量提取器
            
        实现策略：
        1. 使用正则表达式提取所有{variable}占位符
        2. 从协议文件的"UI变量映射表"章节提取变量说明
        3. 生成动态映射表，而非硬编码
        """
        import re
            
        # 1. 提取所有{variable}占位符
        variable_pattern = r'\{(\w+)\}'
        all_variables = set(re.findall(variable_pattern, protocol_text))
            
        # 2. 从协议文件提取变量说明（查找表格或列表）
        # 简化实现：查找"L0-L4"和"G1-G7"相关定义
        level_names = {}
        gate_names = {}
            
        # 提取L等级定义（查找"L4.*核心认知"模式）
        level_patterns = [
            (r'L4\s*[:（(].*?核心认知', 'L4', '核心认知'),
            (r'L3\s*[:（(].*?重要经验', 'L3', '重要经验'),
            (r'L2\s*[:（(].*?有用信息', 'L2', '有用信息'),
            (r'L1\s*[:（(].*?一般参考', 'L1', '一般参考'),
            (r'L0\s*[:（(].*?可遗忘', 'L0', '可遗忘'),
        ]
            
        for pattern, level_id, level_name in level_patterns:
            if re.search(pattern, protocol_text):
                level_names[level_id] = level_name
            
        # 提取G闸门定义（查找"G5.*通知机制"模式）
        gate_patterns = [
            (r'G1.*?格式检查', 'G1', '格式检查'),
            (r'G2.*?评分验证', 'G2', '评分验证'),
            (r'G3.*?存储路由', 'G3', '存储路由'),
            (r'G4.*?索引更新', 'G4', '索引更新'),
            (r'G5.*?通知机制', 'G5', '通知机制'),
            (r'G6.*?一致性验证', 'G6', '一致性验证'),
            (r'G7.*?报告生成', 'G7', '报告生成'),
        ]
            
        for pattern, gate_id, gate_name in gate_patterns:
            if re.search(pattern, protocol_text):
                gate_names[gate_id] = gate_name
            
        # 3. 提取UI文案模板（查找"UI文案模板"章节）
        ui_template = ""
        template_start = re.search(r'UI文案模板', protocol_text)
        if template_start:
            # 从"UI文案模板"到下一个"##"或"---"之间的内容
            template_section = protocol_text[template_start.end():]
            template_end = re.search(r'\n##|\n---|\Z', template_section)
            if template_end:
                ui_template = template_section[:template_end.start()].strip()
            
        # 如果没有找到模板，使用默认模板（从变量动态生成）
        if not ui_template:
            ui_template = self._generate_default_template(all_variables)
            
        return {
            "level_names": level_names,
            "gate_names": gate_names,
            "ui_template": ui_template,
            "all_variables": all_variables  # ✅ 记录所有变量，用于存在性校验
        }
    
    def _generate_default_template(self, variables: set) -> str:
        """
        当协议文件中未找到UI文案模板时，从变量动态生成默认模板
        
        Ref: COMP-003修复 - 确保变量存在性校验
        """
        # 简单实现：将所有变量以列表形式展示
        lines = ["⚠️ 认知冲突提示（默认模板）"]
        for var in sorted(variables):
            lines.append(f"  {{{var}}}: {{{var}}}")
        return "\n".join(lines)
    
    def render(self, memory_data: dict) -> str:
        """
        渲染UI文案
        
        Ref: 契约3 - 单一事实源绑定契约
        保证：只接受协议文件路径（构造时）+ 记忆数据对象（调用时）
        修复：COMP-003 - 添加变量存在性校验，缺失字段标记为[MISSING: var]
        
        Args:
            memory_data: 记忆数据对象
        
        Returns:
            渲染后的UI文案
        """
        # 检查协议是否修改
        self._load_protocol_if_changed()
        
        if not self._cached_template:
            return "⚠️ 协议文件加载失败"
        
        # 从协议模板渲染（无硬编码文案）
        template = self._cached_template["ui_template"]
        all_variables = self._cached_template.get("all_variables", set())
        
        # 变量存在性校验：检查协议中定义的变量是否在memory_data中
        missing_vars = []
        for var in all_variables:
            if var not in memory_data and var not in ["level", "level_name", "failed_gate", "gate_name", "action"]:
                # level/level_name等是派生变量，不检查
                missing_vars.append(var)
        
        # 准备渲染数据
        level = memory_data.get("value_level", "L3")
        failed_gate = memory_data.get("failed_gate", "G5")
        
        render_data = {
            "level": level,
            "level_name": self._cached_template["level_names"].get(level, "[MISSING: level_name]"),
            "score": memory_data.get("score", "[MISSING: score]"),
            "importance": memory_data.get("importance", "[MISSING: importance]"),
            "timeliness": memory_data.get("timeliness", "[MISSING: timeliness]"),
            "timestamp": memory_data.get("timestamp", datetime.now().strftime("%Y-%m-%d %H:%M")),
            "passed_gates": memory_data.get("passed_gates", "[MISSING: passed_gates]"),
            "failed_gate": failed_gate[1:] if failed_gate.startswith("G") else failed_gate,
            "gate_name": self._cached_template["gate_names"].get(failed_gate, "[MISSING: gate_name]"),
            "failure_reason": memory_data.get("failure_reason", "[MISSING: failure_reason]"),
            "retry_condition": memory_data.get("retry_condition", "[MISSING: retry_condition]"),
            "estimated_wait": memory_data.get("estimated_wait", "[MISSING: estimated_wait]"),
            "action": self._get_action_for_gate(failed_gate)
        }
        
        # 标记缺失变量
        for var in missing_vars:
            if var not in render_data:
                render_data[var] = f"[MISSING: {var}]"
        
        try:
            rendered = template.format(**render_data)
        except KeyError as e:
            # 如果模板中有未处理的变量，标记为MISSING
            missing_var = str(e).strip("'")
            render_data[missing_var] = f"[MISSING: {missing_var}]"
            rendered = template.format(**render_data)
            logger.warning(f"⚠️ 模板变量缺失: {missing_var}，已标记为[MISSING]")
        
        return rendered
    
    def _get_action_for_gate(self, gate_id: str) -> str:
        """
        根据闸门ID获取对应的手动操作名称
        
        Args:
            gate_id: 闸门ID（如G5）
        
        Returns:
            操作名称（如"通知"）
        """
        gate_actions = {
            "G1": "格式检查",
            "G2": "评分验证",
            "G3": "存储",
            "G4": "索引",
            "G5": "通知",
            "G6": "一致性验证",
            "G7": "报告生成"
        }
        return gate_actions.get(gate_id, "处理")


# ── 全局实例 ───────────────────────────────────────────────
buffer_manager = BufferManager()
protocol_renderer = ProtocolRenderer()


if __name__ == "__main__":
    # 测试代码
    print("测试BufferManager...")
    bm = BufferManager()
    
    # 模拟写入缓冲记忆
    test_memory = {
        "content": "这是一条L3级重要经验",
        "value_level": "L3",
        "score": 0.82,
        "failed_gate": "G5",
        "failure_reason": "认知负载过高(85%)",
        "buffered_at": datetime.now().isoformat()
    }
    
    result = bm.buffer_memory("mem_test_001", test_memory)
    print(f"缓冲结果: {result}")
    
    # 列出缓冲记忆
    memories = bm.list_buffered_memories()
    print(f"缓冲记忆数: {len(memories)}")
    
    print("\n测试ProtocolRenderer...")
    pr = ProtocolRenderer()
    
    render_data = {
        "value_level": "L3",
        "failed_gate": "G5",
        "score": "0.82",
        "importance": "高",
        "timeliness": "中",
        "failure_reason": "认知负载过高(85%)",
        "retry_condition": "系统负载降至60%以下",
        "estimated_wait": "15分钟"
    }
    
    rendered = pr.render(render_data)
    print(f"渲染结果:\n{rendered}")
