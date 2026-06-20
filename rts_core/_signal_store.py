#!/usr/bin/env python3
# encoding: utf-8
"""
_signal_store.py — RTS 信号向量存储（纯 Numpy MMap 环形缓冲区）
==================================================================
职责分离：ChromaDB 管静态知识，本模块管动态 RTS 信号向量。
特性：纯 Python/Numpy，零 Native 依赖，文件映射不占 PageFile，跨平台。

架构：
  - 512 维 float32 向量，环形缓冲区 20 万条上限
  - 文件映射（memmap），不进 PageFile 记账
  - 滑动窗口暴力余弦检索（最近 N 条内搜索）
  - 元数据纯文本 ndjson 追加写（免索引）

用法：
  from rts_core._signal_store import RTSVectorStore
  store = RTSVectorStore("data/rts_vectors")
  store.add(vector, {"symbol": "000001", "time": ...})
  results = store.search(query_vector, k=5, window=5000)
"""

import os, json, time, logging, threading, atexit
from typing import List, Tuple, Optional

import numpy as np

# ── 日志 ──
log = logging.getLogger("rts.signal_store")

# ── 常量 ──
_DIM = 512               # 向量维度（与 BGE-small 一致）
_DTYPE = np.float32      # 存储精度
_DEFAULT_CAPACITY = 200_000  # 环形缓冲区容量（~20 万条 × 512 × 4B ≈ 400MB 映射文件）
_DEFAULT_WINDOW = 5000   # 滑动窗口默认大小


