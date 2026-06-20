#!/usr/bin/env python3
"""
向量化后台索引任务 — 由 _gui_server.py 的 /api/vector/index/start 触发

环境变量：
  - CFA_USE_BGE (可选，默认启用): 设为 "0"/"false"/"no" 可禁用 BGE 模型加载
  - BGE 模型文件位于 deps_tools/models/bge-small-zh-v1.5/ (离线已下载)
  - sentence_transformers 安装于 deps_tools/_site/ (start_gui.py 自举加载)
"""
import os, sys, json, time, uuid, threading, hashlib, logging

# ── 环境变量自举：模块级确保无论谁调用都默认启用 BGE ──
os.environ.setdefault("CFA_USE_BGE", "1")
from pathlib import Path
from datetime import datetime
from typing import Optional, Callable
from functools import partial
import numpy as np

logger = logging.getLogger("CFA-GUI")

# ─── 全局索引状态 ───
_index_lock = threading.Lock()
_index_task = {
    "task_id": None,
    "running": False,
    "cancel_flag": False,
    "total": 0, "done": 0, "failed": 0, "skipped": 0,
    "failed_docs": [],
    "start_time": None, "end_time": None,
    "error": None
}

MEMORY_DIR = Path(__file__).resolve().parent.parent  # D:\_memory_\tools -> D:\_memory_
BATCH_SIZE = 32          # 最大文档数/批
BATCH_BUDGET_BYTES = 50 * 1024 * 1024  # 单批最大原始文本字节数（50MB）
MAX_FILE_SIZE_MB = 10
RETRY_MAX = 2


def _compute_full_hash(path: Path) -> str:
    """分块计算文件完整 SHA256（避免大文件一次性读入内存）"""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            chunk = f.read(65536)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()

# ─── Embedding 函数（BGE 强制，完全规避 ONNX 下载 SSL 问题） ───
# ONNX 模型下载 SSL 失败是已知问题（DEVELOP.md），不再降级默认 embedding。
# BGE 模型离线已下载 bge-small-zh-v1.5，维度从模型动态获取。
_embed_fn: Optional[Callable] = None  # type: ignore
_embed_dim: Optional[int] = None       # 模型维度，加载后动态设置
_embed_load_failed: bool = False       # 加载失败标志，防止无限重试
_embed_fn_lock = threading.Lock()


