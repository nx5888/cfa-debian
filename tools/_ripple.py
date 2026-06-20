#!/usr/bin/env python3
"""
_ripple.py — CFA 涟漪检索向量版 (Ripple Retrieval v2)

实现 CFA 文档描述的"两跳检索 + 实体提取 + 关联索引前置":

  第一跳：向量搜索 Top N (BGE 中文)
    ↓
  实体提取：对 score > 阈值的条目，提取核心实体词（LLM/规则双通道）
    ↓
  第二跳：用实体词做关键词检索 + metadata 过滤（查 BOOKMARKS/关联规则）
    ↓
  合并去重 → 置信度排序 → 输出

用法：
  python _ripple.py "杀进程问题"                  # 标准涟漪检索
  python _ripple.py "冷却接口" --json             # JSON 输出
  python _ripple.py "用户画像" --source BOOKMARKS  # 指定源过滤
  python _ripple.py "黑屏" --detail               # 详细输出含实体

依赖：
  pip install chromadb
   可选：qwen_api http://10.0.0.11:8080（用于实体提取，不可用则规则 fallback）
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
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')

# ── 导入共享 API 配置 ──
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _qapi_config import get_api_hosts, MODEL_CHAIN as API_MODEL_CHAIN

# ── 常量 ──
BASE_DIR = Path(__file__).resolve().parent.parent
VECTOR_DB = BASE_DIR / "vector_db"
ASSOC_INDEX = BASE_DIR / "_cache" / "ASSOCIATIVE_INDEX.json"
COLLECTION_NAME = "cfa_memory"
CACHE_FILE = BASE_DIR / "_cache" / "ripple_query_cache.json"
CACHE_TTL = 300
CACHE_MAX = 100


# ── LFU+TTL 查询缓存（文件持久化，跨 CLI 调用保持） ──────

class QueryCache:
    def __init__(self):
        self._data: Dict[str, dict] = {}
        self._load()

    def _load(self):
        try:
            if CACHE_FILE.exists():
                raw = json.loads(CACHE_FILE.read_text(encoding="utf-8"))
                now = time.time()
                self._data = {k: v for k, v in raw.items() if now - v.get("ts", 0) < CACHE_TTL}
        except Exception:
            self._data = {}

    def _save(self):
        try:
            CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
            CACHE_FILE.write_text(json.dumps(self._data, ensure_ascii=False), encoding="utf-8")
        except Exception:
            pass

    def get(self, key: str):
        entry = self._data.get(key)
        if not entry:
            return None
        if time.time() - entry.get("ts", 0) > CACHE_TTL:
            self._data.pop(key, None)
            return None
        entry["hits"] = entry.get("hits", 0) + 1
        return entry["result"]

    def put(self, key: str, result: dict):
        self._data[key] = {"result": result, "ts": time.time(), "hits": 0}
        if len(self._data) > CACHE_MAX:
            lfu = min(self._data.items(), key=lambda x: x[1].get("hits", 0))[0]
            self._data.pop(lfu, None)
        self._save()

    @property
    def size(self) -> int:
        return len(self._data)

    def stats(self) -> dict:
        return {"size": self.size, "max": CACHE_MAX, "ttl": CACHE_TTL}

    def clear(self):
        self._data = {}
        self._save()


_CACHE = QueryCache()


# API 主机列表（共享配置，跨系统迁移友好）
API_HOSTS = get_api_hosts()

# BGE 模型路径（优先 deps_tools/models/，其次 ModelScope 缓存）
_DEPS_MODEL = BASE_DIR / "deps_tools" / "models" / "bge-small-zh-v1.5"
if _DEPS_MODEL.exists():
    BGE_MODEL_PATH = _DEPS_MODEL
else:
    BGE_MODEL_PATH = Path.home() / ".cache" / "modelscope" / "hub" / "BAAI" / "bge-small-zh-v1___5"

# ── 日志 ──
def log(msg: str) -> None:
    """简单日志输出，兼容 GBK 终端"""
    clean = re.sub(r'[\U0001F300-\U0001FFFF\U00002000-\U00002BFF\uFE00-\uFE0F]', '', msg)
    print(clean, flush=True)


# ══════════════════════════════════════════════════════════════════════
# 第一跳：向量搜索
# ══════════════════════════════════════════════════════════════════════

def first_hop(query: str, n: int = 5, min_score: float = 0.3,
              source_filter: Optional[str] = None) -> List[Dict[str, Any]]:
    """第一跳：向量搜索 Top N"""
    try:
        import chromadb
    except ImportError:
        log("❌ 需要 chromadb: pip install chromadb")
        return []

    client = chromadb.PersistentClient(path=str(VECTOR_DB))
    
    try:
        collection = client.get_or_create_collection(name=COLLECTION_NAME)
    except Exception:
        log(f"❌ Collection '{COLLECTION_NAME}' 不存在，请先运行 cnx_chroma.py --init")
        return []

    # 构造 metadata 过滤器
    where_filter = None
    if source_filter:
        where_filter = {"source": source_filter}

    try:
        if where_filter:
            results = collection.query(
                query_texts=[query], n_results=n * 2,  # 翻倍确保有足够结果
                where=where_filter,
            )
        else:
            results = collection.query(query_texts=[query], n_results=n * 2)
    except Exception as e:
        log(f"❌ 向量搜索失败: {e}")
        return []

    docs = results.get("documents", [[]])[0]
    metas = results.get("metadatas", [[]])[0]
    dists = results.get("distances", [[]])[0]

    # 去重 + 阈值过滤
    seen = set()
    output = []
    for doc, meta, dist in zip(docs, metas, dists):
        # 防 NaN
        if dist is None or (isinstance(dist, float) and (dist != dist or dist < 0)):
            continue
        score = 1 - min(dist, 2.0)
        if score < min_score:
            continue
        if doc in seen:
            continue
        seen.add(doc)
        output.append({
            "score": round(score, 3),
            "id": meta.get("id", "?"),
            "title": meta.get("title", "")[:100],
            "section": meta.get("section", ""),
            "source": meta.get("source", ""),
            "tags": meta.get("tags", ""),
            "content": doc,
            "content_snippet": doc[:150],
        })

    return output[:n]


# ══════════════════════════════════════════════════════════════════════
# 实体提取（LLM → 规则双通道）
# ══════════════════════════════════════════════════════════════════════

def _call_qwen_api(prompt: str, model: str = "deepseek-v4-flash") -> Optional[str]:
    """调用 qwen_api 接口（多主机 fallback，跨系统迁移）"""
    # 确定模型尝试链
    models_to_try = [model]
    for chain_key in ["fast", "default"]:
        for m in API_MODEL_CHAIN.get(chain_key, []):
            if m not in models_to_try:
                models_to_try.append(m)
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
                resp = urllib.request.urlopen(req_m, timeout=2)
                result = json.loads(resp.read())
                if "choices" in result:
                    return result["choices"][0]["message"]["content"].strip()
            except Exception:
                continue
    return None


def _rule_extract_entities(text: str) -> List[str]:
    """规则式实体提取（LLM 不可用时的 fallback）"""
    entities = set()
    
    # 1. 驼峰/下滑线专业术语
    entities.update(re.findall(r'[A-Z][a-z]+(?:[A-Z][a-z]+)*', text))  # CamelCase
    entities.update(re.findall(r'[a-z]+_[a-z]+(?:_[a-z]+)*', text))    # snake_case
    
    # 2. 路径/接口
    entities.update(re.findall(r'(?:/[a-z]+)+(?:/[a-z]+)*', text))     # /api/path
    
    # 3. 数字编号
    entities.update(re.findall(r'[A-Z]+_\d{2,}', text))                # MEMORY_023
    
    # 4. 关键词（从文本中按标点/换行提取短词）
    for line in text.split('\n'):
        line = line.strip()
        if not line or len(line) > 30:
            continue
        if '：' in line or ':' in line:
            parts = re.split(r'[：:]', line)
            for p in parts:
                p = p.strip()[:20]
                if p and len(p) > 1 and len(p) < 25:
                    entities.add(p)
    
    # 5. 引号内的内容
    entities.update(re.findall(r'["“](.+?)["”]', text))
    
    return list(e for e in entities if e and len(e) > 1)[:8]


def extract_entities(items: List[Dict[str, Any]]) -> List[str]:
    """从高置信度条目中提取核心实体词（快速版：先ping API再决定LLM/规则）"""
    if not items:
        return []

    # 构建上下文
    context_parts = []
    for item in items:
        context_parts.append(f"标题: {item['title']}\n内容: {item['content_snippet']}")
    context = "\n---\n".join(context_parts)

    # ▸ 快速探测 API 是否可达（100ms 超时）
    api_available = False
    probe_host, probe_port, probe_key = API_HOSTS[0]
    try:
        probe = urllib.request.Request(
            f"http://{probe_host}:{probe_port}/v1/models",
            method="GET",
            headers={"Authorization": f"Bearer {probe_key}"},
        )
        urllib.request.urlopen(probe, timeout=1)
        api_available = True
    except Exception:
        pass

    if api_available:
        llm_prompt = (
            "从以下技术记录中提取 3-5 个核心实体词（技术术语、项目名、API名、关键词）。\n"
            "仅输出实体词，逗号分隔，不要解释。\n\n"
            f"{context}"
        )
        llm_result = _call_qwen_api(llm_prompt)
        if llm_result:
            entities = [e.strip() for e in llm_result.split(',') if e.strip()]
            if entities:
                log(f"  [实体] LLM: {entities}")
                return entities[:5]

    # LLM 不可用 → 规则 fallback（无网络等待）
    log("  [实体] 规则提取（LLM不可达）")
    all_entities = []
    for item in items:
        all_entities.extend(_rule_extract_entities(item["content"]))
    
    entity_freq = {}
    for e in all_entities:
        entity_freq[e] = entity_freq.get(e, 0) + 1
    ranked = sorted(entity_freq.items(), key=lambda x: -x[1])
    
    result = [e for e, _ in ranked[:5]]
    log(f"  [实体] 规则: {result}")
    return result


# ══════════════════════════════════════════════════════════════════════
# 关联索引查询（前置层）
# ══════════════════════════════════════════════════════════════════════

def load_assoc_index() -> Dict[str, str]:
    """加载关联索引（术语 → vector_id 映射）"""
    if not ASSOC_INDEX.exists():
        return {}
    try:
        with open(ASSOC_INDEX, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data.get("mapping", {})
    except (json.JSONDecodeError, OSError):
        return {}


def query_assoc_index(query: str, index: Dict[str, str]) -> List[str]:
    """在关联索引中模糊匹配，返回匹配的 vector_id 列表"""
    matched_ids = set()
    query_lower = query.lower()
    
    for term, vid in index.items():
        term_lower = term.lower()
        # 精确匹配
        if term_lower == query_lower:
            matched_ids.add(vid)
        # 部分包含
        elif term_lower in query_lower or query_lower in term_lower:
            matched_ids.add(vid)
    
    return list(matched_ids)


def fetch_by_ids(vids: List[str]) -> List[Dict[str, Any]]:
    """根据 vector_id 从 ChromaDB 获取完整条目"""
    if not vids:
        return []
    try:
        import chromadb
        client = chromadb.PersistentClient(path=str(VECTOR_DB))
        collection = client.get_or_create_collection(name=COLLECTION_NAME)
        results = collection.get(ids=vids)
        output = []
        for i, doc in enumerate(results.get("documents", [])):
            meta = results["metadatas"][i] if results.get("metadatas") else {}
            output.append({
                "score": 1.0,  # 关联索引匹配的视为完美匹配
                "id": meta.get("id", vids[i]),
                "title": meta.get("title", "")[:100],
                "section": meta.get("section", ""),
                "source": meta.get("source", ""),
                "content": doc,
                "content_snippet": doc[:150] if doc else "",
            })
        return output
    except Exception as e:
        log(f"❌ fetch_by_ids 失败: {e}")
        return []


# ══════════════════════════════════════════════════════════════════════
# 第二跳：关键词 + metadata 混合检索
# ══════════════════════════════════════════════════════════════════════

def second_hop(entities: List[str], n: int = 3,
               source_filter: Optional[str] = None) -> List[Dict[str, Any]]:
    """第二跳：用实体词做关键词检索 + metadata 过滤"""
    if not entities:
        return []

    try:
        import chromadb
    except ImportError:
        return []

    client = chromadb.PersistentClient(path=str(VECTOR_DB))
    collection = client.get_or_create_collection(name=COLLECTION_NAME)

    # 用每个实体词单独查询
    all_seen = set()
    results = []

    for entity in entities[:3]:  # 最多 3 个实体
        try:
            where = None
            if source_filter:
                where = {"source": source_filter}
            
            if where:
                hop = collection.query(
                    query_texts=[entity], n_results=n,
                    where=where,
                )
            else:
                hop = collection.query(query_texts=[entity], n_results=n)

            docs = hop.get("documents", [[]])[0]
            metas = hop.get("metadatas", [[]])[0]
            dists = hop.get("distances", [[]])[0]

            for doc, meta, dist in zip(docs, metas, dists):
                if doc in all_seen:
                    continue
                all_seen.add(doc)
                score = 1 - dist
                results.append({
                    "score": round(score, 3),
                    "id": meta.get("id", "?"),
                    "title": meta.get("title", "")[:100],
                    "section": meta.get("section", ""),
                    "source": meta.get("source", ""),
                    "tags": meta.get("tags", ""),
                    "content": doc,
                    "content_snippet": doc[:150],
                })
        except Exception:
            continue

    # 按 score 排序
    results.sort(key=lambda x: -x["score"])
    return results[:n * 2]


# ══════════════════════════════════════════════════════════════════════
# 合并去重
# ══════════════════════════════════════════════════════════════════════

def merge_results(*batches: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """合并多批次结果，去重，按置信度排序"""
    seen = set()
    merged = []
    
    for batch in batches:
        for item in batch:
            key = item.get("content", item.get("id", ""))
            if key in seen:
                continue
            seen.add(key)
            merged.append(item)
    
    # 排序：关联索引匹配(score=1.0) > 第一跳 > 第二跳
    merged.sort(key=lambda x: -x["score"])
    return merged


# ══════════════════════════════════════════════════════════════════════
# 主流程
# ══════════════════════════════════════════════════════════════════════

def ripple_search(query: str, n: int = 5, min_score: float = 0.3,
                  source_filter: Optional[str] = None,
                  use_assoc: bool = True) -> Dict[str, Any]:
    """完整涟漪检索主流程（带 LFU+TTL 缓存）"""
    cache_key = f"{query.strip().lower()}|n={n}|min={min_score}|src={source_filter}|assoc={use_assoc}"
    cached = _CACHE.get(cache_key)
    if cached:
        return cached
    t0 = time.time()
    
    # ── 第0步：关联索引前置（快速路径） ──
    assoc_hits = []
    if use_assoc:
        index = load_assoc_index()
        if index:
            matched_ids = query_assoc_index(query, index)
            if matched_ids:
                log(f"  ▶ 关联索引命中 {len(matched_ids)} 个: {matched_ids}")
                assoc_hits = fetch_by_ids(matched_ids)
    
    # ── 第1步：第一跳（向量搜索） ──
    hop1 = first_hop(query, n=n, min_score=min_score, source_filter=source_filter)
    log(f"  ▶ 第一跳: {len(hop1)} 条 (score ≥ {min_score})")
    
    # ── 中间处理：实体提取 ──
    high_conf = [item for item in hop1 if item["score"] >= 0.5]
    needs_extraction = high_conf if high_conf else hop1[:2]
    
    entities = extract_entities(needs_extraction) if needs_extraction else []
    
    # ── 第2步：第二跳（实体检索） ──
    hop2 = []
    if entities:
        hop2 = second_hop(entities, n=n, source_filter=source_filter)
        log(f"  ▶ 第二跳: {len(hop2)} 条 (实体: {entities[:4]})")
    
    # ── 第3步：合并去重 ──
    merged = merge_results(assoc_hits, hop1, hop2)
    elapsed = time.time() - t0
    
    result = {
        "query": query,
        "n": n,
        "min_score": min_score,
        "time": round(elapsed, 2),
        "stats": {
            "assoc_hits": len(assoc_hits),
            "first_hop": len(hop1),
            "entities": entities[:6],
            "second_hop": len(hop2),
            "total_unique": len(merged),
        },
        "results": merged[:n],
    }
    
    _CACHE.put(cache_key, result)
    return result


# ══════════════════════════════════════════════════════════════════════
# CLI 入口
# ══════════════════════════════════════════════════════════════════════

def main():
    parser = argparse.ArgumentParser(
        description="CFA 涟漪检索 (Ripple Retrieval v2)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""示例:
  python _ripple.py "杀进程教训"
  python _ripple.py "冷却接口超时" --json
  python _ripple.py "ChromaDB" --source BOOKMARKS
  python _ripple.py "黑屏问题" --detail
""",
    )
    parser.add_argument("query", nargs="?", default="", help="查询文本")
    parser.add_argument("--n", type=int, default=5, help="返回条数 (默认: 5)")
    parser.add_argument("--min-score", type=float, default=0.3, help="最低分数 (默认: 0.3)")
    parser.add_argument("--source", type=str, default=None,
                        help="源过滤: MEMORY.md / BOOKMARKS.md")
    parser.add_argument("--no-assoc", action="store_true", help="跳过关联索引")
    parser.add_argument("--json", action="store_true", help="JSON 输出")
    parser.add_argument("--detail", action="store_true", help="显示详细结果含实体")
    args = parser.parse_args()

    if not args.query:
        parser.print_help()
        sys.exit(1)

    result = ripple_search(
        query=args.query,
        n=args.n,
        min_score=args.min_score,
        source_filter=args.source,
        use_assoc=not args.no_assoc,
    )

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return

    # 文本输出
    print(f"\n{'='*50}")
    print(f"📝 涟漪检索: {result['query']}")
    print(f"   耗时: {result['time']}s")
    print(f"   第一跳: {result['stats']['first_hop']} | 第二跳: {result['stats']['second_hop']}")
    print(f"   关联索引命中: {result['stats']['assoc_hits']}")
    if result['stats']['entities']:
        print(f"   实体: {', '.join(result['stats']['entities'])}")
    print(f"   去重后: {result['stats']['total_unique']} 条, 显示前 {min(args.n, len(result['results']))} 条")
    print('=' * 50)

    for i, item in enumerate(result["results"], 1):
        print(f"\n  [{i}] {item['score']:.3f} | {item['title']}")
        print(f"       id: {item.get('id', '?')} | source: {item.get('source', '?')}")
        print(f"       tags: {item.get('tags', '')}")
        if args.detail and 'content' in item:
            print(f"       content: {item['content'][:200]}...")
        else:
            print(f"       {item['content_snippet']}")


if __name__ == "__main__":
    main()
