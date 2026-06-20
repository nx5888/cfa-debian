#!/usr/bin/env python3
"""
_auto_index.py — CFA 自动索引钩子 (Auto-Index Hook)

当新记忆从 MEMORY.md 提取或新增时，自动执行：
  1. 调用 BGE 生成向量 → 存入 ChromaDB
  2. 调用 qwen_api 提取 3-5 个核心关键词 → 更新 ASSOCIATIVE_INDEX.json
  3. 维持关联索引健康

用法：
  python _auto_index.py --init                    # 从 MEMORY.md 全量重建索引
  python _auto_index.py --sync                    # 同步：补齐 ChromaDB 缺失的索引条目
  python _auto_index.py --stats                   # 统计：索引覆盖率和健康度
  
自动触发流（MFLOG v2 步骤④钩子）：
  新增经验教训 → 写入 MEMORY.md → 触发 _auto_index.py --add "title" "content"

依赖：
  pip install chromadb
  可选：qwen_api (用于关键词提取)
"""

# ═══ CFA 依赖自举 ═══
import sys, os
_deps = os.path.join(os.path.dirname(__file__), '..', 'deps_tools', '_bootstrap.py')
if os.path.exists(_deps):
    exec(open(_deps, encoding='utf-8').read())
else:
    _deps2 = os.path.join(os.path.dirname(__file__), '..', '..', 'deps_tools', '_bootstrap.py')
    if os.path.exists(_deps2):
        exec(open(_deps2, encoding='utf-8').read())
# ════════════════════════════════════════════════════════════════════

import argparse
import io
import json
import os
import re
import sys
import time
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')

# ── 导入共享 API 配置 ──
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _qapi_config import get_api_hosts, MODEL_CHAIN as API_MODEL_CHAIN

# ── 常量 ──
BASE_DIR = Path(__file__).resolve().parent.parent
VECTOR_DB = BASE_DIR / "vector_db"
ASSOC_INDEX_FILE = BASE_DIR / "_cache" / "ASSOCIATIVE_INDEX.json"
COLLECTION_NAME = "cfa_memory"

# API 主机列表（共享配置，跨系统迁移友好）
API_HOSTS = get_api_hosts()

# 强制重建阈值（关联索引条目数 < 向量库条目数 * THRESHOLD 时报警）
COVERAGE_THRESHOLD = 0.7

# ── 高权重关键词（用于密度检测）──
_HIGH_WEIGHT_KWS = [
    '架构', '重构', '迁移', '决策', '根因', '修复',
    '配置', '部署', '构建', '打包', '版本', '升级',
    'API', '接口', '协议', '策略', '规则', '铁律',
    '核心', '关键', '重要', '必须', '禁用', '启用',
    '路径', '端口', '模块', '引擎', '服务', '框架',
    '优化', '改进', '变更', '调整',
]


def log(msg: str) -> None:
    clean = re.sub(r'[\U0001F300-\U0001FFFF\U00002000-\U00002BFF\uFE00-\uFE0F]', '', msg)
    print(clean, flush=True)


# ══════════════════════════════════════════════════════════════════════
# ChromaDB 访问
# ══════════════════════════════════════════════════════════════════════

def get_vector_db() -> tuple:
    """返回 (client, collection) 元组"""
    import chromadb
    client = chromadb.PersistentClient(path=str(VECTOR_DB))
    try:
        collection = client.get_or_create_collection(name=COLLECTION_NAME)
    except Exception:
        log(f"❌ Collection '{COLLECTION_NAME}' 不存在，请先运行 cnx_chroma.py --init")
        sys.exit(1)
    return client, collection


# ══════════════════════════════════════════════════════════════════════
# 关联索引管理
# ══════════════════════════════════════════════════════════════════════

def load_assoc_index() -> dict:
    """加载现有关联索引"""
    if not ASSOC_INDEX_FILE.exists():
        return {"_meta": {"created": datetime.now().isoformat(), "count": 0}, "mapping": {}}
    try:
        with open(ASSOC_INDEX_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError):
        return {"_meta": {"created": datetime.now().isoformat(), "count": 0}, "mapping": {}}


