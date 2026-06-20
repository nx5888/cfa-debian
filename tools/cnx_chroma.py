#!/usr/bin/env python3
# encoding: utf-8
"""
cnx_chroma.py — CFA 向量化核心
================================
ChromaDB 集成：配置驱动初始化/查询/统计/按源更新。

新增 --update-source <ID>：删除指定源的全部向量条目 → 重新解析文件 → 重新导入。
"""

import sys, os, re, json, time, argparse, logging, hashlib, datetime, threading, signal
from pathlib import Path
from typing import List, Dict, Any, Tuple, Optional, Iterable

# ═══ CFA 依赖自举 ═══
_mydir = os.path.dirname(os.path.abspath(__file__))
_boot = os.path.join(_mydir, '..', 'deps_tools', '_bootstrap.py')
if os.path.exists(_boot):
    exec(open(_boot, encoding='utf-8').read())

# ── BGE 默认启用（避免 ONNX 下载 SSL 失败，模型已离线缓存）──
os.environ.setdefault("CFA_USE_BGE", "1")

# ── TEMP/TMPDIR 重定向（防止 ChromaDB 临时文件写入系统盘）──
# ChromaDB/SQLite 的临时文件（WAL/shm/temp）可能非常大，
# 重定向到 data/chroma_tmp 可避免系统盘空间耗尽。
_chroma_tmp = os.path.normpath(os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "..", "data", "chroma_tmp"
))
os.makedirs(_chroma_tmp, exist_ok=True)
os.environ.setdefault("TMPDIR", _chroma_tmp)
os.environ.setdefault("TEMP", _chroma_tmp)

# ── Windows 虚拟内存诊断（非侵入式，仅日志）──
# SQLITE_MAX_MMAP_SIZE 是编译时宏，运行时 env var 无效。
# 虚拟内存抑制靠：物理清旧 segment + 流式重建 + HNSW 熔断。
# 以下函数仅做诊断记录，供运维排障。

import chromadb
from chromadb import PersistentClient
from chromadb.errors import DuplicateIDError  # 防御性导入（版本兼容）

# 容错处理：ChromaNotFoundError 在不同版本中可能不存在
try:
    from chromadb.errors import ChromaNotFoundError
except ImportError:
    # 旧版本 chromadb 没有这个异常，使用通用 Exception
    ChromaNotFoundError = Exception

# ── 常量 ──
BASE_DIR = Path(__file__).resolve().parent.parent  # _memory/
MEMORY_FILE = BASE_DIR / "MEMORY.md"
BOOKMARKS_FILE = BASE_DIR / "BOOKMARKS.md"
CONFIG_FILE = BASE_DIR / "_vectorize_config.json"
COLLECTION_NAME = "cfa_memory"
RTS_COLLECTION = "rts_memory"  # RTS 专用合集，可单独清空

# ═══ CFA 并发控制 ═══
# 方案B+：基于ChromaDB + SQLite的并发控制
from _chroma_concurrent import get_chroma_client

# 保留旧的锁管理器用于向后兼容
from _cfa_lock import create_lock_manager, CFALock
_lock_manager = create_lock_manager(BASE_DIR)

# ══════════════════════════════════════════════════════════════════════
# 日志
# ══════════════════════════════════════════════════════════════════════
logger = logging.getLogger("cnx_chroma")
_log_enabled = True

def log(msg: str) -> None:
    if _log_enabled:
        ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S") if hasattr(datetime, 'datetime') else datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        # 移除emoji避免GBK编码问题
        clean_msg = msg.replace("✅", "[OK]").replace("❌", "[FAIL]").replace("⚠️", "[WARN]").replace("🧠", "[AI]")
        print(f"[{ts}] {clean_msg}")

# ── 优先 ONNX（零延迟），BGE 仅在环境变量 CFA_USE_BGE=1 时加载 ──
_EMBEDDING_FN = None

def _get_embedding_fn():
    global _EMBEDDING_FN
    
    # 如果 CFA_USE_BGE=1 但缓存的是旧值("default")，重新加载
    use_bge = os.environ.get("CFA_USE_BGE") == "1"
    if use_bge and _EMBEDDING_FN == "default":
        _EMBEDDING_FN = None

    if _EMBEDDING_FN is not None:
        return _EMBEDDING_FN

    if use_bge:
        _bge_ok = False
        try:
            from sentence_transformers import SentenceTransformer as _ST
            _bge_ok = True
        except ImportError:
            log("WARNING: CFA_USE_BGE=1 但 sentence_transformers 未安装")

        if _bge_ok:
            model_paths = [
                BASE_DIR / "deps_tools" / "models" / "bge-small-zh-v1.5",
                Path.home() / ".cache" / "modelscope" / "hub" / "BAAI" / "bge-small-zh-v1___5",
            ]
            for p in model_paths:
                if p.exists() and (p / "model.safetensors").exists():
                    try:
                        _EMBEDDING_FN = _ST(str(p)).encode
                        log(f"BGE 模型加载: {p}")
                        return _EMBEDDING_FN
                    except Exception as e:
                        log(f"BGE 加载失败({p}): {e}")
                        continue

        log("WARNING: CFA_USE_BGE=1 但 BGE 模型不可用，降级 ONNX")
    log("使用 chromadb 内置 ONNX embedding（零延迟）")
    _EMBEDDING_FN = "default"
    return _EMBEDDING_FN


# ══════════════════════════════════════════════════════════════════════
# 向量库客户端（方案B+：并发控制封装）
# ══════════════════════════════════════════════════════════════════════
_chroma_concurrent = None

def get_client() -> PersistentClient:
    """获取ChromaDB客户端（带并发控制）"""
    global _chroma_concurrent
    
    if _chroma_concurrent is None:
        _chroma_concurrent = get_chroma_client(str(BASE_DIR / "vector_db"))
    
    return _chroma_concurrent.get_client()


# ══════════════════════════════════════════════════════════════════════
# 配置管理
# ══════════════════════════════════════════════════════════════════════

def load_vectorize_config() -> List[Dict[str, Any]]:
    if not CONFIG_FILE.exists():
        log(f"WARN 未找到配置: {CONFIG_FILE}，使用默认源（仅 MEMORY.md + BOOKMARKS.md）")
        return [
            {"id": "MEMORY.md", "path": "MEMORY.md", "enabled": True, "parser": "memory_entries", "source_tag": "MEMORY.md"},
            {"id": "BOOKMARKS.md", "path": "BOOKMARKS.md", "enabled": True, "parser": "bookmark_entries", "source_tag": "BOOKMARKS.md"},
        ]
    try:
        with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
            cfg = json.load(f)
        return cfg.get("sources", [])
    except (json.JSONDecodeError, OSError) as e:
        log(f"WARN 配置解析失败: {e}")
        return []


def resolve_source_path(src: Dict[str, Any]) -> Path:
    """解析配置中的 path，支持多个前缀"""
    raw = src.get("path", "")
    if raw.startswith("project://"):
        from pathlib import PureWindowsPath
        project_root = PureWindowsPath(r"D:\workspace\RTS-reference\rts-monitor")
        return Path(project_root / raw[len("project://"):])
    if raw.startswith("memory_skills://"):
        return BASE_DIR / "skills" / raw[len("memory_skills://"):]
    if raw.startswith("."):
        return BASE_DIR / raw
    if raw.startswith("\\\\"):
        return Path(raw)
    # 纯文件名或相对路径 → 相对于 _memory/
    return BASE_DIR / raw


# ══════════════════════════════════════════════════════════════════════
# 解析器
# ══════════════════════════════════════════════════════════════════════

META_PATTERN = re.compile(r'\[([^\[\]]+)\]')  # 匹配 [有效] [已归档] 等

