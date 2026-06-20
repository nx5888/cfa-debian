"""快速向量搜索（供 AGENTS.md 检索链调用）—— MFLOW 2.0 版

支持 metadata 过滤（--source 模拟源文件过滤）、涟漪检索模式（--ripple）
"""
# ═══ CFA 依赖自举 ═══（QwenPaw 独立，详见 deps_tools/_bootstrap.py）
import sys, os
_deps = os.path.join(os.path.dirname(__file__), '..', 'deps_tools', '_bootstrap.py')
if os.path.exists(_deps):
    exec(open(_deps, encoding='utf-8').read())
else:
    _deps2 = os.path.join(os.path.dirname(__file__), '..', '..', 'deps_tools', '_bootstrap.py')
    if os.path.exists(_deps2):
        exec(open(_deps2, encoding='utf-8').read())
# ════════════════════════════════════════════════════════════════════

import io, json, argparse, re, time, urllib.request
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')

import chromadb
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent / "vector_db"
COLLECTION_NAME = "cfa_memory"
ASSOC_INDEX = Path(__file__).resolve().parent.parent / "_cache" / "ASSOCIATIVE_INDEX.json"

# ── API 配置（共享模块，跨系统迁移友好） ──
from _qapi_config import get_api_hosts, MODEL_CHAIN as API_MODEL_CHAIN
_qapi_hosts = get_api_hosts()
QAPI_HOST = _qapi_hosts[0][0] if _qapi_hosts else "127.0.0.1"
QAPI_PORT = _qapi_hosts[0][1] if _qapi_hosts else "8080"
QAPI_KEY = _qapi_hosts[0][2] if _qapi_hosts else ""


# ══════════════════════════════════════════════════════════════════════
# 基础向量搜索（含 metadata 过滤）
# ══════════════════════════════════════════════════════════════════════

def _augment_query(query: str) -> list:
    """查询增强：对中英文混合查询生成多个变体以提高召回率。

    BGE small 对纯中文效果好，但中英文混合时英文术语评分偏低。
    策略：
    1. 原始全文（最高特异性）
    2. 中文部分（去英文，BGE 最擅长）
    3. 英文术语（如有关联索引已命中则不额外生成）
    """
    queries = [query]  # 原始查询始终保留

    # 分离中英文
    chinese_chars = re.findall(r'[\u4e00-\u9fff]+', query)
    english_terms = re.findall(r'[A-Za-z][A-Za-z0-9._-]+', query)

    has_chinese = bool(chinese_chars)
    has_english = bool(english_terms)

    if has_chinese and has_english:
        # 纯中文查询：去掉英文术语
        cn_query = ' '.join(chinese_chars)
        if cn_query != query:
            queries.append(cn_query)

    # 如果英文术语较多（≥2），加一条英文为主的查询
    if len(english_terms) >= 2:
        en_query = ' '.join(english_terms)
        if en_query not in queries:
            queries.append(en_query)

    return queries


def vector_search(query: str, n_results: int = 5, min_score: float = 0.3,
                  source_filter: str = None, exclude_sources: list = None,
                  compact: bool = True) -> list:
    """向量搜索，支持 --source 和 --exclude-source metadata 过滤。"""
    client = chromadb.PersistentClient(path=str(DB_PATH))
    collection = client.get_or_create_collection(name=COLLECTION_NAME)

    # metadata 过滤器
    where_clauses = []
    if source_filter:
        where_clauses.append({"source": source_filter})
    if exclude_sources:
        for s in exclude_sources:
            where_clauses.append({"source": {"$ne": s}})
    where = {"$and": where_clauses} if where_clauses else None

    # 查询增强：中英文混合 → 多查询变体
    queries = _augment_query(query)

    seen = set()
    output = []

    for q in queries:
        try:
            if where:
                results = collection.query(query_texts=[q], n_results=n_results * 2,
                                           where=where)
            else:
                results = collection.query(query_texts=[q], n_results=n_results * 2)
        except Exception as e:
            continue

        docs = results.get("documents", [[]])[0]
        metas = results.get("metadatas", [[]])[0]
        dists = results.get("distances", [[]])[0]

        for doc, meta, dist in zip(docs, metas, dists):
            # 防 NaN（L2 距离异常时 chromadb 可能返回 NaN）
            if dist is None or (isinstance(dist, float) and (dist != dist or dist < 0)):
                score = 0.0
            else:
                score = 1 - min(dist, 2.0)
            if score < min_score or score <= 0:
                continue
            if doc in seen:
                continue
            seen.add(doc)
            # compact 模式：只返回前150字符；full 模式：返回完整内容
            content_len = 150 if compact else len(doc)
            output.append({
                "score": round(score, 3),
                "id": meta.get("id", "?"),
                "title": meta.get("title", "")[:80],
                "section": meta.get("section", ""),
                "source": meta.get("source", ""),
                "tags": meta.get("tags", ""),
                "content_snippet": doc[:content_len],
                "content_full": doc if not compact else None,  # full 模式返回完整内容
            })

    # 按分降序排列，取前 n 条
    output.sort(key=lambda x: -x['score'])
    return output[:n_results]


