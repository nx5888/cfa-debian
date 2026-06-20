#!/usr/bin/env python3
# encoding: utf-8
"""
_vector_access.py — CFA向量库访问控制器 v1.0
=============================================
硬件指纹绑定+访问令牌+完整性校验(非全量加密)

功能:
  1. 访问令牌生成(硬件指纹+许可证ID)
  2. 向量库完整性校验(SHA-256 checksum)
  3. 只读模式控制(授权过期后)
  4. 防迁移保护(换机令牌失效)

用法:
    from _vector_access import VectorAccessManager
    
    manager = VectorAccessManager()
    
    # 许可证验证通过后初始化访问
    manager.initialize_access(license_data)
    
    # 每次访问向量库前检查
    if manager.check_access():
        # 正常检索向量
        search_vectors()
    else:
        # 拒绝访问
        raise PermissionError("向量库访问被拒绝")

作者: 思雅
创建: 2026-05-22
"""

import os
import json
import hashlib
from datetime import datetime
from pathlib import Path
from typing import Optional, Dict


# ════════════════════════════════════════════════════════════
# 配置
# ════════════════════════════════════════════════════════════

BASE_DIR = Path(__file__).resolve().parent.parent
VECTOR_DB_PATH = BASE_DIR / "vector_db"

# 令牌盐
TOKEN_SALT = "CFA_VECTOR_ACCESS_2026"


def log(msg: str):
    ts = datetime.now().strftime("%H:%M:%S")
    print(f"[{ts}] {msg}")


# ════════════════════════════════════════════════════════════
# 设备指纹采集
# ════════════════════════════════════════════════════════════

def collect_fingerprint() -> str:
    """采集设备指纹"""
    components = []
    
    if os.name == 'nt':
        import subprocess
        
        # 主板UUID
        try:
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
        
        # 硬盘序列号
        try:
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
        
        # MAC地址
        try:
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
        
        # CPU ID
        try:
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
# 向量库访问管理器
# ════════════════════════════════════════════════════════════

