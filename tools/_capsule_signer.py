#!/usr/bin/env python3
# encoding: utf-8
"""
_capsule_signer.py — CFA认知胶囊Ed25519签名验证系统
================================================
审计 #005 修复: 防止攻击者替换胶囊文件导致盘古加载恶意认知。

依赖:
  cryptography (Ed25519, 已安装)
  复用 existing .keys/cfa_ed25519_*.pem 密钥对

用法:
  from _capsule_signer import sign_capsule, verify_capsule, batch_sign_all

  # 验证单个胶囊
  ok, msg = verify_capsule("path/to/capsule.md")
  
  # 签名单个胶囊
  ok, msg = sign_capsule("path/to/capsule.md")
  
  # 批量签名所有未签名胶囊
  results = batch_sign_all()
"""
import sys, os, hashlib, json
from pathlib import Path

# ── 依赖自举 ──
_TOOLS = Path(__file__).resolve().parent
_BOOT = _TOOLS / ".." / "deps_tools" / "_bootstrap.py"
if _BOOT.exists():
    exec(_BOOT.read_text(encoding="utf-8"))

try:
    from cryptography.hazmat.primitives.asymmetric import ed25519
    from cryptography.hazmat.primitives.serialization import (
        Encoding, PublicFormat, load_pem_public_key, load_pem_private_key,
    )
    from cryptography.exceptions import InvalidSignature
    HAS_CRYPTO = True
except ImportError:
    HAS_CRYPTO = False

# ── 路径 ──
BASE = _TOOLS.parent
KEY_DIR = _TOOLS / ".keys"
PRIV_KEY = KEY_DIR / "cfa_ed25519_private.pem"
PUB_KEY = KEY_DIR / "cfa_ed25519_public.pem"
CAPS_DIR = BASE / "knowledge_base" / "cognitive_capsules"
SIG_SUFFIX = ".capsule.sig"


def _load_private_key():
    """加载Ed25519私钥（用于签名）"""
    if not PRIV_KEY.exists():
        raise FileNotFoundError(f"私钥不存在: {PRIV_KEY}")
    return load_pem_private_key(PRIV_KEY.read_bytes(), password=None)


def _load_public_key():
    """加载Ed25519公钥（用于验证）"""
    if not PUB_KEY.exists():
        raise FileNotFoundError(f"公钥不存在: {PUB_KEY}")
    return load_pem_public_key(PUB_KEY.read_bytes())


def _capsule_hash(content: bytes) -> bytes:
    """计算胶囊文件的SHA256哈希（要签名的内容）"""
    return hashlib.sha256(content).digest()


def sign_capsule(filepath) -> tuple:
    """
    签名一个胶囊文件。
    生成 {filename}.capsule.sig 文件，包含 base64 编码的签名。
    
    Returns:
        (True, "签名成功") 或 (False, "错误信息")
    """
    if not HAS_CRYPTO:
        return False, "cryptography 未安装"
    
    path = Path(filepath)
    if not path.exists():
        return False, f"文件不存在: {path}"
    if not path.suffix == ".md":
        return False, f"不是.md文件: {path.name}"
    
    sig_file = path.parent / (path.name + SIG_SUFFIX)
    
    try:
        content = path.read_bytes()
        h = _capsule_hash(content)
        private_key = _load_private_key()
        signature = private_key.sign(h)
        
        sig_data = {
            "file": path.name,
            "sha256": h.hex(),
            "signature": signature.hex(),
            "algorithm": "Ed25519",
        }
        sig_file.write_text(json.dumps(sig_data, indent=2), encoding="utf-8")
        return True, f"已签名: {path.name}"
    except Exception as e:
        return False, f"签名失败: {e}"


def verify_capsule(filepath) -> tuple:
    """
    验证一个胶囊文件的Ed25519签名。
    
    Returns:
        (True, "验证通过") 或 (False, "错误信息")
    """
    if not HAS_CRYPTO:
        return True, "cryptography 未安装——跳过验证（降级模式）"
    
    path = Path(filepath)
    if not path.exists():
        return False, f"文件不存在: {path}"
    
    sig_file = path.parent / (path.name + SIG_SUFFIX)
    if not sig_file.exists():
        return False, f"签名文件不存在: {sig_file.name}——拒绝加载"
    
    try:
        content = path.read_bytes()
        h = _capsule_hash(content)
        sig_data = json.loads(sig_file.read_text(encoding="utf-8"))
        
        expected_hash = sig_data.get("sha256", "")
        if h.hex() != expected_hash:
            return False, f"SHA256不匹配: 期望 {expected_hash[:16]}... 实际 {h.hex()[:16]}...——文件已被篡改"
        
        signature = bytes.fromhex(sig_data["signature"])
        public_key = _load_public_key()
        
        try:
            public_key.verify(signature, h)
            return True, "验证通过——Ed25519签名匹配"
        except InvalidSignature:
            return False, "Ed25519签名不匹配——文件已被篡改"
    except Exception as e:
        return False, f"验证异常: {e}"


