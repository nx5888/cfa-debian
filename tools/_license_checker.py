#!/usr/bin/env python3
# encoding: utf-8
"""
_license_checker.py — CFA许可证检查器 v1.0
==========================================
Python层许可证验证、功能权限检查、层级限制执行

功能:
  1. Ed25519许可证验签
  2. 硬件指纹比对
  3. 过期时间检查
  4. 功能权限检查
  5. 层级限制执行
  6. 全局授权状态管理

用法:
    from _license_checker import get_license_checker
    
    checker = get_license_checker()
    checker.verify_license()
    
    # 检查功能权限
    if checker.check_feature("scorer"):
        # 执行四维评分
        pass
    
    # 检查向量限制
    checker.enforce_tier_limits(current_vector_count=1500)

作者: 思雅
创建: 2026-05-22
"""

import json
import base64
import os
import hashlib
import sys
from datetime import datetime
from pathlib import Path
from typing import Optional, Dict, List, Set
from enum import Enum

try:
    from cryptography.hazmat.primitives.asymmetric import ed25519
    from cryptography.hazmat.primitives.serialization import (
        Encoding, PublicFormat, load_pem_public_key,
    )
    from cryptography.exceptions import InvalidSignature
except ImportError:
    print("⚠️ 需要安装 cryptography: pip install cryptography")
    # 提供fallback避免NameError
    InvalidSignature = Exception
    ed25519 = None


# ════════════════════════════════════════════════════════════
# 配置
# ════════════════════════════════════════════════════════════

# 许可证文件路径(优先查找exe同目录,其次_memory_目录)
def find_license_file() -> Optional[Path]:
    """查找许可证文件"""
    search_paths = [
        Path(".") / "license.lic",
        Path(__file__).parent.parent / "license.lic",
        Path(__file__).parent / "license.lic",
    ]
    
    for path in search_paths:
        if path.exists():
            return path
    
    return None


# 公钥配置(从issue_cfa_license.py gen-key生成的真实公钥)
# 公钥: 6bb7820d2d681a9811112ac8526a2154d26d5f918633f7ae82a6bdf323595a83
PUBKEY_SEGMENTS = [
    "6bb7820d", "2d681a98", "11112ac8", "526a2154",
    "d26d5f91", "8633f7ae", "82a6bdf3", "23595a83",
]

# 公钥组装顺序(打乱,防逆向)
PUBKEY_ASSEMBLY_ORDER = [1, 5, 3, 7, 2, 6, 4, 8]

# 功能层级要求
FEATURE_TIER_REQUIREMENTS = {
    "memory": "TRIAL",
    "scorer": "BASIC",
    "fcg": "PRO",
    "predict": "PRO",
    "trend": "PRO",
    "self_heal": "ENTERPRISE",
    "preference": "ENTERPRISE",
    "multi_device": "ENTERPRISE"
}

# 层级等级(用于比较)
TIER_LEVELS = {
    "TRIAL": 0,
    "BASIC": 1,
    "PRO": 2,
    "ENTERPRISE": 3
}


# ════════════════════════════════════════════════════════════
# 异常定义
# ════════════════════════════════════════════════════════════

class LicenseError(Exception):
    """许可证异常"""
    pass


class LicenseExpiredError(LicenseError):
    """许可证过期"""
    pass


class FeatureNotAvailableError(LicenseError):
    """功能不可用"""
    pass


class TierLimitExceededError(LicenseError):
    """层级限制超出"""
    pass


# ════════════════════════════════════════════════════════════
# 授权状态枚举
# ════════════════════════════════════════════════════════════

class AuthStatus(Enum):
    """授权状态"""
    VALID = "valid"
    TRIAL = "trial"
    INVALID = "invalid"
    EXPIRED = "expired"
    CRACKED = "cracked"
    NOT_FOUND = "not_found"


# ════════════════════════════════════════════════════════════
# 许可证检查器类
# ════════════════════════════════════════════════════════════

