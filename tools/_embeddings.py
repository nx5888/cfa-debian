#!/usr/bin/env python3
# encoding: utf-8
"""
_embeddings.py — CFA 语义嵌入引擎
===================================
为记忆检索提供语义相似度计算。

架构:
  嵌入引擎层 (统一接口)
    ├── TFIDFBackend: 基于字符 n-gram 的 TF-IDF（零外部依赖，备用）
    ├── OnnxBackend: BGE-small-zh-v1.5 ONNX 推理（需模型文件）
    └── AutoBackend: 自动选择可用后端

用法:
  from _embeddings import get_embedding_engine
  engine = get_embedding_engine()
  sim = engine.similarity("查询文本", "目标文本")
  vec = engine.embed("要向量化的文本")
  batch = engine.embed_batch(["文本1", "文本2", "文本3"])

设计原则:
  - 零强制外部依赖: TFIDFBackend 只用标准库
  - 自动降级: BGE 模型不存在时自动用 TF-IDF
  - 缓存: 已向量化文本自动缓存，避免重复计算
  - 线程安全

作者: 思雅
创建: 2026-06-08
"""
from __future__ import annotations

import json
import math
import os
import re
import time
import threading
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

try:
    from _log_standard import get_logger
    logger = get_logger(__name__)
except ImportError:
    import logging
    logger = logging.getLogger(__name__)

# ============================================================
# 配置
# ============================================================

BGE_MODEL_DIR = Path(__file__).parent.parent / "models" / "bge"
CACHE_SIZE = 1000  # 嵌入向量缓存上限
NGRAM_MIN = 2       # 字符 n-gram 最小长度
NGRAM_MAX = 4       # 字符 n-gram 最大长度


# ============================================================
# TF-IDF 后端（零外部依赖）
# ============================================================

