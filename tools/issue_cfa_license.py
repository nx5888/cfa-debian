#!/usr/bin/env python3
# encoding: utf-8
"""
issue_cfa_license.py — CFA许可证管理工具集 v1.0
================================================
Ed25519 密钥对生成 & 授权码签发 & 许可证迁移

用法:
    python issue_cfa_license.py gen-key                    # 生成密钥对
    python issue_cfa_license.py sign <machine_id> [选项]    # 签发许可证
    python issue_cfa_license.py inspect <license.lic>      # 查看许可证信息
    python issue_cfa_license.py migrate <旧指纹> <新指纹>   # 迁移许可证
    python issue_cfa_license.py fingerprint                # 采集当前设备指纹

选项:
    --tier TRIAL|BASIC|PRO|ENTERPRISE    许可证层级(默认PRO)
    --expire YYYY-MM-DD                  过期日期(默认1年后)
    --out FILENAME                       输出文件名(默认license.lic)
    --features FEAT1,FEAT2               功能列表(逗号分隔)

作者: 思雅
创建: 2026-05-22
"""

import json
import base64
import sys
import os
import hashlib
import random
import string
from datetime import datetime, timedelta
from pathlib import Path

try:
    from cryptography.hazmat.primitives.asymmetric import ed25519
    from cryptography.hazmat.primitives.serialization import (
        Encoding, PrivateFormat, PublicFormat, NoEncryption,
        load_pem_private_key, load_pem_public_key,
    )
    from cryptography.exceptions import InvalidSignature
except ImportError:
    print("❌ 需要安装 cryptography: pip install cryptography")
    sys.exit(1)


# ════════════════════════════════════════════════════════════
# 配置
# ════════════════════════════════════════════════════════════

KEY_DIR = os.path.join(os.path.dirname(__file__) or ".", ".keys")
PRIV_KEY_PATH = os.path.join(KEY_DIR, "cfa_ed25519_private.pem")
PUB_KEY_PATH = os.path.join(KEY_DIR, "cfa_ed25519_public.pem")

# 许可证层级定义
TIER_DEFINITIONS = {
    "TRIAL": {
        "max_vectors": 500,
        "features": ["memory"],
        "duration_days": 10,
        "description": "试用版(10天)"
    },
    "BASIC": {
        "max_vectors": 2000,
        "features": ["memory", "scorer"],
        "duration_days": 365,
        "description": "基础版"
    },
    "PRO": {
        "max_vectors": 10000,
        "features": ["memory", "scorer", "fcg", "predict", "trend"],
        "duration_days": 365,
        "description": "专业版"
    },
    "ENTERPRISE": {
        "max_vectors": -1,  # 无限
        "features": ["memory", "scorer", "fcg", "predict", "trend", "self_heal", "preference", "multi_device"],
        "duration_days": 365,
        "description": "企业版"
    }
}


def log(msg: str):
    ts = datetime.now().strftime("%H:%M:%S")
    print(f"[{ts}] {msg}")


# ════════════════════════════════════════════════════════════
# 1. 密钥对生成
# ════════════════════════════════════════════════════════════

def gen_keypair():
    """生成 Ed25519 密钥对"""
    os.makedirs(KEY_DIR, exist_ok=True)
    
    log("生成 Ed25519 密钥对...")
    private_key = ed25519.Ed25519PrivateKey.generate()
    public_key = private_key.public_key()
    
    # 保存私钥
    pem_priv = private_key.private_bytes(
        encoding=Encoding.PEM,
        format=PrivateFormat.PKCS8,
        encryption_algorithm=NoEncryption(),
    )
    with open(PRIV_KEY_PATH, "wb") as f:
        f.write(pem_priv)
    log(f"✅ 私钥已保存: {PRIV_KEY_PATH}")
    log(f"   ⚠️ 请严格保护私钥,泄露后可伪造许可证!")
    
    # 保存公钥
    pem_pub = public_key.public_bytes(
        encoding=Encoding.PEM,
        format=PublicFormat.SubjectPublicKeyInfo,
    )
    with open(PUB_KEY_PATH, "wb") as f:
        f.write(pem_pub)
    log(f"✅ 公钥已保存: {PUB_KEY_PATH}")
    
    # 输出 hex 格式公钥(用于嵌入代码)
    pub_bytes = public_key.public_bytes(
        encoding=Encoding.Raw,
        format=PublicFormat.Raw,
    )
    hex_pub = pub_bytes.hex()
    
    log(f"\n公钥 Hex(共 {len(pub_bytes)} 字节):")
    log(f"{hex_pub}")
    
    # 生成16段分段常量(用于反逆向)
    log(f"\nRust/Python 代码常量(按 8 位分段,16段):")
    for i in range(0, len(hex_pub), 8):
        seg = hex_pub[i:i+8]
        idx = i // 8 + 1
        log(f'const PUBKEY_HEX_{idx:02d}: &str = "{seg}";')
    
    # 生成随机分布顺序
    indices = list(range(1, 17))
    random.shuffle(indices)
    log(f"\n随机分布顺序(用于代码中打乱位置):")
    log(f"{indices}")
    
    return hex_pub