def extract_entries_from_memory() -> List[Dict[str, Any]]:
    """从 MEMORY.md 提取所有 [有效] / [已归档] 条目。"""
    if not MEMORY_FILE.exists():
        log(f"WARN MEMORY.md 不存在: {MEMORY_FILE}")
        return []
    content = MEMORY_FILE.read_text(encoding="utf-8")
    entries = []
    lines = content.split('\n')
    current_section = "未知"
    entry_num = 0
    for i, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith('## '):
            current_section = stripped.lstrip('#').strip()
        match = re.match(r'^###\s+(\d+)\.\s+(.*)', stripped)
        if not match:
            continue
        entry_num += 1
        num = match.group(1)
        title = match.group(2).strip()
        body_lines = []
        for j in range(i + 1, len(lines)):
            nxt = lines[j].strip()
            if nxt.startswith('### ') or nxt.startswith('## ') or nxt.startswith('---'):
                break
            body_lines.append(lines[j])
        body = '\n'.join(body_lines).strip()
        full_content = f"{title}\n{body}"
        priority = "normal"
        tags = []
        for m in META_PATTERN.finditer(full_content):
            tag = m.group(1)
            if tag == "⚠️":
                priority = "high"
            elif tag == "SOP":
                priority = "high"
            elif tag == "高频":
                priority = "high"
            tag_map = {"有效": "有效", "已归档": "已归档", "⚠️": "⚠️", "SOP": "SOP", "高频": "高频"}
            t = tag_map.get(tag, tag)
            tags.append(t)
        doc_id = f"MEMORY_{entry_num:03d}"
        entries.append({
            "id": doc_id,
            "title": title[:200],
            "content": full_content[:2000],
            "priority": priority,
            "tags": tags,
            "section": current_section[:100],
            "source": "MEMORY.md",
        })
    log(f"从 MEMORY.md 提取 {len(entries)} 条条目")
    return entries


def extract_entries_from_bookmarks() -> List[Dict[str, Any]]:
    """从 BOOKMARKS.md 提取书签条目（管道表格格式）。"""
    if not BOOKMARKS_FILE.exists():
        log(f"WARN BOOKMARKS.md 不存在: {BOOKMARKS_FILE}")
        return []
    content = BOOKMARKS_FILE.read_text(encoding="utf-8")
    entries = []
    entry_num = 0
    lines = content.split('\n')
    section = "书签"
    # 按 section_h2 分段
    current_section = section
    for i, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith('## '):
            current_section = stripped.lstrip('#').strip()
        # 检测行首含 `|` 的管道表格
        if not stripped.startswith('|'):
            continue
        if '|---' in stripped:
            continue
        parts = [p.strip() for p in stripped.split('|') if p.strip()]
        if len(parts) < 2:
            continue
        entry_num += 1
        title = parts[0]
        desc = parts[1] if len(parts) > 1 else ""
        doc_id = f"BOOKMARKS_{entry_num:03d}"
        entries.append({
            "id": doc_id,
            "title": title[:200],
            "content": f"{title}\n{desc}"[:2000],
            "priority": "normal",
            "tags": ["书签"],
            "section": current_section[:100],
            "source": "BOOKMARKS.md",
        })
    log(f"从 BOOKMARKS.md 提取 {len(entries)} 条书签")
    return entries


def extract_entries_section_h2(cfg_entry: Dict[str, Any]) -> List[Dict[str, Any]]:
    """通用 H2 分段提取器：将文件按 ## 标题分段，每段作为一条向量条目。

    配置字段：
      - path: 文件路径
      - source_tag: source 字段值
      - min_section_length: 最短分段长度（字符）
      - max_section_length: 最长分段长度（超过则自动再拆分）
      - skip_sections: 跳过的章节标题列表
      - force_priority: 强制优先级（high/normal）
    """
    path = resolve_source_path(cfg_entry)
    if path is None:
        return []
    try:
        content = path.read_text(encoding='utf-8')
    except (OSError, UnicodeDecodeError) as e:
        log(f"  [{cfg_entry.get('id')}] 读取失败: {e}")
        return []

    source_tag = cfg_entry.get("source_tag", cfg_entry.get("id", "unknown"))
    # ── 唯一ID前缀：每个源用自身id的短哈希，避免多个源共享source_tag导致ID碰撞 ──
    src_unique = cfg_entry.get("id", source_tag)
    id_prefix = hashlib.md5(src_unique.encode()).hexdigest()[:8]
    min_len = cfg_entry.get("min_section_length", 80)  # 最低80字符（防碎片噪声）
    max_len = cfg_entry.get("max_section_length", 300)  # 最大300字符（更细粒度，配合Overlap）
    skip = cfg_entry.get("skip_sections", [])
    force_priority = cfg_entry.get("force_priority", "normal")

    entries = []
    lines = content.split('\n')
    current_section = "前言"
    current_body = []
    entry_num = 0

    # ── 代码块/表格保护：替换内部的\n\n为占位符 ──
    def _protect_blocks(t):
        import re
        # 保护 ``` ``` 代码块
        t = re.sub(r'(```[\s\S]*?```)', lambda m: m.group(1).replace('\n\n', '\x00\x00'), t)
        # 保护表格行块（连续以|开头的行）
        t = re.sub(r'((?:^\|.*\n?)+)', lambda m: m.group(1).replace('\n\n', '\x00\x00'), t)
        return t
    def _restore_blocks(t):
        return t.replace('\x00\x00', '\n\n')
    
    def smart_split(text: str, section_name: str, max_length: int) -> List[tuple]:
        """智能拆分：超过max_length的段落，按自然边界拆分。
        返回 List[(chunk_text, char_start, char_end)]
        """
        OVERLAP = 50  # 固定50字符重叠窗口
        text = _protect_blocks(text)
        
        if len(text) <= max_length:
            restored = _restore_blocks(text)
            return [(restored, 0, len(restored))]
        
        chunks = []  # each: (text, start, end)
        char_offset = 0  # 当前处理到的字符位置
        
        # 尝试按段落拆分（空行）
        paragraphs = text.split('\n\n')
        if len(paragraphs) > 1:
            current_chunk = []
            current_len = 0
            
            for para in paragraphs:
                para_len = len(para)
                if current_len + para_len > max_length and current_chunk:
                    chunk_text = '\n\n'.join(current_chunk)
                    chunks.append(chunk_text)
                    # Overlap: 将上一chunk末尾OVERLAP字符带到下一chunk开头
                    overlap = chunk_text[-OVERLAP:] if len(chunk_text) >= OVERLAP else chunk_text
                    current_chunk = [overlap + para]
                    current_len = len(overlap) + para_len
                else:
                    current_chunk.append(para)
                    current_len += para_len
            
            if current_chunk:
                chunks.append('\n\n'.join(current_chunk))
        else:
            # 没有段落边界，按句子拆分
            import re
            sentences = re.split(r'([。！？；\n])', text)
            current_chunk = []
            current_len = 0
            
            for part in sentences:
                part_len = len(part)
                if current_len + part_len > max_length and current_chunk:
                    chunk_text = ''.join(current_chunk)
                    chunks.append(chunk_text)
                    overlap = chunk_text[-OVERLAP:] if len(chunk_text) >= OVERLAP else chunk_text
                    current_chunk = [overlap + part]
                    current_len = len(overlap) + part_len
                else:
                    current_chunk.append(part)
                    current_len += part_len
            
            if current_chunk:
                chunks.append(''.join(current_chunk))
        
        # 恢复代码块/表格内的\n\n
        chunks = [_restore_blocks(c) for c in chunks]
        
        # 强制截断保护 + 字符位置标记
        final_chunks = []
        running_pos = 0
        for chunk in chunks:
            if len(chunk) > max_length * 1.5:
                for i in range(0, len(chunk), max_length):
                    seg = chunk[i:i+max_length]
                    final_chunks.append((seg, running_pos, running_pos + len(seg)))
                    running_pos += len(seg)
            else:
                final_chunks.append((chunk, running_pos, running_pos + len(chunk)))
                running_pos += len(chunk)
        
        return final_chunks

    def flush():
        nonlocal entry_num, current_body
        body = '\n'.join(current_body).strip()
        if len(body) < min_len:
            return
        if current_section in skip:
            return
        
        # 智能拆分超长段落（返回 (text, start, end) 元组列表）
        sub_sections = smart_split(body, current_section, max_len)
        src_path = str(path)
        
        for i, (sub_body, cstart, cend) in enumerate(sub_sections):
            entry_num += 1
            doc_id = f"{id_prefix}_{entry_num:03d}"
            title = f"{current_section[:200]}{' (' + str(i+1) + ')' if len(sub_sections) > 1 else ''}"
            entries.append({
                "id": doc_id,
                "title": title,
                "content": sub_body[:2000],
                "priority": force_priority,
                "tags": [],
                "section": current_section[:100],
                "source": source_tag,
                "source_file": src_path,
                "char_start": cstart,
                "char_end": cend,
                "chunk_index": i,
                "total_chunks": len(sub_sections),
            })

    for line in lines:
        if line.startswith('## '):
            flush()
            current_section = line.lstrip('#').strip()
            current_body = []
        else:
            current_body.append(line)
    flush()

    overlap_note = "，Overlap 50" if max_len <= 300 else ""
    log(f"  [{source_tag}] {entry_num} 条（H2 拆分，{min_len}-{max_len} 字符/段{overlap_note}）")
    return entries


