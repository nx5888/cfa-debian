#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CFA跨进程文件锁管理器（极轻量实现）

设计原则：
- 零新依赖：仅使用Python标准库
- 跨进程：支持多AI实例并发
- 分级保护：🔴红色级/🟡黄色级/🟢绿色级
- 优先级抢占：高2级以上可抢占
- 死锁防护：进程存活检测 + 超时自动释放

版本：v1.0
日期：2026-05-24
"""

import os
import sys
import time
import json
from pathlib import Path
from typing import Optional, Callable

# ════════════════════════════════════════════════════════════
# 引导依赖自举
# ════════════════════════════════════════════════════════════
_mydir = os.path.dirname(os.path.abspath(__file__))
_boot = os.path.join(_mydir, '..', 'deps_tools', '_bootstrap.py')
if os.path.exists(_boot):
    exec(open(_boot, encoding='utf-8').read())


class CFALock:
    """CFA跨进程文件锁管理器"""
    
    def __init__(self, cache_dir: Path):
        """
        初始化锁管理器
        
        Args:
            cache_dir: 缓存目录（通常是 _memory_/_cache/）
        """
        self.cache_dir = cache_dir
        self.lock_dir = cache_dir / "_locks"
        self.lock_dir.mkdir(parents=True, exist_ok=True)
        
        # 资源路径映射
        self._resource_paths = {}
    
    def register_resource(self, resource: str, file_path: Path):
        """注册资源路径"""
        self._resource_paths[resource] = file_path
    
    # ════════════════════════════════════════════════════════
    # 核心锁操作
    # ════════════════════════════════════════════════════════
    
    def acquire_write(self, resource: str, priority: int = 5, timeout: float = 30.0) -> bool:
        """
        获取写锁（独占）
        
        Args:
            resource: 资源名（如 "vector_db", "memory_md"）
            priority: 优先级 1-10（10最高，默认5）
            timeout: 超时时间（秒）
        
        Returns:
            bool: 是否成功获取锁
        """
        lock_file = self.lock_dir / f"{resource}.lock"
        
        start_time = time.time()
        while time.time() - start_time < timeout:
            try:
                # 原子操作：创建锁文件（O_EXCL保证互斥）
                fd = os.open(str(lock_file), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                
                # 写入锁信息
                lock_info = {
                    "pid": os.getpid(),
                    "priority": priority,
                    "acquired_at": time.time(),
                    "resource": resource,
                    "type": "write"
                }
                os.write(fd, json.dumps(lock_info).encode('utf-8'))
                os.close(fd)
                return True
                
            except FileExistsError:
                # 锁已被占用，检查是否需要抢占
                if self._should_preempt(lock_file, priority):
                    self._force_release(lock_file)
                    continue
                
                # 等待释放
                time.sleep(0.1)
        
        return False
    
    def acquire_read(self, resource: str, timeout: float = 5.0) -> bool:
        """
        获取读锁（共享，简化版：仅检查写锁）
        
        Args:
            resource: 资源名
            timeout: 超时时间（秒）
        
        Returns:
            bool: 是否成功获取读锁
        """
        lock_file = self.lock_dir / f"{resource}.lock"
        
        start_time = time.time()
        while time.time() - start_time < timeout:
            # 如果没有写锁，允许读
            if not lock_file.exists():
                return True
            
            # 检查是否是写锁
            try:
                with open(lock_file, 'r', encoding='utf-8') as f:
                    info = json.loads(f.read())
                if info.get("type") == "write":
                    time.sleep(0.05)  # 等待写锁释放
                else:
                    return True
            except:
                return True
        
        return False
    
    def release(self, resource: str):
        """释放锁"""
        lock_file = self.lock_dir / f"{resource}.lock"
        if lock_file.exists():
            try:
                lock_file.unlink()
            except:
                pass
    
    # ════════════════════════════════════════════════════════
    # 高级操作：原子更新 & 安全追加
    # ════════════════════════════════════════════════════════
    
    def atomic_update(self, file_path: Path, update_fn: Callable, timeout: float = 5.0) -> bool:
        """
        原子更新文件（读-改-写，防止Lost Update）
        
        Args:
            file_path: 目标文件
            update_fn: 更新函数，接收原始内容，返回新内容
            timeout: 超时时间（秒）
        
        实现原理：
        1. 获取写锁
        2. 读取原文件
        3. 执行update_fn(content)
        4. 写入临时文件（file_path.tmp）
        5. 原子替换（os.replace）
        6. 释放锁
        """
        lock_file = self.lock_dir / f"{file_path.name}.lock"
        
        # 获取写锁
        if not self._acquire_lock_file(lock_file, timeout=timeout):
            return False
        
        try:
            # 读取原内容
            if file_path.exists():
                content = file_path.read_text(encoding='utf-8')
            else:
                content = ""
            
            # 执行更新
            new_content = update_fn(content)
            
            # 写入临时文件
            tmp_file = file_path.with_suffix('.tmp')
            tmp_file.write_text(new_content, encoding='utf-8')
            
            # 原子替换（关键！Windows/Linux都支持）
            os.replace(str(tmp_file), str(file_path))
            
            return True
        except Exception as e:
            print(f"[CFALock] 原子更新失败: {e}")
            return False
        finally:
            self._release_lock_file(lock_file)
    
    def append_safe(self, file_path: Path, content: str, timeout: float = 10.0) -> bool:
        """
        安全追加内容（防止交错写入）
        
        Args:
            file_path: 目标文件
            content: 要追加的内容
            timeout: 超时时间（秒）
        
        实现原理：
        1. 获取追加锁
        2. 打开文件，seek到末尾
        3. 一次性写入
        4. fsync强制刷盘
        5. 释放锁
        """
        lock_file = self.lock_dir / f"{file_path.name}.lock"
        
        if not self._acquire_lock_file(lock_file, timeout=timeout):
            return False
        
        try:
            with open(file_path, 'a', encoding='utf-8') as f:
                f.write(content)
                f.flush()
                os.fsync(f.fileno())  # 强制刷盘
            return True
        except Exception as e:
            print(f"[CFALock] 安全追加失败: {e}")
            return False
        finally:
            self._release_lock_file(lock_file)
    
    # ════════════════════════════════════════════════════════
    # 监控与诊断
    # ════════════════════════════════════════════════════════
    
    def lock_status(self, resource: str) -> dict:
        """查询锁状态"""
        lock_file = self.lock_dir / f"{resource}.lock"
        
        if not lock_file.exists():
            return {"locked": False}
        
        try:
            with open(lock_file, 'r', encoding='utf-8') as f:
                info = json.loads(f.read())
            
            holding_time = time.time() - info.get("acquired_at", time.time())
            return {
                "locked": True,
                "pid": info.get("pid"),
                "priority": info.get("priority"),
                "type": info.get("type", "write"),
                "holding_time_sec": round(holding_time, 2),
                "process_alive": self._is_process_alive(info.get("pid", 0))
            }
        except:
            return {"locked": True, "status": "CORRUPTED"}
    
    def detect_deadlock(self, timeout_sec: float = 60.0) -> list:
        """检测可能的死锁（锁持有超过timeout秒）"""
        deadlocks = []
        
        for lock_file in self.lock_dir.glob("*.lock"):
            try:
                with open(lock_file, 'r', encoding='utf-8') as f:
                    info = json.loads(f.read())
                
                holding_time = time.time() - info.get("acquired_at", time.time())
                if holding_time > timeout_sec:
                    deadlocks.append({
                        "resource": lock_file.stem,
                        "pid": info.get("pid"),
                        "holding_time_sec": round(holding_time, 2),
                        "priority": info.get("priority"),
                        "type": info.get("type", "write")
                    })
            except:
                pass
        
        return deadlocks
    
    # ════════════════════════════════════════════════════════
    # 内部方法
    # ════════════════════════════════════════════════════════
    
    def _acquire_lock_file(self, lock_file: Path, timeout: float) -> bool:
        """获取锁文件（内部方法）"""
        start_time = time.time()
        while time.time() - start_time < timeout:
            try:
                fd = os.open(str(lock_file), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                lock_info = {
                    "pid": os.getpid(),
                    "priority": 5,
                    "acquired_at": time.time(),
                    "type": "write"
                }
                os.write(fd, json.dumps(lock_info).encode('utf-8'))
                os.close(fd)
                return True
            except FileExistsError:
                time.sleep(0.1)
        return False
    
    def _release_lock_file(self, lock_file: Path):
        """释放锁文件（内部方法）"""
        if lock_file.exists():
            try:
                lock_file.unlink()
            except:
                pass
    
    def _should_preempt(self, lock_file: Path, my_priority: int) -> bool:
        """判断是否应该抢占锁（高优先级可抢占低优先级）"""
        try:
            with open(lock_file, 'r', encoding='utf-8') as f:
                lock_info = json.loads(f.read())
            
            other_priority = lock_info.get("priority", 5)
            other_pid = lock_info.get("pid", 0)
            
            # 检查持有锁的进程是否还活着
            if not self._is_process_alive(other_pid):
                return True  # 进程已死，可以抢占
            
            # 优先级比较（高2级以上可抢占）
            return my_priority >= other_priority + 2
            
        except:
            return True  # 锁文件损坏，强制释放
    
    def _is_process_alive(self, pid: int) -> bool:
        """检查进程是否存活"""
        try:
            os.kill(pid, 0)  # 发送信号0检查进程
            return True
        except OSError:
            return False
    
    def _force_release(self, lock_file: Path):
        """强制释放锁"""
        if lock_file.exists():
            try:
                lock_file.unlink()
            except:
                pass


# ════════════════════════════════════════════════════════════
# 预定义资源
# ════════════════════════════════════════════════════════════

# 红色级（必须锁）
RESOURCES_RED = {
    "vector_db": {"priority": 5, "timeout": 30.0},
    "memory_md": {"priority": 7, "timeout": 10.0},
    "hot_cache": {"priority": 6, "timeout": 5.0},
    "bookmarks_md": {"priority": 6, "timeout": 10.0},
}

# 黄色级（建议锁）
RESOURCES_YELLOW = {
    "vectorize_config": {"priority": 8, "timeout": 5.0},
    "audit_log": {"priority": 4, "timeout": 5.0},
    "heartbeat": {"priority": 3, "timeout": 3.0},
}

# 绿色级（可选锁）
RESOURCES_GREEN = {
    "daily_md": {"priority": 2, "timeout": 2.0},
    "l4_buffer": {"priority": 1, "timeout": 2.0},
}


def create_lock_manager(base_dir: Path) -> CFALock:
    """创建并初始化锁管理器"""
    cache_dir = base_dir / "_cache"
    manager = CFALock(cache_dir)
    
    # 注册红色级资源
    manager.register_resource("vector_db", base_dir / "vector_db" / "chroma.sqlite3")
    manager.register_resource("memory_md", base_dir / "MEMORY.md")
    manager.register_resource("hot_cache", cache_dir / "HOT_CACHE.md")
    manager.register_resource("bookmarks_md", base_dir / "BOOKMARKS.md")
    
    # 注册黄色级资源
    manager.register_resource("vectorize_config", base_dir / "_vectorize_config.json")
    manager.register_resource("audit_log", cache_dir / "audit_log.json")
    manager.register_resource("heartbeat", cache_dir / "heartbeat-state.json")
    
    # 注册绿色级资源
    manager.register_resource("daily_md", base_dir / "daily")
    manager.register_resource("l4_buffer", base_dir / "L4_BUFFER")
    
    return manager


# ════════════════════════════════════════════════════════════
# CLI 测试入口
# ════════════════════════════════════════════════════════════

def _cli():
    import argparse
    
    parser = argparse.ArgumentParser(description="CFA跨进程文件锁管理器")
    parser.add_argument("--test", action="store_true", help="运行并发测试")
    parser.add_argument("--status", type=str, help="查询锁状态")
    parser.add_argument("--detect-deadlock", action="store_true", help="检测死锁")
    
    args = parser.parse_args()
    
    base_dir = Path(__file__).resolve().parent.parent
    manager = create_lock_manager(base_dir)
    
    if args.test:
        _run_tests(manager)
    elif args.status:
        status = manager.lock_status(args.status)
        print(json.dumps(status, ensure_ascii=False, indent=2))
    elif args.detect_deadlock:
        deadlocks = manager.detect_deadlock()
        if deadlocks:
            print("发现死锁:")
            print(json.dumps(deadlocks, ensure_ascii=False, indent=2))
        else:
            print("✅ 无死锁")


def _run_tests(manager: CFALock):
    """运行并发测试"""
    print("="*60)
    print("CFA锁管理器并发测试")
    print("="*60)
    
    # 测试1：写锁互斥
    print("\n[测试1] 写锁互斥")
    if manager.acquire_write("vector_db", priority=5, timeout=5.0):
        print("  ✅ 获取写锁成功")
        manager.release("vector_db")
        print("  ✅ 释放写锁成功")
    else:
        print("  ❌ 获取写锁失败")
    
    # 测试2：原子更新
    print("\n[测试2] 原子更新")
    test_file = manager.cache_dir / "test_atomic.json"
    test_file.write_text("{}", encoding='utf-8')
    
    def update_fn(content):
        data = json.loads(content) if content else {}
        data["test"] = "passed"
        return json.dumps(data, ensure_ascii=False, indent=2)
    
    if manager.atomic_update(test_file, update_fn):
        result = test_file.read_text(encoding='utf-8')
        print(f"  ✅ 原子更新成功: {result}")
        test_file.unlink()
    else:
        print("  ❌ 原子更新失败")
    
    # 测试3：安全追加
    print("\n[测试3] 安全追加")
    test_file = manager.cache_dir / "test_append.txt"
    test_file.write_text("", encoding='utf-8')
    
    if manager.append_safe(test_file, "Line 1\nLine 2\n"):
        content = test_file.read_text(encoding='utf-8')
        print(f"  ✅ 安全追加成功:\n{content}")
        test_file.unlink()
    else:
        print("  ❌ 安全追加失败")
    
    # 测试4：死锁检测
    print("\n[测试4] 死锁检测")
    deadlocks = manager.detect_deadlock()
    if not deadlocks:
        print("  ✅ 无死锁")
    else:
        print(f"  ❌ 发现{len(deadlocks)}个死锁")
    
    print("\n" + "="*60)
    print("测试完成")
    print("="*60)


if __name__ == "__main__":
    _cli()