class RTSVectorStore:
    """RTS 信号向量存储 — Numpy MMap 环形缓冲区
    
    特征：
      - File-backed memmap（不占用 PageFile 提交大小）
      - 环形覆盖：head 指针循环，自动淘汰最旧数据
      - 滑动窗口搜索：仅在最近 window 条内暴力余弦检索
      - 元数据 ndjson 仅保留窗口内条目
      - 线程安全：写操作受锁保护
    
    崩溃恢复设计（Crash Recovery）：
      写顺序保证：data.flush() → meta ndjson write → head file write + fsync
      - 步骤 1-2 完成后 crash → head 不更新 → 最后一条数据"孤儿"但不影响已有数据
      - 步骤 3 完成后 crash → head 已更新 → 重启后正常
      - 最坏情况：丢失最近 1 条写入，无数据损坏
    
    限制：
      - 仅限单进程多线程（MMap 不适合多进程共享，无跨进程锁）
      - 不支持扩容（capacity 创建后固定）
    
    Args:
        path: 存储目录（自动创建）
        capacity: 环形缓冲区容量（默认 20 万）
    """
    
    __slots__ = (
        "_path", "_capacity", "_data", "_head", "_lock",
        "_meta_path", "_head_path", "_meta_lines", "_closed"
    )
    
    def __init__(self, path: str, capacity: int = _DEFAULT_CAPACITY):
        self._path = path
        self._capacity = capacity
        self._lock = threading.Lock()
        self._closed = False
        
        os.makedirs(path, exist_ok=True)
        
        # 磁盘空间预检
        self._check_disk_space(path)
        
        self._meta_path = os.path.join(path, "meta.ndjson")
        self._head_path = os.path.join(path, "head.txt")
        vec_path = os.path.join(path, "vectors.bin")
        
        # 创建或打开 MMap 文件
        if not os.path.exists(vec_path):
            self._create_empty_file(vec_path, capacity)
            log.info("创建新向量存储文件: %s (%d x %d)", vec_path, capacity, _DIM)
        
        self._data = np.memmap(
            vec_path, dtype=_DTYPE, mode='r+',
            shape=(capacity, _DIM)
        )
        self._head = self._load_head()
        self._meta_lines = []  # 内存元数据缓存（仅 window 内）
        self._load_meta_window()
        
        log.info("RTSVectorStore 已初始化: path=%s, capacity=%d, head=%d",
                 path, capacity, self._head)
        
        # atexit 兜底：确保解释器退出时释放 mmap
        atexit.register(self.close)
    
    # ── 上下文管理器 ──────────────────────────────────────────────
    
    def __enter__(self):
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()
        return False  # 不吞异常
    
    def __del__(self):
        self.close()
    
    # ── 内部方法 ────────────────────────────────────────────────
    
    @staticmethod
    def _check_disk_space(path: str, min_gb: float = 0.5):
        """磁盘空间预检：可用空间不足时告警但不阻止启动"""
        try:
            import ctypes
            if hasattr(ctypes, 'windll'):
                free_bytes = ctypes.c_ulonglong(0)
                ctypes.windll.kernel32.GetDiskFreeSpaceExW(
                    path, None, None, ctypes.byref(free_bytes)
                )
                free_gb = free_bytes.value / (1024**3)
                if free_gb < min_gb:
                    log.warning("磁盘可用空间不足 %.1fGB (仅剩 %.1fGB)，"
                                "RTS 向量存储可能受影响", min_gb, free_gb)
        except Exception:
            pass  # 非 Windows 或 ctypes 不可用时静默跳过
    
    def _create_empty_file(self, vec_path: str, cap: int):
        """创建空 mmap 文件（seek + 写 1 字节占位）"""
        with open(vec_path, 'wb') as f:
            f.seek(cap * _DIM * np.dtype(_DTYPE).itemsize - 1)
            f.write(b'\0')
    
    def _load_head(self) -> int:
        """从磁盘恢复 head 指针"""
        if os.path.exists(self._head_path):
            try:
                with open(self._head_path, 'r') as f:
                    return int(f.read().strip())
            except (ValueError, OSError) as e:
                log.warning("head 文件损坏，重置为 0: %s", e)
        return 0
    
    def _save_head(self):
        """持久化 head 指针（含 fsync，保证崩溃后不丢已提交数据）"""
        try:
            with open(self._head_path, 'w') as f:
                f.write(str(self._head))
                f.flush()
                os.fsync(f.fileno())
        except OSError as e:
            log.warning("head 持久化失败(非致命): %s", e)
    
    def _load_meta_window(self):
        """加载最近 window 条元数据到内存缓存，同时校验 meta-head 一致性"""
        if not os.path.exists(self._meta_path):
            self._meta_lines = []
            return
        try:
            with open(self._meta_path, 'r', encoding='utf-8') as f:
                all_lines = f.readlines()
            # Meta-Head 一致性校验：meta 最后一条的 slot 不应超出 head 范围
            if all_lines and self._head > 0:
                try:
                    last_meta = json.loads(all_lines[-1])
                    last_slot = last_meta.get("slot", -1)
                    if last_slot >= self._capacity or last_slot < 0:
                        log.warning("meta-head 不一致: last_slot=%d 超出范围 (cap=%d), "
                                    "触发元数据截断", last_slot, self._capacity)
                        all_lines = []
                except (json.JSONDecodeError, KeyError):
                    log.warning("meta-head 校验: 最后一行元数据损坏，截断")
                    all_lines = all_lines[:-1]
            # 只保留最近 _DEFAULT_WINDOW 条
            start = max(0, len(all_lines) - _DEFAULT_WINDOW)
            self._meta_lines = all_lines[start:]
        except OSError as e:
            log.warning("元数据加载失败(非致命): %s", e)
            self._meta_lines = []
    
    def _flush_meta(self):
        """压缩元数据文件：只保留最近 window 条"""
        try:
            # 直接截断文件到最近 window 条
            keep = max(0, len(self._meta_lines) - _DEFAULT_WINDOW)
            if keep > 0:
                with open(self._meta_path, 'w', encoding='utf-8') as f:
                    f.writelines(self._meta_lines[-_DEFAULT_WINDOW:])
                self._meta_lines = self._meta_lines[-_DEFAULT_WINDOW:]
        except OSError as e:
            log.warning("元数据压缩失败(非致命): %s", e)
    
    # ── 公共接口 ────────────────────────────────────────────────
    
    def add(self, vector: np.ndarray, metadata: dict):
        """写入一条信号向量（环形覆盖最旧数据）
        
        Args:
            vector: 512 维 numpy 数组（自动归一化）
            metadata: 元数据字典（需包含 slot 字段，其他自定义）
        """
        if vector.shape != (_DIM,):
            log.warning("向量维度不匹配: 预期 %d, 实际 %s", _DIM, vector.shape)
            return
        
        with self._lock:
            slot = self._head % self._capacity
            
            # L2 归一化（余弦检索必需）
            norm = np.linalg.norm(vector)
            if norm > 0:
                self._data[slot] = vector / norm
            else:
                self._data[slot] = 0
            
            self._data.flush()  # 刷盘
            
            # 元数据追加写
            meta_entry = {"slot": int(slot), "ts": time.time(), **metadata}
            meta_line = json.dumps(meta_entry, ensure_ascii=False) + "\n"
            self._meta_lines.append(meta_line)
            try:
                with open(self._meta_path, 'a', encoding='utf-8') as f:
                    f.write(meta_line)
            except OSError as e:
                log.warning("元数据写入失败(非致命): %s", e)
            
            self._head += 1
            self._save_head()
        
        # 非临界路径：每 1000 条压缩一次元数据
        if self._head % 1000 == 0:
            self._flush_meta()
    
    def search(self, query: np.ndarray, k: int = 5,
               window: int = _DEFAULT_WINDOW) -> List[Tuple[float, dict]]:
        """滑动窗口暴力余弦检索
        
        Args:
            query: 512 维查询向量
            k: 返回 Top-K 条
            window: 检索窗口（最近 N 条内搜索）
        
        Returns:
            [(score, metadata), ...] 按相似度降序
        """
        if self._head == 0:
            return []
        
        # 归一化查询向量
        q_norm = query.astype(_DTYPE)
        q_norm /= np.linalg.norm(q_norm) + 1e-9
        
        # 确定有效范围
        valid_len = min(self._head, self._capacity)
        start_idx = max(0, self._head - min(window, self._head))
        n = min(window, valid_len)  # 实际检索条数
        
        if n <= 0:
            return []
        
        # 取数据（memory view，不拷贝）
        lo = int(start_idx % self._capacity)
        if lo + n <= self._capacity:
            block = self._data[lo:lo + n]
        else:
            # 环形回绕
            first_part = self._data[lo:]
            second_part = self._data[:(lo + n) % self._capacity]
            block = np.vstack([first_part, second_part])
        
        # 余弦相似度 = 归一化向量的点积
        scores = block @ q_norm
        
        # NaN/Inf 过滤（零向量可能导致余弦计算异常）
        valid_mask = np.isfinite(scores)
        if not np.all(valid_mask):
            _nan_count = int(np.sum(~valid_mask))
            # 速率限制日志：最多每 60 秒输出一次
            _now = time.time()
            if not hasattr(self, '_last_nan_log') or _now - self._last_nan_log > 60:
                log.warning("search 检测到 %d 个 NaN/Inf 分数 (源: 零向量/异常数据)，已过滤",
                            _nan_count)
                self._last_nan_log = _now
            # 连续 NaN 计数器
            if not hasattr(self, '_nan_consecutive'):
                self._nan_consecutive = 0
            self._nan_consecutive += 1
            if self._nan_consecutive >= 3:
                log.warning("连续 %d 次检索出现 NaN（上游数据可能异常），建议检查特征工程",
                            self._nan_consecutive)
            scores = scores[valid_mask]
            valid_offsets = np.where(valid_mask)[0]
            if len(scores) == 0:
                return []
        else:
            valid_offsets = np.arange(len(scores))
            # 正常时重置计数器
            if hasattr(self, '_nan_consecutive'):
                self._nan_consecutive = 0
        
        # Top-K 选择（在有效分数内）
        if k >= len(scores):
            top_local = np.argsort(-scores)
        else:
            top_local_k = np.argpartition(scores, -k)[-k:]
            top_local = top_local_k[np.argsort(-scores[top_local_k])]
        
        # 将局部索引映射回全局偏移
        top_indices = valid_offsets[top_local]
        
        # 加载元数据
        meta_map = {}
        for line in self._meta_lines[-window:]:
            try:
                entry = json.loads(line)
                meta_map[int(entry["slot"])] = entry
            except (json.JSONDecodeError, KeyError):
                continue
        
        # 组装结果
        results = []
        for idx in top_indices:
            real_slot = int((lo + idx) % self._capacity)
            score = float(scores[idx])
            meta = meta_map.get(real_slot, {})
            results.append((score, meta))
        
        return results
    
    def count(self) -> int:
        """当前存储的信号条目数"""
        return min(self._head, self._capacity)
    
    def close(self):
        """关闭存储（释放 mmap），幂等，解释器关闭时也不抛异常"""
        if getattr(self, '_closed', False):
            return
        try:
            with self._lock:
                if self._data is not None:
                    del self._data
                    self._data = None
                self._closed = True
        except Exception:
            pass  # 解释器关闭时某些资源可能已被 GC 回收
        log.info("RTSVectorStore 已关闭: path=%s", self._path)
    
    @property
    def head(self) -> int:
        """当前 head 指针（总写入次数）"""
        return self._head
    
    @property
    def capacity(self) -> int:
        """环形缓冲区容量"""
        return self._capacity
    
    def status(self) -> dict:
        """存储状态摘要"""
        return {
            "path": self._path,
            "capacity": self._capacity,
            "head": self._head,
            "count": self.count(),
            "window": _DEFAULT_WINDOW,
            "dim": _DIM,
            "dtype": str(_DTYPE),
        }


# ═══ 全局单例（按需使用，非强制）═════════════════════════════════
_default_store: Optional[RTSVectorStore] = None
_default_store_lock = threading.Lock()


def get_default_store(path: Optional[str] = None) -> RTSVectorStore:
    """获取全局默认 RTSVectorStore 单例
    
    Args:
        path: 存储路径（首次调用时生效，后续忽略）
    
    Returns:
        RTSVectorStore 实例
    """
    global _default_store
    if _default_store is None:
        with _default_store_lock:
            if _default_store is None:
                if path is None:
                    base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
                    path = os.path.join(base, "data", "rts_vectors")
                _default_store = RTSVectorStore(path)
    return _default_store
