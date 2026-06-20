#!/usr/bin/env python3
# encoding: utf-8
"""
_license_enforcer.py — CFA许可证强制执行器 v1.0
================================================
多层验证+运行时检测+防绕过机制

功能:
  1. 启动时完整验证(Ed25519+指纹+过期)
  2. 周期性重新验证(防内存patch,5分钟间隔)
  3. 核心功能调用前强制检查
  4. 多入口失效标记(内存+文件+环境变量)
  5. 篡改检测与报告

用法:
    from _license_enforcer import LicenseEnforcer
    
    enforcer = LicenseEnforcer()
    
    # 核心功能调用前检查
    if enforcer.enforce_before_action("scorer"):
        # 执行四维评分
        calculate_importance()
    else:
        # 授权不足,拒绝执行
        return {"error": "需要BASIC或更高层级许可证"}

作者: 思雅
创建: 2026-05-22
"""

import os
import sys
import time
import json
import random
from datetime import datetime
from pathlib import Path
from typing import Optional, Dict

# 导入许可证检查器
sys.path.insert(0, os.path.dirname(__file__))
try:
    from _license_checker import (
        get_license_checker, AuthStatus, LicenseError,
        FeatureNotAvailableError, CFALicenseChecker
    )
    # 导入cryptography异常类(如果可用)
    try:
        from cryptography.exceptions import InvalidSignature
    except ImportError:
        InvalidSignature = Exception
    LICENSE_MODULE_AVAILABLE = True
except ImportError:
    LICENSE_MODULE_AVAILABLE = False


# ════════════════════════════════════════════════════════════
# 配置
# ════════════════════════════════════════════════════════════

BASE_DIR = Path(__file__).resolve().parent.parent
CACHE_DIR = BASE_DIR / "_cache"
HEARTBEAT_FILE = BASE_DIR.parent / "HEARTBEAT.md"

# 验证间隔(秒) - 随机区间防预测
VERIFY_INTERVAL_MIN = 240  # 4分钟
VERIFY_INTERVAL_MAX = 360  # 6分钟

# 动作到功能映射
ACTION_TO_FEATURE = {
    "startup": "memory",
    "scorer": "scorer",
    "fcg": "fcg",
    "predict": "predict",
    "trend": "trend",
    "self_heal": "self_heal",
    "preference": "preference",
    "vector_read": "memory",
    "vector_write": "memory",
}


def log(msg: str):
    ts = datetime.now().strftime("%H:%M:%S")
    try:
        print(f"[{ts}] {msg}")
    except UnicodeEncodeError:
        # Windows GBK终端fallback: 移除emoji
        safe_msg = msg.encode('ascii', 'replace').decode('ascii')
        print(f"[{ts}] {safe_msg}")


# ════════════════════════════════════════════════════════════
# 许可证强制执行器
# ════════════════════════════════════════════════════════════

