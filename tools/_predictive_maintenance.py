#!/usr/bin/env python3
# encoding: utf-8
"""
_predictive_maintenance.py — CFA预测性维护引擎 v1.0
====================================================
基于历史趋势预测即将失效的机制,提前触发维护操作。

功能:
  1. 失效预测 - 基于线性回归预测关键指标何时低于阈值
  2. 维护调度 - 根据预测结果安排维护窗口
  3. 主动修复 - 在故障发生前执行预防性修复
  4. 维护日志 - 记录所有预测和维护操作

用法:
  python _predictive_maintenance.py --check     # 检查预测状态
  python _predictive_maintenance.py --maintain  # 执行预防性维护
  python _predictive_maintenance.py --report    # 生成维护报告

作者: 思雅
创建: 2026-05-22
"""

import sys
import os
import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional

# ═══ CFA 依赖自举 ═══
_mydir = os.path.dirname(os.path.abspath(__file__))
_boot = os.path.join(_mydir, '..', 'deps_tools', '_bootstrap.py')
if os.path.exists(_boot):
    exec(open(_boot, encoding='utf-8').read())
# ══════════════════════════════════════════════════════════════════════

# 导入许可证强制执行器
try:
    sys.path.insert(0, _mydir)
    from _license_enforcer import get_enforcer
    LICENSE_AVAILABLE = True
except ImportError:
    LICENSE_AVAILABLE = False

BASE_DIR = Path(__file__).resolve().parent.parent
CACHE_DIR = BASE_DIR / "_cache"
TREND_REPORT_FILE = CACHE_DIR / "trend_report.json"
MAINTENANCE_LOG_FILE = CACHE_DIR / "maintenance_log.json"


def log(msg: str):
    ts = datetime.now().strftime("%H:%M:%S")
    print(f"[{ts}] {msg}")