# ════════════════════════════════════════════════════════════
# 2. 设备指纹采集
# ════════════════════════════════════════════════════════════

def collect_fingerprint() -> str:
    """采集当前设备指纹(4维度)"""
    log("采集设备指纹...")
    components = []
    
    # 维度1: 主板 UUID
    if os.name == 'nt':  # Windows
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
                        log(f"  ✓ 主板UUID: {uuid[:8]}...")
                    break
        except Exception as e:
            log(f"  ⚠️ 主板UUID采集失败: {e}")
    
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
                        log(f"  ✓ 硬盘序列号: {serial[:8]}...")
                        break
        except Exception as e:
            log(f"  ⚠️ 硬盘序列号采集失败: {e}")
    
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
                        log(f"  ✓ MAC地址: {mac}")
                        break
        except Exception as e:
            log(f"  ⚠️ MAC地址采集失败: {e}")
    
    # 维度4: CPU ProcessorId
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
                        log(f"  ✓ CPU ID: {cpu_id[:8]}...")
                        break
        except Exception as e:
            log(f"  ⚠️ CPU ID采集失败: {e}")
    
    # 生成SHA-256指纹
    raw = "|".join(components)
    fingerprint = hashlib.sha256(raw.encode()).hexdigest()
    
    log(f"\n✅ 设备指纹: {fingerprint}")
    log(f"   组成维度: {len(components)}/4")
    
    return fingerprint


# ════════════════════════════════════════════════════════════
# 3. 许可证签发
# ════════════════════════════════════════════════════════════

def sign_license(
    machine_id: str,
    tier: str = "PRO",
    expire: str = None,
    out: str = "license.lic",
    features: list = None
):
    """签发CFA许可证"""
    if not os.path.exists(PRIV_KEY_PATH):
        log(f"❌ 私钥不存在,请先运行 gen-key: {PRIV_KEY_PATH}")
        sys.exit(1)
    
    # 加载私钥
    with open(PRIV_KEY_PATH, "rb") as f:
        private_key = load_pem_private_key(f.read(), password=None)
    
    if not isinstance(private_key, ed25519.Ed25519PrivateKey):
        log("❌ 私钥不是 Ed25519 格式")
        sys.exit(1)
    
    # 获取层级定义
    if tier not in TIER_DEFINITIONS:
        log(f"❌ 未知层级: {tier},可选: {list(TIER_DEFINITIONS.keys())}")
        sys.exit(1)
    
    tier_def = TIER_DEFINITIONS[tier]
    
    # 设置过期时间
    if expire is None:
        expire = (datetime.now() + timedelta(days=tier_def["duration_days"])).strftime("%Y-%m-%d")
    
    # 设置功能列表
    if features is None:
        features = tier_def["features"]
    
    # 构建许可证payload
    payload = {
        "license_id": f"CFA-{datetime.now().year}-{generate_random_id(8)}",
        "tier": tier,
        "machine_id": machine_id,
        "expire": expire,
        "features": features,
        "max_vectors": tier_def["max_vectors"],
        "migration_count": 0,
        "max_migrations": 3,
        "issued": datetime.now().strftime("%Y-%m-%d")
    }
    
    # 序列化(保证确定性)
    payload_json = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    
    # Ed25519签名
    signature = private_key.sign(payload_json)
    
    # 构建许可证文件
    license_data = {
        "payload": payload,
        "sig": base64.b64encode(signature).decode("ascii"),
    }
    
    # 输出
    with open(out, "w", encoding="utf-8") as f:
        json.dump(license_data, f, indent=2, ensure_ascii=False)
    
    log(f"\n✅ 许可证已签发: {out}")
    log(f"   许可证ID: {payload['license_id']}")
    log(f"   层级: {tier_def['description']}")
    log(f"   机器指纹: {machine_id[:16]}...")
    log(f"   有效期至: {expire}")
    log(f"   功能列表: {', '.join(features)}")
    log(f"   向量限制: {'无限' if tier_def['max_vectors'] == -1 else tier_def['max_vectors']}条")


