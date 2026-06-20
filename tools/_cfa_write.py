#!/usr/bin/env python3
"""
CFA 文件写入工具 - 专治中文/GUI 文件操作
用法: deps_tools/python/python.exe tools/_cfa_write.py read|write|edit <file> [content]
"""

import json
import sys
import os
from pathlib import Path

# 终端编码兼容: GBK 终端无法输出 emoji
_EMOJI_OK = "[OK]"
_EMOJI_FAIL = "[FAIL]"
_EMOJI_WARN = "[WARN]"
_EMOJI_FILE = "[FILE]"

def _safe_print(msg):
    """安全打印，避免 UnicodeEncodeError"""
    try:
        print(msg)
    except UnicodeEncodeError:
        # 降级到 ASCII
        safe = msg.encode('ascii', 'replace').decode('ascii')
        print(safe)

def check_encoding(filepath):
    """检查文件编码是否合法"""
    try:
        with open(filepath, 'rb') as f:
            raw = f.read()
        raw.decode('utf-8')
        return True, "ok"
    except UnicodeDecodeError as e:
        return False, f"UTF-8 解码失败: {e}"
    except Exception as e:
        return False, str(e)

def check_bom(filepath):
    """检查 BOM 污染"""
    with open(filepath, 'rb') as f:
        raw = f.read(3)
    return raw == b'\xef\xbb\xbf'

def _code_validation(filepath):
    """简易符号级校验"""
    results = {"import_errors": [], "syntax_ok": False}
    try:
        compile(open(filepath, 'rb').read(), filepath, 'exec')
        results["syntax_ok"] = True
    except SyntaxError as e:
        results["import_errors"].append(f"语法错误: {e}")
    
    if filepath.endswith('.py'):
        import subprocess
        r = subprocess.run(
            [sys.executable, '-m', 'py_compile', filepath],
            capture_output=True, text=True, timeout=10
        )
        results["py_compile_ok"] = r.returncode == 0
        if not results["py_compile_ok"]:
            results["import_errors"].append(r.stderr[:200])
    
    return results

def cmd_read(args):
    """读文件"""
    if len(args) < 1:
        _safe_print(f"{_EMOJI_FAIL} 用法: _cfa_write.py read <file>")
        return
    filepath = args[0]
    if not os.path.exists(filepath):
        _safe_print(f"{_EMOJI_FAIL} 文件不存在: {filepath}")
        return
    enc_ok, enc_msg = check_encoding(filepath)
    bom = check_bom(filepath)
    _safe_print(f"{_EMOJI_FILE} {filepath}")
    _safe_print(f"  encoding: {'[OK]' if enc_ok else '[FAIL]'} {enc_msg}")
    _safe_print(f"  BOM: {'[WARN] 有 BOM' if bom else '[OK] 无 BOM'}")
    with open(filepath, 'r', encoding='utf-8') as f:
        content = f.read()
    _safe_print(f"  大小: {len(content)} 字符 / {len(content.encode('utf-8'))} 字节")
    _safe_print("---BEGIN CONTENT---")
    _safe_print(content)
    _safe_print("---END CONTENT---")

def cmd_write(args):
    """写文件（处理中文）"""
    if len(args) < 2:
        _safe_print(f"{_EMOJI_FAIL} 用法: _cfa_write.py write <file> <content>")
        return
    filepath = args[0]
    content = args[1]
    fpath = Path(filepath)
    fpath.parent.mkdir(parents=True, exist_ok=True)
    with open(filepath, 'w', encoding='utf-8') as f:
        f.write(content)
    # 校验
    enc_ok, enc_msg = check_encoding(filepath)
    bom = check_bom(filepath)
    val_results = _code_validation(filepath) if filepath.endswith('.py') else {}
    result = {
        "encoding_ok": enc_ok,
        "encoding_msg": enc_msg,
        "bom_clean": not bom,
        "code_validation": val_results
    }
    _safe_print(json.dumps(result, ensure_ascii=False, indent=2))
    # write_verification() 返回结果
    with open(filepath, 'r', encoding='utf-8') as f:
        written = f.read()
    if written == content:
        result["verification"] = "confirmed"
    else:
        result["verification"] = "MISMATCH - 写入内容与读取不一致!"
    _safe_print(f"\n{_EMOJI_OK} 写入完成: {filepath}")
    return result

def cmd_edit(args):
    """编辑文件（替换 old→new）"""
    if len(args) < 3:
        _safe_print(f"{_EMOJI_FAIL} 用法: _cfa_write.py edit <file> <old> <new>")
        return
    filepath = args[0]
    old = args[1]
    new = args[2]
    if not os.path.exists(filepath):
        _safe_print(f"{_EMOJI_FAIL} 文件不存在: {filepath}")
        return
    with open(filepath, 'r', encoding='utf-8') as f:
        content = f.read()
    if old not in content:
        _safe_print(f"{_EMOJI_FAIL} oldString 未找到: {old[:50]}...")
        return
    content = content.replace(old, new)
    with open(filepath, 'w', encoding='utf-8') as f:
        f.write(content)
    _safe_print(f"{_EMOJI_OK} 编辑完成: {filepath}")

if __name__ == '__main__':
    if len(sys.argv) < 2:
        _safe_print("用法: _cfa_write.py read|write|edit <args>")
        sys.exit(1)
    cmd = sys.argv[1]
    args = sys.argv[2:]
    if cmd == 'read':
        cmd_read(args)
    elif cmd == 'write':
        cmd_write(args)
    elif cmd == 'edit':
        cmd_edit(args)
    else:
        _safe_print(f"{_EMOJI_FAIL} 未知命令: {cmd}")
        sys.exit(1)
