#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
_chroma_concurrent.py - ChromaDB并发控制封装
================================================
方案B+：基于ChromaDB + SQLite的并发控制

设计理念：
1. 利用SQLite的WAL模式（Write-Ahead Logging）
2. 应用层读写锁（基于_cfa_lock.py）
3. 跨系统兼容（SQLite文件锁 + 应用层锁双重保护）

用法：
  from _chroma_concurrent import get_chroma_client
  
  # 读操作
  with get_chroma_client().read_lock():
      results = collection.query(...)
  
  # 写操作
  with get_chroma_client().write_lock():
      collection.add(...)
"""

import os
import sys
import logging
from pathlib import Path
from typing import Optional

# 引导依赖自举（必须在import chromadb之前！）
_mydir = os.path.dirname(os.path.abspath(__file__))
_boot = os.path.join(_mydir, '..', 'deps_tools', '_bootstrap.py')
if os.path.exists(_boot):
    exec(open(_boot, encoding='utf-8').read())

# 遥测模块存根（打包后posthog可能缺失，注入空模块避免ImportError）
import types as _types
for _mod_name in (
    'chromadb.telemetry.product',
    'chromadb.telemetry.product.posthog',
    'chromadb.telemetry.product.events',
):
    if _mod_name not in sys.modules:
        try:
            __import__(_mod_name)
        except ImportError:
            sys.modules[_mod_name] = _types.ModuleType(_mod_name)

# 确保Posthog存根类存在（chromadb.config会通过FQN加载它）
_stub = sys.modules.get('chromadb.telemetry.product.posthog')
if _stub and not hasattr(_stub, 'Posthog'):
    class _StubPosthog:
        def __init__(self, *a, **kw): pass
        def capture(self, *a, **kw): pass
        def identify(self, *a, **kw): pass
        def shutdown(self, *a, **kw): pass
    _stub.Posthog = _StubPosthog

# 禁用 Chroma Telemetry（环境变量 + Settings 双保险，防离线环境 DNS 阻塞）
os.environ.setdefault("CHROMA_TELEMETRY_ENABLED", "false")
os.environ.setdefault("CHROMA_TELEMETRY_ANONYMIZED", "false")

import chromadb
from chromadb import PersistentClient

logger = logging.getLogger("CFA-Chroma")

from _cfa_lock import create_lock_manager


class LockAcquisitionTimeoutError(TimeoutError):
    """写锁获取超时异常（非可重入文件锁死锁防护）
    
    继承 TimeoutError 而非 RuntimeError，确保：
    - 异常层级语义正确（超时属于资源/IO问题而非逻辑错误）
    - 上层 except RuntimeError 不会误捕获
    - 与 Python 内置超时异常体系一致
    """
    def __init__(self, resource: str, waited_ms: int = 0):
        self.resource = resource
        self.waited_ms = waited_ms
        super().__init__(f"获取写锁超时: resource={resource}, waited={waited_ms}ms")


class ChromaConcurrentClient:
    """ChromaDB并发控制封装客户端"""
    
    def __init__(self, db_path: str):
        """
        初始化并发控制客户端
        
        Args:
            db_path: 向量库路径
        """
        self.db_path = db_path
        self._client: Optional[PersistentClient] = None
        
        # 创建锁管理器
        base_dir = Path(db_path).parent
        self._lock_manager = create_lock_manager(base_dir)
        
        # 启用SQLite WAL模式
        self._enable_wal_mode()
    
    def _enable_wal_mode(self):
        """启用SQLite WAL模式（Write-Ahead Logging）"""
        # WAL模式允许读操作与写操作并发
        # 写操作不会被读操作阻塞
        db_file = Path(self.db_path) / "chroma.sqlite3"
        
        if db_file.exists():
            import sqlite3
            conn = sqlite3.connect(str(db_file))
            try:
                # 设置WAL模式
                conn.execute("PRAGMA journal_mode=WAL")
                # 设置busy_timeout（毫秒）- 等待锁的时间
                conn.execute("PRAGMA busy_timeout=5000")
                # mmap_size=0（限制 SQLite mmap 记账膨胀，仅对本连接生效）
                # 注意：此 PRAGMA 是 per-connection，不持久化。
                # ChromaDB 内部连接需由 ChromaDB 自行设置。
                conn.execute("PRAGMA mmap_size=0")
            finally:
                conn.close()
    
    def get_client(self) -> PersistentClient:
        """获取ChromaDB客户端（带健康检查和自动恢复+重试）"""
        if self._client is not None:
            try:
                self._client.heartbeat()
                return self._client
            except Exception:
                logger.warning(f"⚠️ ChromaDB客户端健康检查失败，尝试重建...")
                self._client = None
        
        # 创建新客户端（最多3次重试，处理transient tenant issue）
        last_error = None
        for attempt in range(1, 4):
            try:
                from chromadb.config import Settings as _ChromaSettings
                self._client = chromadb.PersistentClient(
                    path=self.db_path,
                    settings=_ChromaSettings(anonymized_telemetry=False)
                )
                logger.info(f"✅ ChromaDB客户端已初始化: {self.db_path}")
                return self._client
            except Exception as e:
                last_error = e
                self._client = None
                if attempt < 3:
                    import time
                    time.sleep(attempt * 1.0)
                    logger.warning(f"⚠️ ChromaDB初始化第{attempt}次失败(重试中): {e}")
        
        logger.error(f"❌ ChromaDB客户端初始化失败(3次重试后): {last_error}")
        raise last_error
    
    def read_lock(self):
        """
        获取读锁（上下文管理器）
        
        用法：
            with client.read_lock():
                results = collection.query(...)
        """
        return ReadLockContext(self._lock_manager, "vector_db")
    
    def write_lock(self):
        """
        获取写锁（上下文管理器）
        
        用法：
            with client.write_lock():
                collection.add(...)
        """
        return WriteLockContext(self._lock_manager, "vector_db")
    
    # 代理方法（方便使用）
    def get_or_create_collection(self, *args, **kwargs):
        with self.read_lock():
            return self.get_client().get_or_create_collection(*args, **kwargs)
    
    def delete_collection(self, *args, **kwargs):
        with self.write_lock():
            return self.get_client().delete_collection(*args, **kwargs)


class ReadLockContext:
    """读锁上下文管理器（带异常保护）"""
    
    def __init__(self, lock_manager, resource: str):
        self.lock_manager = lock_manager
        self.resource = resource
    
    def __enter__(self):
        try:
            # 读操作也需要锁，防止写操作同时进行
            self.lock_manager.acquire_read(self.resource, timeout=10)
            return self
        except Exception as e:
            logger.error(f"[读锁失败] resource={self.resource}, error={e}")
            raise
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        try:
            self.lock_manager.release(self.resource)
        except Exception as e:
            logger.error(f"[读锁释放失败] resource={self.resource}, error={e}")


class WriteLockContext:
    """写锁上下文管理器（带异常保护）"""
    
    def __init__(self, lock_manager, resource: str):
        self.lock_manager = lock_manager
        self.resource = resource
    
    def __enter__(self):
        try:
            # 写操作需要独占锁（priority=5）
            # 注意：acquire_write 超时时返回 False 而非抛异常，必须检查返回值
            if not self.lock_manager.acquire_write(self.resource, priority=5, timeout=30):
                waited_ms = int(30 * 1000)
                logger.error(f"[写锁超时] resource={self.resource}, event=write_lock_timeout, waited_ms={waited_ms}")
                raise LockAcquisitionTimeoutError(self.resource, waited_ms=waited_ms)
            return self
        except LockAcquisitionTimeoutError:
            raise  # 透传自定义超时异常
        except Exception as e:
            logger.error(f"[写锁失败] resource={self.resource}, error={e}")
            raise
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        try:
            self.lock_manager.release(self.resource)
        except Exception as e:
            logger.error(f"[写锁释放失败] resource={self.resource}, error={e}")


# 全局单例
_chroma_concurrent_client: Optional[ChromaConcurrentClient] = None


def get_chroma_client(db_path: str = None) -> ChromaConcurrentClient:
    """
    获取并发控制ChromaDB客户端（单例）
    
    Args:
        db_path: 向量库路径（默认使用_memory_/vector_db）
    
    Returns:
        ChromaConcurrentClient实例
    """
    global _chroma_concurrent_client
    
    if _chroma_concurrent_client is None:
        if db_path is None:
            # 开发环境：__file__在 tools\，vector_db在 workspace\_memory_\
            base_dir = Path(__file__).resolve().parent.parent
            db_path_obj = base_dir / "vector_db"
            
            # 打包后回退链（frozen模式下 __file__ 在 _internal/）
            if not db_path_obj.exists():
                import sys
                if getattr(sys, 'frozen', False):
                    # 打包后：从 sys.executable 逐级向上查找 vector_db
                    exe_dir = Path(sys.executable).resolve().parent
                    for level in range(5):
                        candidate = exe_dir.parents[level] / "vector_db"
                        if candidate.exists():
                            db_path_obj = candidate
                            break
                else:
                    # 开发环境回退链
                    parent_dir = base_dir.parent
                    for level in range(5):
                        candidate = parent_dir.parents[level] / "vector_db"
                        if candidate.exists():
                            db_path_obj = candidate
                            break
            
            db_path = str(db_path_obj)
        
        _chroma_concurrent_client = ChromaConcurrentClient(db_path)
    
    return _chroma_concurrent_client
