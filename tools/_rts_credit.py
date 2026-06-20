#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
_rts_credit.py — AI信用评分系统
================================
BossR 设计哲学 P4/P6: "偷懒一次 → 信用衰减，连续偷懒 → 降级执行"

信用 = 满分100。违规扣分，连续合规回血。低于60告警，低于30阻断写操作。
"""
import json, os, time
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
STATE_FILE = BASE / "_cache" / "ai_credit.json"

SCORING = {
    "max": 100,
    "min": 0,
    "penalty_no_verify": 10,       # 报告前未验证
    "penalty_encoding_corrupt": 20, # 编码损坏
    "penalty_git_uncommitted": 5,   # 文件未提交
    "penalty_skip_summary": 10,     # 不写总结
    "penalty_skip_cleanup": 5,      # 不清理临时文件
    "recovery_per_clean_cycle": 1,  # 每次巡检全通过回血(正常区)
    "recovery_low_bonus": 2,        # 低分区额外回血(阻断线下每次+3)
    "recovery_max_per_hour": 5,     # 每小时最多回血
    "warn_threshold": 60,           # <60 GUI黄色告警
    "block_threshold": 30,          # <30 阻断写操作
    "hysteresis_duration": 1800,    # 跨过阻断线后的保护期(秒)=30分钟
}

class CreditEngine:
    def __init__(self):
        self.state = self._load()

    def _load(self):
        if STATE_FILE.exists():
            try:
                return json.loads(STATE_FILE.read_text(encoding="utf-8"))
            except:
                pass
        return {"score": SCORING["max"], "history": [], "last_recovery": 0, "recovery_today": 0, "hysteresis_until": 0}

    def _save(self):
        STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
        # Keep last 50 history entries
        self.state["history"] = self.state["history"][-50:]
        STATE_FILE.write_text(json.dumps(self.state, ensure_ascii=False, indent=2), encoding="utf-8")

    def penalize(self, violation_type: str, detail: str = "") -> dict:
        penalty_map = {
            "no_verify": SCORING["penalty_no_verify"],
            "encoding_corrupt": SCORING["penalty_encoding_corrupt"],
            "git_uncommitted": SCORING["penalty_git_uncommitted"],
            "skip_summary": SCORING["penalty_skip_summary"],
            "skip_cleanup": SCORING["penalty_skip_cleanup"],
        }
        points = penalty_map.get(violation_type, 5)
        self.state["score"] = max(SCORING["min"], self.state["score"] - points)
        self.state["history"].append({
            "ts": time.time(),
            "type": "penalty",
            "violation": violation_type,
            "points": -points,
            "score_after": self.state["score"],
            "detail": detail
        })
        self._save()
        return self.status()

    def recover(self) -> dict:
        now = time.time()
        if now - self.state["last_recovery"] < 3600:
            if self.state["recovery_today"] >= SCORING["recovery_max_per_hour"]:
                return self.status()
        # B: 低分区加速回血 — 分数 < 阻断线时每次多加 recovery_low_bonus
        bonus = SCORING["recovery_low_bonus"] if self.state["score"] < SCORING["block_threshold"] else 0
        increment = SCORING["recovery_per_clean_cycle"] + bonus
        old_score = self.state["score"]
        self.state["score"] = min(SCORING["max"], self.state["score"] + increment)
        self.state["last_recovery"] = now
        self.state["recovery_today"] += increment
        self.state["history"].append({
            "ts": now,
            "type": "recovery",
            "points": +increment,
            "score_after": self.state["score"],
            "detail": f"bonus={bonus}" if bonus else ""
        })
        # A: 滞后保护 — 从阻断区跨过阈值时启动 30 分钟保护期
        if old_score < SCORING["block_threshold"] and self.state["score"] >= SCORING["block_threshold"]:
            self.state["hysteresis_until"] = now + SCORING["hysteresis_duration"]
        self._save()
        return self.status()

    def status(self) -> dict:
        now = time.time()
        s = self.state["score"]
        in_hysteresis = self.state.get("hysteresis_until", 0) > now

        # 清理过期滞后保护
        if self.state.get("hysteresis_until", 0) > 0 and not in_hysteresis:
            self.state["hysteresis_until"] = 0
            self._save()

        if in_hysteresis:
            # A: 滞后保护期内 — 强制可写, 等级按分数降一级但不阻断
            can_write = True
            if s <= SCORING["warn_threshold"]:
                level = "warning"
            else:
                level = "normal"
        else:
            if s <= SCORING["block_threshold"]:
                level = "blocked"
            elif s <= SCORING["warn_threshold"]:
                level = "warning"
            else:
                level = "normal"
            can_write = s > SCORING["block_threshold"]

        penalty_count = sum(1 for h in self.state["history"][-20:] if h.get("type") == "penalty")
        return {
            "score": s,
            "max": SCORING["max"],
            "level": level,
            "recent_penalties": penalty_count,
            "can_write": can_write,
            "hysteresis_remaining": max(0, int(self.state.get("hysteresis_until", 0) - now)) if in_hysteresis else 0,
            "history": self.state["history"][-5:]
        }

    def reset(self):
        self.state = {"score": SCORING["max"], "history": [], "last_recovery": 0, "recovery_today": 0, "hysteresis_until": 0}
        self._save()


_engine = None

def get_credit() -> CreditEngine:
    global _engine
    if _engine is None:
        _engine = CreditEngine()
    return _engine
