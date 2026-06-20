"""
_conversation_lifetime.py — 对话寿命管理（盘古实现）

物理手段：Transformer 上下文存在 Attention 摊薄 + 偏差累积 + 位置编码退化，
超过 3 天的对话幻觉率急剧上升。盘古负责检测和警告，开发 AI 无需自行实现。

用法:
    from _conversation_lifetime import init_conversation, check_conversation_age, close_conversation
    
    # 盘古启动时
    init_conversation()
    
    # 周期检查（如每 3600 秒）
    age_hours, warning = check_conversation_age()
    if warning:
        push_alert(warning)
    
    # 对话关闭前
    close_conversation("任务摘要")
"""

import os
import time
import json
import re
from pathlib import Path
from datetime import datetime
from typing import Tuple, Optional

# ── 路径 ──────────────────────────────────────────────────────
MEMORY_DIR = Path(__file__).resolve().parent.parent  # _memory_/
BIRTH_FILE = MEMORY_DIR / "buffer" / "CONVERSATION_BIRTH.md"       # 盘古默认（兼容旧版）
BIRTHS_JSON = MEMORY_DIR / "_cache" / "conversation_births.json"   # 多对话独立存储
HANDOFF_FILE = MEMORY_DIR / "buffer" / "CONTEXT_HANDOFF.md"

# ── 常量 ──────────────────────────────────────────────────────
MAX_DAYS = 3
WARN_HOURS = 3 * 24  # 72 小时
CRITICAL_HOURS = 96  # 4 天：升级为严重警告

# ── 存储层：多对话 birth 记录（JSON 文件）────────────────────

def _load_births() -> dict:
    """加载所有对话的 birth 记录。"""
    if BIRTHS_JSON.exists():
        try:
            return json.loads(BIRTHS_JSON.read_text(encoding='utf-8'))
        except (json.JSONDecodeError, Exception):
            return {}
    return {}


def _save_births(data: dict):
    """保存所有对话的 birth 记录。"""
    BIRTHS_JSON.parent.mkdir(parents=True, exist_ok=True)
    BIRTHS_JSON.write_text(
        json.dumps(data, ensure_ascii=False, indent=2),
        encoding='utf-8'
    )


def _get_dialog_birth(dialog_id: str) -> Optional[float]:
    """获取指定对话的 birth 时间戳。不存在返回 None。"""
    data = _load_births()
    entry = data.get(dialog_id)
    if entry and "birth_ts" in entry:
        return entry["birth_ts"]
    return None


def _init_dialog_birth(dialog_id: str):
    """为指定对话创建 birth 记录（存在则跳过）。"""
    data = _load_births()
    if dialog_id in data and data[dialog_id].get("birth_ts"):
        return  # 已有记录，不覆盖
    ts = time.time()
    now_str = datetime.fromtimestamp(ts).strftime('%Y-%m-%d %H:%M:%S')
    data[dialog_id] = {
        "birth_ts": ts,
        "created": now_str,
        "pid": os.getpid(),
        "creator": "盘古 (cfa_agent.py)" if not dialog_id else f"AI挂载 ({dialog_id})"
    }
    _save_births(data)


def _migrate_old_birth_file():
    """从旧版 CONVERSATION_BIRTH.md 迁移数据到 JSON。
    仅在 JSON 不存在而 MD 存在时执行一次。
    """
    if BIRTHS_JSON.exists():
        return
    if not BIRTH_FILE.exists():
        return
    try:
        content = BIRTH_FILE.read_text(encoding='utf-8')
        birth_ts = _parse_birth_timestamp(content)
        if birth_ts is not None:
            data = {}
            data[""] = {
                "birth_ts": birth_ts,
                "created": "（从 CONVERSATION_BIRTH.md 迁移）",
                "pid": 0,
                "creator": "盘古 (cfa_agent.py)"
            }
            _save_births(data)
    except Exception:
        pass


# ── 核心函数 ──────────────────────────────────────────────────