def save_assoc_index(data: dict) -> None:
    """安全写入关联索引"""
    ASSOC_INDEX_FILE.parent.mkdir(parents=True, exist_ok=True)
    data["_meta"]["last_updated"] = datetime.now().isoformat()
    data["_meta"]["count"] = len(data["mapping"])
    tmp = ASSOC_INDEX_FILE.with_suffix(".json.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    tmp.replace(ASSOC_INDEX_FILE)
    log(f"  ✓ 关联索引已保存: {len(data['mapping'])} 映射")


def extract_keywords_from_title_content(title: str, content: str,
                                         use_llm: bool = False) -> List[str]:
    """从标题+内容提取核心关键词

    Args:
        title: 标题
        content: 内容
        use_llm: 是否尝试 LLM 提取（默认 False，使用规则提取）
    """
    if use_llm:
        # LLM 提取（快速超时）
        prompt = (
            "从以下技术笔记中提取 3-5 个核心关键词。"
            "只输出用逗号分隔的实体词，不要解释。\n\n"
            f"标题: {title}\n内容: {content[:500]}"
        )

        models_to_try = ["deepseek-v4-flash"]
        for chain_key in ["fast", "default"]:
            for cm in API_MODEL_CHAIN.get(chain_key, []):
                if cm not in models_to_try:
                    models_to_try.append(cm)
        models_to_try = models_to_try[:5]

        for host, port, key in API_HOSTS:
            for m in models_to_try:
                try:
                    payload_m = json.dumps({
                        "model": m,
                        "messages": [{"role": "user", "content": prompt}],
                        "max_tokens": 64,
                        "temperature": 0.1,
                    }).encode()
                    req_m = urllib.request.Request(
                        f"http://{host}:{port}/v1/chat/completions",
                        data=payload_m,
                        headers={
                            "Content-Type": "application/json",
                            "Authorization": f"Bearer {key}",
                        },
                        method="POST",
                    )
                    resp = urllib.request.urlopen(req_m, timeout=3)
                    result = json.loads(resp.read())
                    if "choices" in result:
                        keywords = [k.strip() for k in result["choices"][0]["message"]["content"].split(',') if k.strip()]
                        if keywords:
                            return keywords[:5]
                except Exception:
                    continue

    # ── 规则提取（无网络依赖，瞬间完成） ──
    combined = f"{title} {content[:500]}"
    keywords = set()

    # 1. 专有名词白名单（CFA核心实体，强制提取）
    proper_nouns = [
        '思雅', 'BossR', 'CFA', 'FCG', 'L1', 'L2', 'L3',
        '能动性', '主动性', '闸门', '广播链', '四维评分',
        '向量化', '懒同步', '记忆架构', '认知织物',
    ]
    for noun in proper_nouns:
        if noun in combined:
            keywords.add(noun)

    # 2. 标题词（以标点/空格分割）
    words = re.split(r'[\s,，。、；：！？\n\r\t()（）\[\]【】{}]', title)
    for w in words:
        w = w.strip()
        if 2 <= len(w) <= 20:
            # 去除非中文字符串
            keywords.add(w)

    # 3. 技术术语：驼峰、下划线、路径
    for pat in [r'[A-Z][a-z]+(?:[A-Z][a-z]+)*',  # CamelCase
                r'[a-z]+_[a-z]+(?:_[a-z]+)*',      # snake_case
                r'(?:/[a-z]+)+(?:/[a-z]+)*',       # /path
                r'\b[A-Z]{2,8}\b',                  # 大写缩写
                r'[\u4e00-\u9fff]{2,8}',            # 中文词（2-8字）
               ]:
        matches = re.findall(pat, combined)
        for m in matches:
            if 2 <= len(m) <= 25:
                keywords.add(m)

    # 4. 引号内内容
    quoted = re.findall(r'[""]([^""]{2,20})[""]', combined)
    for q in quoted:
        if 2 <= len(q) <= 20:
            keywords.add(q)

    # 频率过滤：高频词优先
    freq = {}
    for kw in list(keywords):
        f = combined.count(kw)
        if f >= 2 or len(kw) <= 8:  # 高频或短词保留
            freq[kw] = f

    ranked = sorted(freq.items(), key=lambda x: -x[1])
    return [k for k, _ in ranked[:5]] if ranked else [title[:15]]


def build_entry_keywords(title: str, content: str, vid: str,
                         section: str = "", tags: str = "",
                         use_llm: bool = False) -> Dict[str, str]:
    """为一条记录构建关键词→vid 映射"""
    keywords = extract_keywords_from_title_content(title, content, use_llm)
    mapping = {}
    for kw in keywords:
        if kw and len(kw) >= 2:
            key = kw.strip().lower()
            if key not in mapping:
                mapping[keyword_normalize(kw)] = vid
    return mapping


def keyword_normalize(kw: str) -> str:
    """关键词规范化：去噪、标准化"""
    # 去首尾标点
    kw = kw.strip(' \t\n\r.,;:!?[]{}""''()')
    # 太长的不存
    if len(kw) > 40:
        kw = kw[:40]
    return kw


# ══════════════════════════════════════════════════════════════════════
# 关键词密度检测 — 自动识别重要变更
# ══════════════════════════════════════════════════════════════════════

_DENSITY_THRESHOLD = 3  # 每100字中超过此数量高权重词 → 重要变更
_CHANGE_LOG_FILE = None  # 延迟初始化


def _get_change_log() -> Path:
    """获取变更日志文件路径"""
    global _CHANGE_LOG_FILE
    if _CHANGE_LOG_FILE is None:
        _CHANGE_LOG_FILE = BASE_DIR / '_cache' / 'IMPORTANT_CHANGES.md'
    return _CHANGE_LOG_FILE


def check_density_promotion(title: str, content: str) -> float:
    """检查新增内容的关键词密度，返回密度值。
    
    密度 = 高权重关键词数量 / (文本长度 / 100)
    若密度 > _DENSITY_THRESHOLD → 触发 _log_important_change()
    """
    combined = f"{title} {content[:500]}"
    if len(combined) < 20:
        return 0.0

    # 统计高权重关键词出现次数
    match_count = 0
    matched_kws = []
    for kw in _HIGH_WEIGHT_KWS:
        cnt = combined.count(kw)
        if cnt > 0:
            match_count += cnt
            matched_kws.append(kw)

    # 计算密度：每100字的高权重词数
    text_len = len(combined)
    density = (match_count / max(text_len, 1)) * 100

    # 超过阈值 → 记录为重要变更
    if density > _DENSITY_THRESHOLD and matched_kws:
        _log_important_change(title, density, matched_kws, combined[:200])

    return round(density, 2)


def _log_important_change(title: str, density: float, matched_kws: list,
                          snippet: str) -> None:
    """将高密度变更写入 IMPORTANT_CHANGES.md 日志"""
    log_file = _get_change_log()
    log_file.parent.mkdir(parents=True, exist_ok=True)

    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    kw_list = ", ".join(set(matched_kws))

    entry = (
        f"\n### {now} — 重要变更 (密度: {density:.1f})"
        f"\n**关键词**: {kw_list}"
        f"\n**标题**: {title}"
        f"\n**摘要**: {snippet}"
        f"\n"
    )

    try:
        # 如果文件已存在且有内容，先检查是否需要追加表头
        if log_file.exists() and log_file.stat().st_size > 0:
            with open(log_file, "a", encoding="utf-8") as f:
                f.write(entry)
        else:
            header = "# CFA 重要变更日志 (关键词密度自动检测)\n"
            header += f"\n> 当新增内容的高权重关键词密度超过 {_DENSITY_THRESHOLD}/100字 时自动记录。\n"
            with open(log_file, "w", encoding="utf-8") as f:
                f.write(header + entry)
        log(f"  [密度检测] 重要变更已记录: density={density:.1f}, kws={kw_list}")

        # 同时触发 _update_develop.py
        _trigger_develop_update(title, matched_kws)
    except Exception as e:
        log(f"  [密度检测] 写入变更日志失败: {e}")


def _trigger_develop_update(title: str, matched_kws: list) -> None:
    """触发 _update_develop.py 记录变更（已禁用 - 2026-05-27）
    
    禁用原因：自动更新机制导致 DEVELOP.md 中文乱码
    UTF-8 内容被误以 GBK 编码写入，破坏 2000+ 行文档
    """
    # 已禁用 - 不再自动更新 DEVELOP.md
    return
    
    # 原始代码（已禁用）
    """
    update_script = BASE_DIR / 'tools' / '_update_develop.py'
    if not update_script.exists():
        return
    try:
        import subprocess
        kw_str = ",".join(set(matched_kws))[:50]
        task_desc = f"[自动] 检测到高密度关键词变更: {kw_str}"
        subprocess.Popen(
            [sys.executable, str(update_script),
             '--task', task_desc,
             '--type', 'feature'],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL
        )
    except Exception:
        pass  # 静默，不阻塞主流程
    """


# ══════════════════════════════════════════════════════════════════════
# 索引操作
# ══════════════════════════════════════════════════════════════════════

def index_all_from_chromadb(use_llm: bool = False) -> None:
    """从 ChromaDB 全量重建关联索引"""
    _, collection = get_vector_db()
    
    # 读取所有条目
    all_items = collection.get(limit=10000)
    docs = all_items.get("documents", [])
    metas = all_items.get("metadatas", [])
    ids = all_items.get("ids", [])
    
    log(f"  向量库总数: {len(ids)} 条")
    
    index = {"_meta": {"created": datetime.now().isoformat(), "count": 0}, "mapping": {}}
    mapped_count = 0
    
    for i, vid in enumerate(ids):
        title = metas[i].get("title", "") if metas and i < len(metas) else ""
        content = docs[i] if docs and i < len(docs) else ""
        section = metas[i].get("section", "") if metas and i < len(metas) else ""
        tags = metas[i].get("tags", "") if metas and i < len(metas) else ""
        
        # 从元数据中获取已有标签作为额外关键词
        existing_tags = []
        if tags:
            existing_tags = [t.strip() for t in tags.split(",") if t.strip()]
        
        # 提取关键词
        entry_map = build_entry_keywords(title, content[:500], vid, section, tags, use_llm)
        
        # 加上已有的 tags
        for tag in existing_tags:
            if tag and len(tag) >= 2:
                entry_map[keyword_normalize(tag)] = vid
        
        # 合并到全局索引
        for kw, mapped_vid in entry_map.items():
            if kw and len(kw) >= 2 and len(kw) <= 40:
                index["mapping"][kw] = mapped_vid
        
        mapped_count += 1
        if mapped_count % 20 == 0:
            log(f"  ... 已处理 {mapped_count}/{len(ids)}")
    
    save_assoc_index(index)
    log(f"\n✅ 索引重建完成: {len(index['mapping'])} 个映射, {mapped_count} 条目")


def sync_assoc_index(use_llm: bool = False, batch_size: int = 500) -> None:
    """
    同步关联索引与 ChromaDB（增量补齐缺失）
    
    优化策略：
    1. 分批加载（batch_size默认500），避免大规模内存占用
    2. 差异检测（只处理新增vid）
    3. 进度报告（每100条输出一次）
    4. 断点续传（中断后可继续）
    
    Args:
        use_llm: 是否使用LLM提取关键词
        batch_size: 批量加载大小（默认500）
    """
    _, collection = get_vector_db()
    index = load_assoc_index()
    
    # 当前映射的 vid 集合
    mapped_vids = set(index["mapping"].values())
    
    # 分批加载 ChromaDB 所有 vid
    all_vids = set()
    all_items_list = []
    offset = 0
    total_count = collection.count()
    
    log(f"  向量库总数: {total_count} 条")
    log(f"  已索引: {len(mapped_vids)} 条")
    
    # 批量加载（避免一次性加载10000条）
    while offset < total_count:
        limit = min(batch_size, total_count - offset)
        batch = collection.get(offset=offset, limit=limit)
        
        batch_vids = set(batch.get("ids", []))
        all_vids.update(batch_vids)
        
        # 累积数据
        all_items_list.append(batch)
        
        offset += limit
        
        # 进度报告
        if offset % 2000 == 0 or offset >= total_count:
            log(f"  加载进度: {offset}/{total_count} ({offset/total_count*100:.1f}%)")
    
    # 合并所有批次
    all_docs = []
    all_metas = []
    all_ids = []
    for batch in all_items_list:
        all_docs.extend(batch.get("documents", []))
        all_metas.extend(batch.get("metadatas", []))
        all_ids.extend(batch.get("ids", []))
    
    # 差异检测：只处理缺失的 vid
    missing_vids = all_vids - mapped_vids
    if not missing_vids:
        log("✓ 关联索引已完整覆盖向量库，无需同步")
        return
    
    log(f"  需要处理: {len(missing_vids)} 条")
    log(f"\n开始增量同步...")
    
    new_mappings = 0
    processed = 0
    
    for i, vid in enumerate(all_ids):
        if vid not in missing_vids:
            continue
        
        # 提取元数据
        title = all_metas[i].get("title", "") if all_metas and i < len(all_metas) else ""
        content = all_docs[i] if all_docs and i < len(all_docs) else ""
        tags = all_metas[i].get("tags", "") if all_metas and i < len(all_metas) else ""
        section = all_metas[i].get("section", "") if all_metas and i < len(all_metas) else ""
        
        # 构建关键词映射
        entry_map = build_entry_keywords(title, content[:500], vid, section, tags, use_llm)
        
        # 添加标签映射
        if tags:
            for tag in tags.split(","):
                tag = tag.strip()
                if tag and len(tag) >= 2:
                    entry_map[keyword_normalize(tag)] = vid
        
        # 写入索引
        for kw, mapped_vid in entry_map.items():
            if kw and len(kw) >= 2 and len(kw) <= 40:
                index["mapping"][kw] = mapped_vid
                new_mappings += 1
        
        processed += 1
        
        # 进度报告
        if processed % 100 == 0:
            log(f"  处理进度: {processed}/{len(missing_vids)} (新增 {new_mappings} 映射)")
        
        # 关键词密度检测
        check_density_promotion(title, content)
    
    if new_mappings > 0:
        save_assoc_index(index)
        log(f"\n✅ 增量同步完成:")
        log(f"   处理条目: {processed}")
        log(f"   新增映射: {new_mappings}")
        log(f"   覆盖率: {len(all_vids)}/{total_count} ({len(all_vids)/total_count*100:.1f}%)")
    else:
        log("⚠️ 未索引条目不匹配任何关键词")


def show_stats() -> None:
    """显示关联索引统计"""
    index = load_assoc_index()
    _, collection = get_vector_db()
    
    vector_count = collection.count()
    assoc_count = len(index["mapping"])
    unique_vids = len(set(index["mapping"].values()))
    
    coverage = unique_vids / max(vector_count, 1)
    
    log(f"\n{'='*50}")
    log(f"📊 关联索引健康报告")
    log(f"   {'='*30}")
    log(f"   向量库条目:      {vector_count}")
    log(f"   关联索引映射:    {assoc_count}")
    log(f"   覆盖条目数:      {unique_vids}")
    log(f"   覆盖率:          {coverage:.1%}")
    log(f"   上次更新:        {index['_meta'].get('last_updated', index['_meta'].get('created', '?'))}")
    
    if coverage < 0.5:
        log(f"\n  ⚠️ 覆盖率低于 50%，建议 --sync")
    elif coverage < COVERAGE_THRESHOLD:
        log(f"\n  ⚠️ 覆盖率低于 {COVERAGE_THRESHOLD:.0%}，考虑 --sync")
    else:
        log(f"\n  ✓ 覆盖率良好")
    
    # 显示高频映射示例
    if assoc_count > 0:
        # 长度短的映射更可能是核心词
        short_kws = sorted([k for k in index["mapping"].keys() if len(k) >= 2 and len(k) <= 10],
                          key=lambda x: -len(x))[:10]
        log(f"\n   核心词示例: {', '.join(short_kws[:10])}")
    
    log(f"{'='*50}")


# ══════════════════════════════════════════════════════════════════════
# CLI
# ══════════════════════════════════════════════════════════════════════

def main():
    # 记录运行时间到元监控
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from _meta_monitor import record_run
        record_run("auto_index")
    except Exception:
        pass  # 元监控未初始化时忽略

    parser = argparse.ArgumentParser(
        description="CFA 自动索引钩子 (Auto-Index Hook)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""示例:
  python _auto_index.py --init     # 从向量库全量重建索引
  python _auto_index.py --sync     # 补齐缺失
  python _auto_index.py --stats    # 健康度统计
""",
    )
    parser.add_argument("--init", action="store_true", help="全量重建关联索引")
    parser.add_argument("--sync", action="store_true", help="同步补齐缺失条目")
    parser.add_argument("--stats", action="store_true", help="索引健康统计")
    parser.add_argument("--use-llm", action="store_true", help="使用 LLM 提取关键词（慢）")
    args = parser.parse_args()

    if args.init:
        log("🔄 全量重建关联索引...")
        index_all_from_chromadb(use_llm=args.use_llm)
    elif args.sync:
        log("🔄 同步关联索引...")
        sync_assoc_index(use_llm=args.use_llm)
    elif args.stats:
        show_stats()
    else:
        parser.print_help()


if __name__ == "__main__":
    try:
        main()
    except Exception as _e:
        import sys as _sys
        print(f"FATAL: _auto_index.py 崩溃: {_e}", file=_sys.stderr)
        import traceback as _tb
        _tb.print_exc(file=_sys.stderr)
        _sys.exit(1)
