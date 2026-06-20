#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
_rts_pangu_adapter.py — 盘古RTS管道适配器
==========================================
盘古(思雅)作为24x7调度中枢：信号管道巡检→自动裁决→推送→质量监控→异常恢复
在cfa_agent.py主循环中调用run_cycle()
"""
import time, logging, threading
from pathlib import Path
from typing import Dict

logger = logging.getLogger("cfa.rts.pangu")


class PangURTSAdapter:
    def __init__(self):
        from _rts_config import PANGU
        self.cfg = PANGU
        self.max_signals = self.cfg.get("max_signals_per_cycle", 20)
        # 所有重型模块（RTSBridge/ArbitrationEngine/SignalPusher/QualityMonitor）延迟初始化
        # 调用 _ensure_initialized() 时才会执行 _init_modules()
        self.bridge = None
        self.arbitration = None
        self.pusher = None
        self.quality = None
        self._initialized = False
        self._cycle_count = 0
        self._last_full_report = 0.0
        self._running = False
        self._cycle_thread = None
        import os
        self._state_file = Path(__file__).parent.parent / "_cache" / "rts_adapter_state.json"
        # 不在 __init__ 调用 _load_state() — 延迟到 _ensure_initialized() 中按 settings 守卫执行

    @staticmethod
    def _rts_enabled_in_settings() -> bool:
        """检查 settings.json 中 rts.enabled 是否为 true"""
        try:
            import json
            _path = Path(__file__).parent.parent / "config" / "settings.json"
            if _path.exists():
                _cfg = json.loads(_path.read_text(encoding="utf-8"))
                return _cfg.get("rts", {}).get("enabled", False)
        except Exception:
            pass
        return False

    def _ensure_initialized(self):
        """延迟初始化：第一次需要 RTS 模块时调用，受 settings.json rts.enabled 守卫"""
        if self._initialized:
            return True
        # 守卫：settings.json 中 rts.enabled 必须为 true
        if not self._rts_enabled_in_settings():
            logger.debug("Pangu: 拒绝初始化 — settings.json rts.enabled=false")
            return False
        self._init_modules()
        if self.bridge and self.arbitration:
            self._initialized = True
            # 只有在模块初始化成功后，才尝试恢复运行状态
            self._load_state()
            logger.info("Pangu: 延迟初始化完成")
        return self._initialized

    def _init_modules(self):
        try:
            from _rts_bridge import RTSBridge
            self.bridge = RTSBridge()
            logger.info("Pangu: RTSBridge ready")
        except Exception as e:
            logger.warning(f"Pangu: RTSBridge init failed: {e}")
        try:
            from _rts_arbitration import ArbitrationEngine
            self.arbitration = ArbitrationEngine()
            logger.info("Pangu: ArbitrationEngine ready")
        except Exception as e:
            logger.warning(f"Pangu: ArbitrationEngine init failed: {e}")
        try:
            from _rts_signal_push import SignalPusher
            self.pusher = SignalPusher()
            logger.info("Pangu: SignalPusher ready")
        except Exception as e:
            logger.warning(f"Pangu: SignalPusher init failed: {e}")
        try:
            from _rts_quality import get_quality_monitor
            self.quality = get_quality_monitor()
            logger.info("Pangu: QualityMonitor ready")
        except Exception as e:
            logger.warning(f"Pangu: QualityMonitor init failed: {e}")

    def start(self):
        """Start auto-cycle background daemon thread"""
        # 确保已初始化（若 rts.enabled=false 则会拒绝）
        if not self._ensure_initialized():
            logger.warning("Pangu: auto-cycle 无法启动 — RTS 未启用")
            return False
        if self._cycle_thread and self._cycle_thread.is_alive():
            return True
        self._running = True
        self._cycle_thread = threading.Thread(target=self._cycle_loop, daemon=True, name="rts-cycle")
        self._cycle_thread.start()
        self._save_state()
        logger.info(f"Pangu: auto-cycle started (PID={__import__('os').getpid()})")
        return True

    def stop(self):
        """Stop auto-cycle"""
        self._running = False
        self._save_state()
        logger.info("Pangu: auto-cycle stopped")

    def _load_state(self):
        """Restore adapter running state from disk (带防御性校验)"""
        try:
            if not self._state_file.exists():
                return

            # 文件大小预检：>1MB 视为损坏，拒绝加载
            if self._state_file.stat().st_size > 1 * 1024 * 1024:
                logger.error("Pangu: state file >1MB, treating as corrupted — resetting")
                self._reset_corrupted_state()
                return

            import json
            state = json.loads(self._state_file.read_text(encoding="utf-8"))

            # 退出原因检查：crash_exit 不自动恢复（由未来熔断器写入）
            if state.get("exit_reason") == "crash_exit":
                logger.warning("Pangu: previous crash exit recorded, skipping auto-restore")
                return

            # 双重守卫：只有 settings.json 中 rts.enabled=true 才恢复运行状态
            if state.get("running") and not self._running and self._rts_enabled_in_settings():
                logger.info("Pangu: restoring previous running state from disk")
                self.start()
        except Exception:
            logger.exception("Pangu: state file corrupted — resetting")
            self._reset_corrupted_state()

    def _reset_corrupted_state(self):
        """Backup corrupted state file and reset to safe defaults"""
        try:
            import shutil
            bak = self._state_file.with_suffix(".bak")
            shutil.copy2(str(self._state_file), str(bak))
            logger.warning("Pangu: corrupted state backed up to %s", bak)
        except Exception:
            pass
        self._running = False
        self._save_state()

    def _save_state(self):
        """Persist adapter running state to disk"""
        try:
            import json, os
            self._state_file.parent.mkdir(parents=True, exist_ok=True)
            self._state_file.write_text(json.dumps({
                "running": self._running,
                "pid": os.getpid(),
                "ts": time.time(),
                "exit_reason": "normal_exit",
            }), encoding="utf-8")
        except Exception:
            pass

    def _cycle_loop(self):
        """Background loop: run_cycle every 30s"""
        _starvation_start = time.time()
        while self._running:
            try:
                if self._rts_enabled_in_settings():
                    _old_cycle = self._cycle_count
                    self.run_cycle()
                    # 数据源饥饿检测：超过 300s 无新 cycle 完成
                    if self._cycle_count > _old_cycle:
                        _starvation_start = time.time()
                    elif time.time() - _starvation_start > 300:
                        logger.critical("RTS 数据源全不可达超过 300s，检查数据源配置")
                        _starvation_start = time.time()  # 重置，避免重复刷屏
                else:
                    logger.warning("Pangu: auto-cycle 停止 — settings.json rts.enabled=false")
                    self._running = False
                    break
            except Exception as e:
                logger.error(f"Pangu: auto-cycle error: {e}")
            for _ in range(30):
                if not self._running:
                    break
                time.sleep(1)

    def _get_scan_symbols(self) -> set:
        try:
            import json, os
            fp = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "rts_core", "_scan_list.json")
            if os.path.exists(fp):
                with open(fp, "r", encoding="utf-8") as f:
                    data = json.load(f)
                return set(item.get("symbol","").replace("sh","").replace("sz","") for item in data if isinstance(item, dict))
        except: pass
        return set()

    def _get_dynamic_max_signals(self) -> int:
        """根据桥队列积压动态调整单次消费量"""
        if self.bridge is None:
            return self.max_signals
        qsize = self.bridge.queue_size()
        if qsize > 200:
            return min(80, qsize)  # 高积压: 加速消费
        elif qsize > 50:
            return 40  # 中等积压: 适度加速
        return self.max_signals  # 正常: 标准速率

    def run_cycle(self) -> dict:
        if not self._ensure_initialized():
            return {"ts": time.time(), "cycle": self._cycle_count, "signals_processed": 0,
                    "decisions": [], "errors": ["RTS 未初始化 (rts.enabled=false)"]}
        self._cycle_count += 1
        result = {"ts": time.time(), "cycle": self._cycle_count, "signals_processed": 0, "decisions": [], "errors": []}

        if self.bridge is None:
            result["errors"].append("bridge not initialized")
            return result

        try:
            signals = self.bridge.poll()
            result["signals_polled"] = len(signals)
        except Exception as e:
            result["errors"].append(f"poll error: {e}")
            return result

        # 将新信号按类型推入合路器
        from _rts_consolidator import get_consolidator
        cons = get_consolidator()
        batch = self.bridge.get_queue(self._get_dynamic_max_signals())

        # D-08: 自选股过滤（空列表时放行所有信号，避免误杀）
        scan_symbols = self._get_scan_symbols()
        if scan_symbols:
            filtered = []
            for s in batch:
                sym = s.get("symbol", "").replace("sh","").replace("sz","").split(".")[0]
                if sym in scan_symbols:
                    filtered.append(s)
            if len(filtered) != len(batch):
                logger.info(f"Scan filter: {len(batch)} -> {len(filtered)} signals")
            batch = filtered
        else:
            logger.debug("Scan list empty, processing ALL signals")

        # Queue pressure protection: dynamic threshold
        queue_size = self.bridge.queue_size()
        
        # 分类推入合路器（取消 frozen 冷却限制，全部由 signal_generated_dt + 新鲜度窗口判定）
        for sig in batch:
            signal_type = sig.get("signal_type", "live")
            if signal_type == "backtest":
                cons.push_backtest(sig)
            else:
                cons.push_live(sig)  # 实盘轨，后续由 arbitration + generated_at 判定新鲜度

        # 从合路器消费（优先 live）
        live_batch = cons.consume(max_count=self._get_dynamic_max_signals(), signal_type="live")
        backtest_batch = cons.consume(max_count=max(5, self._get_dynamic_max_signals()//4), signal_type="backtest")

        # 队列压力保护（仅作用于实盘信号）
        if self.quality:
            qp = self.quality.check_queue_pressure(queue_size)
            if qp["overflow"]:
                drop_threshold = 1 if queue_size > 300 else 2
                logger.warning(f"Queue overflow ({queue_size} pending), dropping stars<{drop_threshold}")
                live_batch = [s for s in live_batch if s.get("stars", 0) >= drop_threshold or s.get("level", "") in ("L2", "L3")]

        # Memory guard: if CFA+RTS RSS > 10GB, force GC and pause news
        self._check_memory_guard()

        # ── 跨周期共振缓存：收集批次内所有信号（双向共振：短↔长）──
        _ctx_cache = {}  # {symbol_direction: {generated_at, period}}
        for sig in live_batch + backtest_batch:
            _p = sig.get("period", "")
            _sym = sig.get("symbol", "").replace("sh","").replace("sz","").split(".")[0]
            _gen = sig.get("generated_at", sig.get("timestamp", 0))
            if _sym and _gen and _p:
                _key = f"{_sym}_{sig.get('direction','')}"
                if _key not in _ctx_cache or _gen > _ctx_cache[_key]["generated_at"]:
                    _ctx_cache[_key] = {"generated_at": _gen, "period": _p}

        # 新鲜度窗口映射
        _life_map = {"1m": 3600, "5m": 7200, "15m": 7200, "30m": 14400, "60m": 28800, "1d": 68*3600, "1w": 7*86400, "1M": 30*86400}

        decisions = []
        # 实盘仲裁（可推送）
        for sig in live_batch:
            try:
                # 共振判定：任何周期信号查同方向、不同周期的信号缓存
                _sig_p = sig.get("period", "")
                if _sig_p == "1m":  # 1m 不参与共振
                    pass
                else:
                    _sym = sig.get("symbol", "").replace("sh","").replace("sz","").split(".")[0]
                    _dir = sig.get("direction", "")
                    _gen = sig.get("generated_at", sig.get("timestamp", 0))
                    for _ck, _cv in _ctx_cache.items():
                        if _ck.startswith(f"{_sym}_") and _ck.endswith(f"_{_dir}"):
                            # 不同周期才共振
                            if _cv["period"] != _sig_p:
                                _life = _life_map.get(_cv["period"], 86400)
                                if 0 < _gen - _cv["generated_at"] < _life:
                                    sig["_resonance_boost"] = 0.15
                                    logger.info(f"共振 {_sym} {_dir} {_sig_p}+{_cv['period']}")
                                    break
                decision = self.arbitration.arbitrate(sig, mode="live")
                if "price" not in decision.get("signal", {}):
                    decision.setdefault("signal", {})["price"] = sig.get("price")
                decisions.append(decision)
                result["signals_processed"] += 1
            except Exception as e:
                result["errors"].append(f"arbitrate error: {e}")
        
        # 回测仲裁（仅记录，不推送）
        for sig in backtest_batch:
            try:
                sig["_backtest_mode"] = True
                decision = self.arbitration.arbitrate(sig, mode="backtest")
                decisions.append(decision)
            except Exception as e:
                result["errors"].append(f"backtest arbitrate error: {e}")

        result["decisions"] = [{"symbol": d.get("signal", {}).get("symbol", ""), "level": d.get("decision_level", ""), "score": d.get("final_score", 0), "price": d.get("signal", {}).get("price"), "signal_type": d.get("signal", {}).get("signal_type", "live")} for d in decisions]

        # 推送：仅实盘 HIGH 信号
        live_high = [d for d in decisions if d.get("decision_level") == "HIGH" and d.get("signal", {}).get("signal_type", "live") != "backtest"]
        if self.pusher and self.cfg["auto_push"] and live_high:
            try:
                push_result = self.pusher.push_all(live_high)
                result["push"] = push_result
            except Exception as e:
                result["errors"].append(f"push error: {e}")

        if time.time() - self._last_full_report > 300:
            self._write_status_report()
            self._last_full_report = time.time()

        return result

    def _write_status_report(self):
        try:
            bridge_stats = self.bridge.stats() if self.bridge else {}
            arb_stats = self.arbitration.stats() if self.arbitration else {}
            from _write_intent import write_intent
            write_intent("rts_pangu_status", "pangu", {"bridge": bridge_stats, "arbitration": arb_stats, "cycle": self._cycle_count})
        except Exception as e:
            logger.warning(f"status report failed: {e}")

    def get_status(self) -> dict:
        if not self._ensure_initialized():
            return {"status": "disabled", "message": "RTS 未启用", "rts_enabled": False}
        import os
        status = {
            "cycle": self._cycle_count,
            "bridge": self.bridge.stats() if self.bridge else "offline",
            "arbitration": self.arbitration.stats() if self.arbitration else "offline",
            "quality": self.quality.full_report() if self.quality else "offline",
            "rts_running": self._running,
            "rts_pid": os.getpid(),
            "rts_enabled": self._running,
        }
        # v2.3: DataProvider health metrics
        if self.arbitration and hasattr(self.arbitration, 'data_provider'):
            dp = self.arbitration.data_provider
            if dp:
                try:
                    status["data_provider"] = {
                        "quality": dp.get_quality_report(),
                        "cache_size": len(dp.cache),
                    }
                except Exception:
                    pass
        # v2.3: D-08: scan list stats
        try:
            scan_syms = self._get_scan_symbols()
            status["scan_list_size"] = len(scan_syms)
        except Exception:
            pass
        return status

    def get_source_health(self) -> dict:
        if not self._ensure_initialized():
            return {"status": "disabled", "message": "RTS 未启用"}
        try:
            from _rts_source import get_source_health
            return get_source_health()
        except Exception as e:
            return {"error": str(e)}

    def manual_arbitrate(self, signal: dict) -> dict:
        if not self._ensure_initialized():
            return {"error": "RTS not initialized (rts.enabled=false)"}
        if self.arbitration is None:
            return {"error": "arbitration not initialized"}
        return self.arbitration.arbitrate(signal)

    def process_feedback(self, signal_id: str, result_value: str = "", note: str = "", **kwargs) -> dict:
        try:
            # 记录交易反馈到统计（先记录，不受仲裁状态影响）
            self._record_feedback(signal_id, kwargs.get('price', 0), kwargs.get('volume', 0))
            if self.arbitration is None:
                return {"ok": True, "signal_id": signal_id, "result": "recorded", "note": "arbitration offline, stats recorded"}
            return self.arbitration.process_feedback(signal_id, result_value, note)
        except Exception as e:
            return {"error": str(e)}

    def _record_feedback(self, signal_id: str, price: float, volume: int):
        try:
            import json
            stats_file = Path(__file__).parent.parent / "_cache" / "rts_feedback_stats.json"
            stats = {"total": 0, "wins": 0, "total_pnl": 0, "avg_pnl": 0, "records": []}
            if stats_file.exists():
                stats = json.loads(stats_file.read_text(encoding="utf-8"))
            stats["total"] += 1
            pnl = price * volume * 0.01  # 简化：1%波动模拟盈亏
            stats["total_pnl"] += pnl
            if pnl > 0:
                stats["wins"] += 1
            stats["avg_pnl"] = round(stats["total_pnl"] / stats["total"], 2)
            stats["records"].append({"signal_id": signal_id, "price": price, "volume": volume, "pnl": pnl, "ts": __import__('time').time()})
            if len(stats["records"]) > 100:
                stats["records"] = stats["records"][-100:]
            stats_file.parent.mkdir(parents=True, exist_ok=True)
            stats_file.write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
        except:
            pass

    def get_feedback_stats(self) -> dict:
        if not self._ensure_initialized():
            return {"total": 0, "wins": 0, "win_rate": 0, "total_pnl": 0, "avg_pnl": 0, "status": "disabled", "message": "RTS 未启用"}
        try:
            import json
            stats_file = Path(__file__).parent.parent / "_cache" / "rts_feedback_stats.json"
            if stats_file.exists():
                stats = json.loads(stats_file.read_text(encoding="utf-8"))
                total = stats.get("total", 0)
                wins = stats.get("wins", 0)
                return {
                    "total": total,
                    "wins": wins,
                    "win_rate": round(wins / total * 100, 1) if total > 0 else 0,
                    "total_pnl": round(stats.get("total_pnl", 0), 2),
                    "avg_pnl": stats.get("avg_pnl", 0),
                    "status": "ok"
                }
        except:
            pass
        return {"total": 0, "wins": 0, "win_rate": 0, "total_pnl": 0, "avg_pnl": 0, "status": "ok"}

    def get_signal_log(self, limit: int = 20) -> list:
        if not self._ensure_initialized():
            return [{"error": "RTS not initialized (rts.enabled=false)"}]
        logs = []
        try:
            from _write_intent import get_intent_log
            records = get_intent_log().read_all()
            rts_records = [r for r in records if r.get("operation", "").startswith("rts_")][-limit:]
            for r in rts_records:
                logs.append({"seq": r.get("seq"), "op": r.get("operation"), "ts": r.get("datetime"), "data": r.get("data", {})})
        except Exception as e:
            logs.append({"error": str(e)})
        return logs

    def _check_memory_guard(self):
        try:
            import psutil, gc
            proc = psutil.Process()
            rss_gb = proc.memory_info().rss / 1024**3
            if rss_gb > 10:
                gc.collect()
        except:
            pass


_adapter = None


def get_adapter(auto_start: bool = False) -> PangURTSAdapter:
    """获取 RTS/Pangu 适配器单例

    - 受 settings.json rts.enabled 守卫：禁用时返回空壳适配器（不初始化任何模块）
    - auto_start=True 且 rts.enabled=true 时自动启动 auto-cycle
    """
    global _adapter
    if _adapter is None:
        _adapter = PangURTSAdapter()
        if auto_start:
            _adapter.start()
    return _adapter


def get_rts_enabled() -> bool:
    """外部判断 RTS 是否启用（给 API 端点守卫使用）"""
    return PangURTSAdapter._rts_enabled_in_settings()


# === V6 Evolution Circuit Breaker ===
class EvolutionBreaker:
    def __init__(self):
        self.failures = {"indicator_weight": 0, "time_decay": 0, "fcg_trust": 0}
        self.max = {"indicator_weight": 3, "time_decay": 5, "fcg_trust": 2}
        self.cooldown_h = {"indicator_weight": 24, "time_decay": 72, "fcg_trust": 168}
        self.last = {}
    def check(self, dim): 
        return self.failures.get(dim, 0) < self.max.get(dim, 5)
    def record(self, dim, win_after, win_before):
        if win_after < win_before * 0.9:
            self.failures[dim] = self.failures.get(dim, 0) + 1
    def reset(self, dim):
        self.failures[dim] = 0


# === Audit Fix: 实盘盈亏跟踪 ===
class PnLTracker:
    def __init__(self):
        self.records = []
        self._load()
    def _load(self):
        try:
            import json
            from pathlib import Path
            fp = Path(__file__).parent.parent / '_cache' / 'rts_pnl.json'
            if fp.exists():
                self.records = json.loads(fp.read_text(encoding='utf-8'))
        except: pass
    def _save(self):
        try:
            import json
            from pathlib import Path
            fp = Path(__file__).parent.parent / '_cache' / 'rts_pnl.json'
            fp.parent.mkdir(parents=True, exist_ok=True)
            fp.write_text(json.dumps(self.records[-100:], ensure_ascii=False, indent=2), encoding='utf-8')
        except: pass
    def record(self, signal_id, entry_price, exit_price, volume, direction):
        pnl = (exit_price - entry_price) * volume if direction == 'BUY' else (entry_price - exit_price) * volume
        self.records.append({'signal_id': signal_id, 'entry': entry_price, 'exit': exit_price, 'volume': volume, 'direction': direction, 'pnl': round(pnl,2)})
        self._save()
    def stats(self):
        if not self.records: return {'total': 0, 'win_rate': 0, 'total_pnl': 0}
        wins = sum(1 for r in self.records if r['pnl'] > 0)
        total_pnl = sum(r['pnl'] for r in self.records)
        return {'total': len(self.records), 'wins': wins, 'win_rate': round(wins/len(self.records)*100,1), 'total_pnl': round(total_pnl,2)}
_tracker = None
def get_pnl_tracker():
    global _tracker
    if _tracker is None: _tracker = PnLTracker()
    return _tracker
