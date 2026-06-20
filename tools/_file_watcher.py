#!/usr/bin/env python3
# encoding: utf-8
"""
_file_watcher.py — CFA Agent 知识库文件监控
=============================================
基于watchdog监控knowledge_base/目录变更，推送事件到Agent。

功能:
  - 监控文件创建/修改/删除
  - 防抖: 同一文件3秒内合并事件
  - 推送 knowledge_changed 事件到Agent

作者: 思雅
创建: 2026-05-31
"""

import os
import sys
import time
import threading
import logging
from pathlib import Path
from typing import Dict, Optional

# ═══ CFA 依赖自举 ═══
_mydir = os.path.dirname(os.path.abspath(__file__))
_boot = os.path.join(_mydir, '..', 'deps_tools', '_bootstrap.py')
if os.path.exists(_boot):
    exec(open(_boot, encoding='utf-8').read())
# ══════════════════════════════════════════════════════════════════════

try:
    from watchdog.observers import Observer
    from watchdog.events import FileSystemEventHandler, FileSystemEvent
    WATCHDOG_AVAILABLE = True
except ImportError:
    WATCHDOG_AVAILABLE = False

try:
    from _event_bus import push_to_agent
    EVENT_BUS_AVAILABLE = True
except ImportError:
    EVENT_BUS_AVAILABLE = False

logger = logging.getLogger('cfa_agent.file_watcher')

# 防抖间隔（秒）
DEBOUNCE_INTERVAL = 3.0


class KnowledgeEventHandler(FileSystemEventHandler):
    """知识库文件变更事件处理器"""
    
    def __init__(self, alert_callback=None):
        super().__init__()
        self._debounce: Dict[str, float] = {}
        self._debounce_seconds = 3
        self._changes = []
        self._lock = threading.Lock()
        self.alert_callback = alert_callback  # Sentry 告警回调
    
    def on_modified(self, event):
        if event.is_directory:
            return
        self._handle(event, "modified")
    
    def on_created(self, event):
        if event.is_directory:
            return
        self._handle(event, "created")
    
    def on_deleted(self, event):
        if event.is_directory:
            return
        self._handle(event, "deleted")
    
    def _handle(self, event, event_type):
        now = time.time()
        src = event.src_path
        
        # 防抖
        with self._lock:
            if src in self._debounce and now - self._debounce[src] < self._debounce_seconds:
                return
            self._debounce[src] = now
        
        rel = os.path.relpath(src, WATCH_BASE) if WATCH_BASE and os.path.exists(WATCH_BASE) else src
        self._changes.append({"path": rel, "type": event_type, "time": now})
        
        # Sentry: 配置文件变更立即告警
        if self.alert_callback:
            critical = any(kw in src.lower() for kw in ['self_awareness', 'constitution', 'AGENTS_L0', 'HOT_CACHE'])
            if critical:
                self.alert_callback({
                    'type': 'sentry_file_change', 'level': 'CRITICAL',
                    'msg': f"Sentry: 关键文件变更 {rel} ({event_type})",
                })
    
    def get_changes(self):
        with self._lock:
            changes = list(self._changes)
            self._changes.clear()
            return changes


WATCH_BASE = None  # 由 KnowledgeFileWatcher 初始化时设置


class KnowledgeFileWatcher:
    """知识库文件监控（单目录）"""
    
    def __init__(self, watch_path: str, alert_callback=None):
        global WATCH_BASE
        self.watch_path = watch_path
        WATCH_BASE = watch_path
        self.handler = KnowledgeEventHandler(alert_callback=alert_callback)
        self.observer: Optional[Observer] = None
        self._running = False
        
        logger.info(f"KnowledgeFileWatcher created for: {self.watch_path}")
    
    def start(self):
        """启动文件监控（后台线程）"""
        if self._running:
            return
        
        if not os.path.isdir(self.watch_path):
            logger.warning(f"Watch path not found: {self.watch_path}")
            return
        
        self.observer = Observer()
        self.observer.schedule(self.handler, self.watch_path, recursive=True)
        self.observer.daemon = True
        self.observer.start()
        self._running = True
        logger.info(f"File watcher started: {self.watch_path}")
    
    def stop(self):
        """停止文件监控"""
        if self.observer:
            self.observer.stop()
            self.observer.join(timeout=5)
            self._running = False
            logger.info("File watcher stopped")
    
    @property
    def is_running(self) -> bool:
        return self._running


# ============================================================
# 测试
# ============================================================

if __name__ == "__main__":
    logging.basicConfig(level=logging.DEBUG)
    
    kb_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'knowledge_base')
    if not os.path.isdir(kb_dir):
        print(f"知识库目录不存在: {kb_dir}")
        sys.exit(1)
    
    print(f"监控目录: {kb_dir}")
    watcher = KnowledgeFileWatcher(kb_dir)
    watcher.start()
    
    print("文件监控已启动，按Ctrl+C停止...")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        watcher.stop()
        print("已停止")
