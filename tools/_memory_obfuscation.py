#!/usr/bin/env python3
# encoding: utf-8
"""
_memory_obfuscation.py — CFA记忆文件轻量混淆 v1.0
===================================================
XOR混淆(非加密),防直接读取,不影响AI性能

功能:
  1. XOR混淆/解混淆(对称操作,极快)
  2. 从硬件指纹派生混淆密钥
  3. 批量混淆/解混淆
  4. 授权失效时自动混淆

用法:
    from _memory_obfuscation import MemoryObfuscation
    
    obfuscation = MemoryObfuscation()
    
    # 混淆文件
    obfuscation.obfuscate_file(Path("MEMORY.md"))
    
    # 解混淆读取
    content = obfuscation.deobfuscate_file(Path("MEMORY.md"))

作者: 思雅
创建: 2026-05-22
"""

import os
import hashlib
from pathlib import Path
from typing import List


# ════════════════════════════════════════════════════════════
# 配置
# ════════════════════════════════════════════════════════════

BASE_DIR = Path(__file__).resolve().parent.parent

# 需要混淆的文件
DEFAULT_OBFUSCATE_FILES = [
    "MEMORY.md",
    "HOT_CACHE.md",
]


def log(msg: str):
    from datetime import datetime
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
        
        try:
            for cmd, args in [
                (['wmic', 'csproduct', 'get', 'UUID', '/format:list'], 'UUID='),
                (['wmic', 'diskdrive', 'get', 'SerialNumber', '/format:list'], 'SerialNumber='),
                (['wmic', 'nicconfig', 'where', 'IPEnabled=True', 'get', 'MACAddress', '/format:list'], 'MACAddress='),
                (['wmic', 'cpu', 'get', 'ProcessorId', '/format:list'], 'ProcessorId='),
            ]:
                result = subprocess.run(cmd, capture_output=True, text=True, timeout=5, encoding='utf-8', errors='replace')
                for line in result.stdout.split('\n'):
                    if line.startswith(args):
                        value = line.split('=', 1)[1].strip()
                        if value:
                            components.append(value)
                        break
        except:
            pass
    
    raw = "|".join(components)
    return hashlib.sha256(raw.encode()).hexdigest()


# ════════════════════════════════════════════════════════════
# 记忆文件混淆器
# ════════════════════════════════════════════════════════════

class MemoryObfuscation:
    """记忆文件轻量混淆(XOR,非加密)"""
    
    def __init__(self):
        # 从硬件指纹派生混淆密钥
        fingerprint = collect_fingerprint()
        self.key = hashlib.sha256(fingerprint.encode()).digest()
    
    def obfuscate(self, content: bytes) -> bytes:
        """XOR混淆"""
        key_len = len(self.key)
        return bytes([b ^ self.key[i % key_len] for i, b in enumerate(content)])
    
    def deobfuscate(self, content: bytes) -> bytes:
        """XOR解混淆(同一操作)"""
        return self.obfuscate(content)
    
    def obfuscate_file(self, filepath: Path) -> Path:
        """混淆文件"""
        if not filepath.exists():
            raise FileNotFoundError(f"文件不存在: {filepath}")
        
        # 读取明文
        content = filepath.read_bytes()
        
        # XOR混淆
        obfuscated = self.obfuscate(content)
        
        # 写入混淆文件
        obf_path = filepath.with_suffix(filepath.suffix + ".obf")
        obf_path.write_bytes(obfuscated)
        
        # 删除原文件
        filepath.unlink()
        
        log(f"✅ 已混淆: {filepath.name} → {obf_path.name}")
        
        return obf_path
    
    def deobfuscate_file(self, filepath: Path) -> str:
        """解混淆文件"""
        # 如果文件有.obf版本,使用.obf版本
        obf_path = filepath.with_suffix(filepath.suffix + ".obf")
        
        if obf_path.exists():
            content = obf_path.read_bytes()
            original = self.deobfuscate(content)
            return original.decode('utf-8')
        elif filepath.exists():
            # 无混淆版本,直接读取
            return filepath.read_text(encoding='utf-8')
        else:
            raise FileNotFoundError(f"文件不存在: {filepath}")
    
    def batch_obfuscate(self, file_list: List[str]) -> List[Path]:
        """批量混淆"""
        obfuscated = []
        for filename in file_list:
            filepath = BASE_DIR / filename
            if filepath.exists():
                try:
                    obf_path = self.obfuscate_file(filepath)
                    obfuscated.append(obf_path)
                except Exception as e:
                    log(f"❌ 混淆失败 {filename}: {e}")
            else:
                log(f"⚠️ 文件不存在,跳过: {filename}")
        
        log(f"\n✅ 批量混淆完成: {len(obfuscated)}/{len(file_list)} 个文件")
        return obfuscated
    
    def batch_deobfuscate(self, file_list: List[str]) -> List[str]:
        """批量解混淆"""
        contents = []
        for filename in file_list:
            filepath = BASE_DIR / filename
            try:
                content = self.deobfuscate_file(filepath)
                contents.append(content)
            except Exception as e:
                log(f"❌ 解混淆失败 {filename}: {e}")
                contents.append("")
        
        return contents
    
    def is_obfuscated(self, filepath: Path) -> bool:
        """检查文件是否已混淆"""
        obf_path = filepath.with_suffix(filepath.suffix + ".obf")
        return obf_path.exists()
    
    def protect_on_license_invalid(self):
        """许可证失效时保护记忆文件"""
        log("\n🔒 许可证失效,开始保护记忆文件...")
        self.batch_obfuscate(DEFAULT_OBFUSCATE_FILES)
        log("✅ 记忆文件已保护")
    
    def restore_on_license_valid(self):
        """许可证恢复时还原记忆文件"""
        log("\n🔓 许可证恢复,开始还原记忆文件...")
        self.batch_deobfuscate(DEFAULT_OBFUSCATE_FILES)
        log("✅ 记忆文件已还原")


# ════════════════════════════════════════════════════════════
# 全局实例
# ════════════════════════════════════════════════════════════

_obfuscation_instance = None


def get_obfuscation() -> MemoryObfuscation:
    """获取混淆器实例"""
    global _obfuscation_instance
    if _obfuscation_instance is None:
        _obfuscation_instance = MemoryObfuscation()
    return _obfuscation_instance


# ════════════════════════════════════════════════════════════
# 测试
# ════════════════════════════════════════════════════════════

def main():
    """测试记忆文件混淆"""
    print("="*60)
    print("CFA记忆文件混淆测试")
    print("="*60)
    
    obfuscation = get_obfuscation()
    
    # 1. 创建测试文件
    test_file = BASE_DIR / "test_memory.md"
    test_content = "# 测试记忆\n这是用于测试混淆的记忆内容。"
    test_file.write_text(test_content, encoding='utf-8')
    log(f"\n✓ 创建测试文件: {test_file.name}")
    
    # 2. 混淆
    obf_file = obfuscation.obfuscate_file(test_file)
    log(f"✓ 混淆成功: {obf_file.name}")
    
    # 3. 解混淆
    restored = obfuscation.deobfuscate_file(test_file)
    log(f"✓ 解混淆成功")
    log(f"  内容: {restored[:50]}...")
    
    # 验证内容一致
    assert restored == test_content, "内容不一致!"
    log(f"✓ 内容验证通过")
    
    # 清理
    obf_file.unlink()
    log(f"\n✓ 已清理测试文件")
    
    print("\n" + "="*60)
    print("测试完成")
    print("="*60)


if __name__ == "__main__":
    main()
