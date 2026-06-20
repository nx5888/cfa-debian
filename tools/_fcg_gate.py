#!/usr/bin/env python3
# encoding: utf-8
"""
_fcg_gate.py — FCG 双通道准入闸门（共享模块）
=============================================
FCG 循环的事前闸门实现，供所有写路径统一调用。
四阶段：Fix（千问清洗）→ Consolidate（四维评分+三级分类）→ Generalize（关联更新）→ Document（DEVELOP.md 变更日志）

用法:
  from _fcg_gate import fcg_fix, fcg_consolidate, fcg_generalize, classify_rules

  text = "原始日志..."
  fixed = fcg_fix(text)               # Fix: 千问提炼
  target, formatted, score, level = fcg_consolidate(fixed)  # Consolidate: 四维评分+三级分类
  if level == 'L1':
      append_to(target, formatted)
      fcg_generalize(fixed, target, level)   # Generalize + Document: 热缓存+索引+开发文档
"""

import json, os, sys, re, datetime, hashlib
from pathlib import Path

# 安全违规日志（负反馈机制）
_VIOLATION_LOG = Path(__file__).parent.parent / "_cache" / "gate_violations.json"

def log_violation(agent_id: str, action: str, details: str):
    """记录AI安全违规事件（负反馈）"""
    os.makedirs(_VIOLATION_LOG.parent, exist_ok=True)
    
    # 加载现有日志
    violations = []
    if _VIOLATION_LOG.exists():
        try:
            with open(_VIOLATION_LOG, 'r', encoding='utf-8') as f:
                violations = json.load(f)
        except:
            pass
    
    # 添加新违规
    violations.append({
        "timestamp": datetime.datetime.now().isoformat(),
        "agent_id": agent_id,
        "action": action,
        "details": details,
        "severity": "high"
    })
    
    # 只保疙最近100条
    violations = violations[-100:]
    
    with open(_VIOLATION_LOG, 'w', encoding='utf-8') as f:
        json.dump(violations, f, ensure_ascii=False, indent=2)
    
    print(f"[SECURITY] 违规记录: {action} - {details}")

# 导入许可证强制执行器
try:
    from _license_enforcer import get_enforcer
    LICENSE_AVAILABLE = True
except ImportError:
    LICENSE_AVAILABLE = False

_self_dir = Path(__file__).resolve().parent
_memory_dir = _self_dir.parent
_cache_dir = _memory_dir / '_cache'
_hot_cache = _cache_dir / 'HOT_CACHE.md'
_dark_knowledge = _memory_dir / 'DARK_KNOWLEDGE.md'
_develop_file = _memory_dir / 'DEVELOP.md'  # Document 阶段目标

# CFA 自身升级检测标记（触发 DEVELOP.md 自动更新）
_CFA_UPGRADE_MARKERS = [
    # 工具模块名
    '_importance_scorer', '_fcg_gate', '_auto_index', 'hot_cache_manager',
    '_update_develop', '_gate_checker', '_gate_report', '_sync_tasks',
    '_license_enforcer', '_license_checker', '_vector_access', '_memory_obfuscation',
    '_anti_tamper', '_predictive_maintenance', '_self_healing', '_trend_analyzer',
    '_auto_verify',
    # CFA 存储体系
    'DARK_KNOWLEDGE', 'IMPORTANT_CHANGES',
    '四维评分', '三级分类', '三级存储', '预热增强',
    'FCG 循环', 'FCG闸门', '自动记忆', '主动遗忘',
    '预测性记忆', '元认知层', '涟漪检索',
    # 授权验证体系
    '授权验证', '防绕过', '许可证', 'license', 'enforcer',
    '硬件指纹', 'Ed25519', '验签', '篡改检测',
    # AI能动性
    '能动性', '主动行为', '工具选择', 'P0-P4', '一票升L1',
    'L1阈值', '强标记', '决策影响力',
    # 升级动作+CFA上下文的组合标记
    '新建', '新增', '重构', '升级', '改造', '集成',
    'Phase 1', 'Phase 2', 'Phase 3',
]
_CFA_CHANGELOG_INSERTED = set()  # 会话级去重，避免重复写入相同条目

