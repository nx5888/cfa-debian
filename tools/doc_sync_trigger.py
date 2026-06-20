#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CFA文档-代码同步触发器

功能：
1. 监控tools目录文件变化（新增/删除/修改）
2. 自动标记"待审计"状态
3. 当代码变更超过阈值时，触发文档复审
4. 生成审计报告

使用方式：
- 手动运行：python doc_sync_trigger.py
- Git Hook：pre-commit钩子调用
- 定时任务：每小时自动检查
"""

import os
import json
import hashlib
from pathlib import Path
from datetime import datetime
from typing import Dict, List

TOOLS_DIR = Path(__file__).parent
DEVELOP_MD = TOOLS_DIR / "DEVELOP.md"
SYNC_STATE_FILE = TOOLS_DIR / ".doc_sync_state.json"
AUDIT_REPORT_FILE = TOOLS_DIR / "doc_audit_report.json"


class DocSyncTrigger:
    """文档-代码同步触发器"""
    
    def __init__(self):
        self.tools_dir = TOOLS_DIR
        self.state_file = SYNC_STATE_FILE
        self.state = self._load_state()
        
    def _load_state(self) -> dict:
        """加载同步状态"""
        if self.state_file.exists():
            with open(self.state_file, 'r', encoding='utf-8') as f:
                return json.load(f)
        return {
            "last_check": None,
            "file_hashes": {},
            "pending_audits": [],
            "audit_history": []
        }
    
    def _save_state(self):
        """保存同步状态"""
        with open(self.state_file, 'w', encoding='utf-8') as f:
            json.dump(self.state, f, ensure_ascii=False, indent=2)
    
    def _compute_hash(self, file_path: Path) -> str:
        """计算文件哈希"""
        hasher = hashlib.md5()
        with open(file_path, 'rb') as f:
            while chunk := f.read(8192):
                hasher.update(chunk)
        return hasher.hexdigest()
    
    def _get_python_files(self) -> Dict[str, dict]:
        """获取所有Python文件信息"""
        files = {}
        for py_file in self.tools_dir.glob("*.py"):
            stat = py_file.stat()
            files[py_file.name] = {
                "size": stat.st_size,
                "mtime": stat.st_mtime,
                "hash": self._compute_hash(py_file)
            }
        return files
    
    def check_changes(self) -> dict:
        """检查文件变化"""
        print("=" * 60)
        print("🔍 文档-代码同步检查")
        print("=" * 60)
        
        current_files = self._get_python_files()
        previous_hashes = self.state.get("file_hashes", {})
        
        changes = {
            "new": [],
            "deleted": [],
            "modified": [],
            "unchanged": []
        }
        
        # 检查新增和修改
        for filename, info in current_files.items():
            if filename not in previous_hashes:
                changes["new"].append(filename)
                print(f"  🆕 新增: {filename}")
            elif previous_hashes[filename] != info["hash"]:
                changes["modified"].append(filename)
                print(f"  ✏️  修改: {filename}")
            else:
                changes["unchanged"].append(filename)
        
        # 检查删除
        for filename in previous_hashes:
            if filename not in current_files:
                changes["deleted"].append(filename)
                print(f"  🗑️  删除: {filename}")
        
        # 更新状态
        self.state["file_hashes"] = {k: v["hash"] for k, v in current_files.items()}
        self.state["last_check"] = datetime.now().isoformat()
        
        # 标记待审计
        if changes["new"] or changes["deleted"]:
            for f in changes["new"] + changes["deleted"]:
                if f not in self.state["pending_audits"]:
                    self.state["pending_audits"].append(f)
            print(f"\n  ⚠️  发现{len(changes['new']) + len(changes['deleted'])}个文件需要审计")
        
        # 检查代码变更阈值
        if len(changes["modified"]) > 5:
            print(f"\n  🔴 代码变更过多({len(changes['modified'])}个文件)，触发文档复审")
            self._trigger_audit()
        
        self._save_state()
        
        # 总结
        print(f"\n📊 检查总结:")
        print(f"   新增: {len(changes['new'])}")
        print(f"   修改: {len(changes['modified'])}")
        print(f"   删除: {len(changes['deleted'])}")
        print(f"   未变: {len(changes['unchanged'])}")
        print(f"   待审计: {len(self.state['pending_audits'])}")
        
        return changes
    
    def _trigger_audit(self):
        """触发文档复审"""
        audit_record = {
            "trigger_time": datetime.now().isoformat(),
            "reason": "代码变更超过阈值",
            "status": "pending"
        }
        self.state["audit_history"].append(audit_record)
        print(f"\n  📝 审计记录已创建: {audit_record['trigger_time']}")
    
    def get_pending_audits(self) -> List[str]:
        """获取待审计文件列表"""
        return self.state.get("pending_audits", [])
    
    def clear_pending_audits(self, files: List[str]):
        """清除已审计文件"""
        for f in files:
            if f in self.state["pending_audits"]:
                self.state["pending_audits"].remove(f)
        self._save_state()
        print(f"✅ 已清除{len(files)}个待审计文件")
    
    def generate_report(self) -> dict:
        """生成同步报告"""
        report = {
            "report_time": datetime.now().isoformat(),
            "total_files": len(self.state["file_hashes"]),
            "pending_audits": self.get_pending_audits(),
            "last_check": self.state["last_check"],
            "audit_history": self.state.get("audit_history", [])[-10:]  # 最近10次
        }
        
        # 保存到报告文件
        with open(AUDIT_REPORT_FILE, 'w', encoding='utf-8') as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
        
        return report


def main():
    """主函数"""
    import argparse
    
    parser = argparse.ArgumentParser(description="CFA文档-代码同步触发器")
    parser.add_argument("--check", action="store_true", help="检查文件变化")
    parser.add_argument("--pending", action="store_true", help="查看待审计文件")
    parser.add_argument("--clear", nargs="*", help="清除已审计文件")
    parser.add_argument("--report", action="store_true", help="生成同步报告")
    
    args = parser.parse_args()
    
    trigger = DocSyncTrigger()
    
    if args.check:
        trigger.check_changes()
    elif args.pending:
        pending = trigger.get_pending_audits()
        if pending:
            print("\n⚠️  待审计文件:")
            for f in pending:
                print(f"  - {f}")
        else:
            print("\n✅ 无待审计文件")
    elif args.clear:
        trigger.clear_pending_audits(args.clear)
    elif args.report:
        report = trigger.generate_report()
        print(f"\n📄 同步报告已生成: {AUDIT_REPORT_FILE}")
        print(f"   总文件数: {report['total_files']}")
        print(f"   待审计: {len(report['pending_audits'])}")
    else:
        # 默认执行检查
        trigger.check_changes()


if __name__ == "__main__":
    main()

