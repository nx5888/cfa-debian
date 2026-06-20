#!/usr/bin/env python3
# encoding: utf-8
"""
_anti_tamper.py — CFA反篡改检测器 v1.0
=======================================
检测调试器、代码修改、内存patch

功能:
  1. 调试器检测(IsDebuggerPresent)
  2. 代码完整性校验(SHA-256哈希)
  3. 内存patch检测(多标记交叉验证)
  4. 篡改报告生成

用法:
    from _anti_tamper import AntiTamperDetector
    
    detector = AntiTamperDetector()
    
    # 运行所有检测
    if detector.run_all_checks():
        # 检测到篡改,进入保护模式
        enter_protected_mode()
    else:
        # 系统正常
        continue_startup()

作者: 思雅
创建: 2026-05-22
"""

import os
import sys
import json
import hashlib
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Tuple


# ════════════════════════════════════════════════════════════
# 配置
# ════════════════════════════════════════════════════════════

BASE_DIR = Path(__file__).resolve().parent.parent
CACHE_DIR = BASE_DIR / "_cache"
HASH_STORE_FILE = CACHE_DIR / "code_hashes.json"

# 核心文件列表(需要完整性保护)
CORE_FILES = [
    "_license_checker.py",
    "_license_enforcer.py",
    "_vector_access.py",
    "_memory_obfuscation.py",
    "_anti_tamper.py",
]


def log(msg: str):
    ts = datetime.now().strftime("%H:%M:%S")
    print(f"[{ts}] {msg}")


# ════════════════════════════════════════════════════════════
# 反篡改检测器
# ════════════════════════════════════════════════════════════