# ══════════════════════════════════════════════════════════════════════
# 解析器注册表
# ══════════════════════════════════════════════════════════════════════

PARSER_REGISTRY: Dict[str, Any] = {
    "memory_entries": extract_entries_from_memory,
    "bookmark_entries": extract_entries_from_bookmarks,
    "section_h2": extract_entries_section_h2,
}


def extract_entries_from_file(cfg_entry: Dict[str, Any]) -> List[Dict[str, Any]]:
    """根据配置，选择解析器提取条目"""
    parser_name = cfg_entry.get("parser", "section_h2")
    parser_fn = PARSER_REGISTRY.get(parser_name)
    if parser_fn is None:
        log(f"  [跳过] {cfg_entry.get('id')} — 未知解析器: {parser_name}")
        return []
    if parser_name == "section_h2":
        return parser_fn(cfg_entry)
    return parser_fn()


# ══════════════════════════════════════════════════════════════════════
# 关键词提取规则
# ══════════════════════════════════════════════════════════════════════

KEYWORD_BLACKLIST = frozenset({
    "一个", "这个", "那个", "什么", "怎么", "如何", "可以", "需要",
    "进行", "通过", "使用", "以及", "还是", "没有", "不是", "就是",
    "如果", "因为", "所以", "但是", "而且", "或者", "然后", "同时",
    "已经", "所有", "这些", "那些", "每个", "其他", "当前", "相关",
    "文件", "功能", "方法", "信息", "数据", "系统", "名称", "类型",
    "来源", "状态", "配置", "部分", "方式", "情况", "内容", "描述",
    "选择", "处理", "提供", "支持", "实现", "接口", "更新", "创建",
    "定义", "设置", "获取", "返回", "输出", "输入", "运行", "启动",
})


def extract_keywords_rule(title: str, content: str, max_kw: int = 8) -> List[str]:
    """纯规则关键词提取（无网络调用）：
    - 中文词（2-6 字）
    - 英文驼峰 / 缩写 / 路径片段
    - 去重 + 黑名单过滤
    """
    text = f"{title} {content[:500]}"
    keywords = []
    # 中文 2-6 字
    for m in re.finditer(r'[\u4e00-\u9fff]{2,6}', text):
        kw = m.group()
        if kw not in KEYWORD_BLACKLIST:
            keywords.append(kw)
    # 英文驼峰 / 缩写
    for m in re.finditer(r'\b[A-Z][a-z]+(?:[A-Z][a-z]+)*\b', text):
        keywords.append(m.group())
    for m in re.finditer(r'\b[A-Z]{2,5}\b', text):
        keywords.append(m.group())
    # 路径片段
    for m in re.finditer(r'[a-z_]+\.py\b', text):
        keywords.append(m.group())
    seen = set()
    result = []
    for kw in keywords:
        if kw not in seen:
            seen.add(kw)
            result.append(kw)
    return result[:max_kw]


# ══════════════════════════════════════════════════════════════════════
# ChromaDB 操作
# ══════════════════════════════════════════════════════════════════════

def get_or_create_collection(client: PersistentClient) -> chromadb.Collection:
    try:
        return client.get_or_create_collection(name=COLLECTION_NAME, embedding_function=None)
    except (ValueError, ChromaNotFoundError):
        return client.create_collection(COLLECTION_NAME, embedding_function=None)


def import_entries(collection: chromadb.Collection, entries: Iterable[Dict[str, Any]]) -> int:
    """批量导入条目到向量库（流式处理，不构建全量中间列表）。
    跳过已存在的 ID。使用生成器输入时边遍历边 batch，避免 embedding 全量驻留。
    
    注：本函数将写入拆分为多个 batch，每个 batch 独立持写锁。
    不保证跨 batch 原子性——部分导入在下次 lazy_sync 时自动补全。
    设计上接受最终一致性，不要求事务级原子性。
    """
    # ── 加载 BGE embedding 函数（锁外执行，避免冷启动阻塞锁）──
    try:
        _embed_fn = _get_embedding_fn()
        _use_bge = callable(_embed_fn)
    except Exception as exc:
        log(f"WARN BGE 加载失败，回退默认模式: {exc}")
        _embed_fn = None
        _use_bge = False
    
    # ── 预取已有 ID 集合（锁外执行，读操作不需要写锁保护）──
    # HNSW 损坏时返回空集并告警，不阻断导入（collection.add 自动去重）
    existing_ids = set()
    try:
        _offset = 0
        _batch_size = 10000
        _max_batches = 100
        _batch_count = 0
        while _batch_count < _max_batches:
            _batch = collection.get(limit=_batch_size, offset=_offset)
            _batch_ids = _batch.get("ids", [])
            if not _batch_ids:
                break
            existing_ids.update(_batch_ids)
            _offset += len(_batch_ids)
            _batch_count += 1
            if len(_batch_ids) < _batch_size:
                break
        else:
            log(f"WARN existing_ids 预取达到熔断上限 {_max_batches} 轮，"
                f"可能 HNSW 索引损坏导致死循环")
    except (ValueError, RuntimeError) as _pe:
        _pe_str = str(_pe).lower()
        if "hnsw" in _pe_str or "corrupt" in _pe_str or "index" in _pe_str:
            log(f"ERROR HNSW 索引损坏，停止 ID 预取: {_pe}")
        else:
            log(f"WARN ID 预取异常（继续）: {_pe}")
    except Exception as _pe:
        log(f"WARN ID 预取未知异常（中止）: {_pe}")
    else:
        # pre_fetch 成功（collection.get 真实访问通过）→ HNSW 索引健康，复位熔断计数器
        _reset_hnsw_corruption_count()
    
    # ── 获取写锁（仅保护写入，不包含 embedding 计算和 ID 预取）──
    if not _lock_manager.acquire_write("vector_db", priority=5, timeout=30.0):
        log("WARN 获取向量库写锁超时，跳过本次导入")
        return 0
    
    try:
        batch_size = 64 if _use_bge else 100  # BGE 模式 batch 小一些避免 OOM
        total = 0
        skipped_nan = 0
        keyword_total = 0
        seen_ids = set()
        
        # 流式 batch 缓冲区（不构建全量 intermediate list）
        buf_ids = []
        buf_docs = []
        buf_metas = []
        
        def _build_meta(e):
            kw_list = extract_keywords_rule(e["title"], e["content"])
            nonlocal keyword_total
            keyword_total += len(kw_list)
            return {
                "id": e["id"],
                "title": e["title"],
                "priority": e["priority"],
                "tags": ",".join(e["tags"]),
                "section": e["section"],
                "source": e["source"],
                "keywords": ",".join(kw_list[:8]),
            }
        
        def _flush_batch():
            """提交当前缓冲区到向量库并清空"""
            nonlocal total, skipped_nan
            if not buf_ids:
                return
            try:
                if _use_bge:
                    batch_embs = _embed_fn(buf_docs)
                    collection.add(ids=buf_ids, documents=buf_docs, metadatas=buf_metas, embeddings=batch_embs)
                else:
                    collection.add(ids=buf_ids, documents=buf_docs, metadatas=buf_metas)
                total += len(buf_ids)
            except Exception as exc:
                err_str = str(exc)
                if "NaN" in err_str or "nan" in err_str.lower():
                    log(f"  NaN embedding 保护: 逐条回退...")
                    for i in range(len(buf_ids)):
                        try:
                            _single_doc = buf_docs[i]
                            if _use_bge:
                                _single_emb = _embed_fn([_single_doc])
                                collection.add(
                                    ids=[buf_ids[i]], documents=[_single_doc],
                                    metadatas=[buf_metas[i]], embeddings=_single_emb
                                )
                            else:
                                collection.add(
                                    ids=[buf_ids[i]], documents=[_single_doc],
                                    metadatas=[buf_metas[i]]
                                )
                            total += 1
                        except Exception:
                            skipped_nan += 1
                            log(f"  跳过 NaN 条目: {buf_ids[i]}")
                else:
                    raise
            finally:
                buf_ids.clear()
                buf_docs.clear()
                buf_metas.clear()
        
        # 流式遍历 entries（不构建全量中间列表）
        _batch_num = 0
        for e in entries:
            if e["id"] in seen_ids or e["id"] in existing_ids:
                continue
            seen_ids.add(e["id"])
            buf_ids.append(e["id"])
            buf_docs.append(e["content"])
            buf_metas.append(_build_meta(e))
            if len(buf_ids) >= batch_size:
                _flush_batch()
                _batch_num += 1
                if _batch_num % 10 == 0:
                    log(f"  checkpoint: 已提交 {total} 条 ({_batch_num} batches)")
        
        # 剩余批次
        _flush_batch()
        if _batch_num > 0:
            log(f"  checkpoint: 最终提交 {total} 条 ({_batch_num + 1} batches)")
        
        log(f"成功导入 {total} 条新条目到向量库")
        if keyword_total > 0:
            log(f"提取关键词: {keyword_total} 个")
        if skipped_nan > 0:
            log(f"WARN 跳过 NaN 条目: {skipped_nan} 个")
        return total
    finally:
        _lock_manager.release("vector_db")