class CFALicenseChecker:
    """CFA许可证检查器"""
    
    _instance = None
    
    def __init__(self):
        self.license_data: Optional[Dict] = None
        self.payload: Optional[Dict] = None
        self.status: AuthStatus = AuthStatus.NOT_FOUND
        self.features: Set[str] = set()
        self.tier: str = "TRIAL"
        self.max_vectors: int = 500
        self.machine_id: str = ""
        self.expire_date: str = ""
        self.error_message: str = ""
        
        # 公钥缓存
        self._public_key = None
    
    @classmethod
    def get_instance(cls) -> 'CFALicenseChecker':
        """获取单例实例"""
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance
    
    # ════════════════════════════════════════════════════════════
    # 1. 设备指纹采集
    # ════════════════════════════════════════════════════════════
    
    def collect_fingerprint(self) -> str:
        """采集当前设备指纹"""
        components = []
        
        # 维度1: 主板UUID
        if os.name == 'nt':
            try:
                import subprocess
                result = subprocess.run(
                    ['wmic', 'csproduct', 'get', 'UUID', '/format:list'],
                    capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=5
                )
                for line in result.stdout.split('\n'):
                    if line.startswith('UUID='):
                        uuid = line.split('=', 1)[1].strip()
                        if uuid:
                            components.append(uuid)
                        break
            except:
                pass
        
        # 维度2: 硬盘序列号
        if os.name == 'nt':
            try:
                import subprocess
                result = subprocess.run(
                    ['wmic', 'diskdrive', 'get', 'SerialNumber', '/format:list'],
                    capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=5
                )
                for line in result.stdout.split('\n'):
                    if line.startswith('SerialNumber='):
                        serial = line.split('=', 1)[1].strip()
                        if serial:
                            components.append(serial)
                        break
            except:
                pass
        
        # 维度3: MAC地址
        if os.name == 'nt':
            try:
                import subprocess
                result = subprocess.run(
                    ['wmic', 'nicconfig', 'where', 'IPEnabled=True', 'get', 'MACAddress', '/format:list'],
                    capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=5
                )
                for line in result.stdout.split('\n'):
                    if line.startswith('MACAddress='):
                        mac = line.split('=', 1)[1].strip()
                        if mac:
                            components.append(mac)
                        break
            except:
                pass
        
        # 维度4: CPU ID
        if os.name == 'nt':
            try:
                import subprocess
                result = subprocess.run(
                    ['wmic', 'cpu', 'get', 'ProcessorId', '/format:list'],
                    capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=5
                )
                for line in result.stdout.split('\n'):
                    if line.startswith('ProcessorId='):
                        cpu_id = line.split('=', 1)[1].strip()
                        if cpu_id:
                            components.append(cpu_id)
                        break
            except:
                pass
        
        raw = "|".join(components)
        return hashlib.sha256(raw.encode()).hexdigest()
    
    # ════════════════════════════════════════════════════════════
    # 2. 公钥加载
    # ════════════════════════════════════════════════════════════
    
    def load_public_key(self):
        """加载公钥(直接使用完整公钥)"""
        if self._public_key:
            return self._public_key
        
        # 完整公钥hex(32字节)
        hex_str = "6bb7820d2d681a9811112ac8526a2154d26d5f918633f7ae82a6bdf323595a83"
        
        try:
            pub_bytes = bytes.fromhex(hex_str)
            self._public_key = ed25519.Ed25519PublicKey.from_public_bytes(pub_bytes)
            return self._public_key
        except Exception as e:
            raise LicenseError(f"公钥加载失败: {e}")
    
    # ════════════════════════════════════════════════════════════
    # 3. 许可证验证
    # ════════════════════════════════════════════════════════════
    
    def verify_license(self) -> AuthStatus:
        """验证许可证"""
        # 1. 查找许可证文件
        lic_path = find_license_file()
        if not lic_path:
            self.status = AuthStatus.NOT_FOUND
            self.error_message = "许可证文件不存在"
            self.tier = "TRIAL"
            self.features = {"memory"}
            self.max_vectors = 500
            return self.status
        
        # 2. 读取许可证
        try:
            with open(lic_path, 'r', encoding='utf-8') as f:
                self.license_data = json.load(f)
        except Exception as e:
            self.status = AuthStatus.INVALID
            self.error_message = f"许可证读取失败: {e}"
            return self.status
        
        self.payload = self.license_data.get("payload", {})
        
        # 3. Ed25519验签
        try:
            public_key = self.load_public_key()
            payload_json = json.dumps(
                self.payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")
            ).encode("utf-8")
            sig = base64.b64decode(self.license_data["sig"])
            public_key.verify(sig, payload_json)
        except InvalidSignature:
            self.status = AuthStatus.INVALID
            self.error_message = "签名验证失败 - 许可证可能被篡改"
            return self.status
        except Exception as e:
            self.status = AuthStatus.INVALID
            self.error_message = f"验签异常: {e}"
            return self.status
        
        # 4. 硬件指纹比对
        current_fingerprint = self.collect_fingerprint()
        license_fingerprint = self.payload.get("machine_id", "")
        
        if current_fingerprint != license_fingerprint:
            self.status = AuthStatus.INVALID
            self.error_message = "设备指纹不匹配 - 许可证不适用于此设备"
            return self.status
        
        # 5. 过期检查
        expire_date = self.payload.get("expire", "")
        today = datetime.now().strftime("%Y-%m-%d")
        
        if expire_date < today:
            self.status = AuthStatus.EXPIRED
            self.error_message = f"许可证已过期({expire_date})"
            return self.status
        
        # 6. 解析授权信息
        self.status = AuthStatus.VALID
        self.tier = self.payload.get("tier", "TRIAL")
        self.features = set(self.payload.get("features", ["memory"]))
        self.max_vectors = self.payload.get("max_vectors", 500)
        self.machine_id = self.payload.get("machine_id", "")
        self.expire_date = expire_date
        
        return self.status
    
    # ════════════════════════════════════════════════════════════
    # 4. 功能权限检查
    # ════════════════════════════════════════════════════════════
    
    def check_feature(self, feature_name: str) -> bool:
        """检查功能权限"""
        if feature_name in self.features:
            return True
        
        # 获取功能所需层级
        required_tier = FEATURE_TIER_REQUIREMENTS.get(feature_name, "TRIAL")
        
        raise FeatureNotAvailableError(
            f"功能'{feature_name}'需要{required_tier}或更高层级许可证"
        )
    
    def has_feature(self, feature_name: str) -> bool:
        """检查功能权限(不抛异常)"""
        return feature_name in self.features
    
    # ════════════════════════════════════════════════════════════
    # 5. 层级限制执行
    # ════════════════════════════════════════════════════════════
    
    def enforce_tier_limits(self, current_vector_count: int = 0):
        """执行层级限制"""
        # 向量数量限制
        if self.max_vectors != -1 and current_vector_count > self.max_vectors:
            raise TierLimitExceededError(
                f"当前层级({self.tier})最多支持{self.max_vectors}条向量索引, "
                f"当前{current_vector_count}条"
            )
    
    # ════════════════════════════════════════════════════════════
    # 6. 状态查询
    # ════════════════════════════════════════════════════════════
    
    def get_status_info(self) -> Dict:
        """获取授权状态信息"""
        days_left = 0
        if self.expire_date:
            days_left = (datetime.strptime(self.expire_date, "%Y-%m-%d") - datetime.now()).days
        
        return {
            "status": self.status.value,
            "tier": self.tier,
            "features": list(self.features),
            "max_vectors": self.max_vectors if self.max_vectors != -1 else "无限",
            "expire_date": self.expire_date,
            "days_left": days_left,
            "error": self.error_message
        }
    
    def is_valid(self) -> bool:
        """授权是否有效"""
        return self.status in [AuthStatus.VALID, AuthStatus.TRIAL]
    
    def is_trial(self) -> bool:
        """是否为试用版"""
        return self.tier == "TRIAL"
    
    def is_enterprise(self) -> bool:
        """是否为企业版"""
        return self.tier == "ENTERPRISE"