class AntiTamperDetector:
    """反篡改检测器"""
    
    def __init__(self):
        self.core_files = CORE_FILES
        self.tampering_log = []
    
    # ════════════════════════════════════════════════════════════
    # 1. 调试器检测
    # ════════════════════════════════════════════════════════════
    
    def detect_debugger(self) -> bool:
        """检测调试器"""
        if os.name == 'nt':
            try:
                import ctypes
                # Windows API: IsDebuggerPresent
                is_debugger = ctypes.windll.kernel32.IsDebuggerPresent()
                return is_debugger != 0
            except Exception as e:
                log(f"⚠️ 调试器检测失败: {e}")
        
        return False
    
    # ════════════════════════════════════════════════════════════
    # 2. 代码修改检测
    # ════════════════════════════════════════════════════════════
    
    def detect_code_modification(self) -> bool:
        """检测代码修改"""
        modified = False
        
        for filename in self.core_files:
            filepath = Path(__file__).parent / filename
            if not filepath.exists():
                continue
            
            current_hash = self._file_hash(filepath)
            stored_hash = self._get_stored_hash(filename)
            
            if stored_hash:
                if current_hash != stored_hash:
                    log(f"⚠️ 检测到代码修改: {filename}")
                    self.tampering_log.append({
                        "type": "code_modification",
                        "file": filename,
                        "timestamp": datetime.now().isoformat()
                    })
                    modified = True
            else:
                # 首次运行,存储哈希
                self._store_hash(filename, current_hash)
        
        return modified
    
    def _file_hash(self, filepath: Path) -> str:
        """计算文件SHA-256哈希"""
        sha256 = hashlib.sha256()
        with open(filepath, 'rb') as f:
            for chunk in iter(lambda: f.read(8192), b''):
                sha256.update(chunk)
        return sha256.hexdigest()
    
    def _store_hash(self, filename: str, hash_value: str):
        """存储文件哈希"""
        hashes = self._load_hashes()
        hashes[filename] = {
            "hash": hash_value,
            "timestamp": datetime.now().isoformat()
        }
        self._save_hashes(hashes)
    
    def _get_stored_hash(self, filename: str) -> str:
        """获取存储的文件哈希"""
        hashes = self._load_hashes()
        if filename in hashes:
            return hashes[filename]["hash"]
        return ""
    
    def _load_hashes(self) -> Dict:
        """加载哈希存储"""
        if HASH_STORE_FILE.exists():
            try:
                return json.loads(HASH_STORE_FILE.read_text())
            except:
                return {}
        return {}
    
    def _save_hashes(self, hashes: Dict):
        """保存哈希存储"""
        HASH_STORE_FILE.parent.mkdir(parents=True, exist_ok=True)
        HASH_STORE_FILE.write_text(json.dumps(hashes, indent=2))
    
    # ════════════════════════════════════════════════════════════
    # 3. 内存patch检测
    # ════════════════════════════════════════════════════════════
    
    def detect_memory_patch(self) -> bool:
        """检测内存patch(多标记交叉验证)"""
        marks = []
        
        # 标记1: 环境变量
        env_status = os.environ.get("CFA_LICENSE_STATUS", "UNKNOWN")
        marks.append(env_status != "INVALID")
        
        # 标记2: 文件标记
        invalid_file = CACHE_DIR / ".license_invalid"
        marks.append(not invalid_file.exists())
        
        # 标记3: 向量库访问令牌
        token_file = BASE_DIR / "vector_db" / ".access_token"
        marks.append(token_file.exists())
        
        # 标记4: 只读标记
        readonly_file = BASE_DIR / "vector_db" / ".readonly"
        marks.append(not readonly_file.exists())
        
        # 如果标记不一致,说明可能被patch
        if len(set(marks)) > 1:
            log(f"⚠️ 检测到内存patch: 标记不一致")
            self.tampering_log.append({
                "type": "memory_patch",
                "marks": marks,
                "timestamp": datetime.now().isoformat()
            })
            return True
        
        return False
    
    # ════════════════════════════════════════════════════════════
    # 4. 综合检测
    # ════════════════════════════════════════════════════════════
    
    def run_all_checks(self) -> bool:
        """运行所有检测"""
        log("\n🔍 运行反篡改检测...")
        
        checks = [
            ("调试器检测", self.detect_debugger),
            ("代码修改检测", self.detect_code_modification),
            ("内存patch检测", self.detect_memory_patch),
        ]
        
        tampered = False
        for check_name, check_func in checks:
            try:
                result = check_func()
                if result:
                    log(f"🚨 {check_name}: 触发")
                    tampered = True
                else:
                    log(f"✅ {check_name}: 通过")
            except Exception as e:
                log(f"⚠️ {check_name}: 异常 - {e}")
        
        # 记录检测结果
        if self.tampering_log:
            self._save_tampering_log()
        
        return tampered
    
    def _save_tampering_log(self):
        """保存篡改日志"""
        log_file = CACHE_DIR / "tamper_log.json"
        
        logs = []
        if log_file.exists():
            try:
                logs = json.loads(log_file.read_text())
            except:
                logs = []
        
        logs.extend(self.tampering_log)
        logs = logs[-100:]  # 只保留最近100条
        
        log_file.write_text(json.dumps(logs, indent=2, ensure_ascii=False))


# ════════════════════════════════════════════════════════════
# 全局实例
# ════════════════════════════════════════════════════════════

_detector_instance = None


def get_tamper_detector() -> AntiTamperDetector:
    """获取反篡改检测器实例"""
    global _detector_instance
    if _detector_instance is None:
        _detector_instance = AntiTamperDetector()
    return _detector_instance


def check_tampering() -> bool:
    """便捷函数: 运行反篡改检测"""
    detector = get_tamper_detector()
    return detector.run_all_checks()


# ════════════════════════════════════════════════════════════
# 测试
# ════════════════════════════════════════════════════════════

def main():
    """测试反篡改检测"""
    print("="*60)
    print("CFA反篡改检测测试")
    print("="*60)
    
    detector = get_tamper_detector()
    
    # 运行检测
    tampered = detector.run_all_checks()
    
    print(f"\n检测结果: {'🚨 检测到篡改' if tampered else '✅ 系统正常'}")
    print(f"篡改日志: {len(detector.tampering_log)} 条")
    
    print("\n" + "="*60)


if __name__ == "__main__":
    main()