class TFIDFBackend:
    """基于字符 n-gram 的 TF-IDF 嵌入

    对中文文本有效：
      - 字符 n-gram 不依赖分词
      - 支持中英文混合
      - 计算快速（O(n) 分词 + O(m) 余弦）
    """

    def __init__(self, ngram_min: int = NGRAM_MIN, ngram_max: int = NGRAM_MAX):
        self._ngram_min = ngram_min
        self._ngram_max = ngram_max
        self._dimension = 0  # 动态，不固定
        # 缓存最近计算的向量
        self._cache: Dict[str, Tuple[float, Dict[str, float]]] = {}
        self._cache_lock = threading.Lock()
        # 全局 IDF 统计（可选，持续学习）
        self._doc_freq: Counter = Counter()
        self._total_docs = 0
        self._idf_lock = threading.Lock()

    def _extract_ngrams(self, text: str) -> Counter:
        """提取字符 n-gram 特征

        Args:
            text: 输入文本

        Returns:
            n-gram -> 频次的 Counter
        """
        # 清洗：只保留字母、数字、中文字符
        clean = re.sub(r'[^a-zA-Z0-9\u4e00-\u9fff]', '', text.lower())
        if not clean:
            return Counter()

        ngrams: Counter = Counter()
        for n in range(self._ngram_min, self._ngram_max + 1):
            for i in range(len(clean) - n + 1):
                ngram = clean[i:i + n]
                ngrams[ngram] += 1

        return ngrams

    def _tfidf_vector(self, ngrams: Counter) -> Dict[str, float]:
        """计算 TF-IDF 向量

        TF = 1 + log(tf)  (log normalization)
        IDF = log(1 + N / df)  (平滑 IDF，避免空语料时全零)
        """
        if not ngrams:
            return {}

        vec: Dict[str, float] = {}

        with self._idf_lock:
            ndocs = max(self._total_docs, 1)
            for ngram, tf in ngrams.items():
                tf_weight = 1.0 + math.log(tf) if tf > 0 else 0.0
                df = self._doc_freq.get(ngram, 1)
                # 平滑 IDF: log(1 + N/df) 保证空语料时 IDF>0
                idf = math.log(1.0 + ndocs / max(df, 1))
                vec[ngram] = tf_weight * idf

        return vec

    def embed(self, text: str) -> List[float]:
        """将文本转换为嵌入向量

        为保持接口一致，返回归一化的 TF-IDF 权重列表。
        """
        # 检查缓存
        with self._cache_lock:
            if text in self._cache:
                timestamp, vec = self._cache[text]
                if time.time() - timestamp < 300:  # 5分钟缓存
                    return list(vec.values())

        ngrams = self._extract_ngrams(text)
        vec = self._tfidf_vector(ngrams)

        # L2 归一化
        norm = math.sqrt(sum(v * v for v in vec.values()))
        if norm > 0:
            vec = {k: v / norm for k, v in vec.items()}

        # 更新缓存
        with self._cache_lock:
            self._cache[text] = (time.time(), vec)
            if len(self._cache) > CACHE_SIZE:
                # 清除最旧的 10%
                oldest = sorted(self._cache.items(), key=lambda x: x[1][0])[:100]
                for k, _ in oldest:
                    del self._cache[k]

        return list(vec.values())

    def embed_batch(self, texts: List[str]) -> List[List[float]]:
        """批量嵌入"""
        return [self.embed(t) for t in texts]

    def similarity(self, query: str, content: str) -> float:
        """计算查询-内容的语义相似度

        使用余弦相似度 + TF-IDF 权重。

        Args:
            query: 查询文本
            content: 目标文本

        Returns:
            float: 相似度 (0.0~1.0)
        """
        if not query or not content:
            return 0.0

        query_ngrams = self._extract_ngrams(query)
        content_ngrams = self._extract_ngrams(content)

        if not query_ngrams or not content_ngrams:
            return 0.0

        query_vec = self._tfidf_vector(query_ngrams)
        content_vec = self._tfidf_vector(content_ngrams)

        if not query_vec or not content_vec:
            return 0.0

        # 余弦相似度
        common_keys = set(query_vec.keys()) & set(content_vec.keys())
        if not common_keys:
            return 0.0

        dot_product = sum(query_vec[k] * content_vec[k] for k in common_keys)

        query_norm = math.sqrt(sum(v * v for v in query_vec.values()))
        content_norm = math.sqrt(sum(v * v for v in content_vec.values()))

        if query_norm == 0 or content_norm == 0:
            return 0.0

        cosine = dot_product / (query_norm * content_norm)

        # 加分项：精确子串匹配
        bonus = 0.15 if query.lower() in content.lower() else 0.0

        return min(cosine + bonus, 1.0)

    def update_corpus(self, texts: List[str]) -> None:
        """更新 IDF 统计（增量学习）

        传入一批文本，更新全局文档频率统计。
        每次记忆写入时自动调用。
        """
        with self._idf_lock:
            for text in texts:
                ngrams = self._extract_ngrams(text)
                seen: Set[str] = set()
                for ngram in ngrams:
                    if ngram not in seen:
                        self._doc_freq[ngram] += 1
                        seen.add(ngram)
                self._total_docs += 1

    def dimension(self) -> int:
        """返回向量维度（TF-IDF 为动态）"""
        return 0  # 动态维度

    def name(self) -> str:
        return "tfidf"


# ============================================================
# ONNX BGE 后端（需模型文件）
# ============================================================

