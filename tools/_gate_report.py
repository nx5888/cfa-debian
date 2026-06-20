#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
闸门使用报告生成器 v1.0

功能：
  - 统计闸门通过率
  - 统计 user-override 使用次数
  - 统计 bypass 使用次数
  - 生成每日/每周/每月报告
  - 识别异常模式（频繁 override）

使用方式：
  # 生成今日报告
  python _gate_report.py --today
  
  # 生成本周报告
  python _gate_report.py --week
  
  # 生成本月报告
  python _gate_report.py --month
  
  # 生成全部报告
  python _gate_report.py --all
  
  # 生成报告并保存到文件
  python _gate_report.py --today --output report.md

作者: 思源
创建: 2026-05-21
"""

import json
import os
from datetime import datetime, timedelta
from pathlib import Path
from collections import defaultdict

WORKSPACE = Path(__file__).parent.parent
AUDIT_LOG = WORKSPACE / '_cache' / 'gate_audit_log.json'


class GateReportGenerator:
    """闸门使用报告生成器"""
    
    def __init__(self):
        self.audit_log = self._load_audit_log()
    
    def _load_audit_log(self) -> list:
        """加载审计日志"""
        if AUDIT_LOG.exists():
            try:
                with open(AUDIT_LOG, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except:
                pass
        
        return []
    
    def _filter_by_date(self, logs, start_date, end_date):
        """按日期过滤日志"""
        filtered = []
        for log in logs:
            try:
                log_date = datetime.fromisoformat(log['timestamp'])
                if start_date <= log_date <= end_date:
                    filtered.append(log)
            except:
                continue
        
        return filtered
    
    def generate_report(self, period='today'):
        """
        生成报告
        
        Args:
            period: 'today'/'week'/'month'/'all'
        
        Returns:
            报告文本
        """
        now = datetime.now()
        
        if period == 'today':
            start_date = now.replace(hour=0, minute=0, second=0, microsecond=0)
            end_date = now
            period_name = '今日'
        elif period == 'week':
            start_date = now - timedelta(days=7)
            end_date = now
            period_name = '本周'
        elif period == 'month':
            start_date = now - timedelta(days=30)
            end_date = now
            period_name = '本月'
        else:  # all
            start_date = datetime(2020, 1, 1)
            end_date = now
            period_name = '全部'
        
        # 过滤日志
        logs = self._filter_by_date(self.audit_log, start_date, end_date)
        
        # 统计
        stats = self._analyze_logs(logs)
        
        # 生成报告
        report = self._format_report(period_name, stats, len(logs))
        
        return report
    
    def _analyze_logs(self, logs):
        """分析日志"""
        stats = {
            'total_checks': 0,
            'passed_checks': 0,
            'failed_checks': 0,
            'user_overrides': 0,
            'bypass_requests': 0,
            'bypass_approvals': 0,
            'gate_passes': defaultdict(int),
            'operations': defaultdict(int),
            'override_reasons': [],
            'hourly_distribution': defaultdict(int)
        }
        
        for log in logs:
            action = log.get('action', '')
            timestamp = log.get('timestamp', '')
            
            # 按小时统计
            try:
                hour = datetime.fromisoformat(timestamp).hour
                stats['hourly_distribution'][hour] += 1
            except:
                pass
            
            if action == 'check_gate':
                stats['total_checks'] += 1
                result = log.get('result', {})
                if result.get('can_execute', False):
                    stats['passed_checks'] += 1
                else:
                    stats['failed_checks'] += 1
                
                # 统计操作类型
                op_type = result.get('operation_type', 'unknown')
                stats['operations'][op_type] += 1
            
            elif action == 'user_override':
                stats['user_overrides'] += 1
                reason = log.get('reason', '')
                stats['override_reasons'].append(reason)
            
            elif action == 'request_bypass':
                stats['bypass_requests'] += 1
            
            elif action == 'approve_bypass':
                stats['bypass_approvals'] += 1
            
            elif action == 'pass_gate':
                gate = log.get('gate', '')
                stats['gate_passes'][gate] += 1
        
        return stats
    
    def _format_report(self, period_name, stats, total_logs):
        """格式化报告"""
        lines = []
        lines.append(f"# 闸门使用报告 - {period_name}")
        lines.append(f"\n**生成时间**: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        lines.append(f"**日志总数**: {total_logs}")
        lines.append("")
        
        # 闸门检查统计
        lines.append("## 📊 闸门检查统计")
        lines.append("")
        lines.append(f"| 指标 | 数量 |")
        lines.append(f"|------|------|")
        lines.append(f"| 总检查次数 | {stats['total_checks']} |")
        lines.append(f"| 通过次数 | {stats['passed_checks']} |")
        lines.append(f"| 未通过次数 | {stats['failed_checks']} |")
        
        if stats['total_checks'] > 0:
            pass_rate = (stats['passed_checks'] / stats['total_checks']) * 100
            lines.append(f"| 通过率 | {pass_rate:.1f}% |")
        
        lines.append("")
        
        # 跳过闸门统计
        lines.append("## 🚫 跳过闸门统计")
        lines.append("")
        lines.append(f"| 方式 | 次数 |")
        lines.append(f"|------|------|")
        lines.append(f"| user-override | {stats['user_overrides']} |")
        lines.append(f"| bypass 申请 | {stats['bypass_requests']} |")
        lines.append(f"| bypass 批准 | {stats['bypass_approvals']} |")
        lines.append("")
        
        # 闸门通过统计
        if stats['gate_passes']:
            lines.append("## 🚦 闸门通过统计")
            lines.append("")
            lines.append(f"| 闸门 | 通过次数 |")
            lines.append(f"|------|----------|")
            
            gate_names = {
                'G1': '意图审查',
                'G2': '路径审查',
                'G3': '方案审查(Q1)',
                'G4': '盲点检查(Q2)',
                'G5': '结论验证(Q3)',
                'G6': '执行确认',
                'G7': '最终确认(Q4)'
            }
            
            for gate in ['G1', 'G2', 'G3', 'G4', 'G5', 'G6', 'G7']:
                count = stats['gate_passes'].get(gate, 0)
                name = gate_names.get(gate, gate)
                lines.append(f"| {gate} ({name}) | {count} |")
            
            lines.append("")
        
        # 操作类型统计
        if stats['operations']:
            lines.append("## 🔧 操作类型统计")
            lines.append("")
            lines.append(f"| 操作类型 | 次数 |")
            lines.append(f"|----------|------|")
            
            op_names = {
                'code_change': '代码修改',
                'arch_change': '架构变更',
                'delete': '删除操作',
                'config': '配置修改',
                'emergency': '紧急修复',
                'minor': '小改动'
            }
            
            for op_type, count in sorted(stats['operations'].items(), key=lambda x: x[1], reverse=True):
                name = op_names.get(op_type, op_type)
                lines.append(f"| {name} | {count} |")
            
            lines.append("")
        
        # user-override 原因
        if stats['override_reasons']:
            lines.append("## ⚠️ user-override 原因")
            lines.append("")
            for i, reason in enumerate(stats['override_reasons'], 1):
                lines.append(f"{i}. {reason}")
            lines.append("")
        
        # 时段分布
        if stats['hourly_distribution']:
            lines.append("## 🕐 时段分布")
            lines.append("")
            lines.append(f"| 时段 | 次数 |")
            lines.append(f"|------|------|")
            
            for hour in range(24):
                count = stats['hourly_distribution'].get(hour, 0)
                if count > 0:
                    lines.append(f"| {hour:02d}:00-{hour:02d}:59 | {count} |")
            
            lines.append("")
        
        # 告警
        lines.append("## 🚨 告警")
        lines.append("")
        
        alerts = []
        
        if stats['user_overrides'] > 3:
            alerts.append(f"⚠️ user-override 次数过多（{stats['user_overrides']} 次），建议检查闸门配置是否合理")
        
        if stats['total_checks'] > 0:
            pass_rate = (stats['passed_checks'] / stats['total_checks']) * 100
            if pass_rate < 50:
                alerts.append(f"⚠️ 闸门通过率过低（{pass_rate:.1f}%），建议检查操作流程")
        
        if not alerts:
            lines.append("✅ 无异常")
        else:
            for alert in alerts:
                lines.append(alert)
        
        lines.append("")
        
        return '\n'.join(lines)


def main():
    import argparse
    
    parser = argparse.ArgumentParser(description='闸门使用报告生成器')
    parser.add_argument('--today', action='store_true', help='生成今日报告')
    parser.add_argument('--week', action='store_true', help='生成本周报告')
    parser.add_argument('--month', action='store_true', help='生成本月报告')
    parser.add_argument('--all', action='store_true', help='生成全部报告')
    parser.add_argument('--output', type=str, help='输出到文件')
    
    args = parser.parse_args()
    
    generator = GateReportGenerator()
    
    if args.today:
        report = generator.generate_report('today')
    elif args.week:
        report = generator.generate_report('week')
    elif args.month:
        report = generator.generate_report('month')
    elif args.all:
        report = generator.generate_report('all')
    else:
        # 默认生成今日报告
        report = generator.generate_report('today')
    
    if args.output:
        output_path = Path(args.output)
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(report)
        print(f"[OK] 报告已保存到: {output_path}")
    else:
        print(report)


if __name__ == '__main__':
    main()
