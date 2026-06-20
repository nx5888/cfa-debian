#!/usr/bin/env python3
# encoding: utf-8
"""
_trend_analyzer.py — CFA健康趋势分析引擎 v1.0
================================================
基于历史健康报告生成趋势分析,检测持续性退化,预测未来故障。

功能:
  1. 历史报告聚合 - 从health_report.json序列读取历史数据
  2. 趋势检测 - 识别连续下降/上升的模式
  3. 退化预警 - 检测关键指标的持续性退化
  4. 趋势可视化 - 生成ASCII趋势图
  5. 预测分析 - 基于趋势预测未来失效时间

用法:
  python _trend_analyzer.py --analyze    # 分析趋势
  python _trend_analyzer.py --chart      # 生成趋势图
  python _trend_analyzer.py --predict    # 预测未来状态
  python _trend_analyzer.py --all        # 执行全部分析

作者: 思雅
创建: 2026-05-22
"""

import sys
import os
import json
import glob
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Tuple, Optional
from collections import defaultdict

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
HISTORY_DIR = CACHE_DIR / "health_history"
TREND_REPORT_FILE = CACHE_DIR / "trend_report.json"


def log(msg: str):
    ts = datetime.now().strftime("%H:%M:%S")
    print(f"[{ts}] {msg}")