def _load_embedding_fn() -> tuple:  # -> (Callable, int)
    """加载 BGE embedding 函数，失败则抛异常（Fail-Fast）。

    BGE 模型为离线已下载的 bge-small-zh-v1.5，无需远程下载。
    必须设置环境变量 CFA_USE_BGE=1 且模型文件存在才能加载成功。

    Returns:
        (embed_fn, dimension) 元组
    """
    global _embed_fn, _embed_dim, _embed_load_failed
    if _embed_fn is not None and _embed_dim is not None:
        return _embed_fn, _embed_dim
    if _embed_load_failed:
        raise RuntimeError("BGE 模型之前已加载失败，不再重试。请修复后重启进程")

    with _embed_fn_lock:
        if _embed_fn is not None and _embed_dim is not None:
            return _embed_fn, _embed_dim
        if _embed_load_failed:
            raise RuntimeError("BGE 模型之前已加载失败，不再重试。请修复后重启进程")

        raw_val = os.environ.get("CFA_USE_BGE", "")
        logger.info(f"[向量索引] CFA_USE_BGE = {repr(raw_val)}")
        use_bge = raw_val.strip().lower() in ("1", "true", "yes")
        if not use_bge:
            raise RuntimeError(
                "BGE 模型未启用：必须设置环境变量 CFA_USE_BGE=1 才能执行向量化。"
                "详见 AGENTS_L0_DEV_REF.md「向量库使用-排障」"
            )

        bge_path = MEMORY_DIR / "deps_tools" / "models" / "bge-small-zh-v1.5"
        if not bge_path.exists():
            raise RuntimeError(
                f"BGE 模型目录不存在: {bge_path}"
            )
        if not (bge_path / "model.safetensors").exists():
            raise RuntimeError(
                f"BGE 模型文件缺失: {bge_path / 'model.safetensors'}"
            )

        try:
            from sentence_transformers import SentenceTransformer
            device = os.environ.get("CFA_EMBED_DEVICE", "cpu")
            # 设备白名单校验
            if device not in ("cpu", "cuda", "mps"):
                raise RuntimeError(
                    f"不支持的设备: {device!r}，仅接受 cpu/cuda/mps"
                )
            if device == "cuda":
                try:
                    import torch
                    if not torch.cuda.is_available():
                        raise RuntimeError("指定了 device=cuda 但 CUDA 不可用")
                except ImportError:
                    pass  # 无 torch 则跳过 GPU 检查，后续 ST 会报更明确错误
            bs = int(os.environ.get("CFA_EMBED_BATCH_SIZE", str(BATCH_SIZE)))
            model = SentenceTransformer(str(bge_path), device=device, trust_remote_code=False)
            _embed_dim = model.get_sentence_embedding_dimension()
            # BGE 用于检索需 L2 归一化；batch_size 从环境变量可配
            _embed_fn = partial(model.encode, batch_size=bs, normalize_embeddings=True)
            logger.info(f"[向量索引] BGE 模型加载成功: device={device}, "
                        f"dim={_embed_dim}, batch_size={bs}")

            # 冒烟测试：单次 encode 验证模型输出有效（后台线程执行，不阻塞主线程）
            _smoke = model.encode(["测"], normalize_embeddings=True)
            if not hasattr(_smoke, 'shape') or _smoke.shape[0] != 1 or _smoke.shape[1] != _embed_dim:
                raise RuntimeError(
                    f"BGE 模型冒烟测试失败：模型={bge_path}, "
                    f"CFA_USE_BGE={os.environ.get('CFA_USE_BGE', '未设')}, "
                    f"输出 shape={getattr(_smoke, 'shape', 'N/A')}, "
                    f"期望 (1, {_embed_dim})"
                )
            if not (hasattr(_smoke, 'dtype') and str(_smoke.dtype) in ('float32', 'float64', 'float16')):
                raise RuntimeError(
                    f"BGE 模型冒烟测试失败：模型={bge_path}, "
                    f"CFA_USE_BGE={os.environ.get('CFA_USE_BGE', '未设')}, "
                    f"dtype={_smoke.dtype}, 期望 float32/64/16"
                )
            logger.info(f"[向量索引] BGE 模型冒烟测试通过: shape={_smoke.shape} dtype={_smoke.dtype}")
        except Exception as e:
            _embed_fn = None
            _embed_dim = None
            _embed_load_failed = True
            raise RuntimeError(f"BGE 模型加载失败: {e}")

        return _embed_fn, _embed_dim


def get_index_state():
    """线程安全获取当前索引状态快照"""
    with _index_lock:
        return {
            "success": True,
            "running": _index_task["running"],
            "task_id": _index_task["task_id"],
            "total": _index_task["total"],
            "done": _index_task["done"],
            "failed": _index_task["failed"],
            "skipped": _index_task["skipped"],
            "failed_docs": _index_task["failed_docs"][-20:],
            "elapsed": round(time.time() - _index_task["start_time"], 1) if _index_task["start_time"] else 0,
            "cancel_flag": _index_task["cancel_flag"]
        }