# ════════════════════════════════════════════════════════════
# 全局实例
# ════════════════════════════════════════════════════════════

_license_checker_instance = None


def get_license_checker() -> CFALicenseChecker:
    """获取许可证检查器实例"""
    global _license_checker_instance
    if _license_checker_instance is None:
        _license_checker_instance = CFALicenseChecker()
    return _license_checker_instance


# ════════════════════════════════════════════════════════════
# 测试
# ════════════════════════════════════════════════════════════

def main():
    """测试许可证检查器"""
    checker = get_license_checker()
    
    print("="*60)
    print("CFA许可证检查器测试")
    print("="*60)
    
    # 验证许可证
    status = checker.verify_license()
    print(f"\n授权状态: {status.value}")
    
    # 显示状态信息
    info = checker.get_status_info()
    print(f"层级: {info['tier']}")
    print(f"功能: {', '.join(info['features'])}")
    print(f"向量限制: {info['max_vectors']}")
    print(f"有效期至: {info['expire_date']}")
    print(f"剩余天数: {info['days_left']}")
    
    if info['error']:
        print(f"错误: {info['error']}")
    
    # 测试功能检查
    print("\n功能权限测试:")
    for feature in ["memory", "scorer", "fcg", "predict", "trend", "self_heal"]:
        try:
            if checker.check_feature(feature):
                print(f"  ✅ {feature}: 可用")
        except FeatureNotAvailableError as e:
            print(f"  ❌ {feature}: {e}")
    
    print("\n" + "="*60)


if __name__ == "__main__":
    main()