def generate_random_id(length: int) -> str:
    """生成随机ID"""
    return ''.join(random.choices(string.ascii_uppercase + string.digits, k=length))


# ════════════════════════════════════════════════════════════
# 4. 许可证检查
# ════════════════════════════════════════════════════════════

def inspect_license(lic_path: str):
    """查看许可证信息"""
    if not os.path.exists(lic_path):
        log(f"❌ 许可证文件不存在: {lic_path}")
        sys.exit(1)
    
    with open(lic_path, "r", encoding="utf-8") as f:
        lic = json.load(f)
    
    log("\n" + "="*60)
    log("CFA许可证信息")
    log("="*60)
    
    payload = lic["payload"]
    log(f"许可证ID: {payload['license_id']}")
    log(f"层级: {payload['tier']}")
    log(f"机器指纹: {payload['machine_id']}")
    log(f"签发日期: {payload['issued']}")
    log(f"有效期至: {payload['expire']}")
    log(f"功能列表: {', '.join(payload['features'])}")
    log(f"向量限制: {'无限' if payload['max_vectors'] == -1 else payload['max_vectors']}条")
    log(f"迁移次数: {payload.get('migration_count', 0)}/{payload.get('max_migrations', 3)}")
    
    # 验签
    log("\n--- 签名验证 ---")
    if os.path.exists(PUB_KEY_PATH):
        with open(PUB_KEY_PATH, "rb") as f:
            public_key = load_pem_public_key(f.read())
        
        if isinstance(public_key, ed25519.Ed25519PublicKey):
            payload_json = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            sig = base64.b64decode(lic["sig"])
            
            try:
                public_key.verify(sig, payload_json)
                log("✅ 签名验证通过")
            except InvalidSignature:
                log("❌ 签名验证失败 - 许可证可能被篡改!")
    else:
        log("⚠️ 公钥不存在,无法验签")
    
    # 过期检查
    expire = payload["expire"]
    today = datetime.now().strftime("%Y-%m-%d")
    if expire < today:
        log(f"⚠️ 已过期: {expire}")
    else:
        days_left = (datetime.strptime(expire, "%Y-%m-%d") - datetime.now()).days
        log(f"✅ 有效(剩余{days_left}天)")
    
    log("="*60)


# ════════════════════════════════════════════════════════════
# 5. 许可证迁移
# ════════════════════════════════════════════════════════════