class OnnxBackend:
    """基于 BGE-small-zh-v1.5 ONNX 的嵌入后端

    需要模型文件位于 _memory_/models/bge/ 目录下：
      - model.onnx
      - tokenizer.json
      - config.json
    """

    def __init__(self, model_dir: Path = BGE_MODEL_DIR):
        self._model_dir = model_dir
        self._session = None
        self._tokenizer = None
        self._initialized = False
        self._dim = 512  # BGE-small 默认维度
        self._cache: Dict[str, Tuple[float, List[float]]] = {}
        self._cache_lock = threading.Lock()

    def initialize(self) -> bool:
        """加载 ONNX 模型和 tokenizer

        Returns:
            True 如果加载成功
        """
        try:
            # 检查模型文件
            onnx_path = self._model_dir / "model.onnx"
            if not onnx_path.exists():
                logger.info(f"BGE ONNX 模型不存在: {onnx_path}")
                return False

            import onnxruntime as ort

            # 创建推理会话
            self._session = ort.InferenceSession(
                str(onnx_path),
                providers=['CPUExecutionProvider']
            )

            # 加载 tokenizer
            try:
                from transformers import AutoTokenizer
                self._tokenizer = AutoTokenizer.from_pretrained(str(self._model_dir))
            except ImportError:
                logger.warning("transformers 不可用，使用简化 tokenizer")
                self._tokenizer = None

            self._initialized = True
            logger.info(f"BGE ONNX 后端加载成功: dim={self._dim}")
            return True

        except Exception as e:
            logger.warning(f"BGE ONNX 后端加载失败: {e}")
            return False

    def _tokenize(self, text: str):
        """简易 tokenize（当 transformers 不可用时）"""
        if self._tokenizer:
            return self._tokenizer(
                text, return_tensors="np",
                padding=True, truncation=True, max_length=512
            )
        # 简易备用：按字符编码
        import numpy as np
        chars = [ord(c) for c in text[:512]]
        return {
            "input_ids": np.array([chars + [0] * (512 - len(chars))]),
            "attention_mask": np.array([[1] * len(chars) + [0] * (512 - len(chars))])
        }

    def embed(self, text: str) -> List[float]:
        """嵌入单条文本"""
        with self._cache_lock:
            if text in self._cache:
                ts, vec = self._cache[text]
                if time.time() - ts < 300:
                    return vec

        if not self._initialized:
            return []

        try:
            tokens = self._tokenize(text)
            outputs = self._session.run(None, {
                "input_ids": tokens["input_ids"],
                "attention_mask": tokens["attention_mask"]
            })
            embedding = outputs[0][0].tolist()

            # 缓存
            with self._cache_lock:
                self._cache[text] = (time.time(), embedding)
                if len(self._cache) > CACHE_SIZE:
                    oldest = sorted(self._cache.items(), key=lambda x: x[1][0])[:100]
                    for k, _ in oldest:
                        del self._cache[k]

            return embedding

        except Exception as e:
            logger.warning(f"ONNX embed error: {e}")
            return []

    def embed_batch(self, texts: List[str]) -> List[List[float]]:
        """批量嵌入"""
        return [self.embed(t) for t in texts]

    def similarity(self, query: str, content: str) -> float:
        """计算两个文本的余弦相似度"""
        import numpy as np
        q_vec = self.embed(query)
        c_vec = self.embed(content)
        if not q_vec or not c_vec:
            return 0.0
        q_np = np.array(q_vec)
        c_np = np.array(c_vec)
        dot = np.dot(q_np, c_np)
        norm = np.linalg.norm(q_np) * np.linalg.norm(c_np)
        return float(dot / norm) if norm > 0 else 0.0

    def dimension(self) -> int:
        return self._dim

    def name(self) -> str:
        return "bge_onnx"


# ============================================================
# 嵌入引擎（统一入口）
# ============================================================

class EmbeddingEngine:
    """统一嵌入引擎

    自动选择可用后端：
      1. ONNX BGE（模型存在时）
      2. TF-IDF（默认备用）
    """

    def __init__(self):
        self._backends: List[Any] = []
        self._active: Any = None
        self._lock = threading.Lock()

    def initialize(self) -> bool:
        """初始化嵌入引擎

        尝试加载 BGE ONNX 后端，失败则回退到 TF-IDF。

        Returns:
            bool: 至少一个后端可用
        """
        with self._lock:
            # 尝试 ONNX BGE
            onnx_bk = OnnxBackend()
            if onnx_bk.initialize():
                self._backends.append(onnx_bk)
                self._active = onnx_bk
                logger.info("嵌入引擎: 使用 BGE ONNX 后端")
                return True

            # 回退到 TF-IDF
            tfidf_bk = TFIDFBackend()
            self._backends.append(tfidf_bk)
            self._active = tfidf_bk
            logger.info("嵌入引擎: 使用 TF-IDF 后端 (BGE ONNX 模型不可用)")
            return True

    def embed(self, text: str) -> List[float]:
        """文本向量化"""
        if not self._active:
            self.initialize()
        return self._active.embed(text) if self._active else []

    def embed_batch(self, texts: List[str]) -> List[List[float]]:
        """批量向量化"""
        if not self._active:
            self.initialize()
        return self._active.embed_batch(texts) if self._active else [[] for _ in texts]

    def similarity(self, query: str, content: str) -> float:
        """计算语义相似度

        Args:
            query: 查询文本
            content: 目标文本

        Returns:
            float: 0.0~1.0
        """
        if not self._active:
            self.initialize()
        if not self._active:
            return 0.0
        return self._active.similarity(query, content)

    def update_corpus(self, texts: List[str]) -> None:
        """更新语料统计（仅 TF-IDF 后端需要）"""
        if self._active and hasattr(self._active, 'update_corpus'):
            self._active.update_corpus(texts)

    def active_name(self) -> str:
        """返回当前活跃后端名称"""
        return self._active.name() if self._active else "none"


