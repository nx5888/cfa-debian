#!/usr/bin/env python3
# encoding: utf-8
"""
_vectorize_sources_cli.py — BGE 向量化子进程封装（CLI 入口）

目的：将 BGE/PyTorch 加载隔离到子进程，避免 GUI 主进程 VM 膨胀。
被 _gui_server.py 的 _vectorize_all_sources_to_collection() 以 subprocess.run 调用。

用法：
    deps_tools/python/python.exe tools/_vectorize_sources_cli.py --collection <name>

退出码：
    0  成功
    1  配置/文件错误
    2  BGE 加载失败
    3  ChromaDB 写入失败
"""

import sys, os, json, argparse
from pathlib import Path

# ═══ CFA 依赖自举 ═══
_mydir = os.path.dirname(os.path.abspath(__file__))
_boot = os.path.join(_mydir, '..', 'deps_tools', '_bootstrap.py')
if os.path.exists(_boot):
    exec(open(_boot, encoding='utf-8').read())

# ── BGE 默认启用 ──
os.environ.setdefault("CFA_USE_BGE", "1")

# ── MEMORY_DIR 推断（与 _gui_server.py 一致） ──
MEMORY_DIR = Path(__file__).resolve().parent.parent  # tools/.. → _memory_


def _main():
    parser = argparse.ArgumentParser(description="BGE 向量化子进程")
    parser.add_argument("--collection", default="documents",
                        help="ChromaDB 集合名（默认 documents）")
    parser.add_argument("--config", default=None,
                        help="配置 JSON 路径（默认 _vectorize_config.json）")
    args = parser.parse_args()

    collection_name = args.collection
    config_path = Path(args.config) if args.config else MEMORY_DIR / "_vectorize_config.json"

    # ── 步骤 0: 加载 BGE（子进程加载，主进程不受影响） ──
    try:
        from _vector_index_task import _load_embedding_fn
        bge_fn, bge_dim = _load_embedding_fn()
        # 写 stderr 让父进程可以捕获日志（同步模式，line-buffered）
        print(f"[向量化子进程] BGE 模型加载成功: dim={bge_dim}", file=sys.stderr, flush=True)
    except Exception as e:
        print(f"[向量化子进程] BGE 加载失败: {e}", file=sys.stderr, flush=True)
        return 2

    # ── 步骤 1: 连接 ChromaDB ──
    try:
        from _chroma_concurrent import get_chroma_client
        client = get_chroma_client()
        collection = client.get_or_create_collection(
            collection_name,
            metadata={"hnsw:space": "cosine"}
        )
    except Exception as e:
        print(f"[向量化子进程] ChromaDB 连接失败: {e}", file=sys.stderr, flush=True)
        return 3

    # ── 步骤 2: 维度校验 ──
    try:
        existing_metadata = collection.metadata
        if existing_metadata and existing_metadata.get("dimension") is not None:
            existing_dim = existing_metadata["dimension"]
            if existing_dim != bge_dim:
                print(
                    f"[向量化子进程] 维度不匹配: 集合={existing_dim}, BGE={bge_dim}",
                    file=sys.stderr, flush=True,
                )
                return 3
    except Exception as e:
        print(f"[向量化子进程] 维度校验失败: {e}", file=sys.stderr, flush=True)
        return 3

    # ── 步骤 3: 读取配置 ──
    if not config_path.exists():
        print(f"[向量化子进程] 配置不存在（跳过）: {config_path}", file=sys.stderr, flush=True)
        return 0  # 非错误，只是无配置

    with open(config_path, 'r', encoding='utf-8') as f:
        config = json.load(f)

    sources = config.get("sources", [])
    enabled_sources = [s for s in sources if s.get("enabled", True)]

    if not enabled_sources:
        print("[向量化子进程] 无启用源（跳过）", file=sys.stderr, flush=True)
        return 0

    # ── 步骤 4: 收集 md 文件 ──
    all_docs = []  # list of (content, metadata_dict, id_str)
    total_docs = 0

    for source in enabled_sources:
        source_path = source.get("path", "")
        if not source_path:
            continue

        path = Path(source_path)
        if not path.is_absolute():
            path = MEMORY_DIR / source_path

        if not path.exists():
            print(f"[向量化子进程] 路径不存在（跳过）: {source_path}", file=sys.stderr, flush=True)
            continue

        try:
            if path.is_file() and path.suffix == '.md':
                content = None
                for encoding in ['utf-8', 'gbk', 'gb2312', 'latin-1']:
                    try:
                        with open(path, 'r', encoding=encoding) as f:
                            content = f.read()
                        break
                    except (UnicodeDecodeError, LookupError):
                        continue

                if content is not None:
                    from datetime import datetime
                    all_docs.append((
                        content,
                        {"source": str(path), "indexed_at": datetime.now().isoformat()},
                        str(path)
                    ))
                    total_docs += 1

            elif path.is_dir():
                md_files = list(path.rglob("*.md"))
                for md_file in md_files:
                    try:
                        content = None
                        for encoding in ['utf-8', 'gbk', 'gb2312', 'latin-1']:
                            try:
                                with open(md_file, 'r', encoding=encoding) as f:
                                    content = f.read()
                                break
                            except (UnicodeDecodeError, LookupError):
                                continue

                        if content is not None:
                            from datetime import datetime
                            all_docs.append((
                                content,
                                {"source": str(md_file), "indexed_at": datetime.now().isoformat()},
                                str(md_file)
                            ))
                            total_docs += 1
                    except Exception as e:
                        print(f"[向量化子进程] 读取失败（跳过）{md_file}: {e}", file=sys.stderr, flush=True)
        except Exception as e:
            print(f"[向量化子进程] 处理源失败（跳过）{source_path}: {e}", file=sys.stderr, flush=True)

    if not all_docs:
        print("[向量化子进程] 没有可向量化的文档", file=sys.stderr, flush=True)
        return 0

    print(f"[向量化子进程] 共收集 {len(all_docs)} 个文档，开始批量编码", file=sys.stderr, flush=True)

    # ── 步骤 5: 批量编码 + 批量写入 ──
    BATCH_ENCODE = 64
    failed_count = 0
    done_count = 0
    all_docs.sort(key=lambda x: len(x[0]))  # 按文本长度排序

    for batch_start in range(0, len(all_docs), BATCH_ENCODE):
        batch = all_docs[batch_start:batch_start + BATCH_ENCODE]
        batch_texts = [doc[0] for doc in batch]
        batch_metadatas = [doc[1] for doc in batch]
        batch_ids = [doc[2] for doc in batch]

        try:
            batch_embs = bge_fn(batch_texts)
            collection.add(
                embeddings=batch_embs,
                documents=batch_texts,
                metadatas=batch_metadatas,
                ids=batch_ids
            )
            done_count += len(batch)
        except Exception as e:
            print(f"[向量化子进程] 批次 {batch_start} 失败: {e}", file=sys.stderr, flush=True)
            # 退化策略：逐条重试
            for idx, (text, meta, doc_id) in enumerate(batch):
                try:
                    emb = bge_fn([text])[0]
                    collection.add(
                        embeddings=[emb],
                        documents=[text],
                        metadatas=[meta],
                        ids=[doc_id]
                    )
                    done_count += 1
                except Exception as e2:
                    print(f"[向量化子进程] 文档 {doc_id} 失败（跳过）: {e2}", file=sys.stderr, flush=True)
                    failed_count += 1

        print(f"[向量化子进程] 进度: {done_count}/{len(all_docs)}", file=sys.stderr, flush=True)

    print(f"[向量化子进程] 完成: {done_count} 成功, {failed_count} 失败", file=sys.stderr, flush=True)
    return 1 if failed_count == len(all_docs) else 0


if __name__ == "__main__":
    sys.exit(_main())