class TrendAnalyzer:
    """健康趋势分析器"""
    
    def __init__(self):
        self.base_dir = BASE_DIR
        self.cache_dir = CACHE_DIR
        self.history_dir = HISTORY_DIR
        self.history_dir.mkdir(parents=True, exist_ok=True)
        
        self.reports = []
        self.trends = {
            "timestamp": datetime.now().isoformat(),
            "analysis_window": "7d",  # 分析窗口:7天
            "metrics": {},
            "alerts": [],
            "predictions": []
        }
    
    def load_history(self) -> int:
        """加载历史健康报告"""
        # 1. 从health_history目录加载归档报告
        history_files = sorted(self.history_dir.glob("health_*.json"))
        
        # 2. 加载当前报告
        current_report = self.cache_dir / "health_report.json"
        if current_report.exists():
            try:
                with open(current_report, 'r', encoding='utf-8') as f:
                    report = json.load(f)
                report["_archived_at"] = datetime.now().isoformat()
                self.reports.append(report)
            except:
                pass
        
        # 3. 加载历史归档
        for hf in history_files:
            try:
                with open(hf, 'r', encoding='utf-8') as f:
                    report = json.load(f)
                self.reports.append(report)
            except:
                pass
        
        # 4. 按时间排序
        self.reports.sort(key=lambda r: r.get("timestamp", ""))
        
        log(f"加载 {len(self.reports)} 份历史报告")
        return len(self.reports)
    
    def archive_current_report(self):
        """归档当前报告到history目录"""
        current_report = self.cache_dir / "health_report.json"
        if not current_report.exists():
            return
        
        try:
            with open(current_report, 'r', encoding='utf-8') as f:
                report = json.load(f)
            
            # 生成归档文件名: health_YYYYMMDD_HHMMSS.json
            ts = report.get("timestamp", datetime.now().isoformat())
            ts_clean = ts[:19].replace("-", "").replace(":", "").replace("T", "_")
            archive_file = self.history_dir / f"health_{ts_clean}.json"
            
            with open(archive_file, 'w', encoding='utf-8') as f:
                json.dump(report, f, ensure_ascii=False, indent=2)
            
            log(f"已归档报告: {archive_file.name}")
        except Exception as e:
            log(f"归档失败: {e}")
    
    # ════════════════════════════════════════════════════════════
    # 1. 趋势检测
    # ════════════════════════════════════════════════════════════
    
    def analyze_trends(self):
        """分析关键指标趋势"""
        # 许可证检查(防绕过)
        if LICENSE_AVAILABLE:
            try:
                enforcer = get_enforcer()
                if not enforcer.enforce_before_action("trend"):
                    log("❌ 趋势分析授权不足")
                    return {"error": "需要PRO许可证"}
            except Exception:
                pass  # 降级:允许执行
        
        log("\n分析趋势...")
        
        if len(self.reports) < 2:
            log("  ⚠️ 报告数量不足,无法分析趋势")
            return
        
        # 提取关键指标时间序列
        metrics = {
            "total_checks": [],
            "passed": [],
            "failed": [],
            "repaired": [],
            "vector_count": [],
            "index_coverage": [],
            "high_priority_count": []
        }
        
        for report in self.reports:
            summary = report.get("summary", {})
            metrics["total_checks"].append({
                "time": report.get("timestamp", ""),
                "value": summary.get("total_checks", 0)
            })
            metrics["passed"].append({
                "time": report.get("timestamp", ""),
                "value": summary.get("passed", 0)
            })
            metrics["failed"].append({
                "time": report.get("timestamp", ""),
                "value": summary.get("failed", 0)
            })
            metrics["repaired"].append({
                "time": report.get("timestamp", ""),
                "value": summary.get("repaired", 0)
            })
            
            # 从系统检查中提取向量化指标
            vectorization = report.get("systems", {}).get("vectorization", {})
            for check in vectorization.get("checks", []):
                if "向量库正常" in check.get("message", ""):
                    # 提取向量数量
                    msg = check["message"]
                    try:
                        count = int(msg.split("(")[1].split("条")[0])
                        metrics["vector_count"].append({
                            "time": report.get("timestamp", ""),
                            "value": count
                        })
                    except:
                        pass
                
                if "索引覆盖率" in check.get("message", ""):
                    # 提取覆盖率
                    msg = check["message"]
                    try:
                        coverage = float(msg.split("覆盖率")[1].split("%")[0]) / 100.0
                        metrics["index_coverage"].append({
                            "time": report.get("timestamp", ""),
                            "value": coverage
                        })
                    except:
                        pass
                
                if "high优先级" in check.get("message", ""):
                    # 提取high优先级数量
                    msg = check["message"]
                    try:
                        count = int(msg.split("(")[1].split("条")[0])
                        metrics["high_priority_count"].append({
                            "time": report.get("timestamp", ""),
                            "value": count
                        })
                    except:
                        pass
        
        # 分析每个指标的趋势
        self.trends["metrics"] = {}
        for metric_name, data_points in metrics.items():
            if len(data_points) < 2:
                continue
            
            trend = self._detect_trend(data_points)
            self.trends["metrics"][metric_name] = {
                "data_points": data_points[-10:],  # 只保留最近10个点
                "trend": trend["direction"],  # up/down/stable
                "change_rate": trend["rate"],  # 变化率
                "alert": trend["alert"]  # 是否需要预警
            }
            
            if trend["alert"]:
                alert_msg = f"{metric_name} {trend['direction']}趋势: {trend['message']}"
                self.trends["alerts"].append({
                    "type": "trend_degradation",
                    "metric": metric_name,
                    "severity": "medium" if trend["direction"] == "down" else "low",
                    "message": alert_msg,
                    "timestamp": datetime.now().isoformat()
                })
                log(f"  ⚠️ {alert_msg}")
    
    def _detect_trend(self, data_points: List[Dict]) -> Dict:
        """检测时间序列趋势
        
        返回: {
            "direction": "up"/"down"/"stable",
            "rate": 变化率,
            "alert": 是否需要预警,
            "message": 人类可读描述
        }
        """
        if len(data_points) < 2:
            return {"direction": "stable", "rate": 0, "alert": False, "message": "数据不足"}
        
        values = [dp["value"] for dp in data_points]
        n = len(values)
        
        # 计算线性回归斜率
        x_mean = (n - 1) / 2.0
        y_mean = sum(values) / n
        
        numerator = sum((i - x_mean) * (values[i] - y_mean) for i in range(n))
        denominator = sum((i - x_mean) ** 2 for i in range(n))
        
        if denominator == 0:
            slope = 0
        else:
            slope = numerator / denominator
        
        # 归一化斜率(相对于均值)
        if y_mean != 0:
            normalized_slope = slope / abs(y_mean)
        else:
            normalized_slope = slope
        
        # 判定趋势方向
        if abs(normalized_slope) < 0.05:  # 变化率<5%视为稳定
            direction = "stable"
            alert = False
            message = f"稳定(均值={y_mean:.1f})"
        elif normalized_slope > 0:
            direction = "up"
            alert = False  # 上升趋势通常不需要预警
            message = f"上升(速率={normalized_slope*100:.1f}%/次)"
        else:
            direction = "down"
            # 连续下降3次以上才预警
            consecutive_down = 0
            for i in range(n - 1, 0, -1):
                if values[i] < values[i-1]:
                    consecutive_down += 1
                else:
                    break
            
            alert = consecutive_down >= 2
            message = f"下降(速率={normalized_slope*100:.1f}%/次,连续{consecutive_down}次)"
        
        return {
            "direction": direction,
            "rate": normalized_slope,
            "alert": alert,
            "message": message
        }
    
    # ════════════════════════════════════════════════════════════
    # 2. 预测性维护
    # ════════════════════════════════════════════════════════════
    
    def predict_failures(self):
        """基于趋势预测未来故障"""
        log("\n预测性维护分析...")
        
        predictions = []
        
        # 预测1: 索引覆盖率
        if "index_coverage" in self.trends["metrics"]:
            metric = self.trends["metrics"]["index_coverage"]
            if metric["trend"] == "down" and metric["change_rate"] < -0.01:
                # 提取当前值
                current_value = metric["data_points"][-1]["value"]
                rate_per_check = metric["change_rate"]
                
                # 预测何时低于70%
                threshold = 0.70
                if current_value > threshold:
                    checks_to_threshold = (threshold - current_value) / rate_per_check
                    if checks_to_threshold > 0:
                        predictions.append({
                            "metric": "index_coverage",
                            "current_value": current_value,
                            "threshold": threshold,
                            "estimated_checks": int(checks_to_threshold),
                            "severity": "high",
                            "message": f"索引覆盖率预计{int(checks_to_threshold)}次检查后低于70%",
                            "recommendation": "建议执行重新向量化(--init)"
                        })
                        log(f"  🔮 {predictions[-1]['message']}")
        
        # 预测2: 失败次数增长
        if "failed" in self.trends["metrics"]:
            metric = self.trends["metrics"]["failed"]
            if metric["trend"] == "up" and metric["change_rate"] > 0.05:
                current_value = metric["data_points"][-1]["value"]
                
                if current_value < 3:  # 当前故障少,但增长快
                    predictions.append({
                        "metric": "failed_count",
                        "current_value": current_value,
                        "threshold": 3,
                        "estimated_checks": max(1, int(1 / metric["change_rate"])),
                        "severity": "medium",
                        "message": f"故障数量呈上升趋势,预计近期可能超过阈值",
                        "recommendation": "建议检查最近变更,定位根因"
                    })
                    log(f"  🔮 {predictions[-1]['message']}")
        
        self.trends["predictions"] = predictions
    
    # ════════════════════════════════════════════════════════════
    # 3. 趋势可视化
    # ════════════════════════════════════════════════════════════
    
    def generate_chart(self, metric_name: str = "index_coverage") -> str:
        """生成ASCII趋势图"""
        if metric_name not in self.trends["metrics"]:
            return f"无{metric_name}数据"
        
        metric = self.trends["metrics"][metric_name]
        data_points = metric["data_points"]
        
        if len(data_points) < 2:
            return "数据点不足"
        
        values = [dp["value"] for dp in data_points]
        n = len(values)
        
        # 归一化到0-20范围
        min_val = min(values)
        max_val = max(values)
        range_val = max_val - min_val if max_val != min_val else 1
        
        # 生成ASCII图
        chart_lines = []
        chart_lines.append(f"\n📈 {metric_name} 趋势图(最近{n}次检查)")
        chart_lines.append("=" * 60)
        
        for i, val in enumerate(values):
            normalized = int((val - min_val) / range_val * 20)
            bar = "█" * normalized + "░" * (20 - normalized)
            
            # 时间标签
            time_str = data_points[i]["time"][5:16]  # MM-DD HH:MM
            
            # 值标签
            if isinstance(val, float):
                val_str = f"{val:.1%}"
            else:
                val_str = str(val)
            
            chart_lines.append(f"{time_str} |{bar}| {val_str}")
        
        chart_lines.append("=" * 60)
        chart_lines.append(f"趋势: {metric['trend']} (变化率: {metric['change_rate']*100:.1f}%/次)")
        
        return "\n".join(chart_lines)
    
    def generate_all_charts(self) -> str:
        """生成所有指标的趋势图"""
        charts = []
        
        for metric_name in ["index_coverage", "vector_count", "failed", "passed"]:
            if metric_name in self.trends["metrics"]:
                charts.append(self.generate_chart(metric_name))
        
        return "\n".join(charts)
    
    # ════════════════════════════════════════════════════════════
    # 4. 保存报告
    # ════════════════════════════════════════════════════════════
    
    def save_trend_report(self):
        """保存趋势分析报告"""
        # 归档当前报告
        self.archive_current_report()
        
        # 保存趋势报告
        with open(TREND_REPORT_FILE, 'w', encoding='utf-8') as f:
            json.dump(self.trends, f, ensure_ascii=False, indent=2)
        
        log(f"\n💾 趋势报告已保存: {TREND_REPORT_FILE}")
    
    # ════════════════════════════════════════════════════════════
    # 主流程
    # ════════════════════════════════════════════════════════════
    
    def run_full_analysis(self):
        """执行完整趋势分析"""
        log("="*60)
        log("CFA健康趋势分析")
        log("="*60)
        
        # 1. 加载历史
        self.load_history()
        
        # 2. 分析趋势
        self.analyze_trends()
        
        # 3. 预测故障
        self.predict_failures()
        
        # 4. 生成趋势图
        charts = self.generate_all_charts()
        if charts:
            print(charts)
        
        # 5. 保存报告
        self.save_trend_report()
        
        # 6. 输出总结
        log("\n" + "="*60)
        log(f"分析完成")
        log(f"警报数量: {len(self.trends['alerts'])}")
        log(f"预测数量: {len(self.trends['predictions'])}")
        log("="*60)
        
        return self.trends


def main():
    import argparse
    
    parser = argparse.ArgumentParser(description="CFA健康趋势分析引擎")
    parser.add_argument("--analyze", action="store_true", help="分析趋势")
    parser.add_argument("--chart", action="store_true", help="生成趋势图")
    parser.add_argument("--predict", action="store_true", help="预测未来状态")
    parser.add_argument("--all", action="store_true", default=True, help="执行全部分析(默认)")
    
    args = parser.parse_args()
    
    analyzer = TrendAnalyzer()
    
    if args.all or args.analyze:
        analyzer.run_full_analysis()
    elif args.predict:
        analyzer.load_history()
        analyzer.analyze_trends()
        analyzer.predict_failures()
        analyzer.save_trend_report()
    elif args.chart:
        analyzer.load_history()
        analyzer.analyze_trends()
        print(analyzer.generate_all_charts())


if __name__ == "__main__":
    main()