def add_entry(title: str, content: str, priority: str = "normal",
              tags: List[str] = None, source: str = "MEMORY.md") -> str:
    """新增一条记忆到向量库（手动 --add 用，BGE 预计算）"""
    if tags is None:
        tags = ["手动"]
    client = get_client()
    collection = get_or_create_collection(client)
    existing = collection.get(limit=10000)
    existing_ids = set(existing.get("ids", []))
    entry_num = 1
    while f"ADDMEM_{entry_num:03d}" in existing_ids:
        entry_num += 1
    doc_id = f"ADDMEM_{entry_num:03d}"
    kw = extract_keywords_rule(title, content)
    meta = {
        "id": doc_id,
        "title": title[:200],
        "priority": priority,
        "tags": ",".join(tags),
        "section": "手动添加",
        "source": source,
        "keywords": ",".join(kw[:8]),
    }
    # BGE 预计算（与 import_entries 一致）
    doc_content = content[:2000]
    _embed_fn = _get_embedding_fn()
    if callable(_embed_fn):
        emb = _embed_fn([doc_content])
        collection.add(ids=[doc_id], documents=[doc_content], metadatas=[meta], embeddings=emb)
    else:
        collection.add(ids=[doc_id], documents=[doc_content], metadatas=[meta])
    return doc_id


# HNSW 损坏计数器（进程内内存变量，热路径无文件锁）
# 只在首次达到阈值时原子写入持久化一次，供运维诊断
_HNSW_CORRUPTION_COUNTER = BASE_DIR / "_cache" / "_hnsw_corruption_count.json"
_HNSW_CORRUPTION_THRESHOLD = 3  # 连续 3 次 count 失败 → 触发熔断警告
_hnsw_fail_count: int = 0       # 当前进程 HNSW 连续失败次数
_hnsw_fail_persisted: bool = False  # 是否已持久化（只写一次）
_hnsw_fail_lock = threading.Lock()  # 保护计数器的线程锁（仅在异常路径加锁）


def _persist_hnsw_corruption_once(count: int):
    """原子持久化 HNSW 损坏计数（仅首次达到阈值时写一次，热路径无锁）
    
    所有 IO 异常在内部吞掉，确保绝不抛出异常干扰主流程。
    """
    global _hnsw_fail_persisted
    if _hnsw_fail_persisted:
        return
    try:
        _HNSW_CORRUPTION_COUNTER.parent.mkdir(parents=True, exist_ok=True)
        tmp = _HNSW_CORRUPTION_COUNTER.with_suffix(".tmp")
        with open(tmp, 'w', encoding='utf-8') as _f:
            json.dump({"count": count, "last_seen": time.time()}, _f)
        os.replace(str(tmp), str(_HNSW_CORRUPTION_COUNTER))
        _hnsw_fail_persisted = True
    except Exception as _pe:
        log(f"WARN HNSW 损坏计数持久化失败（不影响主流程）: {_pe}")


def _reset_hnsw_corruption_count():
    """HNSW 正常时重置进程内计数器（线程安全）"""
    global _hnsw_fail_count, _hnsw_fail_persisted
    with _hnsw_fail_lock:
        _hnsw_fail_count = 0
        _hnsw_fail_persisted = False


def _increment_hnsw_fail_count() -> int:
    """原子递增 HNSW 连续失败计数，返回递增后的值（线程安全）"""
    global _hnsw_fail_count
    with _hnsw_fail_lock:
        _hnsw_fail_count += 1
        return _hnsw_fail_count


def diagnose_process_vm() -> dict:
    """诊断当前进程虚拟内存使用情况（仅日志，不阻止启动）
    
    Windows 上虚拟内存过高 ≠ 物理内存不足，但可辅助判断 mmap 膨胀。
    此函数纯诊断，无副作用。
    
    Returns:
        {"vms_mb": float, "rss_mb": float} 或 {"error": str}
    """
    try:
        import psutil as _psutil
        _proc = _psutil.Process(os.getpid())
        _mem = _proc.memory_info()
        _vms = _mem.vms / (1024 * 1024)
        _rss = _mem.rss / (1024 * 1024)
        log(f"VM诊断: VMS={_vms:.0f}MB, RSS={_rss:.0f}MB")
        if _vms > 10240:
            log(f"WARN VMS > 10GB ({_vms:.0f}MB)，可能 mmap 记账膨胀")
        return {"vms_mb": round(_vms, 1), "rss_mb": round(_rss, 1)}
    except ImportError:
        log("VM诊断: psutil 不可用，跳过（非致命）")
        return {"error": "psutil not available"}
    except Exception as _e:
        log(f"VM诊断异常(非致命): {_e}")
        return {"error": str(_e)}