class LicenseEnforcer:
    """许可证强制执行器(防绕过)"""
    
    _instance = None
    
    def __init__(self):
        self.checker: Optional[CFALicenseChecker] = None
        self.is_valid = False
        self.last_verify_time = 0
        self.verify_interval = self._random_verify_interval()
        self.verification_count = 0
        self.tampering_detected = False
        
        # 初始化验证器
        if LICENSE_MODULE_AVAILABLE:
            try:
                self.checker = get_license_checker()
                self._initial_verify()
            except Exception as e:
                log(f"⚠️ 许可证验证初始化失败: {e}")
                self._set_invalid("初始化失败")
    
    @classmethod
    def get_instance(cls) -> 'LicenseEnforcer':
        """获取单例实例"""
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance
    
    def _random_verify_interval(self) -> int:
        """生成随机验证间隔(防预测性patch)"""
        return random.randint(VERIFY_INTERVAL_MIN, VERIFY_INTERVAL_MAX)
    
    # ════════════════════════════════════════════════════════════
    # 1. 初始验证
    # ════════════════════════════════════════════════════════════
    
    def _initial_verify(self):
        """启动时完整验证"""
        if not self.checker:
            self._set_invalid("验证器未初始化")
            return
        
        try:
            status = self.checker.verify_license()
            
            if status in [AuthStatus.VALID, AuthStatus.TRIAL]:
                self.is_valid = True
                self.last_verify_time = time.time()
                log(f"✅ 许可证验证通过: {self.checker.tier}")
                
                # 检查即将过期(7天内)
                self._check_expiring_soon()
            else:
                self._set_invalid(f"授权状态: {status.value}")
                log(f"⚠️ 许可证验证失败: {self.checker.error_message}")
        
        except Exception as e:
            self._set_invalid(f"验证异常: {e}")
            log(f"❌ 许可证验证异常: {e}")
    
    def _check_expiring_soon(self):
        """检查许可证是否即将过期(7天内)"""
        if not self.checker.expire_date:
            return
        
        expire = datetime.strptime(self.checker.expire_date, "%Y-%m-%d")
        days_left = (expire - datetime.now()).days
        
        if 0 < days_left <= 7:
            log(f"⚠️ 许可证将在{days_left}天后过期")
            self._warn_expiring(days_left)
        elif days_left <= 0:
            log(f"🚨 许可证已过期{abs(days_left)}天")
            self._set_invalid("许可证已过期")
    
    def _warn_expiring(self, days_left: int):
        """写入过期警告到HEARTBEAT.md"""
        warning = f"""
## ⚠️ 许可证即将过期

**剩余天数**: {days_left}天
**过期日期**: {self.checker.expire_date}
**当前层级**: {self.checker.tier}
**建议**: 请联系授权方续费
"""
        self._append_to_heartbeat(warning)
    
    # ════════════════════════════════════════════════════════════
    # 2. 核心验证接口
    # ════════════════════════════════════════════════════════════
    
    def enforce_before_action(self, action: str) -> bool:
        """执行核心动作前强制验证"""
        # 1. 检查是否需要重新验证(防内存patch)
        now = time.time()
        if now - self.last_verify_time > self.verify_interval:
            self._reverify()
        
        # 2. 检测篡改
        if self.tampering_detected:
            log(f"🚨 拒绝执行'{action}': 检测到篡改")
            return False
        
        # 3. 检查基本授权
        if not self.is_valid:
            return False
        
        # 4. 检查功能权限
        feature = ACTION_TO_FEATURE.get(action, "memory")
        try:
            if self.checker and self.checker.has_feature(feature):
                return True
            else:
                log(f"⚠️ 功能'{feature}'未授权")
                return False
        except Exception as e:
            log(f"❌ 功能检查异常: {e}")
            return False
    
    def _reverify(self):
        """重新验证许可证(防内存patch)"""
        if not self.checker:
            return
        
        old_status = self.checker.status
        old_is_valid = self.is_valid
        
        try:
            # 重新从文件读取并验签
            self.checker = get_license_checker()
            status = self.checker.verify_license()
            
            # 检测状态篡改
            if old_is_valid and not self.checker.is_valid():
                log(f"🚨 检测到许可证状态篡改: VALID → {status.value}")
                self._on_tampering_detected("许可证状态突变")
            
            # 更新状态
            self.is_valid = self.checker.is_valid()
            self.last_verify_time = time.time()
            self.verify_interval = self._random_verify_interval()
            self.verification_count += 1
        
        except Exception as e:
            log(f"❌ 重新验证失败: {e}")
            self._on_tampering_detected(f"重新验证异常: {e}")
    
    # ════════════════════════════════════════════════════════════
    # 3. 篡改检测与处理
    # ════════════════════════════════════════════════════════════
    
    def _on_tampering_detected(self, reason: str):
        """检测到篡改时的处理"""
        self.tampering_detected = True
        self._set_invalid(f"篡改检测: {reason}")
        
        log(f"🚨 许可证篡改检测: {reason}")
        log(f"   第{self.verification_count}次验证")
        
        # 记录到日志
        self._log_tampering(reason)
        
        # 写入HEARTBEAT.md
        self._report_tampering(reason)
    
    def _set_invalid(self, reason: str):
        """设置全局失效标记(多入口)"""
        self.is_valid = False
        
        # 标记1: 内存变量
        # (self.is_valid already set)
        
        # 标记2: 文件标记
        try:
            invalid_file = CACHE_DIR / ".license_invalid"
            invalid_file.parent.mkdir(parents=True, exist_ok=True)
            invalid_file.write_text(
                f"INVALID:{datetime.now().isoformat()}:{reason}"
            )
        except Exception as e:
            log(f"⚠️ 写入失效标记失败: {e}")
        
        # 标记3: 环境变量
        os.environ["CFA_LICENSE_STATUS"] = "INVALID"
        os.environ["CFA_LICENSE_REASON"] = reason
    
    def _log_tampering(self, reason: str):
        """记录篡改事件到日志"""
        log_file = CACHE_DIR / "license_tamper_log.json"
        
        logs = []
        if log_file.exists():
            try:
                logs = json.loads(log_file.read_text())
            except:
                logs = []
        
        logs.append({
            "timestamp": datetime.now().isoformat(),
            "reason": reason,
            "verification_count": self.verification_count,
            "action": "tampering_detected"
        })
        
        # 只保留最近100条
        logs = logs[-100:]
        
        log_file.write_text(json.dumps(logs, indent=2, ensure_ascii=False))
    
    def _report_tampering(self, reason: str):
        """写入篡改报告到HEARTBEAT.md"""
        report = f"""
## 🚨 许可证篡改检测警报

**检测时间**: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
**原因**: {reason}
**验证次数**: {self.verification_count}
**状态**: 系统已进入保护模式

**建议操作**:
1. 检查是否误修改了授权文件
2. 确认许可证适用于当前设备
3. 联系授权方重新签发许可证
"""
        self._append_to_heartbeat(report)
    
    def _append_to_heartbeat(self, content: str):
        """追加内容到HEARTBEAT.md"""
        try:
            if HEARTBEAT_FILE.exists():
                existing = HEARTBEAT_FILE.read_text(encoding='utf-8')
                HEARTBEAT_FILE.write_text(
                    existing + "\n" + content,
                    encoding='utf-8'
                )
            else:
                HEARTBEAT_FILE.write_text(content, encoding='utf-8')
        except Exception as e:
            log(f"⚠️ 写入HEARTBEAT.md失败: {e}")
    
    # ════════════════════════════════════════════════════════════
    # 4. 状态查询
    # ════════════════════════════════════════════════════════════
    
    def get_status_info(self) -> Dict:
        """获取授权状态信息"""
        if not self.checker:
            return {
                "valid": False,
                "reason": "验证器未初始化",
                "tier": "N/A"
            }
        
        return {
            "valid": self.is_valid,
            "tier": self.checker.tier,
            "status": self.checker.status.value if self.checker.status else "unknown",
            "features": list(self.checker.features),
            "expire_date": self.checker.expire_date,
            "verification_count": self.verification_count,
            "tampering_detected": self.tampering_detected,
            "last_verify": datetime.fromtimestamp(self.last_verify_time).strftime('%H:%M:%S'),
            "error": self.checker.error_message
        }
    
    def is_licensed(self) -> bool:
        """检查授权是否有效"""
        return self.is_valid and not self.tampering_detected
    
    def can_use_feature(self, feature: str) -> bool:
        """检查功能是否可用"""
        if not self.is_valid:
            return False
        if self.checker:
            return self.checker.has_feature(feature)
        return False