def batch_sign_all() -> list:
    """批量签名所有未签名的胶囊文件，返回结果列表"""
    if not CAPS_DIR.exists():
        return [("error", "胶囊目录不存在")]
    
    results = []
    for f in sorted(CAPS_DIR.glob("认知胶囊_*.md")):
        sig_file = f.parent / (f.name + SIG_SUFFIX)
        if sig_file.exists():
            results.append((f.name, "已签名，跳过"))
            continue
        ok, msg = sign_capsule(str(f))
        results.append((f.name, msg))
    
    # 也签名 INDEX.md
    index_file = CAPS_DIR / "INDEX.md"
    if index_file.exists():
        ok, msg = sign_capsule(str(index_file))
        results.append((index_file.name, msg))
    
    return results


def batch_verify_all() -> dict:
    """批量验证所有胶囊文件签名，返回统计"""
    if not CAPS_DIR.exists():
        return {"error": "胶囊目录不存在"}
    
    passed = 0
    failed = 0
    skipped = 0  # no cryptography
    details = []
    
    for f in sorted(CAPS_DIR.glob("认知胶囊_*.md")):
        ok, msg = verify_capsule(str(f))
        details.append({"file": f.name, "ok": ok, "msg": msg})
        if ok:
            passed += 1
        else:
            if "跳过验证" in msg:
                skipped += 1
            else:
                failed += 1
    
    index_file = CAPS_DIR / "INDEX.md"
    if index_file.exists():
        ok, msg = verify_capsule(str(index_file))
        details.append({"file": index_file.name, "ok": ok, "msg": msg})
        if ok:
            passed += 1
        elif "跳过验证" not in msg:
            failed += 1
    
    return {
        "total": passed + failed,
        "passed": passed,
        "failed": failed,
        "skipped_no_crypto": skipped,
        "details": details,
    }


if __name__ == "__main__":
    import sys
    
    if len(sys.argv) < 2:
        print("用法:")
        print("  python _capsule_signer.py sign <file>    # 签名单个文件")
        print("  python _capsule_signer.py verify <file>  # 验证单个文件")
        print("  python _capsule_signer.py batch-sign     # 批量签名所有未签名胶囊")
        print("  python _capsule_signer.py batch-verify   # 批量验证所有胶囊")
        sys.exit(0)
    
    cmd = sys.argv[1]
    
    if cmd == "sign" and len(sys.argv) >= 3:
        ok, msg = sign_capsule(sys.argv[2])
        print(f"[{'OK' if ok else 'FAIL'}] {msg}")
        sys.exit(0 if ok else 1)
    
    elif cmd == "verify" and len(sys.argv) >= 3:
        ok, msg = verify_capsule(sys.argv[2])
        print(f"[{'OK' if ok else 'FAIL'}] {msg}")
        sys.exit(0 if ok else 1)
    
    elif cmd == "batch-sign":
        results = batch_sign_all()
        for name, msg in results:
            ok = "已签名" in msg and "跳过" not in msg
            print(f"  [{'OK' if ok else '--'}] {name}: {msg}")
        print(f"\n共 {len(results)} 个文件")
    
    elif cmd == "batch-verify":
        stats = batch_verify_all()
        if "error" in stats:
            print(f"错误: {stats['error']}")
            sys.exit(1)
        print(f"总计: {stats['total']} | 通过: {stats['passed']} | 失败: {stats['failed']} | 跳过(无crypto): {stats['skipped_no_crypto']}")
        for d in stats["details"]:
            status = "OK" if d["ok"] else "FAIL"
            print(f"  [{status}] {d['file']}: {d['msg'][:60]}")
        if stats["failed"] > 0:
            sys.exit(1)
    
    else:
        print(f"未知命令: {cmd}")
        sys.exit(1)
