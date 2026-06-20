#!/usr/bin/env python3
"""
_alert_orchestrator.py - 告警调度器（避免分身爆炸）

功能：
1. 告警收集 - 不立即发送，先缓存
2. 定时汇总 - 每60秒汇总一次
3. 类型合并 - 同类告警合并为一条
4. 冷却限制 - 同类告警5分钟内只发一次
5. 每日限额 - 每天最多100次API调用
"""

import time
import logging
import threading
from pathlib import Path
from datetime import datetime

logger = logging.getLogger(__name__)


class AlertOrchestrator:
    """告警调度器 - 汇总+限流+合并"""
    
    def __init__(self, wechat_sender=None):
        self.wechat_sender = wechat_sender
        self.pending_alerts = []
        self.batch_interval = 60  # 60秒汇总一次
        self.last_flush = time.time()
        self.daily_count = 0
        self.daily_date = datetime.now().date()
        self.max_daily = 100
        self.cooldowns = {}  # 同类告警冷却
        self.cooldown_seconds = 300  # 5分钟
        self._lock = threading.Lock()  # 防止并发flush
        # 启动预检：_cache 目录可写性
        self._cache_dir = Path(__file__).resolve().parent.parent / "_cache"
        try:
            self._cache_dir.mkdir(parents=True, exist_ok=True)
            test_file = self._cache_dir / ".write_test"
            test_file.write_text("", encoding='utf-8')
            test_file.unlink()
        except (OSError, PermissionError) as e:
            logger.warning(f"[AlertOrchestrator] _cache 目录不可写: {e} — 告警通道自检日志将降级到 stderr")
        
    def add_alert(self, alert):
        """收集告警，不立即发送"""
        with self._lock:
            self.pending_alerts.append(alert)
    
    def check_and_flush(self):
        """检查是否需要flush（由调用方定期调用）"""
        with self._lock:
            now = time.time()
            if now - self.last_flush >= self.batch_interval:
                self._flush_internal()
    
    def _flush_internal(self):
        """内部flush方法（必须在锁内调用）"""
        if not self.pending_alerts:
            self.last_flush = time.time()
            return
        
        # 重置每日计数器
        if datetime.now().date() != self.daily_date:
            self.daily_count = 0
            self.daily_date = datetime.now().date()
        
        if self.daily_count >= self.max_daily:
            logger.warning(f"[AlertOrchestrator] 每日限额{self.max_daily}已用完")
            self.pending_alerts.clear()
            self.last_flush = time.time()
            return
        
        # 按类型分组
        grouped = {}
        for alert in self.pending_alerts:
            alert_type = alert.get('type', 'unknown')
            grouped.setdefault(alert_type, []).append(alert)
        
        total_alerts = len(self.pending_alerts)
        
        # 检查冷却：过滤仍在冷却中的告警类型（使用 monotonic 计算间隔）
        now = time.monotonic()
        active_groups = {}
        dropped_by_cooldown = 0
        for alert_type, alerts in sorted(grouped.items()):
            last_sent = self.cooldowns.get(alert_type, 0)
            if now - last_sent < self.cooldown_seconds:
                dropped_by_cooldown += len(alerts)
                continue
            active_groups[alert_type] = alerts
        
        if not active_groups:
            logger.info(f"[AlertOrchestrator] {total_alerts}条告警均在冷却期内，丢弃")
            self.pending_alerts.clear()
            self.last_flush = time.time()
            return
        
        # 合并所有类型为1条消息
        msg = f"[汇总] 过去{self.batch_interval}秒内共{total_alerts}条告警:\n\n"
        
        for alert_type, alerts in sorted(active_groups.items()):
            msg += f"**{alert_type.replace('_', ' ').upper()}** ({len(alerts)}条):\n"
            for i, a in enumerate(alerts[:3], 1):
                alert_msg = a.get('msg', a.get('natural_language', str(a)[:80]))
                msg += f"  {i}. {alert_msg[:60]}\n"
            if len(alerts) > 3:
                msg += f"  ...及其他{len(alerts)-3}条\n"
            msg += "\n"
        
        if dropped_by_cooldown > 0:
            msg += f"*冷却丢弃: {dropped_by_cooldown}条（{self.cooldown_seconds}s内重复类型）*\n"
        
        # 发送
        sent_count = 0
        if self.wechat_sender and self.wechat_sender.enabled:
            try:
                self.wechat_sender.send_alert(
                    title="⚠️ CFA Agent告警汇总",
                    content=msg
                )
                self.daily_count += 1
                sent_count = 1
                # 记录冷却时间（每种告警类型独立，使用实时时间戳避免竞态）
                # 注：使用 time.monotonic() 计算间隔，免疫 NTP 跳变
                send_ts = time.monotonic()
                for alert_type in active_groups:
                    self.cooldowns[alert_type] = send_ts
                logger.info(f"[AlertOrchestrator] 发送1条汇总告警（{total_alerts}条合并, {dropped_by_cooldown}条冷却丢弃）")
            except Exception as e:
                # 推送失败记入专用日志，用于告警通道自监控
                fail_log = str(self._cache_dir / "alert_channel_fail.log")
                try:
                    with open(fail_log, 'a', encoding='utf-8') as f:
                        f.write(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 推送失败: {e}\n")
                except (OSError, PermissionError) as log_e:
                    # 自检日志也写入失败 → 降级到 stderr，确保至少被进程采集器捕获
                    import sys as _sys
                    _sys.stderr.write(
                        f"[AlertOrchestrator] 推送失败: {e} 且告警日志写入失败: {log_e}\n"
                    )
                logger.warning(f"[AlertOrchestrator] 发送失败: {e}")
        
        logger.info(f"[AlertOrchestrator] 发送{sent_count}组合并告警，剩余{len(self.pending_alerts)}条已丢弃")
        self.pending_alerts.clear()
        self.last_flush = time.time()
    
    def flush(self):
        """公开flush方法（线程安全）"""
        with self._lock:
            self._flush_internal()
    
    def force_flush(self):
        """强制立即发送（用于关闭时清理）"""
        self.batch_interval = 0  # 立即触发
        self.flush()