def _cleanup_orphan_backups(base_dir: Path):
    """扫描并清理启动时发现的孤儿备份目录
    
    reset 操作将旧 vector_db 重命名为 vector_db.bak.<timestamp>，
    异步清理可能因系统重启/崩溃而残留。启动时扫描清理。
    """
    import shutil as _shutil
    try:
        for _p in base_dir.glob("vector_db.bak.*"):
            if _p.is_dir():
                log(f"发现孤儿备份目录: {_p.name}，清理中...")
                try:
                    _shutil.rmtree(str(_p), ignore_errors=False)
                    log(f"  已清理 {_p.name}")
                except OSError as _bak_err:
                    log(f"WARN 清理 {_p.name} 失败（残留不影响运行）: {_bak_err}")
    except PermissionError:
        pass  # 无权限遍历目录时静默跳过


def _cleanup_temp_dir(max_age_hours: float = 24):
    """清理 data/chroma_tmp 中超过 max_age_hours 的临时文件（两阶段安全删除）
    
    Phase 1: 过期文件 → 重命名为 .deleting.<timestamp>（此时数据安全，可回滚）
    Phase 2: 删除 5 分钟前标记为 .deleting 的文件（确保无活跃句柄）
    防止 TEMP 重定向后 chroma_tmp 目录无限膨胀。
    """
    _tmp = BASE_DIR / "data" / "chroma_tmp"
    if not _tmp.exists():
        return
    _now = time.time()
    _cutoff = _now - max_age_hours * 3600
    _phase2_cutoff = _now - 300  # 5 分钟前的 .deleting 文件可安全删除
    _removed = 0
    _deleted = 0
    try:
        for _f in _tmp.iterdir():
            if not _f.is_file():
                continue
            # Phase 2: 删除遗留的 .deleting 文件
            if _f.name.startswith(".deleting."):
                try:
                    if _f.stat().st_mtime < _phase2_cutoff:
                        _f.unlink()
                        _deleted += 1
                except OSError:
                    pass
                continue
            # Phase 1: 将过期文件标记为 .deleting
            try:
                if _f.stat().st_mtime < _cutoff:
                    _f.rename(_tmp / f".deleting.{_f.name}")
                    _removed += 1
            except OSError:
                pass
        if _removed > 0 or _deleted > 0:
            log(f"chroma_tmp TTL 清理: 标记 {_removed} 个, 删除 {_deleted} 个过期临时文件")
    except PermissionError:
        pass


def safe_count(collection: chromadb.Collection) -> Optional[int]:
    """安全地获取集合计数，hnsw 损坏时返回 None 并打日志

    返回:
        int  — 正常计数值
        None — HNSW 索引损坏或其他异常（调用方必须显式处理 None）
    
    熔断逻辑（进程内内存变量，threading.Lock 保护所有读写）：
    - 连续 _HNSW_CORRUPTION_THRESHOLD 次失败 → 锁定熔断状态 + 输出强警告
    - 锁定后永不自动重置（仅服务重启时重置），防止"失败→重置→再失败"死循环
    - 首次达阈值时原子持久化一次（供运维诊断）
    """
    try:
        result = collection.count()
        # 注意：仅在 count 成功时重置，永久损坏的 HNSW 不会触发重置
        _reset_hnsw_corruption_count()
        return result
    except Exception as _ce:
        _cnt = _increment_hnsw_fail_count()
        log(f"WARN collection.count() 失败 (hnsw 索引可能损坏): {_ce}")
        if _cnt >= _HNSW_CORRUPTION_THRESHOLD:
            log(f"[ERROR] HNSW 索引连续 {_cnt} 次 count 失败，索引严重损坏！"
                f"熔断已锁定。建议执行: python cnx_chroma.py --reset")
            _persist_hnsw_corruption_once(_cnt)
        return None


def _kw_fallback_query(collection, query_text, n_results, where=None):
    """关键字降级查询: 当 Chroma embedding 不可用时，按标题/内容/标签关键词匹配"""
    try:
        all_data = collection.get(limit=10000, where=where)
        docs = all_data.get("documents", []) or []
        metas = all_data.get("metadatas", []) or []
        ids = all_data.get("ids", []) or []
    except Exception as _kfe:
        log(f"WARN keyword fallback 查询失败: {_kfe}")
        return []
    if not docs:
        return []
    keywords = query_text.lower().split()
    scored = []
    for i in range(len(docs)):
        doc = (docs[i] or "").lower()
        meta = metas[i] if i < len(metas) else {}
        title = (meta.get("title", "") or "").lower()
        tags = (meta.get("tags", "") or "").lower()
        content = doc[:500]
        # 统计关键词命中
        match_count = sum(1 for kw in keywords if kw in title or kw in content or kw in tags)
        if match_count > 0:
            score = match_count / len(keywords)
            scored.append((score, doc, meta, ids[i]))
    scored.sort(key=lambda x: x[0], reverse=True)
    return scored[:n_results]