# ════════════════════════════════════════════════════════════
# 全局实例
# ════════════════════════════════════════════════════════════

_enforcer_instance = None


def get_enforcer() -> LicenseEnforcer:
    """获取许可证强制执行器实例"""
    global _enforcer_instance
    if _enforcer_instance is None:
        _enforcer_instance = LicenseEnforcer()
    return _enforcer_instance


def check_feature(feature: str) -> bool:
    """便捷函数: 检查功能权限"""
    enforcer = get_enforcer()
    return enforcer.can_use_feature(feature)


# ════════════════════════════════════════════════════════════
# 测试
# ════════════════════════════════════════════════════════════

def main():
    """测试许可证强制执行器"""
    print("="*60)
    print("CFA许可证强制执行器测试")
    print("="*60)
    
    enforcer = get_enforcer()
    
    # 显示状态
    status = enforcer.get_status_info()
    print(f"\n授权状态: {'有效' if status['valid'] else '无效'}")
    print(f"层级: {status['tier']}")
    print(f"功能: {', '.join(status['features'])}")
    print(f"有效期至: {status['expire_date']}")
    print(f"验证次数: {status['verification_count']}")
    print(f"篡改检测: {'是' if status['tampering_detected'] else '否'}")
    
    if status['error']:
        print(f"错误: {status['error']}")
    
    # 测试功能检查
    print("\n功能权限测试:")
    for feature in ["memory", "scorer", "fcg", "predict", "trend", "self_heal"]:
        available = enforcer.can_use_feature(feature)
        icon = "✅" if available else "❌"
        print(f"  {icon} {feature}: {'可用' if available else '不可用'}")
    
    # 测试动作验证
    print("\n动作验证测试:")
    for action in ["startup", "scorer", "fcg", "predict", "trend"]:
        allowed = enforcer.enforce_before_action(action)
        icon = "✅" if allowed else "❌"
        print(f"  {icon} {action}: {'允许' if allowed else '拒绝'}")
    
    print("\n" + "="*60)


if __name__ == "__main__":
    main()