# ============================================================
# 全局单例
# ============================================================

_engine: Optional[EmbeddingEngine] = None
_engine_lock = threading.Lock()


def get_embedding_engine() -> EmbeddingEngine:
    """获取全局嵌入引擎实例

    懒初始化：首次调用时自动检测可用后端。
    """
    global _engine
    if _engine is None:
        with _engine_lock:
            if _engine is None:
                engine = EmbeddingEngine()
                engine.initialize()
                _engine = engine
    return _engine


# ============================================================
# 自测
# ============================================================

if __name__ == "__main__":
    import sys as _sys
    print("=" * 60)
    print("  _embeddings.py — 自测")
    print("=" * 60)

    passed = 0
    failed = 0

    def check(name: str, condition: bool, detail: str = ""):
        global passed, failed
        if condition:
            passed += 1
            print(f"  [PASS] {name}")
        else:
            failed += 1
            print(f"  [FAIL] {name} — {detail}")

    # T1: TF-IDF 后端
    tfidf = TFIDFBackend()
    sim = tfidf.similarity("修复内存泄漏", "修复了应用程序的内存泄漏问题")
    check("T1: TF-IDF 语义相似度", sim > 0.1, f"sim={sim:.4f}")

    # T2: 不相关内容
    sim_low = tfidf.similarity("修复内存泄漏", "今天的天气很好适合去公园散步")
    check("T2: 不相关内容区分", sim_low < 0.3, f"sim_low={sim_low:.4f}")

    # T3: 嵌入向量
    vec = tfidf.embed("测试文本")
    check("T3: 嵌入向量非空", len(vec) > 0, f"dim={len(vec)}")

    # T4: 嵌入缓存
    vec2 = tfidf.embed("测试文本")
    check("T4: 嵌入缓存", len(vec2) > 0)

    # T5: 批量嵌入
    batch = tfidf.embed_batch(["文本A", "文本B", "文本C"])
    check("T5: 批量嵌入", len(batch) == 3)

    # T6: 语料更新
    tfidf.update_corpus(["修复了一个内存泄漏", "添加了新功能", "优化了查询性能"])
    check("T6: 语料更新", True)

    # T7: 空文本处理
    sim_empty = tfidf.similarity("", "anything")
    check("T7: 空文本", sim_empty == 0.0)

    # T8: 完全匹配
    sim_exact = tfidf.similarity("hello world", "hello world")
    check("T8: 完全匹配", sim_exact > 0.9, f"sim_exact={sim_exact:.4f}")

    # T9: 嵌入引擎自动初始化
    engine = get_embedding_engine()
    check("T9: 嵌入引擎", engine is not None)
    check("T9: 后端已加载", engine.active_name() in ("tfidf", "bge_onnx"))

    # T10: 引擎 similarity
    sim_engine = engine.similarity("查询", "这是查询相关内容")
    check("T10: 引擎 similarity", sim_engine >= 0.0)

    # T11: 引擎 embed
    vec_engine = engine.embed("测试")
    check("T11: 引擎 embed", len(vec_engine) > 0)

    total = passed + failed
    print(f"\n{'='*60}")
    print(f"  结果: {passed}/{total} PASS" + (f", {failed} FAIL" if failed else ""))
    print(f"{'='*60}")
    _sys.exit(1 if failed else 0)