# ── 四维评分（懒加载）──
_SCORER = None

def _get_scorer():
    global _SCORER
    if _SCORER is None:
        sys.path.insert(0, str(_self_dir))
        from _importance_scorer import ImportanceScorer
        _SCORER = ImportanceScorer()
    return _SCORER

# ── 多主机 fallback（同 _qapi_config.py 配置）──
from _qapi_config import validate_response
_API_HOST = os.environ.get("QWEN_API_HOST", "10.0.0.11")
_API_PORT = os.environ.get("QWEN_API_PORT", "8080")
_API_KEY = os.environ.get("QWEN_API_KEY", "sk-QpaJZdctziX4dRI7hndzrSH11zgwfjX0tuvIzTDs2hGocmO3")
_FALLBACK = os.environ.get("QWEN_FALLBACK_HOSTS", "")

ALL_HOSTS = [(_API_HOST, _API_PORT, _API_KEY)]
for entry in _FALLBACK.split(","):
    parts = entry.strip().split(":")
    if len(parts) == 3:
        ALL_HOSTS.append((parts[0], parts[1], ":".join(parts[2:])))

MODEL_CHAIN = ["Qwen3.7-Max", "deepseek-v4-pro", "deepseek-v4-flash", "Kimi-K2.6"]


def _call_qwen(messages, temperature=0.3, timeout=30):
    """多主机 fallback 调用，返回 (True, text) 或 (False, 错误信息)"""
    from urllib.request import Request, urlopen
    for host, port, key in ALL_HOSTS:
        for model in MODEL_CHAIN:
            url = f"http://{host}:{port}/v1/chat/completions"
            body = json.dumps({
                "model": model,
                "messages": messages,
                "max_tokens": 1024,
                "temperature": temperature,
            }, ensure_ascii=False).encode('utf-8')
            req = Request(url, data=body, headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {key}",
            })
            try:
                resp = urlopen(req, timeout=timeout)
                data = json.loads(resp.read().decode('utf-8'))
                text = data['choices'][0]['message']['content'].strip()
                if not validate_response(text):
                    continue
                return True, text
            except Exception:
                continue
    return False, "全部 API 端点不可用"


def _now():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


# ══════════════════════════════════════════════════════════════════════
# 阶段 1: Fix — 千问清洗（通道 A 专用）
# ══════════════════════════════════════════════════════════════════════

def _fix_rules(raw_text: str) -> str:
    """纯规则清洗：千问不可达时的离线备份，基于启发式规则提炼文本。

    规则（按优先级）：
    1. 提取含强标记的行（根因/修复/结论/决策/架构等）
    2. 剔除试探性行（以 尝试/测试/感觉/应该 开头）
    3. 去重 + 去噪音行（纯时间戳、纯标点、超短行）
    4. 无法提炼时返回原文的去噪版本
    """
    lines = raw_text.strip().split('\n')
    strong_markers = ['根因', '修复', '结论', '决策', '架构', '教训', '[有效]',
                      '方案', '原因', '改为', '修改', '解决', '配置', '命令',
                      '不可', '禁用', '禁止', '必须', '注意', '警告', '铁律']
    noise_starts = ['尝试', '测试', '感觉', '应该', '可能', '也许', '试试',
                    '或者', '要不', '不然']
    result = []
    seen = set()

    for line in lines:
        line = line.strip()
        if not line or len(line) < 6:
            continue
        # 跳过纯时间戳/纯标点行
        if re.match(r'^[\d\-:\.\s]{4,}$', line) or re.match(r'^[\.\-\*#\s]{3,}$', line):
            continue
        # 跳过试探性行
        if any(line.startswith(prefix) for prefix in noise_starts):
            continue
        # 含强标记 → 优先收录
        if any(m in line for m in strong_markers):
            norm = line.strip().rstrip('.,;')
            if norm and norm not in seen:
                result.append(norm)
                seen.add(norm)
            continue
        # 普通行：去重后按长度和质量决定
        if line not in seen and len(line) >= 8:
            # 含技术名词加分
            if re.search(r'(API|端口|进程|数据|接口|服务|配置|版本|依赖|模块|函数|错误|失败|报错)', line):
                result.append(line)
                seen.add(line)

    if result:
        return ' '.join(result[:5])  # 最多取 5 条关键行
    # 无法提炼：返回去噪原文
    cleaned = re.sub(r'\s+', ' ', raw_text).strip()
    return cleaned[:500]