def init_conversation(dialog_id: str = "") -> dict:
    """初始化或读取对话出生记录。
    
    每个 dialog_id 独立存储 birth_ts，互不干扰。
    - dialog_id=""：盘古默认对话
    - dialog_id="xxx"：AI 挂载的特定对话
    
    Args:
        dialog_id: 当前对话/会话的唯一标识
    
    Returns:
        {"age_hours": float, "new_conversation": bool, "warning": str|None, "dialog_id": str}
    """
    # 首次运行时从旧文件迁移
    _migrate_old_birth_file()
    
    # 如果该 dialog_id 已有记录，计算年龄
    birth_ts = _get_dialog_birth(dialog_id)
    if birth_ts is not None:
        age_hours = (time.time() - birth_ts) / 3600
        warning = _get_warning(age_hours)
        return {
            "age_hours": round(age_hours, 1),
            "new_conversation": False,
            "warning": warning,
            "dialog_id": dialog_id
        }
    
    # 无记录 → 新建
    _init_dialog_birth(dialog_id)
    return {
        "age_hours": 0.0,
        "new_conversation": True,
        "warning": None,
        "dialog_id": dialog_id
    }


def check_conversation_age(dialog_id: str = "") -> Tuple[float, Optional[str]]:
    """检查指定对话的年龄。
    
    Args:
        dialog_id: 要检查的对话ID
    
    Returns:
        (age_hours, warning_message or None)
    """
    info = init_conversation(dialog_id=dialog_id)
    return info["age_hours"], info["warning"]


def close_conversation(summary: str = "", dialog_id: str = "") -> bool:
    """关闭指定对话（记录到 MD 文件作审计用）。
    
    Args:
        summary: 对话摘要
        dialog_id: 要关闭的对话ID
    
    Returns:
        是否成功
    """
    ts = time.time()
    now_str = datetime.fromtimestamp(ts).strftime('%Y-%m-%d %H:%M:%S')
    age_hours, _ = check_conversation_age(dialog_id=dialog_id)
    
    try:
        BIRTH_FILE.parent.mkdir(parents=True, exist_ok=True)
        close_line = f"| {now_str} | 对话结束 (存活 {age_hours:.1f}h, id={dialog_id})"
        if summary:
            close_line += f" — {summary}"
        
        if BIRTH_FILE.exists():
            content = BIRTH_FILE.read_text(encoding='utf-8')
            if "## 时间线" in content:
                lines = content.split('\n')
                timeline_idx = None
                for i, line in enumerate(lines):
                    if line.strip().startswith('## 时间线'):
                        timeline_idx = i
                        break
                if timeline_idx is not None:
                    insert_pos = timeline_idx + 1
                    while insert_pos < len(lines) and not lines[insert_pos].strip().startswith('## '):
                        insert_pos += 1
                    last_table_row = timeline_idx + 1
                    for j in range(timeline_idx + 1, insert_pos):
                        if lines[j].strip().startswith('|'):
                            last_table_row = j
                    lines.insert(last_table_row + 1, close_line)
                    BIRTH_FILE.write_text('\n'.join(lines), encoding='utf-8')
                    return True
            content += f"\n{close_line}\n"
            BIRTH_FILE.write_text(content, encoding='utf-8')
        else:
            header = f"# 对话出生记录\n\n## 时间线\n| 事件 | 时间 | 说明 |\n|------|------|------|\n| 出生 | {now_str} | 对话创建 (id={dialog_id}) |\n{close_line}\n"
            BIRTH_FILE.write_text(header, encoding='utf-8')
        return True
    except Exception as e:
        print(f"[ConversationLifetime] close_conversation error: {e}")
        return False


# ── 内部函数 ──────────────────────────────────────────────────

def _parse_birth_timestamp(content: str) -> Optional[float]:
    """从旧版 MD 文件内容中解析出生时间戳。"""
    m = re.search(r'\*\*创建时间戳\*\*:\s*([\d.]+)', content)
    if m:
        return float(m.group(1))
    m = re.search(r'\*\*创建时间\*\*:\s*(\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2})', content)
    if m:
        try:
            dt = datetime.strptime(m.group(1), '%Y-%m-%d %H:%M')
            return dt.timestamp()
        except:
            pass
    return None