class PredictiveMaintenanceEngine:
    """预测性维护引擎"""
    
    def __init__(self):
        self.cache_dir = CACHE_DIR
        self.trend_report = {}
        self.maintenance_log = []
        self.predictions = []
        self.actions = []
    
    def load_trend_report(self) -> bool:
        """加载趋势分析报告"""
        if not TREND_REPORT_FILE.exists():
            log("⚠️ 无趋势报告,无法预测")
            return False
        
        try:
            with open(TREND_REPORT_FILE, 'r', encoding='utf-8') as f:
                self.trend_report = json.load(f)
            log(f"✓ 已加载趋势报告")
            return True
        except Exception as e:
            log(f"✗ 加载失败: {e}")
            return False
    
    def load_maintenance_log(self):
        """加载维护日志"""
        if MAINTENANCE_LOG_FILE.exists():
            try:
                with open(MAINTENANCE_LOG_FILE, 'r', encoding='utf-8') as f:
                    self.maintenance_log = json.load(f)
            except:
                self.maintenance_log = []
    
    def check_predictions(self) -> List[Dict]:
        """检查预测状态"""
        # 许可证检查(防绕过)
        if LICENSE_AVAILABLE:
            try:
                enforcer = get_enforcer()
                if not enforcer.enforce_before_action("predict"):
                    log("❌ 预测维护授权不足")
                    return []
            except Exception:
                pass  # 降级:允许执行
        
        log("\n🔮 预测性维护检查...")
        
        self.predictions = self.trend_report.get("predictions", [])
        
        if not self.predictions:
            log("  ✓ 无预测故障")
            return []
        
        log(f"  发现 {len(self.predictions)} 个预测:")
        for pred in self.predictions:
            severity_icon = {"high": "🔴", "medium": "🟡", "low": "🟢"}.get(pred.get("severity", "low"), "⚪")
            log(f"    {severity_icon} {pred['message']}")
        
        return self.predictions
    
    def schedule_maintenance(self) -> List[Dict]:
        """根据预测安排维护"""
        log("\n📅 维护调度...")
        
        actions = []
        
        for pred in self.predictions:
            action = {
                "timestamp": datetime.now().isoformat(),
                "prediction": pred,
                "action": None,
                "urgency": "low",
                "scheduled_time": None
            }
            
            # 根据严重度和预计时间决定紧急度
            if pred["severity"] == "high" and pred.get("estimated_checks", 999) < 5:
                action["urgency"] = "immediate"
                action["action"] = "execute_now"
                action["scheduled_time"] = datetime.now().isoformat()
                log(f"  🚨 立即执行: {pred['message']}")
            
            elif pred["severity"] == "high" and pred.get("estimated_checks", 999) < 10:
                action["urgency"] = "high"
                action["action"] = "schedule_next_session"
                action["scheduled_time"] = (datetime.now() + timedelta(hours=2)).isoformat()
                log(f"  ⏰ 下次会话: {pred['message']}")
            
            elif pred["severity"] == "medium" and pred.get("estimated_checks", 999) < 15:
                action["urgency"] = "medium"
                action["action"] = "schedule_today"
                action["scheduled_time"] = (datetime.now() + timedelta(hours=8)).isoformat()
                log(f"  📆 今日安排: {pred['message']}")
            
            else:
                action["urgency"] = "low"
                action["action"] = "monitor"
                action["scheduled_time"] = (datetime.now() + timedelta(days=1)).isoformat()
                log(f"  👀 持续监控: {pred['message']}")
            
            actions.append(action)
        
        self.actions = actions
        return actions
    
    def execute_preventive_maintenance(self) -> List[Dict]:
        """执行预防性维护"""
        log("\n🔧 执行预防性维护...")
        
        executed = []
        
        for action in self.actions:
            if action["action"] != "execute_now":
                continue
            
            pred = action["prediction"]
            
            # 根据预测类型执行对应维护
            if pred["metric"] == "index_coverage":
                result = self._maintain_index_coverage(pred)
                executed.append(result)
                log(f"  ✅ {result['message']}")
            
            elif pred["metric"] == "failed_count":
                result = self._maintain_failed_count(pred)
                executed.append(result)
                log(f"  ✅ {result['message']}")
        
        return executed
    
    def _maintain_index_coverage(self, prediction: Dict) -> Dict:
        """维护索引覆盖率"""
        # 尝试重新向量化
        import subprocess
        
        try:
            result = subprocess.run(
                ["python", str(BASE_DIR / "tools" / "_auto_index.py"), "--init", "--priority"],
                capture_output=True,
                text=True,
                timeout=120,
                cwd=str(BASE_DIR),
                encoding='utf-8',
                errors='replace'
            )
            
            if result.returncode == 0:
                return {
                    "metric": "index_coverage",
                    "action": "reindex",
                    "status": "success",
                    "message": "已执行重新向量化,索引覆盖率应已恢复",
                    "timestamp": datetime.now().isoformat()
                }
            else:
                return {
                    "metric": "index_coverage",
                    "action": "reindex",
                    "status": "failed",
                    "message": f"重新向量化失败: {result.stderr[:200]}",
                    "timestamp": datetime.now().isoformat()
                }
        except Exception as e:
            return {
                "metric": "index_coverage",
                "action": "reindex",
                "status": "error",
                "message": f"执行异常: {str(e)}",
                "timestamp": datetime.now().isoformat()
            }
    
    def _maintain_failed_count(self, prediction: Dict) -> Dict:
        """维护故障数量"""
        # 运行完整健康检查以定位问题
        import subprocess
        
        try:
            result = subprocess.run(
                ["python", str(BASE_DIR / "tools" / "_auto_verify.py"), "--startup"],
                capture_output=True,
                text=True,
                timeout=60,
                cwd=str(BASE_DIR),
                encoding='utf-8',
                errors='replace'
            )
            
            return {
                "metric": "failed_count",
                "action": "full_check",
                "status": "completed",
                "message": "已执行完整健康检查,请查看health_report.json",
                "timestamp": datetime.now().isoformat()
            }
        except Exception as e:
            return {
                "metric": "failed_count",
                "action": "full_check",
                "status": "error",
                "message": f"执行异常: {str(e)}",
                "timestamp": datetime.now().isoformat()
            }
    
    def save_maintenance_log(self):
        """保存维护日志"""
        # 添加新记录
        for action in self.actions:
            self.maintenance_log.append({
                "type": "predictive_maintenance",
                "timestamp": datetime.now().isoformat(),
                "prediction": action["prediction"],
                "action": action["action"],
                "urgency": action["urgency"]
            })
        
        # 只保留最近100条
        self.maintenance_log = self.maintenance_log[-100:]
        
        with open(MAINTENANCE_LOG_FILE, 'w', encoding='utf-8') as f:
            json.dump(self.maintenance_log, f, ensure_ascii=False, indent=2)
        
        log(f"\n💾 维护日志已保存: {MAINTENANCE_LOG_FILE}")
    
    def generate_report(self) -> str:
        """生成维护报告"""
        report_lines = [
            "\n" + "="*60,
            "CFA预测性维护报告",
            "="*60,
            f"\n生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            f"\n📊 预测摘要:",
            f"  预测数量: {len(self.predictions)}",
            f"  高严重度: {sum(1 for p in self.predictions if p.get('severity') == 'high')}",
            f"  中严重度: {sum(1 for p in self.predictions if p.get('severity') == 'medium')}",
            f"  低严重度: {sum(1 for p in self.predictions if p.get('severity') == 'low')}",
            f"\n📅 维护调度:",
            f"  立即执行: {sum(1 for a in self.actions if a['urgency'] == 'immediate')}",
            f"  下次会话: {sum(1 for a in self.actions if a['urgency'] == 'high')}",
            f"  今日安排: {sum(1 for a in self.actions if a['urgency'] == 'medium')}",
            f"  持续监控: {sum(1 for a in self.actions if a['urgency'] == 'low')}",
            f"\n📋 详细预测:"
        ]
        
        for pred in self.predictions:
            severity_icon = {"high": "🔴", "medium": "🟡", "low": "🟢"}.get(pred.get("severity", "low"), "⚪")
            report_lines.append(f"\n  {severity_icon} {pred['message']}")
            report_lines.append(f"    当前值: {pred.get('current_value', 'N/A')}")
            report_lines.append(f"    阈值: {pred.get('threshold', 'N/A')}")
            report_lines.append(f"    预计: {pred.get('estimated_checks', 'N/A')}次检查后")
            report_lines.append(f"    建议: {pred.get('recommendation', 'N/A')}")
        
        report_lines.append("\n" + "="*60)
        
        return "\n".join(report_lines)
    
    def run_full_check(self):
        """执行完整预测性维护检查"""
        log("="*60)
        log("CFA预测性维护引擎")
        log("="*60)
        
        # 1. 加载数据
        if not self.load_trend_report():
            return
        
        self.load_maintenance_log()
        
        # 2. 检查预测
        self.check_predictions()
        
        # 3. 调度维护
        self.schedule_maintenance()
        
        # 4. 执行紧急维护
        executed = self.execute_preventive_maintenance()
        
        # 5. 保存日志
        self.save_maintenance_log()
        
        # 6. 生成报告
        report = self.generate_report()
        print(report)
        
        return {
            "predictions": self.predictions,
            "actions": self.actions,
            "executed": executed
        }


def main():
    import argparse
    
    parser = argparse.ArgumentParser(description="CFA预测性维护引擎")
    parser.add_argument("--check", action="store_true", help="检查预测状态")
    parser.add_argument("--maintain", action="store_true", help="执行预防性维护")
    parser.add_argument("--report", action="store_true", help="生成维护报告")
    
    args = parser.parse_args()
    
    engine = PredictiveMaintenanceEngine()
    
    if args.maintain:
        engine.run_full_check()
    elif args.check:
        engine.load_trend_report()
        engine.check_predictions()
    elif args.report:
        engine.load_trend_report()
        engine.load_maintenance_log()
        engine.check_predictions()
        engine.schedule_maintenance()
        print(engine.generate_report())
    else:
        # 默认执行完整检查
        engine.run_full_check()


if __name__ == "__main__":
    main()
