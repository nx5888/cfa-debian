#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CFA 授权注册机 GUI v1.0
═══════════════════════════════════════════
功能：密钥生成、授权码签发、授权文件验证
      内置开发版密钥对（私钥+公钥），单 exe 即用，不依赖外部文件
打包：pyinstaller --onefile --windowed --name "CFA-License-Issuer" cfa_license_gui.py
依赖：pip install cryptography
作者：思雅
创建：2026-05-23
"""

import json, base64, os, sys, tkinter as tk
from tkinter import ttk, messagebox, filedialog
from datetime import datetime, timedelta
from pathlib import Path

try:
    from cryptography.hazmat.primitives.asymmetric import ed25519
    from cryptography.hazmat.primitives.serialization import (
        Encoding, PrivateFormat, PublicFormat, NoEncryption,
        load_pem_private_key, load_pem_public_key,
    )
    from cryptography.exceptions import InvalidSignature
    HAVE_CRYPTO = True
except ImportError:
    HAVE_CRYPTO = False


# ═══════════════════════════════════════════════════════════
#  内置密钥对（打包进 exe，单文件即用）
# ═══════════════════════════════════════════════════════════
# CFA开发版私钥（PEM）— 用于签发授权
EMBEDDED_PRIVKEY_PEM = (
    "-----BEGIN PRIVATE KEY-----\n"
    "MC4CAQAwBQYDK2VwBCIEIAAbuid0UNjia2/WnJWFJN4F9Thynexis/zsEP7EUAy8\n"
    "-----END PRIVATE KEY-----\n"
)

# CFA开发版公钥（Hex）
EMBEDDED_PUBKEY_HEX = "6bb7820d2d681a9811112ac8524a2154d26d5f918633f7ae8236bdf323595a83"


# ── 外部密钥文件路径 ──
def _get_key_dir() -> Path:
    """定位 .keys/ 目录"""
    if getattr(sys, 'frozen', False):
        exe_dir = Path(sys.executable).parent
        if (exe_dir / ".keys").exists():
            return exe_dir / ".keys"
        return exe_dir / ".keys"
    else:
        return Path(__file__).parent / ".keys"

KEY_DIR = _get_key_dir()
PRIV_KEY_FILE = KEY_DIR / "cfa_ed25519_private.pem"
PUB_KEY_FILE = KEY_DIR / "cfa_ed25519_public.pem"


def load_private_key():
    """加载私钥（优先使用外部文件，fallback到内置）"""
    if PRIV_KEY_FILE.exists():
        try:
            with open(PRIV_KEY_FILE, "rb") as f:
                return load_pem_private_key(f.read(), password=None)
        except Exception as e:
            print(f"⚠️ 外部私钥加载失败: {e}，使用内置私钥")
    
    # 使用内置私钥
    return load_pem_private_key(EMBEDDED_PRIVKEY_PEM.encode(), password=None)


def get_public_key_hex():
    """获取公钥hex（优先使用外部文件，fallback到内置）"""
    if PUB_KEY_FILE.exists():
        try:
            with open(PUB_KEY_FILE, "rb") as f:
                pub = load_pem_public_key(f.read())
                return pub.public_bytes(encoding=Encoding.Raw, format=PublicFormat.Raw).hex()
        except Exception:
            pass
    
    return EMBEDDED_PUBKEY_HEX


# ═══════════════════════════════════════════════════════════
#  核心功能
# ═══════════════════════════════════════════════════════════

def gen_key():
    """生成 Ed25519 密钥对"""
    KEY_DIR.mkdir(parents=True, exist_ok=True)

    private_key = ed25519.Ed25519PrivateKey.generate()
    public_key = private_key.public_key()

    # 保存私钥
    pem_priv = private_key.private_bytes(
        encoding=Encoding.PEM,
        format=PrivateFormat.PKCS8,
        encryption_algorithm=NoEncryption(),
    )
    with open(PRIV_KEY_FILE, "wb") as f:
        f.write(pem_priv)

    # 保存公钥
    pem_pub = public_key.public_bytes(
        encoding=Encoding.PEM,
        format=PublicFormat.SubjectPublicKeyInfo,
    )
    with open(PUB_KEY_FILE, "wb") as f:
        f.write(pem_pub)

    # 获取hex格式公钥
    pub_hex = public_key.public_bytes(
        encoding=Encoding.Raw,
        format=PublicFormat.Raw,
    ).hex()

    return {
        "private_path": str(PRIV_KEY_FILE),
        "public_path": str(PUB_KEY_FILE),
        "public_hex": pub_hex,
    }


def sign_license(machine_id: str, expire: str = None, features: list = None, out: str = None):
    """签发授权文件"""
    private_key = load_private_key()

    if not isinstance(private_key, ed25519.Ed25519PrivateKey):
        raise ValueError("私钥不是 Ed25519 格式")

    # 默认过期时间：1年
    if expire is None:
        expire = (datetime.now() + timedelta(days=365)).strftime("%Y-%m-%d")

    # 默认功能
    if features is None:
        features = ["full_access"]

    # 构建payload
    payload = {
        "machine_id": machine_id,
        "expire": expire,
        "features": features,
        "issued": datetime.now().strftime("%Y-%m-%d"),
        "product": "CFA-GUI",
        "version": "1.0",
    }

    # 签名
    payload_json = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    signature = private_key.sign(payload_json)

    # 构建license文件
    license_data = {
        "payload": payload,
        "sig": base64.b64encode(signature).decode("ascii"),
        "issuer": "CFA License Issuer v1.0",
    }

    # 保存到文件
    if out is None:
        out = f"CFA_{machine_id[:8]}_license.lic"
    
    with open(out, "w", encoding="utf-8") as f:
        json.dump(license_data, f, indent=2, ensure_ascii=False)

    return {
        "file": out,
        "machine_id": machine_id,
        "expire": expire,
        "features": features,
    }


def verify_license(lic_path: str):
    """验证授权文件"""
    with open(lic_path, "r", encoding="utf-8") as f:
        lic = json.load(f)

    # 提取数据
    payload = lic.get("payload", {})
    sig_b64 = lic.get("sig", "")
    
    if not payload or not sig_b64:
        return {"valid": False, "error": "授权文件格式错误"}

    # 获取公钥
    try:
        pub_hex = get_public_key_hex()
        pub_bytes = bytes.fromhex(pub_hex)
        public_key = ed25519.Ed25519PublicKey.from_public_bytes(pub_bytes)
    except Exception as e:
        return {"valid": False, "error": f"公钥加载失败: {e}"}

    # 验签
    try:
        payload_json = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        sig = base64.b64decode(sig_b64)
        public_key.verify(sig, payload_json)
        signature_valid = True
    except InvalidSignature:
        signature_valid = False
    except Exception as e:
        return {"valid": False, "error": f"签名验证失败: {e}"}

    if not signature_valid:
        return {"valid": False, "error": "签名验证失败"}

    # 检查过期
    expire = payload.get("expire", "")
    today = datetime.now().strftime("%Y-%m-%d")
    is_expired = expire < today

    return {
        "valid": True,
        "payload": payload,
        "is_expired": is_expired,
        "signature": "✅ 有效",
    }


# ═══════════════════════════════════════════════════════════
#  GUI
# ═══════════════════════════════════════════════════════════

class LicenseApp:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("CFA 授权注册机 v1.0")
        self.root.geometry("700x600")
        self.root.resizable(True, True)

        # 样式
        style = ttk.Style()
        style.theme_use('clam')
        style.configure('Title.TLabel', font=('Microsoft YaHei UI', 14, 'bold'), foreground='#2c3e50')
        style.configure('Subtitle.TLabel', font=('Microsoft YaHei UI', 10), foreground='#7f8c8d')
        style.configure('Success.TLabel', foreground='#27ae60')
        style.configure('Error.TLabel', foreground='#e74c3c')
        style.configure('Action.TButton', font=('Microsoft YaHei UI', 10, 'bold'))

        # 创建TAB
        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

        # TAB 1: 签发授权
        self.tab_sign = ttk.Frame(self.notebook)
        self.notebook.add(self.tab_sign, text='🔑 签发授权')
        self.build_sign_tab()

        # TAB 2: 验证授权
        self.tab_verify = ttk.Frame(self.notebook)
        self.notebook.add(self.tab_verify, text='✅ 验证授权')
        self.build_verify_tab()

        # TAB 3: 密钥管理
        self.tab_keys = ttk.Frame(self.notebook)
        self.notebook.add(self.tab_keys, text='🔐 密钥管理')
        self.build_keys_tab()

        # 状态栏
        self.status_bar = ttk.Label(
            self.root,
            text="就绪",
            relief=tk.SUNKEN,
            anchor=tk.W,
            padding=(10, 5)
        )
        self.status_bar.pack(side=tk.BOTTOM, fill=tk.X)

    def build_sign_tab(self):
        """构建签发授权TAB"""
        frame = ttk.Frame(self.tab_sign, padding=20)
        frame.pack(fill=tk.BOTH, expand=True)

        # 标题
        ttk.Label(frame, text="CFA 授权码签发", style='Title.TLabel').pack(anchor=tk.W, pady=(0, 5))
        ttk.Label(frame, text="输入机器指纹和授权参数，生成授权文件", style='Subtitle.TLabel').pack(anchor=tk.W, pady=(0, 20))

        # 机器指纹
        ttk.Label(frame, text="机器指纹 (Machine ID):").pack(anchor=tk.W)
        self.entry_machine_id = ttk.Entry(frame, width=60, font=('Consolas', 10))
        self.entry_machine_id.pack(fill=tk.X, pady=(5, 15))

        # 过期日期
        ttk.Label(frame, text="过期日期 (YYYY-MM-DD):").pack(anchor=tk.W)
        self.entry_expire = ttk.Entry(frame, width=60, font=('Consolas', 10))
        default_expire = (datetime.now() + timedelta(days=365)).strftime("%Y-%m-%d")
        self.entry_expire.insert(0, default_expire)
        self.entry_expire.pack(fill=tk.X, pady=(5, 15))

        # 功能列表
        ttk.Label(frame, text="功能列表 (逗号分隔):").pack(anchor=tk.W)
        self.entry_features = ttk.Entry(frame, width=60, font=('Consolas', 10))
        self.entry_features.insert(0, "full_access")
        self.entry_features.pack(fill=tk.X, pady=(5, 15))

        # 输出文件
        ttk.Label(frame, text="输出文件:").pack(anchor=tk.W)
        frame_out = ttk.Frame(frame)
        frame_out.pack(fill=tk.X, pady=(5, 15))
        
        self.entry_out = ttk.Entry(frame_out, width=50, font=('Consolas', 10))
        self.entry_out.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 5))
        ttk.Button(frame_out, text="浏览...", command=self.browse_out_file).pack(side=tk.RIGHT)

        # 按钮
        btn_frame = ttk.Frame(frame)
        btn_frame.pack(fill=tk.X, pady=(20, 0))
        
        self.btn_sign = ttk.Button(
            btn_frame,
            text="🔑 签发授权",
            command=self.do_sign,
            style='Action.TButton'
        )
        self.btn_sign.pack(side=tk.LEFT, padx=(0, 10))

        # 结果
        ttk.Label(frame, text="签发结果:").pack(anchor=tk.W, pady=(20, 5))
        self.text_result = tk.Text(frame, height=10, font=('Consolas', 9), state=tk.DISABLED)
        self.text_result.pack(fill=tk.BOTH, expand=True)

    def build_verify_tab(self):
        """构建验证授权TAB"""
        frame = ttk.Frame(self.tab_verify, padding=20)
        frame.pack(fill=tk.BOTH, expand=True)

        # 标题
        ttk.Label(frame, text="CFA 授权验证", style='Title.TLabel').pack(anchor=tk.W, pady=(0, 5))
        ttk.Label(frame, text="加载授权文件，验证签名和有效期", style='Subtitle.TLabel').pack(anchor=tk.W, pady=(0, 20))

        # 文件选择
        ttk.Label(frame, text="授权文件:").pack(anchor=tk.W)
        frame_file = ttk.Frame(frame)
        frame_file.pack(fill=tk.X, pady=(5, 15))
        
        self.entry_lic_file = ttk.Entry(frame_file, width=50, font=('Consolas', 10))
        self.entry_lic_file.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 5))
        ttk.Button(frame_file, text="浏览...", command=self.browse_lic_file).pack(side=tk.RIGHT)

        # 按钮
        btn_frame = ttk.Frame(frame)
        btn_frame.pack(fill=tk.X, pady=(20, 0))
        
        ttk.Button(
            btn_frame,
            text="✅ 验证授权",
            command=self.do_verify,
            style='Action.TButton'
        ).pack(side=tk.LEFT, padx=(0, 10))

        # 结果
        ttk.Label(frame, text="验证结果:").pack(anchor=tk.W, pady=(20, 5))
        self.text_verify_result = tk.Text(frame, height=15, font=('Consolas', 9), state=tk.DISABLED)
        self.text_verify_result.pack(fill=tk.BOTH, expand=True)

    def build_keys_tab(self):
        """构建密钥管理TAB"""
        frame = ttk.Frame(self.tab_keys, padding=20)
        frame.pack(fill=tk.BOTH, expand=True)

        # 标题
        ttk.Label(frame, text="CFA 密钥管理", style='Title.TLabel').pack(anchor=tk.W, pady=(0, 5))
        ttk.Label(frame, text="生成新的密钥对或查看当前密钥信息", style='Subtitle.TLabel').pack(anchor=tk.W, pady=(0, 20))

        # 当前密钥信息
        ttk.Label(frame, text="当前公钥 (Hex):").pack(anchor=tk.W)
        self.text_pubkey = tk.Text(frame, height=4, font=('Consolas', 10), state=tk.DISABLED)
        self.text_pubkey.pack(fill=tk.X, pady=(5, 15))
        self.load_current_pubkey()

        # 按钮
        btn_frame = ttk.Frame(frame)
        btn_frame.pack(fill=tk.X, pady=(20, 0))
        
        ttk.Button(
            btn_frame,
            text="🔐 生成新密钥对",
            command=self.do_gen_key,
            style='Action.TButton'
        ).pack(side=tk.LEFT, padx=(0, 10))

        # 日志
        ttk.Label(frame, text="操作日志:").pack(anchor=tk.W, pady=(20, 5))
        self.text_key_log = tk.Text(frame, height=15, font=('Consolas', 9), state=tk.DISABLED)
        self.text_key_log.pack(fill=tk.BOTH, expand=True)

    # ── 事件处理 ──

    def browse_out_file(self):
        """浏览输出文件"""
        filename = filedialog.asksaveasfilename(
            title="保存授权文件",
            defaultextension=".lic",
            filetypes=[("License files", "*.lic"), ("All files", "*.*")]
        )
        if filename:
            self.entry_out.delete(0, tk.END)
            self.entry_out.insert(0, filename)

    def browse_lic_file(self):
        """浏览授权文件"""
        filename = filedialog.askopenfilename(
            title="选择授权文件",
            filetypes=[("License files", "*.lic"), ("All files", "*.*")]
        )
        if filename:
            self.entry_lic_file.delete(0, tk.END)
            self.entry_lic_file.insert(0, filename)

    def do_sign(self):
        """执行签发"""
        machine_id = self.entry_machine_id.get().strip()
        if not machine_id:
            messagebox.showerror("错误", "请输入机器指纹！")
            return

        expire = self.entry_expire.get().strip()
        features = [f.strip() for f in self.entry_features.get().split(",") if f.strip()]
        out = self.entry_out.get().strip() or None

        try:
            result = sign_license(machine_id, expire, features, out)
            
            # 显示结果
            self.text_result.config(state=tk.NORMAL)
            self.text_result.delete(1.0, tk.END)
            self.text_result.insert(tk.END, f"✅ 授权文件已生成: {result['file']}\n")
            self.text_result.insert(tk.END, f"   机器指纹: {result['machine_id']}\n")
            self.text_result.insert(tk.END, f"   过期日期: {result['expire']}\n")
            self.text_result.insert(tk.END, f"   功能列表: {', '.join(result['features'])}\n")
            self.text_result.config(state=tk.DISABLED)

            self.status_bar.config(text=f"✅ 授权已签发: {result['file']}")
            messagebox.showinfo("成功", f"授权文件已生成:\n{result['file']}")
        except Exception as e:
            messagebox.showerror("错误", f"签发失败: {e}")
            self.status_bar.config(text="❌ 签发失败")

    def do_verify(self):
        """执行验证"""
        lic_file = self.entry_lic_file.get().strip()
        if not lic_file:
            messagebox.showerror("错误", "请选择授权文件！")
            return

        if not os.path.exists(lic_file):
            messagebox.showerror("错误", f"文件不存在: {lic_file}")
            return

        try:
            result = verify_license(lic_file)
            
            # 显示结果
            self.text_verify_result.config(state=tk.NORMAL)
            self.text_verify_result.delete(1.0, tk.END)

            if result["valid"]:
                payload = result["payload"]
                self.text_verify_result.insert(tk.END, "✅ 签名验证通过\n\n")
                self.text_verify_result.insert(tk.END, f"产品: {payload.get('product', 'N/A')}\n")
                self.text_verify_result.insert(tk.END, f"版本: {payload.get('version', 'N/A')}\n")
                self.text_verify_result.insert(tk.END, f"机器指纹: {payload.get('machine_id', 'N/A')}\n")
                self.text_verify_result.insert(tk.END, f"签发日期: {payload.get('issued', 'N/A')}\n")
                self.text_verify_result.insert(tk.END, f"过期日期: {payload.get('expire', 'N/A')}\n")
                self.text_verify_result.insert(tk.END, f"功能列表: {', '.join(payload.get('features', []))}\n\n")
                
                if result["is_expired"]:
                    self.text_verify_result.insert(tk.END, "⚠️ 已过期", "error")
                    self.text_verify_result.tag_config("error", foreground="#e74c3c")
                else:
                    self.text_verify_result.insert(tk.END, "✅ 有效期内", "success")
                    self.text_verify_result.tag_config("success", foreground="#27ae60")
            else:
                self.text_verify_result.insert(tk.END, f"❌ 验证失败: {result['error']}", "error")
                self.text_verify_result.tag_config("error", foreground="#e74c3c")

            self.text_verify_result.config(state=tk.DISABLED)
            self.status_bar.config(text="✅ 验证完成" if result["valid"] else "❌ 验证失败")
        except Exception as e:
            messagebox.showerror("错误", f"验证失败: {e}")
            self.status_bar.config(text="❌ 验证失败")

    def load_current_pubkey(self):
        """加载当前公钥"""
        try:
            pub_hex = get_public_key_hex()
            self.text_pubkey.config(state=tk.NORMAL)
            self.text_pubkey.delete(1.0, tk.END)
            self.text_pubkey.insert(tk.END, pub_hex)
            self.text_pubkey.config(state=tk.DISABLED)
        except Exception as e:
            self.text_pubkey.config(state=tk.NORMAL)
            self.text_pubkey.delete(1.0, tk.END)
            self.text_pubkey.insert(tk.END, f"加载失败: {e}")
            self.text_pubkey.config(state=tk.DISABLED)

    def do_gen_key(self):
        """生成新密钥对"""
        if not messagebox.askyesno("确认", "确定要生成新的密钥对吗？\n这将覆盖现有密钥文件。"):
            return

        try:
            result = gen_key()
            
            # 显示结果
            self.text_key_log.config(state=tk.NORMAL)
            self.text_key_log.delete(1.0, tk.END)
            self.text_key_log.insert(tk.END, f"✅ 密钥对已生成\n\n")
            self.text_key_log.insert(tk.END, f"私钥: {result['private_path']}\n")
            self.text_key_log.insert(tk.END, f"公钥: {result['public_path']}\n\n")
            self.text_key_log.insert(tk.END, f"公钥 Hex:\n{result['public_hex']}\n\n")
            self.text_key_log.insert(tk.END, "⚠️ 请妥善保管私钥文件！\n")
            self.text_key_log.config(state=tk.DISABLED)

            # 更新公钥显示
            self.load_current_pubkey()

            self.status_bar.config(text="✅ 密钥对已生成")
            messagebox.showinfo("成功", f"密钥对已生成！\n\n公钥 Hex:\n{result['public_hex']}")
        except Exception as e:
            messagebox.showerror("错误", f"生成失败: {e}")
            self.status_bar.config(text="❌ 生成失败")

    def run(self):
        """运行应用"""
        if not HAVE_CRYPTO:
            messagebox.showerror(
                "依赖缺失",
                "未安装 cryptography 库！\n\n请运行:\npip install cryptography"
            )
            sys.exit(1)

        self.root.mainloop()


if __name__ == "__main__":
    app = LicenseApp()
    app.run()