def query(collection: chromadb.Collection, query_text: str,
          n_results: int = 5, priority_filter: str = "") -> Dict:
    """向量查询 - 支持优先级加权检索
    
    优化策略(2026-05-22 v2):
    1. 混合检索: high和normal同时检索,但取不同数量
    2. high优先级加分20%(从5%提升到20%),确保核心记忆优先返回
    3. 如果high优先级有结果,至少保证1个high条目在top5中
    4. 如果指定priority_filter,只检索该优先级
    
    降级策略(v3.0):
    5. 如果Chroma embedding不可用(如ONNX模型下载失败),自动降级到关键词匹配
    """
    n_results = max(1, min(n_results, 100))
    _EMBEDDING_FAILED = False  # 标记embedding是否整体不可用
    
    # 尝试加载 BGE embedding 函数（集合是 512 维 BGE，必须用 BGE 查询）
    _bge_fn = _get_embedding_fn()
    _use_bge_query = callable(_bge_fn)  # BGE 返回可调用对象，"default" 字符串不是
    if _use_bge_query:
        _bge_query_fn = lambda txt: _bge_fn([txt]).tolist()
    else:
        _bge_query_fn = None
    
    all_entries = []
    high_entries = []
    normal_entries = []
    _ssl_keywords = ["ssl", "certificate", "verify", "download", "onnx"]
    
    # 策略1: 检索high优先级(取n_results*3,因为数量少)
    if not priority_filter or priority_filter == "high":
        try:
            _query_kwargs = {
                "n_results": n_results * 3,
                "where": {"priority": "high"},
            }
            if _use_bge_query:
                _query_kwargs["query_embeddings"] = _bge_query_fn(query_text)
            else:
                _query_kwargs["query_texts"] = [query_text]
            high_results = collection.query(**_query_kwargs)
            distances = high_results.get("distances", [[]])[0]
            for doc, meta, dist in zip(
                    high_results.get("documents", [[]])[0],
                    high_results.get("metadatas", [[]])[0],
                    distances):
                score = 1.0 - min(dist, 1.0)
                if score <= 0:
                    continue
                entry = {
                    "id": meta.get("id", "?"),
                    "score": round(score, 4),
                    "title": meta.get("title", ""),
                    "content": doc[:300] if doc else "",
                    "section": meta.get("section", ""),
                    "source": meta.get("source", ""),
                    "tags": meta.get("tags", ""),
                    "priority": "high",
                    "metadata": meta,
                }
                high_entries.append(entry)
                all_entries.append(entry)
        except Exception as e:
            err_str = str(e).lower()
            if any(kw in err_str for kw in _ssl_keywords):
                _EMBEDDING_FAILED = True
                log(f"WARN Chroma embedding 不可用 ({err_str[:60]}...), 使用关键词降级")
            # 关键词降级
            kw_results = _kw_fallback_query(collection, query_text, n_results * 3,
                                            where={"priority": "high"})
            for score, doc, meta, _id in kw_results:
                if doc:
                    entry = {
                        "id": _id,
                        "score": round(score, 4),
                        "title": meta.get("title", ""),
                        "content": doc[:300],
                        "section": meta.get("section", ""),
                        "source": meta.get("source", ""),
                        "tags": meta.get("tags", ""),
                        "priority": "high",
                        "metadata": meta,
                    }
                    high_entries.append(entry)
                    all_entries.append(entry)
    
    # 策略2: 检索normal(取n_results*5,因为数量多且容易命中)
    if not priority_filter or priority_filter == "normal":
        where_clause = {"priority": "normal"} if not priority_filter else None
        try:
            if not _EMBEDDING_FAILED:
                _query_kwargs = {
                    "n_results": n_results * 5,
                    "where": where_clause,
                }
                if _use_bge_query:
                    _query_kwargs["query_embeddings"] = [_bge_fn([query_text])]
                else:
                    _query_kwargs["query_texts"] = [query_text]
                normal_results = collection.query(**_query_kwargs)
                distances = normal_results.get("distances", [[]])[0]
                for doc, meta, dist in zip(
                        normal_results.get("documents", [[]])[0],
                        normal_results.get("metadatas", [[]])[0],
                        distances):
                    score = 1.0 - min(dist, 1.0)
                    if score <= 0:
                        continue
                    entry = {
                        "id": meta.get("id", "?"),
                        "score": round(score, 4),
                        "title": meta.get("title", ""),
                        "content": doc[:300] if doc else "",
                        "section": meta.get("section", ""),
                        "source": meta.get("source", ""),
                        "tags": meta.get("tags", ""),
                        "priority": meta.get("priority", "normal"),
                        "metadata": meta,
                    }
                    normal_entries.append(entry)
                    all_entries.append(entry)
            else:
                raise RuntimeError("skip")
        except Exception as e:
            # 嵌入失败或_EMBEDDING_FAILED → 关键词降级
            kw_results = _kw_fallback_query(collection, query_text, n_results * 5,
                                            where=where_clause)
            for score, doc, meta, _id in kw_results:
                if doc:
                    entry = {
                        "id": _id,
                        "score": round(score, 4),
                        "title": meta.get("title", ""),
                        "content": doc[:300],
                        "section": meta.get("section", ""),
                        "source": meta.get("source", ""),
                        "tags": meta.get("tags", ""),
                        "priority": meta.get("priority", "normal"),
                        "metadata": meta,
                    }
                    normal_entries.append(entry)
                    all_entries.append(entry)
            if not all_entries and not _EMBEDDING_FAILED:
                return {"total": 0, "entries": [], "error": str(e)}
    
    # 策略3: 优先级加权排序
    # high优先级加分20%,确保核心记忆优先
    for entry in all_entries:
        if entry["priority"] == "high":
            entry["score"] = round(entry["score"] + 0.20, 4)  # 从0.05提升到0.20
    
    # 策略4: 如果high有结果,确保至少1个high在top n_results中
    if high_entries and n_results >= 1:
        # 找出最高的high条目
        best_high = max(high_entries, key=lambda x: x["score"])
        # 检查是否已在top n_results
        all_entries.sort(key=lambda x: x["score"], reverse=True)
        top_n = all_entries[:n_results]
        has_high_in_top = any(e["priority"] == "high" for e in top_n)
        
        if not has_high_in_top and len(all_entries) > n_results:
            # 强制插入最好的high条目到top n_results
            # 替换掉top n_results中score最低的normal条目
            lowest_in_top = min(top_n, key=lambda x: x["score"])
            if lowest_in_top["priority"] != "high" and best_high["score"] >= lowest_in_top["score"] - 0.10:
                # 只有当best_high与lowest差距不超过0.10时才替换
                idx = all_entries.index(lowest_in_top)
                all_entries[idx] = best_high
    
    # 最终排序
    all_entries.sort(key=lambda x: x["score"], reverse=True)
    final_entries = all_entries[:n_results]
    
    # ── 向量命中统计 ──
    try:
        from _vector_stats import record_hit, record_miss
        if final_entries:
            record_hit()
        else:
            record_miss()
    except Exception:
        pass  # 统计模块未就绪时静默
    
    return {"total": len(final_entries), "entries": final_entries}


def show_stats(collection: chromadb.Collection) -> None:
    """打印统计信息（兼容Windows GBK终端，使用ASCII标识替代emoji）"""
    total = safe_count(collection)
    print(f"Collection: {COLLECTION_NAME}")
    print(f"存储位置:   {BASE_DIR / 'vector_db'}")
    try:
        all_metas = collection.get(limit=10000).get("metadatas", [])
    except Exception as _ge:
        log(f"WARN collection.get() 失败: {_ge}")
        all_metas = []
    from collections import Counter
    source_counter = Counter()
    priority_counter = Counter()
    for m in all_metas:
        src = m.get("source", "未知") if m else "未知"
        pri = m.get("priority", "normal") if m else "normal"
        source_counter[src] += 1
        priority_counter[pri] += 1
    _total_val = total if isinstance(total, int) else 0
    for src, cnt in source_counter.most_common():
        pct = cnt / _total_val * 100 if _total_val > 0 else 0
        print(f"  {src}: {cnt} 条 ({pct:.0f}%)")
    print(f"\n按优先级分布:")
    for pri, cnt in priority_counter.most_common():
        icon = "[HIGH]" if pri == "high" else "     "
        try:
            print(f"  {icon} {pri}: {cnt} 条")
        except UnicodeEncodeError:
            safe_line = f"  {icon} {pri}: {cnt} 条".encode('ascii', errors='replace').decode('ascii')
            print(safe_line)


def demo_query(collection: chromadb.Collection) -> None:
    """展示查询示例（兼容Windows GBK终端）"""
    log("运行查询示例...")
    for q in ["向量化", "端口速查", "BGE 模型"]:
        result = query(collection, q, n_results=2)
        try:
            print(f"\n[查询] \"{q}\" → {result['total']} 条结果")
        except UnicodeEncodeError:
            safe_line = f"\n[查询] \"{q}\" → {result['total']} 条结果".encode('ascii', errors='replace').decode('ascii')
            print(safe_line)
        for e in result["entries"][:2]:
            print(f"   [{e['score']:.3f}] {e['title'][:60]}")


# ══════════════════════════════════════════════════════════════════════
# 配置驱动遍历
# ══════════════════════════════════════════════════════════════════════

def get_all_configured_entries() -> Iterable[Dict[str, Any]]:
    """遍历配置中所有 enabled 的源，逐个 yield 条目（生成器，不构建全量列表）。
    
    每个源处理完后打印条目计数诊断，便于发现 chunk 爆炸异常。
    """
    sources = load_vectorize_config()
    for src in sources:
        if not src.get("enabled", False):
            log(f"  [跳过] {src.get('id')} (disabled)")
            continue
        path = resolve_source_path(src)
        if path is None:
            log(f"  [跳过] {src.get('id')} — 无效路径")
            continue
        try:
            path_exists = path.exists()
        except OSError:
            log(f"  [跳过] {src.get('id')} — 路径不可达: {path}")
            continue
        if not path_exists:
            log(f"  [跳过] {src.get('id')} — 文件不存在: {path}")
            continue
        log(f"  [处理] {src.get('id')} → {path.name}")
        entries = extract_entries_from_file(src)
        count = 0
        for e in entries:
            count += 1
            yield e
        log(f"    → 源 {src.get('id')} 产出 {count} 个条目"
            f"{' [WARN 超过 1000]' if count > 1000 else ''}")
        if count > 5000:
            log(f"    → ⚠️ 源 {src.get('id')} 条目数异常 ({count})，"
                f"可能是 chunk 分割爆炸，请检查分隔符配置")


def get_entries_for_source(src_id: str) -> List[Dict[str, Any]]:
    """获取指定源（即使 disabled）的所有条目"""
    sources = load_vectorize_config()
    for src in sources:
        if src.get("id") == src_id:
            path = resolve_source_path(src)
            if path is not None and path.exists():
                return extract_entries_from_file(src)
            return []
    return []


# ══════════════════════════════════════════════════════════════════════
# 后台索引同步
# ══════════════════════════════════════════════════════════════════════