def fcg_fix(raw_text: str, is_blind: bool = False) -> str:
    """使用千问清洗/提炼原始文本，移除失败的尝试、噪音，只保留有效信息。

    is_blind=True 时跳过 AI 调用，仅做基础去噪（通道 B 盲写）。
    当千问不可达时降级到 _fix_rules() 纯规则清洗（不再是原样返回）。
    """
    if len(raw_text.strip()) < 10:
        return raw_text.strip()

    if is_blind:
        return _fix_rules(raw_text)

    prompt = (
        "你是一个知识提炼助手。以下是一段操作日志或笔记。\n"
        "请执行：\n"
        "1. 剔除所有失败的尝试、试探性操作\n"
        "2. 只保留最终成功的步骤和确定性的结论\n"
        "3. 如有根因分析，保留根因\n"
        "4. 将信息压缩为1-3句简洁的中文陈述，使用技术性表述\n"
        "如果原文已经是精炼的知识条目（如 'xx：做了xx'），直接返回原文。\n"
        "\n原文：\n" + raw_text[:2000]
    )
    ok, result = _call_qwen([{"role": "user", "content": prompt}], temperature=0.2)
    if ok and result:
        cleaned = result.strip().strip('"\'')
        if len(cleaned) >= 5:
            return cleaned
    # 千问不可达 → 降级到纯规则清洗
    return _fix_rules(raw_text)


# ══════════════════════════════════════════════════════════════════════
# 阶段 2: Consolidate — 四维评分 + 三级分类
# ══════════════════════════════════════════════════════════════════════

# 规则表：(关键词列表, 目标文件, 基础分, 格式器) — L1 专用
_CON_RULES = [
    (['根因', '修复', 'Bug', '教训', '决策', '架构', '重构', '方案', '结论', '[有效]', '✅'],
     'MEMORY.md', 0.8,
     lambda t: f'- {t.strip()}  [有效]'),
    (['配置', '命令', '构建', '打包', '路径', '端口', '安装', '部署'],
     'CHEATSHEET.md', 0.6,
     lambda t: f'- {t.strip()}'),
    (['偏好', '习惯', '背景', '画像', '喜欢', '不喜欢', '评价'],
     'PROFILE.md', 0.6,
     lambda t: f'- {t.strip()}'),
    (['规则', '流程', '纪律', '协议', '铁律', '闸门', '强制'],
     'AGENTS.md', 0.6,
     lambda t: f'- {t.strip()}'),
]


def _format_hot_cache(text: str) -> str:
    """格式化 L2 上下文缓存条目（HOT_CACHE.md 表格行）"""
    now = _now()
    snippet = text.strip()[:80].replace('\n', ' ')
    return f'| {now[:10]} | {snippet} | L2 |'


def _format_dark_knowledge(text: str) -> str:
    """格式化 L3 暗知识条目（DARK_KNOWLEDGE.md）"""
    now = _now()
    return f'- [{now[:10]}] {text.strip()}'


def classify_rules(text: str):
    """规则引擎分类，返回 (target, formatted, score) 或 None"""
    for keywords, target, base_score, formatter in _CON_RULES:
        for kw in keywords:
            if kw in text:
                return target, formatter(text), base_score
    return None