def migrate_license(old_fingerprint: str, new_fingerprint: str):
    """迁移许可证到新设备"""
    if not os.path.exists(PRIV_KEY_PATH):
        log(f"❌ 私钥不存在: {PRIV_KEY_PATH}")
        sys.exit(1)
    
    # 查找旧许可证
    old_lic_path = find_license_by_fingerprint(old_fingerprint)
    if not old_lic_path:
        log(f"❌ 未找到旧设备指纹的许可证: {old_fingerprint[:16]}...")
        sys.exit(1)
    
    # 加载旧许可证
    with open(old_lic_path, "r", encoding="utf-8") as f:
        old_lic = json.load(f)
    
    old_payload = old_lic["payload"]
    
    # 检查迁移次数
    migration_count = old_payload.get("migration_count", 0)
    max_migrations = old_payload.get("max_migrations", 3)
    
    if migration_count >= max_migrations:
        log(f"❌ 已达到最大迁移次数({max_migrations}),无法继续迁移")
        sys.exit(1)
    
    # 加载私钥
    with open(PRIV_KEY_PATH, "rb") as f:
        private_key = load_pem_private_key(f.read(), password=None)
    
    # 创建新许可证
    new_payload = old_payload.copy()
    new_payload["machine_id"] = new_fingerprint
    new_payload["migration_count"] = migration_count + 1
    new_payload["license_id"] = f"{old_payload['license_id']}-M{migration_count + 1}"
    new_payload["migrated_from"] = old_fingerprint
    new_payload["migrated_at"] = datetime.now().strftime("%Y-%m-%d")
    
    # 签名
    payload_json = json.dumps(new_payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    signature = private_key.sign(payload_json)
    
    new_lic_data = {
        "payload": new_payload,
        "sig": base64.b64encode(signature).decode("ascii"),
    }
    
    # 输出新许可证
    out_path = f"license_{new_fingerprint[:8]}.lic"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(new_lic_data, f, indent=2, ensure_ascii=False)
    
    log(f"\n✅ 许可证迁移成功")
    log(f"   旧指纹: {old_fingerprint[:16]}...")
    log(f"   新指纹: {new_fingerprint[:16]}...")
    log(f"   迁移次数: {new_payload['migration_count']}/{max_migrations}")
    log(f"   新许可证: {out_path}")
    log(f"\n⚠️ 旧许可证已失效,请删除或备份")


def find_license_by_fingerprint(fingerprint: str) -> str:
    """根据指纹查找许可证文件"""
    # 搜索当前目录和上级目录
    search_dirs = [".", "..", "../.."]
    
    for search_dir in search_dirs:
        for root, dirs, files in os.walk(search_dir):
            for file in files:
                if file.endswith(".lic"):
                    try:
                        with open(os.path.join(root, file), "r", encoding="utf-8") as f:
                            lic = json.load(f)
                        if lic["payload"]["machine_id"] == fingerprint:
                            return os.path.join(root, file)
                    except:
                        pass
    
    return None


# ════════════════════════════════════════════════════════════
# 主流程
# ════════════════════════════════════════════════════════════

def main():
    import argparse
    
    parser = argparse.ArgumentParser(
        description="CFA许可证管理工具",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  # 生成密钥对
  python issue_cfa_license.py gen-key
  
  # 采集设备指纹
  python issue_cfa_license.py fingerprint
  
  # 签发PRO许可证
  python issue_cfa_license.py sign <machine_id> --tier PRO --expire 2027-12-31
  
  # 签发TRIAL许可证
  python issue_cfa_license.py sign <machine_id> --tier TRIAL
  
  # 查看许可证信息
  python issue_cfa_license.py inspect license.lic
  
  # 迁移许可证
  python issue_cfa_license.py migrate <old_fingerprint> <new_fingerprint>
        """
    )
    
    parser.add_argument("command", choices=["gen-key", "fingerprint", "sign", "inspect", "migrate"],
                       help="命令")
    parser.add_argument("args", nargs="*", help="命令参数")
    parser.add_argument("--tier", default="PRO", help="许可证层级(TRIAL/BASIC/PRO/ENTERPRISE)")
    parser.add_argument("--expire", default=None, help="过期日期(YYYY-MM-DD)")
    parser.add_argument("--out", default="license.lic", help="输出文件名")
    parser.add_argument("--features", default=None, help="功能列表(逗号分隔)")
    
    args = parser.parse_args()
    
    if args.command == "gen-key":
        gen_keypair()
    
    elif args.command == "fingerprint":
        collect_fingerprint()
    
    elif args.command == "sign":
        if len(args.args) < 1:
            log("❌ 用法: python issue_cfa_license.py sign <machine_id> [选项]")
            sys.exit(1)
        
        machine_id = args.args[0]
        features = args.features.split(",") if args.features else None
        sign_license(machine_id, args.tier, args.expire, args.out, features)
    
    elif args.command == "inspect":
        if len(args.args) < 1:
            log("❌ 用法: python issue_cfa_license.py inspect <license.lic>")
            sys.exit(1)
        inspect_license(args.args[0])
    
    elif args.command == "migrate":
        if len(args.args) < 2:
            log("❌ 用法: python issue_cfa_license.py migrate <old_fingerprint> <new_fingerprint>")
            sys.exit(1)
        migrate_license(args.args[0], args.args[1])


if __name__ == "__main__":
    main()