def _probe_hnsw_worker(base_dir: str):
    """HNSW 健康检查子进程工作函数（独立进程内执行）"""
    import sys
    sys.path.insert(0, base_dir)
    from tools.cnx_chroma import get_client, get_or_create_collection
    c = get_client()
    col = get_or_create_collection(c)
    col.count()
    print("HEALTH_OK")


def check_vector_db_health(collection_name: str = COLLECTION_NAME,
                           timeout: float = 30.0) -> Tuple[bool, str]:
    """启动时向量库健康检查 — 进程级隔离校验 HNSW 索引是否可读

    用于启动探针（Startup Probe），防止 HNSW 物理损坏导致"重启→OOM→崩溃"风暴。
    使用 subprocess Popen 在独立进程中执行 count()，超时后 SIGTERM→2s→SIGKILL 三级终止。

    Args:
        collection_name: 集合名称（仅用于日志）
        timeout: 超时秒数（默认 30s），超时视为健康检查失败

    Returns:
        (True, "ok") 或 (False, "错误描述或超时")
    """
    import subprocess
    import signal as _signal
    import sys as _sys

    _base_dir = str(BASE_DIR)
    _tools_dir = str(Path(__file__).resolve().parent)
    _proc = subprocess.Popen(
        [_sys.executable, "-c",
         "import sys; "
         "sys.path.insert(0," + repr(_base_dir) + "); "
         "sys.path.insert(0," + repr(_tools_dir) + "); "
         "from tools.cnx_chroma import _probe_hnsw_worker; "
         "_probe_hnsw_worker(" + repr(_base_dir) + ")"],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        text=True, start_new_session=True,
    )
    try:
        _stdout, _stderr = _proc.communicate(timeout=timeout)
        if _proc.returncode == 0 and "HEALTH_OK" in _stdout:
            return True, "ok"
        _err = (_stderr or _stdout or "").strip()[:200] or f"exit code {_proc.returncode}"
        return False, f"健康检查失败: {_err}"
    except subprocess.TimeoutExpired:
        # 三级终止：SIGTERM 进程组 → 2s 等待 → SIGKILL 进程组
        _pgid = os.getpgid(_proc.pid)
        try:
            os.killpg(_pgid, signal.SIGTERM)
            _proc.wait(timeout=2)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(_pgid, signal.SIGKILL)
            except Exception:
                pass
            _proc.wait(timeout=5)
        except ProcessLookupError:
            pass  # 进程已自然退出
        return False, f"Health check timeout ({timeout}s) — 进程组已强制终止"
    except MemoryError:
        try:
            os.killpg(os.getpgid(_proc.pid), signal.SIGKILL)
        except Exception:
            _proc.kill()
        _proc.wait(timeout=5)
        return False, "MemoryError — 子进程 OOM（虚拟内存超限）"
    except Exception as _he:
        try:
            os.killpg(os.getpgid(_proc.pid), signal.SIGKILL)
        except Exception:
            try:
                _proc.kill()
            except Exception:
                pass
        return False, f"健康检查异常: {_he}"


def reset_hnsw_circuit_breaker(verify: bool = True) -> bool:
    """手动重置 HNSW 熔断器 — 运维接口，确认 HNSW 已修复后调用

    使用场景：HNSW 索引已通过 --reset 或其他方式修复后，手动清空熔断计数。
    默认执行一次健康校验（probe），失败则拒绝重置，防止误操作过早清除熔断。

    Args:
        verify: 重置前是否执行健康校验（默认 True）

    Returns:
        True — 重置成功
        False — probe 失败，重置被拒绝
    """
    if verify:
        _ok, _msg = check_vector_db_health()
        if not _ok:
            log(f"[WARN] HNSW 熔断重置被拒绝 — 健康检查未通过: {_msg}")
            return False
    global _hnsw_fail_count, _hnsw_fail_persisted
    with _hnsw_fail_lock:
        _hnsw_fail_count = 0
        _hnsw_fail_persisted = False
    log("[INFO] HNSW 熔断器已手动重置（计数器归零）")
    return True


def _trigger_assoc_sync(auto_index_script: Path) -> None:
    """后台触发 _auto_index.py --sync"""
    import subprocess, datetime
    tmp_path = BASE_DIR / "_cache" / f".sync_{datetime.datetime.now().strftime('%H%M%S')}"
    try:
        env = os.environ.copy()
        env["PYTHONIOENCODING"] = "utf-8"
        with open(str(tmp_path), 'w', encoding='utf-8') as f:
            ret = subprocess.call(
                [sys.executable, str(auto_index_script), "--sync"],
                stdout=f, stderr=subprocess.DEVNULL, timeout=120, env=env
            )
        if ret == 0:
            with open(str(tmp_path), 'r', encoding='utf-8') as f:
                for line in f:
                    if any(kw in line for kw in ['映射', '同步', '覆盖', '缺失', '完成', '新增']):
                        log(f"    {line.strip()}")
        else:
            log(f"  [索引同步] 警告: 退出码 {ret}")
    except subprocess.TimeoutExpired:
        log("  [索引同步] 超时（120s），跳过")
    except Exception as ex:
        log(f"  [索引同步] 跳过: {ex}")
    finally:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except Exception:
                pass


# ══════════════════════════════════════════════════════════════════════
# 入口
# ══════════════════════════════════════════════════════════════════════