def start_index_task():
    """启动后台索引，返回 task_id 或 None（已有任务运行中）"""
    with _index_lock:
        if _index_task["running"]:
            return None
        _index_task["task_id"] = str(uuid.uuid4())
        _index_task["running"] = True
        _index_task["cancel_flag"] = False
        _index_task["total"] = 0
        _index_task["done"] = 0
        _index_task["failed"] = 0
        _index_task["skipped"] = 0
        _index_task["failed_docs"] = []
        _index_task["start_time"] = time.time()
        _index_task["end_time"] = None
        _index_task["error"] = None
        task_id = _index_task["task_id"]

    threading.Thread(target=_run_index_wrapper, args=(task_id,), daemon=True).start()
    return task_id


def _run_index_wrapper(task_id):
    """包装 _run_index 确保未捕获异常和 finally 复位 always 执行"""
    try:
        _run_index(task_id)
    except Exception as e:
        logger.exception(f"[向量索引] 未捕获异常")
        with _index_lock:
            _index_task["error"] = str(e)
            _index_task["failed_docs"].append({"error": str(e)[:120]})
    finally:
        with _index_lock:
            _index_task["running"] = False
            if not _index_task["end_time"]:
                _index_task["end_time"] = time.time()


def cancel_index_task():
    """请求取消当前索引任务"""
    with _index_lock:
        if not _index_task["running"]:
            return False
        _index_task["cancel_flag"] = True
    return True


def _should_cancel():
    with _index_lock:
        return _index_task["cancel_flag"]


def _atomic_save_config(config, config_file):
    """原子写入 JSON 配置：写 .tmp → rename"""
    tmp = config_file.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(config_file)


def _safe_batch_add(collection, embed_fn, docs, metas, ids):
    """嵌入并写入 ChromaDB，NaN 子批隔离自动排除坏文档。
    
    Returns:
        (good_metas, bad_paths): 成功写入的 metas 列表，因 NaN 被排除的路径列表
    
    Raises:
        Exception: ChromaDB 连接/写入异常（非 NaN 相关）
    """
    batch_emb = embed_fn(docs)
    if isinstance(batch_emb, np.ndarray) and not np.isfinite(batch_emb).all():
        bad_mask = ~np.isfinite(batch_emb).all(axis=1)
        bad_indices = [i for i, v in enumerate(bad_mask) if v]
        good_indices = [i for i, v in enumerate(bad_mask) if not v]
        good_metas = []
        bad_paths = [ids[i] for i in bad_indices]
        if good_indices:
            good_emb = batch_emb[good_indices]
            good_docs = [docs[i] for i in good_indices]
            good_metas = [metas[i] for i in good_indices]
            good_ids = [ids[i] for i in good_indices]
            collection.add(embeddings=good_emb, documents=good_docs,
                           metadatas=good_metas, ids=good_ids)
        return good_metas, bad_paths
    else:
        if hasattr(batch_emb, 'tolist'):
            batch_emb = batch_emb.tolist()
        collection.add(embeddings=batch_emb, documents=docs,
                       metadatas=metas, ids=ids)
        return list(metas), []


def _save_progress_map(progress_map, progress_file):
    """原子写入进度文件（独立于 config，避免污染原始配置）"""
    tmp = progress_file.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(progress_map, ensure_ascii=False), encoding="utf-8")
    tmp.replace(progress_file)


