"""
FnDepot 凭据保险库 - 加密存储敏感信息
使用 cryptography.fernet (AES-GCM) 加密

首次运行自动生成密钥并保存到 KEY_FILE，
加密 vault.json → vault.json.enc
"""
import json, os, base64
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

VAULT_DIR = os.path.dirname(os.path.abspath(__file__))
SALT_FILE = os.path.join(VAULT_DIR, ".vault_salt")
VAULT_FILE = os.path.join(VAULT_DIR, "vault.json.enc")

# Agent ID 作为 passphrase 的一部分，绑定到当前 agent
AGENT_ID = "rts20260428"

def _derive_key(passphrase: str, salt: bytes) -> bytes:
    kdf = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32,
                     salt=salt, iterations=600000)
    return base64.urlsafe_b64encode(kdf.derive(passphrase.encode()))

def _get_cipher():
    if not os.path.exists(SALT_FILE):
        return None
    with open(SALT_FILE, 'rb') as f:
        salt = f.read(16)
    key = _derive_key(AGENT_ID, salt)
    return Fernet(key)

def init_vault(overwrite=False):
    """初始化凭据库：生成密钥并创建空加密文件"""
    if os.path.exists(VAULT_FILE) and not overwrite:
        return
    salt = os.urandom(16)
    key = _derive_key(AGENT_ID, salt)
    with open(SALT_FILE, 'wb') as f:
        f.write(salt)
    empty = Fernet(key).encrypt(json.dumps({}).encode())
    with open(VAULT_FILE, 'wb') as f:
        f.write(empty)
    return True

def encrypt_field(data: dict) -> bytes:
    """加密字典数据为 token"""
    cipher = _get_cipher()
    if not cipher:
        raise RuntimeError("Vault not initialized. Run init_vault() first.")
    return cipher.encrypt(json.dumps(data, separators=(",", ":")).encode())

def decrypt_token(token: bytes) -> dict:
    """解密 token 为字典"""
    cipher = _get_cipher()
    if not cipher:
        raise RuntimeError("Vault not initialized.")
    return json.loads(cipher.decrypt(token).decode())

def vault_set(key: str, value: str):
    """设置一个凭据（覆盖写入整个 vault）"""
    cipher = _get_cipher()
    if not cipher:
        raise RuntimeError("Vault not initialized.")
    with open(VAULT_FILE, 'rb') as f:
        data = json.loads(cipher.decrypt(f.read()).decode())
    data[key] = value
    with open(VAULT_FILE, 'wb') as f:
        f.write(cipher.encrypt(json.dumps(data, separators=(",", ":")).encode()))

def vault_get(key: str) -> str:
    """读取一个凭据"""
    cipher = _get_cipher()
    if not cipher:
        raise RuntimeError("Vault not initialized.")
    with open(VAULT_FILE, 'rb') as f:
        data = json.loads(cipher.decrypt(f.read()).decode())
    return data.get(key)

def vault_list():
    """列出所有凭据 key（不显示值）"""
    cipher = _get_cipher()
    if not cipher:
        raise RuntimeError("Vault not initialized.")
    with open(VAULT_FILE, 'rb') as f:
        data = json.loads(cipher.decrypt(f.read()).decode())
    return list(data.keys())

if __name__ == '__main__':
    import sys
    if len(sys.argv) < 2:
        print("Usage: vault.py [init|set|get|list|set-multi]")
        sys.exit(1)
    cmd = sys.argv[1]
    if cmd == 'init':
        init_vault(overwrite='--force' in sys.argv)
        print("Vault initialized")
    elif cmd == 'set':
        vault_set(sys.argv[2], sys.argv[3])
        print(f"Set {sys.argv[2]} ok")
    elif cmd == 'get':
        v = vault_get(sys.argv[2])
        print(v or f"Key '{sys.argv[2]}' not found")
    elif cmd == 'list':
        for k in vault_list():
            print(f"  - {k}")
    elif cmd == 'set-multi':
        # set-multi key1=val1 key2=val2 ...
        for arg in sys.argv[2:]:
            if '=' in arg:
                k, v = arg.split('=', 1)
                vault_set(k, v)
    else:
        print(f"Unknown command: {cmd}")