# ══════════════════════════════════════════════════════════════════════
# 关联索引查询（前置层）
# ══════════════════════════════════════════════════════════════════════

def _query_assoc_index(query: str) -> list:
    """在关联索引中匹配，返回匹配条目"""
    if not ASSOC_INDEX.exists():
        return []
    try:
        with open(ASSOC_INDEX, "r", encoding="utf-8") as f:
            index = json.load(f).get("mapping", {})
    except (json.JSONDecodeError, OSError):
        return []

    query_lower = query.lower()
    matched = set()
    for term, vid in index.items():
        term_lower = term.lower()
        if term_lower == query_lower or term_lower in query_lower or query_lower in term_lower:
            matched.add(vid)
    return list(matched)


def _fetch_by_vids(vids: list) -> list:
    """按 vector id 取条目"""
    if not vids:
        return []
    try:
        client = chromadb.PersistentClient(path=str(DB_PATH))
        collection = client.get_or_create_collection(name=COLLECTION_NAME)
        results = collection.get(ids=vids)
        output = []
        for i, doc in enumerate(results.get("documents", [])):
            meta = results["metadatas"][i] if results.get("metadatas") else {}
            output.append({
                "score": 1.0,
                "id": meta.get("id", vids[i]),
                "title": meta.get("title", "")[:80],
                "section": meta.get("section", ""),
                "source": meta.get("source", ""),
                "tags": meta.get("tags", ""),
                "content_snippet": doc[:150] if doc else "",
            })
        return output
    except Exception:
        return []


# ══════════════════════════════════════════════════════════════════════
# 涟漪检索版
# ══════════════════════════════════════════════════════════════════════

def _rule_extract_entities(texts: list) -> list:
    """规则实体提取"""
    combined = " ".join(texts)
    entities = set()
    entities.update(re.findall(r'[A-Z][a-z]+(?:[A-Z][a-z]+)*', combined))
    entities.update(re.findall(r'[a-z]+_[a-z]+(?:_[a-z]+)*', combined))
    entities.update(re.findall(r'(?:/[a-z]+)+(?:/[a-z]+)*', combined))
    entities.update(re.findall(r'\b[A-Z]{2,8}\b', combined))
    # 中文词
    entities.update(re.findall(r'[\u4e00-\u9fff]{2,6}', combined))
    return [e for e in entities if len(e) >= 2][:5]


def ripple_search(query: str, n_results: int = 5, min_score: float = 0.3,
                  source_filter: str = None, exclude_sources: list = None,
                  use_assoc: bool = True,
                  use_ripple: bool = False) -> list:
    """带关联索引前置 + 可选涟漪二跳的完整检索"""
    seen = set()
    merged = []

    # 0. 关联索引（快速路径）
    if use_assoc:
        matched_vids = _query_assoc_index(query)
        if matched_vids:
            assoc_items = _fetch_by_vids(matched_vids)
            for item in assoc_items:
                key = item.get("content_snippet", item.get("id", ""))
                if key not in seen:
                    seen.add(key)
                    merged.append(item)

    # 1. 第一跳（向量搜索）
    hop1 = vector_search(query, n_results=n_results, min_score=min_score,
                         source_filter=source_filter,
                         exclude_sources=exclude_sources)
    for item in hop1:
        key = item.get("content_snippet", item.get("id", ""))
        if key not in seen:
            seen.add(key)
            merged.append(item)

    # 2. 涟漪第二跳（可选）
    if use_ripple and merged:
        high_items = [m for m in merged if m.get("score", 0) >= 0.5]
        extract_from = high_items if high_items else merged[:2]
        texts = [f"{e.get('title', '')} {e.get('content_snippet', '')}" for e in extract_from]
        entities = _rule_extract_entities(texts)

        if entities:
            for entity in entities[:3]:
                hop2 = vector_search(entity, n_results=3, min_score=min_score * 0.8,
                                     source_filter=source_filter,
                                     exclude_sources=exclude_sources)
                for item in hop2:
                    key = item.get("content_snippet", item.get("id", ""))
                    if key not in seen:
                        seen.add(key)
                        merged.append(item)

    # 排序
    merged.sort(key=lambda x: -x.get("score", 0))
    return merged[:n_results]