def _run_index(task_id):
    """后台索引线程主函数"""
    from _chroma_concurrent import get_chroma_client

    config_file = MEMORY_DIR / "_vectorize_config.json"
    progress_file = MEMORY_DIR / "_vectorize_progress.json"
    try:
        config = json.loads(config_file.read_text(encoding="utf-8"))
    except Exception as e:
        logger.exception(f"[向量索引] 读取配置失败")
        with _index_lock:
            _index_task["running"] = False
            _index_task["error"] = str(e)
            _index_task["end_time"] = time.time()
        return

    sources = config.get("sources", [])
    with _index_lock:
        _index_task["total"] = len(sources)

    if not sources:
        with _index_lock:
            _index_task["running"] = False
            _index_task["end_time"] = time.time()
        return

    # ── 检测是否有未完成的进度（上次异常退出恢复） ──
    if progress_file.exists():
        try:
            saved_progress = json.loads(progress_file.read_text(encoding="utf-8"))
            for src in config.get("sources", []):
                p = src.get("path", "")
                if p in saved_progress:
                    src.update(saved_progress[p])
            logger.info(f"[向量索引] 恢复进度: {len(saved_progress)} 个文件已标记为已索引")
            progress_file.unlink()
        except Exception:
            logger.exception(f"[向量索引] 进度文件读取失败，忽略")

    # 后台线程使用独立 Chroma Client 实例（避免主线程连接竞争）
    try:
        client = get_chroma_client()
        collection = client.get_or_create_collection("documents",
            metadata={"hnsw:space": "cosine"})
        
        # 集合健康检查：非空集合禁止直接追加（防数据污染）
        _existing = collection.count()
        if _existing > 0:
            logger.warning(
                f"[向量索引] 集合 'documents' 已有 {_existing} 条数据，"
                f"跳过全量索引。如需重建请执行 --force-clean"
            )
            with _index_lock:
                _index_task["running"] = False
                _index_task["error"] = (
                    f"集合 'documents' 已有 {_existing} 条数据，"
                    "已跳过索引以防数据污染。如需重建请执行 --force-clean"
                )
                _index_task["end_time"] = time.time()
            return
    except Exception as e:
        logger.exception(f"[向量索引] ChromaDB 连接失败")
        with _index_lock:
            _index_task["running"] = False
            _index_task["error"] = f"ChromaDB连接失败: {e}"
            _index_task["end_time"] = time.time()
        return

    # 加载 embedding 函数（BGE 强制，失败即抛异常）
    try:
        embed_fn, embed_dim = _load_embedding_fn()
    except Exception as e:
        logger.exception(f"[向量索引] Embedding 函数加载失败")
        with _index_lock:
            _index_task["running"] = False
            _index_task["error"] = str(e)
            _index_task["end_time"] = time.time()
        return

    # ── 维度兼容性检查（用 peek() 实测维度，不依赖 metadata） ──
    col_dim = None
    try:
        peek = collection.peek(limit=1)
        if peek and "embeddings" in peek and peek.get("embeddings"):
            col_dim = len(peek["embeddings"][0])
    except Exception:
        pass
    if col_dim is None and embed_dim is not None:
        # 空集合无可比维度 → 跳过校验
        logger.info(f"[向量索引] 空集合，跳过维度校验（模型维度={embed_dim}）")
    elif embed_dim is None:
        logger.error("[向量索引] 无法获取模型维度，终止索引")
        with _index_lock:
            _index_task["running"] = False
            _index_task["error"] = "无法获取模型维度，终止索引"
            _index_task["end_time"] = time.time()
        return
    elif col_dim is not None and col_dim != embed_dim:
        collection_name = getattr(collection, "name", "unknown")
        logger.error(
            f"[向量索引] 维度不匹配: 集合='{collection_name}', "
            f"集合维度={col_dim}, 模型维度={embed_dim}。"
            f"请重建集合或换用匹配的模型"
        )
        with _index_lock:
            _index_task["running"] = False
            _index_task["error"] = f"维度不匹配: 集合={col_dim}, 模型={embed_dim}，请重建集合"
            _index_task["end_time"] = time.time()
        return
    logger.info(f"[向量索引] 维度验证通过: {embed_dim} (集合={col_dim})")

    logger.info(f"[向量索引] 启动: {len(sources)} 个源, task_id={task_id}")

    batch_docs = []
    batch_metas = []
    batch_ids = []
    batch_count = 0
    batch_bytes = 0
    flush_count = 0
    all_ids = []  # 全量 ID 列表，用于入库校验
    progress_map = {}  # 独立进度映射，不污染原始 config 对象
    # 路径→源配置映射，替换 zip 位置对齐（原 Q1-1 bug）
    path_to_source = {s.get("path", ""): s for s in sources if s.get("path")}

    for idx, source in enumerate(sources):
        # ── 取消检查 ──
        if _should_cancel():
            logger.info(f"[向量索引] 用户取消, 已处理 {batch_count} 个文件")
            break

        source_path = source.get("path", "")
        if not source_path:
            continue

        path = Path(source_path)
        if not path.is_absolute():
            path = MEMORY_DIR / source_path

        # ── 路径检查 ──
        if not path.exists():
            with _index_lock:
                _index_task["failed"] += 1
                _index_task["failed_docs"].append({"path": source_path, "error": "路径不存在"})
            continue

        # ── 文件大小预检 ──
        try:
            fsize_mb = path.stat().st_size / (1024 * 1024)
            if fsize_mb > MAX_FILE_SIZE_MB:
                with _index_lock:
                    _index_task["skipped"] += 1
                logger.warning(f"[向量索引] 跳过大文件 ({fsize_mb:.1f}MB): {path.name}")
                continue
        except OSError:
            pass

        # ── 增量检测：mtime + 内容哈希双重校验 ──
        need_index = True
        last_indexed = source.get("last_indexed")
        content_hash = source.get("content_hash", "")
        if last_indexed:
            try:
                mtime = path.stat().st_mtime
                mtime_dt = datetime.fromtimestamp(mtime)
                last_dt = datetime.fromisoformat(last_indexed)
                if mtime_dt <= last_dt:
                    # mtime 未变，再用哈希验证
                    if content_hash:
                        current_hash = _compute_full_hash(path)
                        if current_hash == content_hash:
                            need_index = False
            except (ValueError, OSError, PermissionError):
                pass

        if not need_index:
            with _index_lock:
                _index_task["skipped"] += 1
            continue

        # ── 读取与向量化（带重试） ──
        content = None
        for attempt in range(RETRY_MAX + 1):
            try:
                content = path.read_text(encoding="utf-8", errors="replace")
                break
            except Exception as e:
                if attempt < RETRY_MAX:
                    time.sleep(0.5 * (attempt + 1))
                else:
                    with _index_lock:
                        _index_task["failed"] += 1
                        _index_task["failed_docs"].append({
                            "path": source_path, "error": f"读取失败({RETRY_MAX+1}次): {str(e)[:80]}"
                        })
                    break

        if content is None:
            continue

        # 收集批量数据
        batch_docs.append(content)
        text_bytes = len(content.encode("utf-8"))
        batch_bytes += text_bytes
        new_hash = hashlib.sha256(content.encode("utf-8")).hexdigest()
        batch_metas.append({
            "source": str(path),
            "indexed_at": datetime.now().isoformat(),
            "content_hash": new_hash
        })
        batch_ids.append(str(path))
        batch_count += 1

        # ── 批量写入 ChromaDB ──
        should_flush = (len(batch_docs) >= BATCH_SIZE or
                        batch_bytes >= BATCH_BUDGET_BYTES)
        if should_flush:
            try:
                good_metas, bad_paths = _safe_batch_add(
                    collection, embed_fn, batch_docs, batch_metas, batch_ids)
                with _index_lock:
                    _index_task["done"] += len(good_metas)
                    _index_task["failed"] += len(bad_paths)
                    for p in bad_paths:
                        _index_task["failed_docs"].append({
                            "path": p, "error": "Embedding 产生 NaN/Inf（已隔离排除）"})
                for meta in good_metas:
                    progress_map[meta["source"]] = {
                        "last_indexed": meta["indexed_at"],
                        "content_hash": meta["content_hash"]}
                all_ids.extend([m["source"] for m in good_metas])
            except Exception as e:
                logger.exception(f"[向量索引] 批量写入失败")
                with _index_lock:
                    _index_task["failed"] += len(batch_docs)
                    _index_task["failed_docs"].append({
                        "paths": list(batch_ids),
                        "error": str(e)[:120]
                    })
            # 节流（在重置 batch_count 前计算）
            throttle_sleep = min(0.05 * (1 + batch_count / BATCH_SIZE) + 0.01, 0.3)
            batch_docs, batch_metas, batch_ids = [], [], []
            batch_count = 0
            batch_bytes = 0
            flush_count += 1
            # 每次 flush 后立即持久化 progress（独立文件，不污染 config）
            _save_progress_map(progress_map, progress_file)
            time.sleep(throttle_sleep)
            # 取消检查：当前微批次完成后才响应，保证原子性
            if _should_cancel():
                logger.info(f"[向量索引] 用户取消, 已完成 {_index_task['done']} 个文件")
                break

    # ── 处理最后一批数据 ──
    if batch_docs and not _should_cancel():
        try:
            good_metas, bad_paths = _safe_batch_add(
                collection, embed_fn, batch_docs, batch_metas, batch_ids)
            with _index_lock:
                _index_task["done"] += len(good_metas)
                _index_task["failed"] += len(bad_paths)
                for p in bad_paths:
                    _index_task["failed_docs"].append({
                        "path": p, "error": "Embedding 产生 NaN/Inf（已隔离排除）"})
            for meta in good_metas:
                progress_map[meta["source"]] = {
                    "last_indexed": meta["indexed_at"],
                    "content_hash": meta["content_hash"]}
            all_ids.extend([m["source"] for m in good_metas])
        except Exception as e:
            logger.exception(f"[向量索引] 最后批量写入失败")
            with _index_lock:
                _index_task["failed"] += len(batch_docs)
                _index_task["failed_docs"].append({
                    "paths": list(batch_ids),
                    "error": str(e)[:120]
                })

    # ── 原子保存配置（合并 progress_map，不污染原始 config） ──
    try:
        if progress_map:
            config_copy = json.loads(json.dumps(config))
            for src in config_copy.get("sources", []):
                p = src.get("path", "")
                if p in progress_map:
                    src.update(progress_map[p])
        else:
            config_copy = config
        _atomic_save_config(config_copy, config_file)
        # 清理进度文件
        if progress_file.exists():
            progress_file.unlink()
        logger.info(f"[向量索引] 配置已保存")
    except Exception as e:
        logger.exception(f"[向量索引] 保存配置失败")
        with _index_lock:
            _index_task["error"] = f"配置保存失败: {e}"

    # ── 端到端入库校验 ──
    done_count = _index_task["done"]
    if done_count > 0 and all_ids:
        try:
            # 首/中/末三处抽样校验
            ids_all = all_ids
            n = len(ids_all)
            sample_positions = [0, n // 2, n - 1] if n > 2 else list(range(n))
            sample_ids = [ids_all[p] for p in sample_positions]
            sample = collection.get(ids=sample_ids)
            found = len(sample.get("ids", [])) if sample else 0
            if found < len(sample_ids):
                # 一次自动重试
                time.sleep(0.05)
                sample = collection.get(ids=sample_ids)
                found = len(sample.get("ids", [])) if sample else 0
            if found < len(sample_ids):
                msg = f"入库校验不完整: 抽样{len(sample_ids)}条, 回查{found}条"
                logger.warning(f"[向量索引] {msg}")
                with _index_lock:
                    _index_task["error"] = msg
            else:
                logger.info(f"[向量索引] 入库校验通过: 抽样{len(sample_ids)}条全部回查成功")
        except Exception as e:
            logger.exception(f"[向量索引] 入库校验异常")
            with _index_lock:
                _index_task["error"] = str(e)

    # ── 任务完成 ──
    with _index_lock:
        _index_task["running"] = False
        _index_task["end_time"] = time.time()

    logger.info(f"[向量索引] 完成: done={_index_task['done']}, "
                f"skipped={_index_task['skipped']}, failed={_index_task['failed']}")
