"""扫描 CFA + 监工系统潜在垃圾文件"""
import os, sys

# ── 项目根目录 ──
PROJECT = r"D:\workspace\RTS-reference\rts-monitor"
CFA_TOOLS = r"D:\workspace\_memory\tools"
CFA_CACHE = r"D:\workspace\_memory\_cache"
CFA_AUDIT = r"D:\workspace\_memory\_audit"

def scan_for_garbage(root, patterns):
    """扫描匹配特定模式的文件"""
    found = []
    for dirpath, dirnames, filenames in os.walk(root):
        # 跳过 deps_tools/_site/（太大，是依赖不是垃圾）
        if 'deps_tools' in dirpath or '_site' in dirpath:
            continue
        for f in filenames:
            for pat in patterns:
                if f.startswith(pat[0]) and f.endswith(pat[1]):
                    fp = os.path.join(dirpath, f)
                    size = os.path.getsize(fp)
                    found.append((fp, size))
                    break
    return found

# 垃圾模式定义：前缀 + 后缀
GARBAGE_PATTERNS = [
    ('check_', '.py'),      # 一次性调试脚本
    ('analyze_', '.py'),    # 分析脚本
    ('find_', '.py'),       # 搜索脚本
    ('_tmp_', '.py'),       # 临时文件
    ('temp_', '.py'),       # 临时文件
    ('_find_', '.py'),       # 搜索脚本
    ('test_', '.py'),       # 测试文件（但保留核心 test_）
    ('debug_', '.py'),      # 调试文件
    ('count_', '.py'),      # 计数脚本
    ('bak_', '.py'),        # 备份
]

print("=" * 60)
print("CFA + 监工系统 — 垃圾文件扫描")
print("=" * 60)

for label, root in [("项目根目录", PROJECT), ("CFA 工具", CFA_TOOLS), ("CFA 缓存", CFA_CACHE)]:
    if not os.path.isdir(root):
        print(f"\n⚠ {label}: 目录不存在")
        continue
    garbage = scan_for_garbage(root, GARBAGE_PATTERNS)
    if garbage:
        print(f"\n【{label}】{len(garbage)} 个匹配文件, 共 {sum(s for _,s in garbage)/1024:.1f} KB:")
        for fp, size in sorted(garbage):
            rel = os.path.relpath(fp, root)
            print(f"  {rel:60s} {size:>8,} bytes")
    else:
        print(f"\n【{label}】无匹配")

# 检查 _audit
print(f"\n【_audit 目录】")
if os.path.isdir(CFA_AUDIT):
    files = os.listdir(CFA_AUDIT)
    print(f"  共 {len(files)} 个文件: {files}")
else:
    print("  目录不存在")

# 检查 _cache 中各文件
print(f"\n【_cache 文件清单】")
if os.path.isdir(CFA_CACHE):
    for f in sorted(os.listdir(CFA_CACHE)):
        fp = os.path.join(CFA_CACHE, f)
        sz = os.path.getsize(fp)
        print(f"  {f:50s} {sz:>8,} bytes")
