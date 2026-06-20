#!/usr/bin/env python3
# encoding: utf-8
"""
_data_encryption.py — CFA记忆数据加密管理器 v1.0
=================================================
AES-256-GCM加密记忆文件,硬件指纹派生密钥

功能:
  1. 从硬件指纹派生AES-256密钥(PBKDF2)
  2. 加密记忆文件(MEMORY.md/HOT_CACHE.md等)
  3. 解密记忆文件(授权验证后)
  4. 批量加密/解密
  5. 授权过期后只读模式

用法:
    from _data_encryption import MemoryDataEncryption
    
    encryption = MemoryDataEncryption()
    
    # 加密单个文件
    encryption.encrypt_file(Path("MEMORY.md"))
    
    # 解密单个文件
    content = encryption.decrypt_file(Path("MEMORY.md.enc"))
    
    # 批量加密
    encryption.batch_encrypt(["MEMORY.md", "HOT_CACHE.md"])

作者: 思雅
创建: 2026-05-22
"""

import os
import hashlib
import json
from pathlib import Path
from typing import Optional
from datetime import datetime

try:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.backends import default_backend
except ImportError:
    print("⚠️ 需要安装 cryptography: pip install cryptography")


# ════════════════════════════════════════════════════════════
# 配置
# ════════════════════════════════════════════════════════════

# PBKDF2参数
PBKDF2_SALT = b"CFA_MEMORY_ENCRYPTION_SALT_2026"
PBKDF2_ITERATIONS = 100000
KEY_LENGTH = 32  # AES-256

# AES-GCM参数
NONCE_LENGTH = 12

# 加密文件扩展名
ENCRYPTED_EXT = ".enc"

# 需要加密的文件列表
DEFAULT_ENCRYPT_FILES = [
    "MEMORY.md",
    "HOT_CACHE.md",
    "_vectorize_config.json",
    "_forget_config.json",
]


def log(msg: str):
    ts = datetime.now().strftime("%H:%M:%S")
    print(f"[{ts}] {msg}")


# ════════════════════════════════════════════════════════════
# 设备指纹采集(复用)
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
# 记忆数据加密类
# ════════════════════════════════════════════════════════════

class MemoryDataEncryption:
    """记忆数据加密管理器"""
    
    def __init__(self):
        self.fingerprint = collect_fingerprint()
        self.master_key = self._derive_key()
        self.license_valid = False
    
    def _derive_key(self) -> bytes:
        """从硬件指纹派生AES-256密钥"""
        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=KEY_LENGTH,
            salt=PBKDF2_SALT,
            iterations=PBKDF2_ITERATIONS,
            backend=default_backend()
        )
        key = kdf.derive(self.fingerprint.encode())
        log(f"✅ 已从设备指纹派生AES-256密钥")
        return key
    
    def set_license_valid(self, valid: bool):
        """设置许可证有效状态"""
        self.license_valid = valid
    
    # ════════════════════════════════════════════════════════════
    # 1. 文件加密
    # ════════════════════════════════════════════════════════════
    
    def encrypt_file(self, filepath: Path, output_path: Path = None) -> Path:
        """加密单个文件(AES-256-GCM)"""
        if not filepath.exists():
            raise FileNotFoundError(f"文件不存在: {filepath}")
        
        # 读取明文
        with open(filepath, 'rb') as f:
            plaintext = f.read()
        
        # 生成随机nonce
        nonce = os.urandom(NONCE_LENGTH)
        
        # AES-GCM加密
        aesgcm = AESGCM(self.master_key)
        ciphertext = aesgcm.encrypt(nonce, plaintext, None)
        
        # 组合: nonce + ciphertext
        encrypted_data = nonce + ciphertext
        
        # 输出路径
        if output_path is None:
            output_path = filepath.with_suffix(filepath.suffix + ENCRYPTED_EXT)
        
        # 写入加密文件
        with open(output_path, 'wb') as f:
            f.write(encrypted_data)
        
        log(f"✅ 已加密: {filepath.name} → {output_path.name}")
        log(f"   明文: {len(plaintext)} 字节 → 密文: {len(encrypted_data)} 字节")
        
        return output_path
    
    # ════════════════════════════════════════════════════════════
    # 2. 文件解密
    # ════════════════════════════════════════════════════════════
    
    def decrypt_file(self, filepath: Path, output_path: Path = None) -> str:
        """解密文件"""
        if not self.license_valid:
            raise PermissionError("授权无效,无法解密记忆数据")
        
        if not filepath.exists():
            raise FileNotFoundError(f"加密文件不存在: {filepath}")
        
        # 读取加密数据
        with open(filepath, 'rb') as f:
            encrypted_data = f.read()
        
        # 提取nonce和ciphertext
        nonce = encrypted_data[:NONCE_LENGTH]
        ciphertext = encrypted_data[NONCE_LENGTH:]
        
        # AES-GCM解密
        aesgcm = AESGCM(self.master_key)
        try:
            plaintext = aesgcm.decrypt(nonce, ciphertext, None)
        except Exception as e:
            raise ValueError(f"解密失败: 密钥错误或文件损坏 ({e})")
        
        # 输出路径
        if output_path:
            with open(output_path, 'wb') as f:
                f.write(plaintext)
            log(f"✅ 已解密: {filepath.name} → {output_path.name}")
        
        return plaintext.decode('utf-8')
    
    # ════════════════════════════════════════════════════════════
    # 3. 批量加密/解密
    # ════════════════════════════════════════════════════════════
    
    def batch_encrypt(self, file_list: list, base_dir: Path = None):
        """批量加密文件"""
        if base_dir is None:
            base_dir = Path(__file__).parent.parent
        
        encrypted_files = []
        for filename in file_list:
            filepath = base_dir / filename
            if filepath.exists():
                try:
                    output_path = self.encrypt_file(filepath)
                    encrypted_files.append(output_path)
                except Exception as e:
                    log(f"❌ 加密失败 {filename}: {e}")
            else:
                log(f"⚠️ 文件不存在,跳过: {filename}")
        
        log(f"\n✅ 批量加密完成: {len(encrypted_files)}/{len(file_list)} 个文件")
        return encrypted_files
    
    def batch_decrypt(self, file_list: list, base_dir: Path = None):
        """批量解密文件"""
        if not self.license_valid:
            raise PermissionError("授权无效,无法批量解密")
        
        if base_dir is None:
            base_dir = Path(__file__).parent.parent
        
        decrypted_files = []
        for filename in file_list:
            filepath = base_dir / filename
            if filepath.exists():
                try:
                    # 输出路径(去掉.enc扩展名)
                    output_path = filepath.with_suffix('')
                    self.decrypt_file(filepath, output_path)
                    decrypted_files.append(output_path)
                except Exception as e:
                    log(f"❌ 解密失败 {filename}: {e}")
            else:
                log(f"⚠️ 文件不存在,跳过: {filename}")
        
        log(f"\n✅ 批量解密完成: {len(decrypted_files)}/{len(file_list)} 个文件")
        return decrypted_files
    
    # ════════════════════════════════════════════════════════════
    # 4. 只读模式(授权过期)
    # ════════════════════════════════════════════════════════════
    
    def enable_readonly_mode(self):
        """启用只读模式(授权过期后)"""
        self.license_valid = False
        log("⚠️ 已启用只读模式 - 记忆数据不可修改")
    
    def can_write(self) -> bool:
        """检查是否可写"""
        return self.license_valid