def fcg_consolidate(text: str, use_4d_score: bool = True):
    """FCG 巩固阶段：四维评分 + 三级分类。
    
    使用 _importance_scorer.py 的四维评分模型评估文本重要性。
    
    返回 (target_file, formatted_line, score, level)
    - target_file = None 表示质量不足，不应写入长期记忆
    - level: L1(核心知识) / L2(上下文缓存) / L3(暗知识) / DISCARD(丢弃)
    - use_4d_score=False 时回退到旧版启发式评分（兼容）
    """
    # 许可证检查(防绕过)
    if LICENSE_AVAILABLE:
        try:
            enforcer = get_enforcer()
            if not enforcer.enforce_before_action("fcg"):
                return None, None, 0.0, "DISCARD"
        except Exception:
            pass  # 降级:允许执行
    
    text = text.strip()
    if not text or len(text) < 5:
        return None, None, 0.0, "DISCARD"

    # ── 四维评分（默认启用）──
    if use_4d_score:
        scorer = _get_scorer()
        
        # 使用带边界分数处理的评分（DeepSeek审阅反馈实施）
        if hasattr(scorer, 'score_with_boundary'):
            result = scorer.score_with_boundary(text)
        else:
            result = scorer.score(text)
        
        total_score = result["total"]
        level = result["level"]

        # 边界分数二次评估（L3低分区 → 可能升到L2）
        if result.get("is_boundary") and result.get("anomaly_bonuses"):
            # 有异常模式加分，使用潜在评分
            potential_score = result.get("potential_score", total_score)
            potential_level = result.get("potential_level", level)
            
            # 记录到日志
            bonuses = result.get("anomaly_bonuses", {})
            bonus_desc = ", ".join([f"{k}(+{v})" for k, v in bonuses.items()])
            print(f"[FCG边界分数] {total_score:.2f}({level}) → {potential_score:.2f}({potential_level}) | {bonus_desc}")
            
            # 使用潜在评分和等级
            total_score = potential_score
            level = potential_level

        if level == "DISCARD":
            return None, None, total_score, "DISCARD"

        if level == "L3":
            # 暗知识 → DARK_KNOWLEDGE.md，不触发索引
            formatted = _format_dark_knowledge(text)
            return str(_dark_knowledge), formatted, total_score, "L3"

        if level == "L2":
            # 上下文缓存 → HOT_CACHE.md，不触发索引
            formatted = _format_hot_cache(text)
            return str(_hot_cache), formatted, total_score, "L2"

        # L1 → 按规则匹配目标文件
        rule_result = classify_rules(text)
        if rule_result:
            target, formatted, _ = rule_result
            return target, formatted, total_score, "L1"
        return 'MEMORY.md', f'- {text}  [自动收录]', total_score, "L1"

    # ── 回退：旧版启发式评分 ──
    rule_result = classify_rules(text)
    if rule_result:
        target, formatted, base_score = rule_result
        heuristic = _score_heuristic(text)
        score = max(base_score, min(1.0, (base_score + heuristic) / 2))
        level = "L1" if score >= 0.6 else "L2"
        return target, formatted, round(score, 2), level

    score = _score_heuristic(text)
    if score >= 0.6:
        return 'MEMORY.md', f'- {text}  [自动收录]', score, "L1"
    elif score >= 0.4:
        return 'CHEATSHEET.md', f'- {text}', score, "L2"
    else:
        return None, None, score, "DISCARD"


def _score_heuristic(text: str) -> float:
    """兼容旧版：基于文本特征的质量启发式评分 0.0-1.0"""
    score = 0.3  # 基础分
    markers_high = ['根因', '修复', '教训', '决策', '结论', '架构', '[有效]', '✅']
    markers_mid = ['配置', '命令', '模式', '协议', '流程', '策略']
    for m in markers_high:
        if m in text:
            score += 0.15
            break
    for m in markers_mid:
        if m in text:
            score += 0.1
            break
    if 20 <= len(text) <= 500:
        score += 0.1
    elif len(text) < 10:
        score -= 0.2
    tech_patterns = r'(API|HTTP|端口|进程|数据|接口|服务|配置|版本|依赖|模块|函数|类|方法|文件)'
    if re.search(tech_patterns, text):
        score += 0.1
    noise_patterns = [r'^测试[了]?', r'^尝试', r'应该可以[了]?$', r'^感觉']
    for p in noise_patterns:
        if re.match(p, text):
            score -= 0.2
    return max(0.0, min(1.0, score))


