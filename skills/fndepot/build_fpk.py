"""
FnDepot fpk 构建工具
从应用目录打包为 fpk (tar.gz) 格式

用法:
    python build_fpk.py <app_dir> [-o <output.fpk>]
    python build_fpk.py chat2api/ -o Chat2API-x86.fpk
"""
import os, sys, tarfile, json, tempfile, shutil

def build_fpk(app_dir: str, output: str = None):
    """从应用目录构建 fpk 包"""
    app_dir = os.path.abspath(app_dir)
    app_name = os.path.basename(app_dir)
    
    # 检查必要文件
    required = ['ICON.PNG', 'manifest']
    for f in required:
        if not os.path.exists(os.path.join(app_dir, f)):
            print(f"[ERROR] Missing required file: {f}")
            return False
    
    if not os.path.exists(os.path.join(app_dir, 'cmd')):
        print(f"[ERROR] Missing cmd/ directory")
        return False
    
    # 默认输出名
    if not output:
        output = f"{app_name}.fpk"
    if not output.endswith('.fpk'):
        output += '.fpk'
    output = os.path.abspath(output)
    
    print(f"[BUILD] {app_name} → {output}")
    
    # 检查是否有 app 子目录
    app_src_dir = os.path.join(app_dir, 'app')
    app_tgz_path = os.path.join(app_dir, 'app.tgz')
    
    if os.path.isdir(app_src_dir) and not os.path.exists(app_tgz_path):
        # 自动打包 app.tgz
        print("[BUILD] Creating app.tgz from app/ directory...")
        with tarfile.open(app_tgz_path, 'w:gz') as tar:
            tar.add(app_src_dir, arcname='.')
        print(f"[BUILD] app.tgz created ({os.path.getsize(app_tgz_path)} bytes)")
    
    # 创建 fpk 包
    with tarfile.open(output, 'w:gz') as tar:
        for item in os.listdir(app_dir):
            item_path = os.path.join(app_dir, item)
            if item == 'app':
                continue  # 源码目录不打包
            tar.add(item_path, arcname=item)
    
    size = os.path.getsize(output)
    print(f"[BUILD] Done! {size:,} bytes ({size/1024/1024:.1f} MB)")
    
    # 构建后验证
    if _validate_fpk(app_dir):
        print("[VALIDATE] Post-build checks passed!")
    else:
        print("[VALIDATE] WARNING: Issues found (fpk still created)")
    
    return True


def _validate_fpk(app_dir: str) -> bool:
    """构建后验证 fpk 内容的完整性"""
    ok = True
    
    # 1. 验证 manifest 必要字段
    manifest_path = os.path.join(app_dir, 'manifest')
    if os.path.exists(manifest_path):
        with open(manifest_path, 'r', encoding='utf-8') as f:
            content = f.read()
        required_keys = ['appname', 'display_name', 'version', 'desc', 'icon', 'main']
        for key in required_keys:
            if f'{key} ' not in content and f'{key}=' not in content:
                print(f"[VALIDATE] WARNING: manifest missing '{key}' field")
                ok = False
    else:
        print("[VALIDATE] ERROR: manifest not found")
        return False
    
    # 2. 验证 wizard/* 为合法 JSON
    for wiz in ['install', 'uninstall', 'config']:
        wiz_path = os.path.join(app_dir, 'wizard', wiz)
        if os.path.exists(wiz_path):
            try:
                with open(wiz_path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                assert isinstance(data, list), f"wizard/{wiz} must be JSON array"
                assert len(data) > 0, f"wizard/{wiz} is empty"
                # 检查 rules 的 message 字段
                for step in data:
                    for item in step.get('items', []):
                        for rule in item.get('rules', []):
                            if 'message' not in rule:
                                print(f"[VALIDATE] WARNING: wizard/{wiz} rule missing 'message'")
                                ok = False
            except (json.JSONDecodeError, AssertionError) as e:
                print(f"[VALIDATE] ERROR: wizard/{wiz} invalid: {e}")
                ok = False
        else:
            print(f"[VALIDATE] WARNING: wizard/{wiz} not found")
    
    # 3. 验证 manifest 字段值合理性
    if os.path.exists(manifest_path):
        with open(manifest_path, 'r', encoding='utf-8') as f:
            for line in f:
                if 'platform' in line and '=' in line:
                    val = line.split('=')[1].strip()
                    if val not in ('all', 'x86', 'x86_64', 'arm', 'arm64'):
                        print(f"[VALIDATE] WARNING: platform='{val}' may not be recognized (common: all, x86, x86_64)")
                        ok = False

    # 4. 验证关键文件存在
    for f in ['ICON.PNG', 'cmd/main', 'config/privilege', 'config/resource']:
        if not os.path.exists(os.path.join(app_dir, f)):
            print(f"[VALIDATE] WARNING: {f} not found")
            ok = False
    
    return ok

if __name__ == '__main__':
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    
    app_dir = sys.argv[1]
    output = sys.argv[3] if len(sys.argv) > 2 and sys.argv[2] == '-o' else None
    
    if not os.path.isdir(app_dir):
        print(f"[ERROR] Not a directory: {app_dir}")
        sys.exit(1)
    
    if build_fpk(app_dir, output):
        print("[BUILD] Success!")
    else:
        print("[BUILD] Failed!")
        sys.exit(1)
