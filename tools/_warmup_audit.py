# -*- coding: utf-8 -*-
"""记忆预热与审计"""
import sys
sys.stdout.reconfigure(encoding='utf-8')

from pathlib import Path
import json
from datetime import datetime

MEMORY_DIR = Path("d:/workspace/_memory_")

def warmup_and_audit():
    """执行记忆预热并生成审计日志"""
    print("[AUDIT] 记忆预热开始")
    
    # 1. 读取MEMORY_CORE.md核心记忆
    core_file = MEMORY_DIR / "MEMORY_CORE.md"
    if core_file.exists():
        lines = core_file.read_text(encoding='utf-8').split('\n')
        print(f"[OK] MEMORY_CORE.md: {len(lines)}行")
    
    # 2. 读取今日记忆
    today = datetime.now().strftime("%Y-%m-%d")
    daily_file = MEMORY_DIR / "memory" / f"{today}.md"
    if daily_file.exists():
        lines = daily_file.read_text(encoding='utf-8').split('\n')
        print(f"[OK] 记忆/{today}.md: {len(lines)}行")
    else:
        print(f"[WARN] {today}.md不存在（首次）")
    
    # 3. 检查向量库状态
    config_file = MEMORY_DIR / "_vectorize_config.json"
    if config_file.exists():
        config = json.loads(config_file.read_text(encoding='utf-8'))
        enabled = [f for f in config.get('sources', []) if f.get('enabled')]
        print(f"[OK] 已向量化文件: {len(enabled)}个")
    
    # 4. 生成审计日志
    audit = {
        "timestamp": datetime.now().isoformat(),
        "action": "warmup_complete",
        "files_checked": {
            "MEMORY_CORE.md": core_file.exists(),
            f"memory/{today}.md": daily_file.exists(),
            "_vectorize_config.json": config_file.exists()
        },
        "status": "success"
    }
    
    audit_file = MEMORY_DIR / "_cache" / "memory_warmup_audit.json"
    audit_file.write_text(json.dumps(audit, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f"[OK] 审计日志: {audit_file}")
    print("[AUDIT] 记忆预热完成")

if __name__ == "__main__":
    warmup_and_audit()