def main():
    parser = argparse.ArgumentParser(description="CFA 向量化核心 - ChromaDB 集成")
    parser.add_argument("--init", action="store_true", help="增量更新向量库（不删除已有数据）")
    parser.add_argument("--reset", action="store_true", help="完全重置向量库（删除后重建）")
    parser.add_argument("--query", type=str, default="", help="查询向量库")
    parser.add_argument("--add", type=str, nargs=2, metavar=("TITLE", "CONTENT"),
                        help="新增一条记忆到向量库")
    parser.add_argument("--stats", action="store_true", help="查看统计")
    parser.add_argument("--demo", action="store_true", help="体验向量检索效果")
    parser.add_argument("--priority-filter", type=str, default="",
                        choices=["", "high", "normal"],
                        help="仅查询某优先级（配合 --query）")
    parser.add_argument("--n-results", type=int, default=5,
                        help="返回结果数（默认 5）")
    parser.add_argument("--list-sources", action="store_true", help="列出所有配置的向量化源")
    parser.add_argument("--update-source", type=str, default=None,
                        help="更新指定源的向量条目（删除旧条目后从源文件重新导入）")
    parser.add_argument("--debug", action="store_true", help="启用 DEBUG 级别日志")
    args = parser.parse_args()

    if args.debug:
        logging.basicConfig(level=logging.DEBUG, stream=sys.stderr)
    else:
        logging.basicConfig(level=logging.WARNING, stream=sys.stderr)

    start = time.time()
    auto_index_script = BASE_DIR / "tools" / "_auto_index.py"

    all_srcs = load_vectorize_config()
    client = get_client()

    # 启动时清理孤儿备份目录
    _cleanup_orphan_backups(BASE_DIR)

    # --reset
    if args.reset:
        # 并发保护：检查当前是否存在活跃 client 连接
        log("⚠️ 重置操作仅限维护窗口执行，执行期间向量库不可用")
        try:
            _pre_check = safe_count(get_or_create_collection(client))
            if _pre_check is not None and _pre_check > 0:
                log(f"当前向量库有 {_pre_check} 条记录，重置将删除全部数据")
                if _pre_check > 100000:
                    log("WARN 向量库较大，重置耗时可能较长")
        except Exception as _pre_err:
            log(f"WARN 重置前检查失败（不影响主流程）: {_pre_err}")
        log("重置向量库...(Step1/4: 逻辑删除 Collection)")
        try:
            client.delete_collection(COLLECTION_NAME)
            log("已删除旧 Collection")
        except (ValueError, ChromaNotFoundError):
            log("旧 Collection 不存在")
        # Step 2: 物理目录 rename 软删除（代替直接 rmtree，保证可回滚）
        _db_path = BASE_DIR / "vector_db"
        _bak_path = BASE_DIR / f"vector_db.bak.{int(time.time())}"
        if _db_path.exists():
            import shutil as _shutil
            try:
                _shutil.move(str(_db_path), str(_bak_path))
                log(f"Step2/4: 旧目录已重命名到 {_bak_path.name}（软删除，可回滚）")
            except Exception as _mv_err:
                log(f"WARN 重命名 vector_db 目录失败: {_mv_err}，尝试直接删除...")
                try:
                    _shutil.rmtree(str(_db_path), ignore_errors=False)
                    log("已直接删除 vector_db 目录")
                except OSError as _force_rm_err:
                    log(f"ERROR 物理清理失败: {_force_rm_err}，请手动删除 {_db_path}")
                    raise
        # Step 3: 重新获取 client（旧 client 持有的 mmap 已释放）
        log("Step3/4: 重建空 client + collection...")
        try:
            client = get_client()
            collection = get_or_create_collection(client)
            log("Step3/4: 新 client 初始化成功")
        except Exception as _new_client_err:
            log(f"ERROR 新 client 初始化失败，尝试恢复备份...")
            if _bak_path.exists() and not _db_path.exists():
                try:
                    _shutil.move(str(_bak_path), str(_db_path))
                    log(f"已从 {_bak_path.name} 恢复 vector_db 目录")
                except Exception as _restore_err:
                    log(f"ERROR 恢复备份也失败: {_restore_err}")
            raise
        # Step 4: 新 client 正常工作后，异步清理备份目录
        import threading as _thr
        def _cleanup_bak(bak_path, delay=5):
            import time as _t
            _t.sleep(delay)
            try:
                import shutil as _s
                _s.rmtree(str(bak_path), ignore_errors=False)
                log(f"Step4/4: 备份目录 {bak_path.name} 已清理")
            except Exception as _cln_err:
                log(f"WARN 备份目录清理失败: {_cln_err}，请手动删除 {bak_path}")
        _cleanup_thread = _thr.Thread(target=_cleanup_bak, args=(_bak_path,), daemon=True)
        _cleanup_thread.start()
        # 继续到 import_entries
        all_entries = get_all_configured_entries()
        try:
            import_entries(collection, all_entries)
        except Exception as _ie:
            log(f"WARN 重置后 import_entries 仍失败: {_ie}")
        _trigger_assoc_sync(auto_index_script)
        elapsed = time.time() - start
        _final_count = safe_count(collection)
        log(f"重置完成，总条目数: {_final_count}，耗时: {elapsed:.1f}s")
        # safe_count 验证：重置后应有记录
        if _final_count is None:
            log(f"WARN safe_count 返回 None，索引可能损坏，建议重新 --reset")
        elif _final_count == 0:
            log(f"WARN safe_count 返回 0，重置后向量库为空，数据可能未导入")

    # --init
    elif args.init:
        collection = get_or_create_collection(client)
        existing_count = safe_count(collection)
        log(f"向量库已有 {existing_count} 条记录，开始增量更新...")
        all_entries = get_all_configured_entries()
        try:
            imported = import_entries(collection, all_entries)
        except DuplicateIDError:
            log("WARN 部分条目已存在（去重截断），跳过重复导入")
            imported = 0
        except Exception as _ie:
            log(f"WARN import_entries 失败: {_ie}（已跳过，数据未丢失）")
            imported = 0
        _trigger_assoc_sync(auto_index_script)
        elapsed = time.time() - start
        _final_count = safe_count(collection)
        log(f"增量更新完成，新增 {imported} 条，总条目数: {_final_count}，耗时: {elapsed:.1f}s")
        if _final_count is not None and existing_count is not None and _final_count < existing_count:
            log(f"WARN 增量更新后条目数减少 ({existing_count}→{_final_count})，可能发生了数据丢失")
        elif _final_count is None:
            log(f"WARN safe_count 返回 None，索引可能损坏")

    # --query
    elif args.query:
        collection = get_or_create_collection(client)
        result = query(collection, args.query, n_results=args.n_results,
                       priority_filter=args.priority_filter or None)
        print(f"\n[查询] \"{args.query}\"")
        if args.priority_filter:
            print(f"   过滤: priority={args.priority_filter}")
        print(f"{'='*50}")
        if result["total"] == 0:
            print("  无结果")
        else:
            for i, entry in enumerate(result["entries"]):
                score_bar = "█" * int(entry["score"] * 20)
                print(f"\n[{i+1}] score={entry['score']:.4f} {score_bar}")
                print(f"    ID: {entry['metadata'].get('id', '?')}")
                print(f"    来源: {entry['metadata'].get('source', '?')} "
                      f"| 标签: {entry['metadata'].get('tags', '无')}"
                      f"| 优先级: {entry['metadata'].get('priority', 'normal')}")
                print(f"    标题: {entry['metadata'].get('title', '无')}")
                print(f"    内容: {entry['content'][:300]}")
        elapsed = time.time() - start
        print(f"\n  耗时: {elapsed:.2f}s")

    # --list-sources
    elif args.list_sources:
        list_configured_sources()

    # --add
    elif args.add:
        title, content = args.add
        doc_id = add_entry(title, content)
        print(f"[OK] 已添加: {title} ({doc_id})")

    # --update-source
    elif args.update_source:
        src_id = args.update_source
        collection = get_or_create_collection(client)
        src_cfg = None
        for s in all_srcs:
            if s.get("id") == src_id:
                src_cfg = s
                break
        if src_cfg is None:
            log(f"错误: 未找到源 '{src_id}'，可用: {[s.get('id') for s in all_srcs]}")
            sys.exit(1)
        source_tag = src_cfg.get("source_tag", src_id)
        try:
            old = collection.get(where={"source": source_tag})
            old_ids = old.get("ids", [])
            if old_ids:
                collection.delete(ids=old_ids)
                log(f"已删除 {len(old_ids)} 条旧条目 (source={source_tag})")
        except Exception as e:
            log(f"删除旧条目时出错: {e}")
        entries = extract_entries_from_file(src_cfg)
        imported = import_entries(collection, entries)
        _trigger_assoc_sync(auto_index_script)
        log(f"更新完成: 源 '{src_id}' 导入 {imported} 条")

    # --stats
    elif args.stats:
        collection = get_or_create_collection(client)
        show_stats(collection)

    # --demo
    elif args.demo:
        collection = get_or_create_collection(client)
        show_stats(collection)
        demo_query(collection)

    else:
        parser.print_help()
        print("\n[提示] 首次使用: python cnx_chroma.py --init")
        print("   查询测试: python cnx_chroma.py --demo")


def list_configured_sources():
    sources = load_vectorize_config()
    print(f"\n[列表] 向量化源配置 ({len(sources)} 个)")
    print(f"{'='*70}")
    print(f"{'状态':<10} {'ID':<35} {'解析器':<18} {'大小':<8}")
    print(f"{'-'*10} {'-'*35} {'-'*18} {'-'*8}")
    for src in sources:
        status = "[启用]" if src.get("enabled", False) else "[暂停]"
        pid = src.get("id", "?")
        prs = src.get("parser", "?")
        fp = resolve_source_path(src)
        sz = ""
        if fp and fp.exists():
            try:
                sz = f"{fp.stat().st_size // 1024}KB"
            except OSError:
                sz = "?"
        print(f"{status:<10} {pid:<35} {prs:<18} {sz:<8}")
    print()





if __name__ == "__main__":
    try:
        main()
    except Exception as _e:
        import sys as _sys
        print(f"FATAL: cnx_chroma.py 崩溃: {_e}", file=_sys.stderr)
        import traceback as _tb
        _tb.print_exc(file=_sys.stderr)
        _sys.exit(1)