# ══════════════════════════════════════════════════════════════════════
# CLI
# ══════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    t0 = time.time()

    parser = argparse.ArgumentParser(
        description="CFA 向量搜索 (MFLOW 2.0)",
        epilog="""示例:
  python _qvec.py "杀进程"                    # 基本向量搜索
  python _qvec.py "冷却" --source MEMORY.md   # 按源过滤
  python _qvec.py "黑屏" --ripple             # 涟漪检索（二跳）
  python _qvec.py "记忆" --json               # JSON 输出
""",
    )
    parser.add_argument("query", nargs="?", default="")
    parser.add_argument("--n", type=int, default=5)
    parser.add_argument("--min-score", type=float, default=0.3)
    parser.add_argument("--source", type=str, default=None,
                        help="源过滤: MEMORY.md / BOOKMARKS.md")
    parser.add_argument("--exclude-source", type=str, default=None,
                        help="排除源（逗号分隔）: AGENTS.md,CHEATSHEET.md")
    parser.add_argument("--no-assoc", action="store_true", help="跳过关联索引")
    parser.add_argument("--ripple", action="store_true", help="启用涟漪第二跳")
    parser.add_argument("--json", action="store_true", help="JSON 输出")
    parser.add_argument("--summary", action="store_true", help="摘要模式：精简输出，减少 token")
    parser.add_argument("--full", action="store_true", help="完整模式：返回全文，用于复杂任务/Bug修复/debug")
    args = parser.parse_args()

    # 默认为紧凑模式（节省Token），--full覆盖
    compact_mode = not args.full

    if not args.query:
        parser.print_help()
        sys.exit(1)

    exclude_sources = None
    if args.exclude_source:
        exclude_sources = [s.strip() for s in args.exclude_source.split(",") if s.strip()]

    results = ripple_search(
        args.query,
        n_results=args.n,
        min_score=args.min_score,
        source_filter=args.source,
        exclude_sources=exclude_sources,
        use_assoc=not args.no_assoc,
        use_ripple=args.ripple,
    )

    elapsed = time.time() - t0

    if args.json:
        if compact_mode:
            # compact 模式：只返回 ID + score + source + 摘要
            compact_results = []
            for item in results:
                title = item.get('title', '')[:30]
                snippet = item.get('content_snippet', '')[:20]
                summary = f"{title} {snippet}"[:50].strip()
                compact_results.append({
                    "id": item.get("id", "?"),
                    "score": item.get("score", 0),
                    "source": item.get("source", "?"),
                    "summary": summary,
                })
            print(json.dumps({
                "query": args.query,
                "time": round(elapsed, 2),
                "n": len(compact_results),
                "results": compact_results,
            }, ensure_ascii=False, indent=2))
        else:
            print(json.dumps({
                "query": args.query,
                "time": round(elapsed, 2),
                "n": len(results),
                "results": results,
            }, ensure_ascii=False, indent=2))
        sys.exit(0)

    # 文本输出
    if args.summary:
        # 摘要模式：只输出 ID + score，减少 token
        print(f"[摘要] {len(results)} 条结果")
        for item in results:
            sid = item.get('id', '?')[:40]
            score = item.get('score', 0)
            print(f"  {score:.2f} | {sid}")
    elif compact_mode:
        # 紧凑模式：返回 ID + summary + source（50字符内）
        print(f"[紧凑] {len(results)} 条结果")
        for item in results:
            sid = item.get('id', '?')
            score = item.get('score', 0)
            source = item.get('source', '?')
            # 摘要：取 title + content_snippet 的前50字符
            title = item.get('title', '')[:30]
            snippet = item.get('content_snippet', '')[:20]
            summary = f"{title} {snippet}"[:50].strip()
            print(f"  {score:.2f} | {sid} | {source} | {summary}")
    else:
        print(f"\n{'='*50}")
        print(f"查询: {args.query}")
        print(f"耗时: {elapsed:.1f}s | 返回: {len(results)} 条")
        print(f"过滤: {args.source or '无'} | 涟漪: {'开' if args.ripple else '关'}")
        print('=' * 50)
        for i, item in enumerate(results, 1):
            print(f"\n  [{i}] {item.get('score', 0):.3f} | {item.get('title', '?')}")
            print(f"       {item.get('source', '?')} | {item.get('content_snippet', '')}...")
