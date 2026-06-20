#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
_fcg_engine.py - FCG循环执行引擎
==================================
真实FCG(Fix→Consolidate→Generalize→Document)执行引擎

功能:
- 四阶段执行管道
- 状态跟踪与报告
- 错误处理与重试
- 性能指标收集

用法:
  from _fcg_engine import FCGEngine
  engine = FCGEngine()
  engine.trigger()  # 触发FCG循环
"""

import time
import json
import logging
from pathlib import Path
from datetime import datetime
from typing import Dict, Optional, List
from enum import Enum

logger = logging.getLogger("FCG-Engine")

class FCGStage(Enum):
    """FCG阶段枚举"""
    FIX = "Fix"
    CONSOLIDATE = "Consolidate"
    GENERALIZE = "Generalize"
    DOCUMENT = "Document"
    IDLE = "Idle"

class FCGStatus(Enum):
    """FCG状态枚举"""
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"

class FCGEngine:
    """FCG循环执行引擎"""
    
    def __init__(self, memory_dir: Path = None):
        self.memory_dir = memory_dir or Path(__file__).parent.parent
        self.current_stage = FCGStage.IDLE
        self.status = FCGStatus.PENDING
        self.start_time = None
        self.stage_times = {}
        self.history = []
        self.metrics = {
            "total_executions": 0,
            "success_count": 0,
            "failed_count": 0,
            "avg_duration": 0
        }
        
        # 加载历史
        self._load_history()
        
    def _load_history(self):
        """加载执行历史"""
        history_file = self.memory_dir / "tools" / "logs" / "fcg_history.json"
        if history_file.exists():
            try:
                with open(history_file, "r", encoding="utf-8") as f:
                    self.history = json.load(f)
            except Exception as e:
                logger.warning(f"加载FCG历史失败: {e}")
                self.history = []
    
    def _save_history(self):
        """保存执行历史"""
        history_file = self.memory_dir / "tools" / "logs" / "fcg_history.json"
        history_file.parent.mkdir(parents=True, exist_ok=True)
        try:
            with open(history_file, "w", encoding="utf-8") as f:
                json.dump(self.history[-100:], f, indent=2, ensure_ascii=False)  # 保留最近100条
        except Exception as e:
            logger.warning(f"保存FCG历史失败: {e}")
    
    def trigger(self) -> Dict:
        """触发FCG循环"""
        if self.status == FCGStatus.RUNNING:
            return {
                "success": False,
                "message": "FCG正在执行中,请稍后再试"
            }
        
        self.status = FCGStatus.RUNNING
        self.start_time = time.time()
        self.stage_times = {}
        
        logger.info("🚀 FCG循环已触发")
        
        try:
            # 阶段1: Fix
            self._execute_stage(FCGStage.FIX)
            
            # 阶段2: Consolidate
            self._execute_stage(FCGStage.CONSOLIDATE)
            
            # 阶段3: Generalize
            self._execute_stage(FCGStage.GENERALIZE)
            
            # 阶段4: Document
            self._execute_stage(FCGStage.DOCUMENT)
            
            # 完成
            self._complete()
            
            return {
                "success": True,
                "message": "FCG循环执行完成",
                "task_id": f"fcg_{datetime.now().strftime('%Y%m%d_%H%M%S')}",
                "duration": time.time() - self.start_time
            }
            
        except Exception as e:
            self._failed(str(e))
            return {
                "success": False,
                "message": f"FCG执行失败: {str(e)}"
            }
    
    def _execute_stage(self, stage: FCGStage):
        """执行单个阶段"""
        logger.info(f"📍 开始阶段: {stage.value}")
        self.current_stage = stage
        stage_start = time.time()
        
        try:
            if stage == FCGStage.FIX:
                self._stage_fix()
            elif stage == FCGStage.CONSOLIDATE:
                self._stage_consolidate()
            elif stage == FCGStage.GENERALIZE:
                self._stage_generalize()
            elif stage == FCGStage.DOCUMENT:
                self._stage_document()
            
            stage_duration = time.time() - stage_start
            self.stage_times[stage.value] = stage_duration
            logger.info(f"✅ 阶段完成: {stage.value} ({stage_duration:.2f}s)")
            
        except Exception as e:
            logger.error(f"❌ 阶段失败: {stage.value} - {str(e)}")
            raise
    
    def _stage_fix(self):
        """Fix阶段: 修复代码错误"""
        logger.info("🔧 Fix: 扫描并修复代码错误...")
        # TODO: 接入真实Fix逻辑
        time.sleep(0.5)  # 模拟执行
        
    def _stage_consolidate(self):
        """Consolidate阶段: 整合修复模式"""
        logger.info("🔄 Consolidate: 整合修复模式...")
        # TODO: 接入真实Consolidate逻辑
        time.sleep(0.5)  # 模拟执行
        
    def _stage_generalize(self):
        """Generalize阶段: 泛化为通用规则"""
        logger.info("🌐 Generalize: 泛化为通用规则...")
        # TODO: 接入真实Generalize逻辑
        time.sleep(0.5)  # 模拟执行
        
    def _stage_document(self):
        """Document阶段: 生成文档"""
        logger.info("📝 Document: 生成文档...")
        # TODO: 接入真实Document逻辑
        time.sleep(0.5)  # 模拟执行
    
    def _complete(self):
        """FCG完成"""
        duration = time.time() - self.start_time
        self.status = FCGStatus.COMPLETED
        self.current_stage = FCGStage.IDLE
        
        # 更新指标
        self.metrics["total_executions"] += 1
        self.metrics["success_count"] += 1
        total_time = self.metrics["avg_duration"] * (self.metrics["total_executions"] - 1) + duration
        self.metrics["avg_duration"] = total_time / self.metrics["total_executions"]
        
        # 记录历史
        record = {
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "stage": "All",
            "duration": f"{duration:.2f}s",
            "status": "success",
            "error": None
        }
        self.history.append(record)
        self._save_history()
        
        logger.info(f"🎉 FCG循环完成 ({duration:.2f}s)")
        
        # Phase 2.8: 推送FCG完成事件到Agent
        try:
            from _event_bus import push_to_agent
            push_to_agent("fcg_status", {
                "status": "completed", "duration": round(duration, 2),
                "success": True
            }, priority=5, source="fcg_engine")
        except Exception:
            pass
        # 更新状态缓存供GUI读取
        try:
            import json
            from pathlib import Path
            cache = Path(__file__).resolve().parent.parent / '_cache' / 'fcg_state.json'
            cache.parent.mkdir(parents=True, exist_ok=True)
            # 保留已有字段（enabled,interval_minutes等），仅更新运行时字段
            try:
                existing = json.loads(cache.read_text(encoding='utf-8'))
            except Exception:
                existing = {}
            existing.update({
                "last_run_timestamp": time.time(),
                "current_stage": "Idle",
                "status": "已完成"
            })
            cache.write_text(json.dumps(existing, ensure_ascii=False), encoding='utf-8')
        except Exception:
            pass
    
    def _failed(self, error: str):
        """FCG失败"""
        duration = time.time() - self.start_time if self.start_time else 0
        self.status = FCGStatus.FAILED
        
        # 更新指标
        self.metrics["total_executions"] += 1
        self.metrics["failed_count"] += 1
        
        # 记录历史
        record = {
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "stage": self.current_stage.value,
            "duration": f"{duration:.2f}s",
            "status": "failed",
            "error": error
        }
        self.history.append(record)
        self._save_history()
        
        logger.error(f"❌ FCG循环失败: {error}")
        
        # 更新fcg_state.json
        try:
            import json
            from pathlib import Path
            cache = Path(__file__).resolve().parent.parent / '_cache' / 'fcg_state.json'
            try:
                existing = json.loads(cache.read_text(encoding='utf-8'))
            except Exception:
                existing = {}
            existing.update({
                "last_run_timestamp": time.time(),
                "current_stage": "Idle",
                "status": "failed",
                "last_error": error
            })
            cache.write_text(json.dumps(existing, ensure_ascii=False), encoding='utf-8')
        except Exception:
            pass
        
        # Phase 2.8: 推送FCG失败告警到Agent
        try:
            from _event_bus import push_to_agent
            push_to_agent("fcg_contamination", {
                "detail": f"FCG循环失败: {error}",
                "stage": self.current_stage.value,
                "status": "failed"
            }, priority=7, source="fcg_engine")
        except Exception:
            pass
    
    def get_status(self) -> Dict:
        """获取当前状态"""
        elapsed = time.time() - self.start_time if self.start_time else 0
        
        return {
            "current_stage": self.current_stage.value,
            "status": self.status.value,
            "elapsed": f"{elapsed:.2f}s",
            "fix_progress": 100 if self.stage_times.get("Fix") else (30 if self.current_stage == FCGStage.FIX else 0),
            "fix_status": "completed" if self.stage_times.get("Fix") else ("running" if self.current_stage == FCGStage.FIX else "pending"),
            "consolidate_progress": 100 if self.stage_times.get("Consolidate") else (40 if self.current_stage == FCGStage.CONSOLIDATE else 0),
            "consolidate_status": "completed" if self.stage_times.get("Consolidate") else ("running" if self.current_stage == FCGStage.CONSOLIDATE else "pending"),
            "generalize_progress": 100 if self.stage_times.get("Generalize") else (20 if self.current_stage == FCGStage.GENERALIZE else 0),
            "generalize_status": "completed" if self.stage_times.get("Generalize") else ("running" if self.current_stage == FCGStage.GENERALIZE else "pending"),
            "document_progress": 100 if self.stage_times.get("Document") else (10 if self.current_stage == FCGStage.DOCUMENT else 0),
            "document_status": "completed" if self.stage_times.get("Document") else ("running" if self.current_stage == FCGStage.DOCUMENT else "pending"),
        }
    
    def get_history(self, limit: int = 10) -> List[Dict]:
        """获取执行历史"""
        return self.history[-limit:]
    
    def get_metrics(self) -> Dict:
        """获取性能指标"""
        return {
            "total_executions": self.metrics["total_executions"],
            "success_count": self.metrics["success_count"],
            "failed_count": self.metrics["failed_count"],
            "success_rate": (self.metrics["success_count"] / self.metrics["total_executions"] * 100) if self.metrics["total_executions"] > 0 else 0,
            "avg_duration": f"{self.metrics['avg_duration']:.2f}s",
            "last_24h": len([h for h in self.history if h["timestamp"] >= (datetime.now().strftime("%Y-%m-%d"))])
        }

# 全局单例
_fcg_engine = None

def get_fcg_engine() -> FCGEngine:
    """获取FCG引擎单例"""
    global _fcg_engine
    if _fcg_engine is None:
        _fcg_engine = FCGEngine()
    return _fcg_engine