# ══════════════════════════════════════════════════════════════════════
# 阶段 3: Generalize — 关联更新
# ══════════════════════════════════════════════════════════════════════

# ── 3.5: Document — DEVELOP.md 自动更新 ──

def _is_cfa_upgrade(text: str, keywords: list) -> bool:
    """检测是否为 CFA 自身功能升级（需触发 DEVELOP.md 变更日志）"""
    combined = f"{' '.join(keywords)} {text}"
    matches = [m for m in _CFA_UPGRADE_MARKERS if m in combined]
    return len(matches) >= 2  # 至少命中 2 个标记才触发，降低误报


def _try_append_develop_changelog(entry_text: str, keywords: list) -> bool:
    """Document 步骤：若条目为 CFA 自身升级，追加到 DEVELOP.md 变更日志。
    
    支持两种格式:
    1. 表格格式: | 日期 | 内容 |
    2. 列表格式: ### 日期 - 标题\n- 详情
    """
    if not _is_cfa_upgrade(entry_text, keywords):
        return False

    # 去重：同一内容不重复写入
    dedup_key = entry_text.strip()[:80]
    if dedup_key in _CFA_CHANGELOG_INSERTED:
        return False
    _CFA_CHANGELOG_INSERTED.add(dedup_key)

    if not _develop_file.exists():
        return False

    now = datetime.datetime.now().strftime('%Y-%m-%d %H:%M')
    snippet = entry_text.strip()[:100].replace('\n', ' ')
    
    # 提取关键词用于分类
    kw_str = '/'.join(keywords[:3])
    
    # 判断使用哪种格式
    content = _develop_file.read_text(encoding='utf-8')
    
    # 检测是否为列表格式(包含 ### 日期 模式)
    if '### 2026-' in content or '### 2025-' in content:
        # 列表格式: 插入新的 ### 条目
        new_entry = f"""
### {now} - ✨ [自动] CFA自身升级: {kw_str}
- **类型**: enhancement
- **时间**: {now}
- **详情**: [自动] {snippet}
- **影响范围**: 待评估
- **状态**: [已完成]

"""
        # 找第一个 ### 条目前插入
        first_entry_pos = content.find('### 202')
        if first_entry_pos < 0:
            # 找 ## 变更后插入
            for marker in ['## 变更记录', '## 更新历史', '## Change Log']:
                pos = content.find(marker)
                if pos >= 0:
                    first_entry_pos = pos + len(marker)
                    break
        
        if first_entry_pos >= 0:
            new_content = content[:first_entry_pos] + new_entry + content[first_entry_pos:]
            _develop_file.write_text(new_content, encoding='utf-8')
            return True
    else:
        # 表格格式: 原有逻辑
        new_row = f'| {now.split()[0]} | **{snippet}** |\n'
        
        try:
            # 找变更历史表格的末尾
            changelog_marker = '## 附录：变更历史'
            pos = content.find(changelog_marker)
            if pos < 0:
                for alt in ['## 变更记录', '## 更新历史', '## Change Log']:
                    pos = content.find(alt)
                    if pos >= 0:
                        break
            if pos < 0:
                return False

            rest = content[pos:]
            # 找表格最后一行的末尾
            last_table_line = rest.rfind('\n| ')
            if last_table_line < 0:
                return False

            # 跳到最后一行的行尾
            end_of_last_row = rest.find('\n', last_table_line + 1)
            if end_of_last_row < 0:
                end_of_last_row = len(rest)

            # 跳过后面的空行，直到遇到 --- 或 ## 或文件末尾
            walk = end_of_last_row
            while walk < len(rest) and rest[walk:walk+1] in ('\n', '\r'):
                walk += 1
            next_hr = rest.find('\n---', walk - 1)
            next_heading = rest.find('\n## ', walk - 1)
            if next_hr >= 0:
                insert_pos = pos + next_hr + 1
            elif next_heading >= 0:
                insert_pos = pos + next_heading + 1
            else:
                insert_pos = len(content)

            new_content = content[:insert_pos] + new_row + content[insert_pos:]
            _develop_file.write_text(new_content, encoding='utf-8')
            return True
        except Exception:
            return False
    
    return False