def _get_warning(age_hours: float) -> Optional[str]:
    """根据年龄返回警告消息。"""
    if age_hours < WARN_HOURS:
        return None
    days = age_hours / 24
    if age_hours >= CRITICAL_HOURS:
        return (
            f"⚠️⚠️ 对话已存活 {days:.1f} 天（> {CRITICAL_HOURS/24:.0f} 天），"
            f"Attention 退化严重，请立即保存进度后新建对话"
        )
    return (
        f"⚠️ 对话已存活 {days:.1f} 天（> {MAX_DAYS} 天），"
        f"建议保存进度后新建对话以降低幻觉风险"
    )


# ── 上下文移交（Hot Experience Handoff） ─────────────────────

HANDOFF_TEMPLATE = """# 上下文移交 (Context Handoff)

> 此文件记录本对话中积累但尚未正式归档的"热知识"。
> 新建对话时由 AI 读取，作为启动上下文的一部分。
> 其中部分内容会逐步沉淀到 knowledge_base/ 成为永久经验。

## 设计决策
<!-- 格式：- [x] 决定采用 X 而非 Y，原因... -->
- （本对话暂无设计决策）

## 已踩的坑
<!-- 格式：- 问题描述 → 根因 → 修复/规避方案 -->
- （本对话暂无踩坑记录）

## 未完成的探索
<!-- 格式：- 尝试过 X 但失败（失败原因），下一步建议 Y -->
- （本对话暂无未完成探索）

## 待归档经验
<!-- 需要从上述内容中提炼并归档到 knowledge_base/ 的项目 -->
- （本对话无待归档项目）

## 用户偏好/工作习惯
<!-- 观察到的用户偏好，如：喜欢先审方案再执行、关注某些特定指标 -->
- （尚未记录）
"""

HANDOFF_SECTIONS = [
    "设计决策", "已踩的坑", "未完成的探索",
    "待归档经验", "用户偏好/工作习惯"
]


def init_handoff() -> dict:
    """初始化或读取上下文移交文件。
    
    首次对话时创建模板。后续对话时返回现有内容概要。
    
    Returns:
        {"exists": bool, "sections": [已填充的章节], "fresh": bool}
    """
    HANDOFF_FILE.parent.mkdir(parents=True, exist_ok=True)
    
    if HANDOFF_FILE.exists():
        content = HANDOFF_FILE.read_text(encoding='utf-8')
        filled = []
        for sec in HANDOFF_SECTIONS:
            if sec in content:
                # 检查该章节下是否有实际内容（非默认占位）
                lines = content.split('\n')
                in_section = False
                has_content = False
                for line in lines:
                    if line.strip().startswith('## ' + sec):
                        in_section = True
                        continue
                    if in_section:
                        if line.strip().startswith('## '):
                            break
                        if line.strip() and not line.strip().startswith('<!--') and not line.strip().startswith('- （'):
                            has_content = True
                            break
                if has_content:
                    filled.append(sec)
        return {
            "exists": True,
            "sections": filled,
            "fresh": len(filled) == 0
        }
    
    # 不存在 → 创建模板
    HANDOFF_FILE.write_text(HANDOFF_TEMPLATE.strip(), encoding='utf-8')
    return {"exists": True, "sections": [], "fresh": True}