# ════════════════════════════════════════════════════════════
# 工具函数
# ════════════════════════════════════════════════════════════

def encrypt_memory_files(license_valid: bool = True):
    """加密记忆文件(便捷函数)"""
    encryption = MemoryDataEncryption()
    encryption.set_license_valid(license_valid)
    
    log("\n" + "="*60)
    log("CFA记忆数据加密")
    log("="*60)
    
    # 批量加密
    encrypted = encryption.batch_encrypt(DEFAULT_ENCRYPT_FILES)
    
    log("\n" + "="*60)
    return encrypted


def decrypt_memory_files():
    """解密记忆文件(便捷函数)"""
    encryption = MemoryDataEncryption()
    encryption.set_license_valid(True)
    
    log("\n" + "="*60)
    log("CFA记忆数据解密")
    log("="*60)
    
    # 批量解密(查找.enc文件)
    enc_files = [f + ENCRYPTED_EXT for f in DEFAULT_ENCRYPT_FILES]
    decrypted = encryption.batch_decrypt(enc_files)
    
    log("\n" + "="*60)
    return decrypted


# ════════════════════════════════════════════════════════════
# 测试
# ════════════════════════════════════════════════════════════

def main():
    """测试加密功能"""
    print("="*60)
    print("CFA数据加密管理器测试")
    print("="*60)
    
    # 1. 创建测试文件
    test_file = Path("test_memory.md")
    test_content = "# 测试记忆内容\n这是用于测试加密的记忆数据。"
    with open(test_file, 'w', encoding='utf-8') as f:
        f.write(test_content)
    log(f"\n✓ 创建测试文件: {test_file}")
    
    # 2. 加密
    encryption = MemoryDataEncryption()
    encrypted_file = encryption.encrypt_file(test_file)
    
    # 3. 解密(授权有效)
    encryption.set_license_valid(True)
    decrypted_content = encryption.decrypt_file(encrypted_file)
    log(f"\n✓ 解密成功(授权有效)")
    log(f"  内容: {decrypted_content[:50]}...")
    
    # 4. 解密(授权无效 - 应失败)
    encryption.set_license_valid(False)
    try:
        encryption.decrypt_file(encrypted_file)
        log(f"❌ 应抛异常但未抛")
    except PermissionError as e:
        log(f"✓ 正确拒绝解密(授权无效): {e}")
    
    # 清理测试文件
    test_file.unlink()
    encrypted_file.unlink()
    log(f"\n✓ 已清理测试文件")
    
    print("\n" + "="*60)
    print("测试完成")
    print("="*60)


if __name__ == "__main__":
    main()