def _extract_keywords(text: str, max_kw: int = 3):
    """从文本中提取关键词（简单抽取：找到最有信息量的词）"""
    # 剔除常见停用词
    stopwords = {'的', '了', '在', '是', '我', '有', '和', '就', '不', '人', '都', '一',
                 '一个', '上', '也', '很', '到', '说', '要', '去', '你', '会', '着',
                 '没有', '看', '好', '自己', '这', '他', '她', '它', '们', '那', '些',
                 '为', '所以', '因为', '但是', '如果', '这个', '那个', '什么', '怎么',
                 '如何', '做', '可以', '需要', '应该', '可能', '已经', '通过', '进行'}
    # 用非中文字符分割技术词
    tech_terms = re.findall(r'[A-Za-z][A-Za-z0-9._-]{1,}', text)
    # 找到中文有意义的2字词
    cjk_terms = re.findall(r'[\u4e00-\u9fff]{2,4}', text)
    all_terms = tech_terms + cjk_terms
    filtered = [t for t in all_terms if t.lower() not in stopwords and len(t) >= 2]
    # 去重并返回前 max_kw 个
    seen = set()
    unique = []
    for t in filtered:
        if t not in seen:
            seen.add(t)
            unique.append(t)
    return unique[:max_kw]


def fcg_generalize(entry_text: str, source_file: str = 'MEMORY.md', level: str = 'L1'):
    """FCG 泛化阶段：更新 HOT_CACHE + 触发关联索引同步。
    
    仅 L1 核心知识触发索引同步；
    L2/L3 只存入对应文件，不触发索引（避免噪音）。
    Document 步骤与分级无关：只要匹配 CFA 升级标记就记录变更日志。
    """
    if not entry_text or len(entry_text.strip()) < 10:
        return

    keywords = _extract_keywords(entry_text)

    # Document 步骤：检测 CFA 自身升级标记，追加 DEVELOP.md 变更日志（独立于级别）
    if keywords:
        _try_append_develop_changelog(entry_text, keywords)

    # L2/L3 仅存入文件，不触发索引
    if level in ('L2', 'L3'):
        return

    if not keywords:
        return

    kw_str = '/'.join(keywords)
    entry_snippet = entry_text.strip()[:60].replace('\n', ' ')

    # 更新 HOT_CACHE.md 决策速查表
    if _hot_cache.exists():
        content = _hot_cache.read_text(encoding='utf-8')
        new_row = f'\n| {kw_str} | {entry_snippet} |'
        # 找最后一个 `| 决策 | 结论 |` 的表格行
        table_section = content.find('| 决策 | 结论 |')
        if table_section >= 0:
            rest = content[table_section:]
            end_of_table = rest.find('\n\n')
            if end_of_table < 0:
                end_of_table = len(rest)
            actual_pos = table_section + end_of_table
            content = content[:actual_pos] + new_row + content[actual_pos:]
        else:
            content += f'\n\n| 关键词 | 结论 |\n|------|------|\n| {kw_str} | {entry_snippet} |\n'
        _hot_cache.write_text(content, encoding='utf-8')

    # 触发关联索引同步（仅 L1）
    _sync_script = _self_dir / '_auto_index.py'
    if _sync_script.exists():
        try:
            import subprocess
            subprocess.Popen(
                [sys.executable, str(_sync_script), '--sync'],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
            )
        except Exception:
            pass

    # Document 步骤：检测 CFA 自身升级 → 自动追加 DEVELOP.md 变更日志
    _try_append_develop_changelog(entry_text, keywords)