def write_handoff(section: str, content_lines: list, append: bool = True) -> bool:
    """向移交文件的指定章节写入内容。
    
    Args:
        section: 章节名（如 "已踩的坑"、"设计决策"）
        content_lines: 内容行列表，每行一个条目
        append: True=追加到章节末尾，False=替换章节全部内容
    
    Returns:
        是否成功
    """
    if section not in HANDOFF_SECTIONS:
        print(f"[Handoff] 未知章节: {section}，可选: {HANDOFF_SECTIONS}")
        return False
    
    if not HANDOFF_FILE.exists():
        init_handoff()
    
    try:
        content = HANDOFF_FILE.read_text(encoding='utf-8')
        lines = content.split('\n')
        
        # 定位章节
        sec_start = None
        sec_end = None
        for i, line in enumerate(lines):
            if line.strip().startswith('## ' + section):
                sec_start = i
                continue
            if sec_start is not None and line.strip().startswith('## '):
                sec_end = i
                break
        if sec_end is None:
            sec_end = len(lines)
        
        if sec_start is None:
            return False
        
        # 构建新内容
        formatted = []
        for cl in content_lines:
            formatted.append(f"- {cl}")
        
        if append:
            # 保留原内容，追加新内容
            # 找到章节内最后一个非空、非注释、非占位行
            last_content = sec_start
            for j in range(sec_start + 1, sec_end):
                stripped = lines[j].strip()
                if stripped and not stripped.startswith('<!--') and not stripped.startswith('- （本对话'):
                    last_content = j
            insert_pos = last_content + 1
            # 插入到原内容之后
            for idx, f_line in enumerate(formatted):
                lines.insert(insert_pos + idx, f_line)
        else:
            # 替换：清空章节内容，只保留标题行
            # 找到占位行位置
            placeholder_pos = None
            for j in range(sec_start + 1, sec_end):
                if lines[j].strip().startswith('- （本对话'):
                    placeholder_pos = j
                    break
            if placeholder_pos is not None:
                # 删除占位行
                lines.pop(placeholder_pos)
                sec_end -= 1
            # 删除旧内容行（到 sec_end）
            while sec_start + 1 < len(lines) and sec_start + 1 < sec_end:
                if lines[sec_start + 1].strip().startswith('- ') or lines[sec_start + 1].strip() == '':
                    lines.pop(sec_start + 1)
                    sec_end -= 1
                else:
                    break
            # 插入新内容
            for idx, f_line in enumerate(formatted):
                lines.insert(sec_start + 1 + idx, f_line)
        
        HANDOFF_FILE.write_text('\n'.join(lines), encoding='utf-8')
        return True
    except Exception as e:
        print(f"[Handoff] write error: {e}")
        return False


def get_handoff_summary() -> dict:
    """返回移交文件概要（供 API / 启动时注入用）。
    
    Returns:
        {"exists": bool, "summary": str, "sections": [str], "full_path": str}
    """
    if not HANDOFF_FILE.exists():
        init_handoff()
        return {"exists": False, "summary": "", "sections": [], "full_path": str(HANDOFF_FILE)}
    
    content = HANDOFF_FILE.read_text(encoding='utf-8')
    lines = content.split('\n')
    
    summary = ""
    filled = []
    current_section = None
    for line in lines:
        stripped = line.strip()
        for sec in HANDOFF_SECTIONS:
            if stripped.startswith('## ' + sec):
                current_section = sec
                # 检查该章节是否有实质内容
                break
        # 收集非占位内容
        if current_section and stripped.startswith('- ') and not stripped.startswith('- （本对话') and not stripped.startswith('- （尚未'):
            if current_section not in filled:
                filled.append(current_section)
                summary += f"\n  [{current_section}]:\n"
            summary += f"    {stripped[2:]}\n"
    
    return {
        "exists": True,
        "summary": summary.strip(),
        "sections": filled,
        "full_path": str(HANDOFF_FILE)
    }


# ── API 辅助 ──────────────────────────────────────────────────

def get_conversation_status(dialog_id: str = "") -> dict:
    """返回指定对话的寿命状态（供 API 调用）。
    
    每个 dialog_id 独立计算年龄，互不干扰。
    
    Args:
        dialog_id: 要查询的对话ID。空字符串 = 盘古默认对话。
    
    Returns:
        包含 dialog_id 及其寿命的字典
    """
    age_hours, warning = check_conversation_age(dialog_id=dialog_id)
    days = age_hours / 24
    handoff = get_handoff_summary()
    return {
        "dialog_id": dialog_id,
        "age_hours": age_hours,
        "age_days": round(days, 1),
        "warning": warning,
        "expired": age_hours >= WARN_HOURS,
        "critical": age_hours >= CRITICAL_HOURS,
        "storage": str(BIRTHS_JSON),
        "handoff": {
            "exists": handoff["exists"],
            "sections": handoff["sections"],
            "has_content": len(handoff["sections"]) > 0
        }
    }
