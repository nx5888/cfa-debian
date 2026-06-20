# -*- coding: utf-8 -*-
"""
Token 加密存储模块

使用 Windows DPAPI（Data Protection API）加密存储敏感 Token
- 无需管理密钥，绑定当前 Windows 用户
- 其他用户/机器无法解密
- 降级方案：Base64 编码（不安全，仅用于开发调试）

使用方式:
    from token_crypto import token_crypto
    
    # 保存 Token
    token_crypto.save_token("your-token-here")
    
    # 读取 Token
    token = token_crypto.load_token()
    
    # 删除 Token
    token_crypto.delete_token()
"""

import os
import base64
from pathlib import Path
from typing import Optional


class TokenCrypto:
    """Token 加密器（Windows DPAPI）"""
    
    def __init__(self, token_file: str = ".neodata_token"):
        self.token_file = Path(token_file)
        self._crypto = None
        self._use_dpapi = False
        self._init_crypto()
    
    def _init_crypto(self):
        """初始化加密模块"""
        # 尝试使用 Windows DPAPI
        if os.name == 'nt':
            try:
                import win32crypt
                self._crypto = win32crypt
                self._use_dpapi = True
                print(f"[TokenCrypto] ✅ 使用 Windows DPAPI 加密")
                return
            except ImportError:
                print(f"[TokenCrypto] ⚠️ win32crypt 不可用（pip install pywin32）")
        
        # Fallback: 简单 Base64（不推荐生产使用）
        self._use_dpapi = False
        print(f"[TokenCrypto] ⚠️ 降级使用 Base64 编码（不安全，仅开发调试）")
    
    def save_token(self, token: str) -> bool:
        """
        加密保存 Token
        
        Args:
            token: 明文 Token
            
        Returns:
            bool: 是否成功
        """
        try:
            if not token or not token.strip():
                print("[TokenCrypto] ⚠️ Token 为空，跳过保存")
                return False
            
            token = token.strip()
            
            if self._use_dpapi:
                # Windows DPAPI 加密
                encrypted = self._crypto.CryptProtectData(
                    token.encode('utf-8'),
                    "NeoData Token",  # 描述
                    None,              # 可选熵
                    None,              # 保留
                    None,              # 提示
                    0,                 # 标志
                    None               # 保留
                )
                data = base64.b64encode(encrypted).decode('utf-8')
            else:
                # Fallback: Base64
                data = "base64:" + base64.b64encode(token.encode('utf-8')).decode('utf-8')
            
            # 写入文件
            self.token_file.write_text(data, encoding='utf-8')
            
            # 设置文件权限（Windows：仅当前用户可读）
            if os.name == 'nt':
                try:
                    os.system(f'icacls "{self.token_file}" /inheritance:r /grant:r "%USERNAME%":R >nul 2>&1')
                except Exception as e:
                    print(f"[TokenCrypto] ⚠️ 设置文件权限失败: {e}")
            
            print(f"[TokenCrypto] ✅ Token 已加密保存到 {self.token_file}")
            return True
            
        except Exception as e:
            print(f"[TokenCrypto] ❌ 保存 Token 失败: {e}")
            import traceback
            traceback.print_exc()
            return False
    
    def load_token(self) -> Optional[str]:
        """
        解密加载 Token
        
        Returns:
            str or None: 明文 Token，失败返回 None
        """
        try:
            if not self.token_file.exists():
                return None
            
            data = self.token_file.read_text(encoding='utf-8').strip()
            if not data:
                return None
            
            # 检测是否为 Base64 fallback 格式
            if data.startswith("base64:"):
                # Base64 解码
                encoded = data[7:]  # 去掉 "base64:" 前缀
                token = base64.b64decode(encoded).decode('utf-8')
                print(f"[TokenCrypto] ⚠️ 使用 Base64 解码（不安全）")
                return token
            
            if self._use_dpapi:
                # DPAPI 解密
                encrypted = base64.b64decode(data)
                result = self._crypto.CryptUnprotectData(encrypted, None, None, None, None, 0)
                token = result[1].decode('utf-8')
                return token
            else:
                # Fallback: 尝试 Base64 解码
                try:
                    token = base64.b64decode(data).decode('utf-8')
                    # 验证是否为有效 Token（JWT 格式：header.payload.signature）
                    if token.count('.') == 2:
                        print(f"[TokenCrypto] ⚠️ 使用 Base64 解码（可能是旧格式）")
                        return token
                    else:
                        # 不是 JWT 格式，可能是其他编码
                        print(f"[TokenCrypto] ⚠️ Token 格式非 JWT，返回原始数据")
                        return data
                except Exception:
                    # Base64 解码失败，可能是明文 Token
                    print(f"[TokenCrypto] ⚠️ Base64 解码失败，假定为明文 Token")
                    return data
            
        except Exception as e:
            print(f"[TokenCrypto] ❌ 加载 Token 失败: {e}")
            return None
    
    def delete_token(self) -> bool:
        """
        删除 Token 文件
        
        Returns:
            bool: 是否成功
        """
        try:
            if self.token_file.exists():
                self.token_file.unlink()
                print(f"[TokenCrypto] ✅ Token 已删除")
                return True
            return False
        except Exception as e:
            print(f"[TokenCrypto] ❌ 删除 Token 失败: {e}")
            return False
    
    def migrate_from_plaintext(self) -> bool:
        """
        从明文 Token 迁移到加密存储（仅首次运行）
        
        Returns:
            bool: 是否执行了迁移
        """
        if not self.token_file.exists():
            return False
        
        try:
            # 读取明文 Token
            data = self.token_file.read_text(encoding='utf-8').strip()
            
            # 检测是否已经是加密格式
            if data.startswith("base64:") or len(data) > 500:
                # 已经是加密格式（Base64 或 DPAPI）
                return False
            
            # 明文 Token，执行迁移
            print(f"[TokenCrypto] 🔄 检测到明文 Token，开始迁移到加密存储...")
            success = self.save_token(data)
            
            if success:
                print(f"[TokenCrypto] ✅ 明文 Token 已迁移到加密存储")
            else:
                print(f"[TokenCrypto] ❌ 迁移失败，保留原文件")
            
            return success
            
        except Exception as e:
            print(f"[TokenCrypto] ❌ 迁移失败: {e}")
            return False


# 全局单例
token_crypto = TokenCrypto()