# ══════════════════════════════════════════════════════════════════════
# CLI 入口（单条测试）
# ══════════════════════════════════════════════════════════════════════

def _cli():
    # 记录运行时间到元监控
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from _meta_monitor import record_run
        record_run("fcg_gate")
    except Exception:
        pass  # 元监控未初始化时忽略
    
    import argparse
    parser = argparse.ArgumentParser(description='FCG 双通道准入闸门 — 单条测试')
    parser.add_argument('text', nargs='?', help='要处理的文本')
    parser.add_argument('--fix', action='store_true', help='仅执行 Fix 阶段')
    parser.add_argument('--consolidate', action='store_true', help='仅执行 Consolidate 阶段')
    parser.add_argument('--generalize', action='store_true', help='仅执行 Generalize 阶段')
    parser.add_argument('--all', action='store_true', help='全流程执行')
    parser.add_argument('--auto', action='store_true', help='自动巡检：检查 FCG 系统健康')
    args = parser.parse_args()

    if args.auto:
        # 自动巡检模式：检查 FCG 系统健康
        print("=== FCG 闸门系统自动巡检 ===")
        
        # 1. 核心模块可导入性
        modules_ok = True
        for mod_name in ['_importance_scorer']:
            try:
                __import__(mod_name)
                print(f"✅ 模块可导入: {mod_name}")
            except ImportError as e:
                print(f"❌ 模块导入失败: {mod_name} - {e}")
                modules_ok = False
        
        # 2. 关键文件检查
        for fpath, desc in [
            (_hot_cache, 'HOT_CACHE 热缓存'),
            (_dark_knowledge, 'DARK_KNOWLEDGE 暗知识'),
            (_develop_file, 'DEVELOP.md 开发文档'),
        ]:
            if fpath.exists():
                size = fpath.stat().st_size
                print(f"✅ {desc}: {size} bytes")
            else:
                print(f"⚠️ {desc}: 不存在 ({fpath})")
        
        # 3. API 可达性（快速检测，不阻塞）
        api_ok = False
        try:
            from urllib.request import Request, urlopen
            for host, port, key in ALL_HOSTS[:1]:  # 只测主节点
                url = f"http://{host}:{port}/v1/models"
                req = Request(url, headers={"Authorization": f"Bearer {key}"})
                resp = urlopen(req, timeout=5)
                if resp.status == 200:
                    api_ok = True
                    print(f"✅ API 可达: {host}:{port}")
        except Exception as e:
            print(f"⚠️ API 不可达: {e}")
        
        # 4. 汇总
        if modules_ok and api_ok:
            print("\n✅ FCG 系统健康")
        elif modules_ok:
            print("\n⚠️ FCG 模块正常，API 不可达（离线模式可用）")
        else:
            print("\n❌ FCG 系统异常，需要检查")
        return 0

    if not args.text:
        text = sys.stdin.read().strip()
    else:
        text = args.text

    if not text:
        print("请提供文本")
        return 1

    do_fix = args.fix or args.all or not (args.consolidate or args.generalize)
    do_con = args.consolidate or args.all or not (args.fix or args.generalize)
    do_gen = args.generalize or args.all

    if do_fix:
        fixed = fcg_fix(text)
        print(f"=== Fix ===")
        print(f"输入: {text[:100]}...")
        print(f"输出: {fixed[:200]}")
        print()

    current = text
    if do_con:
        target, formatted, score, level = fcg_consolidate(current)
        print(f"=== Consolidate ===")
        print(f"目标: {target}")
        print(f"格式化: {formatted}")
        print(f"四维分: {score}")
        print(f"级别: {level}")
        print()

    if do_gen and target and score >= 0.4:
        level = level if 'level' in dir() else 'L1'
        fcg_generalize(current, target, level=level)
        print("=== Generalize ===")
        if level in ('L2', 'L3'):
            print(f"{level} 条目已存入 {target}（不触发索引）")
        else:
            print("HOT_CACHE.md 已更新 + 索引同步已触发")
        print()

    return 0


if __name__ == '__main__':
    sys.exit(_cli())