class VectorAccessManager:
    """向量库访问管理器"""
    
    def __init__(self):
        self.vector_db_path = VECTOR_DB_PATH
        self.token_file = self.vector_db_path / ".access_token"
        self.integrity_file = self.vector_db_path / ".integrity"
        self.readonly_file = self.vector_db_path / ".readonly"
        self.license_id = ""
        self.current_token = ""
    
    # ════════════════════════════════════════════════════════════
    # 1. 访问令牌管理
    # ════════════════════════════════════════════════════════════
    
    def initialize_access(self, license_data: Dict):
        """初始化访问控制(许可证验证通过后调用)"""
        # 确保vector_db目录存在
        self.vector_db_path.mkdir(parents=True, exist_ok=True)
        
        # 1. 提取许可证ID
        self.license_id = license_data.get("license_id", "TRIAL")
        
        # 2. 生成访问令牌
        token = self._generate_token()
        self.current_token = token
        
        # 3. 保存令牌
        self.token_file.write_text(token)
        log(f"✅ 向量库访问令牌已生成")
        
        # 4. 生成完整性校验和
        self._generate_integrity_checksums()
        log(f"✅ 向量库完整性校验和已生成")
        
        # 5. 移除只读标记
        if self.readonly_file.exists():
            self.readonly_file.unlink()
            log(f"✅ 已移除只读标记")
    
    def _generate_token(self) -> str:
        """生成访问令牌"""
        fingerprint = collect_fingerprint()
        token_data = f"{fingerprint}|{self.license_id}|{TOKEN_SALT}"
        return hashlib.sha256(token_data.encode()).hexdigest()
    
    def _read_license_id(self) -> str:
        """从许可证文件读取license_id"""
        lic_path = BASE_DIR / "license.lic"
        if lic_path.exists():
            try:
                with open(lic_path, 'r', encoding='utf-8') as f:
                    lic = json.load(f)
                return lic.get("payload", {}).get("license_id", "TRIAL")
            except:
                pass
        return "TRIAL"
    
    # ════════════════════════════════════════════════════════════
    # 2. 访问检查
    # ════════════════════════════════════════════════════════════
    
    def check_access(self) -> bool:
        """检查向量库访问权限"""
        # 1. 检查只读标记
        if self.readonly_file.exists():
            log("⚠️ 向量库处于只读模式")
            return False
        
        # 2. 验证访问令牌
        if not self.token_file.exists():
            log("⚠️ 访问令牌不存在")
            return False
        
        current_token = self._generate_token()
        stored_token = self.token_file.read_text()
        
        if current_token != stored_token:
            log("⚠️ 访问令牌不匹配(硬件指纹或许可证变化)")
            return False
        
        self.current_token = current_token
        
        # 3. 验证完整性(可选,性能考虑可降频)
        if not self._verify_integrity():
            log("⚠️ 向量库完整性校验失败")
            return False
        
        return True
    
    def can_write(self) -> bool:
        """检查是否可写"""
        return self.check_access() and not self.readonly_file.exists()
    
    # ════════════════════════════════════════════════════════════
    # 3. 完整性校验
    # ════════════════════════════════════════════════════════════
    
    def _generate_integrity_checksums(self):
        """生成向量库完整性校验和"""
        checksums = {}
        
        if not self.vector_db_path.exists():
            return
        
        for db_file in self.vector_db_path.glob("*.bin"):
            with open(db_file, 'rb') as f:
                checksums[db_file.name] = hashlib.sha256(f.read()).hexdigest()
        
        # 保存校验和
        self.integrity_file.write_text(json.dumps(checksums, indent=2))
        log(f"  已生成{len(checksums)}个文件的校验和")
    
    def _verify_integrity(self) -> bool:
        """验证向量库完整性"""
        if not self.integrity_file.exists():
            return True  # 无校验文件,跳过
        
        try:
            stored_checksums = json.loads(self.integrity_file.read_text())
        except:
            return False
        
        # 检查每个文件
        for db_file in self.vector_db_path.glob("*.bin"):
            if db_file.name not in stored_checksums:
                log(f"  ⚠️ 发现新增文件: {db_file.name}")
                return False  # 新增文件
            
            with open(db_file, 'rb') as f:
                current_checksum = hashlib.sha256(f.read()).hexdigest()
            
            if current_checksum != stored_checksums[db_file.name]:
                log(f"  ⚠️ 文件被修改: {db_file.name}")
                return False  # 文件被修改
        
        return True
    
    def update_integrity_checksum(self, filename: str):
        """更新单个文件的校验和(写入后调用)"""
        if not self.integrity_file.exists():
            return
        
        try:
            checksums = json.loads(self.integrity_file.read_text())
            
            filepath = self.vector_db_path / filename
            if filepath.exists():
                with open(filepath, 'rb') as f:
                    checksums[filename] = hashlib.sha256(f.read()).hexdigest()
                
                self.integrity_file.write_text(json.dumps(checksums, indent=2))
        except Exception as e:
            log(f"⚠️ 更新校验和失败: {e}")
    
    # ════════════════════════════════════════════════════════════
    # 4. 只读模式
    # ════════════════════════════════════════════════════════════
    
    def on_license_invalid(self):
        """许可证失效时执行"""
        # 设置只读标记
        self.readonly_file.write_text(
            f"READONLY:{datetime.now().isoformat()}"
        )
        
        log("⚠️ 向量库已设置为只读模式")
        log("   原因: 许可证失效")
        log("   操作: 可读取,不可写入/修改")
    
    def on_license_valid(self):
        """许可证恢复有效时执行"""
        # 移除只读标记
        if self.readonly_file.exists():
            self.readonly_file.unlink()
        
        # 重新初始化访问
        license_id = self._read_license_id()
        self.initialize_access({"license_id": license_id})
        
        log("✅ 向量库已恢复读写模式")
    
    # ════════════════════════════════════════════════════════════
    # 5. 状态查询
    # ════════════════════════════════════════════════════════════
    
    def get_status(self) -> Dict:
        """获取访问状态"""
        return {
            "accessible": self.check_access(),
            "writable": self.can_write(),
            "readonly": self.readonly_file.exists(),
            "token_exists": self.token_file.exists(),
            "integrity_exists": self.integrity_file.exists(),
            "license_id": self.license_id or self._read_license_id()
        }


# ════════════════════════════════════════════════════════════
# 全局实例
# ════════════════════════════════════════════════════════════

_vector_access_instance = None


def get_vector_access() -> VectorAccessManager:
    """获取向量库访问管理器实例"""
    global _vector_access_instance
    if _vector_access_instance is None:
        _vector_access_instance = VectorAccessManager()
    return _vector_access_instance


def check_vector_access() -> bool:
    """便捷函数: 检查向量库访问权限"""
    manager = get_vector_access()
    return manager.check_access()


# ════════════════════════════════════════════════════════════
# 测试
# ════════════════════════════════════════════════════════════

def main():
    """测试向量库访问控制"""
    print("="*60)
    print("CFA向量库访问控制测试")
    print("="*60)
    
    manager = get_vector_access()
    
    # 显示状态
    status = manager.get_status()
    print(f"\n访问状态:")
    print(f"  可访问: {status['accessible']}")
    print(f"  可写入: {status['writable']}")
    print(f"  只读模式: {status['readonly']}")
    print(f"  令牌存在: {status['token_exists']}")
    print(f"  完整性校验: {status['integrity_exists']}")
    print(f"  许可证ID: {status['license_id']}")
    
    # 测试访问
    print(f"\n访问测试:")
    if manager.check_access():
        print("  ✅ 向量库访问通过")
    else:
        print("  ❌ 向量库访问被拒绝")
    
    print("\n" + "="*60)


if __name__ == "__main__":
    main()
